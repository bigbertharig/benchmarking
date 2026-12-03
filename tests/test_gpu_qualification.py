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


def test_three_hour_profiles_have_expected_phase_budgets():
    root = Path(__file__).resolve().parents[1] / "docs/examples"
    free = json.loads((root / "gpu_qualification_free_memory_20m.template.json").read_text())
    occupied = json.loads((root / "gpu_qualification_model_occupied_160m.template.json").read_text())
    qualification.validate(free)
    qualification.validate(occupied)
    assert sum(c["seconds"] for c in free["cases"]) == 1200
    assert sum(c["seconds"] for c in occupied["cases"]) == 9600
    assert [c["kind"] for c in occupied["cases"]].count("external") == 2


def test_model_occupied_external_tool_is_timed_and_logged(tmp_path, monkeypatch):
    import sys
    reading = sample()
    reading["devices"][0]["memory_total_bytes"] = 8_000_000_000
    monkeypatch.setattr(qualification, "snapshot", lambda selection: reading)
    case = {"name": "co_resident", "kind": "external", "seconds": 1,
            "bound_device": DEVICE, "require_occupied_vram_fraction": 0.3,
            "min_peak_utilization_pct": 0,
            "command": [sys.executable, "-c", "import time;print('healthy');time.sleep(1)"]}
    value = plan()
    value["cases"] = [case]
    qualification.validate(value)
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["status"] == "passed"
    assert receipt["external"]["exit_code"] == 0
    assert "healthy" in (tmp_path / "tool.log").read_text()


def test_external_tool_rejects_missing_model_occupancy_before_launch(tmp_path, monkeypatch):
    import sys
    reading = sample()
    reading["devices"][0]["memory_total_bytes"] = 8_000_000_000
    monkeypatch.setattr(qualification, "snapshot", lambda selection: reading)
    case = {"name": "co_resident", "kind": "external", "seconds": 1,
            "bound_device": DEVICE, "require_occupied_vram_fraction": 0.8,
            "min_peak_utilization_pct": 0,
            "command": [sys.executable, "-c", "print('should not run')"]}
    value = plan()
    value["cases"] = [case]
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["status"] == "failed"
    assert "lacks required occupied VRAM" in receipt["error"]
    assert not (tmp_path / "tool.log").exists()


