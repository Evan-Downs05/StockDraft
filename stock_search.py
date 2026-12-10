"""Shared, typo-tolerant equity selectors. Ticker IDs remain the calculation keys."""
from difflib import SequenceMatcher
import re
import unicodedata
from hashlib import sha256

# Common names for the initial screen before any financial records are collected.
# Collected Yahoo names override these display aliases. No financial data here.
STARTER_NAMES = {
 'AAPL':'Apple Inc.', 'MSFT':'Microsoft Corporation', 'NVDA':'NVIDIA Corporation',
 'AMZN':'Amazon.com, Inc.', 'GOOGL':'Alphabet Inc. Class A (Google)', 'GOOG':'Alphabet Inc. Class C (Google)',
 'META':'Meta Platforms, Inc. (Facebook)', 'TSLA':'Tesla, Inc.', 'KO':'The Coca-Cola Company',
 'PEP':'PepsiCo, Inc.', 'NEM':'Newmont Corporation', 'DGX':'Quest Diagnostics Incorporated',
 'AMD':'Advanced Micro Devices, Inc.', 'AVGO':'Broadcom Inc.', 'ORCL':'Oracle Corporation',
 'CRM':'Salesforce, Inc.', 'INTC':'Intel Corporation', 'JNJ':'Johnson & Johnson',
 'LLY':'Eli Lilly and Company', 'WMT':'Walmart Inc.', 'COST':'Costco Wholesale Corporation',
 'XOM':'Exxon Mobil Corporation', 'CVX':'Chevron Corporation', 'CAT':'Caterpillar Inc.',
 'PG':'Procter & Gamble Company', 'MCD':"McDonald's Corporation", 'DIS':'The Walt Disney Company',
 'NFLX':'Netflix, Inc.', 'HD':'The Home Depot, Inc.', 'NKE':'NIKE, Inc.', 'SBUX':'Starbucks Corporation',
 'SPY':'SPDR S&P 500 ETF Trust', 'JPM':'JPMorgan Chase & Co.', 'V':'Visa Inc.', 'MA':'Mastercard Incorporated',
 'PLTR':'Palantir Technologies Inc.', 'QCOM':'QUALCOMM Incorporated', 'ADBE':'Adobe Inc.',
 'UNH':'UnitedHealth Group Incorporated', 'ABBV':'AbbVie Inc.', 'MRK':'Merck & Co., Inc.',
 'PFE':'Pfizer Inc.', 'ABT':'Abbott Laboratories', 'TMO':'Thermo Fisher Scientific Inc.',
 'UNP':'Union Pacific Corporation', 'WM':'Waste Management, Inc.', 'EOG':'EOG Resources, Inc.',
 'NEE':'NextEra Energy, Inc.', 'DUK':'Duke Energy Corporation', 'LIN':'Linde plc', 'VZ':'Verizon Communications Inc.',
 'BA':'The Boeing Company', 'GE':'GE Aerospace', 'RTX':'RTX Corporation', 'DE':'Deere & Company',
 'COP':'ConocoPhillips', 'OXY':'Occidental Petroleum Corporation', 'LOW':"Lowe's Companies, Inc.",
 'TGT':'Target Corporation', 'GM':'General Motors Company', 'F':'Ford Motor Company',
 'UBER':'Uber Technologies, Inc.', 'SHOP':'Shopify Inc.', 'PYPL':'PayPal Holdings, Inc.',
 'IBM':'International Business Machines Corporation', 'CSCO':'Cisco Systems, Inc.',
 'SPOT':'Spotify Technology S.A.', 'SNAP':'Snap Inc.', 'RBLX':'Roblox Corporation',
 'BRK-B':'Berkshire Hathaway Inc. Class B', 'BRK-A':'Berkshire Hathaway Inc. Class A',
}
ALIASES={'MSFT':('Microsoft',), 'GOOG':('Google',), 'GOOGL':('Google',), 'META':('Facebook',), 'KO':('Coke','Coca Cola'), 'DGX':('Quest Diagnostics',), 'NEM':('Newmont',), 'IBM':('International Business Machines',)}
STOP={'inc','incorporated','corp','corporation','company','co','limited','ltd','plc','the','class'}

def clean_name(value, ticker):
    s=str(value).strip()
    return '' if s.casefold() in ('','nan','none','n/a','<na>',str(ticker).casefold(),'unknown') else s

def names_for(*frames, extra=None):
    names=dict(STARTER_NAMES)
    for t,n in (extra or {}).items():
        if clean_name(n,t): names[str(t)]=str(n)
    for frame in frames:
        if frame is None or not hasattr(frame,'columns') or not {'ticker','name'}.issubset(frame.columns): continue
        for t,n in zip(frame['ticker'],frame['name']):
            n=clean_name(n,t)
            if n: names[str(t)]=n
    return names

def label(ticker,names):
    n=clean_name(names.get(ticker,''),ticker)
    return f'{ticker} — {n}' if n else str(ticker)

def normalize(s):
    s=unicodedata.normalize('NFKD',str(s).casefold())
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in s if not unicodedata.combining(c))))

def _forms(t,names):
    n=normalize(names.get(t,''))
    words=[w for w in n.split() if w not in STOP]
    return list(dict.fromkeys(x for x in [normalize(t),n,' '.join(words),*words,*[normalize(a) for a in ALIASES.get(t,())]] if x))

