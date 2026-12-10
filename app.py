"""Streamlit entrypoint. V3B: valuation, similar companies, comparison and quantitative research."""
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
from engine import FACTORS,DEFAULT_WEIGHTS,METRICS,PERCENT,EXCLUDED,score_universe,demo_data,fmt,num,validated_weights,eligibility_frame,limited_research_count,limited_research_weights
from data import collect,tickers,parse_tickers,REFERENCE_STARTER,recover_reference_currency_rows
from investor import QUESTIONS, assess, match_band, classify, votes, finalists, NAMES, MOTIVES
from snapshot_tools import read_snapshot as validate_snapshot, merge_snapshots, next_batch, profile_diagnostic
import hashlib
import time
from visual import CSS, BRAND, draft_percentiles, profile_card, stock_card
from advanced_ui import valuation_panel, research_panel, alternative_panel, compare_panel
from auto_collect import ServerCache, automatic_scan, TARGET, ATTEMPT_LIMIT, rankable_count, TIME_BUDGET, COOLDOWN_SECONDS
from portfolio_ui import render_portfolio, render_watchlist, card_actions
from game_ui import GAME_CSS, battle
from fantasy_ui import render_league
from metric_lab import render_breakdown
from backtest_ui import render_backtest
from stock_search import names_for, select_stock, select_stocks, yahoo_name_lookup

st.set_page_config(page_title='StockDraft | V5.1 — Universal Search',page_icon='📊',layout='wide',initial_sidebar_state='collapsed')
st.markdown(CSS+GAME_CSS,unsafe_allow_html=True)
st.markdown(BRAND.replace("V3.3","V5.1"),unsafe_allow_html=True)
st.caption('Educational equity research · 1,000 candidate companies')
if st.session_state.get('quiz_version') != '2.3':
    # Invalidate old quiz state and weights on upgrade, retaining fetched financial data.
    for key in list(st.session_state.keys()):
        if key.startswith(('quiz_', 'w_', 'profile_')) or key in ('investor_profile','active_weights'):
            del st.session_state[key]
    st.session_state.quiz_version='2.3'
if 'quiz_done' not in st.session_state: st.session_state.quiz_done=False
if 'quiz_index' not in st.session_state: st.session_state.quiz_index=0
if 'quiz_answers' not in st.session_state: st.session_state.quiz_answers={}

def finish_quiz(tie_choice=None):
    a=[st.session_state.quiz_answers[i] for i in range(len(QUESTIONS))]
    label,w,notes=assess(a,tie_choice)
    st.session_state.profile_votes=votes(a)
    st.session_state.investor_profile=label
    st.session_state.profile_weights=w
    st.session_state.profile_notes=notes
    st.session_state.active_weights=w.copy()
    for k in FACTORS: st.session_state.pop('w_'+k,None)
    st.session_state.weight_form_epoch=st.session_state.get('weight_form_epoch',0)+1
    st.session_state.quiz_done=True

def skip_quiz():
    st.session_state.investor_profile='Guest / balanced'
    st.session_state.profile_weights=DEFAULT_WEIGHTS.copy()
    st.session_state.profile_notes=[]
    st.session_state.profile_votes={}
    st.session_state.active_weights=DEFAULT_WEIGHTS.copy()
    for k in FACTORS: st.session_state.pop('w_'+k,None)
    st.session_state.weight_form_epoch=st.session_state.get('weight_form_epoch',0)+1
    st.session_state.quiz_done=True

def restart_quiz():
    st.session_state.pop('bt_current_picks',None)
    st.session_state.quiz_done=False
    st.session_state.quiz_index=0
    st.session_state.quiz_answers={}
    st.session_state.pop('quiz_tiebreak',None)
    for i in range(len(QUESTIONS)): st.session_state.pop('quiz_choice_'+str(i),None)
    for k in FACTORS: st.session_state.pop('w_'+k,None)

if not st.session_state.quiz_done:
    i=st.session_state.quiz_index
    if i==len(QUESTIONS):
        answers=[st.session_state.quiz_answers[j] for j in range(len(QUESTIONS))]
        tied=finalists(answers)
        st.markdown('## One last trade-off')
        st.caption('Your leading research styles tied. Choose what matters most to you; no random result is assigned.')
        choice=st.radio('Which priority would you choose if you had to pick one?',tied,format_func=lambda n:MOTIVES[NAMES.index(n)],index=None,key='quiz_tiebreak')
        if st.button('Back to last question'):
            st.session_state.quiz_index-=1; st.rerun()
        if st.button('Reveal profile',disabled=choice is None,type='primary'):
            finish_quiz(choice); st.rerun()
        st.button('Skip quiz / explore as guest',on_click=skip_quiz)
        st.stop()
    q,options=QUESTIONS[i]
    st.markdown('## Build your investor DNA')
    st.caption(f'{len(QUESTIONS)} questions + a tie-break if needed • No right or wrong answers')
    st.progress(i/len(QUESTIONS),text=f'Question {i+1} of {len(QUESTIONS)}')
    with st.container(border=True):
        st.subheader(q)
        previous=st.session_state.quiz_answers.get(i)
        choice=st.radio('Choose the answer closest to you',list(range(len(options))),format_func=lambda n:options[n][0],index=previous,key='quiz_choice_'+str(i),label_visibility='collapsed')
        a,b,c=st.columns([1,2,1])
        if a.button('Back',disabled=i==0):
            if choice is not None: st.session_state.quiz_answers[i]=choice
            st.session_state.quiz_index=i-1; st.rerun()
        if c.button('Reveal profile' if i==len(QUESTIONS)-1 else 'Next',disabled=choice is None,type='primary'):
            st.session_state.quiz_answers[i]=choice
            if i==len(QUESTIONS)-1:
                answers=[st.session_state.quiz_answers[j] for j in range(len(QUESTIONS))]
                if len(finalists(answers))==1: finish_quiz()
                else: st.session_state.quiz_index=i+1
            else: st.session_state.quiz_index=i+1
            st.rerun()
    st.button('Skip quiz / explore as guest',on_click=skip_quiz)
    st.caption('This quiz describes research preferences only. It is not a suitability assessment or investment advice.')
    st.stop()

