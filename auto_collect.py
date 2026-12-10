"""Bounded discovery with reusable, validated Yahoo results. No network on import."""
from __future__ import annotations
import time
from threading import RLock
import pandas as pd
from engine import eligibility_frame
from snapshot_tools import merge_snapshots, next_batch

TARGET = 50
ATTEMPT_LIMIT = 85
GROUP_SIZE = 5
TIME_BUDGET = 75  # soft budget, checked between groups, not a network timeout
CACHE_SECONDS = 6 * 3600
COOLDOWN_SECONDS = 300

def blank_errors():
    return pd.DataFrame(columns=['ticker','issue'])

def rankable_count(base):
    return int(eligibility_frame(base).eligible.sum())

class ServerCache:
    """Process-local collector output only; never publish user-imported rows."""
    def __init__(self):
        self.lock = RLock()
        self.rows = pd.DataFrame()
        self.cooldown_until = 0.

    def snapshot(self):
        with self.lock:
            if self.rows.empty: return self.rows.copy()
            age = (pd.Timestamp.now(tz='UTC') - pd.to_datetime(self.rows.collected_at, format='mixed', errors='coerce', utc=True)).dt.total_seconds()
            self.rows = self.rows.loc[age.between(0, CACHE_SECONDS)].copy()
            return self.rows.copy()

    def publish(self, rows):
        with self.lock:
            self.rows = merge_snapshots(self.snapshot(), rows)

    def cooling(self):
        return time.monotonic() < self.cooldown_until


def throttled(text):
    import re
    return bool(re.search(r'ratelimit|rate limit|too many requests|\b429\b',str(text).lower()))


def automatic_scan(pool, base, errors, collector, cache, on_progress, on_checkpoint,
                   target=TARGET, max_candidates=ATTEMPT_LIMIT, group_size=GROUP_SIZE,
                   min_sectors=5, time_budget=None, currency_recovery_candidates=()):
    """Keep successful groups, retry previously failed/stale rows once per run.
    Prefer new candidates when there are usable results; refresh stale records first
    when they are all unusable. Avoid endless zero-result scans. Time budget is soft.
    """
    errors = blank_errors() if errors is None or errors.empty else errors.copy()
    submitted = received = 0; reason = 'target reached'; tried=set(); empty_groups=0
    start=time.monotonic(); currency_failure_groups=0
    # Snapshot access and collection use the same lock, avoiding simultaneous Yahoo scans.
    with cache.lock:
        base = merge_snapshots(base, cache.snapshot())
        errors = errors.loc[~errors.ticker.isin(base.get('ticker',[]))].copy()
        on_checkpoint(base, errors)
        while True:
            rank = eligibility_frame(base)
            usable = int(rank.eligible.sum())
            sectors = rank.loc[rank.eligible,'sector'].nunique()
            on_progress(submitted, max_candidates, usable, target, 'Checking available financial records')
            if usable >= target and sectors >= min_sectors: break
            if cache.cooling(): reason = 'Yahoo cooldown'; break
            if submitted >= max_candidates: reason = 'scan limit reached'; break
            if time_budget is not None and submitted and time.monotonic()-start >= time_budget:
                reason='initial time budget reached'; break
            n=min(group_size,max_candidates-submitted)
            remaining=[s for s in pool if s not in tried]
            # A database may contain rows but none of them are eligible, e.g. stale prices.
            stale=rank.loc[rank.sector_ok & ((rank.currency_ok & (~rank.price_ok | ~rank.fiscal_ok)) | rank.currency_missing),'ticker'].tolist() if not rank.empty else []
            stale=[s for s in stale if s not in tried and s in pool]
            selected=stale[:n] if usable==0 and stale else []
            if not selected:
                selected=next_batch(remaining,base,errors,n,'New companies')
            if not selected:
                selected=next_batch(remaining,base,errors,n,'Retry unsuccessful')
            if not selected: selected=stale[:n]
            if not selected: reason = 'no new or retryable candidates remain'; break
            tried.update(selected)
            def update(i,n,s):
                on_progress(submitted+min(i,len(selected)), max_candidates, usable, target, str(s))
            try:
                new, issues = collector(selected, update, delay=.35)
            except Exception as exc:
                reason = f'collection interrupted: {type(exc).__name__}: {str(exc)[:180]}'
                if throttled(reason):
                    cache.cooldown_until = time.monotonic()+COOLDOWN_SECONDS
                    reason = 'Yahoo rate limit'
                break
            if new is None: new=pd.DataFrame()
            if issues is None or issues.empty: issues=blank_errors()
            submitted += len(selected); received += len(new)
            base = merge_snapshots(base, new)
            cache.publish(new)
            errors = pd.concat([errors,issues],ignore_index=True).drop_duplicates('ticker',keep='last')
            # Keep failures for stale records; a fresh successful record clears its errors.
            errors = errors.loc[~errors.ticker.isin(new.get('ticker',[]))].copy()
            on_checkpoint(base,errors)
            if issues.issue.map(throttled).any():
                cache.cooldown_until=time.monotonic()+COOLDOWN_SECONDS
                reason='Yahoo rate limit'; break
            if not new.empty:
                fresh_audit=eligibility_frame(new)
                currency_failure_groups=currency_failure_groups+1 if fresh_audit.currency_missing.all() else 0
            else:
                currency_failure_groups=0
            if currency_failure_groups>=2 and rankable_count(base)==0 and not any(t in pool and t not in tried for t in currency_recovery_candidates):
                reason='Yahoo currency metadata unavailable in two consecutive groups'; break
            empty_groups=empty_groups+1 if new.empty else 0
            if empty_groups>=2:
                reason='Yahoo returned no usable records in two consecutive groups'; break
    return {'submitted':submitted,'received':received,'usable':rankable_count(base),'reason':reason}
