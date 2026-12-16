import unittest
from unittest.mock import patch

from scripts.integration import chat_readiness as chat


def choice(text, finish="stop"):
    return {"finish_reason": finish, "message": {"content": text, "reasoning_content": "private"}}


class ChatTests(unittest.TestCase):
    def test_history_is_per_dialog_and_private_fields_are_dropped(self):
        calls = []

        def request(path, body):
            calls.append(list(body["messages"]))
            return {"choices": [choice("OK")]}

        with patch.dict(chat.DIALOGS, {"a": [("first", "OK"), ("second", "OK")],
                                      "b": [("new", "OK")]}, clear=True):
            result = chat.evaluate(request, {}, "", 1)
        self.assertEqual(len(result), 3)
        self.assertEqual([len(m) for m in calls], [1, 3, 1])
        self.assertEqual(calls[1][1], {"role": "assistant", "content": "OK"})
        self.assertNotIn("private", str(result))
        self.assertEqual(sum(map(len, chat.DIALOGS.values())), 20)

    def test_no_answer_never_passes_or_advances_dialog(self):
        def request(path, body):
            return {"choices": [choice(None, "length")]}
        with patch("builtins.print"):
            result = chat.compare(request, chat.settings("", 512, 2048, False), 1)
        self.assertIsNone(result["candidate"])
        self.assertEqual(result["variants"][0]["skipped"], 8)
        self.assertEqual(result["variants"][0]["checks"][0]["outcome"], "budget_without_final")

    def test_format_and_completion(self):
        self.assertEqual(chat.grade("reasoning", "Cal", choice("**Cal**")), "format_mismatch")
        for text in ['{"count":7.0}', '{"count":7,"count":7}', '{}', '<think>7</think>', '']:
            self.assertNotEqual(chat.grade("json", {"count": 7}, choice(text)), "pass")
        self.assertEqual(chat.grade("json", {"count": 7}, choice('{"count":7}')), "pass")
        self.assertEqual(chat.grade("summary", None, choice("Sunday at Elm Hall.")), "pass")
        self.assertEqual(chat.grade("summary", None, choice("Monday at Elm Hall.")), "mismatch")

    def test_calibration_changes_one_factor_and_ranks_completed_only(self):
        variants = list(chat.settings("enable_thinking", 512, 2048, True))
        self.assertEqual([v[0] for v in variants],
                         ["baseline", "enable_thinking", "larger_budget", "concise", "sampling"])
        def request(path, body):
            return {"choices": [choice("OK" if body.get("chat_template_kwargs") else "wrong")]}
        with patch.dict(chat.DIALOGS, {"a": [("first", "OK")]}, clear=True), patch("builtins.print"):
            result = chat.compare(request, variants, 2)
        self.assertEqual(result["candidate"], "enable_thinking")
        self.assertEqual(result["planned_per_variant"], 2)
