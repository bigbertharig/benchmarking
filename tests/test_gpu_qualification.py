"""Contract tests for the hardware qualification runner."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/integration"))
import gpu_qualification as qualification


DEVICE = "amd:0000:13:00.0"


def plan(port=18100):
    return {
        "schema": qualification.SCHEMA,
        "devices": [DEVICE],
        "targets": [{"url": f"http://127.0.0.1:{port}", "devices": [DEVICE]}],
        "limits": {"max_temperature_c": 85, "max_power_w": 250},
        "cases": [{"name": "short", "kind": "decode", "output_tokens": 128,
                   "repetitions": 1, "prompt_chars": 500}],
    }


def sample(temp=50):
    return {"schema": "accelerator-telemetry/1", "observed_at": qualification.now(),
            "devices": [{"id": DEVICE, "vendor": "amd", "power_w": 180,
                         "power_source": "power1_input", "temperature_c": temp,
                         "utilization_pct": 90, "memory_used_bytes": 3_000_000_000}]}


def test_plan_rejects_remote_endpoint_and_unqualified_device():
    qualified = plan()
    qualification.validate(qualified)
    qualified["targets"][0]["url"] = "http://example.com:18100"
    with pytest.raises(ValueError, match="local HTTP"):
        qualification.validate(qualified)
    qualified = plan()
    qualified["devices"] = ["0"]
    with pytest.raises(ValueError, match="vendor-qualified"):
        qualification.validate(qualified)


class Handler(BaseHTTPRequestHandler):
    request_body = None

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        Handler.request_body = json.loads(self.rfile.read(length))
        body = {"usage": {"prompt_tokens": 1800, "completion_tokens": 128},
                "timings": {"predicted_per_second": 42.5, "prompt_per_second": 300},
                "choices": [{"finish_reason": "length"}]}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@pytest.fixture
def endpoint():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_decode_phase_preserves_sensor_samples_and_timing(tmp_path, monkeypatch, endpoint):
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    receipt = qualification.run_case(plan(endpoint),
                                     plan(endpoint)["cases"][0], tmp_path)
    assert receipt["status"] == "passed"
    assert receipt["requests"][0]["decode_tok_s"] == 42.5
    assert receipt["request_stats"]["mean_decode_tok_s"] == 42.5
    assert receipt["devices"][0]["peak_temperature_c"] == 50
    assert (tmp_path / "samples.jsonl").read_text().count("\n") >= 1
    assert json.loads((tmp_path / "receipt.json").read_text())["status"] == "passed"
    assert Handler.request_body["min_tokens"] == 128


def test_temperature_limit_stops_before_request(tmp_path, monkeypatch, endpoint):
    monkeypatch.setattr(qualification, "snapshot",
                        lambda selection: sample(temp=90))
    Handler.request_body = None
    with pytest.raises(RuntimeError, match="temperature stop"):
        qualification.run_case(plan(endpoint), plan(endpoint)["cases"][0], tmp_path)
    assert Handler.request_body is None


def test_incomplete_generation_is_failed_phase(tmp_path, monkeypatch, endpoint):
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    original = qualification.request_completion
    def incomplete(target, case):
        raise RuntimeError("incomplete load stimulus")
    monkeypatch.setattr(qualification, "request_completion", incomplete)
    receipt = qualification.run_case(plan(endpoint), plan(endpoint)["cases"][0], tmp_path)
    assert receipt["status"] == "failed"
    assert "incomplete load stimulus" in receipt["error"]

def test_plan_requires_each_device_exactly_once():
    bad = plan()
    bad["devices"].append("nvidia:fixture")
    with pytest.raises(ValueError, match="exactly one target"):
        qualification.validate(bad)


def test_execute_preflight_failure_keeps_receipt(tmp_path, monkeypatch):
    bad = plan()
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(bad))
    output = tmp_path / "run"
    monkeypatch.setattr(qualification, "snapshot",
                        lambda selection: (_ for _ in ()).throw(RuntimeError("card absent")))
    monkeypatch.setattr(sys, "argv",
                        ["gpu_qualification.py", "--plan", str(path),
                         "--output", str(output), "--execute"])
    with pytest.raises(SystemExit) as exc:
        qualification.main()
    assert exc.value.code == 2
    receipt = json.loads((output / "summary.json").read_text())
    assert receipt["stage"] == "preflight"
    assert receipt["status"] == "failed"
    assert "card absent" in receipt["error"]

def test_cli_writes_complete_run_receipt(tmp_path, monkeypatch, endpoint, capsys):
    value = plan(endpoint)
    value["cases"].insert(0, {"name": "idle", "kind": "idle", "seconds": 1})
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(value))
    output = tmp_path / "run"
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    monkeypatch.setattr(sys, "argv",
                        ["gpu_qualification.py", "--plan", str(path),
                         "--output", str(output), "--execute"])
    assert qualification.main() == 0
    receipt = json.loads((output / "summary.json").read_text())
    assert receipt["status"] == "passed"
    assert [case["name"] for case in receipt["cases"]] == ["idle", "short"]
    assert (output / "preflight.json").is_file()
    assert (output / "idle" / "samples.jsonl").is_file()
    assert (output / "short" / "receipt.json").is_file()


def test_junction_limit_stops_before_request(tmp_path, monkeypatch, endpoint):
    bad = plan(endpoint)
    bad["limits"]["max_junction_c"] = 100
    reading = sample()
    reading["devices"][0]["temperatures_c"] = {"edge": 50, "junction": 101}
    monkeypatch.setattr(qualification, "snapshot",
                        lambda selection: reading)
    Handler.request_body = None
    with pytest.raises(RuntimeError, match="junction stop"):
        qualification.run_case(bad, bad["cases"][0], tmp_path)
    assert Handler.request_body is None


def test_expected_power_cap_mismatch_fails_preflight(tmp_path, monkeypatch):
    value = plan()
    value["expected_power_caps_w"] = {DEVICE: 180}
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(value))
    reading = sample()
    reading["devices"][0]["power_cap_w"] = 220
    monkeypatch.setattr(qualification, "snapshot",
                        lambda selection: reading)
    monkeypatch.setattr(sys, "argv",
                        ["gpu_qualification.py", "--plan", str(path),
                         "--output", str(tmp_path / "run"), "--execute"])
    with pytest.raises(SystemExit) as exc:
        qualification.main()
    assert exc.value.code == 2
    receipt = json.loads((tmp_path / "run" / "summary.json").read_text())
    assert "power cap mismatch" in receipt["error"]


def test_power_cap_change_is_caught_by_sampler(tmp_path, monkeypatch):
    count = 0
    def changing(_selection):
        nonlocal count
        count += 1
        reading = sample()
        reading["devices"][0]["power_cap_w"] = 180 if count == 1 else 220
        return reading
    monkeypatch.setattr(qualification, "snapshot", changing)
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85},
                                    tmp_path / "samples.jsonl")
    with sampler:
        assert sampler.stop.wait(2)
    assert "power cap changed" in sampler.failure
    assert len(sampler.samples) == 1


def test_telemetry_adapter_uses_orchestration_command(tmp_path, monkeypatch):
    import sys
    provider = tmp_path / "telemetry.py"
    provider.write_text(
        "import json,sys\n"
        "assert sys.argv[1:] == ['--selection','amd:example']\n"
        "print(json.dumps({'schema':'accelerator-telemetry/1','devices':[{'id':'amd:example'}]}))\n"
    )
    monkeypatch.setenv("ORCHESTRATION_TELEMETRY_COMMAND",
                       f"{sys.executable} {provider}")
    assert qualification.snapshot("amd:example")["devices"][0]["id"] == "amd:example"


def test_telemetry_adapter_fails_closed(monkeypatch):
    import sys
    monkeypatch.setenv("ORCHESTRATION_TELEMETRY_COMMAND",
                       f"{sys.executable} -c 'import sys;sys.exit(4)'")
    with pytest.raises(RuntimeError, match="telemetry unavailable"):
        qualification.snapshot("amd:example")
