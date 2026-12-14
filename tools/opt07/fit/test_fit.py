import tempfile
import unittest
from pathlib import Path
from catalog import scan
from plan import placement, plan


class Capacity(unittest.TestCase):
    def test_balance_including_endpoints(self):
        peak,parts=placement([4,4,4,4,4,4,4],4,4,3)
        self.assertEqual(peak,12)
        self.assertEqual(parts,[(0,2,12),(2,5,12),(5,7,12)])

    def test_kv_is_per_assigned_layer(self):
        m={"other":{"token_embd.weight":4,"output.weight":4},
           "layers":[6,6,6,6],"embedding_length":32,
           "attention.head_count":4,"attention.head_count_kv":2}
        r=plan(m,2,512)
        self.assertEqual(r["kv_per_layer"],32768)
        self.assertEqual(r["peak"],65552)

    def test_split_and_missing(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve()
            files=[root/f"a-{i:05d}-of-00002.gguf" for i in [1,2]]
            meta={"models":{"a":{"gguf":files[0].name,"status":"candidate",
                                  "model_size_bytes":3,"ngram_size_bytes":7}}}
            files[0].write_bytes(b"x"*3)
            self.assertIsNone(scan(meta,root)[0]["archive_bytes"])
            files[1].write_bytes(b"x"*7)
            self.assertEqual(scan(meta,root)[0]["archive_bytes"],10)

    def test_no_escape(self):
        with self.assertRaises(ValueError):
            scan({"models":{"x":{"gguf":"../outside.gguf"}}},Path.cwd())


class Receipt(unittest.TestCase):
    def setUp(self):
        from check import verify
        part = dict(rank=0, weights=8)
        self.worker = dict(plan=part, ready=dict(crc=17, loaded=8),
                           resident=dict(present=1, pages=1, process_swap=0),
                           closed=dict(event="closed"))
        self.report = dict(exit_code=0, barrier_at="now", workers={"a": self.worker})
        self.validate = lambda: verify(dict(parts=[part], weights=8), [17], self.report)

    def test_valid(self):
        self.validate()

    def test_corrupt(self):
        self.worker["ready"]["crc"] += 1
        self.assertRaises(ValueError, self.validate)

    def test_swap(self):
        self.worker["resident"]["process_swap"] = 4096
        self.assertRaises(ValueError, self.validate)

    def test_absent_page(self):
        self.worker["resident"]["present"] = 0
        self.assertRaises(ValueError, self.validate)

    def test_missing_barrier(self):
        del self.report["barrier_at"]
        self.assertRaises(ValueError, self.validate)


if __name__ == "__main__":
    unittest.main()
