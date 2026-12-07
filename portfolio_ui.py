"""Streamlit V4 panels. Session-private; no account storage or real orders."""
from __future__ import annotations
import hashlib
import pandas as pd
import streamlit as st
from portfolio import (new_book,ledger,trade,toggle_watch,sync_quotes,put_quote,valuation,record_mark,allocation_stats,history_risk,export_book,import_book,cents,quote_date)
from visual import esc, number


def get_book(mode):
    key='sd_paper_'+mode
    if key not in st.session_state: st.session_state[key]=new_book(mode)
    return st.session_state[key]


def cashfmt(x): return 'Unavailable' if x is None else f'${x:,.2f}'
def pct(x): return 'Unavailable' if x is None else f'{x:+.2%}'


def watch_callback(mode,ticker):
    toggle_watch(get_book(mode),ticker)


def card_actions(r,mode,key):
    t=str(r['ticker']); book=get_book(mode)
    a,b=st.columns(2)
    a.button('★ Remove from watchlist' if t in book['watchlist'] else '☆ Add to watchlist',key=key+'_watch',on_click=watch_callback,args=(mode,t),use_container_width=True)
    if b.button('Draft into virtual portfolio',key=key+'_draft',use_container_width=True):
        # Navigation widget state is set in its callback on the next run instead of mutating an instantiated widget.
        st.session_state.sd_pending_ticker=t
        st.session_state.sd_pending_page='Portfolio'
        st.rerun()


def eligible_quotes(frame,book):
    expected='FICTIONAL DEMO' if book['mode']=='demo' else 'Yahoo Finance'; quotes={}
    if not frame.empty:
        for _,r in frame.iterrows():
            if r.get('source')!=expected or r.get('currency')!='USD': continue
            try:
                p=cents(r.get('price')); d=quote_date(r.get('price_date'),book['mode'])
                quotes[r['ticker']]={'cents':p,'date':d}
            except (ValueError,TypeError): pass
    for t,q in book['quotes'].items():
        if t not in quotes or q['date']>=quotes[t]['date']: quotes[t]=q
    return quotes


def refresh_quotes(book):
    import yfinance as yf
    _,held,_=ledger(book); symbols=list(dict.fromkeys([*held,*book['watchlist']]))
    if not symbols: st.info('Add a holding or watchlist company first.'); return
    if len(symbols)>50: st.warning('Refreshing up to 50 symbols per request; holdings are prioritized.')
    progress=st.progress(0.); errors=[]; updated=0
    for i,t in enumerate(symbols[:50]):
        try:
            h=yf.Ticker(t).history(period='5d',auto_adjust=False,timeout=12)
            c=h['Close'].dropna(); put_quote(book,t,float(c.iloc[-1]),c.index[-1].date().isoformat()); updated+=1
        except Exception as e:
            errors.append(t)
            if any(x in str(e).lower() for x in ('429','rate limit','ratelimit','too many requests')): break
        progress.progress((i+1)/min(50,len(symbols)),text=f'Checking {t}')
    progress.empty(); record_mark(book)
    st.session_state['sd_quote_message']=f'Updated {updated} closing quotes; {len(errors)} failed. Unchanged quotes remain dated.'


def panel_trade(book,rank,mode):
    _,held,_=ledger(book); q=eligible_quotes(rank,book)
    allowed=set(rank.loc[rank['eligible'].fillna(False),'ticker']) if not rank.empty else set()
    symbols=sorted((allowed|set(held)|set(book['watchlist']))&set(q))
    if not symbols: st.info('Collect financial records in Discover to draft your first stock.'); return
    pending=st.session_state.pop('sd_pending_ticker',None)
    widget='sd_trade_ticker_'+mode
    if pending in symbols: st.session_state[widget]=pending
    if st.session_state.get(widget) not in symbols: st.session_state.pop(widget,None)
    ticker=st.selectbox('Select stock',symbols,key=widget)
    quote=q[ticker]; price=quote['cents']/100
    side=st.radio('Order type',['BUY','SELL'],horizontal=True,key='sd_side_'+mode)
    qty=st.number_input('Whole shares',min_value=1,max_value=1000000,value=1,step=1,key='sd_qty_'+mode)
    cash,holdings,_=ledger(book); owned=holdings.get(ticker,{}).get('shares',0)
    a,b,c=st.columns(3); a.metric('Closing price',cashfmt(price)); b.metric('Order value',cashfmt(price*qty)); c.metric('Shares owned',owned)
    st.caption(f"Price date: {quote['date']} · simulated closing-price execution, no real money or live exchange orders.")
    if st.button('Confirm virtual '+side.lower(),type='primary',key='sd_order_'+mode):
        try:
            if side=='BUY' and ticker not in allowed: raise ValueError('New buys require an eligible company in the current research database.')
            trade(book,ticker,side,int(qty),price,quote['date']); st.session_state['sd_trade_message']=f'{side} {qty} × {ticker} at {cashfmt(price)} (virtual).'; st.rerun()
        except ValueError as e: st.error(str(e))


