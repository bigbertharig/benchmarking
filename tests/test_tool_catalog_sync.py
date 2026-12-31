"""Gateway tool import stays local and detects harness changes."""

import importlib.util
import json
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/active/sync_harness_tools.py"
spec = importlib.util.spec_from_file_location("sync_harness_tools", SCRIPT)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def test_tool_catalog_validates_and_reports_changes(tmp_path):
    source = tmp_path / "tools.json"
    source.write_text(json.dumps({"schema_version": 1, "servers": {
        "local_agents": {"purpose": "agents", "tools": [
            {"name": "list_local_agents", "approval": "automatic"}]},
        "rig_search": {"purpose": "search", "tools": [
            {"name": "search_web", "approval": "disabled"}]},
    }}))
    imported = sync.projection(source)
    assert sync.changed({}, imported)["added"] == ["local_agents.list_local_agents", "rig_search.search_web"]
    assert imported["source_sha256"]
    imported["servers"]["rig_search"]["tools"][0]["approval"] = "automatic"
    assert sync.changed(sync.projection(source), imported)["changed"] == ["rig_search.search_web"]


def test_invalid_schema_digest_preserves_last_valid_snapshot(tmp_path, monkeypatch):
    import pytest
    destination = tmp_path / 'current.json'
    destination.write_text('{"last_valid":true}')
    source = tmp_path / 'invalid.json'
    source.write_text(json.dumps({'schema_version':1,'servers':{'fixture':{'tools':[
        {'name':'read','approval':'automatic','input_schema':{'type':'object'},'input_schema_sha256':'wrong'}]}}}))
    monkeypatch.setattr(sync, 'DESTINATION', destination)
    monkeypatch.setattr('sys.argv', ['sync', '--source', str(source), 'sync'])
    with pytest.raises(SystemExit): sync.main()
    assert destination.read_text() == '{"last_valid":true}'


def test_tool_contract_and_pi_source_authority_are_preserved(tmp_path):
    import pytest
    source = tmp_path / "tools.json"
    contract = {
        "contract_version": 1, "effect": "read", "data_boundary": "local",
        "execution_mode": "synchronous", "result_mode": "inline",
        "repeatability": "safe", "reconciliation": "not_required",
        "permission_owner": "gateway", "resource_class": "cpu_light",
        "failure_classes": ["invalid_request"],
        "variants": [{
            "id": "cpu_single", "executor": "cpu_single", "status": "active",
            "source_authority": "pi_repository", "source_path": "tools/read.py",
            "placement_owner": "harness", "execution_mode": "synchronous",
            "resource_class": "cpu_light",
        }],
    }
    source.write_text(json.dumps({
        "schema_version": 1, "tool_contract_schema": "harness-tool-contract/1",
        "servers": {"fixture": {"tools": [{
            "name": "read", "approval": "automatic", "contract": contract,
        }]}},
    }))
    assert sync.projection(source)["tool_contract_schema"] == "harness-tool-contract/1"
    contract["variants"][0]["source_authority"] = "worker_copy"
    source.write_text(json.dumps({
        "schema_version": 1, "tool_contract_schema": "harness-tool-contract/1",
        "servers": {"fixture": {"tools": [{
            "name": "read", "approval": "automatic", "contract": contract,
        }]}},
    }))
    with pytest.raises(ValueError, match="tool variant"):
        sync.projection(source)


def test_delegation_variants_are_scoped_and_checked(tmp_path):
    import hashlib
    import pytest

    source = tmp_path / "catalog.json"
    digest = hashlib.sha256(b"{}").hexdigest()
    hashes = {f"{parent}/{mode}": digest for parent in ("cloud", "route")
              for mode in ("chat", "coding")}
    tool = {"name": "delegate_task", "approval": "automatic", "input_schema": {},
            "input_schema_sha256": digest, "launcher_schemas": {"version": 1, "sha256": hashes}}

    def project():
        source.write_text(json.dumps({"schema_version": 1, "servers": {
            "local_agents": {"purpose": "agents", "tools": [tool]}}}))
        return sync.projection(source)["servers"]["local_agents"]["tools"][0]

    assert project() == tool
    for key, bad in [("cloud/chat", "0" * 64), ("route/coding", "invalid")]:
        hashes[key] = bad
        with pytest.raises(ValueError, match="launcher schemas"):
            project()
        hashes[key] = digest
    tool["name"] = "another_tool"
    with pytest.raises(ValueError, match="invalid tool entry"):
        project()
    tool["name"] = "delegate_task"
    del hashes["cloud/coding"]
    with pytest.raises(ValueError, match="launcher schemas"):
        project()
