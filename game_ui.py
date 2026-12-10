"""Compact sports-inspired components for V4.1."""
import streamlit as st
import pandas as pd
from visual import esc, number, finite, business_intro, growth_note, risk_note
from engine import FACTORS, METRICS, fmt
from advanced import comparison
from metric_lab import render_battle_breakdown, GUIDE
from stock_search import names_for, select_stock

# Leading blank lines keep this stylesheet separate when app.py concatenates CSS + GAME_CSS.
GAME_CSS='''

<style>
.sd-game{box-sizing:border-box;background:linear-gradient(145deg,#192c45,#101a2c);border:1px solid #344862;border-radius:18px;padding:17px;color:#eaf1ff;margin:4px 0 12px;overflow:hidden}
.sd-game h2,.sd-game h3,.sd-game p{margin:0;padding:0;color:#eaf1ff}.sd-game .g-label{font-size:10px;color:#9aadc8;text-transform:uppercase;letter-spacing:.12em;font-weight:750}.sd-game .g-big{font-size:clamp(24px,4vw,42px);font-weight:850;line-height:1.1;color:var(--g,#5eead4);font-variant-numeric:tabular-nums}.sd-game .g-name{font-size:19px;font-weight:800;overflow-wrap:anywhere}.sd-game .g-sub{font-size:12px;color:#aabbd0;overflow-wrap:anywhere}.sd-game .g-top{display:flex;align-items:center;gap:13px}.sd-game .g-badge{background:#0c1929;border:1px solid var(--g,#5eead4);border-radius:12px;padding:9px;text-align:center;min-width:62px}.sd-game .g-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:12px}.sd-game .g-stat{background:#0e1b2d;border-radius:10px;padding:9px;min-width:0;overflow-wrap:anywhere}.sd-game .g-stat strong{font-size:17px;color:#eaf1ff;display:block}.sd-game .g-bars{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:5px 0 12px}.sd-game .g-track{height:9px;background:#344862;border-radius:12px;overflow:hidden;display:flex}.sd-game .g-track i{display:block;height:100%;border-radius:12px}.sd-game .g-row{display:flex;justify-content:space-between;gap:10px;font-size:12px}.sd-game .g-scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;text-align:center}.sd-game .g-scoreboard>div{min-width:0;overflow-wrap:anywhere}.sd-game .g-line{border-top:1px solid #344862;margin:12px 0}.sd-game .g-small{font-size:12px;color:#aabbd0;line-height:1.5}.sd-game .g-team{font-weight:800;font-size:16px;overflow-wrap:anywhere}

/* Stock Battle: visibly interactive category labels, no JavaScript or network calls. */
.sd-game.g-battle{overflow:visible}
.g-battle .g-row{display:grid;grid-template-columns:minmax(35px,1fr) auto minmax(35px,1fr);align-items:center;gap:6px}
.g-battle .g-row>strong:last-child{text-align:right}
.g-metric{position:relative;text-align:center;min-width:0}
.g-metric-trigger{margin:0;padding:0;border:0;background:none}
.g-metric-trigger summary{list-style:none;cursor:pointer;display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border:1px solid #55758e;border-radius:999px;background:#233850;color:#eaf1ff;font-size:12px;font-weight:700;line-height:1.4;white-space:normal;text-align:center}
.g-metric-trigger summary::-webkit-details-marker{display:none}
.g-metric-trigger summary:hover,.g-metric-trigger[open] summary,.g-metric-trigger summary:focus-visible{border-color:#5eead4;color:#5eead4;background:#163b42;outline-offset:3px}
.g-metric-icon{color:#5eead4;font-size:14px;line-height:1}
.g-metric-pop{display:none;position:absolute;z-index:90;top:100%;left:50%;transform:translateX(-50%);width:min(420px,76vw);box-sizing:border-box;padding:13px;background:#101e31;color:#eaf1ff;border:1px solid #5b7b96;border-radius:12px;box-shadow:0 10px 28px #0009;text-align:left;font-size:12px;line-height:1.45;overflow-wrap:anywhere}
.g-metric-trigger[open]+.g-metric-pop,.g-metric:has(summary:focus-visible)>.g-metric-pop{display:block}
@media(hover:hover){.g-metric:hover>.g-metric-pop{display:block}}
.g-metric-pop .g-tip-title{font-weight:800;font-size:14px;color:#5eead4;margin-bottom:4px}
.g-metric-pop .g-tip-note{font-size:11px;color:#aabbd0;margin:4px 0 8px}
.g-metric-pop .g-tip-grid{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(0,1fr) minmax(0,1fr);gap:6px;padding:6px 0;border-top:1px solid #344862;align-items:start}
.g-tip-grid .g-tip-a{color:#86efac;text-align:right}.g-tip-grid .g-tip-b{color:#93c5fd;text-align:right}
.g-tip-grid small{display:block;color:#aabbd0;font-size:10px;margin-top:2px}
@media(max-width:420px){.g-metric-trigger summary{padding:4px 7px;font-size:11px;gap:4px}.g-metric-pop{padding:9px;width:min(350px,78vw)}}
</style>'''

