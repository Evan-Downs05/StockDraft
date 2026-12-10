"""V4.2 draft room and match centre. Session-only, no real-money prizes."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import hashlib
import numpy as np
import pandas as pd
import streamlit as st
from fantasy import new_league, make_pick, rosters, fixtures, week_dates, results, demo_prices
from draft_board import draft_rank, cpu_choice, CPU_NAMES, CPU_STYLES, forecast_fields
from game_ui import show_game, tile
from visual import esc
from stock_search import names_for, search_symbols, label


def today_et(): return datetime.now(ZoneInfo('America/New_York')).date()

def fnum(v,digits=1,sign=False):
    try:
        v=float(v)
        return (f'{v:+,.{digits}f}' if sign else f'{v:,.{digits}f}') if np.isfinite(v) else '—'
    except (TypeError,ValueError): return '—'

def cpu_run(l,board):
    if not l['cpu']: return
    while len(l['picks'])<len(l['order']):
        i=l['order'][len(l['picks'])]
        if i==l['slot']: break
        avail=[t for t in l['pool'] if t not in l['picks']]
        make_pick(l,cpu_choice(board,avail,i))

def fetch_history(l,through):
    import yfinance as yf
    first,_=week_dates(l,1); _,end=week_dates(l,through)
    symbols=list(dict.fromkeys(['SPY',*l['picks']]))
    parts=[]; bad=[]; progress=st.progress(0.,text='Loading Yahoo Finance adjusted closes…')
    for i in range(0,len(symbols),10):
        group=symbols[i:i+10]
        try:
            h=yf.download(group,start=str(first-timedelta(days=4)),end=str(end+timedelta(days=1)),auto_adjust=True,progress=False,threads=False,timeout=15)
            if h.empty: raise ValueError('No history')
            c=h['Close']
            if isinstance(c,pd.Series): c=c.to_frame(group[0])
            c.index=pd.to_datetime(c.index).tz_localize(None).normalize()
            parts.append(c); bad.extend(t for t in group if t not in c or c[t].dropna().empty)
        except Exception: bad.extend(group)
        progress.progress(min(1.,(i+len(group))/len(symbols)),text=f'Checked {i+len(group)} / {len(symbols)} symbols')
    progress.empty()
    return (pd.concat(parts,axis=1) if parts else pd.DataFrame()),bad


@st.cache_data(ttl=21600,show_spinner=False)
def yahoo_forecast(symbol):
    import yfinance as yf
    info=yf.Ticker(symbol).get_info()
    return forecast_fields(info,datetime.now(timezone.utc).isoformat())


def draft_room(l, board, key):
    i=len(l['picks']); n=len(l['names']); turn=l['order'][i]; teams=rosters(l)
    show_game(f'<div class="g-top"><div class="g-badge"><div class="g-big">{i+1}</div><div class="g-label">PICK</div></div><div><div class="g-label">ROUND {i//n+1} OF {l["rounds"]} · PICK {i+1} OF {len(l["order"])}</div><div class="g-name">{esc(l["names"][turn])} is on the clock</div><div class="g-small">Select a stock from the list, then draft it.</div></div></div>','#fbbf24')
    # Draft ticker: recent and upcoming turns together, rather than a separate page.
    strip=[]
    for j in range(max(0,i-3),min(len(l['order']),i+5)):
        done=j<i; active=j==i; col='#fbbf24' if active else '#34d399' if done else '#aabbd0'
        label=l['picks'][j] if done else 'ON CLOCK' if active else 'Upcoming'
        strip.append(f'<div style="flex:1;min-width:92px;padding:9px;border:1px solid {col if active else "#344862"};border-radius:10px;background:#0e1b2d"><div class="g-label">Pick {j+1}</div><div style="font-size:12px;color:{col};font-weight:800">{esc(label)}</div><div class="g-sub">{esc(l["names"][l["order"][j]])}</div></div>')
    show_game('<div style="display:flex;gap:7px;overflow-x:auto">'+''.join(strip)+'</div>')
    left,right=st.columns([3,1],gap='medium')
    with left:
        st.subheader('Available stocks')
        available=board[board.ticker.isin(l['pool']) & ~board.ticker.isin(l['picks'])].copy()
        if available.empty:
            st.warning('The original draft pool is not available in this dataset. Restore the original financial snapshot or reset this league.'); return
        a,b=st.columns([3,2]); search=a.text_input('Find a stock',placeholder='Ticker or company name',key=key+'_search'); sort=b.selectbox('Rank by',['Draft rank','Analyst target upside','Forward EPS change','Revenue growth','Price'],key=key+'_sort')
        if search.strip():
            names=names_for(available); matches,fuzzy=search_symbols(search,available.ticker.tolist(),names)
            if fuzzy and matches: st.caption('Did you mean '+ ' · '.join(label(t,names) for t in matches[:3])+'?')
            available=available[available.ticker.isin(matches)]
        sorts={'Draft rank':('draft_rank',True),'Analyst target upside':('target_upside',False),'Forward EPS change':('eps_change',False),'Revenue growth':('revenue_growth',False),'Price':('price',False)}
        col,asc=sorts[sort]; available=available.sort_values([col,'ticker'],ascending=[asc,True],na_position='last')
        st.caption(f'{len(available)} available · public draft rankings: 30% valuation, 40% quality, 30% historical growth. Your personal DNA does not affect these rankings.')
        if l['mode']=='real':
            with st.expander('Analyst projections / refresh missing estimates',expanded=False):
                st.caption('Yahoo Finance forward EPS and analyst target estimates, when supplied. Not a guaranteed forecast. Target upside uses the displayed saved closing price; EPS change compares forward EPS with trailing EPS, not a verified annual forecast. Missing data stays blank.')
                attempted=set(st.session_state.get(key+'_forecast_attempts',[]))
                missing=available[(available.forward_eps.isna()|available.target_mean_price.isna()) & ~available.ticker.isin(attempted)].ticker.head(25).tolist()
                if st.button(f'Check up to {len(missing)} missing estimates',disabled=not missing,key=key+'_forecast_fetch'):
                    cache=st.session_state.setdefault(key+'_forecast',{}); progress=st.progress(0.); failed=[]
                    for j,t in enumerate(missing):
                        try:
                            cache[t]=yahoo_forecast(t)
                            attempted.add(t)
                        except Exception as e:
                            failed.append(t)
                            if any(x in str(e).lower() for x in ('429','ratelimit','too many requests','rate limit')): break
                        progress.progress((j+1)/len(missing),text=f'Checking {t}')
                    progress.empty(); st.session_state[key+'_forecast_attempts']=list(attempted); st.session_state[key+'_forecast_notice']=f'Checked {j+1} stocks; {len(failed)} request failures. Yahoo may not publish estimates for every company.'; st.rerun()
                if key+'_forecast_notice' in st.session_state: st.caption(st.session_state[key+'_forecast_notice'])
        if available.empty: st.info('No stocks match your search. Clear the search to see the draft pool.'); return
        table=pd.DataFrame({'Rank':available.draft_rank,'Ticker':available.ticker,'Company':available.name,'Rating':available.draft_score,'Close $':available.price,'Forward EPS $':available.forward_eps,'EPS change %':100*available.eps_change,'Target upside %':100*available.target_upside,'Sales growth %':100*available.revenue_growth,'1Y return %':100*available.return_1y}).reset_index(drop=True)
        # Selection identity changes with any reordering so stale selections cannot draft a different ticker.
        sig=hashlib.sha256('|'.join(table.Ticker).encode()).hexdigest()[:12]
        selection=st.dataframe(table,hide_index=True,use_container_width=True,height=455,on_select='rerun',selection_mode='single-row',key=f'{key}_board_{i}_{sig}',column_config={
            'Rating':st.column_config.NumberColumn(format='%.1f',help='Public fundamental rating, not a projected return'), 'Close $':st.column_config.NumberColumn(format='$%.2f'), 'Forward EPS $':st.column_config.NumberColumn(format='$%.2f'), 'EPS change %':st.column_config.NumberColumn(format='%.1f%%'), 'Target upside %':st.column_config.NumberColumn(format='%.1f%%'), 'Sales growth %':st.column_config.NumberColumn(format='%.1f%%'), '1Y return %':st.column_config.NumberColumn(format='%.1f%%')})
        rows=selection.selection.rows
        if rows and 0<=rows[0]<len(table):
            t=table.iloc[rows[0]].Ticker; row=available[available.ticker==t].iloc[0]
            show_game(f'<div class="g-top"><div class="g-badge"><div class="g-big">{fnum(row.draft_score)}</div><div class="g-label">RATING</div></div><div><div class="g-name">{esc(t)} · {esc(row["name"])}</div><div class="g-small">{esc(row.get("sector",""))} · Close date: {esc(row.get("price_date","—"))}</div></div></div><div class="g-stats">'+tile('Quality',fnum(row.quality_score))+tile('Value',fnum(row.Valuation))+tile('Growth',fnum(row.Growth))+'</div>')
            if l['mode']=='real': st.caption(f'Analyst estimates retrieved: {row.get("forecast_date") if pd.notna(row.get("forecast_date")) and row.get("forecast_date") else "not available"} · Historical sales growth is not projected growth.')
            if st.button('Draft '+t,type='primary',use_container_width=True,key=f'{key}_draft_{i}'):
                make_pick(l,t); st.rerun()
        else: st.caption('Select a row to inspect and draft a stock.')
    with right:
        manager=l['slot'] if l['cpu'] else turn
        st.subheader('Your team' if l['cpu'] else 'Current team')
        show_game(f'<div class="g-name">{esc(l["names"][manager])}</div><div class="g-small">{len(teams[manager])}/{l["rounds"]} slots filled</div>'+''.join(f'<div class="g-line"></div><div class="g-row"><strong>{esc(t)}</strong><span>Drafted</span></div>' for t in teams[manager])+''.join('<div class="g-line"></div><div class="g-small">Open roster slot</div>' for _ in range(l['rounds']-len(teams[manager]))),'#34d399')
        st.caption('Recent picks')
        for j in range(i-1,max(-1,i-7),-1): st.write(f'**{j+1}. {l["picks"][j]}** · {l["names"][l["order"][j]]}')
    with st.expander('Full draft board',expanded=False):
        st.dataframe(pd.DataFrame({name:teams[j]+['—']*(l['rounds']-len(teams[j])) for j,name in enumerate(l['names'])},index=[f'Round {r+1}' for r in range(l['rounds'])]),use_container_width=True)


def matchup(l,g):
    a,b=g['i'],g['j']; names=l['names']; aa,bb=g['a'],g['b']; r=rosters(l)
    outcome='Pending · missing price history' if aa is None or bb is None else ('Tie game' if aa==bb else names[a if aa>bb else b]+' wins by '+fnum(abs(aa-bb))+' pts')
    body=f'<div class="g-scoreboard"><div><div class="g-team">{esc(names[a])}</div><div class="g-big" style="color:#34d399">{fnum(aa)}</div><div class="g-small">Avg return {fnum(aa/(10*len(r[a])) if aa is not None else None,2,True)}%</div></div><strong>VS</strong><div><div class="g-team">{esc(names[b])}</div><div class="g-big" style="color:#a78bfa">{fnum(bb)}</div><div class="g-small">Avg return {fnum(bb/(10*len(r[b])) if bb is not None else None,2,True)}%</div></div></div><div class="g-line"></div>'
    body+='<div class="g-row"><span class="g-label">STOCK / WEEKLY RETURN / PTS</span><span class="g-label">PTS / RETURN / STOCK</span></div>'
    for x,y in zip(r[a],r[b]):
        sx=g['scores'].get(x,{}); sy=g['scores'].get(y,{})
        def stock(t,s):
            v=s.get('points'); ret=s.get('stock_return'); color='#34d399' if v is not None and v>=0 else '#fb7185' if v is not None else '#94a3b8'
            return f'<strong>{esc(t)}</strong><div class="g-small">{fnum(ret*100 if ret is not None else None,2,True)}%</div><strong style="color:{color}">{fnum(v,2,True)} pts</strong>'
        body+=f'<div class="g-row" style="margin:10px 0;align-items:center"><div>{stock(x,sx)}</div><div style="text-align:right">{stock(y,sy)}</div></div>'
    show_game(body+f'<div class="g-line"></div><div class="g-label">{esc(outcome)}</div>')


def render_league(rank,mode):
    key='sd_fantasy_v42_'+mode; pkey=key+'_history'; l=st.session_state.get(key)
    board=draft_rank(rank,st.session_state.get(key+'_forecast',{}))
    st.header('Fantasy League')
    st.caption('Draft real companies. Compete on weekly stock performance. Free-to-play, local prototype.')
    if mode=='demo': st.warning('Fictional league: synthetic prices, no real market performance or analyst estimates.')
    if l is None:
        pool=board.ticker.tolist() if not board.empty else []
        show_game('<div class="g-label">STOCKDRAFT FANTASY</div><div class="g-big">Build your team.</div><div class="g-small">Draft once. Follow weekly matchups. Every 1% gained earns 10 points; losses subtract points.</div>','#fbbf24')
        a,b,c=st.columns(3); n=a.selectbox('Managers',[4,6,8,10],index=3 if len(pool)>=50 else 0); rounds=b.selectbox('Roster size',[3,4,5],index=2 if len(pool)>=50 else 0); season=c.selectbox('Season',['Historical replay','Upcoming season'],disabled=mode=='demo')
        name=st.text_input('Team name','The Value Kings',max_chars=32); a,b=st.columns(2); style=a.selectbox('Play mode',['Solo vs computer','Local pass-and-play']); cpu=style.startswith('Solo'); slot=b.selectbox('Draft position',list(range(1,n+1)),index=min(4,n-1))-1 if cpu else 0
        names=[CPU_NAMES[j] if cpu else f'Team {j+1}' for j in range(n)]
        if cpu: names[slot]=name.strip()
        else:
            with st.expander('Manager names'):
                names=[st.text_input(f'Manager {j+1}',value=names[j],key=f'{key}_name_{j}',max_chars=32) for j in range(n)]
        st.caption(f'{n*rounds} distinct stocks required · {len(pool)} eligible · {n-1} weekly games per team · all roster stocks start.')
        if st.button('Enter draft room',type='primary',use_container_width=True,disabled=len(pool)<n*rounds,key=key+'_create'):
            try:
                st.session_state[key]=new_league(names,rounds,pool,mode,'replay' if mode=='demo' or season.startswith('Historical') else 'live',today_et(),slot,cpu); st.rerun()
            except ValueError as e: st.error(str(e))
        if len(pool)<n*rounds: st.info('Choose a smaller league or collect more eligible stocks in Discover.')
        return
    complete=len(l['picks'])==len(l['order']); lock=date.fromisoformat(l['anchor'])
    if not complete:
        if l['season']=='live' and today_et()>lock: st.error('Draft deadline passed. Reset to create a new season.')
        else:
            # Never silently substitute a changed universe during a draft.
            missing=set(l['pool'])-set(board.get('ticker',[]))
            if missing: st.warning('Some original draft candidates are missing from the current eligible data. Restore your original snapshot or reset the league.')
            else:
                cpu_run(l,board); complete=len(l['picks'])==len(l['order'])
                if not complete: draft_room(l,board,key)
    if complete:
        st.caption('Historical replay uses current stock selection and past prices; it is a game, not a point-in-time investment backtest.' if l['season']=='replay' else 'Upcoming season · fixed rosters · scores unlock after each completed week.')
        completed=[w for w in range(1,len(l['names'])) if week_dates(l,w)[1]<today_et()]
        if completed:
            weekkey=key+'_week'; st.session_state.setdefault(weekkey,completed[0]); through=min(st.session_state[weekkey],completed[-1]); st.session_state[weekkey]=through
            if mode=='demo': prices=demo_prices(l)
            else:
                saved=st.session_state.get(pkey)
                if saved is None or saved[0]<completed[-1]:
                    with st.spinner('Loading weekly Yahoo Finance closes for drafted stocks…'):
                        prices,bad=fetch_history(l,completed[-1]); st.session_state[pkey]=(completed[-1],prices,bad)
                saved=st.session_state[pkey]; prices=saved[1]
                if saved[2]: st.caption('Some price histories unavailable: '+', '.join(saved[2])+'. Affected matchups remain pending.')
                if st.button('Refresh prices',key=key+'_fetch'):
                    st.session_state.pop(pkey,None); st.rerun()
            start,end=week_dates(l,through); a,b,c=st.columns([1,3,1]);
            if a.button('← Previous',disabled=through==completed[0],key=key+'_prev'): st.session_state[weekkey]=through-1; st.rerun()
            b.markdown(f'**Week {through}** · {start.strftime("%b %d")} – {end.strftime("%b %d")}')
            if c.button('Next →',disabled=through==completed[-1],key=key+'_next'): st.session_state[weekkey]=through+1; st.rerun()
            if not prices.empty:
                table,games=results(l,prices,through,today_et()); selected=[g for g in games if g['week']==through]; selected.sort(key=lambda g:0 if l['slot'] in (g['i'],g['j']) else 1)
                if selected:
                    st.subheader('Your matchup' if l['cpu'] else 'Match of the week'); matchup(l,selected[0]);
                    market=next((s['market_return'] for s in selected[0]['scores'].values()),None)
                    if market is not None: st.caption(f'SPY weekly return: {market*100:+.2f}% · for comparison only, not scored.')
                with st.expander('Other matchups',expanded=False):
                    for g in selected[1:]: matchup(l,g)
                st.subheader('Standings'); standings=pd.DataFrame(table); standings.insert(0,'Rank',[1+sum((other['W']+.5*other['T'],round(other['PF'],2))>(r['W']+.5*r['T'],round(r['PF'],2)) for other in table) for r in table]); st.dataframe(standings,hide_index=True,use_container_width=True,column_config={'PF':st.column_config.NumberColumn('Points for',format='%.2f')})
                if any(g['a'] is None or g['b'] is None for g in games): st.caption('Provisional standings · missing games are excluded, not counted as losses.')
                if through==len(l['names'])-1 and games and all(g['a'] is not None and g['b'] is not None for g in games):
                    best=(table[0]['W']+.5*table[0]['T'],round(table[0]['PF'],2)); winners=[r['Team'] for r in table if (r['W']+.5*r['T'],round(r['PF'],2))==best]; st.success('Season complete · '+', '.join(winners)+' '+('tie for first.' if len(winners)>1 else 'wins the league.'))
            else: st.warning('No usable price history. Refresh prices to retry. No fictional prices are substituted.')
        else: st.info(f'First matchup ends {week_dates(l,1)[1]}. Scores appear after the week closes.')
        with st.expander('Rosters and season schedule',expanded=False):
            for j,team in enumerate(rosters(l)): st.write(f'**{l["names"][j]}** · '+', '.join(team))
            for w,pairs in enumerate(fixtures(len(l['names'])),1): st.write(f'Week {w} · '+' | '.join(f'{l["names"][i]} vs {l["names"][j]}' for i,j in pairs))
    with st.expander('How scoring works / reset league',expanded=False):
        st.markdown('**Every 1% weekly adjusted-close return = 10 points.** +3% = +30 points; −2% = −20 points. Add the points from every roster stock; the higher total wins. All teams have equal roster size and equal stock weights. Dividends are reflected in adjusted closes. Market return and drawdown are context only. Quarterly fundamental bonuses are not scored in this version.')
        st.caption('Local session only. V4.1 leagues are not migrated because scoring changed. No real-money stakes.')
        confirm=st.checkbox('Delete this session’s league',key=key+'_confirm')
        if st.button('Reset league',disabled=not confirm,key=key+'_reset'):
            for k in list(st.session_state.keys()):
                if k.startswith(key): st.session_state.pop(k,None)
            st.rerun()
