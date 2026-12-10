"""Historical adjusted-price research, independent of current accounting ranks."""
from __future__ import annotations
import numpy as np
import pandas as pd

BENCHMARK = 'SPY'


def validate_prices(prices, symbols):
    """Require complete positive observations; never fill missing prices or drop a holding."""
    symbols = list(dict.fromkeys(symbols))
    if not symbols or any(s not in prices.columns for s in symbols):
        raise ValueError('Missing historical price columns: '+', '.join(s for s in symbols if s not in prices.columns))
    p=prices.loc[:,symbols].copy()
    p.index=pd.DatetimeIndex(pd.to_datetime(p.index)).tz_localize(None).normalize()
    p=p.sort_index()
    if p.index.has_duplicates or len(p)<2: raise ValueError('At least two unique price dates are required.')
    p=p.apply(pd.to_numeric,errors='coerce')
    bad=~np.isfinite(p)|(p<=0)
    if bad.any().any():
        raise ValueError('Missing or invalid prices for: '+', '.join(bad.columns[bad.any()])+'. Change the dates or explicitly remove these stocks and rerun.')
    return p


def fixed_path(prices,symbols,benchmark=BENCHMARK,capital=10000.,fee_bps=0.):
    """Equal initial allocations, hold without rebalancing; dividends in adjusted prices."""
    symbols=list(dict.fromkeys(symbols))
    if benchmark in symbols: raise ValueError('Benchmark cannot also be a portfolio holding.')
    if not np.isfinite(capital) or capital<=0 or not 0<=fee_bps<10000: raise ValueError('Invalid capital or trading cost.')
    p=validate_prices(prices,symbols+[benchmark]); rel=p/p.iloc[0]
    # Charge an initial purchase fee. No terminal sale or ongoing fee assumed.
    equity=rel[symbols].mean(axis=1)*capital/(1+fee_bps/10000)
    return pd.DataFrame({'Portfolio':equity,'Benchmark':rel[benchmark]*capital},index=p.index)


def momentum_path(prices,symbols,top_n=3,lookback=3,benchmark=BENCHMARK,capital=10000.,fee_bps=0.,start=None):
    """Month-end strategy; use signal from PRIOR month-end, trade current month-end,
    then hold to next month-end. Costs on gross buy + sell turnover. No look-ahead.
    Input must contain all consecutive monthly observations (calendar month-end labels).
    """
    symbols=list(dict.fromkeys(symbols)); p=validate_prices(prices,symbols+[benchmark]);
    if benchmark in symbols or not 1<=top_n<=len(symbols) or lookback<1: raise ValueError('Invalid strategy settings.')
    if not np.isfinite(capital) or capital<=0 or not 0<=fee_bps<10000: raise ValueError('Invalid capital or fee.')
    periods=p.index.to_period('M')
    if periods.has_duplicates or not periods.equals(pd.period_range(periods[0],periods[-1],freq='M')): raise ValueError('Consecutive month-end prices required.')
    first=lookback+1
    if start is not None:
        valid=np.flatnonzero(p.index>=pd.Timestamp(start))
        if not len(valid): raise ValueError('Start date is outside history.')
        first=max(first,int(valid[0]))
    if first>=len(p)-1: raise ValueError('Not enough monthly history for the lookback and holding period.')
    equity=capital; holdings=pd.Series(0.,index=symbols); cost_rate=fee_bps/10000
    values=[capital]; dates=[p.index[first]]; trades=[]
    for i in range(first,len(p)-1):
        signal=p.iloc[i-1][symbols]/p.iloc[i-1-lookback][symbols]-1
        picks=sorted(symbols,key=lambda s:(-signal[s],s))[:top_n]
        target=pd.Series(0.,index=symbols); target.loc[picks]=1/top_n
        # Solve for post-fee investable value using actual pre-trade holdings.
        # Monotone equation V + fee*sum(abs(target*V-holdings)) = equity.
        lo,hi=0.,equity
        for _ in range(50):
            mid=(lo+hi)/2
            if mid+cost_rate*(target*mid-holdings).abs().sum()>equity: hi=mid
            else: lo=mid
        after=(lo+hi)/2; traded=float((target*after-holdings).abs().sum()); cost=equity-after
        holdings=target*after
        holdings*=p.iloc[i+1][symbols]/p.iloc[i][symbols]
        previous=equity; equity=float(holdings.sum())
        trades.append({'Signal date':p.index[i-1].date().isoformat(),'Trade date':p.index[i].date().isoformat(),'End date':p.index[i+1].date().isoformat(),'Selected stocks':', '.join(picks),'Gross turnover':traded/previous,'Cost':cost,'Net return':equity/previous-1})
        dates.append(p.index[i+1]); values.append(equity)
    out=pd.DataFrame({'Portfolio':values,'Benchmark':p.loc[dates,benchmark]/p.loc[dates[0],benchmark]*capital},index=dates)
    return out,pd.DataFrame(trades)