def tile(label,value): return f'<div class="g-stat"><span class="g-label">{esc(label)}</span><strong>{esc(value)}</strong></div>'
def game_html(body,color='#5eead4',battle_card=False): return f'<div class="sd-game{" g-battle" if battle_card else ""}" style="--g:{color}">{body}</div>'
def show_game(body,color='#5eead4',battle_card=False): st.markdown(game_html(body,color,battle_card),unsafe_allow_html=True)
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



def category_help(category, left, right):
    """Accessible hover/tap panel from actual engine metric definitions and values."""
    metrics = FACTORS[category]
    ident = 'battle-tip-' + str(list(FACTORS).index(category))
    a, b = esc(left.get('ticker', 'A')), esc(right.get('ticker', 'B'))
    def value(row, key):
        if category == 'Valuation' and pd.notna(row.get('currency_limited', False)) and bool(row.get('currency_limited', False)):
            return 'Withheld'
        return fmt(key, row.get(key))
    rows = []
    for key, direction in metrics.items():
        name = esc(METRICS[key])
        formula, _ = GUIDE[key]
        preferred = 'Higher favored' if direction == 1 else 'Lower favored'
        rows.append(f'<div class="g-tip-grid"><div title="{esc(formula)}"><strong>{name}</strong><small>{preferred}</small></div><div class="g-tip-a">{esc(value(left,key))}</div><div class="g-tip-b">{esc(value(right,key))}</div></div>')
    return (f'<div class="g-metric"><details class="g-metric-trigger"><summary aria-controls="{ident}" aria-label="{esc(category)}: view ranking metrics"><span class="g-metric-icon" aria-hidden="true">&#9776;</span>{esc(category)}</summary></details>'
            f'<div class="g-metric-pop" id="{ident}" role="region" aria-label="{esc(category)} metrics"><div class="g-tip-title">How {esc(category)} is scored</div><div class="g-tip-note">{len(metrics)} equally weighted metric scores within this category. Direction-adjusted peer percentiles; missing metrics receive 25/100 unless withheld. N/A means unavailable.</div>'
            f'<div class="g-tip-grid"><strong>Metric / preferred direction</strong><strong class="g-tip-a">{a}</strong><strong class="g-tip-b">{b}</strong></div>' + ''.join(rows) + '<div class="g-tip-note">See the full ranking breakdown below for formulas and peer medians.</div></div></div>')

def battle(rank):
    st.header('Stock Battle'); st.caption('Search by ticker or company name. Compare two companies across seven financial attributes.')
    options=rank.loc[rank.eligible,'ticker'].tolist() if not rank.empty else []
    if len(options)<2: st.info('Collect at least two eligible companies in Discover.'); return
    # Search the human-readable labels while retaining ticker IDs for calculations.
    names = names_for(rank)
    a,b=st.columns(2)
    x=select_stock('Challenger A',options,names,'game_battle_a',container=a)
    y=select_stock('Challenger B',options,names,'game_battle_b',index=1,container=b)
    if x is None or y is None: return
    if x==y: st.info('Select two different companies.'); return
    r=rank.set_index('ticker',drop=False); l=r.loc[x]; rr=r.loc[y]
    diff=float(l.match_score-rr.match_score)
    headline='Evenly matched' if abs(diff)<1e-8 else f'{x if diff>0 else y} wins on investor fit'
    st.caption('Hover over or tap any outlined category bubble (☰) to see the underlying financial ratios and both companies’ values.')
    rows=[]
    for k in FACTORS:
        av,bv=finite(l.get(k)),finite(rr.get(k)); ap=max(0,min(100,av or 0)); bp=max(0,min(100,bv or 0))
        rows.append(f'<div class="g-row"><strong>{number(av)}</strong>{category_help(k,l,rr)}<strong>{number(bv)}</strong></div><div class="g-bars"><div class="g-track" style="justify-content:flex-end"><i style="width:{ap}%;background:#34d399"></i></div><div class="g-track"><i style="width:{bp}%;background:#60a5fa"></i></div></div>')
    show_game(f'<div class="g-scoreboard"><div><div class="g-label">CHALLENGER A</div><div class="g-big" style="color:#34d399">{number(l.match_score)}</div><div class="g-team">{esc(x)}</div><div class="g-sub">{esc(l["name"])}</div></div><strong>VS</strong><div><div class="g-label">CHALLENGER B</div><div class="g-big" style="color:#60a5fa">{number(rr.match_score)}</div><div class="g-team">{esc(y)}</div><div class="g-sub">{esc(rr["name"])}</div></div></div><div class="g-line"></div>'+''.join(rows)+f'<div class="g-line"></div><div class="g-label">RESULT · FUNDAMENTAL FIT</div><div class="g-name">{esc(headline)}</div><div class="g-small">Difference: {abs(diff):.1f} points. Not a forecast of which stock will outperform.</div>',battle_card=True)
    if st.toggle('Compare underlying ranking metrics',key='battle_breakdown_v47'):
        render_battle_breakdown(l,rr,rank)
    with st.expander('Full financial comparison',expanded=False):
        st.caption(f'{x}: fiscal {l.fiscal_date} · {y}: fiscal {rr.fiscal_date}. Factor scores can have different peer groups.')
        st.dataframe(comparison(l,rr).rename(columns={'A':x,'B':y}),hide_index=True,use_container_width=True)