if 'sd_nav_v42' not in st.session_state:
    st.session_state.sd_nav_v42=st.session_state.get('sd_page','Discover')
if 'sd_pending_page' in st.session_state:
    st.session_state.sd_nav_v42=st.session_state.pop('sd_pending_page')
page=st.segmented_control('StockDraft navigation',['Discover','Compare','Portfolio','Watchlist','Fantasy','Backtest'],key='sd_nav_v42',label_visibility='collapsed',format_func=lambda p:{'Compare':'Stock Battle','Portfolio':'My Squad','Watchlist':'Scouting List','Fantasy':'Fantasy League','Backtest':'Backtest Lab'}.get(p,p)) or 'Discover'

if page=='Backtest':
    render_backtest(tickers(), st.session_state.get('bt_current_picks', []), st.session_state.get('live_data'))
    st.stop()

if page=='Discover':
    priorities=sorted(st.session_state.profile_weights.items(),key=lambda item:item[1],reverse=True)[:2]
    st.markdown(profile_card(st.session_state.investor_profile,priorities,st.session_state.investor_profile=='Guest / balanced'),unsafe_allow_html=True)
    st.button('Retake assessment',on_click=restart_quiz)
ROOT=Path(__file__).resolve().parent

@st.cache_data(ttl=3600,show_spinner=False)
def cached_demo(): return demo_data()

@st.cache_resource
def market_cache_v49(): return ServerCache()

def market_cache(): return market_cache_v49()

@st.cache_data(show_spinner=False)
def read_snapshot(blob): return validate_snapshot(blob)

@st.cache_data(ttl=600,max_entries=16,show_spinner=False)
def cached_rank(base,weights,min_cov,utc_date,allow_partial=False):
    # The date is part of the cache key because eligibility includes freshness checks.
    return score_universe(base,weights,min_cov,allow_partial_currency=allow_partial)

def ranked(base,weights,min_cov,allow_partial=False):
    return cached_rank(base,weights,min_cov,pd.Timestamp.now(tz='UTC').date().isoformat(),allow_partial)


SOURCES=['Yahoo Finance — real database','Fictional demo']
DIVERSE=['AAPL','NVDA','MSFT','CRM','JNJ','LLY','ABT','CAT','UNP','WM','XOM','CVX','EOG','WMT','HD','MCD','TSLA','PG','KO','PEP','NEE','DUK','LIN','META','VZ']
# Explicit mixed-industry candidate sets. These symbols are candidates, not validated data.
DIVERSE_MORE=[
 ['AMD','ADBE','AVGO','UNH','ABBV','MRK','GE','RTX','DE','COP','OXY','SLB','COST','LOW','TJX','NKE','SBUX','MDLZ','GIS','CL','SO','AEP','APD','FCX','DIS'],
 ['QCOM','NOW','ORCL','PFE','ISRG','TMO','HON','ETN','CSX','DVN','MPC','KMI','TGT','ORLY','BKNG','GM','CMG','KMB','HSY','MNST','XEL','ED','SHW','NUE','NFLX'],
 ['TXN','PANW','PLTR','REGN','DHR','SYK','LMT','PH','UPS','FANG','VLO','WMB','ROST','AZO','LULU','F','YUM','KHC','SJM','KR','WEC','AWK','ECL','NEM','TMUS'],
 ['MU','DDOG','SNOW','GILD','BMY','MDT','NOC','ROK','FDX','EQT','PSX','TRGP','DG','BBY','UBER','RCL','DRI','CHD','SYY','PM','EXC','CEG','PPG','STLD','SPOT'],
]
def restore_weights():
    st.session_state.active_weights=validated_weights(st.session_state.get('profile_weights'))
    st.session_state.weight_form_epoch=st.session_state.get('weight_form_epoch',0)+1

def collect_checkpointed(symbols, base, errors, on_progress, on_checkpoint, collector=collect, cache=None):
    """Sequential 25-symbol groups; preserve completed groups and stop on Yahoo throttling."""
    total=len(symbols)
    fetched=0
    issues_count=0
    limited=False
    for offset in range(0,total,25):
        group=symbols[offset:offset+25]
        def update(i,n,s):
            on_progress(offset+min(i,len(group)),total,s)
        new,issues=collector(group,update,delay=.6)
        base=merge_snapshots(base,new)
        if cache is not None: cache.publish(new)
        old=errors[~errors.ticker.isin(new.get('ticker',[]))]
        errors=pd.concat([old,issues],ignore_index=True).drop_duplicates('ticker',keep='last')
        fetched+=len(new)
        issues_count+=len(issues)
        on_checkpoint(base,errors)
        texts=issues.issue.astype(str).str.lower()
        limited=bool(texts.str.contains(r'ratelimit|rate limit|too many requests|\b429\b',regex=True).any())
        if limited:
            if cache is not None: cache.cooldown_until=time.monotonic()+COOLDOWN_SECONDS
            break
    return fetched,issues_count,limited

# Seed from a permitted repository snapshot if present, then retain fetched/imported rows for this session.
if 'v3a_initialized' not in st.session_state:
    st.session_state.v3a_initialized=True
    st.session_state.pop('source_widget',None)
    st.session_state.pop('saved_source',None)
# Warm server data before constructing sidebar widgets and batch selections.
st.session_state.live_data=recover_reference_currency_rows(merge_snapshots(st.session_state.get('live_data'),market_cache().snapshot()))
if (ROOT/'financial_snapshot.csv').exists():
    try:
        blob=(ROOT/'financial_snapshot.csv').read_bytes()
        stamp=hashlib.sha256(blob).hexdigest()
        if st.session_state.get('repo_snapshot_hash')!=stamp:
            st.session_state.live_data=recover_reference_currency_rows(merge_snapshots(st.session_state.get('live_data'),read_snapshot(blob)))
            st.session_state.repo_snapshot_hash=stamp
    except Exception as e: st.error(f'Repository snapshot rejected: {e}')
