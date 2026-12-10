"""Yahoo Finance adapter; collect small batches or use CLI snapshot."""
from __future__ import annotations
import argparse
import time
from pathlib import Path
from threading import RLock
from datetime import datetime,timezone
import pandas as pd
import numpy as np
from engine import EXCLUDED, annual_rows, calculate, price_metrics, num, currency_code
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

# Yahoo's formatted annual DataFrames discard currencyCode. Use a narrow Yahoo
# timeseries lookup only when the ordinary quote metadata lacks reporting currency.
_CURRENCY_SERIES = ('annualTotalRevenue','annualTotalAssets','annualOperatingCashFlow')

def statement_currency_from_payload(payload, fiscal_date, reject_conflict=False):
    """Require explicit, consistent currency evidence for all three statements."""
    evidence={key:set() for key in _CURRENCY_SERIES}
    for result in (payload.get('timeseries') or {}).get('result') or []:
        for key in _CURRENCY_SERIES:
            for item in result.get(key) or []:
                if str(item.get('asOfDate')) != str(fiscal_date): continue
                code=currency_code(item.get('currencyCode'))
                if code: evidence[key].add(code)
    codes=set().union(*evidence.values())
    if len(codes)>1 and reject_conflict: raise ValueError('Conflicting annual statement currency codes')
    return next(iter(codes)) if len(codes)==1 and all(evidence.values()) else None

def lookup_statement_currency(ticker, symbol, fiscal_date):
    from urllib.parse import urlencode,quote
    # The same authenticated Yahoo transport used by yfinance's fundamentals scraper.
    start=int((pd.Timestamp(fiscal_date,tz='UTC')-pd.Timedelta(days=400)).timestamp())
    end=int((pd.Timestamp.now(tz='UTC')+pd.Timedelta(days=1)).timestamp())
    url='https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/'+quote(symbol,safe='')+'?'+urlencode({'symbol':symbol,'type':','.join(_CURRENCY_SERIES),'period1':start,'period2':end})
    response=ticker._data.cache_get(url=url,timeout=10)
    if response.status_code==429: raise RuntimeError('Yahoo rate limit (429)')
    response.raise_for_status()
    return statement_currency_from_payload(response.json(),fiscal_date,reject_conflict=True)

