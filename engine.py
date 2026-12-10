"""StockDraft V1: accounting metrics and transparent scoring. No network on import."""
from __future__ import annotations
import json
import math
import re
from datetime import datetime, timezone
import numpy as np
import pandas as pd

EXCLUDED = {'CROX', 'MKSI', 'MKS', 'MKS.L', 'APA'}  # conservative pending confirmation
FACTORS = {
    'Valuation': {'pe': -1, 'ev_ebitda': -1, 'fcf_yield': 1, 'earnings_yield': 1},
    'Profitability': {'roa': 1, 'roe': 1, 'roic': 1, 'operating_margin': 1, 'gross_margin': 1},
    'Growth': {'revenue_growth': 1, 'eps_growth': 1, 'revenue_cagr': 1, 'fcf_growth': 1},
    'Financial strength': {'current_ratio': 1, 'debt_equity': -1, 'interest_coverage': 1, 'debt_assets': -1},
    'Earnings quality': {'cash_conversion': 1, 'accruals': -1, 'piotroski': 1},
    'Stability': {'volatility': -1, 'max_drawdown': -1, 'beta_abs': -1},
    'Dividends': {'dividend_yield': 1, 'dividend_coverage': 1},
}
DEFAULT_WEIGHTS = dict(zip(FACTORS, [20, 20, 20, 15, 10, 10, 5]))
PERCENT = {'fcf_yield','earnings_yield','roa','roe','roic','operating_margin','gross_margin','net_margin','revenue_growth','eps_growth','revenue_cagr','fcf_growth','debt_assets','accruals','volatility','max_drawdown','dividend_yield','return_1y','fcf_margin','dupont_roe'}
METRICS = {
 'pe':'P/E (annual earnings)', 'ev_ebitda':'EV/EBITDA (annual)', 'fcf_yield':'FCF yield', 'earnings_yield':'Earnings yield', 'pb':'Price/book',
 'roa':'ROA', 'roe':'ROE', 'roic':'ROIC (estimated)', 'operating_margin':'Operating margin', 'gross_margin':'Gross margin', 'net_margin':'Net margin', 'fcf_margin':'FCF margin',
 'revenue_growth':'Revenue growth YoY', 'eps_growth':'Diluted EPS growth YoY', 'revenue_cagr':'Revenue CAGR (2-year)', 'fcf_growth':'FCF growth YoY',
 'current_ratio':'Current ratio', 'debt_equity':'Debt/equity', 'interest_coverage':'Interest coverage', 'debt_assets':'Debt/assets', 'asset_turnover':'Asset turnover', 'equity_multiplier':'Equity multiplier', 'dupont_roe':'DuPont ROE',
 'cash_conversion':'Operating cash flow/net income', 'accruals':'Accruals/assets', 'piotroski':'Piotroski F-score',
 'volatility':'Annualized volatility', 'max_drawdown':'Maximum drawdown (magnitude)', 'beta':'Beta vs SPY', 'beta_abs':'Absolute beta', 'return_1y':'1-year adjusted return',
 'dividend_yield':'Trailing cash dividend yield', 'dividend_coverage':'FCF/dividends paid', 'dividend_payout':'Dividend payout (cash/earnings)',
}
METRIC_KEYS = list(dict.fromkeys(m for group in FACTORS.values() for m in group))

def num(x):
    try:
        x=float(x)
        return x if math.isfinite(x) else np.nan
    except (ValueError, TypeError, OverflowError): return np.nan

def validated_weights(active, profile=None):
    """The persistent model state, never transient widget values, is the scoring input."""
    for candidate in (active, profile, DEFAULT_WEIGHTS):
        if not isinstance(candidate, dict) or not set(FACTORS).issubset(candidate):
            continue
        raw = {k:num(candidate[k]) for k in FACTORS}
        if not all(np.isfinite(v) and 0 <= v <= 100 for v in raw.values()):
            continue
        w = {k:int(round(v)) for k,v in raw.items()}
        if sum(w.values()) > 0:
            return w
    return DEFAULT_WEIGHTS.copy()


