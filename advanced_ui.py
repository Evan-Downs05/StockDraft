"""Streamlit rendering for the V3B tools; reuses collected Yahoo Finance rows."""
import pandas as pd
import streamlit as st
from engine import FACTORS, METRICS, fmt
from stock_search import names_for, select_stock
from advanced import equity_dcf, dcf_inputs, reverse_growth, sensitivity, alternatives, comparison, thesis


def valuation_panel(row,prefix):
    st.markdown('#### Intrinsic valuation lab')
    data,reason=dcf_inputs(row)
    if reason:
        st.info('DCF unavailable: '+reason); return
    st.caption('Five-year equity cash flow proxy model. Annual operating cash flow minus capital expenditure is used as a simplified proxy for cash available to equity; net borrowing is not modelled. No debt subtraction or WACC is used. Implied shares = market cap / price. Not a full FCFE model.')
    st.caption('Starting growth is recent revenue growth (bounded −5% to 15%) or 3% if missing, not an analyst forecast. Discount and terminal growth are illustrative assumptions, not estimated company-specific rates.')
    cash=data['cash_per_share']; price=data['price']; currency=str(row.get('currency',''))
    c1,c2,c3=st.columns(3)
    g=c1.slider('Annual cash flow growth (%)',-20.,40.,round(data['growth']*100,1),.5,key=prefix+'_g')/100
    r=c2.slider('Required equity return (%)',6.,25.,10.,.5,key=prefix+'_r')/100
    t=c3.slider('Terminal growth (%)',0.,4.,2.,.5,key=prefix+'_t')/100
    val,tv=equity_dcf(cash,g,r,t)
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Market price',f'{currency} {price:,.2f}')
    c2.metric('Scenario fair value',f'{currency} {val:,.2f}')
    c3.metric('Implied upside',f'{val/price-1:+.1%}')
    c4.metric('Margin of safety',f'{1-price/val:+.1%}')
    st.caption(f'Annual cash flow proxy per share: {currency} {cash:,.2f} • Terminal value accounts for {tv/val:.0%} of model value.')
    cases=[]
    for name,dg,dr in [('Bear',-.05,.02),('Base',0,0),('Bull',.05,-.01)]:
        gr,disc=g+dg,r+dr
        v=equity_dcf(cash,gr,disc,t)[0]
        cases.append({'Scenario':name,'Cash flow growth':f'{gr:.1%}','Discount rate':f'{disc:.1%}','Value / share':round(v,2),'Implied upside':f'{v/price-1:+.1%}'})
    st.dataframe(pd.DataFrame(cases),hide_index=True,use_container_width=True)
    rev=reverse_growth(cash,price,r,t)
    st.write('**Reverse DCF:** '+(f'The market price implies {rev:.1%} annual proxy cash flow growth under the selected discount and terminal assumptions.' if rev is not None else 'No implied growth solution within the tested −50% to +60% range.'))
    st.markdown('**Sensitivity: fair value per share**')
    st.caption('Rows: discount rate; columns: annual cash flow growth. Blank = invalid assumption combination.')
    st.dataframe(sensitivity(cash,g,r,t).round(2),use_container_width=True)
    st.caption('Values are scenario estimates, not target prices or a probability of returns. DCF does not change the draft rankings.')


def research_panel(row,weights):
    good,risk=thesis(row,weights)
    if not good:return
    st.markdown('#### Financial evidence for this match')
    for s in good: st.write('• '+s)
    st.markdown('**Relative weaknesses to investigate**')
    for s in risk: st.write('• '+s)


def alternative_panel(row,universe):
    st.markdown('#### Discover similar stocks')
    out=alternatives(row,universe)
    if not out:st.caption('No other eligible companies are available.');return
    st.caption('Searches the full eligible collected universe, before your optional filters. Similarity is based on distance across the seven financial factor scores; lower distance is closer. Alternatives can fall outside your filters.')
    for a in out:
        with st.container(border=True):
            x,y=st.columns([3,1]); x.write(f"**{a['ticker']} — {a['name']}**"); x.caption(f"{a['label']} · {a['sector']}"); y.metric('Fit',f"{a['match']:.1f}")
            if a['metric']:
                k=a['metric']; old,new=a['old'],a['new']
                label=METRICS.get(k,k)
                display=lambda v:fmt(k,v) if k in METRICS else f'{v:.1f}/100'
                st.caption(f'{label}: {display(old)} → {display(new)}')
            st.caption(f"Financial factor distance: {a['distance']:.1f} points")


def compare_panel(rank):
    options=rank.loc[rank.eligible,'ticker'].tolist()
    if len(options)<2:st.info('At least two eligible companies are required.');return
    c1,c2=st.columns(2)
    names=names_for(rank)
    a=select_stock('Company A',options,names,'v3b_compare_a',container=c1)
    b=select_stock('Company B',options,names,'v3b_compare_b',index=1,container=c2)
    if a is None or b is None:return
    if a==b:st.info('Choose two different companies.');return
    x=rank.loc[rank.ticker.eq(a)].iloc[0]; y=rank.loc[rank.ticker.eq(b)].iloc[0]
    c1,c2=st.columns(2)
    for col,row in [(c1,x),(c2,y)]:
        col.write(str(row['name'])); col.metric('Fundamental fit',f"{row.match_score:.1f}/100"); col.caption(f"{row.sector} · Fiscal {row.fiscal_date}")
    factor=pd.DataFrame({a:[x[k] for k in FACTORS],b:[y[k] for k in FACTORS]},index=list(FACTORS))
    st.bar_chart(factor,horizontal=True,stack=False)
    d=comparison(x,y).rename(columns={'A':a,'B':b}); st.dataframe(d,hide_index=True,use_container_width=True)
    diff=x.match_score-y.match_score
    st.write('**Comparison:** '+(f'{a if diff>0 else b} has the higher weighted fit by {abs(diff):.1f} points.' if abs(diff)>1e-8 else 'Both have the same weighted fit.'))
    st.caption('Factor scores are relative to each company’s reference peers, which may differ across industries. Raw ratios and fiscal dates provide context. No return prediction.')