with st.sidebar:
    st.header('StockDraft controls')
    if st.session_state.get('source_widget') not in SOURCES:
        st.session_state.source_widget=SOURCES[0]
    source=st.radio('Select dataset',SOURCES,key='source_widget')
    if source==SOURCES[0]:
        with st.expander('Advanced data controls',expanded=False):
            st.caption('Real Yahoo Finance rows only. Download a checkpoint before closing or rebooting the app.')
            upload=st.file_uploader('Resume from financial_snapshot.csv',type='csv',key='v3a_upload')
            if upload:
                blob=upload.getvalue(); stamp=hashlib.sha256(blob).hexdigest()
                if st.session_state.get('uploaded_snapshot_hash')!=stamp:
                    try:
                        st.session_state.live_data=recover_reference_currency_rows(merge_snapshots(st.session_state.get('live_data'),read_snapshot(blob)))
                        st.session_state.uploaded_snapshot_hash=stamp
                        st.success('Snapshot merged successfully.')
                    except Exception as e: st.error(f'Snapshot rejected: {e}')
            base=st.session_state.get('live_data',pd.DataFrame())
            errors=st.session_state.get('live_errors',pd.DataFrame(columns=['ticker','issue']))
            u=tickers(); pool=list(dict.fromkeys([t for t in REFERENCE_STARTER+DIVERSE+[t for group in DIVERSE_MORE for t in group] if t in u]+u))
            st.metric('Collected companies',len(base))
            st.caption(f'{len(set(base.get("ticker",[])) & set(u))}/{len(u)} universe candidates collected; custom tickers may be additional.')
            if not base.empty:
                st.download_button('Save financial database (CSV)',base.to_csv(index=False),'financial_snapshot.csv','text/csv',key='checkpoint')
            mode=st.radio('Batch selection',['New companies','Retry unsuccessful','Refresh oldest','Custom tickers'])
            count=st.slider('Companies per batch',5,100,25,5)
            if count>25:
                st.caption('Larger batches run sequentially in groups of 25. Yahoo may throttle requests; completed groups are retained.')
            if mode=='Custom tickers':
                directory=yahoo_name_lookup(u,'custom_lookup')
                choices=select_stocks('Custom companies',u,names_for(base,extra=directory),'custom_symbols',maximum=100)
                custom=st.text_area('Additional US tickers (optional)','',placeholder='AAPL, MSFT, AMZN')
                selected=list(dict.fromkeys([*choices,*parse_tickers(custom)]))[:count]
            else: selected=next_batch(pool,base,errors,count,mode)
            st.caption(f'Next {len(selected)} candidates: '+', '.join(selected))
            if market_cache().cooling(): st.caption('Yahoo cooldown active. Saved records are still available.')
            if st.button('Fetch Yahoo data',type='primary',disabled=not selected or market_cache().cooling()):
                bar=st.progress(0,text='Starting Yahoo requests…')
                def update(i,n,s): bar.progress(i/max(n,1),text=f'{i}/{n} • {s}')
                try:
                    def save_checkpoint(rows,issues):
                        st.session_state.live_data=rows
                        st.session_state.live_errors=issues
                    fetched,issue_count,limited=collect_checkpointed(selected,base,errors,update,save_checkpoint,cache=market_cache())
                    st.session_state.fetch_message=f'{fetched} company records collected; {issue_count} issues in latest batch.'
                    if limited:
                        st.session_state.fetch_message+=' Yahoo rate limit detected. Collection stopped early; save your checkpoint and retry later.'
                    st.rerun()
                except Exception as e: st.error(f'Collection interrupted: {e}. Completed groups are retained; save your checkpoint after the next rerun.')
                bar.empty()
            if st.session_state.get('fetch_message'): st.info(st.session_state.fetch_message)
            if not errors.empty:
                st.download_button('Download collection issues',errors.to_csv(index=False),'collection_issues.csv','text/csv')
    else: st.caption('Fictional data is isolated from your real database.')
    with st.expander('Advanced scoring priorities',expanded=False):
        # Canonical state is distinct from transient Streamlit widget state.
        original=validated_weights(st.session_state.get('profile_weights'))
        weights=validated_weights(st.session_state.get('active_weights'),original)
        st.session_state.active_weights=weights.copy()
        st.button('Restore profile weights',on_click=restore_weights)
        epoch=st.session_state.get('weight_form_epoch',0)
        with st.form(f'weight_form_v44_{epoch}'):
            draft={k:st.slider(k,0,100,value=int(weights[k]),key=f'weight_v44_{epoch}_{k}') for k in FACTORS}
            if st.form_submit_button('Apply scoring priorities'):
                if not sum(draft.values()):
                    st.warning('At least one weight must be positive. Your existing profile has been kept.')
                else:
                    st.session_state.active_weights=validated_weights(draft,original)
                    st.session_state.weight_form_epoch=epoch+1
                    st.rerun()
        st.caption('Quiz weights are applied automatically. Manual edits take effect when you click Apply.')
        min_cov=st.slider('Minimum metric coverage (%)',50,100,70,5,key='sd_min_cov')/100


