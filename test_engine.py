import unittest
import json
import numpy as np
import pandas as pd
from engine import *
from data import parse_tickers, tickers

class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.raw=demo_data()
    def test_dupont(self):
        np.testing.assert_allclose(self.raw.roe,self.raw.dupont_roe,rtol=1e-12)
    def test_fcf_and_valuation(self):
        r=self.raw.iloc[0]; a=json.loads(r.history_json)[0]
        self.assertAlmostEqual(r.free_cash_flow,a['ocf']-abs(a['capex']))
        self.assertAlmostEqual(r.fcf_yield,r.free_cash_flow/r.market_cap)
        self.assertAlmostEqual(r.pe,r.market_cap/a['net_income'])
    def test_piotroski(self):
        for _,r in self.raw.iterrows():
            self.assertEqual(r.piotroski_tests,9)
            self.assertEqual(r.piotroski,sum(json.loads(r.piotroski_detail).values()))
    def test_weights(self):
        a=score_universe(self.raw); b=score_universe(self.raw,{'Growth':100})
        np.testing.assert_allclose(b.match_score,b.Growth)
        self.assertFalse(a.ticker.tolist()==b.ticker.tolist())
        self.assertTrue(a.match_score.between(0,100).all())
        with self.assertRaises(ValueError): score_universe(self.raw,{})
    def test_missing_and_sector(self):
        a=self.raw.copy(); a.loc[0,METRIC_KEYS]=np.nan; a.loc[1,'sector']='Financial Services'; a.loc[2,'currency_match']=False; a.loc[3,'fiscal_date']='2000-01-01'
        s=score_universe(a).set_index('ticker'); self.assertFalse(s.loc[a.ticker[:4],'eligible'].any()); self.assertTrue(s.loc[a.ticker[:4],'match_score'].isna().all())
    def test_period_alignment(self):
        i=pd.DataFrame({'2025-12-31':[100.],'2023-12-31':[80.]},index=['Total Revenue']); b=pd.DataFrame({'2025-12-31':[200.],'2023-12-31':[150.]},index=['TotalAssets']); c=pd.DataFrame({'2025-12-31':[10.],'2023-12-31':[8.]},index=['OperatingCashFlow'])
        self.assertEqual(len(annual_rows(i,b,c)),1)
        self.assertTrue(np.isnan(annual_rows(i,b,c)[0]['fcf']))
    def test_risk(self):
        idx=pd.date_range('2025-01-01',periods=250,freq='B'); r=np.sin(np.arange(250))*.01; p=100*np.cumprod(1+r); h=pd.DataFrame({'Adj Close':p,'Close':p,'Dividends':0.},index=idx)
        bench=h['Adj Close'].pct_change().dropna(); m=price_metrics(h,bench); self.assertAlmostEqual(m['beta'],1.); self.assertEqual(m['dividend_yield'],0.)
    def test_tickers(self):
        self.assertEqual(parse_tickers('aapl, CROX, MSFT AAPL MKSI'),['AAPL','MSFT']); self.assertFalse(set(tickers())&EXCLUDED); self.assertEqual(len(tickers()),len(set(tickers())))
    def test_snapshot_roundtrip(self):
        import io
        a=score_universe(self.raw); b=score_universe(pd.read_csv(io.StringIO(self.raw.to_csv(index=False))))
        np.testing.assert_allclose(a.match_score,b.match_score)

if __name__=='__main__': unittest.main()