def ratio(a,b,positive=True):
    a,b=num(a),num(b)
    return a/b if np.isfinite(a) and np.isfinite(b) and (b>0 if positive else b!=0) else np.nan

def avg(a,b):
    return (a+b)/2 if np.isfinite(a) and np.isfinite(b) else np.nan

def growth(a,b): return ratio(a,b)-1 if np.isfinite(num(a)) and num(b)>0 else np.nan

def norm(s): return re.sub(r'[^a-z0-9]', '', str(s).lower())

def clean_statement(df):
    if df is None or df.empty: return {}
    out={}
    for col in df.columns:
        try: d=pd.Timestamp(col).date().isoformat()
        except Exception: continue
        if d=='NaT': continue
        out[d]={norm(k):num(v) for k,v in df[col].items()}
    return out

def get(row,*keys):
    for key in keys:
        v=num(row.get(norm(key)))
        if np.isfinite(v): return v
    return np.nan

def annual_rows(income,balance,cash):
    """Match fiscal dates exactly; omit incomplete years, never mix periods."""
    i,b,c=map(clean_statement,(income,balance,cash))
    out=[]
    for d in sorted(i.keys() & b.keys() & c.keys(),reverse=True)[:4]:
        x,y,z=i[d],b[d],c[d]
        row={'date':d,
          'revenue':get(x,'TotalRevenue','OperatingRevenue'), 'gross_profit':get(x,'GrossProfit'),
          'operating_income':get(x,'OperatingIncome'), 'net_income':get(x,'NetIncome','NetIncomeCommonStockholders'),
          'eps':get(x,'DilutedEPS'), 'interest':get(x,'InterestExpense','InterestExpenseNonOperating'),
          'pretax':get(x,'PretaxIncome'), 'tax':get(x,'TaxProvision'), 'ebitda':get(x,'EBITDA'),
          'assets':get(y,'TotalAssets'), 'equity':get(y,'StockholdersEquity','CommonStockEquity'),
          'current_assets':get(y,'CurrentAssets'), 'current_liab':get(y,'CurrentLiabilities'),
          'debt':get(y,'TotalDebt'), 'long_debt':get(y,'LongTermDebt','LongTermDebtAndCapitalLeaseObligation'),
          'cash':get(y,'CashCashEquivalentsAndShortTermInvestments','CashAndCashEquivalents'),
          'shares':get(y,'OrdinarySharesNumber'), 'ocf':get(z,'OperatingCashFlow'),
          'capex':get(z,'CapitalExpenditure'), 'dividends':get(z,'CashDividendsPaid','CommonStockDividendPaid')}
        row['fcf']=row['ocf']-abs(row['capex']) if np.isfinite(row['ocf']) and np.isfinite(row['capex']) else np.nan
        out.append(row)
    contiguous=[]
    for r in out:
        if contiguous and not 300 <= (pd.Timestamp(contiguous[-1]['date'])-pd.Timestamp(r['date'])).days <= 430: break
        contiguous.append(r)
    return contiguous

def piotroski(rows):
    """Nine tests, with explicit count; no full F-score if any test missing."""
    if len(rows)<3: return np.nan,0,{}
    a,b,c=rows[:3]
    def test(x,y=0,op='gt'):
        if not(np.isfinite(x) and np.isfinite(y)): return None
        return int(x>y if op=='gt' else x<=y if op=='le' else x<y)
    ra=ratio(a['net_income'],avg(a['assets'],b['assets'])); rb=ratio(b['net_income'],avg(b['assets'],c['assets']))
    ca=ratio(a['ocf'],avg(a['assets'],b['assets']))
    ta=ratio(a['revenue'],avg(a['assets'],b['assets'])); tb=ratio(b['revenue'],avg(b['assets'],c['assets']))
    f={'Positive ROA':test(ra),'Positive operating cash flow':test(a['ocf']),'Improving ROA':test(ra,rb),'Cash ROA exceeds ROA':test(ca,ra),
       'Lower long-term leverage':test(ratio(a['long_debt'],a['assets']),ratio(b['long_debt'],b['assets']),'lt'),
       'Improving current ratio':test(ratio(a['current_assets'],a['current_liab']),ratio(b['current_assets'],b['current_liab'])),
       'No increase in reported shares (proxy)':test(a['shares'],b['shares'],'le'),
       'Improving gross margin':test(ratio(a['gross_profit'],a['revenue']),ratio(b['gross_profit'],b['revenue'])),
       'Improving asset turnover':test(ta,tb)}
    n=sum(v is not None for v in f.values())
    return sum(f.values()) if n==9 else np.nan,n,f

