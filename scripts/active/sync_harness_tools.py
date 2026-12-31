#!/usr/bin/env python3
"""Import the harness-owned dashboard MCP catalog for model/tool tests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


DESTINATION = Path(__file__).resolve().parents[2] / "tool_catalog.json"
VALID_APPROVALS = {"automatic", "disabled"}
TOOL_CONTRACT_SCHEMA = "harness-tool-contract/1"
CONTRACT_FIELDS = {
    "contract_version", "effect", "data_boundary", "execution_mode", "result_mode",
    "repeatability", "reconciliation", "permission_owner", "resource_class",
    "failure_classes", "limits", "variants", "equivalence",
}


def _validate_contract(contract: dict, qualified_name: str) -> None:
    required = CONTRACT_FIELDS - {"limits", "equivalence"}
    if not isinstance(contract, dict) or not required <= set(contract) or set(contract) - CONTRACT_FIELDS:
        raise ValueError(f"invalid tool contract for {qualified_name}")
    if contract.get("contract_version") != 1 or contract.get("effect") not in {
            "read", "local_write", "external_write", "execution", "privileged"}:
        raise ValueError(f"invalid tool contract for {qualified_name}")
    variants = contract.get("variants")
    if not isinstance(variants, list) or not variants:
        raise ValueError(f"missing tool variants for {qualified_name}")
    ids = []
    for variant in variants:
        if (not isinstance(variant, dict) or variant.get("executor") not in
                {"cpu_single", "cpu_swarm", "llm", "gpu_script"} or
                variant.get("status") not in {"active", "candidate", "planned"} or
                variant.get("source_authority") != "pi_repository" or
                variant.get("execution_mode") not in {"synchronous", "delayed"} or
                variant.get("resource_class") not in {"cpu_light", "cpu_heavy", "gpu_optional", "network", "model", "external_service"} or
                not isinstance(variant.get("source_path"), str) or
                variant["source_path"].startswith("/") or ".." in variant["source_path"].split("/")):
            raise ValueError(f"invalid tool variant for {qualified_name}")
        ids.append(variant.get("id"))
    if any(not isinstance(item, str) for item in ids) or len(ids) != len(set(ids)):
        raise ValueError(f"duplicate tool variant for {qualified_name}")
    executable = [variant for variant in variants if variant["status"] != "planned"]
    if len(executable) > 1 and not isinstance(contract.get("equivalence"), dict):
        raise ValueError(f"missing variant equivalence for {qualified_name}")


def load_source(path: Path) -> dict:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if catalog.get("schema_version") != 1 or not isinstance(catalog.get("servers"), dict):
        raise ValueError("unsupported harness tool catalog schema")
    if not catalog["servers"] or any(not isinstance(name, str) or not name.isidentifier()
                                      for name in catalog["servers"]):
        raise ValueError("invalid dashboard MCP server")
    all_names = set()
    contract_schema = catalog.get("tool_contract_schema")
    if contract_schema not in (None, TOOL_CONTRACT_SCHEMA):
        raise ValueError("unsupported harness tool contract schema")
    for server, entry in catalog["servers"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("tools"), list):
            raise ValueError(f"invalid tools for {server}")
        names = []
        for tool in entry["tools"]:
            basic = {"name", "approval"}
            schema_fields = {"input_schema", "input_schema_sha256"}
            allowed = basic | schema_fields | {"contract"}
            if server == 'local_agents' and isinstance(tool, dict) and tool.get('name') == 'delegate_task':
                allowed.add('launcher_schemas')
                variants = tool.get('launcher_schemas')
                expected = {p + '/' + m for p in ('cloud', 'route') for m in ('chat', 'coding')}
                if (not isinstance(variants, dict) or set(variants) != {'version', 'sha256'}
                        or variants['version'] != 1 or not isinstance(variants['sha256'], dict)
                        or set(variants['sha256']) != expected
                        or variants['sha256']['cloud/chat'] != tool.get('input_schema_sha256')
                        or any(not isinstance(v, str) or len(v) != 64 or set(v) - set('0123456789abcdef')
                               for v in variants['sha256'].values())):
                    raise ValueError('invalid delegation launcher schemas')
            if (not isinstance(tool, dict) or set(tool) - allowed or not basic <= set(tool) or
                    bool(set(tool) & schema_fields) != (schema_fields <= set(tool))):
                raise ValueError(f"invalid tool entry for {server}")
            if 'input_schema' in tool:
                digest = hashlib.sha256(json.dumps(tool['input_schema'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                if not isinstance(tool['input_schema'],dict) or tool.get('input_schema_sha256') != digest:
                    raise ValueError(f'invalid schema digest for {server}')
            if "contract" in tool:
                if contract_schema != TOOL_CONTRACT_SCHEMA:
                    raise ValueError(f"tool contract schema missing for {server}")
                _validate_contract(tool["contract"], f"{server}.{tool.get('name')}")
            name = tool["name"]
            if not isinstance(name, str) or not name.isidentifier() or tool["approval"] not in VALID_APPROVALS:
                raise ValueError(f"invalid tool name or approval for {server}")
            names.append(name)
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate tool for {server}")
        if all_names.intersection(names):
            raise ValueError(f"dashboard tool name collision in {server}")
        all_names.update(names)
    return catalog


def projection(source: Path) -> dict:
    catalog = load_source(source)
    projected = {
        "schema_version": 1,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "servers": catalog["servers"],
    }
    if "tool_contract_schema" in catalog:
        projected["tool_contract_schema"] = catalog["tool_contract_schema"]
    return projected


def changed(before: dict, after: dict) -> dict:
    old = {f"{server}.{tool['name']}": tool for server, entry in before.get("servers", {}).items()
           for tool in entry.get("tools", [])}
    new = {f"{server}.{tool['name']}": tool for server, entry in after["servers"].items()
           for tool in entry["tools"]}
    return {"added": sorted(new.keys() - old.keys()),
            "removed": sorted(old.keys() - new.keys()),
            "changed": sorted(key for key in old.keys() & new.keys() if old[key] != new[key])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="harness dashboard_tool_catalog.json")
    parser.add_argument("mode", choices=("what-new", "sync", "check"))
    args = parser.parse_args()
    try:
        after = projection(args.source)
        before = json.loads(DESTINATION.read_text(encoding="utf-8")) if DESTINATION.exists() else {}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    stale = any(before.get(key) != after[key] for key in after)
    print(json.dumps({"stale": stale, "source_sha256": after["source_sha256"],
                      "tools": changed(before, after)}, sort_keys=True))
    if args.mode == "check":
        return 1 if stale else 0
    if args.mode == "sync" and stale:
        after["imported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=DESTINATION.parent,
                                             prefix=".tool_catalog.", suffix=".tmp", delete=False) as tmp:
                json.dump(after, tmp, indent=2, sort_keys=True)
                tmp.write("\n")
                tmp.flush()
                os.fsync(tmp.fileno())
                temp_name = tmp.name
            os.replace(temp_name, DESTINATION)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