# Dated, source-backed metadata only. These are not hardcoded financial amounts.
# Each entry is from a Yahoo Finance income-statement page explicitly labelled
# Currency in USD; the second URL, when present, also confirms USD trading units.
# Live API currency evidence always takes precedence; never use for other tickers.
REFERENCE_CHECKED = '2026-12-10'
REFERENCE_VALID_DAYS = 60
PUBLIC_CURRENCY_REFERENCE = {
    'AAPL': ('https://finance.yahoo.com/quote/AAPL/financials/?p=AAPL', 'https://finance.yahoo.com/quote/AAPL/history/'),
    'MSFT': ('https://finance.yahoo.com/quote/MSFT/financials/', 'https://finance.yahoo.com/quote/MSFT/history/'),
    'NVDA': ('https://finance.yahoo.com/quote/NVDA/financials/?p=NVDA', 'https://finance.yahoo.com/quote/NVDA/history/'),
    'CRM': ('https://finance.yahoo.com/quote/CRM/financials/', 'https://finance.yahoo.com/quote/CRM/financials/'),
    'JNJ': ('https://finance.yahoo.com/quote/JNJ/financials/', 'https://ca.finance.yahoo.com/quote/JNJ/history/'),
    'LLY': ('https://finance.yahoo.com/quote/LLY/financials/', 'https://finance.yahoo.com/quote/LLY/history/'),
    'ABT': ('https://finance.yahoo.com/quote/ABT/financials/', 'https://uk.finance.yahoo.com/quote/ABT/financials/'),
    'CAT': ('https://finance.yahoo.com/quote/CAT/financials/', 'https://ca.finance.yahoo.com/quote/CAT/history/'),
    'XOM': ('https://finance.yahoo.com/quote/XOM/financials/', 'https://finance.yahoo.com/quote/XOM/history/?p=XOM'),
    'CVX': ('https://finance.yahoo.com/quote/CVX/financials/', 'https://ca.finance.yahoo.com/quote/CVX/history/'),
    'EOG': ('https://finance.yahoo.com/quote/EOG/financials/', 'https://ca.finance.yahoo.com/quote/EOG/history/'),
    'WMT': ('https://finance.yahoo.com/quote/WMT/financials/', 'https://finance.yahoo.com/quote/WMT/financials/'),
    'HD': ('https://finance.yahoo.com/quote/HD/financials/', 'https://ca.finance.yahoo.com/quote/HD/financials/'),
    'MCD': ('https://finance.yahoo.com/quote/MCD/financials/', 'https://finance.yahoo.com/quote/MCD/history/?p=MCD'),
    'TSLA': ('https://finance.yahoo.com/quote/TSLA/financials/', 'https://ca.finance.yahoo.com/quote/TSLA/financials/'),
    'PG': ('https://ca.finance.yahoo.com/quote/PG/financials/', 'https://ca.finance.yahoo.com/quote/PG/financials/'),
    'KO': ('https://finance.yahoo.com/quote/KO/financials/', 'https://finance.yahoo.com/quote/KO/financials/'),
    'NEE': ('https://finance.yahoo.com/quote/NEE/financials/', 'https://finance.yahoo.com/quote/NEE/financials/'),
    'DUK': ('https://finance.yahoo.com/quote/DUK/financials/', 'https://finance.yahoo.com/quote/DUK/financials/'),
    'VZ': ('https://finance.yahoo.com/quote/VZ/financials/', 'https://finance.yahoo.com/quote/VZ/financials/'),
    'AMZN': ('https://finance.yahoo.com/quote/AMZN/financials/?p=AMZN', 'https://finance.yahoo.com/quote/AMZN/financials/?p=AMZN'),
    'GOOGL': ('https://finance.yahoo.com/quote/GOOGL/financials/', None),
    'META': ('https://finance.yahoo.com/quote/META/financials/', None),
    'WM': ('https://finance.yahoo.com/quote/WM/financials/', None),
    'PEP': ('https://finance.yahoo.com/quote/PEP/financials/', None),
}
# Mix sectors in the first group, not five technology stocks.
REFERENCE_STARTER = ['AAPL','JNJ','CAT','XOM','WMT','NEE','VZ','MSFT','ABT','PG','CVX','HD','DUK','NVDA','MCD','LLY','KO','CRM','EOG','AMZN','TSLA','GOOGL','META','WM','PEP']

def public_currency_reference(symbol, now=None):
    now=pd.Timestamp.now(tz='UTC') if now is None else pd.Timestamp(now)
    checked=pd.Timestamp(REFERENCE_CHECKED).date()
    if not 0 <= (now.date()-checked).days <= REFERENCE_VALID_DAYS: return (None,None)
    return PUBLIC_CURRENCY_REFERENCE.get(str(symbol).upper(),(None,None))

def reference_source(url):
    return f'Yahoo public-page reference ({REFERENCE_CHECKED}): {url}'

def quote_currency_value(value):
    if isinstance(value,dict): value=value.get('raw') or value.get('fmt')
    return value

def recover_reference_currency_rows(frame):
    """Recover already collected real records with dated Yahoo reference metadata.
    Recompute currency-dependent ratios from the stored statements, not fabricated data.
    Never upgrade a confirmed conflict or a record lacking underlying values.
    """
    import json
    import re
    if frame is None or frame.empty: return frame
    d=frame.copy()
    for idx,row in d.iterrows():
        if row.get('source')!='Yahoo Finance': continue
        pc=currency_code(row.get('currency')); fc=currency_code(row.get('financial_currency'))
        if pc and fc: continue
        if re.search(r'conflict|confirmed mismatch|unsupported currency unit',str(row.get('currency_issue','')),re.I): continue
        if any(str(row.get(k,'')).strip() in ('GBp','ZAc','ILa','GBX','ZAC','ILA') for k in ('currency','financial_currency')): continue
        f_url,p_url=public_currency_reference(row.get('ticker'))
        if not f_url or (pc and pc!='USD') or (fc and fc!='USD') or (not pc and not p_url): continue
        try:
            annual=json.loads(row['history_json'])
            if not annual or str(annual[0]['date'])!=str(row['fiscal_date']) or not (num(row.get('price'))>0 and num(row.get('market_cap'))>0): continue
            market={k:num(row.get(k)) for k in ('price','market_cap','volatility','max_drawdown','beta','return_1y','dividend_yield')}
            market.update(currency='USD',financial_currency='USD')
            updated=calculate(annual,market)
            if not updated.get('currency_match'): continue
        except (ValueError,TypeError,KeyError,IndexError,ArithmeticError): continue
        for key,val in updated.items():
            if key in d.columns: d.at[idx,key]=val
        for key,val in {'currency':'USD','financial_currency':'USD','currency_match':True,'currency_issue':'',
            'price_currency_source':row.get('price_currency_source') if pc else reference_source(p_url),
            'financial_currency_source':row.get('financial_currency_source') if fc else reference_source(f_url)}.items():
            d.at[idx,key]=val
    return d