if source == SOURCES[0]:
    cache = market_cache()
    base = recover_reference_currency_rows(merge_snapshots(st.session_state.get('live_data'), cache.snapshot()))
    st.session_state.live_data = base
    errors = st.session_state.get('live_errors', pd.DataFrame(columns=['ticker','issue']))
    u = tickers()
    pool = list(dict.fromkeys([t for t in REFERENCE_STARTER+DIVERSE+[t for group in DIVERSE_MORE for t in group] if t in u]+u))
    usable = rankable_count(base)
    limited_available=limited_research_count(base) if not usable else 0
    automatic = page=='Discover' and not st.session_state.get('auto_scan_attempted_v49',False)
    # Explicit action only after first automatic attempt, never on slider/quiz reruns.
    if automatic:
        st.session_state.auto_scan_attempted_v49 = True
    previous = st.session_state.get('auto_scan_summary')
    needs_more = usable < TARGET
    if page=='Discover' and usable == 0 and not limited_available:
        st.caption('Your stock matches will appear as soon as usable financial records are available.')
    # First visit runs automatically; subsequent visits reuse available records.
    continue_scan = False
    if page=='Discover' and not automatic and needs_more and usable == 0:
        if previous:
            st.caption(f"Last automatic scan: {previous['usable']} fully rankable companies; {previous['reason']}.")
        if cache.cooling():
            st.warning('Yahoo Finance is temporarily limiting requests. Existing results remain available. Try expanding the search after the cooldown.')
        continue_scan = st.button('Continue automatic search' if usable else 'Retry automatic search',disabled=cache.cooling(),key='auto_continue')
    # Reuse a reasonable warm database immediately; expansion is optional.
    if (automatic and needs_more and usable<25 and limited_available<5) or continue_scan:
        with st.container(border=True):
            st.subheader('Finding your stock matches…')
            st.caption(f'Quick discovery: up to {ATTEMPT_LIMIT} candidate checks, targeting {TARGET} rankable companies. Results appear after the first scan; expand later. Real Yahoo Finance data only.')
            bar=st.progress(0.,text='Checking saved financial records…')
            status=st.empty()
            def auto_progress(attempted,budget,usable_now,target,symbol):
                bar.progress(min(1.,attempted/max(budget,1)),text=f'{attempted}/{budget} candidate checks • {symbol}')
                status.write(f'{usable_now} rankable companies available • target {target}')
            def auto_checkpoint(rows,issues):
                st.session_state.live_data=rows
                st.session_state.live_errors=issues
            result=automatic_scan(pool,base,errors,collect,cache,auto_progress,auto_checkpoint,time_budget=TIME_BUDGET,currency_recovery_candidates=REFERENCE_STARTER)
            st.session_state.auto_scan_summary=result
            # Rerun so the sidebar counts, filters and results all reflect the same database.
            st.rerun()
    base=st.session_state.get('live_data',pd.DataFrame())
    errors=st.session_state.get('live_errors',pd.DataFrame(columns=['ticker','issue']))
    usable=rankable_count(base)
    if page=='Discover' and previous and not automatic:
        st.caption(f"Last scan: {previous['received']} records received • {previous['usable']} fully rankable • {previous['reason']}.")
    limited_available=limited_research_count(base) if not usable else 0
    if page=='Discover' and not base.empty and not usable and not limited_available:
        audit=eligibility_frame(base)
        checks={'sector_ok':'Unsupported sector','fiscal_ok':'Missing, future or old fiscal date','currency_ok':'Currency missing or mismatched','price_ok':'Missing, future or old price date','coverage_ok':'Insufficient metric coverage (70% minimum)'}
        summary=pd.DataFrame([{'Eligibility check':label,'Records failing':int((~audit[k]).sum())} for k,label in checks.items()])
        if audit.currency_missing.any(): st.info('Some records lack confirmed currency metadata. Retry automatic search to refresh those companies using Yahoo’s price and annual statement currency fields. No currency is assumed.')
        st.warning(f'{len(base)} records received, but none meet the financial eligibility rules. Your investor profile is intact. See the rejection reasons below before retrying.')
        st.dataframe(summary,hide_index=True,use_container_width=True)
        st.caption(f'Eligibility evaluated at {pd.Timestamp.now(tz="UTC").isoformat()} UTC. Counts can overlap: one record may fail multiple checks. No missing data is replaced with invented financial values.')
        with st.expander('Show rejected records and dates',expanded=True):
            cols=['ticker','fiscal_date','price_date','currency','financial_currency','currency_match','price_currency_source','financial_currency_source','currency_issue','coverage','eligibility_reason']
            detail=audit.reindex(columns=cols)
            st.dataframe(detail,hide_index=True,use_container_width=True)
            st.download_button('Download eligibility diagnostics',detail.to_csv(index=False),'stockdraft_eligibility.csv','text/csv',key='eligibility_v44')

    if usable and page=='Discover':
        refmask=base.get('price_currency_source',pd.Series('',index=base.index)).fillna('').astype(str).str.contains('public-page reference',regex=False) | base.get('financial_currency_source',pd.Series('',index=base.index)).fillna('').astype(str).str.contains('public-page reference',regex=False)
        if refmask.any():
            with st.expander('Currency sources — Yahoo Finance',expanded=False):
                st.caption('Missing API currency fields for selected companies are recovered from dated Yahoo public financial pages. Prices and financial amounts are still retrieved from Yahoo; no blanket USD assumption is used.')
                st.dataframe(base.loc[refmask].reindex(columns=['ticker','currency','financial_currency','price_currency_source','financial_currency_source']),hide_index=True,use_container_width=True)
        if usable < TARGET: st.caption('Initial scan is incomplete; these are provisional matches from the available records. Expand the search below if you want more coverage.')
        st.caption(f'{usable} fully rankable companies at default coverage • {len(base)} collected records • {len(u)} candidate tickers. Reused financial data may be cached or imported; dates appear in reports.')
if source=='Fictional demo':
    base=cached_demo(); st.warning('DEMO MODE — every company, price and financial statement is fictional.')
else:
    base=st.session_state.get('live_data',pd.DataFrame()); errors=st.session_state.get('live_errors',pd.DataFrame())
mode='demo' if source=='Fictional demo' else 'real'
if base.empty and page=='Fantasy':
    render_league(pd.DataFrame(),mode); st.stop()
if base.empty and page=='Compare':
    battle(pd.DataFrame()); st.stop()
if base.empty and page in ('Portfolio','Watchlist'):
    (render_portfolio if page=='Portfolio' else render_watchlist)(pd.DataFrame(),mode); st.stop()