def test_external_tool_early_exit_fails(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    case = {"name": "early", "kind": "external", "seconds": 3,
            "bound_device": DEVICE, "min_peak_utilization_pct": 0,
            "command": [sys.executable, "-c", "pass"]}
    value = plan()
    value["cases"] = [case]
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["status"] == "failed"
    assert "ended early" in receipt["error"]


def test_load_idle_cycle_respects_timer(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    def completion(_target, _case):
        time.sleep(0.1)
        return {"generated_tokens": 128, "decode_tok_s": 20., "prefill_tok_s": 100.}
    monkeypatch.setattr(qualification, "request_completion", completion)
    case = {"name": "cycle", "kind": "cycle", "seconds": 2,
            "on_seconds": 1, "off_seconds": 1,
            "prompt_chars": 500, "output_tokens": 128}
    value = plan()
    value["cases"] = [case]
    qualification.validate(value)
    start = time.monotonic()
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["status"] == "passed"
    assert receipt["request_stats"]["count"] > 0
    assert 1.8 <= time.monotonic() - start <= 3.0


def test_sustained_utilization_gate_rejects_spike_only(tmp_path, monkeypatch):
    import sys
    reading = sample()
    reading["devices"][0]["utilization_pct"] = 20
    monkeypatch.setattr(qualification, "snapshot", lambda selection: reading)
    case = {"name": "compute", "kind": "external", "seconds": 1,
            "bound_device": DEVICE, "min_mean_utilization_pct": 50,
            "command": [sys.executable, "-c", "import time;time.sleep(1)"]}
    value = plan()
    value["cases"] = [case]
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["status"] == "failed"
    assert "did not sustain 50%" in receipt["error"]


def test_decode_receipt_reports_early_late_rate(tmp_path, monkeypatch, endpoint):
    monkeypatch.setattr(qualification, "snapshot", lambda selection: sample())
    rates = iter([40., 40., 30., 30.])
    def completion(_target, _case):
        return {"generated_tokens": 128, "decode_tok_s": next(rates),
                "prefill_tok_s": 100.}
    monkeypatch.setattr(qualification, "request_completion", completion)
    case = {"name": "rate", "kind": "decode", "repetitions": 4,
            "prompt_chars": 500, "output_tokens": 128}
    value = plan(endpoint)
    value["cases"] = [case]
    receipt = qualification.run_case(value, case, tmp_path)
    assert receipt["request_stats"]["early_mean_decode_tok_s"] == 40
    assert receipt["request_stats"]["late_mean_decode_tok_s"] == 30
    assert receipt["request_stats"]["late_vs_early_decode_pct"] == -25.0


def test_single_power_excursion_is_recorded_and_clears(tmp_path, monkeypatch):
    count = 0
    def readings(_selection):
        nonlocal count
        count += 1
        reading = sample()
        reading["devices"][0]["power_w"] = 187.4 if count == 2 else 135.0
        return reading
    monkeypatch.setattr(qualification, "snapshot", readings)
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85,
                                                "max_power_w": 180},
                                    tmp_path / "samples.jsonl")
    with sampler:
        assert not sampler.stop.wait(3)
    assert sampler.failure is None
    assert len(sampler.samples) >= 6
    assert len(sampler.limit_events) == 1
    assert sampler.limit_events[0]["status"] == "unconfirmed"
    assert sampler.limit_events[0]["over_limit_count"] == 1
    assert len(sampler.limit_events[0]["readings"]) == 5


def test_sustained_power_excursion_stops_after_confirmation(tmp_path, monkeypatch):
    reading = sample()
    reading["devices"][0]["power_w"] = 187.4
    monkeypatch.setattr(qualification, "snapshot", lambda _selection: reading)
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85,
                                                "max_power_w": 180},
                                    tmp_path / "samples.jsonl")
    with pytest.raises(RuntimeError, match="power stop"):
        with sampler:
            pass
    assert len(sampler.samples) == 5
    assert sampler.limit_events[0]["status"] == "confirmed"
    assert sampler.limit_events[0]["over_limit_count"] == 5


def test_mild_temperature_excursion_requires_confirmation(tmp_path, monkeypatch):
    count = 0
    def readings(_selection):
        nonlocal count
        count += 1
        return sample(temp=85 if count == 2 else 50)
    monkeypatch.setattr(qualification, "snapshot", readings)
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85},
                                    tmp_path / "samples.jsonl")
    with sampler:
        assert not sampler.stop.wait(3)
    assert sampler.failure is None
    assert sampler.limit_events[0]["status"] == "unconfirmed"


def test_severe_temperature_stops_without_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(qualification, "snapshot", lambda _selection: sample(temp=95))
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85},
                                    tmp_path / "samples.jsonl")
    with pytest.raises(RuntimeError, match="temperature stop"):
        with sampler:
            pass
    assert len(sampler.samples) == 1
    assert sampler.limit_events[0]["status"] == "severe"


def test_four_of_five_power_readings_confirm_even_with_one_dip(tmp_path, monkeypatch):
    values = iter([185, 186, 120, 188, 187])
    monkeypatch.setattr(qualification, "snapshot",
                        lambda _selection: {**sample(), "devices": [
                            {**sample()["devices"][0], "power_w": next(values)}]})
    sampler = qualification.Sampler([DEVICE], {"max_temperature_c": 85,
                                                "max_power_w": 180},
                                    tmp_path / "samples.jsonl")
    with pytest.raises(RuntimeError, match="4/5 readings"):
        with sampler:
            pass
    assert sampler.limit_events[0]["status"] == "confirmed"
    assert sampler.limit_events[0]["over_limit_count"] == 4
