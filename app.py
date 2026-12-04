"""Streamlit entrypoint. V1: research engine, filters and accounting dashboard."""
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
from engine import FACTORS,DEFAULT_WEIGHTS,METRICS,PERCENT,EXCLUDED,score_universe,demo_data,fmt,num
from data import collect,tickers,parse_tickers

st.set_page_config(page_title='StockDraft | V1',page_icon='📊',layout='wide')
st.title('StockDraft')
st.caption('V1  /  Financial accounting analysis engine  /  Educational research')
st.markdown('**Discover companies through financial evidence.** Adjust the weights and screening thresholds to see the rankings change.')
ROOT=Path(__file__).resolve().parent

@st.cache_data(ttl=3600,show_spinner=False)
def cached_demo(): return demo_data()

@st.cache_data(show_spinner=False)
def read_snapshot(blob):
    import io
    d=pd.read_csv(io.BytesIO(blob)); required={'ticker','name','source','sector','industry','fiscal_date','price_date','currency_match','price','history_json','annual_periods','piotroski_tests','tax_assumed'} | set(METRICS)
    if not required.issubset(d.columns): raise ValueError('Not a StockDraft snapshot; use CSV exported by the collector.')
    if not d['source'].eq('Yahoo Finance').all(): raise ValueError('Snapshot must be labeled Yahoo Finance; provenance is not independently verified.')
    return d[~d.ticker.astype(str).str.upper().isin(EXCLUDED)].drop_duplicates('ticker',keep='last')

with st.sidebar:
    st.header('Data source')
    source=st.radio('Select dataset',['Fictional demo','Yahoo Finance — fetch batch','Yahoo Finance — CSV snapshot'])
    st.caption('The demo uses fictional financial statements. No fabricated data is used in Yahoo mode.')
    if source=='Yahoo Finance — fetch batch':
        u=tickers(); start=st.number_input('Starting index',0,len(u)-1,0); count=st.slider('Batch size',5,25,10)
        custom=st.text_area('Optional custom US tickers (max 25 per batch)','',placeholder='AAPL, MSFT, AMZN')
        selected=parse_tickers(custom)[:25] if custom.strip() else u[start:start+count]
        st.caption(f'{len(selected)} selected of {len(u)} starter tickers; previously pitched symbols excluded.')
        st.write(', '.join(selected))
        if st.button('Fetch Yahoo data',type='primary'):
            if not selected: st.warning('No valid allowed tickers.')
            else:
                bar=st.progress(0,text='Starting Yahoo requests…')
                def update(i,n,s): bar.progress(i/max(n,1),text=f'{i}/{n} • {s}')
                try:
                    new,errors=collect(selected,update)
                    if not new.empty:
                        old=st.session_state.get('live_data',pd.DataFrame()); st.session_state.live_data=pd.concat([old,new],ignore_index=True).drop_duplicates('ticker',keep='last')
                    st.session_state.live_errors=errors
                except Exception as e: st.error(f'Collection failed: {e}')
                bar.empty()
        if st.button('Clear fetched session data'):
            st.session_state.pop('live_data',None); st.session_state.pop('live_errors',None)
    elif source=='Yahoo Finance — CSV snapshot':
        upload=st.file_uploader('Upload collector snapshot',type='csv')
    st.divider(); st.header('Scoring priorities')
    if st.button('Reset weights'):
        for k,v in DEFAULT_WEIGHTS.items(): st.session_state['w_'+k]=v
    weights={k:st.slider(k,0,100,v,key='w_'+k) for k,v in DEFAULT_WEIGHTS.items()}
    st.caption('Weights automatically normalize to 100%.')
    min_cov=st.slider('Minimum metric coverage (%)',50,100,70,5)/100

if source=='Fictional demo':
    base=cached_demo(); st.warning('DEMO MODE — every company, price and financial statement is fictional. Switch to Yahoo Finance for research.')
elif source=='Yahoo Finance — fetch batch':
    base=st.session_state.get('live_data',pd.DataFrame()); errors=st.session_state.get('live_errors',pd.DataFrame())
    if not errors.empty:
        with st.expander(f'Collection issues ({len(errors)})',expanded=base.empty): st.dataframe(errors,hide_index=True,use_container_width=True)
else:
    try:
        blob=upload.getvalue() if upload else (ROOT/'financial_snapshot.csv').read_bytes() if (ROOT/'financial_snapshot.csv').exists() else None
        base=read_snapshot(blob) if blob else pd.DataFrame()
    except Exception as e: st.error(str(e)); base=pd.DataFrame()