if base.empty:
    if source!= 'Fictional demo' and not errors.empty:
        with st.expander(f'Collection issues ({len(errors)})',expanded=False): st.dataframe(errors,hide_index=True,use_container_width=True)
    st.warning('Yahoo Finance has not supplied any usable company records. This is not a zero valuation or a zero match score. Use Retry automatic search above, or restore a saved CSV in Advanced data controls. No fictional data is substituted.'); st.stop()
if page=='Fantasy':
    # Public draft pool and rank do not depend on personal weights or filters.
    render_league(ranked(base,DEFAULT_WEIGHTS,.70),mode); st.stop()
# No all-zero scoring state can reach the ranking engine.
weights=validated_weights(st.session_state.get('active_weights'),st.session_state.get('profile_weights'))
rank=draft_percentiles(ranked(base,weights,min_cov,allow_partial=(mode=='real' and page in ('Discover','Compare') and rankable_count(base)==0)))
limited_mode=bool(not rank.empty and (rank.eligible & rank.currency_limited).any())
if limited_mode:
    weights=limited_research_weights(weights)
    st.warning(f'LIMITED RESEARCH MODE · {int(rank.eligible.sum())} companies with real Yahoo financial records. Currency metadata is missing, not confirmed mismatched. P/E, EV/EBITDA, cash flow yield, earnings yield, price/book, value rating and DCF are withheld. Rankings use the remaining six categories; valuation weight is temporarily zero and the other weights are normalized. No currency is guessed. These are research leads, not BUY/SELL candidates.')
    st.caption('Statement ratios use Yahoo’s annual figures as supplied, assuming internally consistent reporting units. Full valuation and new simulated trades require confirmed currency. Retry automatic search to restore full analysis.')
    if page=='Discover':
        diag=eligibility_frame(base)
        cols=['ticker','fiscal_date','price_date','currency','financial_currency','currency_match','price_currency_source','financial_currency_source','currency_issue','coverage','eligibility_reason']
        with st.expander('Currency diagnostics — missing metadata',expanded=False):
            detail=diag.reindex(columns=cols)
            st.dataframe(detail,hide_index=True,use_container_width=True)
            st.download_button('Download eligibility diagnostics',detail.to_csv(index=False),'stockdraft_eligibility.csv','text/csv',key='eligibility_limited_v48')
if page=='Portfolio':
    render_portfolio(rank,mode); st.stop()
if page=='Watchlist':
    render_watchlist(rank,mode); st.stop()
if page=='Compare':
    battle(rank); st.stop()
def reset_screen():
    for key in ('sd_sectors','sd_use_pe','sd_max_pe','sd_use_roe','sd_min_roe','sd_use_debt','sd_max_debt','sd_use_growth','sd_min_g','sd_use_fcf','sd_min_fcf','sd_signal','sd_min_match','sd_min_cov'):
        st.session_state.pop(key,None)

with st.sidebar:
    with st.expander('Advanced screening filters',expanded=False):
        st.button('Reset screening filters',on_click=reset_screen,key='sd_filter_reset')
        sectors=sorted(rank.sector.unique())
        # Automatically include newly discovered sectors if the previous selection was all sectors.
        if 'sd_sectors' in st.session_state:
            old=set(st.session_state.get('sd_sector_options',[]))
            sel=set(st.session_state.sd_sectors)
            if set(sectors)!=old:
                st.session_state.sd_sectors=sectors if sel==old else sorted(sel & set(sectors))
        st.session_state.sd_sector_options=sectors
        if 'sd_sectors' not in st.session_state: st.session_state.sd_sectors=sectors
        chosen=st.multiselect('Sectors',sectors,key='sd_sectors')
        use_pe=st.checkbox('Limit positive P/E',key='sd_use_pe'); max_pe=st.slider('Maximum P/E',5,100,30,disabled=not use_pe,key='sd_max_pe')
        use_roe=st.checkbox('Minimum ROE',key='sd_use_roe'); min_roe=st.slider('ROE (%)',-30,60,10,disabled=not use_roe,key='sd_min_roe')/100
        use_debt=st.checkbox('Maximum debt/equity',key='sd_use_debt'); max_debt=st.slider('Debt/equity (x)',0.,5.,1.5,.1,disabled=not use_debt,key='sd_max_debt')
        use_growth=st.checkbox('Minimum revenue growth',key='sd_use_growth'); min_g=st.slider('Revenue growth (%)',-30,50,5,disabled=not use_growth,key='sd_min_g')/100
        use_fcf=st.checkbox('Minimum FCF yield',key='sd_use_fcf'); min_fcf=st.slider('FCF yield (%)',-20,20,3,disabled=not use_fcf,key='sd_min_fcf')/100
        signal=st.selectbox('Research classification',['All','Potential BUY research','Potential SELL / avoid research','Further research'],key='sd_signal')
        min_match=st.slider('Minimum match score',0,100,0,key='sd_min_match')
show=rank[rank.eligible & rank.sector.isin(chosen) & (rank.match_score>=min_match)].copy()
if use_pe: show=show[show.pe<=max_pe]
if use_roe: show=show[show.roe>=min_roe]
if use_debt: show=show[show.debt_equity<=max_debt]
if use_growth: show=show[show.revenue_growth>=min_g]
if use_fcf: show=show[show.fcf_yield>=min_fcf]
if signal!='All': show=show[show.research_signal==signal]

