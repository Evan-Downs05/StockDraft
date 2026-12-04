"""Automatic, bounded real-data discovery. No network or Streamlit on import."""
from __future__ import annotations
import time
from threading import RLock
import pandas as pd
from engine import DEFAULT_WEIGHTS, score_universe
from snapshot_tools import merge_snapshots, next_batch

TARGET = 150
ATTEMPT_LIMIT = 250
GROUP_SIZE = 15
CACHE_SECONDS = 6 * 3600
COOLDOWN_SECONDS = 300

def blank_errors():
    return pd.DataFrame(columns=['ticker','issue'])

def rankable_count(base):
    return 0 if base is None or base.empty else int(score_universe(base, DEFAULT_WEIGHTS, .70).eligible.sum())

class ServerCache:
    """Process-local collector output only; never add user-imported snapshots."""
    def __init__(self):
        self.lock = RLock()
        self.rows = pd.DataFrame()
        self.cooldown_until = 0.

    def snapshot(self):
        with self.lock:
            if self.rows.empty: return self.rows.copy()
            age = (pd.Timestamp.now(tz='UTC') - pd.to_datetime(self.rows.collected_at, errors='coerce', utc=True)).dt.total_seconds()
            self.rows = self.rows.loc[age.between(0, CACHE_SECONDS)].copy()
            return self.rows.copy()

    def publish(self, rows):
        with self.lock:
            self.rows = merge_snapshots(self.snapshot(), rows)

    def cooling(self):
        return time.monotonic() < self.cooldown_until


def automatic_scan(pool, base, errors, collector, cache, on_progress, on_checkpoint,
                   target=TARGET, max_candidates=ATTEMPT_LIMIT, group_size=GROUP_SIZE,
                   min_sectors=5):
    """Work synchronously, bounded per run. Resume session/cache, stop on throttle.
    No fabricated rows. Candidate budget counts submitted symbols, not successes.
    A shared lock prevents simultaneous auto scans from overwhelming Yahoo.
    """
    errors = blank_errors() if errors is None or errors.empty else errors.copy()
    submitted = 0; received = 0; reason = 'target reached'
    with cache.lock:
        base = merge_snapshots(base, cache.snapshot())
        errors = errors.loc[~errors.ticker.isin(base.get('ticker',[]))].copy()
        on_checkpoint(base, errors)
        while True:
            rank = score_universe(base, DEFAULT_WEIGHTS, .70) if not base.empty else base
            usable = int(rank.eligible.sum()) if not rank.empty else 0
            sectors = rank.loc[rank.eligible,'sector'].nunique() if not rank.empty else 0
            on_progress(submitted, max_candidates, usable, target, 'Checking available financial records')
            if usable >= target and sectors >= min_sectors: break
            if cache.cooling(): reason = 'Yahoo cooldown'; break
            if submitted >= max_candidates: reason = 'scan limit reached'; break
            selected = next_batch(pool, base, errors, min(group_size,max_candidates-submitted), 'New companies')
            if not selected: reason = 'no new candidates remain'; break
            def update(i,n,s):
                on_progress(submitted+min(i,len(selected)), max_candidates, usable, target, str(s))
            try:
                new, issues = collector(selected, update, delay=.6)
            except Exception as exc:
                # Preserve all completed groups. A new click can try again.
                reason = f'collection interrupted: {type(exc).__name__}: {str(exc)[:180]}'
                if any(x in reason.lower() for x in ('429','ratelimit','rate limit','too many requests')):
                    cache.cooldown_until = time.monotonic()+COOLDOWN_SECONDS
                    reason = 'Yahoo rate limit'
                break
            submitted += len(selected); received += len(new)
            base = merge_snapshots(base, new)
            cache.publish(new)
            errors = pd.concat([errors,issues],ignore_index=True).drop_duplicates('ticker',keep='last')
            errors = errors.loc[~errors.ticker.isin(base.get('ticker',[]))].copy()
            on_checkpoint(base,errors)
            if issues.issue.astype(str).str.lower().str.contains(r'ratelimit|rate limit|too many requests|\b429\b',regex=True).any():
                cache.cooldown_until=time.monotonic()+COOLDOWN_SECONDS
                reason='Yahoo rate limit'; break
    return {'submitted':submitted,'received':received,'usable':rankable_count(base),'reason':reason}
