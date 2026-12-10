"""Explain the existing StockDraft score exactly; no new network calls or ranking changes."""
import numpy as np
import pandas as pd
from engine import FACTORS, METRICS, METRIC_KEYS, fmt, num

# Formula descriptions correspond to engine.calculate and price_metrics, not vendor ratios.
GUIDE = {
'pe': ('Market capitalization / annual net income','Price paid per dollar of annual profit. Lower positive multiples are favored; losses make this ratio unavailable.'),
'ev_ebitda': ('(Market cap + debt − cash) / EBITDA','Enterprise price relative to annual earnings before interest, taxes, depreciation and amortization.'),
'fcf_yield': ('(Operating cash flow − |capital expenditure|) / market cap','Cash remaining after capital spending relative to the company’s market price.'),
'earnings_yield': ('Annual net income / market capitalization','Annual earnings relative to market value; losses remain negative.'),
'roa': ('Net income / average total assets','Profit earned per dollar of assets.'),
'roe': ('Net income / average positive equity','Profit earned on shareholders’ capital; high leverage can inflate it.'),
'roic': ('Operating income × (1 − tax rate) / average (debt + equity − cash)','Estimated operating return on invested capital. Tax rate defaults to 25% if unavailable or outside 0–50%.'),
'operating_margin': ('Operating income / revenue','Share of sales remaining after operating costs.'),
'gross_margin': ('Gross profit / revenue','Share of sales remaining after direct production costs.'),
'revenue_growth': ('Current annual revenue / prior annual revenue − 1','How quickly annual sales are growing.'),
'eps_growth': ('Current diluted EPS / prior diluted EPS − 1','Growth in earnings per share; prior EPS must be positive.'),
'revenue_cagr': ('(Current revenue / revenue two years earlier)^(1/2) − 1','Annualized sales growth over two fiscal years.'),
'fcf_growth': ('Current annual FCF / prior annual FCF − 1','Growth in cash after capital spending; prior FCF must be positive.'),
'current_ratio': ('Current assets / current liabilities','Resources available to cover short-term obligations.'),
'debt_equity': ('Total debt / positive shareholders’ equity','Debt financing relative to equity; lower leverage is favored.'),
'interest_coverage': ('Operating income / |interest expense|','How many times operating income covers interest expense.'),
'debt_assets': ('Total debt / total assets','Proportion of assets represented by debt.'),
'cash_conversion': ('Operating cash flow / positive net income','How much operating cash backs reported profit.'),
'accruals': ('(Net income − operating cash flow) / average total assets','Higher accruals can indicate profits not backed by cash; lower values are favored by this model.'),
'piotroski': ('Sum of nine binary financial tests','Profitability, leverage/liquidity and efficiency checks; reported share count is an issuance proxy.'),
'volatility': ('Daily adjusted-return standard deviation × √252','Annualized historical price variability; lower is favored.'),
'max_drawdown': ('|minimum (adjusted price / running peak − 1)|','Largest historical peak-to-trough decline over the collected price history.'),
'beta_abs': ('|Cov(stock, SPY) / Var(SPY)|','Magnitude of historical market sensitivity; lower is favored, not necessarily safer in every respect.'),
'dividend_yield': ('Trailing cash dividends per share / latest close','Cash distributions relative to share price; high yield can signal distress.'),
'dividend_coverage': ('Annual FCF / |cash dividends paid|','Cash available to cover dividends. A verified nonpayer receives zero when the engine can identify it.'),
}

def reference_for(row, ranked, metric, min_peers=5):
    """Replicate score_universe's metric-specific industry > sector > all fallback."""
    eligible = ranked.loc[ranked['eligible'].fillna(False)]
    if metric not in eligible:
        return 'All eligible', pd.Series(dtype=float)
    vals = pd.to_numeric(eligible[metric], errors='coerce').replace([np.inf,-np.inf], np.nan)
    for field in ('industry','sector'):
        label = row.get(field)
        if pd.isna(label) or str(label).lower() in ('unknown','','none','nan') or field not in eligible:
            continue
        subset = vals[eligible[field].eq(label)].dropna()
        if len(subset)>=min_peers:
            return f'{field.title()}: {label}', subset
    return 'All eligible', vals.dropna()