def render_company_report(r,weights):
    st.write(f"**{r['name']}** · {r['sector']} · {r['industry']}")
    summary=r.get('business_summary')
    if isinstance(summary,str) and summary.strip():
        with st.expander('About the business — Yahoo Finance',expanded=False): st.text(summary)
    st.caption(f"Fiscal year: {r.get('fiscal_date','N/A')} | Price date: {r.get('price_date','N/A')} | Source: {r['source']}")
    st.caption(f"{r.status} • {r.research_signal} • Coverage: {r.coverage:.0%} • Financial currency: {r.get('financial_currency','N/A')}")
    if bool(r.get('currency_limited',False)): st.info('Currency unverified: the reported statement amounts retain their original unknown units; market-relative valuation is withheld.')
    if r.eligible: st.write(f'**Investor fit:** {match_band(r.match_score)}')
    cs=st.columns(4)
    for c,k,l in zip(cs,['draft_rating','match_score','quality_score','value_score'],['Draft percentile','Fundamental fit','Quality','Value']): c.metric(l,f'{r[k]:.1f}/100' if pd.notna(r[k]) else 'N/A')
    factor=pd.DataFrame({'Factor':list(FACTORS),'Score':[r[k] for k in FACTORS],'Weight %':[weights[k]/sum(weights.values())*100 for k in FACTORS]})
    st.dataframe(factor.round(1),hide_index=True,use_container_width=True)
    if r.eligible:
        st.bar_chart(factor.set_index('Factor')['Score'])
        strongest=factor.sort_values('Score',ascending=False).iloc[0]; weakest=factor.sort_values('Score').iloc[0]
        st.write(f"**Research conclusion:** strongest relative factor is {strongest.Factor} ({strongest.Score:.1f}/100); weakest is {weakest.Factor} ({weakest.Score:.1f}/100). Coverage {r.coverage:.0%}. Review raw ratios and risks before drawing a conclusion.")
    research_panel(r,weights)
    render_breakdown(r,rank,weights,'metric_lab_'+str(r.ticker))
    report=pd.DataFrame([{'Metric':label,'Value':fmt(k,r.get(k))} for k,label in METRICS.items()]); st.dataframe(report,hide_index=True,use_container_width=True)
    import json
    try:
        hist=pd.DataFrame(json.loads(r.history_json)); hist=hist.sort_values('date').set_index('date'); keys=['revenue','net_income','fcf']; st.subheader('Annual trends (reporting currency, millions)'); st.line_chart(hist[keys]/1e6)
        st.subheader('Common-size income statement'); common=hist[['gross_profit','operating_income','net_income']].div(hist.revenue.where(hist.revenue>0),axis=0)*100; st.dataframe(common.round(2),use_container_width=True)
        st.subheader('DuPont analysis'); st.write(f"Net margin {fmt('net_margin',r.get('net_margin'))} × asset turnover {fmt('asset_turnover',r.get('asset_turnover'))} × equity multiplier {fmt('equity_multiplier',r.get('equity_multiplier'))} = {fmt('roe',r.get('dupont_roe'))} ROE.")
        details=json.loads(r.get('piotroski_detail','{}')); st.subheader('Piotroski tests (reported shares proxy)'); st.dataframe(pd.DataFrame([{'Test':k,'Result':'Unavailable' if v is None else 'Pass' if v else 'Fail'} for k,v in details.items()]),hide_index=True,use_container_width=True)
    except Exception as e: st.info(f'Historical details unavailable: {e}')
    valuation_panel(r,'v3b_dcf_'+str(r.ticker))
    if limited_mode: st.caption('Similar-stock analysis resumes when full currency verification is available.')
    else: alternative_panel(r,rank)

st.subheader('Your starting five — limited research' if limited_mode else 'Your starting five')
if mode=='real' and not limited_mode:
    st.session_state.bt_current_picks=show.head(5).ticker.astype(str).tolist()
    if st.session_state.bt_current_picks:
        import json as _bt_json
        _archive={'captured_utc':pd.Timestamp.now(tz='UTC').isoformat(),'profile':st.session_state.investor_profile,'tickers':st.session_state.bt_current_picks,'weights':weights,'eligible_universe':int(rank.eligible.sum()),'selection':'Current filtered starting five; user-exported, not independently authenticated'}
        st.download_button('Save today’s picks for forward performance tracking',_bt_json.dumps(_archive,indent=2),'stockdraft_dated_picks.json','application/json',key='bt_archive_download')
else:
    st.session_state.bt_current_picks=[]
st.caption(f'{len(show)} matches after filters • {int(rank.eligible.sum())} eligible reference companies • {len(rank)} collected records.')
st.caption('Draft percentile shows where a stock ranks in the collected universe. Fit measures alignment with your preferences. Neither predicts investment success.')
with st.expander('What do the ratings mean?',expanded=False):
    st.write('**Draft percentile:** how highly a stock ranks among eligible companies before filters. **Fit:** weighted financial score using your priorities. **Quality:** profitability, financial strength, earnings quality and stability. **Value:** relative valuation score, not a fair-value estimate. All scores are relative, not probabilities.')
    st.caption('Company descriptions use available Yahoo Finance metadata or the recorded industry classification. Growth signals are historical; see the full analysis for adjustable future valuation scenarios.')
if int(rank.eligible.sum())<50 or rank.loc[rank.eligible,'sector'].nunique()<5:
    st.caption('Small reference universe: collect more diversified companies for stronger comparisons.')
if show.empty:
    if rank.eligible.any():
        st.warning(f'{int(rank.eligible.sum())} companies are rankable, but none pass your current screening filters.')
    else:
        st.warning(f'{len(rank)} records collected, but none are eligible at your selected coverage and freshness settings. Missing information is not treated as zero.')
        st.caption(f'{int((~rank.supported).sum())} unsupported, stale or currency-mismatched records; {int((rank.supported & ~rank.eligible).sum())} supported records below the selected coverage threshold.')
        st.caption('If records are outdated, retry the automatic search or use Refresh oldest in Advanced data controls.')
    st.button('Reset screening filters to defaults',on_click=reset_screen,key='sd_empty_reset')
