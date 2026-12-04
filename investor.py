"""Transparent educational preference mapping; no investment suitability assessment."""
from engine import FACTORS, DEFAULT_WEIGHTS

F = list(FACTORS)
# Each answer is mapped to a seven-factor preference vector, in FACTORS order.
# No answer is objectively right or wrong. Horizon/risk capacity are separate cautions.
V = (4,2,0,2,2,1,0)
Q = (1,4,1,2,3,1,0)
G = (0,2,5,1,1,0,0)
D = (1,1,0,4,2,5,1)
I = (1,1,0,2,1,2,5)
B = (2,2,2,2,2,2,1)
C = (4,1,3,2,2,0,0)
A = (0,1,5,0,1,0,0)
QUESTIONS = [
 ('What would make you most excited about an investment?', [('Finding a business selling below its worth',V),('Owning a company growing rapidly',G),('Owning a dependable business',D),('Receiving recurring cash income',I)]),
 ('When would you realistically need this money?', [('Within a year',D),('In 1–3 years',D),('In 3–5 years',B),('In 5–10+ years',G)]),
 ('A holding falls 20% in a month. What is your likely reaction?', [('I would struggle with the loss',D),('I would review the business before deciding',Q),('I could hold through volatility if the thesis is intact',G),('I would look for evidence that the market overreacted',C)]),
 ('Which business story appeals to you most?', [('A mature company returning cash to owners',I),('A company with durable competitive advantages',Q),('A business expanding into new markets',G),('An overlooked company recovering from a setback',C)]),
 ('What is your preferred balance between upside and uncertainty?', [('Preserving capital matters most',D),('A middle ground',B),('I accept larger swings for potential growth',A),('I accept uncertainty when the price appears attractive',V)]),
 ('How important are regular cash distributions?', [('Essential to my objective',I),('Nice to have, not essential',B),('I prefer reinvestment in the business',G),('I care more about how effectively cash is used',Q)]),
 ('What concerns you most about a company?', [('Paying too much for the stock',V),('Excessive debt or weak liquidity',D),('Weak future growth',G),('Profits that do not turn into cash',Q)]),
 ('Which track record would you prefer?', [('Consistent profits through economic cycles',D),('Increasing earnings and sales',G),('High returns on invested capital',Q),('Improving results despite low market expectations',C)]),
 ('Two businesses have similar growth. Which gets your attention?', [('The one trading at a cheaper price',V),('The one with better profitability',Q),('The one with less debt and steadier results',D),('The one returning more sustainable cash to owners',I)]),
 ('How do you feel about companies that reinvest most of their earnings?', [('Great if they can grow rapidly',G),('Great if returns on that investment are strong',Q),('I prefer predictable distributions',I),('I prefer a mix of reinvestment and distributions',B)]),
 ('What would you investigate first after disappointing results?', [('Whether the market price has overreacted',C),('Whether cash generation supports earnings',Q),('Whether the balance sheet can handle pressure',D),('Whether future growth prospects remain intact',G)]),
 ('Which best describes your experience and interest?', [('I want straightforward, established businesses',D),('I enjoy researching underappreciated companies',C),('I enjoy researching fast-changing businesses',A),('I like comparing several aspects of a company',B)]),
 ('If an investment lost value, what impact would it have on your essential expenses?', [('A serious impact',D),('Some impact',D),('Little impact',B),('No impact on essential expenses',B)]),
 ('Which trade-off sounds most acceptable?', [('Slower growth for stronger balance sheets',D),('Lower distributions for higher growth potential',G),('Unpopular businesses at reasonable prices',V),('Paying a fair price for exceptional business economics',Q)]),
 ('What is your primary goal for this research exercise?', [('Capital preservation and steadiness',D),('Long-term wealth growth',G),('Income generation',I),('A blend of value, quality and growth',B)]),
]
ARCHETYPES = {'Value Hunter':V,'Quality Investor':Q,'Growth Seeker':G,'Defensive Investor':D,'Income Investor':I,'Balanced Investor':B,'Contrarian Investor':C,'Aggressive Growth Investor':A}

def normalize(values):
    total=sum(values)
    exact=[100*x/total for x in values]
    rounded=[int(x) for x in exact]
    for i in sorted(range(len(values)),key=lambda i:exact[i]-rounded[i],reverse=True)[:100-sum(rounded)]: rounded[i]+=1
    return dict(zip(F,rounded))

def assess(answers):
    if len(answers)!=len(QUESTIONS) or any(not isinstance(a,int) or not 0<=a<len(q[1]) for a,q in zip(answers,QUESTIONS)):
        raise ValueError('Answer all 15 questions.')
    # Explicit investment objectives and trade-offs carry more influence than
    # general preferences. Horizon and ability to absorb losses inform cautions,
    # not a claim of investment suitability or a stock recommendation.
    importance = [3,0,1,2,3,3,2,2,2,1,1,1,0,3,4]
    raw=[sum(importance[i]*QUESTIONS[i][1][a][1][j] for i,a in enumerate(answers)) for j in range(len(F))]
    profile=normalize(raw)
    # Convex transformation separates strong preferences, with a 2% floor
    # per factor so accounting fundamentals never disappear completely.
    sharp=[(x/max(raw))**2.4 for x in raw]
    remainder=[86*x/sum(sharp) for x in sharp]
    ints=[int(x) for x in remainder]
    for j in sorted(range(len(F)),key=lambda j:remainder[j]-ints[j],reverse=True)[:86-sum(ints)]: ints[j]+=1
    w=dict(zip(F,[2+x for x in ints]))
    label=min(ARCHETYPES,key=lambda k:sum((profile[f]-normalize(ARCHETYPES[k])[f])**2 for f in F))
    cautions=[]
    if answers[1]<=1: cautions.append('Short horizon: individual stocks can lose value when you need the money.')
    if answers[12]<=1: cautions.append('Losses could affect essential expenses; this educational quiz cannot establish suitability.')
    if answers[2]==0 or answers[4]==0: cautions.append('You prefer lower volatility, but even highly rated stocks can fall substantially.')
    return label,w,cautions

def match_band(score):
    if score>=90:return 'Elite match'
    if score>=80:return 'Excellent match'
    if score>=70:return 'Strong match'
    if score>=60:return 'Good match'
    if score>=50:return 'Moderate match'
    if score>=40:return 'Weak match'
    return 'Poor match'
