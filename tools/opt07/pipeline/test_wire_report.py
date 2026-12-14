"""Offline receipt checks for the four-rank compression experiment."""
import json
from pathlib import Path
import tempfile
import unittest
from wire_report import measure


class Check(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.hosts=list('abcd')
        self.events=[dict(hosts=self.hosts,groups=[[0,1,2,3]],event='start')]
        self.lines=[]
        for i in range(4):
            for name,mode in [('fp32',0),('q8',2),('scatter-pool',6)]:
                self.events.append(dict(event='request',prompt=[1]*5,mode=name,round=i,model='Qwen3-4B-Q4_K_M.gguf'))
                self.events.append(dict(event='reply',mode=name,round=i,ids=[1]*12,logits=[1.0]*12,
                                        forced=[1]*12 if i else None,ttft_s=2,tps=1))
                for pos in [0]+list(range(5,16)):
                    payload={0:1495040,2:397120,6:1121280}[mode]*(1 if pos else 5)+16
                    self.lines.append(f"wire {pos} {mode} {payload} 0.5")
        self.lines.append('closed 55 900 0 0')
        self.events.append(dict(event='closed',codes=[0]*4))
        (self.path/'receipt.json').write_text('{"exit_code":0}')

    def report(self):
        for h in self.hosts:
            (self.path/(h+'.log')).write_text('\n'.join(self.lines))
        (self.path/'events.jsonl').write_text('\n'.join(map(json.dumps,self.events)))
        return list(measure(self.path))

    def test_bytes(self):
        self.assertEqual([r['bytes_per_rank_token'] for r in self.report()],[1495056,397136,1121296])
        self.lines[1]=self.lines[1].replace('1495056','0')
        self.assertRaises(ValueError,self.report)

    def test_replay(self):
        self.events[-2]['forced']=[2]*12
        self.assertRaises(ValueError,self.report)

    def test_exit(self):
        self.events[-1]['codes'][-1]=1
        self.assertRaises(ValueError,self.report)