def save_panel(book,mode):
    with st.expander('Save, restore or reset your portfolio',expanded=False):
        st.caption('Guest portfolios are private to this browser session. Save a JSON backup before closing or rebooting. No accounts or permanent server storage yet.')
        st.download_button('Download portfolio backup',export_book(book),f'stockdraft_{mode}_portfolio.json','application/json',key='sd_save_'+mode)
        upload=st.file_uploader('Restore a StockDraft portfolio JSON',type='json',key='sd_restore_'+mode)
        if upload is not None and st.button('Replace current portfolio with backup',key='sd_import_'+mode):
            try:
                st.session_state['sd_paper_'+mode]=import_book(upload.getvalue(),mode); st.session_state['sd_trade_message']='Portfolio restored.'; st.rerun()
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e: st.error(f'Backup rejected: {e}')
        start=st.selectbox('Starting virtual cash (USD)',[10000,50000,100000,250000,1000000],index=2,key='sd_start_'+mode)
        confirm=st.checkbox('I understand resetting deletes this session’s portfolio, watchlist and trades.',key='sd_reset_confirm_'+mode)
        if st.button('Reset virtual portfolio',disabled=not confirm,key='sd_reset_'+mode):
            st.session_state['sd_paper_'+mode]=new_book(mode,start); st.session_state.pop('sd_risk_'+mode,None); st.rerun()


def risk_panel(book,v,mode):
    if mode=='demo': st.caption('Historical market risk is unavailable for fictional companies.'); return
    if v['holdings'].empty or not v['equity'] or v['missing']: return
    d=v['holdings']; w=dict(zip(d.Ticker,d['Market value ($)']/v['equity'])); cashw=v['cash']/v['equity']; signature=tuple(sorted(w.items()))+(('CASH',cashw),)
    if len(w)>20: st.info('Historical risk analysis supports up to 20 current holdings.'); return
    st.caption('Optional historical comparison: hypothetical daily-rebalanced current weights versus SPY over overlapping Yahoo adjusted-close history. This is not your actual past portfolio performance; no look-ahead claims.')
    if st.button('Calculate historical risk vs SPY',key='sd_hist_'+mode):
        try:
            import yfinance as yf
            series={}
            with st.spinner('Retrieving adjusted closing prices…'):
                for t in dict.fromkeys([*w,'SPY']):
                    h=yf.Ticker(t).history(period='1y',auto_adjust=True,timeout=15)
                    if h.empty: raise ValueError(f'No history for {t}.')
                    s=h['Close'].dropna(); s.index=pd.to_datetime(s.index).date; series[t]=s
                prices=pd.DataFrame(series)
                result=history_risk(prices,w,cashw)
            st.session_state['sd_risk_'+mode]=(signature,result)
        except Exception as e: st.warning(f'Historical risk unavailable: {e}')
    saved=st.session_state.get('sd_risk_'+mode)
    if saved and saved[0]==signature:
        r=saved[1]; a,b,c,d=st.columns(4)
        a.metric('Annualized volatility',f"{r['volatility']:.1%}"); b.metric('Sharpe (0% risk-free)',number(r['sharpe'],2)); c.metric('Beta vs SPY',number(r['beta'],2)); d.metric('Maximum drawdown',f"{r['drawdown']:.1%}")
        st.line_chart(r['curve']); st.caption(f"{r['days']} overlapping daily returns · hypothetical allocation {pct(r['return'])} vs SPY {pct(r['benchmark_return'])}. Adjusted prices include dividend effects; simulated trading ledger does not.")


