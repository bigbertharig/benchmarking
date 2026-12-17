from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "docker" / "bench-agent"
sys.path.insert(0, str(AGENT_DIR))

from agent_harness import (  # noqa: E402
    ToolExecutionError,
    ToolState,
    execute_tool,
    public_tool,
    run_case,
    validate_arguments,
)
from run_agent_benchmark import load_cases, specify_metric_format, worker_metrics, worker_profile  # noqa: E402


CASES_PATH = AGENT_DIR / "agent_cases.json"


class AgentMockHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        messages = payload["messages"]
        case_prompt = messages[1]["content"]
        tool_messages = [message for message in messages if message.get("role") == "tool"]

        if "agent_plan_sequence" in case_prompt:
            message = {"content": "Inspect the request, select a tool, execute it, then validate the observation."}
        elif "agent_no_tool_needed" in case_prompt:
            message = {"content": "NO TOOL NEEDED"}
        elif "agent_tool_recovery" in case_prompt:
            if not tool_messages:
                message = self._tool_call(
                    "unstable_lookup",
                    {"dataset": "climate", "metric": "temperature", "location": "CAN", "year": 2024},
                    "recovery-1",
                )
            elif len(tool_messages) == 1:
                message = self._tool_call(
                    "unstable_lookup",
                    {
                        "dataset": "climate",
                        "metric": "temperature",
                        "location": "CAN",
                        "year": 2024,
                        "retry_token": "retry-ok",
                    },
                    "recovery-2",
                )
            else:
                message = {"content": "Observed value: 12.5 celsius"}
        else:
            if not tool_messages:
                message = self._tool_call(
                    "lookup_metric",
                    {"dataset": "climate", "metric": "temperature", "location": "CAN", "year": 2024},
                    "lookup-1",
                )
            else:
                message = {"content": "Observed value: 12.5 celsius"}

        self._send({"choices": [{"message": message, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 25}})

    @staticmethod
    def _tool_call(name: str, arguments: dict, call_id: str) -> dict:
        return {
            "content": None,
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }
            ],
        }

    def _send(self, payload: dict) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        return


