"""Compact sports-inspired components for V4.1."""
import streamlit as st
import pandas as pd
from visual import esc, number, finite, business_intro, growth_note, risk_note
from engine import FACTORS
from advanced import comparison
from metric_lab import render_battle_breakdown

GAME_CSS='''<style>
.sd-game{box-sizing:border-box;background:linear-gradient(145deg,#192c45,#101a2c);border:1px solid #344862;border-radius:18px;padding:17px;color:#eaf1ff;margin:4px 0 12px;overflow:hidden}
.sd-game h2,.sd-game h3,.sd-game p{margin:0;padding:0;color:#eaf1ff}.sd-game .g-label{font-size:10px;color:#9aadc8;text-transform:uppercase;letter-spacing:.12em;font-weight:750}.sd-game .g-big{font-size:clamp(24px,4vw,42px);font-weight:850;line-height:1.1;color:var(--g,#5eead4);font-variant-numeric:tabular-nums}.sd-game .g-name{font-size:19px;font-weight:800;overflow-wrap:anywhere}.sd-game .g-sub{font-size:12px;color:#aabbd0;overflow-wrap:anywhere}.sd-game .g-top{display:flex;align-items:center;gap:13px}.sd-game .g-badge{background:#0c1929;border:1px solid var(--g,#5eead4);border-radius:12px;padding:9px;text-align:center;min-width:62px}.sd-game .g-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:12px}.sd-game .g-stat{background:#0e1b2d;border-radius:10px;padding:9px;min-width:0;overflow-wrap:anywhere}.sd-game .g-stat strong{font-size:17px;color:#eaf1ff;display:block}.sd-game .g-bars{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:5px 0 12px}.sd-game .g-track{height:9px;background:#344862;border-radius:12px;overflow:hidden;display:flex}.sd-game .g-track i{display:block;height:100%;border-radius:12px}.sd-game .g-row{display:flex;justify-content:space-between;gap:10px;font-size:12px}.sd-game .g-scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;text-align:center}.sd-game .g-scoreboard>div{min-width:0;overflow-wrap:anywhere}.sd-game .g-line{border-top:1px solid #344862;margin:12px 0}.sd-game .g-small{font-size:12px;color:#aabbd0;line-height:1.5}.sd-game .g-team{font-weight:800;font-size:16px;overflow-wrap:anywhere}
</style>'''

def tile(label,value): return f'<div class="g-stat"><span class="g-label">{esc(label)}</span><strong>{esc(value)}</strong></div>'
def game_html(body,color='#5eead4'): return f'<div class="sd-game" style="--g:{color}">{body}</div>'
def show_game(body,color='#5eead4'): st.markdown(game_html(body,color),unsafe_allow_html=True)
def display_score(v): return number(v)
def stock_tile(ticker,name,score,subtitle='',stats=(),color='#5eead4',label='FIT'):
    return f'<div class="g-top"><div class="g-badge"><div class="g-big">{esc(score)}</div><div class="g-label">{esc(label)}</div></div><div><div class="g-name">{esc(ticker)}</div><div class="g-sub">{esc(name)}</div><div class="g-small">{esc(subtitle)}</div></div></div>'+ ('<div class="g-stats">'+''.join(tile(k,v) for k,v in stats)+'</div>' if stats else '')

def battle_labels(rank):
    """Ticker-first searchable labels; duplicate company names remain distinct."""
    labels = {}
    for ticker, name in zip(rank['ticker'], rank['name']):
        name = str(name).strip() if pd.notna(name) else ''
        if not name or name.casefold() in ('nan', 'none', 'n/a', '<na>', str(ticker).casefold()):
            labels[ticker] = str(ticker)
        else:
            labels[ticker] = f'{ticker} — {name}'
    return labels


def battle(rank):
    st.header('Stock Battle'); st.caption('Search by ticker or company name. Compare two companies across seven financial attributes.')
    options=rank.loc[rank.eligible,'ticker'].tolist() if not rank.empty else []
    if len(options)<2: st.info('Collect at least two eligible companies in Discover.'); return
    # Search the human-readable labels while retaining ticker IDs for calculations.
    labels = battle_labels(rank)
    a,b=st.columns(2)
    x=a.selectbox('Challenger A',options,format_func=labels.__getitem__,key='game_battle_a',help='Search by ticker or company name.')
    y=b.selectbox('Challenger B',options,index=1,format_func=labels.__getitem__,key='game_battle_b',help='Search by ticker or company name.')
    if x==y: st.info('Select two different companies.'); return
    r=rank.set_index('ticker'); l=r.loc[x]; rr=r.loc[y]
    diff=float(l.match_score-rr.match_score)
    headline='Evenly matched' if abs(diff)<1e-8 else f'{x if diff>0 else y} wins on investor fit'
    rows=[]
    for k in FACTORS:
        av,bv=finite(l.get(k)),finite(rr.get(k)); ap=max(0,min(100,av or 0)); bp=max(0,min(100,bv or 0))
        rows.append(f'<div class="g-row"><strong>{number(av)}</strong><span>{esc(k)}</span><strong>{number(bv)}</strong></div><div class="g-bars"><div class="g-track" style="justify-content:flex-end"><i style="width:{ap}%;background:#34d399"></i></div><div class="g-track"><i style="width:{bp}%;background:#60a5fa"></i></div></div>')
    show_game(f'<div class="g-scoreboard"><div><div class="g-label">CHALLENGER A</div><div class="g-big" style="color:#34d399">{number(l.match_score)}</div><div class="g-team">{esc(x)}</div><div class="g-sub">{esc(l["name"])}</div></div><strong>VS</strong><div><div class="g-label">CHALLENGER B</div><div class="g-big" style="color:#60a5fa">{number(rr.match_score)}</div><div class="g-team">{esc(y)}</div><div class="g-sub">{esc(rr["name"])}</div></div></div><div class="g-line"></div>'+''.join(rows)+f'<div class="g-line"></div><div class="g-label">RESULT · FUNDAMENTAL FIT</div><div class="g-name">{esc(headline)}</div><div class="g-small">Difference: {abs(diff):.1f} points. Not a forecast of which stock will outperform.</div>')
    if st.toggle('Compare underlying ranking metrics',key='battle_breakdown_v47'):
        render_battle_breakdown(l,rr,rank)
    with st.expander('Full financial comparison',expanded=False):
        st.caption(f'{x}: fiscal {l.fiscal_date} · {y}: fiscal {rr.fiscal_date}. Factor scores can have different peer groups.')
        st.dataframe(comparison(l,rr).rename(columns={'A':x,'B':y}),hide_index=True,use_container_width=True)