def breakdown(row, ranked, weights, min_peers=5):
    """One row per scored metric, with exact points from existing pct_* fields."""
    w={k:max(0,num(weights.get(k,0))) if np.isfinite(num(weights.get(k,0))) else 0 for k in FACTORS}
    if bool(row.get('currency_limited',False)): w['Valuation']=0
    total=sum(w.values())
    if total<=0: raise ValueError('At least one positive factor weight is required.')
    out=[]
    for category,metrics in FACTORS.items():
        weight=100*w[category]/total/len(metrics)
        for key,direction in metrics.items():
            value=num(row.get(key)); score=num(row.get('pct_'+key)); missing=not np.isfinite(value)
            ref,values=reference_for(row,ranked,key,min_peers)
            median=values.median() if len(values) else np.nan
            formula,meaning=GUIDE[key]
            out.append({'Category':category,'Metric':METRICS[key],'Key':key,'Company value':fmt(key,value),'Peer median':fmt(key,median),'Peer group':ref,'Peer count':len(values),'Preferred direction':'Higher' if direction==1 else 'Lower','Metric score':score,'Effective weight %':weight,'Fit points':0.0 if weight==0 else score*weight/100,'Above neutral points':0.0 if weight==0 else (score-50)*weight/100,'Data status':('Withheld — currency unverified' if category=='Valuation' and bool(row.get('currency_limited',False)) else 'Unranked' if not np.isfinite(score) else 'Missing — 25-point metric score' if missing else 'Reported / calculated'),'Formula':formula,'Interpretation':meaning})
    return pd.DataFrame(out)


def render_breakdown(row,ranked,weights,prefix):
    import streamlit as st
    st.markdown('#### Ranking breakdown — the financial evidence')
    if not bool(row.get('eligible',False)):
        st.info('This company is not eligible for scoring. Raw financial ratios are available below; no ranking contributions are assigned.')
        return
    d=breakdown(row,ranked,weights)
    if bool(row.get('currency_limited',False)): st.info('Limited research: valuation metrics are withheld and have zero effective weight. The other weights are renormalized.')
    st.caption('The same 25 metrics used by the ranking engine. Peer medians are calculated from the full eligible dataset, not just your filtered results. The median is a reference, not the scoring formula: scores use direction-adjusted percentiles.')
    total=d['Fit points'].sum(); st.write(f'**Fundamental fit: {total:.2f} / 100** — sum of the individual weighted metric contributions below.')
    positive=d[d['Above neutral points']>0].nlargest(3,'Above neutral points')
    negative=d[d['Above neutral points']<0].nsmallest(2,'Above neutral points')
    for title,group in [('Strongest weighted advantages',positive),('Biggest weighted weaknesses',negative)]:
        if not group.empty:
            st.markdown('**'+title+'**')
            for _,r in group.iterrows():
                st.write(f"{r['Metric']}: {r['Company value']} vs {r['Peer median']} peer median · {r['Above neutral points']:+.2f} fit points relative to a neutral score of 50.")
    factor=st.selectbox('Inspect financial category',['All categories',*FACTORS],key=prefix+'_factor')
    view=d if factor=='All categories' else d[d.Category.eq(factor)]
    cols=['Category','Metric','Company value','Peer median','Preferred direction','Metric score','Effective weight %','Fit points','Peer count','Peer group','Data status']
    st.dataframe(view[cols].round(3),hide_index=True,use_container_width=True)
    st.caption('Effective metric weight = category weight ÷ number of scored metrics in that category. Fit points = metric score × effective weight ÷ 100. Missing metrics receive 25/100, not a zero financial value. Unrounded contributions sum to the fundamental fit; the draft percentile is a separate display rating.')
    metric=st.selectbox('Inspect formula and interpretation',view.Key.tolist(),format_func=METRICS.__getitem__,key=prefix+'_metric_'+factor)
    formula,meaning=GUIDE[metric]; st.write(f'**Formula:** {formula}'); st.caption(meaning)
    st.download_button('Export financial ranking breakdown',d.to_csv(index=False),file_name=f"{row['ticker']}_ranking_breakdown.csv",mime='text/csv',key=prefix+'_export')


def render_battle_breakdown(left,right,ranked):
    import streamlit as st
    from engine import DEFAULT_WEIGHTS
    # Public raw metrics and scores do not depend on weight; no fit contribution displayed here.
    a,b=breakdown(left,ranked,DEFAULT_WEIGHTS),breakdown(right,ranked,DEFAULT_WEIGHTS)
    factor=st.selectbox('Compare underlying financial ratios',['All categories',*FACTORS],key='battle_metric_category_v47')
    x,y=str(left['ticker']),str(right['ticker'])
    out=pd.DataFrame({'Category':a.Category,'Metric':a.Metric,x:a['Company value'],y:b['Company value'],f'{x} score':a['Metric score'],f'{y} score':b['Metric score'],'Direction':a['Preferred direction'],f'{x} peer median':a['Peer median'],f'{y} peer median':b['Peer median']})
    if factor!='All categories': out=out[out.Category.eq(factor)]
    st.dataframe(out.round(1),hide_index=True,use_container_width=True)
    st.caption('Scores are based on each company’s own reference group, which can differ across industries. A higher score means stronger relative standing under this model, not a forecast. Ratios are annual unless based on market-price history.')
