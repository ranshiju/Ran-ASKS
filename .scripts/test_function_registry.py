#!/usr/bin/env python3
"""Runtime function registry coverage and policy regression."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch


REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / ".scripts"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import function_registry as registry


def test_registry_and_runtime_have_exact_coverage():
    data = registry.load_registry()
    assert registry.validate_registry(data) == []
    assert registry.validate_runtime(data) == []
    assert len(data["functions"]) == 46
    assert data["functions"]["system.workspace_retention"]["bindings"]["wg"] == ["retention"]
    edition = data["functions"]["knowledge.public_knowledge"]
    assert edition["bindings"]["wg"] == ["public-knowledge"]
    assert edition["backends"] == ["agent", "api"]
    prep = data["functions"]["academic.project_prep"]
    assert prep["backends"] == ["agent"] and prep["allowed_callers"] == ["main_agent"]
    assert prep["bindings"]["wg"] == ["project-prep"]
    assert data["functions"]["system.workspace_checkpoint"]["backends"] == ["agent", "api"]
    assert data["functions"]["academic.author_works"]["control_owners"] == ["code"]
    assert data["functions"]["academic.citing_papers"]["control_owners"] == ["code"]
    assert data["functions"]["academic.paper_impact"]["backends"] == ["agent"]
    assert data["functions"]["artifact.review"]["backends"] == ["agent"]
    assert data["functions"]["artifact.review"]["allowed_callers"] == ["main_agent"]
    assert data["functions"]["artifact.science_exhibit"]["backends"] == ["agent"]
    assert set(data["states"]) == {"workspace", "research", "frontier", "oral_exam"}
    assert len(registry.observed_dsh_tools()) == 45
    assert registry.observed_dsh_tool_names() == registry.observed_dsh_tools()


def test_dsh_tools_receive_canonical_policy_metadata():
    tools = registry.load_dsh_tools()
    assert len(tools) == 45
    assert {"project_search", "project_read"} <= {t.name for t in tools if t.function_id == "knowledge.query"}
    assert all(tool.function_id for tool in tools)
    assert all("api_controller" in tool.allowed_callers for tool in tools)
    assert next(tool for tool in tools if tool.name == "read_raw").function_id == "knowledge.query"
    assert next(tool for tool in tools if tool.name == "source_search").function_id == "knowledge.query"
    assert next(tool for tool in tools if tool.name == "source_outline").function_id == "knowledge.query"
    assert next(tool for tool in tools if tool.name == "hub_route").function_id == "knowledge.hub"
    assert next(tool for tool in tools if tool.name == "comic_generate").function_id == "artifact.comic"


def test_recall_tools_expose_and_forward_explicit_history_flag():
    import dsh.tools as query_tools
    tools = {tool.name: tool for tool in query_tools.build_tools()}
    for name in ("wiki_recall", "admin_recall", "graph_search", "semantic_search"):
        tool = tools[name]
        assert tool.input_schema["properties"]["include_deprecated"]["type"] == "boolean"
        assert tool.input_schema["properties"]["include_deprecated"]["default"] is False
        for inputs, expected in (({"query": "old", "term": "old"}, False),
                                 ({"query": "old", "term": "old", "include_deprecated": True}, True)):
            with patch.object(query_tools, "_qa_call", return_value="{}") as call:
                tool.execute_fn(inputs)
            assert call.call_args.args[0] == name
            assert call.call_args.args[1]["include_deprecated"] is expected


def test_runtime_coverage_does_not_import_optional_dsh_providers():
    data = registry.load_registry()
    original_import = registry.importlib.import_module
    registry.importlib.import_module = lambda name: (_ for _ in ()).throw(
        AssertionError(f"unexpected provider import: {name}")
    )
    try:
        assert registry.validate_runtime(data) == []
    finally:
        registry.importlib.import_module = original_import


def test_registry_rejects_duplicate_yaml_keys():
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "registry.yaml"
        path.write_text("schema: first\nschema: second\n", encoding="utf-8")
        try:
            registry.load_registry(path)
        except registry.RegistryError as exc:
            assert "重复 YAML key" in str(exc)
        else:
            raise AssertionError("duplicate YAML key was silently accepted")


def test_registry_reports_invalid_yaml():
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "registry.yaml"
        path.write_text("functions: [\n", encoding="utf-8")
        try:
            registry.load_registry(path)
        except registry.RegistryError as exc:
            assert "无法读取 function registry" in str(exc)
        else:
            raise AssertionError("invalid YAML was silently accepted")


def test_resolution_enforces_caller_backend_and_state():
    resolved = registry.resolve(
        "knowledge.query", caller="sub_agent", backend="agent", state="research",
    )
    assert resolved["function_id"] == "knowledge.query"
    assert "dsh" not in resolved["bindings"]

    api = registry.resolve("knowledge.query", caller="api_controller", backend="api")
    assert "graph_search" in api["bindings"]["dsh"]
    oral = registry.resolve("state.oral_exam.manage", caller="main_agent", backend="agent", state="oral_exam")
    assert oral["bindings"]["wg"] == ["oral"]
    assert "dsh" not in oral["bindings"]
    oral_api = registry.resolve("state.oral_exam.manage", caller="api_controller", backend="api", state="oral_exam")
    assert ".scripts/oral_exam_api.py" in oral_api["bindings"]["implementations"]

    for function_id, caller, backend in (
        ("knowledge.ingest", "sub_agent", "agent"),
        ("worker.ingest.paper_workspace", "main_agent", "api"),
        ("artifact.write", "main_agent", "api"),
        ("state.oral_exam.manage", "sub_agent", "agent"),
    ):
        try:
            registry.resolve(function_id, caller=caller, backend=backend)
        except registry.RegistryError:
            pass
        else:
            raise AssertionError(f"expected policy rejection: {function_id}/{caller}/{backend}")


def test_fixed_pipelines_remain_code_owned():
    data = registry.load_registry()
    ingest = data["functions"]["knowledge.ingest"]
    presentation = data["functions"]["artifact.presentation"]
    assert ingest["kind"] == "pipeline" and "code" in ingest["control_owners"]
    assert ".scripts/ingest_pipeline.py" in ingest["bindings"]["pipelines"]
    assert presentation["kind"] == "pipeline" and "code" in presentation["control_owners"]
    assert "dsh" not in presentation["bindings"]


def test_manuscript_evaluation_resolves_to_host_without_api_or_fact_writes():
    for suffix in ("evaluation", "question", "title", "motivation", "introduction"):
        function_id = f"academic.manuscript_{suffix}"
        result = registry.resolve(function_id, caller="main_agent", backend="agent", state="research")
        assert result["control_owners"] == ["host_agent"]
        assert result["bindings"] == {
            "route_capabilities": {f"manuscript-{suffix}": ["general"]},
            "executor": "host_agent",
        }
        expected_effects = {"read", "project", "remote"} if suffix in ("motivation", "introduction") else {"read", "project"}
        assert set(result["effects"]) == expected_effects
        for caller, backend in (("main_agent", "api"), ("api_controller", "agent")):
            try:
                registry.resolve(function_id, caller=caller, backend=backend, state="research")
            except registry.RegistryError:
                pass
            else:
                raise AssertionError(f"{function_id} unexpectedly accepted {caller}/{backend}")


def test_library_and_visualization_are_functions_with_discoverable_entries():
    data = registry.load_registry()
    for key, entry in [('artifact.slide_library','slide-library'),('knowledge.visualize','graph-visualize'),
                       ('science.code_library','code-library'),('science.code_run','code-run')]:
        record = data['functions'][key]
        assert record['kind'] == 'function'
        assert record['maturity'] == 'preview'
        assert record['bindings']['wg'] == [entry]
        assert record['bindings']['route_capabilities'] == {entry:['general']}
        assert 'raw' not in record['effects'] and 'graph' not in record['effects']
        if key.startswith('science.code_'):
            assert 'dsh' not in record['bindings']
            registry.resolve(key, caller='main_agent', backend='agent')
            try:
                registry.resolve(key, caller='api_controller', backend='api')
            except registry.RegistryError:
                pass
            else:
                raise AssertionError(f'expected Agent-only function: {key}')
    assert set(data['states']) == {'workspace','research','frontier','oral_exam'}
    proc = subprocess.run([sys.executable,str(SCRIPTS/'wg.py'),'slide-library','show',
                           '--template','temp/nonexistent-template-test-only'],
                          cwd=REPO,capture_output=True,text=True,check=True)
    result = json.loads(proc.stdout)
    assert result['ok'] is False and result['status'] == 'error'


def test_runtime_drift_is_reported():
    data = deepcopy(registry.load_registry())
    data["functions"]["knowledge.query"]["bindings"]["dsh"].remove("graph_search")
    errors = registry.validate_runtime(data)
    assert any("DSH tool 漂移" in error and "graph_search" in error for error in errors), errors


def test_route_and_wg_use_registry_discovery():
    route = subprocess.run(
        [sys.executable, str(SCRIPTS / "route.py"), "--list"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout
    assert "持续工作:" in route and "可路由任务:" in route and "按需能力:" in route
    assert "task/state" not in route

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "wg.py"), "functions", "show", "knowledge.query"],
        cwd=REPO, capture_output=True, text=True, check=True,
    )
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["id"] == "knowledge.query"
    assert payload["sources"] == ["operations/config/function-registry.yaml"]


def test_ongoing_work_terminology_preserves_state_protocol():
    data = registry.load_registry()
    assert data["schema"] == "function-registry-v1"
    assert {state_id: record["authority"] for state_id, record in data["states"].items()} == {
        "oral_exam": "private/oral-exams/state.json",
        "workspace": "projects/<path>/workspace.yaml + .workspace/items + .workspace/memories",
        "research": "projects/<path>/workspace.yaml + research profile",
        "frontier": "academic/frontier/questions + academic/frontier/trajectories",
    }
    for state_id in data["states"]:
        assert data["functions"][f"state.{state_id}.manage"]["kind"] == "state_operation"

    for script_args in (
        ["function_registry.py", "resolve", "knowledge.query", "--format", "json"],
        ["wg.py", "functions", "resolve", "knowledge.query"],
    ):
        process = subprocess.run(
            [sys.executable, str(SCRIPTS / script_args[0]), *script_args[1:],
             "--caller", "main_agent", "--backend", "agent", "--state", "research"],
            cwd=REPO, capture_output=True, text=True, check=True,
        )
        payload = json.loads(process.stdout)
        resolved = payload["result"] if script_args[0] == "wg.py" else payload
        assert resolved["schema"] == "function-resolution-v1"
        assert resolved["state"] == "research"
        assert resolved["function_id"] == "knowledge.query"
        assert "dsh" not in resolved["bindings"]


def test_ongoing_work_cli_and_definition_use_new_terminology():
    listing = registry.render_route_listing()
    assert listing.startswith("持续工作:\n")
    assert "工作状态:" not in listing
    for script_args in (
        ["function_registry.py", "resolve", "--help"],
        ["wg.py", "functions", "resolve", "--help"],
    ):
        process = subprocess.run(
            [sys.executable, str(SCRIPTS / script_args[0]), *script_args[1:]],
            cwd=REPO, capture_output=True, text=True, check=True,
        )
        assert "--state" in process.stdout
        assert "持续工作类型 ID（兼容参数名）" in process.stdout
        assert "工作状态" not in process.stdout

    try:
        registry.resolve("knowledge.query", caller="main_agent", backend="agent", state="active")
    except registry.RegistryError as exc:
        assert "未知持续工作类型: active" in str(exc)
    else:
        raise AssertionError("lifecycle status was accepted as an ongoing-work type")

    definition = (REPO / "operations/engineering/adr/007-runtime-function-registry.md").read_text(encoding="utf-8")
    assert "**持续工作（工程语义：工作上下文）**" in definition
    assert "不迁移既有记录" in definition
    oral = (REPO / "operations/ORAL_EXAM.md").read_text(encoding="utf-8")
    assert "`oral_exam` 是一种持续工作" in oral
    assert "准备中、待开始、口试中、已暂停、已结束五种明确状态" in oral


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"function registry regression: {len(tests)}/{len(tests)} PASS")
