"""Consumer of installed Orchestration CLI contracts; no sibling imports or fallback."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess


def request(arguments: list[str], schema: str) -> dict:
    try:
        command = json.loads(os.environ.get("BENCHMARK_ORCHESTRATION_COMMAND", '["rig"]'))
    except ValueError as exc:
        raise RuntimeError("BENCHMARK_ORCHESTRATION_COMMAND must be a JSON argv array") from exc
    if (not isinstance(command, list) or not command
            or any(not isinstance(x, str) or not x or "\x00" in x for x in command)):
        raise RuntimeError("BENCHMARK_ORCHESTRATION_COMMAND must be a nonempty JSON argv array")
    try:
        result = subprocess.run([*command, "inspect", *arguments], capture_output=True,
                                text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Orchestration inspection unavailable ({type(exc).__name__}); no fallback") from exc
    try:
        payload = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError("Orchestration returned invalid JSON") from exc
    if (not isinstance(payload, dict) or payload.get("schema") != schema
            or type(payload.get("ok")) is not bool):
        raise RuntimeError("Orchestration returned an unsupported inspection contract")
    if result.returncode or not payload["ok"]:
        kind = payload.get("kind", "command_failed")
        error = str(payload.get("error", "inspection failed"))[:1000]
        raise RuntimeError(f"Orchestration inspection refused ({kind}): {error}")
    return payload


def check_power(gpus) -> None:
    selected = list(gpus)
    if not selected or any(type(g) is not int or g < 0 for g in selected) or len(set(selected)) != len(selected):
        raise ValueError("Power check needs distinct nonnegative GPU IDs")
    selected.sort()
    payload = request(["power", "--gpus", ",".join(map(str, selected))], "rig-power-check/1")
    rows = payload.get("checks")
    if (payload.get("gpu_ids") != selected or not isinstance(rows, list)
            or len(rows) != len(selected)):
        raise RuntimeError("Orchestration returned incomplete power-check coverage")
    for gpu, row in zip(selected, rows):
        if not isinstance(row, dict) or type(row.get("gpu_id")) is not int or row["gpu_id"] != gpu:
            raise RuntimeError("Orchestration returned mismatched GPU identity")
        values = [row.get("actual_w"), row.get("planned_w")]
        if (row.get("matches") is not True
                or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values)
                or abs(values[0] - values[1]) >= 0.5):
            raise RuntimeError("Orchestration returned invalid power-check evidence")


def resolve_model_path(path: str) -> str:
    payload = request(["model-path", "--path", path], "rig-model-path/1")
    resolved = payload.get("resolved_path")
    if (payload.get("requested_path") != path or not isinstance(resolved, str)
            or not Path(resolved).is_absolute()):
        raise RuntimeError("Orchestration returned invalid model-path identity")
    return resolved


def lifecycle(operation: str, *, request_id: str, controller: str, **fields) -> dict:
    command = json.loads(os.environ.get('BENCHMARK_ORCHESTRATION_COMMAND', '["rig"]'))
    if not isinstance(command, list) or not command or not all(isinstance(v,str) and v and '\x00' not in v for v in command):
        raise ValueError('BENCHMARK_ORCHESTRATION_COMMAND must be a nonempty JSON argv array')
    packet = dict(schema='rig-lifecycle/1', operation=operation, request_id=request_id, controller=controller, **fields)
    result = subprocess.run([*command,'api','--request',json.dumps(packet)],capture_output=True,text=True,timeout=1200)
    payload = json.loads(result.stdout)
    if not isinstance(payload,dict) or payload.get('schema') != 'rig-lifecycle/1' or payload.get('operation') != operation or type(payload.get('ok')) is not bool:
        raise RuntimeError('unsupported lifecycle receipt')
    if result.returncode or not payload['ok']:
        raise RuntimeError('Orchestration refused '+operation+': '+str(payload.get('kind'))+' '+str(payload.get('message')))
    return payload


def managed_model(operation: str, model: str | None = None, *, gpu_ids: list[int] | None = None,
                  cards: int | None = None, ctx: int | None = None, use: str = "benchmark",
                  profile: str | None = None, placement_policy: str | None = None) -> dict:
    """Ask Orchestration to fit/load a model or unload a returned profile.

    Card IDs are optional experiment constraints. Inventory, admission, backend,
    power policy, runtime launch, and leases remain Orchestration's responsibility.
    """
    if operation not in ("fit", "load", "unload"):
        raise ValueError("operation must be fit, load, or unload")
    if not isinstance(model, str) or not model:
        raise ValueError("model or loaded profile is required")
    if gpu_ids is not None and (not gpu_ids or any(type(g) is not int or g < 0 for g in gpu_ids)
                                or len(set(gpu_ids)) != len(gpu_ids)):
        raise ValueError("gpu_ids must contain distinct nonnegative Orchestration card IDs")
    if gpu_ids is not None and cards is not None:
        raise ValueError("choose gpu_ids or cards")
    try:
        command = json.loads(os.environ.get("BENCHMARK_ORCHESTRATION_CONTROL_COMMAND", '["rig-control"]'))
    except ValueError as exc:
        raise RuntimeError("BENCHMARK_ORCHESTRATION_CONTROL_COMMAND must be a JSON argv array") from exc
    if (not isinstance(command, list) or not command
            or any(not isinstance(v, str) or not v or "\x00" in v for v in command)):
        raise RuntimeError("BENCHMARK_ORCHESTRATION_CONTROL_COMMAND must be a nonempty JSON argv array")
    if operation == "unload":
        method = "manager.unload_profile"
        arguments = {"args": [model]}
    else:
        method = "manager.fit_model" if operation == "fit" else "manager.load_model"
        kwargs = {"use": use}
        for key, value in (("gpu_ids", gpu_ids), ("cards", cards), ("ctx", ctx),
                           ("profile", profile), ("placement_policy", placement_policy)):
            if value is not None:
                kwargs[key] = value
        arguments = {"args": [model], "kwargs": kwargs}
    try:
        result = subprocess.run([*command, "request", method, "--arguments", json.dumps(arguments)],
                                capture_output=True, text=True, timeout=1200 if operation == "load" else 90,
                                check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Orchestration control unavailable") from exc
    try:
        receipt = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError("Orchestration control returned invalid JSON") from exc
    if (not isinstance(receipt, dict) or receipt.get("schema") != "orchestration-control/1"
            or type(receipt.get("ok")) is not bool):
        raise RuntimeError("Orchestration control returned an unsupported contract")
    if result.returncode or not receipt["ok"]:
        error = receipt.get("error") or {}
        raise RuntimeError(f"Orchestration refused {method}: {error.get('message', 'unknown error')}")
    return receipt["result"]
