"""Real-data snapshot handling and cross-profile diagnostics; no network on import."""
from __future__ import annotations
import io
import pandas as pd
from engine import EXCLUDED, METRICS, FACTORS, score_universe
from investor import ARCHETYPES

REQUIRED={'ticker','name','source','sector','industry','fiscal_date','price_date','currency_match','price','history_json','annual_periods','piotroski_tests','tax_assumed','collected_at'} | set(METRICS)

def read_snapshot(blob):
    d=pd.read_csv(io.BytesIO(blob))
    if not REQUIRED.issubset(d.columns):
        raise ValueError('Not a StockDraft snapshot: missing '+', '.join(sorted(REQUIRED-set(d.columns))))
    if not d['source'].eq('Yahoo Finance').all():
        raise ValueError('Only Yahoo Finance-labelled collector rows are accepted; demo rows cannot enter the real database.')
    d['ticker']=d.ticker.astype(str).str.strip().str.upper()
    if d.ticker.str.startswith('DEMO').any() or not d.ticker.str.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}').all():
        raise ValueError('Snapshot includes fictional or invalid ticker symbols.')
    return merge_snapshots(d)

def merge_snapshots(*frames):
    parts=[x for x in frames if x is not None and not x.empty]
    if not parts: return pd.DataFrame()
    d=pd.concat(parts,ignore_index=True)
    if not d.source.eq('Yahoo Finance').all(): raise ValueError('Non-Yahoo rows cannot enter the real dataset.')
    d['ticker']=d.ticker.astype(str).str.strip().str.upper()
    d=d[~d.ticker.isin(EXCLUDED)].copy()
    d['_timestamp']=pd.to_datetime(d.collected_at,format='mixed',errors='coerce',utc=True)
    return d.sort_values('_timestamp',kind='stable',na_position='first').drop_duplicates('ticker',keep='last').drop(columns='_timestamp').reset_index(drop=True)

def next_batch(pool,base,errors,count=15,mode='New companies'):
    pool=list(dict.fromkeys(t for t in pool if t not in EXCLUDED))
    have=set(base.get('ticker',[])); attempted=set(errors.get('ticker',[]))
    if not errors.empty and 'issue' in errors:
        attempted=set(errors.loc[~errors.issue.astype(str).str.startswith('Not attempted:'),'ticker'])
    if mode=='Retry unsuccessful': return [t for t in pool if t in attempted and t not in have][:count]
    if mode=='Refresh oldest':
        if base.empty: return []
        ordered=base.assign(_d=pd.to_datetime(base.collected_at,format='mixed',errors='coerce',utc=True)).sort_values('_d',na_position='first').ticker
        return list(ordered.head(count))
    return [t for t in pool if t not in have and t not in attempted][:count]

def profile_diagnostic(rank):
    """Pure cross-sectional sensitivity test. Fixed eight templates, same peer universe."""
    r=rank.loc[rank.eligible].copy()
    if r.empty: return pd.DataFrame(),pd.DataFrame(),pd.DataFrame()
    scores=pd.DataFrame(index=r.ticker.tolist())
    lists={}; rows=[]
    for label,weights in ARCHETYPES.items():
        vals=sum(r[k]*(v/sum(weights)) for k,v in zip(FACTORS,weights))
        scores[label]=vals.to_numpy()
        ordered=scores[label].sort_index().sort_values(ascending=False,kind='stable')
        lists[label]=set(ordered.head(5).index)
        rows.append({'Investor DNA':label,'Top five':', '.join(ordered.head(5).index),'Top match':round(float(ordered.iloc[0]),2),'Mean top-five score':round(float(ordered.head(5).mean()),2)})
    overlap=pd.DataFrame({a:{b:len(lists[a]&lists[b]) for b in lists} for a in lists})
    return pd.DataFrame(rows),overlap,scores.corr(method='spearman')
