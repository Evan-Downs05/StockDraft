"""Balanced educational investor preference quiz. No suitability assessment."""
from collections import Counter
from engine import FACTORS

F = list(FACTORS)
D,G,V,I,Q,A,C,B = range(8)
NAMES = ['Defensive Investor','Growth Seeker','Value Hunter','Income Investor','Quality Investor','Aggressive Growth Investor','Contrarian Investor','Balanced Investor']
# Fixed, interpretable research priorities, not forecasts or risk recommendations.
ARCHETYPES = dict(zip(NAMES, [
 (5,8,4,33,12,35,3), (9,19,43,8,12,6,3),
 (46,13,7,12,13,6,3), (12,8,5,15,9,10,41),
 (9,32,8,13,28,7,3), (5,13,68,3,5,3,3),
 (37,7,27,12,10,5,2), (15,15,15,15,15,15,10)
]))
MOTIVES = ['Financial security and stability','Sustainable business expansion','A low price relative to fundamentals','Regular, sustainable cash distributions','Exceptional profitability and cash earnings','Exceptional expansion potential despite uncertainty','Neglected companies with evidence of recovery','A broad mix of financial strengths']
# Four-way balanced blocks: each DNA appears 7 times, each pair 3 times.
# All scored answers are exactly one vote. Option position has no effect.
QUESTIONS = [
 ('Which company would you research first?', [('A dependable company with manageable debt',D),('An established business at an attractive price',V),('A business with durable competitive advantages',Q),('An overlooked company with signs of recovery',C)]),
 ('Which outcome would make your research most rewarding?', [('Regular cash distributions that can be sustained',I),('A broad combination of growth, value and quality',B),('Steady expansion in sales and earnings',G),('Exceptional expansion despite substantial uncertainty',A)]),
 ('A business has a strong year. Which detail matters most to you?', [('Its return on invested capital remains exceptional',Q),('Its balance sheet becomes more resilient',D),('Its customer base and earnings keep expanding',G),('Its new product could dramatically expand its market',A)]),
 ('Which opportunity would you most want to investigate?', [('A company with several reasonably strong financial attributes',B),('A business priced below a conservative estimate of worth',V),('A company returning reliable cash to shareholders',I),('A neglected business whose operating results are improving',C)]),
 ('Which company would earn a place on your research shortlist?', [('A company with well-covered recurring dividends',I),('A steady business able to withstand a downturn',D),('A business that looks solid across several financial measures',B),('A business consistently converting profits into cash',Q)]),
 ('Which finding would most encourage you to dig deeper?', [('The market appears to overlook evidence of a turnaround',C),('The company has a long runway for earnings growth',G),('The business trades at a discount to comparable firms',V),('A risky new market could multiply the business in size',A)]),
 ('When comparing otherwise interesting companies, what matters most?', [('Consistent finances and smaller price swings',D),('An attractive price relative to sustainable cash flow',V),('Consistent increases in revenue and earnings',G),('Recurring distributions supported by cash flow',I)]),
 ('Which investment thesis would you enjoy researching?', [('A business with an unusually large but uncertain growth opportunity',A),('A business with strengths across multiple financial categories',B),('A company with exceptional returns on capital',Q),('A company improving faster than pessimistic expectations',C)]),
 ('What trade-off sounds most appealing?', [('Accept slower growth for stronger finances',D),('Accept limited growth for a meaningful valuation discount',V),('Accept less current income for unusually high expansion potential',A),('Avoid relying too heavily on any single financial attribute',B)]),
 ('Which evidence would you most want to see in a financial report?', [('Strong margins and earnings backed by cash flow',Q),('Growth supported by recurring customer demand',G),('A credible recovery after previous disappointing results',C),('Cash flow sufficient to maintain distributions',I)]),
 ('A stock has fallen sharply. Which reason would most justify further research?', [('Its earnings growth outlook remains intact',G),('Its finances and operating stability remain strong',D),('The market may have overreacted to a temporary setback',C),('Several fundamentals still look reasonable together',B)]),
 ('Which business would you prefer to follow over the next few years?', [('One producing durable cash returns to shareholders',I),('One with exceptional but uncertain market expansion potential',A),('One trading below the value of its underlying cash flows',V),('One consistently generating high returns on capital',Q)]),
 ('What would most strengthen your confidence in a research thesis?', [('Steady finances through difficult economic conditions',D),('Cash distributions that remain well covered',I),('A genuine operating recovery that others have overlooked',C),('Evidence that an ambitious expansion is starting to succeed',A)]),
 ('What would you most like a research dashboard to highlight?', [('A rounded view of valuation, quality and growth',B),('Businesses steadily expanding sales and earnings',G),('Businesses with strong profitability and reliable earnings',Q),('Businesses trading cheaply relative to their fundamentals',V)]),
 ('When might you need the money used in this hypothetical exercise?', [('Within a year',None),('In 1–3 years',None),('In 3–5 years',None),('In more than 5 years',None)]),
 ('If a real investment fell substantially, could it affect essential expenses?', [('Yes, seriously',None),('Yes, somewhat',None),('Unlikely',None),('No',None)]),
]

