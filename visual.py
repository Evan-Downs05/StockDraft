"""Presentation helpers. No network calls or Streamlit dependency."""
from html import escape
import math
import pandas as pd

PALETTES={'Value Hunter':('#fbbf24','VALUE'), 'Defensive Investor':('#60a5fa','DEFENSE'), 'Growth Seeker':('#a78bfa','GROWTH'), 'Aggressive Growth Investor':('#fb7185','AGGRESSIVE'), 'Quality Investor':('#2dd4bf','QUALITY'), 'Income Investor':('#34d399','INCOME'), 'Contrarian Investor':('#fb923c','CONTRARIAN'), 'Balanced Investor':('#a5b4fc','BALANCED')}

def draft_percentiles(rank):
    """Midrank percentile across ALL eligible finite matches, before UI filters.
    Ties share a rating; no forced 100, singleton neutral. Never modifies match.
    """
    out=rank.copy()
    s=pd.to_numeric(out['match_score'],errors='coerce').where(out['eligible'].fillna(False))
    s=s.where(s.map(lambda v: math.isfinite(v) if pd.notna(v) else False))
    n=s.count()
    out['draft_rating']=(s.rank(method='average')-.5)*100/n if n else float('nan')
    return out

def esc(v): return escape(str(v),quote=True)
def number(v, digits=1):
    try:
        return f'{float(v):.{digits}f}' if math.isfinite(float(v)) else '—'
    except (TypeError,ValueError): return '—'

def profile_card(name,priorities,guest=False):
    color,tag=PALETTES.get(name,('#a5b4fc','EXPLORER'))
    tags=''.join(f'<span class="sd-chip">{esc(k)} · {esc(v)}%</span>' for k,v in priorities)
    return f'''<div class="sd-profile" style="--accent:{color}"><div class="sd-kicker">INVESTOR DNA / {tag}</div><div class="sd-dna">{esc(name)}</div><div class="sd-sub">{'Explore with default research weights' if guest else 'Your personalized research style'}</div><div class="sd-tags">{tags}</div></div>'''

def stock_card(r,place,band,reason,ratios):
    val=r.get('draft_rating'); score=number(val); color='#34d399' if place==1 else '#60a5fa' if place<=3 else '#a78bfa'
    stats=''.join(f'<div class="sd-stat"><span>{label}</span><strong>{number(r.get(k))}</strong></div>' for label,k in [('FIT','match_score'),('QUALITY','quality_score'),('VALUE','value_score')])
    return f'''<div class="sd-stock" style="--accent:{color}"><div class="sd-stocktop"><div class="sd-rating"><span>{score}</span><small>DRAFT PCTL</small></div><div class="sd-name"><div class="sd-kicker">PICK {place:02} / {esc(band)}</div><div class="sd-ticker">{esc(r.get('ticker',''))}</div><div class="sd-company">{esc(r.get('name',''))}</div><div class="sd-sub">{esc(r.get('sector',''))} · {esc(r.get('industry',''))}</div></div></div><div class="sd-stats">{stats}</div><div class="sd-reason">{esc(reason)}</div><div class="sd-sub">{esc(ratios)}</div></div>'''