else:
    for place,(_,r) in enumerate(show.head(5).iterrows(),1):
        best=sorted((k for k in FACTORS if weights[k]>0),key=lambda k:r[k]*weights[k],reverse=True)[:2]
        reason='Why it fits: '+ ' and '.join(f'{k} ({r[k]:.0f}/100)' for k in best)+' contribute most to your weighted fit.'
        ratios=f"P/E: {fmt('pe',r.get('pe'))} · ROIC: {fmt('roic',r.get('roic'))} · FCF yield: {fmt('fcf_yield',r.get('fcf_yield'))}"
        st.markdown(stock_card(r,place,'Limited fit' if limited_mode else match_band(r.match_score),reason,ratios,weights=weights),unsafe_allow_html=True)
        if not limited_mode: card_actions(r,mode,'sd_pick_'+str(r.ticker))
        # Streamlit expanders normally execute hidden contents on every rerun.
        # Only build the charts and valuation models if this report was opened.
        if st.toggle(f'View full analysis — {r.ticker}',key='sd_report_'+str(r.ticker),value=False):
            with st.container(border=True):
                render_company_report(r,weights)

if source==SOURCES[0]:
    if 0 < usable < TARGET:
        with st.expander('Expand research universe (optional)',expanded=False):
            if previous:
                st.caption(f"Last automatic scan: {previous['usable']} fully rankable companies; {previous['reason']}.")
            if cache.cooling(): st.warning('Yahoo Finance is temporarily limiting requests. Existing results are available. Try again after the cooldown.')
            if st.button('Continue automatic search',disabled=cache.cooling(),key='auto_continue_results'):
                progress=st.progress(0.)
                def resume_progress(i,n,k,t,s): progress.progress(min(1.,i/max(n,1)),text=f'{i}/{n} candidate checks • {s} • {k} rankable')
                def resume_checkpoint(rows,issues):
                    st.session_state.live_data=rows; st.session_state.live_errors=issues
                st.session_state.auto_scan_summary=automatic_scan(pool,base,errors,collect,cache,resume_progress,resume_checkpoint,time_budget=TIME_BUDGET,currency_recovery_candidates=REFERENCE_STARTER)
                st.rerun()
    if usable >= TARGET:
        with st.expander('Expand research universe (optional)',expanded=False):
            st.caption('The current results already use a substantial dataset. Scan more candidates in one click, up to the 1,000-stock universe.')
            if st.button('Expand automatic search',disabled=cache.cooling(),key='auto_expand'):
                def expand_progress(i,n,k,t,s): progress.progress(min(1.,i/max(n,1)),text=f'{i}/{n} candidate checks • {s} • {k} rankable')
                def expand_checkpoint(rows,issues):
                    st.session_state.live_data=rows; st.session_state.live_errors=issues
                progress=st.progress(0.)
                st.session_state.auto_scan_summary=automatic_scan(pool,base,errors,collect,cache,expand_progress,expand_checkpoint,target=min(1000,usable+100),max_candidates=150,time_budget=180,currency_recovery_candidates=REFERENCE_STARTER)
                st.rerun()

with st.expander('Head-to-head stock comparison',expanded=False):
    compare_panel(rank)

with st.expander('Full market rankings and screening results',expanded=False):
    cols=st.columns(4)
    for c,label,value in zip(cols,['Dataset companies','Rankable','Passing filters','Average match'],[len(rank),int(rank.eligible.sum()),len(show),f'{show.match_score.mean():.1f}' if len(show) else '—']): c.metric(label,value)
    table=show[['ticker','name','sector','draft_rating','match_score','quality_score','value_score','pe','roe','revenue_growth','fcf_yield','coverage','research_signal']].copy()
    for k in ('roe','revenue_growth','fcf_yield','coverage'): table[k]=table[k]*100
    st.dataframe(table.round(2),hide_index=True,use_container_width=True,column_config={'draft_rating':st.column_config.NumberColumn('Draft percentile',format='%.1f'),'match_score':st.column_config.NumberColumn('Fundamental fit',format='%.1f'),'quality_score':'Quality','value_score':'Value','roe':'ROE %','revenue_growth':'Revenue growth %','fcf_yield':'FCF yield %','coverage':'Data coverage %'})
    st.download_button('Export screened results',show.drop(columns=['history_json','piotroski_detail'],errors='ignore').to_csv(index=False),'stockdraft_rankings.csv','text/csv')

with st.expander('Explore any company — detailed accounting report',expanded=False):
    lookup=select_stock('Select company (includes unranked)',rank.ticker.tolist(),names_for(rank),'sd_explore_company',index=None)
    if lookup is not None:
        if lookup in set(show.head(5).ticker):
            st.info('This company is in your starting five. Open its full analysis above.')
        else:
            selected_row=rank[rank.ticker==lookup].iloc[0]
            if not limited_mode: card_actions(selected_row,mode,'sd_lookup_'+str(lookup))
            render_company_report(selected_row,weights)

with st.expander('View original profile weights and risk notes',expanded=False):
    st.bar_chart(pd.Series(st.session_state.profile_weights,name='Weight %'))
    st.write('Quiz weights:', st.session_state.profile_weights)
    if st.session_state.get('profile_votes'):
        st.write('**DNA preference votes (14 scored questions)**')
        st.bar_chart(pd.Series(st.session_state.profile_votes,name='Votes').sort_values(ascending=False))
        st.caption('All eight styles appear seven times; each pair competes three times. Ties are settled by your own preference. Two context questions do not affect DNA.')
    for note in st.session_state.profile_notes: st.warning(note)
    st.caption('The match score measures relative alignment with your research priorities, not expected return or probability of success.')

