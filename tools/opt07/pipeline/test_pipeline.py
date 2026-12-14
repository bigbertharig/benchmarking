import unittest
from roster import estimate, roster, fit
from chat import geometry, Session, turn, encode, decode
import json

class Plan(unittest.TestCase):
    def test_placement(self):
        info=json.loads((fit/'qwen2.5-coder-14b.json').read_text())
        for n in (1,2,3,4,5,6,7,8,12,16,32,48):
            stages=estimate(info,n,4096)
            self.assertEqual(len(stages),n)
            self.assertEqual([i for p in stages for i in range(p['first'],p['limit'])],list(range(48)))
            self.assertEqual(sum(p['need'] for p in stages),8982142976+48*4096**2)
    def test_dense_geometry(self):
        model=json.loads((fit/'qwen3-8b.json').read_text())
        for width in (2560,4096):
            model["embedding_length"]=width
            spec=f"0 1\ntoken_embd.weight 12 {width} 151936 0 1\noutput.weight 14 {width} 151936 1 2"
            self.assertEqual(geometry(model,[spec]),(width,32,36,151936))
            self.assertRaises(ValueError,geometry,model,[spec.split("output.weight")[0]])
        model["attention.head_count_kv"]=4
        self.assertRaises(ValueError,geometry,model,[spec])

    def test_tied_output(self):
        from manifest import tie_output
        parts=[dict(ranges=[[10,15],[20,30]],weights=15,need=20),
               dict(ranges=[[30,40]],weights=10,need=12)]
        layout=dict(parts=parts,spans=[[0,1,20],[1,2,12]])
        specs=["0 1\ntoken_embd.weight 12 1 8 6 8\n","1 2\n"]
        tie_output(layout,specs)
        self.assertEqual(parts[1]["ranges"][-1],[21,29])
        self.assertEqual(parts[1]["need"],20)
        self.assertIn("output.weight 12 1 8 10 8",specs[1])
        self.assertEqual(layout["replicated_bytes"],8)

    def test_default_geometry(self):
        self.assertEqual(geometry(None,[]),(5120,40,48,152064))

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
