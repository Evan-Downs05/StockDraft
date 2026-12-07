"""Local, free-to-play fantasy league. No Streamlit or network dependencies."""
from datetime import date, timedelta
import math
import numpy as np
import pandas as pd


def snake_order(n, rounds):
    if n not in (4,6,8,10) or rounds not in (3,4,5): raise ValueError('Unsupported league size.')
    return [i for r in range(rounds) for i in (range(n) if r%2==0 else range(n-1,-1,-1))]


def fixtures(n):
    if n<2 or n%2: raise ValueError('Even number of managers required.')
    a=list(range(n)); out=[]
    for _ in range(n-1):
        out.append([(a[i],a[-i-1]) for i in range(n//2)])
        a=[a[0],a[-1],*a[1:-1]]
    return out


def new_league(names, rounds, pool, mode, season, today, slot=0, cpu=True):
    names=[str(x).strip() for x in names]; n=len(names); order=snake_order(n,rounds)
    if len(set(names))!=n or any(not x or len(x)>32 for x in names): raise ValueError('Use distinct manager names, 1–32 characters each.')
    if not 0<=slot<n or mode not in ('real','demo') or season not in ('replay','live'): raise ValueError('Invalid league settings.')
    pool=list(dict.fromkeys(pool))
    if len(pool)<len(order): raise ValueError(f'Need at least {len(order)} distinct stocks.')
    # Prior Friday for week one. Live drafts lock before the next Monday.
    d=date.fromisoformat(str(today)); monday=d-timedelta(days=d.weekday()); latest_friday=monday-timedelta(days=3)
    anchor=latest_friday-timedelta(weeks=n-1) if season=='replay' else monday+timedelta(days=4)
    return dict(names=names,rounds=rounds,pool=pool,order=order,picks=[],mode=mode,season=season,anchor=anchor.isoformat(),slot=slot,cpu=bool(cpu))


def make_pick(league,ticker):
    if len(league['picks'])>=len(league['order']): raise ValueError('Draft is complete.')
    if ticker not in league['pool'] or ticker in league['picks']: raise ValueError('Stock unavailable.')
    league['picks'].append(ticker)


def rosters(league):
    out=[[] for _ in league['names']]
    for i,t in enumerate(league['picks']): out[league['order'][i]].append(t)
    return out


def week_dates(league,week):
    if not 1<=week<len(league['names']): raise ValueError('Invalid week.')
    start=date.fromisoformat(league['anchor'])+timedelta(weeks=week-1)
    return start,start+timedelta(days=7)


def points(stock_return, market_return, drawdown):
    """Decimal returns; 10 points per percentage point, 5 per excess pp.
    Drawdown penalty: 2 points per pp beyond 5%, capped at 20.
    Adjusted close returns include dividend effects, never double-count them.
    """
    if not all(math.isfinite(x) for x in (stock_return,market_return,drawdown)) or drawdown<0: raise ValueError('Invalid return/drawdown.')
    p=1000*stock_return; excess=500*(stock_return-market_return); penalty=min(20,max(0,200*(drawdown-.05)))
    return dict(return_points=p,excess_points=excess,risk_penalty=penalty,points=p+excess-penalty)


def week_scores(prices, symbols, start, end):
    """Use same exact market sessions for each stock; never fill missing marks.
    A Friday holiday uses the last benchmark close in its Monday–Friday week.
    """
    p=prices.copy(); p.index=pd.to_datetime(p.index).normalize(); p=p.sort_index(); p=p.loc[~p.index.duplicated(keep='last')]
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    if 'SPY' not in p: return {}
    m=pd.to_numeric(p.SPY,errors='coerce'); m=m.where(np.isfinite(m)&(m>0)).dropna()
    a=m.loc[start-pd.Timedelta(days=4):start]; b=m.loc[end-pd.Timedelta(days=4):end]
    if a.empty or b.empty: return {}
    dates=m.loc[a.index[-1]:b.index[-1]].index
    if len(dates)<2: return {}
    market=float(m.loc[dates[-1]]/m.loc[dates[0]]-1); out={}
    for t in symbols:
        if t not in p: continue
        s=pd.to_numeric(p[t].reindex(dates),errors='coerce')
        if not np.isfinite(s).all() or (s<=0).any(): continue
        ret=float(s.iloc[-1]/s.iloc[0]-1); dd=float((1-s/s.cummax()).max())
        out[t]=dict(stock_return=ret,market_return=market,drawdown=dd,**points(ret,market,dd))
    return out


def results(league, prices, through, today):
    if len(league['picks'])!=len(league['order']): raise ValueError('Finish the draft first.')
    teams=rosters(league); names=league['names']; table=[dict(Team=n,W=0,L=0,T=0,PF=0.) for n in names]; games=[]
    for w,pairs in enumerate(fixtures(len(names)),1):
        if w>through: break
        a,b=week_dates(league,w)
        # Score only after the ending Friday has passed, even during market holidays.
        if b>=date.fromisoformat(str(today)): break
        scores=week_scores(prices,league['picks'],a,b)
        for i,j in pairs:
            x,y=[[scores.get(t) for t in teams[k]] for k in (i,j)]
            px=sum(v['points'] for v in x) if all(v is not None for v in x) else None
            py=sum(v['points'] for v in y) if all(v is not None for v in y) else None
            if px is not None and py is not None:
                px,py=round(px,2),round(py,2)
                table[i]['PF']+=px; table[j]['PF']+=py
                if px==py: table[i]['T']+=1; table[j]['T']+=1
                elif px>py: table[i]['W']+=1; table[j]['L']+=1
                else: table[j]['W']+=1; table[i]['L']+=1
            games.append(dict(week=w,i=i,j=j,a=px,b=py,scores=scores))
    table.sort(key=lambda r:(r['W']+.5*r['T'],r['PF']),reverse=True)
    return table,games


def demo_prices(league):
    """Explicitly fictional seeded prices for testing gameplay only."""
    start=date.fromisoformat(league['anchor']); dates=pd.bdate_range(start-timedelta(days=7),start+timedelta(weeks=len(league['names'])-1))
    rng=np.random.default_rng(4141); market=rng.normal(.0003,.008,len(dates)); d={'SPY':100*np.cumprod(1+market)}
    for t in sorted(league['picks']): d[t]=100*np.cumprod(1+market+rng.normal(0,.017,len(dates)))
    return pd.DataFrame(d,index=dates)