with st.expander('Personalization audit — see the weights actually used',expanded=False):
    norm={k:100*v/sum(weights.values()) for k,v in weights.items()}
    st.dataframe(pd.DataFrame({'Factor':list(FACTORS),'Quiz %':[st.session_state.profile_weights[k] for k in FACTORS],'Active %':[round(norm[k],1) for k in FACTORS]}),hide_index=True,use_container_width=True)
    st.caption('Active weights are the actual scoring inputs. Retaking the quiz replaces any manual weight overrides.')
    if limited_mode: st.info('Valuation temporarily excluded; original profile is preserved.')
    elif weights != st.session_state.profile_weights:
        st.info('Active manual weight emphasis: '+classify(weights)+'. Your original quiz DNA is retained above.')
    # Reuse already calculated factor scores; keep the same eligible universe.
    bw=limited_research_weights(DEFAULT_WEIGHTS) if limited_mode else DEFAULT_WEIGHTS
    baseline=rank.assign(balanced=sum(rank[k]*v/sum(bw.values()) for k,v in bw.items() if v>0)).loc[lambda d:d.eligible].sort_values('balanced',ascending=False)
    current=rank[rank.eligible]
    a,b=st.columns(2)
    a.write('**Personalized top five (before filters)**')
    a.write(', '.join(current.ticker.head(5)) or 'None')
    b.write('**Default top five (before filters)**')
    b.write(', '.join(baseline.ticker.head(5)) or 'None')
    st.caption(f'{len(set(current.ticker.head(5)) & set(baseline.ticker.head(5)))} shared names. Different preferences can legitimately select the same companies; no forced ranking changes.')
    # Compare all eight fixed research templates on identical financial inputs.
    profiles,overlap,corr=(pd.DataFrame(),pd.DataFrame(),pd.DataFrame()) if limited_mode else profile_diagnostic(rank)
    if limited_mode: st.caption('Full eight-DNA audit is paused until valuation inputs can be verified.')
    if not profiles.empty:
        st.write('**All eight investor DNAs — ranking sensitivity test**')
        st.dataframe(profiles,hide_index=True,use_container_width=True)
        st.caption('Uses the eight fixed DNA templates, not your individual 65/35 blended quiz profile. Same eligible universe and factor scores, before filters.')
        st.write('**Top-five overlap (number of shared tickers)**')
        st.dataframe(overlap,use_container_width=True)
        st.write('**Full ranking similarity (Spearman correlation)**')
        st.dataframe(corr.round(2),use_container_width=True)
        st.download_button('Download eight-DNA test results',profiles.to_csv(index=False),'dna_ranking_test.csv','text/csv')
        st.caption('This is a cross-sectional ranking test, not a historical investment-return backtest. Similar results are possible when companies excel across factors.')
    if len(current)<50 or current.sector.nunique()<5:
        st.warning(f'Only {len(current)} eligible companies across {current.sector.nunique()} sectors. Add diversified batches for stronger comparisons. Existing fetched rows are retained.')

with st.expander('Data quality and collection issues',expanded=False):
    st.subheader('Data quality audit')
    if source!='Fictional demo' and not errors.empty:
        st.dataframe(errors,hide_index=True,use_container_width=True)
    st.caption('Collection timestamp, price date and fiscal date are distinct. Rows outside freshness/coverage limits are not ranked.')
    st.dataframe(rank.groupby('sector').agg(Collected=('ticker','size'),Rankable=('eligible','sum')).reset_index(),hide_index=True,use_container_width=True)
    st.dataframe(rank[['ticker','collected_at','price_date','fiscal_date','annual_periods','coverage','status']],hide_index=True,use_container_width=True)

    st.dataframe(rank[['ticker','source','fiscal_date','coverage','annual_periods','piotroski_tests','currency_match','tax_assumed','status']].round(2),hide_index=True,use_container_width=True)
    missing=pd.DataFrame({'Metric':[METRICS[k] for k in METRICS],'Missing %':[100*rank[k].isna().mean() if k in rank else 100 for k in METRICS]}); st.dataframe(missing.round(1),hide_index=True,use_container_width=True)
    if source!='Fictional demo': st.download_button('Export reusable raw metrics snapshot',base.to_csv(index=False),'financial_snapshot.csv','text/csv')

with st.expander('Financial methodology',expanded=False):
    st.subheader('How the scoring works')
    st.markdown('''- The quiz has 14 equally weighted preference questions, two unscored risk-context questions, and a user-selected tie-break if needed. Every DNA appears seven times and every pair competes three times. The winning DNA is determined by vote count, not by financial weight thresholds. Financial weights blend 65% winning-style template and 35% of the average templates of all selected answers. Weights sum to 100%. Manual changes override ranking weights, not the original DNA. Contrarian and aggressive growth profiles are limited proxies, not validated suitability or turnaround assessments.
- Financial metrics are calculated from matched annual fiscal statements, not scraped precomputed ratios. Price/risk and market capitalization come from Yahoo Finance in Yahoo mode.
- Direction-adjusted percentile ranks use industry peers when at least five usable observations exist, then sector, then the screened database reference universe (not currently filtered rows). A tied group uses midranks.
- Missing metrics receive 25/100; companies below the coverage threshold are not ranked. Banks, insurers and real estate are excluded, as are currency mismatches and fiscal data older than 550 days or live price dates older than 14 days. If no fully verified records are available, limited research can use records with missing currency metadata only, excluding valuation and reweighting the remaining categories; the same 70% coverage requirement applies.
- Match = weighted average of the seven factor scores. Quality = equal average of profitability, financial strength, earnings quality and stability; Value = valuation factor. Draft rating is the midrank percentile of the original match across all eligible companies before filters: 100 × (average ascending rank − 0.5) / eligible count. Ties share a percentile; a single company receives 50. Draft rating is display-only, does not change rankings, filters or research labels, and is not absolute quality or a probability. The reference set can change as data is added.
- Research labels use explicit heuristic thresholds, not probabilities or recommendations to transact. Potential BUY: match ≥65, quality ≥55, value ≥55. Potential SELL/avoid: value <25 and quality <45. Other rankable firms require further research.
- Annual ratios use last matched fiscal year (not TTM). ROIC uses estimated after-tax operating profit and average debt + equity − cash; tax defaults to 25% if unavailable/outside 0–50%. Dividend and market risk metrics use trailing price history. Piotroski uses reported ordinary shares as an issuance proxy, which can be distorted by splits or repurchases.
- No investment advice, no real transactions. Scores are relative to this dataset, not the whole market. Very small batches give weak comparisons. Financial statements may be delayed; validate material figures independently.''')
    st.write('Current normalized factor weights:',{k:round(v/sum(weights.values())*100,1) for k,v in weights.items()})
