"""Session-only league UI. Yahoo history is fetched only on explicit request."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import streamlit as st
from fantasy import new_league, make_pick, rosters, fixtures, week_dates, results, demo_prices
from game_ui import show_game, tile, stock_tile
from visual import esc, number
from engine import FACTORS


def today_et(): return datetime.now(ZoneInfo('America/New_York')).date()


def cpu_run(l, rank):
    if not l['cpu']: return
    # Different computer managers prefer different financial attributes.
    lookup=rank.set_index('ticker') if not rank.empty else pd.DataFrame()
    while len(l['picks'])<len(l['order']):
        i=l['order'][len(l['picks'])]
        if i==l['slot']: break
        avail=[t for t in l['pool'] if t not in l['picks']]
        factor=list(FACTORS)[i%len(FACTORS)]
        def score(t):
            if t not in lookup.index: return -1
            v=lookup.loc[t].get(factor,np.nan); m=lookup.loc[t].get('match_score',np.nan)
            return .8*(float(v) if pd.notna(v) else 0)+.2*(float(m) if pd.notna(m) else 0)
        make_pick(l,max(avail,key=score))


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


def matchup(l,g):
    a,b=g['i'],g['j']; names=l['names']; aa,bb=g['a'],g['b']; r=rosters(l)
    def pts(v): return '—' if v is None else f'{v:.1f}'
    outcome='Pending · missing price history' if aa is None or bb is None else ('Draw' if aa==bb else names[a if aa>bb else b]+' wins')
    body=f'<div class="g-scoreboard"><div><div class="g-team">{esc(names[a])}</div><div class="g-big" style="color:#34d399">{pts(aa)}</div></div><strong>VS</strong><div><div class="g-team">{esc(names[b])}</div><div class="g-big" style="color:#a78bfa">{pts(bb)}</div></div></div><div class="g-line"></div>'
    for x,y in zip(r[a],r[b]):
        sx=g['scores'].get(x,{}); sy=g['scores'].get(y,{})
        body+=f'<div class="g-row" style="margin:8px 0"><span>{esc(x)} <strong>{pts(sx.get("points"))}</strong></span><span><strong>{pts(sy.get("points"))}</strong> {esc(y)}</span></div>'
    show_game(body+f'<div class="g-line"></div><div class="g-label">{esc(outcome)}</div>')
    with st.expander('Point breakdown',expanded=False):
        rows=[]
        for i in (a,b):
            for t in r[i]:
                s=g['scores'].get(t)
                rows.append(dict(Team=names[i],Stock=t,**({'Return %':100*s['stock_return'],'SPY %':100*s['market_return'],'Return pts':s['return_points'],'Excess pts':s['excess_points'],'Risk penalty':s['risk_penalty'],'Total pts':s['points']} if s else {'Total pts':None})))
        st.dataframe(pd.DataFrame(rows).round(2),hide_index=True,use_container_width=True)


def render_league(rank,mode):
    key='sd_fantasy_'+mode; pkey=key+'_history'; l=st.session_state.get(key)
    st.header('Fantasy League'); st.caption('DRAFT · COMPETE · CLIMB THE TABLE  /  FREE-TO-PLAY')
    show_game('<div class="g-label">STOCKDRAFT LEAGUE</div><div class="g-big">Build a winning team.</div><div class="g-small">Exclusive stock picks. Weekly head-to-head battles. Market-powered fantasy points.</div>','#fbbf24')
    if mode=='demo': st.warning('Fictional league: synthetic prices and results, never real market performance.')
    st.caption('Local prototype: solo versus computer managers or pass-and-play on this browser. No online multiplayer or account storage yet.')
    if l is None:
        pool=rank.loc[rank.eligible,'ticker'].drop_duplicates().tolist() if not rank.empty else []
        a,b=st.columns(2); n=a.selectbox('Managers',[4,6,8,10],index=3 if len(pool)>=50 else 1); rounds=b.selectbox('Stocks per team',[3,4,5],index=2)
        style=st.radio('Play mode',['Solo vs computer managers','Local pass-and-play'],horizontal=True)
        cpu=style.startswith('Solo'); season=st.radio('Season',['Historical replay — play immediately','Upcoming season — actual future weeks'],horizontal=False,disabled=mode=='demo')
        name=st.text_input('Your team name','The Value Kings',max_chars=32)
        slot=st.selectbox('Draft position',list(range(1,n+1)))-1 if cpu else 0
        names=[f'CPU {i+1}' if cpu else f'Team {i+1}' for i in range(n)]
        if cpu: names[slot]=name.strip()
        else:
            with st.expander('Manager names',expanded=False):
                names=[st.text_input(f'Manager {i+1}',value=names[i],key=f'{key}_name_{i}',max_chars=32) for i in range(n)]
        st.caption(f'{n*rounds} distinct stocks required · {len(pool)} eligible now · {n-1} round-robin weeks. Every drafted stock starts.')
        if st.button('Enter draft room',type='primary',disabled=len(pool)<n*rounds,key=key+'_create'):
            try:
                st.session_state[key]=new_league(names,rounds,pool,mode,'replay' if mode=='demo' or season.startswith('Historical') else 'live',today_et(),slot,cpu); st.rerun()
            except ValueError as e: st.error(str(e))
        if len(pool)<n*rounds: st.info('Choose a smaller league or collect more eligible stocks in Discover.')
    else:
        complete=len(l['picks'])==len(l['order']); lock=date.fromisoformat(l['anchor'])
        if not complete:
            if l['season']=='live' and today_et()>lock: st.error('Draft deadline passed. Reset the league to start a new upcoming season.')
            else:
                cpu_run(l,rank); complete=len(l['picks'])==len(l['order'])
                if not complete:
                    i=len(l['picks']); turn=l['order'][i]; st.subheader('Draft room')
                    show_game(f'<div class="g-label">ROUND {i//len(l["names"])+1} / PICK {i+1}</div><div class="g-big">{esc(l["names"][turn])}</div><div class="g-small">On the clock · snake draft reverses each round</div>','#fbbf24')
                    st.progress(i/len(l['order']),text=f'{i} of {len(l["order"])} stocks drafted')
                    available=[t for t in l['pool'] if t not in l['picks']]; lookup=rank.set_index('ticker') if not rank.empty else pd.DataFrame()
                    def fmt(t): return f'{t} · {lookup.loc[t,"name"]} · fit {number(lookup.loc[t,"match_score"])}' if t in lookup.index else t
                    pick=st.selectbox('Available stocks',available,format_func=fmt,key=key+'_pick_'+str(i))
                    if pick in lookup.index:
                        row=lookup.loc[pick]; show_game(stock_tile(pick,row.get('name',pick),number(row.get('match_score')),str(row.get('sector','')),[(k,number(row.get(v))) for k,v in [('Value','value_score'),('Quality','quality_score'),('Growth','Growth')]]))
                    if st.button('Draft '+pick,type='primary',key=key+'_submit_'+str(i)):
                        make_pick(l,pick); st.rerun()
        teams=rosters(l)
        with st.expander('Draft board / all rosters',expanded=not complete):
            for i,name in enumerate(l['names']): st.markdown(f'**{esc(name)}** · '+(', '.join(teams[i]) or 'No picks yet'))
        if complete:
            st.success('Draft complete. Your league is ready.')
            st.caption('Historical replay uses current stock selection and past prices; it is a game, not an unbiased backtest.' if l['season']=='replay' else 'Upcoming season: scores unlock after each completed Friday. Drafted rosters remain fixed.')
            completed=[w for w in range(1,len(l['names'])) if week_dates(l,w)[1]<today_et()]
            if completed:
                through=st.selectbox('Play through week',completed,index=0,key=key+'_week')
                start,end=week_dates(l,through); st.caption(f'Week {through}: {start} → {end} (last trading closes in each week).')
                if mode=='demo': prices=demo_prices(l)
                else:
                    if st.button('Load / refresh actual weekly prices',type='primary',key=key+'_fetch'):
                        prices,bad=fetch_history(l,through); st.session_state[pkey]=(through,prices,bad)
                    saved=st.session_state.get(pkey); prices=saved[1] if saved and saved[0]>=through else pd.DataFrame()
                    if saved and saved[2]: st.warning('Some histories unavailable: '+', '.join(saved[2])+'. Affected matchups stay pending.')
                    if prices.empty: st.info('Load Yahoo Finance history to score completed weeks.')
                if not prices.empty:
                    table,games=results(l,prices,through,today_et()); st.subheader('Matchday')
                    selected=[g for g in games if g['week']==through]; selected.sort(key=lambda g:0 if l['slot'] in (g['i'],g['j']) else 1)
                    for g in selected: matchup(l,g)
                    st.subheader('League standings')
                    if any(g['a'] is None or g['b'] is None for g in games): st.caption('Provisional standings: incomplete matchups are excluded.')
                    prev=None; place=0
                    for i,r in enumerate(table):
                        tie=(r['W']+.5*r['T'],round(r['PF'],2))
                        if tie!=prev: place=i+1
                        prev=tie
                        show_game(f'<div class="g-row"><span><strong>#{place} · {esc(r["Team"])}</strong></span><span>{r["W"]}–{r["L"]}–{r["T"]} · {r["PF"]:.1f} pts</span></div>', '#fbbf24' if place==1 else '#5eead4')
                    st.download_button('Export standings',pd.DataFrame(table).to_csv(index=False),'stockdraft_league_standings.csv','text/csv',key=key+'_export')
                    if through==len(l['names'])-1 and all(g['a'] is not None and g['b'] is not None for g in games):
                        best=(table[0]['W']+.5*table[0]['T'],round(table[0]['PF'],2)); winners=[r['Team'] for r in table if (r['W']+.5*r['T'],round(r['PF'],2))==best]
                        st.success('Season complete · '+', '.join(winners)+' '+('finish tied for first.' if len(winners)>1 else 'finishes first.'))
            else: st.info(f'First matchup ends {week_dates(l,1)[1]}. Check back after the week closes.')
            with st.expander('Season schedule',expanded=False):
                for w,pairs in enumerate(fixtures(len(l['names'])),1): st.write(f'Week {w} · '+ ' | '.join(f'{l["names"][i]} vs {l["names"][j]}' for i,j in pairs))
        with st.expander('Reset league',expanded=False):
            confirm=st.checkbox('Delete this session’s draft and results',key=key+'_confirm')
            if st.button('Reset league',disabled=not confirm,key=key+'_reset'):
                st.session_state.pop(key,None); st.session_state.pop(pkey,None); st.rerun()
    with st.expander('Scoring rules / how to win',expanded=False):
        st.markdown('**+10 points** per 1 percentage point of weekly adjusted-close return (losses subtract points).\n\n**+5 points** per 1 percentage point of performance above SPY (underperformance subtracts points).\n\n**Risk penalty:** 2 points per percentage point of maximum drawdown above 5%, capped at 20 per stock.')
        st.caption('Adjusted closing prices include dividend effects; no separate dividend points. Quarterly margin, EPS and revenue surprises are not scored yet: historical publication-time data must be validated before adding bonuses. Missing prices never become zero points. No real-money prizes.')