if base.empty:
    st.info('No data loaded. Fetch a Yahoo batch, upload a collector snapshot or use demo mode.'); st.stop()
if not sum(weights.values()): st.error('Set at least one nonzero weight.'); st.stop()
rank=score_universe(base,weights,min_cov)
with st.sidebar:
    st.divider(); st.header('Screening filters')
    sectors=sorted(rank.sector.unique()); chosen=st.multiselect('Sectors',sectors,default=sectors)
    use_pe=st.checkbox('Limit positive P/E'); max_pe=st.slider('Maximum P/E',5,100,30,disabled=not use_pe)
    use_roe=st.checkbox('Minimum ROE'); min_roe=st.slider('ROE (%)',-30,60,10,disabled=not use_roe)/100
    use_debt=st.checkbox('Maximum debt/equity'); max_debt=st.slider('Debt/equity (x)',0.,5.,1.5,.1,disabled=not use_debt)
    use_growth=st.checkbox('Minimum revenue growth'); min_g=st.slider('Revenue growth (%)',-30,50,5,disabled=not use_growth)/100
    use_fcf=st.checkbox('Minimum FCF yield'); min_fcf=st.slider('FCF yield (%)',-20,20,3,disabled=not use_fcf)/100
    signal=st.selectbox('Research classification',['All','Potential BUY research','Potential SELL / avoid research','Further research'])
    min_match=st.slider('Minimum match score',0,100,0)
show=rank[rank.eligible & rank.sector.isin(chosen) & (rank.match_score>=min_match)].copy()
if use_pe: show=show[show.pe<=max_pe]
if use_roe: show=show[show.roe>=min_roe]
if use_debt: show=show[show.debt_equity<=max_debt]
if use_growth: show=show[show.revenue_growth>=min_g]
if use_fcf: show=show[show.fcf_yield>=min_fcf]
if signal!='All': show=show[show.research_signal==signal]
cols=st.columns(4)
for c,label,value in zip(cols,['Dataset companies','Rankable','Passing filters','Average match'],[len(rank),int(rank.eligible.sum()),len(show),f'{show.match_score.mean():.1f}' if len(show) else '—']): c.metric(label,value)

tab1,tab2,tab3,tab4=st.tabs(['Rankings','Company analysis','Data quality','Methodology'])
with tab1:
    st.subheader('Top matches')
    if show.empty: st.info('No matches. Relax filters or lower the data coverage threshold.')
    else:
        for c,(_,r) in zip(st.columns(min(5,len(show))),show.head(5).iterrows()):
            with c:
                st.metric(r.ticker,f'{r.match_score:.1f}/100'); st.caption(r['name']); st.progress(float(r.match_score)/100); st.caption(r.research_signal)
        st.subheader('Screened companies')
        table=show[['ticker','name','sector','match_score','quality_score','value_score','pe','roe','revenue_growth','fcf_yield','coverage','research_signal']].copy()
        for k in ('roe','revenue_growth','fcf_yield','coverage'): table[k]=table[k]*100
        st.dataframe(table.round(2),hide_index=True,use_container_width=True,column_config={'match_score':st.column_config.NumberColumn('Match',format='%.1f'),'quality_score':'Quality','value_score':'Value','roe':'ROE %','revenue_growth':'Revenue growth %','fcf_yield':'FCF yield %','coverage':'Data coverage %'})
    st.download_button('Export screened results',show.drop(columns=['history_json','piotroski_detail'],errors='ignore').to_csv(index=False),'stockdraft_rankings.csv','text/csv')
