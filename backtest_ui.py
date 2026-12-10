"""On-demand historical research tab. No effect on financial discovery or scoring."""
import datetime as dt
import json
import pandas as pd
import streamlit as st
from backtest import fixed_path,momentum_path,monthly_prices,metrics,yahoo_prices,BENCHMARK
from stock_search import names_for, select_stocks, yahoo_name_lookup

STARTER=['AAPL','MSFT','KO','AMZN']

@st.cache_data(ttl=3600,max_entries=8,show_spinner=False)
def cached_prices(symbols,start,end):
    return yahoo_prices(symbols,start,end)


def render_backtest(candidates,picks,records=None):
    st.header('Backtest Lab')
    st.caption('Historical performance • real Yahoo Finance adjusted prices • educational research')
    st.info('Portfolio replay tests how selected stocks actually performed in the past. A historical price-rule test uses only past prices to select stocks. Neither proves that today’s Investor DNA rankings could have been generated at past dates.')
    options=list(dict.fromkeys([s for s in picks+STARTER+list(candidates) if s!=BENCHMARK and not s.startswith('DEMO')]))
    default=[s for s in picks if s in options][:5] or [s for s in STARTER if s in options]
    mode=st.radio('Research method',['Selected-stock replay','Historical momentum rule','Archived DNA picks — forward tracking'],horizontal=True,key='bt_mode')
    archive=None
    if mode.startswith('Archived'):
        st.caption('Upload a previously saved StockDraft picks file. Performance starts at the first available closing price strictly after the recorded capture date. This tracks a dated selection, not a reconstructed historical score.')
        f=st.file_uploader('Archived picks JSON',type=['json'],key='bt_archive')
        if not f: return
        try:
            archive=json.loads(f.getvalue()); symbols=list(dict.fromkeys(archive['tickers'])); captured=pd.Timestamp(archive['captured_utc'])
            if captured.tzinfo is None or not symbols or len(symbols)>5 or any(s not in options for s in symbols): raise ValueError('Invalid archive')
            capture_date=captured.tz_convert('America/New_York').date()
            if capture_date>=dt.date.today(): raise ValueError('No completed holding period yet.')
            st.write(f"Saved profile: {archive.get('profile','Unknown')} · {capture_date} · {', '.join(symbols)}")
        except Exception as e:
            st.warning('Archive cannot be evaluated: '+str(e)); return
    if archive is None:
        directory=yahoo_name_lookup(options,'bt_lookup')
        symbols=select_stocks('Backtest stocks',options,names_for(records,extra=directory),'bt_symbols',default=default,maximum=25)
    with st.form('bt_run_form'):
        today=dt.datetime.now(dt.timezone.utc).date()
        a,b=st.columns(2)
        start=a.date_input('Start date',value=today-dt.timedelta(days=365*3),max_value=today-dt.timedelta(days=1),disabled=archive is not None,key='bt_start') if archive is None else capture_date+dt.timedelta(days=1)
        end=b.date_input('End date',value=today-dt.timedelta(days=1),max_value=today-dt.timedelta(days=1),key='bt_end')
        capital=st.number_input('Starting capital ($)',min_value=100.,max_value=10000000.,value=10000.,step=1000.,key='bt_cap')
        cost=st.number_input('Trading cost per dollar traded (basis points)',min_value=0.,max_value=100.,value=10.,step=5.,key='bt_cost')
        top_n=3; lookback=3
        if mode=='Historical momentum rule':
            c,d=st.columns(2); top_n=c.number_input('Stocks held',min_value=1,max_value=25,value=3,key='bt_n'); lookback=d.selectbox('Past return lookback (months)',[1,3,6,12],index=1,key='bt_lb')
            st.caption('Monthly rebalancing; use the prior month-end signal, trade at the following month-end. Only historical prices drive selection. Partial end months are excluded.')
        run=st.form_submit_button('Run historical test',type='primary')
    if run:
        st.session_state.pop('bt_output',None)
        try:
            if not symbols or start>=end: raise ValueError('Choose stocks and an end date later than the start date.')
            if mode=='Historical momentum rule' and top_n>len(symbols): raise ValueError('Stocks held cannot exceed selected universe.')
            if (end-start).days>365*10+3: raise ValueError('Choose at most ten years.')
            fetch_start=start
            if mode=='Historical momentum rule': fetch_start=(pd.Timestamp(start)-pd.DateOffset(months=int(lookback)+3)).date()
            with st.spinner('Downloading historical adjusted prices from Yahoo Finance…'):
                daily=cached_prices(tuple(symbols+[BENCHMARK]),str(fetch_start),str(end))
                if mode=='Historical momentum rule':
                    m=monthly_prices(daily); m=m[m.index<=pd.Timestamp(end)]
                    curve,trades=momentum_path(m,symbols,int(top_n),int(lookback),capital=capital,fee_bps=cost,start=start); freq=12
                else:
                    curve=fixed_path(daily,symbols,capital=capital,fee_bps=cost); trades=None; freq=252
                summary=metrics(curve,freq,capital)
            st.session_state.bt_output=(mode,tuple(symbols),curve,trades,summary,freq,cost,capital)
        except Exception as e: st.error('Historical test unavailable: '+str(e))
    output=st.session_state.get('bt_output')
    if not output or output[0]!=mode: return
    oldmode, syms, curve,trades,summary,freq,cost,capital=output
    st.caption(f"Last completed run: {', '.join(syms)} · {curve.index[0].date()} to {curve.index[-1].date()} · {len(curve)} observations · {cost:g} bps per traded dollar")
    a,b,c=st.columns(3); pr=summary.loc['Total return','Portfolio']; br=summary.loc['Total return','Benchmark']
    a.metric('Portfolio return',f'{pr:+.2%}'); b.metric('SPY return',f'{br:+.2%}'); c.metric('Difference',f'{(pr-br)*100:+.2f} pp')
    st.line_chart(curve.rename(columns={'Benchmark':'SPY'}))
    display=summary.copy().astype(object)
    for idx in display.index:
        for col in display.columns:
            v=summary.loc[idx,col]; display.loc[idx,col]=('N/A' if pd.isna(v) else f'${v:,.2f}' if idx=='Ending value' else f'{v:.2%}')
    st.dataframe(display.rename(columns={'Benchmark':'SPY'}),use_container_width=True)
    st.caption('Month-end labels represent the final trading close of each month. Drawdown and volatility are '+('monthly-sampled' if freq==12 else 'daily-sampled')+'. CAGR withheld for periods shorter than one year. SPY is a frictionless benchmark; dividends and splits are reflected in adjusted prices. Taxes, cash interest and terminal liquidation costs are excluded.')
    if trades is not None:
        with st.expander('Monthly selections and trading costs',expanded=False):
            st.dataframe(trades,hide_index=True,use_container_width=True)
            st.download_button('Download trade history',trades.to_csv(index=False),'stockdraft_backtest_trades.csv','text/csv')
    st.download_button('Download historical equity curve',curve.to_csv(index_label='date'),'stockdraft_backtest_curve.csv','text/csv')
    st.download_button('Download performance metrics',summary.to_csv(),'stockdraft_backtest_metrics.csv','text/csv')
    st.warning('Limitations: the chosen universe may have survivorship or selection bias; missing prices stop the run rather than quietly dropping holdings. Past performance is not a forecast. The full accounting-based ranking has no verified historical point-in-time fundamental archive yet.')
