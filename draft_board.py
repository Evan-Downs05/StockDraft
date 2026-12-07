"""Public, DNA-independent draft rankings and Yahoo quote forecast fields."""
from __future__ import annotations
import numpy as np
import pandas as pd

DRAFT_WEIGHTS = {'Valuation':.30,'quality_score':.40,'Growth':.30}
FORECAST_COLS = ['forward_eps','trailing_eps','target_mean_price','analyst_count','forecast_date']
CPU_STYLES = ['Balanced','Value','Growth','Quality','Defensive','Value','Growth','Quality','Defensive','Balanced']
CPU_NAMES = ['Market Mavericks','Value Vikings','Growth Giants','Capital Kings','Blue Chip Brigade','Dividend Dynasty','Alpha Wolves','Cash Flow Crew','Wall Street Warriors','Equity Eagles']

def numeric(x):
    try:
        v=float(x)
        return v if np.isfinite(v) else np.nan
    except (TypeError,ValueError): return np.nan

def forecast_fields(info,stamp):
    """Yahoo quote metadata, not an independent prediction. No synthetic estimates."""
    return dict(forward_eps=numeric(info.get('forwardEps')),trailing_eps=numeric(info.get('trailingEps')),
                target_mean_price=numeric(info.get('targetMeanPrice')),analyst_count=numeric(info.get('numberOfAnalystOpinions')),forecast_date=str(stamp))

def draft_rank(rank, forecasts=None):
    if rank.empty: return pd.DataFrame()
    d=rank.loc[rank.eligible].copy().drop_duplicates('ticker')
    if d.empty: return d
    for c in ['Valuation','quality_score','Growth','Stability','Financial strength','price','revenue_growth','eps_growth','market_cap','return_1y','forward_eps','trailing_eps','target_mean_price','analyst_count']:
        d[c]=pd.to_numeric(d.get(c,pd.Series(np.nan,index=d.index)),errors='coerce').replace([np.inf,-np.inf],np.nan)
    if 'forecast_date' not in d: d['forecast_date']=''
    if forecasts:
        for t, fields in forecasts.items():
            for c in FORECAST_COLS:
                if c in fields: d.loc[d.ticker==t,c]=fields[c]
    d['draft_score']=sum(d[c]*w for c,w in DRAFT_WEIGHTS.items())
    d['target_upside']=(d.target_mean_price/d.price-1).where((d.price>0)&(d.target_mean_price>0))
    d['eps_change']=(d.forward_eps/d.trailing_eps-1).where(d.trailing_eps>0)
    d=d.sort_values(['draft_score','ticker'],ascending=[False,True],na_position='last').reset_index(drop=True)
    d['draft_rank']=np.arange(1,len(d)+1)
    return d

def cpu_choice(board,available,manager):
    """CPU styles vary a little but all share the same public rankings."""
    d=board[board.ticker.isin(available)].copy()
    if d.empty: return available[0]
    style=CPU_STYLES[manager%len(CPU_STYLES)]
    metric={'Value':'Valuation','Growth':'Growth','Quality':'quality_score','Defensive':'Stability'}.get(style)
    score=d.draft_score if not metric else .7*d.draft_score+.3*d[metric].fillna(25)
    return d.assign(cpu_score=score).sort_values(['cpu_score','ticker'],ascending=[False,True],na_position='last').iloc[0].ticker