def currency_code(value):
    """Normalize explicit currency codes; never assume USD for a US listing.
    Reject mixed-case subunits (e.g. GBp) rather than treating them as GBP.
    """
    if not isinstance(value,str): return None
    value=value.strip()
    if value in ('GBp','ZAc','ILa','GBX','ZAC','ILA'): return None
    if value.lower() in ('nan','n/a','nil','xxx','n/a'): return None
    if re.fullmatch(r'[A-Z]{3}|[a-z]{3}',value): return value.upper()
    return None

def calculate(rows,market):
    if not rows: return {}
    a=rows[0]; b=rows[1] if len(rows)>1 else {k:np.nan for k in a}; c=rows[2] if len(rows)>2 else {k:np.nan for k in a}
    m={k:np.nan for k in METRICS}; mc=num(market.get('market_cap')); price=num(market.get('price'))
    aa=avg(a['assets'],b['assets']); ae=avg(a['equity'],b['equity'])
    if min(a['equity'],b['equity'])<=0: ae=np.nan
    # tax rate estimate is bounded; fallback is explicitly recorded
    tax=ratio(a['tax'],a['pretax']); fallback=not np.isfinite(tax) or not 0<=tax<=0.5
    if fallback: tax=.25
    invested=lambda x: x['debt']+x['equity']-x['cash']
    ic=avg(invested(a),invested(b)) if min(invested(a),invested(b))>0 else np.nan
    ev=mc+a['debt']-a['cash']; pc=currency_code(market.get('currency')); fc=currency_code(market.get('financial_currency')); same=bool(pc and fc and pc==fc)
    m.update(roa=ratio(a['net_income'],aa),roe=ratio(a['net_income'],ae),roic=ratio(a['operating_income']*(1-tax),ic),
      gross_margin=ratio(a['gross_profit'],a['revenue']),operating_margin=ratio(a['operating_income'],a['revenue']),net_margin=ratio(a['net_income'],a['revenue']),fcf_margin=ratio(a['fcf'],a['revenue']),
      revenue_growth=growth(a['revenue'],b['revenue']),eps_growth=growth(a['eps'],b['eps']),fcf_growth=growth(a['fcf'],b['fcf']),
      revenue_cagr=(a['revenue']/c['revenue'])**.5-1 if a['revenue']>0 and c['revenue']>0 and len(rows)>2 and 650<=(pd.Timestamp(a['date'])-pd.Timestamp(c['date'])).days<=810 else np.nan,
      current_ratio=ratio(a['current_assets'],a['current_liab']),debt_equity=ratio(a['debt'],a['equity']),interest_coverage=ratio(a['operating_income'],abs(a['interest'])),debt_assets=ratio(a['debt'],a['assets']),
      asset_turnover=ratio(a['revenue'],aa),equity_multiplier=ratio(aa,ae),cash_conversion=ratio(a['ocf'],a['net_income']),accruals=ratio(a['net_income']-a['ocf'],aa),
      dividend_coverage=ratio(a['fcf'],abs(a['dividends'])),dividend_payout=ratio(abs(a['dividends']),a['net_income']))
    m['dupont_roe']=m['net_margin']*m['asset_turnover']*m['equity_multiplier']
    if same and mc>0:
        m.update(pe=ratio(mc,a['net_income']),ev_ebitda=ratio(ev,a['ebitda']) if ev>0 else np.nan,fcf_yield=ratio(a['fcf'],mc),earnings_yield=ratio(a['net_income'],mc),pb=ratio(mc,a['equity']))
    # A known nonpayer receives zero dividend coverage score rather than missing coverage.
    if num(market.get('dividend_yield'))==0 and a['dividends']==0: m['dividend_coverage']=0.0
    f,n,checks=piotroski(rows); m.update(piotroski=f,piotroski_tests=n,piotroski_detail=json.dumps(checks),tax_rate=tax,tax_assumed=fallback,currency_match=same,annual_periods=len(rows),fiscal_date=a['date'],revenue=a['revenue'],net_income=a['net_income'],free_cash_flow=a['fcf'],equity=a['equity'],market_cap=mc,price=price)
    for k in ('volatility','max_drawdown','beta','return_1y','dividend_yield'): m[k]=num(market.get(k))
    m['beta_abs']=abs(m['beta']); m['history_json']=json.dumps(rows,allow_nan=True)
    return m