with tab2:
    st.subheader('Company accounting report')
    lookup=st.selectbox('Select company (includes unranked)',rank.ticker.tolist())
    r=rank[rank.ticker==lookup].iloc[0]
    st.write(f"**{r['name']}** · {r['sector']} · {r['industry']}")
    st.caption(f"Fiscal year: {r.get('fiscal_date','N/A')} | Price date: {r.get('price_date','N/A')} | Source: {r['source']}")
    st.caption(f"{r.status} • {r.research_signal} • Financial currency: {r.get('financial_currency','N/A')}")
    cs=st.columns(3)
    for c,k,l in zip(cs,['match_score','quality_score','value_score'],['Match','Quality','Value']): c.metric(l,f'{r[k]:.1f}/100' if pd.notna(r[k]) else 'N/A')
    factor=pd.DataFrame({'Factor':list(FACTORS),'Score':[r[k] for k in FACTORS],'Weight %':[weights[k]/sum(weights.values())*100 for k in FACTORS]})
    st.dataframe(factor.round(1),hide_index=True,use_container_width=True)
    if r.eligible:
        st.bar_chart(factor.set_index('Factor')['Score'])
        strongest=factor.sort_values('Score',ascending=False).iloc[0]; weakest=factor.sort_values('Score').iloc[0]
        st.write(f"**Research conclusion:** strongest relative factor is {strongest.Factor} ({strongest.Score:.1f}/100); weakest is {weakest.Factor} ({weakest.Score:.1f}/100). Coverage {r.coverage:.0%}. Review raw ratios and risks before drawing a conclusion.")
    report=pd.DataFrame([{'Metric':label,'Value':fmt(k,r.get(k))} for k,label in METRICS.items()]); st.dataframe(report,hide_index=True,use_container_width=True)
    import json
    try:
        hist=pd.DataFrame(json.loads(r.history_json)); hist=hist.sort_values('date').set_index('date'); keys=['revenue','net_income','fcf']; st.subheader('Annual trends (reporting currency, millions)'); st.line_chart(hist[keys]/1e6)
        st.subheader('Common-size income statement'); common=hist[['gross_profit','operating_income','net_income']].div(hist.revenue.where(hist.revenue>0),axis=0)*100; st.dataframe(common.round(2),use_container_width=True)
        st.subheader('DuPont analysis'); st.write(f"Net margin {fmt('net_margin',r.get('net_margin'))} × asset turnover {fmt('asset_turnover',r.get('asset_turnover'))} × equity multiplier {fmt('equity_multiplier',r.get('equity_multiplier'))} = {fmt('roe',r.get('dupont_roe'))} ROE.")
        details=json.loads(r.get('piotroski_detail','{}')); st.subheader('Piotroski tests (reported shares proxy)'); st.dataframe(pd.DataFrame([{'Test':k,'Result':'Unavailable' if v is None else 'Pass' if v else 'Fail'} for k,v in details.items()]),hide_index=True,use_container_width=True)
    except Exception as e: st.info(f'Historical details unavailable: {e}')
with tab3:
    st.subheader('Data quality audit')
    st.dataframe(rank[['ticker','source','fiscal_date','coverage','annual_periods','piotroski_tests','currency_match','tax_assumed','status']].round(2),hide_index=True,use_container_width=True)
    missing=pd.DataFrame({'Metric':[METRICS[k] for k in METRICS],'Missing %':[100*rank[k].isna().mean() if k in rank else 100 for k in METRICS]}); st.dataframe(missing.round(1),hide_index=True,use_container_width=True)
    if source!='Fictional demo': st.download_button('Export reusable raw metrics snapshot',base.to_csv(index=False),'financial_snapshot.csv','text/csv')
with tab4:
    st.subheader('How the scoring works')
    st.markdown('''- Financial metrics are calculated from matched annual fiscal statements, not scraped precomputed ratios. Price/risk and market capitalization come from Yahoo Finance in Yahoo mode.
- Direction-adjusted percentile ranks use industry peers when at least five usable observations exist, then sector, then the screened database reference universe (not currently filtered rows). A tied group uses midranks.
- Missing metrics receive 25/100; companies below the coverage threshold are not ranked. Banks, insurers and real estate are excluded, as are currency mismatches and fiscal data older than 550 days or live price dates older than 14 days.
- Match = weighted average of the seven factor scores. Quality = equal average of profitability, financial strength, earnings quality and stability; Value = valuation factor.
- Research labels use explicit heuristic thresholds, not probabilities or recommendations to transact. Potential BUY: match ≥65, quality ≥55, value ≥55. Potential SELL/avoid: value <25 and quality <45. Other rankable firms require further research.
- Annual ratios use last matched fiscal year (not TTM). ROIC uses estimated after-tax operating profit and average debt + equity − cash; tax defaults to 25% if unavailable/outside 0–50%. Dividend and market risk metrics use trailing price history. Piotroski uses reported ordinary shares as an issuance proxy, which can be distorted by splits or repurchases.
- No investment advice, no real transactions. Scores are relative to this dataset, not the whole market. Very small batches give weak comparisons. Financial statements may be delayed; validate material figures independently.''')
    st.write('Current normalized factor weights:',{k:round(v/sum(weights.values())*100,1) for k,v in weights.items()})
