import unittest
from clock_curve import LEVELS, predict, summary, fit

class Curve(unittest.TestCase):
    def test_normalization(self):
        for model in ('linear','power','reciprocal'):
            self.assertAlmostEqual(predict(model,1,.7),1)
    def test_recovery(self):
        for kind in ('linear','power','reciprocal'):
            trials=[dict(mhz=f,observed=[f]*4,decode_tps=5*predict(kind,f/1368,.6),
                         peak=60,ttft_ms=1000) for f in LEVELS]
            rows=summary(trials)
            self.assertEqual(rows[-1]['percent'],100)
            self.assertAlmostEqual(fit(kind,rows)[0],.6,places=3)
    def test_median(self):
        trials=[dict(mhz=f,observed=[f]*4,decode_tps=v*f,peak=60,ttft_ms=500)
                for f in LEVELS for v in (1,1,20)]
        self.assertEqual(summary(trials)[0]['median_tps'],480)

if __name__=='__main__':unittest.main()