def price_metrics(history,benchmark=None):
    if history is None or history.empty: return {}
    adjusted=history.get('Adj Close')
    if adjusted is None: return {}
    adjusted=adjusted.dropna(); adjusted=adjusted[adjusted>0]
    close=history['Close'].dropna(); out={'price':num(close.iloc[-1]) if len(close) else np.nan,'price_date':str(close.index[-1].date()) if len(close) else ''}
    ret=adjusted.pct_change(fill_method=None).dropna()
    if len(ret)>=180:
        out.update(volatility=ret.std()*np.sqrt(252),max_drawdown=abs((adjusted/adjusted.cummax()-1).min()),return_1y=adjusted.iloc[-1]/adjusted.iloc[0]-1)
        if benchmark is not None and len(benchmark):
            left=ret.copy(); right=benchmark.copy(); left.index=pd.to_datetime(left.index).date; right.index=pd.to_datetime(right.index).date
            joint=pd.concat([left.rename('s'),right.rename('b')],axis=1).dropna()
            if len(joint)>=180 and joint.b.var()>0: out['beta']=joint.s.cov(joint.b)/joint.b.var()
    # Yahoo cash dividends per share, trailing history; price is unadjusted.
    if 'Dividends' in history and len(history)>=180 and out['price']>0: out['dividend_yield']=history['Dividends'].sum()/out['price']
    return out