def resolve_currencies(ticker,symbol,info,fiscal_date):
    from auto_collect import throttled
    currency=currency_code(quote_currency_value(info.get('currency')))
    fc=currency_code(quote_currency_value(info.get('financialCurrency')))
    price_source='Yahoo quote' if currency else 'Unavailable'
    financial_source='Yahoo quote' if fc else 'Unavailable'
    issue=[]
    if any(str(quote_currency_value(info.get(k))).strip() in ('GBp','ZAc','ILa','GBX','ZAC','ILA') for k in ('currency','financialCurrency')):
        return currency,fc,price_source,financial_source,'Unsupported currency unit'
    # Use the history metadata already loaded with the price series first.
    # On metadata failure a dated public-page reference is available for exact symbols.
    f_url,p_url=public_currency_reference(symbol)
    if not currency:
        try:
            raw=quote_currency_value(ticker.get_history_metadata().get('currency'))
            if str(raw).strip() in ('GBp','ZAc','ILa','GBX','ZAC','ILA'):
                return None,fc,price_source,financial_source,'Unsupported currency unit'
            currency=currency_code(raw)
            if currency: price_source='Yahoo price history'
        except Exception as exc:
            if not p_url and (throttled(exc) or throttled(type(exc).__name__)): raise
            issue.append('Price currency lookup: '+type(exc).__name__)
    if not currency and p_url:
        currency='USD'; price_source=reference_source(p_url)
    if not fc and f_url:
        fc='USD'; financial_source=reference_source(f_url)
    if not fc:
        try:
            fc=lookup_statement_currency(ticker,symbol,fiscal_date)
            if fc: financial_source='Yahoo annual statement currencyCode'
        except Exception as exc:
            if throttled(exc) or throttled(type(exc).__name__): raise
            issue.append('Statement currency lookup: '+type(exc).__name__+': '+str(exc)[:160])
    if not currency or not fc: issue.append('Currency metadata missing or unverified')
    elif currency!=fc: issue.append(f'Confirmed mismatch: {currency} vs {fc}')
    return currency,fc,price_source,financial_source,'; '.join(issue)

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
            hist=t.history(period='1y',auto_adjust=False,actions=True,timeout=15)
            market=price_metrics(hist,benchmark); market.update(market_cap=num(info.get('marketCap')))
            annual=annual_rows(t.get_income_stmt(freq='yearly'),t.get_balance_sheet(freq='yearly'),t.get_cash_flow(freq='yearly'))
            if not annual: raise ValueError('No matched annual statement dates')
            if not np.isfinite(num(annual[0]['revenue'])): raise ValueError('Latest annual revenue missing')
            if not np.isfinite(num(market.get('price'))) or num(market.get('price'))<=0: raise ValueError('No positive usable closing price')
            currency,fc,ps,fs,currency_issue=resolve_currencies(t,s,info,annual[0]['date'])
            market.update(currency=currency,financial_currency=fc)
            record=calculate(annual,market)
            rows.append(dict(ticker=s,name=info.get('longName') or info.get('shortName') or s,sector=sector,industry=info.get('industry') or 'Unknown',source='Yahoo Finance',business_summary=str(info.get('longBusinessSummary') or '')[:4000],currency=currency,financial_currency=fc,price_currency_source=ps,financial_currency_source=fs,currency_issue=currency_issue,price_date=market.get('price_date',''),collected_at=datetime.now(timezone.utc).isoformat(),**forecast_fields(info,datetime.now(timezone.utc).isoformat()),**record))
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
