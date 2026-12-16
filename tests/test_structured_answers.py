import io
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.integration import structured_answers as probe


def answer(expected):
    return json.dumps({"checks": [dict(item=i, status=s, line=n) for i, s, n in expected]})


def choice(content, finish="stop"):
    return {"message": {"content": content, "reasoning_content": "private"}, "finish_reason": finish}


class StructuredAnswersTests(unittest.TestCase):
    def test_classify(self):
        expected = probe.CASES["mixed"][1]
        valid = answer(expected)
        for content, finish, outcome in [
            (valid, "stop", "pass"), (None, "length", "budget_without_final"),
            (" ", "stop", "empty"), (valid, "length", "truncated"),
            ("{}", "stop", "wrong_shape"), ("invalid", "stop", "invalid_json"),
            ('{"checks": [], "checks": []}', "stop", "invalid_json"),
            (valid.replace("unknown", "yes"), "stop", "wrong_answer"),
            (valid.replace("null", "1"), "stop", "wrong_citation"),
            (valid.replace("null", "true"), "stop", "wrong_shape"),
        ]:
            with self.subTest(outcome=outcome):
                self.assertEqual(probe.grade(choice(content, finish), expected), outcome)

    def test_one_factor_at_a_time(self):
        settings = dict(probe.settings("enable_thinking reasoning_effort", 512, 2048))
        self.assertEqual(len(settings), 5)
        for name, config in settings.items():
            base = settings["baseline"]
            self.assertEqual(sum(config[k] != base.get(k) for k in config), int(name != "baseline"))
        self.assertEqual(len(list(probe.settings("", 512, 2048))), 3)

    def test_first_failure_stops_variant_and_never_wins(self):
        def request(path, body):
            if path == "/apply-template":
                return {"prompt": "example"}
            records = body["messages"][1]["content"]
            expected = next(e for prompt, e in probe.CASES.values() if records.startswith(prompt))
            return {"choices": [choice(answer(expected) if body["max_tokens"] > 512 else None)]}

        with patch("builtins.print"):
            result = probe.compare(request, probe.settings("", 512, 2048), 2)
            failed = probe.compare(request, probe.settings("", 128, 256))
        self.assertEqual([len(v["trials"]) for v in result["variants"]], [1, 1, 6])
        self.assertEqual(result["candidate"], "larger_budget")
        self.assertIsNone(failed["candidate"])
        self.assertNotIn("private", json.dumps(result))

    def test_unchanged_template_cannot_win_by_timing_noise(self):
        def request(path, body):
            if path == "/apply-template":
                return {"prompt": "unchanged"}
            records = body["messages"][1]["content"]
            expected = next(e for prompt, e in probe.CASES.values() if records.startswith(prompt))
            return {"choices": [choice(answer(expected) if "chat_template_kwargs" in body else "")]}

        with patch("builtins.print"):
            report = probe.compare(request, probe.settings("enable_thinking", 512, 2048))
        self.assertTrue(report["variants"][1]["passed"])
        self.assertTrue(report["variants"][1]["trials"][0]["template_unchanged"])
        self.assertIsNone(report["candidate"])

    def test_cli_writes_failed_report_without_private_text(self):
        def send(request, timeout):
            if request.full_url.endswith("/props"):
                return io.BytesIO(b'{"default_generation_settings":{"n_ctx":4096}}')
            if request.full_url.endswith("/apply-template"):
                return io.BytesIO(b'{"prompt":"example"}')
            return io.BytesIO(json.dumps({"choices": [choice(None, "length")]}).encode())

        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            argv = ["probe", "--port", "1234", "--model", "example", "--profile", "test",
                    "--out", str(report)]
            with patch("sys.argv", argv), patch("builtins.print"), patch.object(
                probe.urllib.request, "urlopen", side_effect=send
            ):
                self.assertEqual(probe.main(), 1)
                with self.assertRaises(SystemExit):
                    probe.main()
            data = json.loads(report.read_text())
            self.assertIsNone(data["candidate"])
            self.assertEqual(data["variants"][0]["trials"][0]["outcome"], "budget_without_final")
            self.assertNotIn("private", report.read_text())

    def test_bad_template_does_not_abort_other_variants(self):
        def reject(path, body):
            raise probe.urllib.error.HTTPError(path, 500, "template", {}, None)

        variants = dict(probe.settings("reasoning_effort", 512, 2048))
        result = probe.trial(reject, variants["reasoning_effort"], "mixed")
        self.assertEqual(result["outcome"], "template_error")
        with self.assertRaises(probe.urllib.error.HTTPError):
            probe.trial(reject, variants["baseline"], "mixed")

    def test_small_speed_difference_keeps_passing_baseline(self):
        rows = [{"name": "baseline", "seconds": 10.4}, {"name": "schema", "seconds": 10}]
        self.assertEqual(probe.select_candidate(rows), "baseline")
        rows[0]["seconds"] = 12
        self.assertEqual(probe.select_candidate(rows), "schema")