def search_symbols(query, symbols, names, limit=30):
    """Exact/prefix/substring first; fuzzy suggestions only for >=3 characters.
    Never invent symbols, never automatically commit a suggested security.
    """
    symbols=list(dict.fromkeys(symbols)); q=normalize(query)
    if not q: return symbols,False
    compact=q.replace(' ',''); hits=[]; fuzzy=[]
    for i,t in enumerate(symbols):
        forms=_forms(t,names); nt=normalize(t)
        if q==nt or compact==nt.replace(' ',''): score=0
        elif q in forms: score=1
        elif any(f.startswith(q) for f in forms): score=2
        elif any(q in f or compact in f.replace(' ','') for f in forms): score=3
        else:
            if len(compact)<3: continue
            sim=max((SequenceMatcher(None,compact,f.replace(' ','')).ratio() for f in forms),default=0)
            if sim >= (.72 if len(compact)<=4 else .70): fuzzy.append((-sim,i,t))
            continue
        hits.append((score,i,t))
    if hits: return [t for _,_,t in sorted(hits)][:limit],False
    return [t for _,_,t in sorted(fuzzy)][:min(limit,8)],True

def _options(query,symbols,names,selected):
    matches,fuzzy=search_symbols(query,symbols,names)
    return list(dict.fromkeys(matches+[t for t in selected if t in symbols])),matches,fuzzy

def _notice(st,query,matches,fuzzy,names):
    if str(query).strip():
        if not matches: st.caption('No matching company in this available list. Try another name or ticker.')
        elif fuzzy: st.caption('Did you mean '+ ' · '.join(label(t,names) for t in matches[:3])+'? Select the correct company below.')

def _widget_key(key,options,names):
    # Changing filtered options must not reset saved selections or select another ticker.
    sig=sha256(repr([(t,label(t,names)) for t in options]).encode()).hexdigest()[:16]
    return key+'_choice_'+sig

def select_stock(title,symbols,names,key,index=0,container=None,preferred=None):
    import streamlit as st
    ui=st if container is None else container; symbols=list(dict.fromkeys(symbols)); state=key+'_saved'
    if not symbols: return None
    if preferred in symbols: st.session_state[state]=preferred
    if state not in st.session_state:
        old=st.session_state.get(key)
        st.session_state[state]=old if old in symbols else (symbols[index] if index is not None and index<len(symbols) else None)
    current=st.session_state[state]
    if current not in symbols: current=None; st.session_state[state]=None
    query=ui.text_input('Search '+title.lower(),placeholder='Name or ticker (typos allowed)',key=key+'_query')
    options,matches,fuzzy=_options(query,symbols,names,[current]); _notice(ui,query,matches,fuzzy,names)
    wk=_widget_key(key,options,names)
    # Recreate the widget with the canonical saved ticker when a search changes.
    st.session_state[wk]=current
    def save(): st.session_state[state]=st.session_state.get(wk)
    return ui.selectbox(title,options,index=None,format_func=lambda t:label(t,names),key=wk,on_change=save,placeholder='Choose a company')

def select_stocks(title,symbols,names,key,default=(),maximum=25):
    import streamlit as st
    symbols=list(dict.fromkeys(symbols)); state=key+'_saved'
    if state not in st.session_state: st.session_state[state]=list(st.session_state.get(key,default) or [])
    current=[t for t in st.session_state[state] if t in symbols][:maximum]; st.session_state[state]=current
    query=st.text_input('Search '+title.lower(),placeholder='Name or ticker (typos allowed)',key=key+'_query')
    options,matches,fuzzy=_options(query,symbols,names,current); _notice(st,query,matches,fuzzy,names)
    wk=_widget_key(key,options,names)
    st.session_state[wk]=current
    def save(): st.session_state[state]=list(st.session_state.get(wk,[]))
    return st.multiselect(title,options,format_func=lambda t:label(t,names),key=wk,on_change=save,max_selections=maximum,placeholder='Choose companies')

def yahoo_name_lookup(symbols,key):
    """Optional, user-triggered directory lookup for names not yet collected.
    Does not download statements or alter the candidate universe.
    """
    import streamlit as st
    allowed=set(symbols); saved=key+'_directory'
    with st.expander('Can’t find a company name? Search Yahoo Finance',expanded=False):
        st.caption('Only needed for companies whose names have not been loaded. Results are restricted to this stock list.')
        q=st.text_input('Company name or ticker',key=key+'_remote_q',placeholder='e.g. Quest Diagnostics')
        if st.button('Look up company',key=key+'_remote_go',disabled=not q.strip()):
            try:
                import yfinance as yf
                quotes=yf.Search(q.strip(),max_results=12,news_count=0,enable_fuzzy_query=True,raise_errors=True,timeout=8).quotes
                found={str(x.get('symbol','')):str(x.get('longname') or x.get('shortname') or '') for x in quotes if str(x.get('symbol','')) in allowed and x.get('quoteType')=='EQUITY'}
                found={t:n for t,n in found.items() if clean_name(n,t)}
                st.session_state.setdefault(saved,{}).update(found)
                if found: st.success('Found: '+', '.join(label(t,found) for t in found))
                else: st.info('No matching equity in this list. Try the exact ticker.')
            except Exception: st.warning('Yahoo name lookup unavailable. Local names and ticker search still work.')
    return st.session_state.get(saved,{})