def metrics(curve,periods_per_year=252,initial=None):
    """Risk measures reflect observation frequency, not intraperiod fluctuations."""
    if len(curve)<2: raise ValueError('Two observations required.')
    initial=float(curve.Benchmark.iloc[0] if initial is None else initial)
    years=(curve.index[-1]-curve.index[0]).days/365.2425
    results={}
    for col in curve:
        s=curve[col]; r=s.pct_change(fill_method=None).dropna()
        if col=='Portfolio':
            # Fold initial purchase fee into first observed return for risk calculations.
            r.iloc[0]=s.iloc[1]/initial-1
        drawdown=s/s.cummax().clip(lower=initial)-1
        results[col]={'Total return':s.iloc[-1]/initial-1,'CAGR':(s.iloc[-1]/initial)**(1/years)-1 if years>=1 else np.nan,'Annualized volatility':r.std(ddof=1)*np.sqrt(periods_per_year) if len(r)>=2 else np.nan,'Max drawdown':drawdown.min(),'Ending value':s.iloc[-1]}
    return pd.DataFrame(results)


def monthly_prices(daily):
    """Use the same final trading session for each stock in a month, never per-stock last valid."""
    p=daily.sort_index(); out=p.groupby(p.index.to_period('M')).tail(1).copy()
    out.index=out.index.to_period('M').to_timestamp('M')
    return out


def yahoo_prices(symbols,start,end):
    """One price-only download, no currency/fundamental queries. End is inclusive."""
    import yfinance as yf
    symbols=list(dict.fromkeys(symbols)); end=pd.Timestamp(end)+pd.Timedelta(days=1)
    data=yf.download(symbols,start=str(pd.Timestamp(start).date()),end=str(end.date()),interval='1d',auto_adjust=True,actions=False,threads=4,progress=False,timeout=15)
    if data is None or data.empty: raise ValueError('Yahoo returned no historical prices. Try again later; no simulated prices substituted.')
    if isinstance(data.columns,pd.MultiIndex):
        if 'Close' in data.columns.get_level_values(0): p=data['Close'].copy()
        elif 'Close' in data.columns.get_level_values(1): p=data.xs('Close',axis=1,level=1).copy()
        else: raise ValueError('Yahoo returned no adjusted close series.')
    elif 'Close' in data.columns and len(symbols)==1: p=data[['Close']].rename(columns={'Close':symbols[0]})
    else: raise ValueError('Unexpected Yahoo historical data format.')
    p.index=pd.DatetimeIndex(p.index).tz_localize(None).normalize()
    if BENCHMARK not in p or p[BENCHMARK].dropna().empty: raise ValueError('Benchmark history unavailable.')
    # SPY defines US market sessions. Do not interpolate missing stock values.
    if (p[BENCHMARK].isna() & p.drop(columns=[BENCHMARK]).notna().any(axis=1)).any():
        raise ValueError('Benchmark missing on dates with stock prices; rerun rather than silently dropping sessions.')
    p=p.loc[p[BENCHMARK].notna()]
    return validate_prices(p,symbols)