def render_portfolio(rank,mode):
    book=get_book(mode); sync_quotes(book,rank); v=valuation(book,rank)
    st.subheader('My virtual portfolio'); st.caption('PAPER TRADING · USD · '+('FICTIONAL DEMO' if mode=='demo' else 'YAHOO FINANCE CLOSING PRICES'))
    st.markdown(f'<div class="sd-profile" style="--accent:#2dd4bf"><div class="sd-kicker">YOUR VIRTUAL ACCOUNT VALUE</div><div class="sd-dna">{esc(cashfmt(v["equity"]))}</div><div class="sd-sub">Total return: {esc(pct(v["return"]))} · Starting balance: {esc(cashfmt(book["initial_cents"]/100))}</div></div>',unsafe_allow_html=True)
    a,b,c=st.columns(3); a.metric('Available cash',cashfmt(v['cash'])); b.metric('Unrealized gain/loss',cashfmt(v['unrealized'])); c.metric('Realized gain/loss',cashfmt(v['realized']))
    if v['missing']: st.warning('Missing marks: '+', '.join(v['missing'])+'. Full account value unavailable.')
    if not v['holdings'].empty and v['holdings'].Stale.any(): st.warning('Some prices are older than seven days. Account value uses dated marks, not live prices.')
    if st.session_state.get('sd_trade_message'): st.success(st.session_state.pop('sd_trade_message'))
    if mode=='real':
        if st.button('Refresh holding and watchlist prices',key='sd_refresh_portfolio'):
            refresh_quotes(book); st.rerun()
        if st.session_state.get('sd_quote_message'): st.caption(st.session_state['sd_quote_message'])
    if st.button('Record account value',key='sd_record_'+mode): record_mark(book); st.rerun()
    if book['marks']:
        hist=pd.DataFrame(book['marks']); hist['time']=pd.to_datetime(hist.time,utc=True); hist['Account value ($)']=hist.equity_cents/100
        st.line_chart(hist.set_index('time')['Account value ($)']); st.caption('Recorded account values at trade/refresh/checkpoint times; not a reconstructed daily history.')
    st.markdown('### Make a virtual trade'); panel_trade(book,rank,mode)
    st.markdown('### Your holdings')
    if v['holdings'].empty: st.info('Your draft is empty. Pick a company in Discover or use the trade form above.')
    else:
        cols=['Ticker','Company','Shares','Avg cost ($)','Price ($)','Quote date','Market value ($)','Unrealized P/L ($)']
        st.dataframe(v['holdings'][cols].round(2),hide_index=True,use_container_width=True)
        stats=allocation_stats(v)
        if stats:
            st.markdown('### Portfolio health')
            a,b,c=st.columns(3); a.metric('Holdings fit / 100',number(stats['match_score'])); b.metric('Holdings quality / 100',number(stats['quality_score'])); c.metric('Est. annual dividends',cashfmt(stats['annual_income']))
            a,b,c=st.columns(3); a.metric('Estimated beta',number(stats['beta'],2)); b.metric('Largest holding',f"{stats['largest']:.1%}"); c.metric('Effective holdings',number(1/stats['concentration'],1))
            sectors=stats['sectors'].copy(); sectors.loc['Cash']=v['cash']/v['equity']; st.bar_chart((sectors*100).rename('Allocation %'))
            if stats['largest']>.25: st.warning('Concentration: one stock represents more than 25% of your total virtual account.')
            if len(stats['sectors'])<3: st.caption('Your stock holdings span fewer than three sectors. Concentration may increase risk.')
            st.caption('Fit and quality are market-value-weighted across stocks, excluding cash. Beta includes cash at zero beta. Dividend estimate uses trailing yield, not promised income; incomplete metric coverage displays unavailable.')
            with st.expander('Historical risk and benchmark',expanded=False): risk_panel(book,v,mode)
    with st.expander('Transaction history',expanded=False):
        if book['trades']:
            trades=pd.DataFrame(book['trades']); trades['price ($)']=trades.price_cents/100; trades['amount ($)']=trades['price ($)']*trades.shares
            table=trades.drop(columns='price_cents').iloc[::-1]; st.dataframe(table,hide_index=True,use_container_width=True); st.download_button('Export transactions CSV',table.to_csv(index=False),'stockdraft_virtual_trades.csv','text/csv',key='sd_export_trades_'+mode)
        else: st.caption('No transactions yet.')
    save_panel(book,mode)
    st.caption('Educational simulation. No commissions, slippage, taxes, actual dividend credits or automatic split/corporate-action adjustments. Real-world execution and returns differ.')


def render_watchlist(rank,mode):
    book=get_book(mode); sync_quotes(book,rank); st.subheader('My watchlist'); st.caption('Save companies to research later. Separate from your virtual holdings.')
    options=sorted(rank.ticker.unique()) if not rank.empty else []
    if options:
        t=st.selectbox('Find a collected company',options,index=None,key='sd_watch_search_'+mode)
        if st.button('Add company',disabled=t is None or t in book['watchlist'],key='sd_watch_add_'+mode): toggle_watch(book,t); st.rerun()
    if not book['watchlist']: st.info('Your watchlist is empty. Use the star under any of your Starting Five.'); save_panel(book,mode); return
    q=eligible_quotes(rank,book); lookup=rank.set_index('ticker').to_dict('index') if not rank.empty else {}
    for t in book['watchlist']:
        r=lookup.get(t,{}); price=q.get(t); label=cashfmt(price['cents']/100) if price else 'No price'
        with st.container(border=True):
            st.markdown(f'**{t} — {r.get("name",t)}**')
            a,b,c=st.columns(3); a.metric('Price (USD)',label); b.metric('Fit / 100',number(r.get('match_score'))); c.metric('Value / 100',number(r.get('value_score')))
            st.caption('Closing price date: '+(price['date'] if price else 'Unavailable'))
            a,b=st.columns(2)
            if a.button('Remove',key='sd_remove_'+mode+t): toggle_watch(book,t); st.rerun()
            if b.button('Draft into portfolio',key='sd_watch_trade_'+mode+t): st.session_state.sd_pending_ticker=t; st.session_state.sd_pending_page='Portfolio'; st.rerun()
    if mode=='real' and st.button('Refresh watchlist prices',key='sd_refresh_watch'):
        refresh_quotes(book); st.rerun()
    if mode=='real' and st.session_state.get('sd_quote_message'): st.caption(st.session_state['sd_quote_message'])
    save_panel(book,mode)
