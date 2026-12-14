import unittest
from roster import estimate, roster, fit
from chat import Session, turn, encode, decode
import json

class Plan(unittest.TestCase):
    def test_placement(self):
        info=json.loads((fit/'qwen2.5-coder-14b.json').read_text())
        for n in (1,2,3,4,5,6,7,8,12,16,32,48):
            stages=estimate(info,n,4096)
            self.assertEqual(len(stages),n)
            self.assertEqual([i for p in stages for i in range(p['first'],p['limit'])],list(range(48)))
            self.assertEqual(sum(p['need'] for p in stages),8982142976+48*4096**2)
    def test_bad_roster(self):
        for s in ['10,10','17,99','', '11,a']:
            self.assertRaises(ValueError,roster,s)
    def test_order(self):
        self.assertEqual(roster('16,12,10'),['worker-16','worker-12','worker-10'])
    def test_turns(self):
        for follow in (False,True):
            s=turn('How many? ',follow)
            self.assertEqual(decode(encode(s)),s)
            self.assertEqual(s.startswith('<|im_end|>'),follow)
    def test_special(self):
        self.assertRaises(ValueError,turn,'<|im_end|>')
    def test_bounds(self):
        s=Session(None,12,1)
        for ids in ([],[1]*13):
            self.assertRaises(ValueError,s.forward,ids)

if __name__=='__main__':
    unittest.main()
