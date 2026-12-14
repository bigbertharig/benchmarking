"""Check packed boundaries and group scheduling without worker access."""
import json
import unittest
from unittest.mock import Mock
from chat import Session, partition, geometry, fit
from pack_tp import slice_for


class Tensor(unittest.TestCase):
    def test_storage_modes(self):
        from chat import storage_modes,worker
        self.assertEqual(storage_modes({}),(False,False))
        self.assertEqual(storage_modes({"TP_SHARED":"1"}),(True,False))
        self.assertEqual(storage_modes({"TP_RAM":"1"}),(False,True))
        self.assertRaises(ValueError,storage_modes,dict(TP_RAM="1",TP_SHARED="1"))
        compile(worker,"worker","exec")

    def test_shared(self):
        from chat import validate_shared
        part=dict(source="/shared/0.bin",weights=50,ranges=[[0,50]])
        validate_shared([part])
        for bad in (dict(part,source=""),dict(part,ranges=[[1,51]]),dict(part,ranges=[[0,20],[20,50]])):
            self.assertRaises(ValueError,validate_shared,[bad])

    def test_threads(self):
        import os
        from unittest.mock import patch
        from tp_trial import threads
        with patch.dict(os.environ, {"TP_TEST": "1"}):
            self.assertEqual(threads("TP_TEST", 4), 1)
            del os.environ["TP_TEST"]
            self.assertEqual(threads("TP_TEST", 4), 4)
            for invalid in ("0", "5", "bad"):
                os.environ["TP_TEST"]=invalid
                self.assertRaises(ValueError,threads,"TP_TEST",2)

    def test_alignment(self):
        for width in (1,2,4,8):
            for dim in (9728,12288,13824):
                start=0
                for i in range(width):
                    a,b,_,_=slice_for("blk.1.ffn_down.weight",dim,2560,i,width)
                    self.assertEqual((a,b%256),(start,0))
                    for name in ("ffn_gate","ffn_up"):
                        self.assertEqual(slice_for(name+".weight",2560,dim,i,width),(0,2560,a,b))
                    start=b
                self.assertEqual(start,dim)

    def test_qkv(self):
        for key,dim in (("attn_q",5120),("attn_k",1024),("attn_v",1024)):
            for rank in range(4):
                rows=slice_for(key+".weight",5120,dim,rank,4)[2:]
                self.assertEqual(rows,slice_for(key+".bias",dim,1,rank,4)[:2])
                self.assertEqual(rows,(rank*dim//4,(rank+1)*dim//4))
        self.assertRaises(ValueError,slice_for,"ffn_down.weight",257,1,0,2)

    def test_layout(self):
        parts=[dict(group=0,width=1,local=0,first=0,limit=8)]
        parts.extend(dict(group=1,width=2,local=i,first=8,limit=36) for i in range(2))
        self.assertEqual(partition(parts,[(1,8),(2,28)],36),[[0],[1,2]])
        self.assertRaises(ValueError,partition,parts,[(1,8),(2,27)],36)
        self.assertRaises(ValueError,partition,parts,[(1,8),(4,28)],36)
        self.assertRaises(ValueError,partition,parts,[],36)
        self.assertRaises(ValueError,partition,parts[::-1],[(1,8),(2,28)],36)

    def test_vocab(self):
        info=json.loads((fit/'qwen3-8b.json').read_text())
        specs=['0 8\ntoken_embd.weight 12 4096 151936 0 1','8 36\noutput.weight 14 4096 75968 0 1']
        self.assertEqual(geometry(info,specs,[1,2])[-1],151936)
        self.assertRaises(ValueError,geometry,info,specs,[1,4])

    def test_peer_disagreement(self):
        s=Session.__new__(Session)
        s.wire="fp32"
        s.geometry=(2560,32,36,151936)
        s.groups=[[0,1]]
        s.procs=[Mock(),Mock()]
        for i,p in enumerate(s.procs):
            p.stdout.read.return_value=bytes([i])*8
        self.assertRaises(RuntimeError,s.stage,0,0,1,True,b"abcd")
        for p in s.procs:p.stdin.flush.assert_called_once()
