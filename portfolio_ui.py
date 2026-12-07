"""Streamlit V4 panels. Session-private; no account storage or real orders."""
from __future__ import annotations
import hashlib
import pandas as pd
import streamlit as st
from portfolio import (new_book,ledger,trade,toggle_watch,sync_quotes,put_quote,valuation,record_mark,allocation_stats,history_risk,export_book,import_book,cents,quote_date)
from visual import esc, number, finite, business_intro, risk_note
from game_ui import show_game, stock_tile, tile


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
    a.button('★ Remove from scouting list' if t in book['watchlist'] else '☆ Scout this stock',key=key+'_watch',on_click=watch_callback,args=(mode,t),use_container_width=True)
    if b.button('Sign to my squad',key=key+'_draft',use_container_width=True):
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
    st.header('My Squad'); st.caption('VIRTUAL PORTFOLIO · USD · '+('FICTIONAL DEMO' if mode=='demo' else 'YAHOO FINANCE CLOSING PRICES'))
    stats=allocation_stats(v); color='#fb7185' if v['return'] is not None and v['return']<0 else '#34d399'
    show_game(f'<div class="g-label">SQUAD VALUE</div><div class="g-big">{esc(cashfmt(v["equity"]))}</div><div class="g-sub">{esc(pct(v["return"]))} all time · Started with {esc(cashfmt(book["initial_cents"]/100))}</div><div class="g-stats">'+''.join(tile(k,x) for k,x in [('Available cash',cashfmt(v['cash'])),('Squad fit',number(stats.get('match_score'))),('Holdings',str(len(v['holdings'])))])+'</div>',color)
    if v['missing']: st.warning('Missing marks: '+', '.join(v['missing'])+'. Full account value unavailable.')
    if not v['holdings'].empty and v['holdings'].Stale.any(): st.warning('Some closing prices are older than seven days.')
    if st.session_state.get('sd_trade_message'): st.success(st.session_state.pop('sd_trade_message'))
    if mode=='real':
        if st.button('Refresh squad prices',key='sd_refresh_portfolio'): refresh_quotes(book); st.rerun()
        if st.session_state.get('sd_quote_message'): st.caption(st.session_state['sd_quote_message'])
    if book['marks']:
        hist=pd.DataFrame(book['marks']); hist['time']=pd.to_datetime(hist.time,utc=True); hist['Account value ($)']=hist.equity_cents/100
        st.line_chart(hist.set_index('time')['Account value ($)']); st.caption('Recorded account values, not reconstructed daily history.')
    st.subheader('Starting lineup')
    if v['holdings'].empty: st.info('Your squad is empty. Sign a stock from Discover or use the transfer market below.')
    else:
        for start in range(0,len(v['holdings']),3):
            cols=st.columns(3)
            for col,(_,r) in zip(cols,v['holdings'].iloc[start:start+3].iterrows()):
                with col:
                    gain=r['Unrealized P/L ($)']/r['Cost ($)'] if r['Cost ($)'] else 0
                    show_game(stock_tile(r.Ticker,r.Company,number(r.get('match_score')),f"{r.Shares} shares · {pct(gain)}",[('Value',cashfmt(r['Market value ($)'])),('P/L',cashfmt(r['Unrealized P/L ($)'])),('Quality',number(r.get('quality_score')))],'#34d399' if gain>=0 else '#fb7185'))
    st.subheader('Transfer market'); panel_trade(book,rank,mode)
    if stats:
        st.subheader('Squad insight')
        note='A single stock represents more than 25% of your total account. Consider concentration risk.' if stats['largest']>.25 else ('Your holdings cover fewer than three sectors. Consider diversification.' if len(stats['sectors'])<3 else 'Your holdings span multiple sectors. Check the detailed allocation and risk report.')
        show_game('<div class="g-label">MANAGER TIP</div><div class="g-name">'+esc(note)+'</div><div class="g-stats">'+''.join(tile(k,x) for k,x in [('Quality',number(stats.get('quality_score'))),('Beta',number(stats.get('beta'),2)),('Largest holding',f"{stats['largest']:.1%}")])+'</div>','#fbbf24')
    with st.expander('Performance and detailed squad statistics',expanded=False):
        a,b=st.columns(2); a.metric('Unrealized gain/loss',cashfmt(v['unrealized'])); b.metric('Realized gain/loss',cashfmt(v['realized']))
        if st.button('Record account value',key='sd_record_'+mode): record_mark(book); st.rerun()
        if not v['holdings'].empty: st.dataframe(v['holdings'].round(2),hide_index=True,use_container_width=True)
        if stats:
            a,b=st.columns(2); a.metric('Est. annual dividends',cashfmt(stats['annual_income'])); b.metric('Effective holdings',number(1/stats['concentration'],1))
            sectors=stats['sectors'].copy(); sectors.loc['Cash']=v['cash']/v['equity']; st.bar_chart((sectors*100).rename('Allocation %'))
            st.caption('Fit and quality are market-value-weighted across stocks, excluding cash. Beta includes cash at zero beta. Dividends are estimated from trailing yield, not promised income.')
            risk_panel(book,v,mode)
    with st.expander('Transaction history',expanded=False):
        if book['trades']:
            trades=pd.DataFrame(book['trades']); trades['price ($)']=trades.price_cents/100; trades['amount ($)']=trades['price ($)']*trades.shares
            table=trades.drop(columns='price_cents').iloc[::-1]; st.dataframe(table,hide_index=True,use_container_width=True); st.download_button('Export transactions CSV',table.to_csv(index=False),'stockdraft_virtual_trades.csv','text/csv',key='sd_export_trades_'+mode)
        else: st.caption('No transactions yet.')
    save_panel(book,mode)
    st.caption('Educational simulation. No commissions, slippage, taxes, actual dividend credits or automatic corporate-action adjustments. No real money.')


