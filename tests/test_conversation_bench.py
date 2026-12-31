import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docker" / "bench-agent"))
import conversation_bench as bench


def oracle(payload, usage):
    names = [item["function"]["name"] for item in payload.get("tools", [])]
    assert "x-result" not in json.dumps(payload.get("tools"))
    last = payload["messages"][-1]
    if last["role"] == "tool":
        observed = json.loads(last["content"])
        return {"content": observed.get("calibration", "ERROR")}
    if last["content"] == bench.INVENTORY:
        return {"content": json.dumps(names)}
    if "17 plus" in last["content"]:
        return {"content": "23"}
    if bench.RIG not in names:
        return {"content": "UNAVAILABLE"}
    return {"tool_calls": [{"id": "test", "type": "function",
                            "function": {"name": bench.RIG, "arguments": "{}"}}]}


@pytest.mark.parametrize("key", bench.CASES)
def test_control(key, tmp_path):
    rows = bench.scenario(key, 0, None, oracle, tmp_path)
    assert all(row["model_pass"] and row["routing_match"] for row in rows)
    if key == "retry":
        assert rows[0]["answer"] != rows[1]["answer"]
    if key == "recovery":
        assert rows[0]["calls"][0]["result"]["ok"] is False
        assert rows[1]["calls"][0]["result"]["ok"] is True


def test_routing_miss_is_not_a_model_denial(tmp_path):
    rows = bench.scenario("retry", 0, {bench.CHECK: bench.BOTH, bench.RETRY: []}, oracle, tmp_path)
    assert rows[1]["model_pass"] and not rows[1]["routing_match"]
    denied = bench.scenario("implicit", 0, None, lambda *_: {"content": "UNAVAILABLE"}, tmp_path)
    assert denied[0]["routing_match"] and not denied[0]["model_pass"]


def test_no_credit_for_stale_or_fabricated_results():
    assert not bench.grade("inventory", [], '["get_rig_status"]', [], "")
    assert not bench.grade("read", bench.BOTH, "correct", [], "correct")
    calls = [{"name": bench.RIG, "result": {"calibration": "correct"}}]
    assert not bench.grade("read", bench.BOTH, "old", calls, "correct")
    assert not bench.grade("unavailable", [], "UNAVAILABLE", calls, "correct")
    assert not bench.invoke({"function": {"name": "write_file"}}, {}, None)["ok"]


def test_cli_resume_and_isolation(tmp_path, monkeypatch):
    routes = tmp_path / "routes.json"
    bench.write(routes, {"version": bench.VERSION, "routes": {
        p: list(bench.BOTH) if p in (bench.CHECK, bench.INVENTORY) else []
        for turns in bench.CASES.values() for p, _, _ in turns}})
    monkeypatch.setattr(sys, "argv", ["runner", "--model", "test", "--runtime-base", "http://localhost",
                                     "--output", str(tmp_path), "--routing", str(routes)])
    monkeypatch.setattr(bench, "chat_completion", lambda base, p, timeout, measurements: oracle(p, measurements))
    bench.main()
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["control"]["strict_pass"] == 10
    assert summary["gateway"]["routing_misses"] == 4
    assert summary["gateway"]["strict_pass"] == 6
    assert all(r["model_pass"] is None for r in json.loads((tmp_path / "control-0-natural.json").read_text()))
    monkeypatch.setattr(bench, "chat_completion", lambda *a, **kw: pytest.fail("duplicate request"))
    bench.main()
    sys.argv[2] = "different"
    with pytest.raises(SystemExit):
        bench.main()