def votes(answers):
    if len(answers)!=len(QUESTIONS) or any(not isinstance(a,int) or not 0<=a<len(q[1]) for a,q in zip(answers,QUESTIONS)):
        raise ValueError(f'Answer all {len(QUESTIONS)} questions.')
    counts=Counter(QUESTIONS[i][1][a][1] for i,a in enumerate(answers[:14]))
    return {name:counts[j] for j,name in enumerate(NAMES)}

def finalists(answers):
    v=votes(answers); high=max(v.values())
    return [name for name in NAMES if v[name]==high]

def normalize(values):
    total=sum(values)
    if total<=0: raise ValueError('Positive weights required.')
    exact=[100*x/total for x in values]; ints=[int(x) for x in exact]
    for i in sorted(range(len(values)),key=lambda i:exact[i]-ints[i],reverse=True)[:100-sum(ints)]: ints[i]+=1
    return dict(zip(F,ints))

def classify(weights, answers=None):
    # Manual weights do not change quiz DNA; this is only a nearest-template description.
    if answers is not None:
        tied=finalists(answers)
        if len(tied)!=1: raise ValueError('Choose a tie-break preference.')
        return tied[0]
    w=normalize([weights[k] for k in F])
    return min(NAMES,key=lambda n:sum((w[k]-x)**2 for k,x in zip(F,ARCHETYPES[n])))

def assess(answers, tie_choice=None):
    v=votes(answers); tied=finalists(answers)
    if len(tied)>1 and tie_choice not in tied: raise ValueError('Choose a tie-break preference.')
    label=tied[0] if len(tied)==1 else tie_choice
    # 65% leading style; 35% individualized mixture from all fourteen choices.
    w=normalize([.65*ARCHETYPES[label][j]+.35*sum(v[n]*ARCHETYPES[n][j] for n in NAMES)/14 for j in range(len(F))])
    notes=[]
    if answers[14]<=1: notes.append('Short horizon: individual stocks can lose value when you need the money.')
    if answers[15]<=1: notes.append('Losses could affect essential expenses; this educational quiz cannot establish suitability.')
    if label=='Aggressive Growth Investor': notes.append('Growth preference is not proof of risk capacity. This engine emphasizes measured growth, not speculative upside; it does not reward volatility.')
    if label=='Contrarian Investor': notes.append('The ranking currently uses valuation and reported growth as proxies; it does not establish market sentiment or turnaround potential.')
    return label,w,notes

def match_band(score):
    if score>=90:return 'Elite match'
    if score>=80:return 'Excellent match'
    if score>=70:return 'Strong match'
    if score>=60:return 'Good match'
    if score>=50:return 'Moderate match'
    if score>=40:return 'Weak match'
    return 'Poor match'
