"""StockDraft V3B analytical tools; no network or UI dependency."""
import math
import numpy as np
import pandas as pd
from engine import FACTORS, num, fmt, METRICS


def equity_dcf(cash_per_share, growth, discount, terminal, years=5):
    """Scenario valuation of an equity cash flow proxy; rates are decimals."""
    if not all(math.isfinite(x) for x in (cash_per_share,growth,discount,terminal)):
        raise ValueError('All assumptions must be finite.')
    if cash_per_share<=0 or growth<=-1 or terminal<=-1 or discount<=0 or discount<=terminal or not 1<=years<=30:
        raise ValueError('Positive cash flow and discount rate above terminal growth are required.')
    flows=[cash_per_share*(1+growth)**t/(1+discount)**t for t in range(1,years+1)]
    tv=cash_per_share*(1+growth)**years*(1+terminal)/(discount-terminal)/(1+discount)**years
    return sum(flows)+tv, tv


def dcf_inputs(row):
    if str(row.get('currency_match')).lower()!='true':
        return None,'Price and financial reporting currencies must match.'
    if not bool(row.get('eligible',False)):
        return None,'Company is not eligible under the current data quality rules.'
    fcf,cap,price=(num(row.get(k)) for k in ('free_cash_flow','market_cap','price'))
    if not all(np.isfinite(v) and v>0 for v in (fcf,cap,price)):
        return None,'Positive annual free cash flow, market capitalization and price are required.'
    g=num(row.get('revenue_cagr'))
    if not np.isfinite(g): g=num(row.get('revenue_growth'))
    # Revenue growth is only a starting assumption, not a cash flow forecast.
    growth=float(np.clip(g,-.05,.15)) if np.isfinite(g) else .03
    return dict(cash_per_share=fcf*price/cap, price=price, growth=growth),None


def reverse_growth(cash_per_share,price,discount,terminal,low=-.5,high=.6):
    if not np.isfinite(price) or price<=0: return None
    lo,hi=equity_dcf(cash_per_share,low,discount,terminal)[0],equity_dcf(cash_per_share,high,discount,terminal)[0]
    if not lo<=price<=hi: return None
    for _ in range(70):
        mid=(low+high)/2
        if equity_dcf(cash_per_share,mid,discount,terminal)[0]<price: low=mid
        else: high=mid
    return (low+high)/2


def sensitivity(cash,growth,discount,terminal):
    gs=[growth+x for x in (-.04,-.02,0,.02,.04)]
    ds=[discount+x for x in (-.02,-.01,0,.01,.02)]
    return pd.DataFrame([[equity_dcf(cash,g,d,terminal)[0] if d>max(terminal,0) and g>-1 else np.nan for g in gs] for d in ds],index=[f'{d:.1%}' for d in ds],columns=[f'{g:.1%}' for g in gs]).rename_axis('Discount / growth')


def alternatives(row, universe, limit=5):
    """Closest seven-factor profiles, with distinct improvement routes if supported."""
    if not bool(row.get('eligible',False)) or limit<=0: return []
    d=universe.loc[universe.eligible & (universe.ticker!=row['ticker'])].copy().drop_duplicates('ticker')
    keys=list(FACTORS)
    if d.empty or not all(np.isfinite(num(row.get(k))) for k in keys): return []
    d=d.dropna(subset=keys)
    if d.empty: return []
    # Normalized RMS distance; all factors equal, independent of user fit.
    d['distance']=np.sqrt(((d[keys].astype(float)-np.array([float(row[k]) for k in keys]))**2).mean(axis=1))
    d=d.sort_values(['distance','match_score','ticker'],ascending=[True,False,True]); used=set(); out=[]
    # Routes limited to 20 nearest candidates, to avoid unrelated extremes.
    nearby=d.head(20)
    def add(pool,label,metric=None,lower=False):
        if len(out)>=limit:return
        pool=pool[~pool.ticker.isin(used)]
        if metric:
            old=num(row.get(metric))
            if not np.isfinite(old): return
            pool=pool[pool[metric].notna() & (pool[metric]<old if lower else pool[metric]>old)]
        if pool.empty:return
        a=pool.iloc[0]; used.add(a.ticker)
        out.append(dict(ticker=a.ticker,name=a['name'],sector=a.sector,match=float(a.match_score),distance=float(a.distance),label=label,metric=metric,old=num(row.get(metric)) if metric else None,new=num(a.get(metric)) if metric else None))
    add(d[d.industry.eq(row.get('industry')) & ~d.industry.isin(['Unknown',''])],'Closest industry peer')
    add(nearby,'Higher valuation score','Valuation')
    add(nearby,'Higher revenue growth','revenue_growth')
    add(nearby,'Lower historical volatility','volatility',True)
    add(nearby,'Higher financial strength score','Financial strength')
    while len(out)<limit:
        n=len(out); add(d,'Similar financial profile')
        if len(out)==n:break
    return out


def comparison(a,b):
    return pd.DataFrame([{'Metric':label,'A':fmt(k,a.get(k)),'B':fmt(k,b.get(k))} for k,label in METRICS.items()])


def thesis(row,weights):
    """Evidence-based descriptions, no fabricated missing metrics."""
    groups=[('Valuation','fcf_yield'),('Profitability','roic'),('Growth','revenue_growth'),('Financial strength','debt_equity'),('Earnings quality','cash_conversion'),('Stability','volatility'),('Dividends','dividend_yield')]
    evidence=[(f,k) for f,k in groups if np.isfinite(num(row.get(k))) and np.isfinite(num(row.get(f)))]
    if not evidence: return [],[]
    ranked=sorted(evidence,key=lambda fk:float(row[fk[0]])*weights.get(fk[0],0),reverse=True)
    positives=[f'{f}: {row[f]:.1f}/100; {METRICS[k]} {fmt(k,row[k])}.' for f,k in ranked[:3]]
    weak=sorted(evidence,key=lambda fk:float(row[fk[0]]))[:2]
    risks=[f'{f}: {row[f]:.1f}/100; {METRICS[k]} {fmt(k,row[k])}. This is a relative weakness, not a forecast.' for f,k in weak]
    return positives,risks
