"""StockDraft V4: deterministic, USD-only paper-trading ledger. No broker access."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime, timezone, date
import json, math, re
import pandas as pd
import numpy as np

START_CASH = 100_000
MAX_TRADES = 5000
MAX_SYMBOLS = 1000


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def cents(value):
    try:
        v=Decimal(str(value))
        if not v.is_finite() or v <= 0 or v > Decimal('1000000000'): raise ValueError('Invalid price or cash amount.')
        n=int((v*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
        if n<=0: raise ValueError('Price rounds to zero cents.')
        return n
    except (InvalidOperation, TypeError, OverflowError):
        raise ValueError('Invalid price or cash amount.')


def positive_int(x, maximum=10**9):
    if isinstance(x,bool) or not isinstance(x,int) or not 1<=x<=maximum:
        raise ValueError('Enter a positive whole number within the supported range.')
    return x


def symbol(t, mode):
    if not isinstance(t,str) or not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}',t): raise ValueError('Invalid symbol.')
    if (t.startswith('DEMO')) != (mode=='demo'): raise ValueError('Real and fictional portfolios cannot be mixed.')
    return t


def stamp(s):
    dt=datetime.fromisoformat(s)
    if dt.tzinfo is None: raise ValueError('Timestamp must contain a time zone.')
    return dt


def quote_date(s,mode):
    if mode=='demo' and s=='Fictional': return s
    d=date.fromisoformat(s)
    if d>datetime.now(timezone.utc).date(): raise ValueError('Future quote date.')
    return d.isoformat()


def new_book(mode='real', initial=START_CASH):
    if mode not in ('real','demo'): raise ValueError('Invalid portfolio mode.')
    amount=cents(initial)
    return {'version':1,'mode':mode,'initial_cents':amount,'trades':[],'watchlist':[],'quotes':{},'marks':[{'time':now(),'equity_cents':amount}]}


def ledger(book):
    """Replay using integer cash cents and proportional weighted-average cost basis."""
    cash=book['initial_cents']; holdings={}; realized=0
    for t in book['trades']:
        s=t['ticker']; qty=positive_int(t['shares']); p=positive_int(t['price_cents'],10**11); amount=qty*p
        h=holdings.get(s,{'shares':0,'basis_cents':0})
        if t['side']=='BUY':
            if amount>cash: raise ValueError('Insufficient virtual cash.')
            cash-=amount; holdings[s]={'shares':h['shares']+qty,'basis_cents':h['basis_cents']+amount}
        elif t['side']=='SELL':
            if qty>h['shares']: raise ValueError('Cannot sell more shares than you own.')
            basis=h['basis_cents'] if qty==h['shares'] else int((Decimal(h['basis_cents'])*qty/h['shares']).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
            cash+=amount; realized+=amount-basis
            if qty==h['shares']: holdings.pop(s,None)
            else: holdings[s]={'shares':h['shares']-qty,'basis_cents':h['basis_cents']-basis}
        else: raise ValueError('Unknown trade side.')
    return cash,holdings,realized


def put_quote(book,ticker,price,asof):
    ticker=symbol(ticker,book['mode']); asof=quote_date(asof,book['mode']); p=cents(price)
    old=book['quotes'].get(ticker)
    if not old or asof>=old['date']:
        book['quotes'][ticker]={'cents':p,'date':asof}


def sync_quotes(book,frame):
    """Only store held/watched stocks; a newer price date always wins."""
    if frame.empty: return
    _,held,_=ledger(book); wanted=set(held)|set(book['watchlist'])
    for _,r in frame.iterrows():
        t=r.get('ticker'); expected='FICTIONAL DEMO' if book['mode']=='demo' else 'Yahoo Finance'
        if t not in wanted or r.get('source')!=expected or r.get('currency')!='USD': continue
        try:
            d=quote_date(r.get('price_date'),book['mode'])
            if t not in book['quotes'] or d>book['quotes'][t]['date']: put_quote(book,t,r.get('price'),d)
        except (ValueError,TypeError): pass


def trade(book,ticker,side,shares,price,asof):
    ticker=symbol(ticker,book['mode']); qty=positive_int(shares); p=cents(price); asof=quote_date(asof,book['mode'])
    if book['mode']=='real' and (datetime.now(timezone.utc).date()-date.fromisoformat(asof)).days>7:
        raise ValueError('Quote is older than 7 calendar days. Refresh prices before trading.')
    if len(book['trades'])>=MAX_TRADES: raise ValueError('Trade limit reached; export your portfolio.')
    t={'ticker':ticker,'side':side,'shares':qty,'price_cents':p,'price_date':asof,'time':now()}
    candidate={**book,'trades':book['trades']+[t]}
    ledger(candidate) # reject invalid trades atomically
    book['trades'].append(t); put_quote(book,ticker,price,asof)
    record_mark(book)
    return t


def toggle_watch(book,t):
    t=symbol(t,book['mode'])
    if t in book['watchlist']: book['watchlist'].remove(t)
    else:
        if len(book['watchlist'])>=MAX_SYMBOLS: raise ValueError('Watchlist is full.')
        book['watchlist'].append(t)


def valuation(book,frame=None):
    cash,holdings,realized=ledger(book); rows=[]; missing=[]
    lookup={} if frame is None or frame.empty else frame.drop_duplicates('ticker').set_index('ticker').to_dict('index')
    for t,h in holdings.items():
        q=book['quotes'].get(t); r=lookup.get(t,{})
        if not q: missing.append(t); continue
        val=h['shares']*q['cents']; stale=book['mode']=='real' and (datetime.now(timezone.utc).date()-date.fromisoformat(q['date'])).days>7
        row={'Ticker':t,'Company':r.get('name',t),'Sector':r.get('sector','Unknown'),'Shares':h['shares'],'Avg cost ($)':h['basis_cents']/h['shares']/100,'Price ($)':q['cents']/100,'Quote date':q['date'],'Stale':stale,'Market value ($)':val/100,'Unrealized P/L ($)':(val-h['basis_cents'])/100,'Cost ($)':h['basis_cents']/100}
        for key in ('match_score','quality_score','value_score','beta','dividend_yield'):
            try: n=float(r.get(key)); row[key]=n if math.isfinite(n) else np.nan
            except (TypeError,ValueError): row[key]=np.nan
        rows.append(row)
    df=pd.DataFrame(rows); invested=sum(r['Market value ($)'] for r in rows); equity=cash/100+invested if not missing else None
    return {'cash':cash/100,'holdings':df,'realized':realized/100,'equity':equity,'invested':invested,'missing':missing,'return':None if equity is None else equity/(book['initial_cents']/100)-1,'unrealized':None if missing else sum(r['Unrealized P/L ($)'] for r in rows)}


def record_mark(book):
    v=valuation(book)
    if v['equity'] is not None:
        book['marks'].append({'time':now(),'equity_cents':round(v['equity']*100)})
        book['marks']=book['marks'][-5000:]


def allocation_stats(v):
    d=v['holdings']; equity=v['equity']; result={}
    if d.empty or not equity or equity<=0: return result
    w=d['Market value ($)']/equity; total=w.sum()
    result['sectors']=d.groupby('Sector')['Market value ($)'].sum()/equity
    result['largest']=float(w.max()); result['concentration']=float((w/total).pow(2).sum())
    for metric in ('match_score','quality_score','value_score','beta','dividend_yield'):
        ok=d[metric].notna(); covered=float(w[ok].sum()/total)
        result[metric+'_coverage']=covered
        # Only show portfolio beta/income on full invested coverage; score means explicitly exclude cash.
        if covered>=1-1e-8:
            result[metric]=float((d.loc[ok,metric]*w[ok]).sum()/(total if metric.endswith('_score') else 1))
        else: result[metric]=None
    result['annual_income']=None if result['dividend_yield'] is None else result['dividend_yield']*equity
    return result


def history_risk(prices,weights,cash_weight,annual_rf=0.0):
    """Hypothetical daily rebalanced current allocation, adjusted closes, common dates only."""
    if not weights or 'SPY' not in prices or any(t not in prices for t in weights): raise ValueError('Missing benchmark or holding prices.')
    cols=list(dict.fromkeys([*weights,'SPY']))
    p=prices[cols].dropna().sort_index(); p=p.loc[(p>0).all(axis=1)]
    r=p.pct_change(fill_method=None).dropna()
    if len(r)<60: raise ValueError('At least 60 overlapping daily returns required.')
    if abs(sum(weights.values())+cash_weight-1)>1e-6 or cash_weight<0 or any(v<0 for v in weights.values()): raise ValueError('Invalid allocation.')
    rf_daily=(1+annual_rf)**(1/252)-1
    port=sum(r[t]*w for t,w in weights.items()) # idle cash earns zero in simulator
    bench=r['SPY']; std=port.std(); curve=pd.DataFrame({'Current allocation':(1+port).cumprod()*100,'SPY':(1+bench).cumprod()*100})
    initial=pd.DataFrame({'Current allocation':[100.],'SPY':[100.]},index=[p.index[0]])
    curve=pd.concat([initial,curve])
    return {'curve':curve,'volatility':float(std*np.sqrt(252)),'sharpe':float((port.mean()-rf_daily)/std*np.sqrt(252)) if std>0 else None,'beta':float(port.cov(bench)/bench.var()) if bench.var()>0 else None,'drawdown':float((curve['Current allocation']/curve['Current allocation'].cummax()-1).min()),'return':float(curve['Current allocation'].iloc[-1]/100-1),'benchmark_return':float(curve.SPY.iloc[-1]/100-1),'days':len(r)}


def export_book(book): return json.dumps(book,indent=2,allow_nan=False).encode()


def import_book(blob,mode):
    if len(blob)>5_000_000: raise ValueError('Portfolio file too large.')
    b=json.loads(blob)
    if not isinstance(b,dict) or b.get('version')!=1 or b.get('mode')!=mode: raise ValueError('Wrong portfolio file version or dataset mode.')
    initial=positive_int(b['initial_cents'],10**11); out=new_book(mode,initial/100); out['marks']=[]
    trades=b['trades']; watch=b['watchlist']; quotes=b['quotes']; marks=b['marks']
    if not isinstance(trades,list) or len(trades)>MAX_TRADES or not isinstance(watch,list) or len(watch)>MAX_SYMBOLS or not isinstance(quotes,dict) or len(quotes)>MAX_SYMBOLS or not isinstance(marks,list) or len(marks)>5000: raise ValueError('Invalid portfolio file structure.')
    prev=None
    for t in trades:
        s=symbol(t['ticker'],mode); dt=stamp(t['time']); d=quote_date(t['price_date'],mode)
        if prev and dt<prev: raise ValueError('Trades out of chronological order.')
        if t['side'] not in ('BUY','SELL'): raise ValueError('Invalid trade side.')
        if mode=='real' and not 0<=(dt.date()-date.fromisoformat(d)).days<=7: raise ValueError('Trade quote date inconsistent with trade date.')
        out['trades'].append({'ticker':s,'side':t['side'],'shares':positive_int(t['shares']),'price_cents':positive_int(t['price_cents'],10**11),'price_date':d,'time':t['time']}); prev=dt
    ledger(out)
    out['watchlist']=list(dict.fromkeys(symbol(t,mode) for t in watch))
    for s,q in quotes.items():
        symbol(s,mode); put_quote(out,s,positive_int(q['cents'],10**11)/100,quote_date(q['date'],mode))
    # Ensure historical cost/last trade prices are available even if the export omitted marks.
    for t in out['trades']: put_quote(out,t['ticker'],t['price_cents']/100,t['price_date']) if t['ticker'] not in out['quotes'] or t['price_date']>out['quotes'][t['ticker']]['date'] else None
    prev=None
    for m in marks:
        dt=stamp(m['time']); val=m['equity_cents']
        if prev and dt<prev or isinstance(val,bool) or not isinstance(val,int) or val<0: raise ValueError('Invalid saved value history.')
        out['marks'].append({'time':m['time'],'equity_cents':val}); prev=dt
    return out