def eligibility_frame(frame,min_coverage=.70,allow_partial_currency=False):
    """Normalize data and evaluate the exact scoring eligibility rules, without peer ranking."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=['ticker','sector','eligible','supported','coverage'])
    d=frame.copy().reset_index(drop=True)
    for k in ('industry','sector'):
        if k not in d: d[k]='Unknown'
        d[k]=d[k].fillna('Unknown').astype(str)
    for metric in METRIC_KEYS:
        if metric not in d: d[metric]=np.nan
        d[metric]=pd.to_numeric(d[metric],errors='coerce').replace([np.inf,-np.inf],np.nan)
    # Keep individual rejection reasons visible; do not relax freshness or coverage.
    now=pd.Timestamp.now(tz='UTC')
    dates=pd.to_datetime(d.get('fiscal_date',pd.Series(index=d.index,dtype='object')),format='mixed',errors='coerce',utc=True)
    age=(now-dates).dt.days
    d['sector_ok']=~d.sector.str.lower().isin(['financial services','financials','real estate'])
    d['fiscal_ok']=age.between(0,550)
    d['currency_ok']=d['currency_match'].astype(str).str.strip().str.lower().eq('true') if 'currency_match' in d else True
    pc=d.get('currency',pd.Series(None,index=d.index,dtype=object)).map(currency_code)
    fc=d.get('financial_currency',pd.Series(None,index=d.index,dtype=object)).map(currency_code)
    d['currency_ok']=d.currency_ok & pc.notna() & fc.notna() & pc.eq(fc)
    d['currency_missing']=~d.currency_ok & (pc.isna() | fc.isna())
    d['currency_mismatch']=pc.notna() & fc.notna() & pc.ne(fc)
    # Limited research never assumes USD or treats an explicit conflict as missing.
    # Keep strict eligibility as the default for all trading and valuation tools.
    issue=d.get('currency_issue',pd.Series('',index=d.index)).fillna('').astype(str)
    conflict=issue.str.contains('conflict|confirmed mismatch|unsupported currency unit',case=False,regex=True)
    for key in ('currency','financial_currency'):
        raw=d.get(key,pd.Series(None,index=d.index,dtype=object)).fillna('').astype(str).str.strip()
        conflict |= raw.isin(['GBp','ZAc','ILa','GBX','ZAC','ILA'])
    d['currency_ok']=d.currency_ok & ~conflict
    source=d.get('source',pd.Series('',index=d.index))
    d['currency_limited']=bool(allow_partial_currency) & d.currency_missing & ~conflict & source.eq('Yahoo Finance')
    withheld=list(FACTORS['Valuation'])+['pb']
    for key in withheld:
        if key in d: d.loc[d.currency_limited,key]=np.nan
    d['price_ok']=True
    if 'source' in d and 'price_date' in d:
        price_dates=pd.to_datetime(d['price_date'],format='mixed',errors='coerce',utc=True)
        price_age=(now-price_dates).dt.days
        d['price_ok']=d['source'].eq('FICTIONAL DEMO') | price_age.between(0,14)
    d['supported']=d['sector_ok'] & d['fiscal_ok'] & (d['currency_ok'] | d['currency_limited']) & d['price_ok']
    d['coverage']=d[METRIC_KEYS].notna().mean(axis=1)
    # Keep the original 70% of ALL 25 metrics requirement: partial records must
    # still have at least 18 actual metrics, not merely pass a smaller denominator.
    d['coverage_ok']=d['coverage']>=min_coverage
    d['eligible']=d['supported'] & d['coverage_ok']
    checks={'sector_ok':'Unsupported sector','fiscal_ok':'Missing, future or old fiscal date','currency_ok':'Currency missing or mismatched','price_ok':'Missing, future or old price date','coverage_ok':'Insufficient metric coverage'}
    d['eligibility_reason']=['; '.join(label for key,label in checks.items() if not bool(row[key])) or 'Eligible' for _,row in d[list(checks)].iterrows()]
    d.loc[d.currency_limited & d.eligible,'eligibility_reason']='Limited research: currency unverified; valuation withheld'
    return d

def limited_research_weights(weights):
    w={k:max(0,num(weights.get(k,0))) if np.isfinite(num(weights.get(k,0))) else 0 for k in FACTORS}
    w['Valuation']=0
    return w

def limited_research_count(frame,min_coverage=.70):
    d=eligibility_frame(frame,min_coverage,allow_partial_currency=True)
    return int((d.eligible & d.currency_limited).sum()) if not d.empty else 0

def score_universe(frame,weights=None,min_coverage=.70,min_peers=5,allow_partial_currency=False):
    """Stable relative ranks across full data universe, not current screen.
    Industry -> sector -> whole eligible universe fallback; missing metric = 25.
    Negative earnings/FCF remain negative yields; invalid ratios are missing.
    """
    if frame.empty: return frame.copy()
    w=DEFAULT_WEIGHTS if weights is None else weights
    w={k:max(0,num(w.get(k,0))) if np.isfinite(num(w.get(k,0))) else 0 for k in FACTORS}
    if sum(w.values())<=0: raise ValueError('At least one weight must be positive.')
    # Never mix full and limited fits, which use different weights and reference groups.
    d=eligibility_frame(frame,min_coverage,allow_partial_currency=allow_partial_currency)
    if allow_partial_currency:
        strict=d.eligible & ~d.currency_limited
        if strict.any() or sum(limited_research_weights(w).values())<=0:
            d=eligibility_frame(frame,min_coverage)
        elif (d.eligible & d.currency_limited).any():
            w=limited_research_weights(w)
    total=sum(w.values())
    w={k:v/total for k,v in w.items()}
    ref=d['eligible']
    for factor,metrics in FACTORS.items():
        cols=[]
        for m,sign in metrics.items():
            key='pct_'+m; vals=d[m].where(ref)*sign; result=pd.Series(np.nan,index=d.index,dtype=float)
            # Midrank scaled to 0-100, singleton neutral; compare only adequate peers.
            def percentile(s):
                n=s.count(); return (s.rank(method='average')-.5)/n*100 if n else s
            result=percentile(vals)
            for field in ('sector','industry'):
                for group,idx in d.groupby(field).groups.items():
                    if str(group).lower() in ('unknown','','none','nan'): continue
                    v=vals.loc[idx]
                    if v.count()>=min_peers: result.loc[idx]=percentile(v)
            # Missing receives conservative penalty; unsupported rows remain unranked.
            d[key]=result.fillna(25).where(ref); cols.append(key)
        d[factor]=d[cols].mean(axis=1,skipna=False)
    d['match_score']=sum(d[k]*v for k,v in w.items() if v>0)
    d['quality_score']=d[['Profitability','Financial strength','Earnings quality','Stability']].mean(axis=1,skipna=False)
    d['value_score']=d['Valuation']; d['eligible']=ref
    d['status']=np.where(~d.supported,'Unsupported / stale / currency mismatch',np.where(d.coverage<min_coverage,'Insufficient data','Ranked'))
    # A match isn't a buy signal. Use conservative, explicit research classification.
    d['research_signal']=np.select([~ref,(d.match_score>=65)&(d.quality_score>=55)&(d.value_score>=55),(d.value_score<25)&(d.quality_score<45)],['Not ranked','Potential BUY research','Potential SELL / avoid research'],default='Further research')
    limited=ref & d.currency_limited
    # Do not display a missing-data penalty as a genuine value rating.
    d.loc[limited,['Valuation','value_score',*['pct_'+k for k in FACTORS['Valuation']]]]=np.nan
    d.loc[limited,'status']='Limited research — currency unverified'
    d.loc[limited,'research_signal']='Further research'
    return d.sort_values('match_score',ascending=False,na_position='last').reset_index(drop=True)

def fmt(k,v):
    v=num(v)
    if not np.isfinite(v): return 'N/A'
    if k in PERCENT or k=='dividend_payout': return f'{v:.1%}'
    return f'{v:.0f}/9' if k=='piotroski' else f'{v:.2f}x' if k in {'pe','ev_ebitda','pb','current_ratio','debt_equity','interest_coverage','asset_turnover','equity_multiplier','cash_conversion','dividend_coverage'} else f'{v:.2f}'

def demo_data():
    """Fictional financial statements, not market data; reproducible."""
    rng=np.random.default_rng(3343); result=[]
    for sector in ['Technology','Industrials','Healthcare','Consumer Cyclical','Consumer Defensive','Energy']:
        for j in range(8):
            i=len(result)+1; rev=rng.uniform(1e9,12e9); margin=rng.uniform(.06,.32); g=rng.uniform(-.08,.24); debt=rng.uniform(.08,.48); rows=[]
            for k in range(3):
                r=rev/(1+g)**k; assets=r*rng.uniform(.9,1.5); net=r*margin*.72; ocf=net*rng.uniform(.85,1.5); capex=r*rng.uniform(.025,.06); div=net*rng.uniform(0,.5)
                rows.append(dict(date=f'{datetime.now().year-1-k}-12-31',revenue=r,gross_profit=r*(margin+.22),operating_income=r*margin,net_income=net,eps=net/1e8,interest=assets*debt*.05,pretax=net/.75,tax=net/.75*.25,ebitda=r*margin+capex,assets=assets,equity=assets*(.75-debt),current_assets=assets*.4,current_liab=assets*rng.uniform(.12,.30),debt=assets*debt,long_debt=assets*debt*.8,cash=assets*.1,shares=1e8,ocf=ocf,capex=-capex,dividends=-div,fcf=ocf-capex))
            mc=rows[0]['net_income']*rng.uniform(8,40); market=dict(market_cap=mc,price=mc/1e8,currency='USD',financial_currency='USD',volatility=rng.uniform(.12,.55),max_drawdown=rng.uniform(.08,.45),beta=rng.uniform(.4,1.8),return_1y=rng.uniform(-.2,.5),dividend_yield=abs(rows[0]['dividends'])/mc)
            result.append(dict(ticker=f'DEMO{i:02}',name=f'Fictional {sector} {j+1}',sector=sector,industry=sector+' demo peers',source='FICTIONAL DEMO',currency='USD',financial_currency='USD',price_date='Fictional',collected_at='Fictional',**calculate(rows,market)))
    return pd.DataFrame(result)
