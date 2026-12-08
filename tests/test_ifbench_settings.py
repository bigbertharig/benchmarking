"""Check that IFBench setting variants send and retain the requested profile."""
import argparse
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "docker/bench-ifbench/run_ifbench.py"
spec = importlib.util.spec_from_file_location("bench_ifbench_runner", MODULE)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class FakeResponse:
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, *args):
        return json.dumps({"choices": [{"message": {"content": "final", "reasoning_content": "thought"}, "finish_reason": "stop"}], "usage": {"completion_tokens": 9}}).encode()

class IFBenchSettingsTests(unittest.TestCase):
    def test_request_profile_and_visible_final_answer(self):
        args = argparse.Namespace(temperature=0.7, top_p=0.8, presence_penalty=1.5,
                                  reasoning_effort="low", seed=42, max_tokens=4096, timeout=30)
        with patch.object(runner.urllib.request, "urlopen", return_value=FakeResponse()) as fetch:
            answer, usage, meta = runner.endpoint("http://example", "model", "prompt", args)
        body = json.loads(fetch.call_args.args[0].data)
        self.assertEqual((body["temperature"], body["top_p"], body["presence_penalty"]), (0.7, 0.8, 1.5))
        self.assertEqual((body["reasoning_effort"], body["max_tokens"], body["seed"]), ("low", 4096, 42))
        self.assertEqual((answer, usage["completion_tokens"], meta["reasoning_chars"], meta["finish_reason"]), ("final", 9, 7, "stop"))

    def test_reference_profile_omits_optional_fields(self):
        args = argparse.Namespace(temperature=0, top_p=None, presence_penalty=None,
                                  reasoning_effort=None, seed=42, max_tokens=2048, timeout=30)
        with patch.object(runner.urllib.request, "urlopen", return_value=FakeResponse()) as fetch:
            runner.endpoint("http://example", "model", "prompt", args)
        body = json.loads(fetch.call_args.args[0].data)
        self.assertEqual(body["temperature"], 0)
        for field in ("top_p", "presence_penalty", "reasoning_effort"):
            self.assertNotIn(field, body)

if __name__ == "__main__": unittest.main()