CSS='''<style>
:root {--sd-mint:#5eead4; --sd-navy:#0b1220;}
[data-testid="stAppViewContainer"] {background:radial-gradient(ellipse at 85% 0%,rgba(76,71,160,.13),transparent 45%),radial-gradient(ellipse at 0% 18%,rgba(20,184,166,.09),transparent 40%);}
[data-testid="stMainBlockContainer"] {max-width:1050px;padding-top:2.8rem;padding-bottom:4rem;}
[data-testid="stVerticalBlockBorderWrapper"] > div {border-radius:18px;}
[data-testid="stExpander"] details {border-radius:14px;}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius:12px;font-weight:650;}
[data-testid="stRadio"] label {padding:8px 12px;border:1px solid rgba(125,145,178,.26);border-radius:12px;transition:border-color .15s;}
[data-testid="stRadio"] label:has(input:checked) {border-color:#2dd4bf;background:rgba(45,212,191,.10);}
.sd-brand,.sd-profile,.sd-stock {font-family:ui-sans-serif,system-ui,sans-serif;box-sizing:border-box;color:#eaf1ff;}
.sd-brand {display:flex;align-items:center;gap:13px;margin:0 0 20px;}
.sd-logo {display:grid;place-items:center;background:linear-gradient(145deg,#34d399,#2dd4bf);color:#061b20;border-radius:15px;font-size:21px;font-weight:900;width:48px;height:48px;flex-shrink:0;}
.sd-wordmark {color:var(--text-color,#8396b7);font-size:28px;font-weight:850;letter-spacing:-1.2px;line-height:1.12;}
.sd-brandtext {color:#8396b7;font-size:12px;letter-spacing:.035em;}
.sd-profile,.sd-stock {padding:20px;background:linear-gradient(145deg,#17263c,#101a2b 75%);border:1px solid #30425c;border-radius:20px;box-shadow:0 7px 22px rgba(0,0,0,.12);overflow:hidden;}
.sd-profile {border-top:3px solid var(--accent);background:radial-gradient(ellipse at top right,color-mix(in srgb,var(--accent) 15%,transparent),transparent 65%),linear-gradient(145deg,#17263c,#101a2b);}
.sd-kicker {font-size:10px;letter-spacing:.14em;font-weight:800;color:var(--accent,#5eead4);}
.sd-dna {font-size:clamp(26px,5vw,38px);font-weight:850;color:var(--accent);letter-spacing:-.9px;line-height:1.25;margin:8px 0;}
.sd-sub {color:#a7b7ce;font-size:12px;line-height:1.55;overflow-wrap:anywhere;}
.sd-tags {display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;}
.sd-chip {border:1px solid #425572;border-radius:999px;padding:6px 11px;font-size:12px;color:#dbe9fa;background:#1e3047;}
.sd-stock {border-left:4px solid var(--accent);margin:7px 0 3px;}
.sd-stocktop {display:flex;align-items:center;gap:17px;}
.sd-rating {min-width:92px;padding:12px 7px;border-radius:15px;text-align:center;background:#0b1725;border:1px solid var(--accent);color:var(--accent);box-shadow:0 0 15px rgba(45,212,191,.06);flex-shrink:0;}
.sd-rating span {display:block;font-size:32px;line-height:1.1;font-weight:850;letter-spacing:-1px;font-variant-numeric:tabular-nums;}
.sd-rating small {font-size:9px;font-weight:750;letter-spacing:.08em;}
.sd-name {min-width:0;flex:1;}.sd-ticker {font-size:27px;font-weight:850;letter-spacing:-.5px;line-height:1.15;margin:4px 0;color:#f3f7fd;overflow-wrap:anywhere;}.sd-company {font-size:15px;font-weight:550;color:#e0ebfa;overflow-wrap:anywhere;}
.sd-stats {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:17px 0 12px;}
.sd-stat {border-radius:12px;background:#0e1b2d;border:1px solid #2c3d56;padding:10px 12px;}.sd-stat span {display:block;color:#9fb2ce;font-size:10px;font-weight:750;letter-spacing:.09em;}.sd-stat strong {display:block;font-size:22px;color:#eaf1ff;font-variant-numeric:tabular-nums;}
.sd-reason {color:#d5e2f4;font-size:13px;line-height:1.5;margin-bottom:5px;}
@media(max-width:520px){[data-testid="stMainBlockContainer"]{padding-top:2rem;padding-left:1rem;padding-right:1rem;}.sd-profile,.sd-stock{padding:14px;}.sd-stocktop{gap:11px;}.sd-rating{min-width:77px;}.sd-rating span{font-size:27px;}.sd-ticker{font-size:24px;}.sd-stat{padding:8px;}.sd-stat strong{font-size:19px;}}
</style>'''
BRAND='''<div class="sd-brand"><div class="sd-logo">SD</div><div><div class="sd-wordmark">StockDraft</div><div class="sd-brandtext">DISCOVER · ANALYZE · DRAFT &nbsp; / &nbsp; V3.3</div></div></div>'''