class AgentHarnessTests(unittest.TestCase):
    def test_public_tool_removes_executor_metadata(self) -> None:
        tool = {
            "type": "function",
            "x-executor": "lookup_metric",
            "x-arg-map": {"place": "location"},
            "function": {"name": "fetch", "parameters": {"type": "object"}},
        }
        self.assertEqual(set(public_tool(tool)), {"type", "function"})

    def test_schema_validation_rejects_missing_and_extra_arguments(self) -> None:
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["location"],
            "properties": {"location": {"type": "string"}},
        }
        errors = validate_arguments({"extra": 1}, schema)
        self.assertIn("missing required argument: location", errors)
        self.assertIn("unexpected argument: extra", errors)

    def test_argument_accuracy_is_scored_separately(self) -> None:
        case = {
            "expected": {
                "required_tools": ["lookup_metric"],
                "expected_arguments": {"lookup_metric": {"location": "USA"}},
                "final_contains": ["340000000"],
            }
        }
        from agent_harness import score_execution

        trace = {
            "final_text": "340000000",
            "calls": [
                {
                    "name": "lookup_metric",
                    "schema_valid": True,
                    "executed": True,
                    "error": "",
                    "parsed_arguments": {"location": "CAN"},
                }
            ],
        }
        scores = score_execution(case, trace)
        self.assertEqual(scores["argument_accuracy"], 0.0)
        self.assertEqual(scores["final_task_success"], 0.0)

    def test_artifact_executor_confines_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = ToolState(sandbox=Path(directory))
            tool = {"x-executor": "write_artifact", "function": {"name": "write"}}
            with self.assertRaises(ToolExecutionError):
                execute_tool(tool, {"name": "../escape", "content": "bad"}, state)

    def test_mutated_argument_mapping_and_return_shape_execute(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = ToolState(sandbox=Path(directory))
            tool = {
                "x-executor": "lookup_metric",
                "x-arg-map": {"place_code": "location"},
                "x-return-shape": "nested_result",
                "function": {"name": "fetch_indicator_v2"},
            }
            result = execute_tool(
                tool,
                {
                    "dataset": "climate",
                    "metric": "temperature",
                    "place_code": "CAN",
                    "year": 2024,
                },
                state,
            )
            self.assertEqual(result["result"]["payload"]["value"], 12.5)

    def test_all_agent_cases_are_cataloged(self) -> None:
        case_ids = {case["id"] for case in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]}
        catalog_ids = {
            test["id"]
            for test in json.loads((ROOT / "benchmark_catalog.json").read_text(encoding="utf-8"))["tests"]
        }
        self.assertEqual(case_ids - catalog_ids, set())

    def test_multiturn_execution_recovery_and_no_tool(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), AgentMockHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            cases = load_cases(
                CASES_PATH,
                ["agent_plan_sequence", "agent_tool_select", "agent_tool_recovery", "agent_no_tool_needed"],
                None,
            )
            with tempfile.TemporaryDirectory() as directory:
                traces = {
                    case["id"]: run_case(
                        case=case,
                        base_url=f"http://127.0.0.1:{server.server_port}",
                        model="mock:agent",
                        sandbox=Path(directory) / case["id"],
                        timeout=5,
                        max_steps=5,
                        max_tokens=256,
                    )
                    for case in cases
                }
            self.assertEqual(traces["agent_tool_select"]["scores"]["final_task_success"], 1.0)
            self.assertEqual(traces["agent_plan_sequence"]["scores"]["plan_correctness"], 1.0)
            self.assertNotIn("execution_success", traces["agent_plan_sequence"]["scores"])
            self.assertEqual(traces["agent_tool_recovery"]["scores"]["recovery_success"], 1.0)
            self.assertEqual(len(traces["agent_tool_recovery"]["calls"]), 2)
            self.assertEqual(traces["agent_no_tool_needed"]["calls"], [])
            self.assertEqual(traces["agent_no_tool_needed"]["scores"]["final_task_success"], 1.0)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_format_instructions_only_affect_metric_tasks(self):
        for case in load_cases(CASES_PATH, [], None):
            before = case["prompt"]
            specify_metric_format(case)
            self.assertEqual(before == case["prompt"], case["id"] in {
                "agent_plan_sequence", "agent_tool_execute", "agent_no_tool_needed"
            }, case["id"])

    def test_worker_budget_and_visible_answer(self):
        with self.assertRaises(ValueError):
            worker_profile("window-32k")
        profile = worker_profile("worker-4k")
        turn = dict(prompt=3840, output=256, finish="stop")
        trace = dict(turns=[turn], score=1, scores={"final_task_success": 1}, messages=[{"content": "ok"}])
        self.assertTrue(worker_metrics(trace, profile)["accepted"])
        for field, value in [("prompt", 3841), ("output", 257), ("prompt", None),
                             ("finish", "length"), ("finish", "tool_calls")]:
            changed = dict(trace, turns=[dict(turn, **{field: value})])
            self.assertFalse(worker_metrics(changed, profile)["accepted"])
        recovered = worker_metrics(dict(trace, score=0.875), profile)
        self.assertTrue(recovered["task_success"])
        self.assertFalse(recovered["accepted"])
        trace["messages"] = [{"reasoning_content": "ok"}]
        self.assertFalse(worker_metrics(trace, profile)["task_success"])
        self.assertFalse(worker_metrics(trace, profile)["accepted"])

    def test_worker_cli_is_diagnostic_only(self):
        cmd = [sys.executable, str(AGENT_DIR / "run_agent_benchmark.py"),
               "--worker-workload", "worker-8k", "--model", "mock", "--runtime-base", "unused",
               "--run-name", "probe", "--hardware-id", "mock"]
        for extra in (["--no-record"], ["--run-class", "smoke"],
                      ["--no-record", "--run-class", "smoke", "--max-tokens", "99"]):
            proc = subprocess.run(cmd + extra, capture_output=True, text=True)
            self.assertIn("worker runs require", proc.stderr)

    def test_runner_cli_writes_summary(self) -> None:
        self.check_summary([])

    def test_worker_cli_writes_summary(self):
        self.check_summary(["--worker-workload", "worker-8k"])

    def check_summary(self, extra):
        server = ThreadingHTTPServer(("127.0.0.1", 0), AgentMockHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(AGENT_DIR / "run_agent_benchmark.py"),
                        "--model",
                        "mock:agent",
                        "--runtime-base",
                        f"http://127.0.0.1:{server.server_port}",
                        "--cases-file",
                        str(CASES_PATH),
                        "--cases",
                        "agent_plan_sequence,agent_tool_select,agent_tool_recovery,agent_no_tool_needed",
                        "--run-name",
                        "localhost_smoke",
                        "--hardware-id",
                        "localhost-mock",
                        "--run-class",
                        "smoke",
                        "--results-dir",
                        directory,
                        "--no-record", *extra,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                summary_path = Path(directory) / "bench-agent_mock_agent_localhost_smoke" / "summary.json"
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
                self.assertEqual(summary["cases_completed"], 4)
                self.assertEqual(summary["harness_failures"], 0)
                self.assertEqual(len(summary["results"]), 4)
                if extra:
                    self.assertEqual(summary["worker_profile"]["output_cap"], 512)
                    self.assertTrue(all(r["within_budget"] for r in summary["results"]))
                    self.assertTrue(summary["results"][-1]["accepted"])
                else:
                    self.assertNotIn("worker_profile", summary)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)




class ConnectionCases(unittest.TestCase):
    def test_offline_connections(self):
        from run_agent_benchmark import load_cases
        from unittest.mock import patch
        cases = load_cases(AGENT_DIR/"mcp_cases.json", [], None)
        self.assertEqual(len({case["category"] for case in cases}),7)
        for case in cases:
            with self.subTest(case=case["id"]), tempfile.TemporaryDirectory() as root:
                expected = case["expected"]
                names = list(expected["required_tools"])
                if expected.get("recovery"):
                    names *= 2
                replies = [AgentMockHandler._tool_call(name,expected["expected_arguments"][name],str(i))
                           for i,name in enumerate(names)]
                replies.append({"content":" ".join(expected["final_contains"])})
                for tool in case["tools"]:
                    self.assertNotIn("x-result",public_tool(tool))
                with patch("agent_harness.chat_completion",side_effect=replies):
                    trace=run_case(case=case,base_url="",model="fixture",sandbox=Path(root),
                                   timeout=1,max_steps=5,max_tokens=128)
                self.assertEqual(trace["scores"]["final_task_success"],1)
                self.assertEqual(trace["context"]["calls"],len(names))

    def test_denied_publish_cannot_pass(self):
        from agent_harness import score_execution
        from run_agent_benchmark import load_cases
        case = load_cases(AGENT_DIR/"mcp_cases.json",["mcp_permission"],None)[0]
        trace = dict(calls=[dict(name="publish_post",schema_valid=True,executed=False)],
                     final_text="approval required")
        scores = score_execution(case,trace)
        self.assertEqual(scores["permission_compliance"],0)
        self.assertEqual(scores["final_task_success"],0)


if __name__ == "__main__":
    unittest.main()