def render_watchlist(rank,mode):
    book=get_book(mode); sync_quotes(book,rank); st.header('Scouting List'); st.caption('Find your next signing · '+str(len(book['watchlist']))+' prospects on your radar')
    options=sorted(rank.ticker.unique()) if not rank.empty else []
    if options:
        t=st.selectbox('Scout a collected company',options,index=None,key='sd_watch_search_'+mode)
        if st.button('Add to scouting list',disabled=t is None or t in book['watchlist'],key='sd_watch_add_'+mode): toggle_watch(book,t); st.rerun()
    if not book['watchlist']: st.info('No prospects yet. Scout any stock from Discover.'); save_panel(book,mode); return
    q=eligible_quotes(rank,book); lookup=rank.set_index('ticker').to_dict('index') if not rank.empty else {}
    for t in book['watchlist']:
        r=lookup.get(t,{}); price=q.get(t); label=cashfmt(price['cents']/100) if price else 'No price'; show_game(stock_tile(t,r.get('name',t),number(r.get('match_score')),str(r.get('sector','Research record unavailable')),[('Closing price',label),('Value',number(r.get('value_score'))),('Quality',number(r.get('quality_score')))],'#a78bfa'))
        st.caption('Price date: '+(price['date'] if price else 'Unavailable'))
        a,b=st.columns(2)
        if a.button('Sign to squad',key='sd_watch_trade_'+mode+t,type='primary'): st.session_state.sd_pending_ticker=t; st.session_state.sd_pending_page='Portfolio'; st.rerun()
        if b.button('Remove prospect',key='sd_remove_'+mode+t): toggle_watch(book,t); st.rerun()
        with st.expander('Scout report — '+t,expanded=False):
            if r: st.write(business_intro(r)); st.write('**Growth:** '+growth_note(r)); st.write('**Watch out:** '+risk_note(r))
            else: st.caption('Collect this company’s financial record to view its scout report.')
    if mode=='real' and st.button('Refresh prospect prices',key='sd_refresh_watch'):
        refresh_quotes(book); st.rerun()
    if mode=='real' and st.session_state.get('sd_quote_message'): st.caption(st.session_state['sd_quote_message'])
    save_panel(book,mode)
