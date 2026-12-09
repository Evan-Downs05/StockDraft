"""Yahoo Finance adapter; collect small batches or use CLI snapshot."""
from __future__ import annotations
import argparse
import time
from pathlib import Path
from threading import RLock
from datetime import datetime,timezone
import pandas as pd
import numpy as np
from engine import EXCLUDED, annual_rows, calculate, price_metrics, num
from draft_board import forecast_fields
ROOT=Path(__file__).resolve().parent

def tickers():
    return pd.read_csv(ROOT/'tickers.csv')['ticker'].astype(str).tolist()

def parse_tickers(text):
    import re
    return list(dict.fromkeys(t for t in re.split(r'[\s,;]+',text.upper().strip()) if re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}',t) and t not in EXCLUDED))

_benchmark_lock=RLock()
_benchmark=None
_benchmark_at=0.

def benchmark_returns(yf):
    """Reuse valid SPY history across groups; failed lookups are not cached."""
    global _benchmark,_benchmark_at
    with _benchmark_lock:
        if _benchmark is not None and time.monotonic()-_benchmark_at<3600:
            return _benchmark.copy()
        h=yf.Ticker('SPY').history(period='1y',auto_adjust=False,actions=True,timeout=15)
        returns=h['Adj Close'].pct_change(fill_method=None).dropna()
        if len(returns)<180: raise ValueError('Insufficient SPY history')
        _benchmark=returns.copy(); _benchmark_at=time.monotonic()
        return returns

def collect(symbols,progress=None,delay=.35):
    import yfinance as yf
    from auto_collect import throttled
    rows=[]; errors=[]
    try:
        benchmark=benchmark_returns(yf)
    except Exception as e:
        benchmark=None; errors.append({'ticker':'SPY','issue':f'Benchmark unavailable: {type(e).__name__}: {e}'})
        if throttled(e) or throttled(type(e).__name__):
            return pd.DataFrame(),pd.DataFrame(errors,columns=['ticker','issue'])
    symbols=list(dict.fromkeys(s.upper() for s in symbols if s.upper() not in EXCLUDED))
    for i,s in enumerate(symbols):
        if progress: progress(i,len(symbols),s)
        try:
            t=yf.Ticker(s); info=t.get_info()
            if not info or info.get('quoteType') not in ('EQUITY',None): raise ValueError('Not a supported equity or metadata unavailable')
            sector=info.get('sector') or 'Unknown'
            if sector.lower() in ('financial services','financials','real estate'): raise ValueError('Banks, insurers and real estate excluded in V1; need sector-specific accounting')
            currency=info.get('currency'); fc=info.get('financialCurrency')
            hist=t.history(period='1y',auto_adjust=False,actions=True,timeout=15)
            market=price_metrics(hist,benchmark); market.update(market_cap=num(info.get('marketCap')),currency=currency,financial_currency=fc)
            annual=annual_rows(t.get_income_stmt(freq='yearly'),t.get_balance_sheet(freq='yearly'),t.get_cash_flow(freq='yearly'))
            if not annual: raise ValueError('No matched annual statement dates')
            if not np.isfinite(num(annual[0]['revenue'])): raise ValueError('Latest annual revenue missing')
            if not np.isfinite(num(market.get('price'))) or num(market.get('price'))<=0: raise ValueError('No positive usable closing price')
            record=calculate(annual,market)
            rows.append(dict(ticker=s,name=info.get('longName') or info.get('shortName') or s,sector=sector,industry=info.get('industry') or 'Unknown',source='Yahoo Finance',business_summary=str(info.get('longBusinessSummary') or '')[:4000],currency=currency,financial_currency=fc,price_date=market.get('price_date',''),collected_at=datetime.now(timezone.utc).isoformat(),**forecast_fields(info,datetime.now(timezone.utc).isoformat()),**record))
        except Exception as e:
            msg=f'{type(e).__name__}: {e}'[:500]; errors.append({'ticker':s,'issue':msg})
            if throttled(msg):
                errors.extend({'ticker':x,'issue':'Not attempted: Yahoo rate limit; retry later'} for x in symbols[i+1:]); break
        if delay: time.sleep(delay)
    if progress: progress(len(symbols),len(symbols),'Finished')
    return pd.DataFrame(rows),pd.DataFrame(errors,columns=['ticker','issue'])

def main():
    p=argparse.ArgumentParser(); p.add_argument('--limit',type=int,default=25); p.add_argument('--offset',type=int,default=0); p.add_argument('--symbols'); p.add_argument('--output',default='financial_snapshot.csv'); p.add_argument('--delay',type=float,default=.5); a=p.parse_args()
    symbols=parse_tickers(a.symbols) if a.symbols else tickers()[a.offset:a.offset+a.limit]
    out=Path(a.output); new,err=collect(symbols,lambda i,n,s:print(f'{i}/{n} {s}',flush=True),a.delay)
    if not new.empty:
        old=pd.read_csv(out) if out.exists() else pd.DataFrame(); combined=pd.concat([old,new],ignore_index=True).drop_duplicates('ticker',keep='last'); combined.to_csv(out,index=False); print(f'Saved {len(combined)} rows to {out}')
    else: print('No new data; existing snapshot unchanged.')
    err.to_csv(out.with_name(out.stem+'_errors.csv'),index=False)
    print(f'{len(new)} collected, {len(err)} issues; inspect error file.')
if __name__=='__main__': main()
