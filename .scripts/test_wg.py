#!/usr/bin/env python3
"""wg.py 横向能力面薄包回归测试。

测试分层：
- 纯函数：envelope 契约、collect_sources_from_edges、build_parser
- 错误处理：query_graph_json 对 error dict 的检测（修复项）
- read-raw locator 逻辑：用 temp/ 下临时 md 验证 present/missing/全篇/二进制
"""
import importlib.util
import io
import json
import shutil
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

SCRIPT = Path(__file__).with_name("wg.py")
spec = importlib.util.spec_from_file_location("wg", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

REPO = Path(__file__).resolve().parent.parent
TEMP_TEST_DIR = REPO / "temp" / "test_wg_tmp"


def setup_temp_file(name: str, content: str) -> Path:
    """在 temp/test_wg_tmp/ 下建临时 md，返回 repo 相对路径（无后缀）。"""
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    p = TEMP_TEST_DIR / f"{name}.md"
    p.write_text(content, encoding="utf-8")
    return p


def cleanup():
    if TEMP_TEST_DIR.exists():
        shutil.rmtree(TEMP_TEST_DIR)


def capture_call(func, *args, **kw) -> dict:
    """调用 cmd_* 函数，捕获 stdout JSON 并解析。"""
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(*args, **kw)
    out = buf.getvalue().strip()
    data = json.loads(out)
    data["_rc"] = rc
    return data


# ============ envelope 契约 ============

def test_envelope_has_all_fields():
    """envelope 输出含 6 个必需字段 + rc=0。"""
    d = capture_call(module.envelope, "lookup", ["a"], sources=["s"], status="ok")
    for k in ("ok", "action", "result", "sources", "status", "error"):
        assert k in d, f"缺字段 {k}"
    assert d["action"] == "lookup"
    assert d["result"] == ["a"]
    assert d["sources"] == ["s"]
    assert d["status"] == "ok"
    assert d["error"] == ""
    assert d["_rc"] == 0


def test_envelope_error_status_implies_ok_false():
    """status=error 默认 ok=False。"""
    d = capture_call(module.envelope, "x", None, status="error", error="boom")
    assert d["ok"] is False
    assert d["error"] == "boom"


def test_envelope_explicit_ok_overrides_status():
    """status=empty + ok=False：missing locator 场景（read-raw 修复项）。"""
    d = capture_call(module.envelope, "read-raw", {}, status="empty", ok=False, error="missing")
    assert d["ok"] is False
    assert d["status"] == "empty"


# ============ collect_sources_from_edges ============

def test_collect_sources_from_edges_normal():
    """从 edges 列表提取 source locator，去重。"""
    obj = {"edges": [
        {"source": "a#nav"},
        {"source": "b#full"},
        {"source": "a#nav"},  # 重复
    ]}
    srcs = module.collect_sources_from_edges(obj)
    assert srcs == ["a#nav", "b#full"]


def test_collect_sources_empty():
    """无 edges 或非 dict → 空列表。"""
    assert module.collect_sources_from_edges({"edges": []}) == []
    assert module.collect_sources_from_edges({}) == []
    assert module.collect_sources_from_edges(None) == []


def test_collect_sources_skips_missing_source():
    """edge 无 source 字段 → 跳过。"""
    obj = {"edges": [{"predicate": "x"}, {"source": "a#nav"}]}
    assert module.collect_sources_from_edges(obj) == ["a#nav"]


def test_wiki_claim_sections_reject_citation_only_and_placeholders():
    import wiki_locator as wl
    citation_only = setup_temp_file(
        "citation-only-claim",
        "## 研究方向定位\n\n[^r1]\n\n## Content\n\n结论待巩固。[^r1]\n",
    )
    errors = wl.validate_claim_sections(
        citation_only, ("研究方向定位", "Content"))
    assert any("只有脚注" in error for error in errors), errors
    assert any("占位陈述" in error for error in errors), errors


def test_wiki_claim_sections_accept_substantive_cited_prose():
    import wiki_locator as wl
    page = setup_temp_file(
        "substantive-claim",
        "## 研究方向定位\n\n论文研究离子选择性传输。[^r1]\n\n"
        "## Content\n\n### 结论\n\n实验观察到稳定的渗透能输出。[^r1]\n",
    )
    assert wl.validate_claim_sections(page, ("研究方向定位", "Content")) == []


def test_wiki_claim_sections_distinguish_uncertainty_from_empty_placeholders():
    import wiki_locator as wl
    body = (
        "## Content\n作者认为该机制可能成立，但独立重复实验的证据仍待补充。[^r1]\n"
        "目前暂无证据支持该材料在室温下超导。[^r1]\n"
        "字段名为 `[待补充]`，模板说明如下：\n~~~markdown\n结论待巩固。\n~~~\n"
        "## Sources\n[^r1]: academic/raw/example.md#L1\n"
    )
    page = setup_temp_file("uncertain-claim", body)
    assert wl.validate_claim_sections(page, ("Content",)) == []
    for placeholder in ("结论待巩固。[^r1]", "暂无证据。", "TBD", "unknown", "[insert conclusion here]",
                        "1. 待补充。", "5. （待补充其他不足，比如人才培养的师范特色等）"):
        page.write_text(body.replace("## Sources", placeholder + "\n## Sources"), encoding="utf-8")
        assert wl.validate_claim_sections(page, ("Content",)) == ["Content 含明确占位陈述"]


# ============ build_parser ============

def test_hybrid_wrapper_forwards_explicit_history_flag():
    calls = []
    original = module.qa.hybrid_recall
    module.qa.hybrid_recall = lambda *args, **kwargs: (calls.append((args, kwargs)) or ('{"candidates": []}', 0))
    try:
        args = module.build_parser().parse_args(["hybrid-recall", "old", "--include-deprecated"])
        result = capture_call(module.cmd_hybrid_recall, args)
    finally:
        module.qa.hybrid_recall = original
    assert result["ok"] is True
    assert calls[0][1]["include_deprecated"] is True


def test_lookup_and_abbr_forward_history_and_keep_navigation_role():
    calls = []
    original = module.query_graph_json
    module.query_graph_json = lambda *args, **kwargs: (calls.append(args) or {"nodes": [
        {"path": "academic/wiki/papers/old", "material_role": "historical_navigation", "default_page_candidate": False}]})
    try:
        for command, handler in (("lookup", module.cmd_lookup), ("abbr", module.cmd_abbr)):
            args = module.build_parser().parse_args([command, "old", "--include-deprecated"])
            result = capture_call(handler, args)
            assert result["ok"] is True
            hits = result["result"] if command == "lookup" else result["result"]["matches"]
            assert hits[0]["default_page_candidate"] is False
            assert calls[-1][2] == ["--include-deprecated"]
            assert module.build_parser().parse_args([command, "old"]).include_deprecated is False
    finally:
        module.query_graph_json = original


def test_parser_has_all_subcommands():
    """横向能力全部注册。"""
    ap = module.build_parser()
    assert ap.parse_args(["hybrid-recall", "old"]).include_deprecated is False
    assert ap.parse_args(["hybrid-recall", "old", "--include-deprecated"]).include_deprecated is True
    subactions = {a.option_strings[0].lstrip("-") if a.option_strings else a.dest
                  for a in ap._subparsers._actions
                  if hasattr(a, "choices") and a.choices}
    # 子命令名在 choices
    for cmd in ("lookup", "neighbors", "relations", "hub-of", "read-section",
                "read-raw", "recall", "remember", "workspace", "abbr", "frontier",
                "ingest", "task", "cv", "code-library", "code-run"):
        assert cmd in _subcommand_names(ap), f"缺子命令 {cmd}"


def test_task_inspect_reports_missing_outputs_without_running_action():
    state = {"status": "prepared", "transaction_id": "txn", "agent_task": {
        "schema": "agent-task-v1", "status": "prepared", "kind": "demo",
        "transaction_id": "txn", "inputs": [], "outputs": [],
        "protocol": {"name": "demo-v1"}, "issues": [],
        "commands": {"resume": "python3 .scripts/demo.py --resume txn"},
        "context": {},
    }}
    original_load = module.inbox_state.load
    original_view = module.agent_task.control_view
    module.inbox_state.load = lambda _txn: state
    module.agent_task.control_view = lambda _state, _repo: {
        "workflow_status": "awaiting_agent", "internal_status": "prepared",
        "next_action": "write_outputs", "missing_outputs": ["temp/demo/result.json"],
        "task": state["agent_task"],
    }
    try:
        args = type("A", (), {
            "transaction_id": "txn", "task_action": "inspect", "task_command": "read",
        })()
        result = capture_call(module.cmd_task, args)
    finally:
        module.inbox_state.load = original_load
        module.agent_task.control_view = original_view
    assert result["ok"] is True
    assert result["result"]["next_action"] == "write_outputs"


def test_task_status_and_next_are_read_only_for_any_ingest_transaction():
    state = {"status": "preprocess", "transaction_id": "txn", "errors": []}
    original_load = module.inbox_state.load
    module.inbox_state.load = lambda _txn: state
    try:
        status_args = type("A", (), {
            "transaction_id": "txn", "task_action": "status", "task_command": "read",
        })()
        status = capture_call(module.cmd_task, status_args)
        next_args = type("A", (), {
            "transaction_id": "txn", "task_action": "next", "task_command": "read",
        })()
        next_result = capture_call(module.cmd_task, next_args)
    finally:
        module.inbox_state.load = original_load
    assert status["result"]["schema"] == "ingest-operation-view-v1"
    assert status["result"]["internal_status"] == "preprocess"
    assert next_result["result"] == {
        "schema": "ingest-next-action-v1",
        "transaction_id": "txn",
        "workflow_status": "awaiting_agent",
        "internal_status": "preprocess",
        "next_action": "resume",
        "allowed_actions": [],
        "artifact_refs": {},
    }
    assert state == {"status": "preprocess", "transaction_id": "txn", "errors": []}


def test_task_verify_reports_pass_incomplete_and_mismatch():
    original_load = module.inbox_state.load
    original_verify = module.inbox_state.verify_receipt
    try:
        module.inbox_state.load = lambda _txn: {
            "status": "completed", "transaction_id": "txn", "errors": [],
        }
        for receipt_status, expected_outer, expected_ok in (
            ("PASS", "ok", True),
            ("INCOMPLETE", "empty", False),
            ("FAILED", "error", False),
        ):
            module.inbox_state.verify_receipt = lambda *_args, value=receipt_status: {
                "schema": "verification-receipt-v1", "status": value,
            }
            args = type("A", (), {
                "transaction_id": "txn", "task_action": "verify", "task_command": "read",
            })()
            result = capture_call(module.cmd_task, args)
            assert result["status"] == expected_outer
            assert result["ok"] is expected_ok
    finally:
        module.inbox_state.load = original_load
        module.inbox_state.verify_receipt = original_verify


def test_task_advance_checks_before_commit():
    state = {"status": "prepared", "transaction_id": "txn", "agent_task": {
        "schema": "agent-task-v1", "status": "prepared", "kind": "demo",
        "transaction_id": "txn", "inputs": [], "outputs": [],
        "protocol": {"name": "demo-v1"}, "issues": [],
        "commands": {"check": "check", "commit": "commit"}, "context": {},
    }}
    calls = []
    original_load = module.inbox_state.load
    original_view = module.agent_task.control_view
    original_run = module._run_task_action
    module.inbox_state.load = lambda _txn: state
    module.agent_task.control_view = lambda _state, _repo: {
        "workflow_status": "awaiting_agent", "internal_status": "prepared",
        "next_action": "advance", "missing_outputs": [], "task": state["agent_task"],
    }
    module._run_task_action = lambda _state, action: (
        calls.append(action) or {
            "action": action, "returncode": 0, "command": [action],
            "environment_overrides": [], "error": "",
            "result": ({"status": "ready_to_commit", "workflow_status": "ready_to_commit"}
                       if action == "check" else {"status": "completed"}),
        }
    )
    try:
        args = type("A", (), {
            "transaction_id": "txn", "task_action": "advance", "task_command": "read",
        })()
        result = capture_call(module.cmd_task, args)
    finally:
        module.inbox_state.load = original_load
        module.agent_task.control_view = original_view
        module._run_task_action = original_run
    assert result["ok"] is True
    assert calls == ["check", "commit"]
    assert [item["action"] for item in result["result"]["executions"]] == calls


def test_task_advance_stops_after_rejected_check():
    state = {"status": "prepared", "transaction_id": "txn", "agent_task": {
        "schema": "agent-task-v1", "status": "prepared", "kind": "demo",
        "transaction_id": "txn", "inputs": [], "outputs": [],
        "protocol": {"name": "demo-v1"}, "issues": [],
        "commands": {"check": "check", "commit": "commit"}, "context": {},
    }}
    calls = []
    original_load = module.inbox_state.load
    original_view = module.agent_task.control_view
    original_run = module._run_task_action
    module.inbox_state.load = lambda _txn: state
    module.agent_task.control_view = lambda _state, _repo: {
        "workflow_status": "awaiting_agent", "internal_status": "prepared",
        "next_action": "advance", "missing_outputs": [], "task": state["agent_task"],
    }
    module._run_task_action = lambda _state, action: (
        calls.append(action) or {
            "action": action, "returncode": 0, "command": [action],
            "environment_overrides": [], "error": "",
            "result": {"status": "validation_error", "errors": ["bad output"]},
        }
    )
    try:
        args = type("A", (), {
            "transaction_id": "txn", "task_action": "advance", "task_command": "read",
        })()
        result = capture_call(module.cmd_task, args)
    finally:
        module.inbox_state.load = original_load
        module.agent_task.control_view = original_view
        module._run_task_action = original_run
    assert calls == ["check"]
    assert result["result"]["next_action"] == "repair_outputs"


def test_task_advance_requires_declared_outputs_before_running_action():
    state = {"status": "prepared", "transaction_id": "txn", "agent_task": {
        "schema": "agent-task-v1", "status": "prepared", "kind": "demo",
        "transaction_id": "txn", "inputs": [], "outputs": [],
        "protocol": {"name": "demo-v1"}, "issues": [],
        "commands": {"resume": "resume"}, "context": {},
    }}
    calls = []
    original_load = module.inbox_state.load
    original_view = module.agent_task.control_view
    original_run = module._run_task_action
    module.inbox_state.load = lambda _txn: state
    module.agent_task.control_view = lambda _state, _repo: {
        "workflow_status": "awaiting_agent", "internal_status": "prepared",
        "next_action": "write_outputs", "missing_outputs": ["temp/demo/result.json"],
        "task": state["agent_task"],
    }
    module._run_task_action = lambda _state, action: calls.append(action)
    try:
        args = type("A", (), {
            "transaction_id": "txn", "task_action": "advance", "task_command": "read",
        })()
        result = capture_call(module.cmd_task, args)
    finally:
        module.inbox_state.load = original_load
        module.agent_task.control_view = original_view
        module._run_task_action = original_run
    assert result["ok"] is False
    assert result["status"] == "empty"
    assert calls == []


def test_cv_wrapper_preserves_json_and_failure_status():
    calls = []
    original = module.run_script
    module.run_script = lambda command, **_kwargs: (
        calls.append(command) or (1, json.dumps({
            "schema": "cv-function-result-v1", "kind": "validate",
            "status": "blocked", "error": "formal CV validation failed",
        }), "")
    )
    try:
        args = type("Args", (), {"cv_args": ["validate", "academic-full-en"]})()
        result = capture_call(module.cmd_cv, args)
    finally:
        module.run_script = original
    assert calls[0][1].endswith(".scripts/cv.py")
    assert result["ok"] is False
    assert result["status"] == "error"
    assert result["result"]["output"]["status"] == "blocked"


def test_code_run_wrapper_preserves_failed_validation_and_local_evidence_role():
    calls = []
    original = module.run_script
    module.run_script = lambda command, **_kwargs: (
        calls.append(command) or (1, json.dumps({
            "schema": "scientific-run-result-v1", "ok": False, "status": "failed",
            "validation": {"passed": False}, "scientific_status": "local_check_not_paper_reproduction",
            "error": "", "sources": ["not-a-raw-source"],
        }), "")
    )
    try:
        args = module.build_parser().parse_args([
            "code-run", "tt-gradient-check", "--project", "test-project", "--seed", "41",
        ])
        result = capture_call(module.cmd_code_run, args)
    finally:
        module.run_script = original
    assert calls[0][1].endswith(".scripts/code_run.py")
    assert calls[0][2:] == args.run_args
    assert result["ok"] is False and result["status"] == "error"
    assert result["sources"] == []
    assert result["result"]["status"] == "failed"
    assert result["result"]["validation"]["passed"] is False


def test_ingest_wrapper_routes_external_file_and_resume_through_inbox():
    calls = []
    original = module.run_script
    module.run_script = lambda command, **_kwargs: (
        calls.append(command) or (0, json.dumps({"status": "prepared",
                                                "transaction_id": "txn"}), "")
    )
    try:
        args = type("A", (), {
            "file": "/tmp/external.png", "resume": "", "name": "2026-09-11-截图.png",
            "subproject": "admin", "document_type": "", "ocr_result": "",
            "allow_remote_ocr": False,
        })()
        result = capture_call(module.cmd_ingest, args)
        assert result["ok"] is True
        assert "--import-file" in calls[-1]
        assert "--import-name" in calls[-1]
        pdf = module.build_parser().parse_args(["ingest", "/tmp/example.pdf", "--subproject", "admin", "--as-document"])
        capture_call(module.cmd_ingest, pdf)
        assert "--as-document" in calls[-1] and "--document-type" not in calls[-1]
        resume_args = type("A", (), {
            "file": None, "resume": "20260911-120000-image", "name": "",
            "subproject": "academic", "document_type": "", "ocr_result": "",
            "allow_remote_ocr": False,
        })()
        capture_call(module.cmd_ingest, resume_args)
        assert calls[-1][-2:] == ["--resume", "20260911-120000-image"]
    finally:
        module.run_script = original


def _subcommand_names(ap):
    for a in ap._actions:
        if hasattr(a, "choices") and a.choices:
            return set(a.choices)
    return set()


def test_parser_defaults():
    """neighbors depth 默认 2，relations predicate 默认空。"""
    ap = module.build_parser()
    ns = ap.parse_args(["neighbors", "somepage"])
    assert ns.depth == 2
    ns = ap.parse_args(["relations", "p"])
    assert ns.predicate == ""
    ns = ap.parse_args(["read-section", "academic/wiki/demo.md#method"])
    assert ns.section == ""
    ns = ap.parse_args(["workspace", "recall", "role/nested"])
    assert ns.workspace_args == ["recall", "role/nested"]


def test_neighbors_budget_forwarding():
    from unittest.mock import patch
    args = module.build_parser().parse_args([
        "neighbors", "somepage", "--max-nodes", "15", "--max-edges", "20",
        "--max-scanned-rows", "60", "--top-k", "4",
    ])
    with patch.object(module, "query_graph_json", return_value={"nodes": [], "edges": [], "truncated": True}) as query:
        result = capture_call(module.cmd_neighbors, args)
    assert result["data"]["truncated"] is True
    assert query.call_args.args == ("neighbors", ["somepage"], [
        "--depth", "2", "--max-nodes", "15", "--max-edges", "20", "--max-scanned-rows", "60", "--top-k", "4",
    ])


# ============ Wiki section locator + Raw footnotes ============

def setup_locator_wiki() -> tuple[Path, Path]:
    raw = TEMP_TEST_DIR / "raw" / "document.md"
    wiki = TEMP_TEST_DIR / "wiki" / "page.md"
    raw.parent.mkdir(parents=True, exist_ok=True)
    wiki.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("# Raw\n\n第一条事实。\n第二条事实。\n第三条事实。\n", encoding="utf-8")
    raw_rel = str(raw.relative_to(REPO))
    wiki.write_text(
        "# Demo\n\n"
        "## Retrieval Control\n\n"
        "系统按证据缺口继续检索。[^r1]\n\n"
        "### Stop rule\n\n证据充分时停止。[^r2]\n\n"
        "## Other\n\n不应进入上一节。\n\n"
        "## Sources\n\n"
        f"[^r1]: {raw_rel}#L3\n"
        f"[^r2]: {raw_rel}#L4\n",
        encoding="utf-8",
    )
    return raw, wiki


def test_wiki_locator_reads_one_section_and_raw_citations():
    _raw, wiki = setup_locator_wiki()
    try:
        rel = str(wiki.relative_to(REPO))
        d = capture_call(module.cmd_read_section,
                         type("A", (), {
                             "page": f"{rel}#retrieval-control",
                             "section": "",
                             "with_context": False,
                             "profile": "fact",
                             "topk": 8,
                         })())
        assert d["ok"] is True
        assert d["result"]["section"] == "retrieval-control"
        assert "\\" not in d["result"]["page"]
        assert "Stop rule" in d["result"]["text"]
        assert "不应进入上一节" not in d["result"]["text"]
        assert d["result"]["raw_citations"][0].endswith("#L3")
        assert d["sources"] == d["result"]["raw_citations"]
    finally:
        cleanup()


def test_wiki_locator_minimal_validation():
    _raw, wiki = setup_locator_wiki()
    try:
        assert module.wl.validate_wiki_page(wiki, require_citations=True) == []
        text = wiki.read_text(encoding="utf-8").replace(
            "## Other", "## Retrieval Control", 1).replace("[^r2]:", "[^missing]:", 1)
        wiki.write_text(text, encoding="utf-8")
        errors = module.wl.validate_wiki_page(wiki, require_citations=True)
        assert any("heading slug 重复" in error for error in errors)
        assert any("脚注未定义" in error for error in errors)
    finally:
        cleanup()


def test_inline_raw_citation_reuse_preserves_prose_and_protected_markup():
    address = "academic/raw/references/demo/paper.md#L11"
    longer = "academic/raw/references/demo/paper.md#L136"
    unknown = "academic/raw/references/demo/paper.md#L110"
    text = (
        f'---\nsources:\n  - "{address}"\n---\n'
        f"## 研究方向定位\n\n贝尔不等式的经典界 {address}。\n"
        f"\n## Content\n\n保留条件 {longer}，未知地址 {unknown}。\n"
        f"\n`{address}`\n[证据]({address})\n[[{address}]]\n"
        f"\n```text\n{address}\n~~~\n{address}\n```\n"
        f"\n## Sources\n\n[^r1]: {address}\n[^r2]: {longer}\n"
    )
    expected = text.replace(f"经典界 {address}。", "经典界 [^r1]。")
    expected = expected.replace(f"保留条件 {longer}，", "保留条件 [^r2]，")
    assert module.wl.normalize_raw_footnotes(text) == text
    normalized = module.wl.normalize_raw_footnotes(text, reuse_inline=True)
    assert normalized == expected
    assert module.wl.normalize_raw_footnotes(normalized, reuse_inline=True) == expected
    sections, definitions = module.wl.parse_wiki_text(normalized)
    assert sections[0].raw_citations == (address,)
    assert definitions == {"r1": address, "r2": longer}
    duplicate = text + f"[^r1]: {unknown}\n"
    assert module.wl.normalize_raw_footnotes(duplicate, reuse_inline=True) == duplicate
    promoted = module.wl.normalize_raw_footnotes(
        text, reuse_inline=True, supplied_locators=(unknown,),
    )
    assert f"未知地址 [^r3]" in promoted
    assert f"[^r3]: {unknown}" in promoted
    assert module.wl.normalize_raw_footnotes(
        promoted, reuse_inline=True, supplied_locators=(unknown,),
    ) == promoted
    assert module.wl.normalize_raw_footnotes(
        duplicate, reuse_inline=True, supplied_locators=(unknown,),
    ) == duplicate
    unprovided = text.replace(f"[^r2]: {longer}\n", "")
    converted = module.wl.normalize_raw_footnotes(
        unprovided, reuse_inline=True, supplied_locators=(unknown,),
    )
    assert f"保留条件 {longer}" in converted
    missing_sources = f"## Content\n\n引用 {unknown}。\n"
    assert module.wl.normalize_raw_footnotes(
        missing_sources, reuse_inline=True, supplied_locators=(unknown,),
    ) == missing_sources
    duplicate_sources = text + "\n## Sources\n"
    assert "[^r3]:" not in module.wl.normalize_raw_footnotes(
        duplicate_sources, reuse_inline=True, supplied_locators=(unknown,),
    )
    reserved = f"## Content\n\n未定义 [^r1]，精确地址 {unknown}。\n\n## Sources\n"
    assigned = module.wl.normalize_raw_footnotes(
        reserved, reuse_inline=True, supplied_locators=(unknown,),
    )
    assert f"[^r2]: {unknown}" in assigned
    assert "未定义 [^r1]" in assigned
    with_code = reserved + "\n```text\n## Sample\n```\n\n## Tail\nTail prose.\n"
    assigned_code = module.wl.normalize_raw_footnotes(
        with_code, reuse_inline=True, supplied_locators=(unknown,),
    )
    assert assigned_code.index(f"[^r2]: {unknown}") > assigned_code.index("## Sample")
    assert assigned_code.index(f"[^r2]: {unknown}") < assigned_code.index("## Tail")


def test_single_bracket_raw_citations_reuse_only_exact_unprotected_addresses():
    address = "academic/raw/references/demo/paper.md#L11"
    supplied = "academic/raw/references/demo/paper.md#L12"
    unknown = "academic/raw/references/demo/paper.md#L111"
    text = (f"## Content\n有条件的结论[{address}]，同一来源 [{address}]。\n"
            f"新证据 [{supplied}]，未知 [{unknown}]，范围 [{address}-L13]。\n"
            f"## Sources\n[^r1]: {address}\n")
    expected = text.replace(f"[{address}]", "[^r1]")
    assert module.wl.normalize_raw_footnotes(text, reuse_inline=True) == expected
    normalized = module.wl.normalize_raw_footnotes(text, reuse_inline=True, supplied_locators=(supplied,))
    assert "新证据 [^r2]" in normalized and f"[^r2]: {supplied}" in normalized
    assert f"未知 [{unknown}]，范围 [{address}-L13]" in normalized
    assert module.wl.normalize_raw_footnotes(normalized, reuse_inline=True, supplied_locators=(supplied,)) == normalized
    protected = (f"`[{address}]`\n``[{address}]``\n"
                 f"[label]({address})\n[{address}](target)\n[{address}][label]\n"
                 f"[{address}][]\n[other label][{address}]\n![{address}]\n\\[{address}]\n[[{address}]]\n"
                 f"    [{address}]\n\t[{address}]\n"
                 f"<!-- [{address}] -->\n<!--\n[{address}]\n-->\n"
                 f"~~~~markdown\n[{address}]\n~~~~\n"
                 f"[label]: {address}\n")
    body = f"## Content\n{protected}\n## Sources\n[^r1]: {address}\n"
    assert module.wl.normalize_raw_footnotes(body, reuse_inline=True) == body
    # Case-insensitive shortcut link labels retain their reference definition.
    reference = f"## Content\n[{address}]\n[{address.upper()}]: /reference\n## Sources\n[^r1]: {address}\n"
    assert module.wl.normalize_raw_footnotes(reference, reuse_inline=True) == reference
    duplicate = text + f"[^r1]: {unknown}\n"
    assert module.wl.normalize_raw_footnotes(duplicate, reuse_inline=True) == duplicate


def test_angle_raw_citations_preserve_evidence_and_protected_markup():
    address = "academic/raw/references/demo/paper.md#L7"
    supplied = "academic/raw/references/demo/paper.md#L19"
    unknown = "academic/raw/references/demo/paper.md#L70"
    text = (f"---\ntitle: '<{address}>'\n---\n"
            f"## 研究方向定位\n结论。<{address}> 新证据<{supplied}>\n"
            f"## Content\n未知<{unknown}>，未提供范围<{address}-L9>。\n"
            f"## Sources\n[^r1]: {address}\n")
    expected = text.replace(f"结论。<{address}>", "结论。[^r1]")
    assert module.wl.normalize_raw_footnotes(text) == text
    assert module.wl.normalize_raw_footnotes(text, reuse_inline=True) == expected
    normalized = module.wl.normalize_raw_footnotes(text, reuse_inline=True, supplied_locators=(supplied,))
    sections, definitions = module.wl.parse_wiki_text(normalized)
    assert sections[0].raw_citations == (address, supplied)
    assert definitions == {"r1": address, "r2": supplied}
    assert f"未知<{unknown}>，未提供范围<{address}-L9>。" in normalized
    assert module.wl.normalize_raw_footnotes(normalized, reuse_inline=True, supplied_locators=(supplied,)) == normalized
    protected = (f"`<{address}>`\n[link](<{address}>)\n[<{address}>](target)\n"
                 f"[[<{address}>]]\n<<{address}>>\n\\<{address}>\n!<{address}>\n"
                 f'<a title="<{address}>">label</a>\n'
                 f"    <{address}>\n\t<{address}>\n"
                 f"<!-- <{address}> -->\n<!--\n<{address}>\n-->\n"
                 f"~~~text\n<{address}>\n~~~\n"
                 f"[link]: <{address}>\n")
    body = f"## Content\n{protected}\n## Sources\n[^r1]: {address}\n"
    assert module.wl.normalize_raw_footnotes(body, reuse_inline=True) == body
    for invalid in (text + f"[^r1]: {unknown}\n",
                    text.replace("## Sources\n", "## Other\n").replace(f"[^r1]: {address}\n", "")):
        assert module.wl.normalize_raw_footnotes(invalid, reuse_inline=True, supplied_locators=(supplied,)) == invalid


def test_raw_footnote_wrappers_preserve_evidence_and_query_locators():
    raw, wiki = setup_locator_wiki()
    try:
        original = wiki.read_text(encoding="utf-8")
        address = str(raw.relative_to(REPO)) + "#L3"
        for wrapped in (f"[[{address}]]", f"`{address}`", f"<{address}>"):
            text = original.replace(address, wrapped)
            wiki.write_text(text, encoding="utf-8")
            assert module.wl.validate_wiki_page(wiki, require_citations=True) == []
            section = module.wl.get_wiki_section(wiki, "retrieval-control")
            assert section.raw_citations[0] == address
            assert module.wl.normalize_raw_footnotes(text) == original
        assert module.wl.normalize_raw_footnotes(original) == original
        for invalid in (
            f"[[{address}|label]]", f"`[[{address}]]`", f"[[{address}]] trailing",
            f"[[{address.replace('#L3', '#L99')}]]",
            f"`{address.replace('document.md', 'missing.md')}`",
        ):
            wiki.write_text(original.replace(address, invalid), encoding="utf-8")
            assert module.wl.validate_wiki_page(wiki, require_citations=True), invalid
        wiki.write_text(original + f"[^r1]: `{'missing/raw/file.md#L1'}`\n", encoding="utf-8")
        assert any("脚注定义重复" in error for error in module.wl.validate_wiki_page(wiki))
    finally:
        cleanup()


def test_wiki_locator_rejects_raw_handle_and_truncated_footnote():
    _raw, wiki = setup_locator_wiki()
    try:
        text = wiki.read_text(encoding="utf-8").replace(
            "系统按证据缺口继续检索。[^r1]",
            "系统按证据缺口继续检索。[^r1]6> <RAW#L4>",
        )
        wiki.write_text(text, encoding="utf-8")
        errors = module.wl.validate_wiki_page(wiki, require_citations=True)
        assert any("残缺 RAW 脚注引用" in error for error in errors)
        assert any("残留未编译 RAW handle" in error for error in errors)
    finally:
        cleanup()


def test_wiki_graph_source_points_to_cited_section():
    _raw, wiki = setup_locator_wiki()
    try:
        source, evidence = module.wl.graph_wiki_source(wiki, "证据缺口")
        assert source.endswith("/wiki/page#retrieval-control")
        assert "\\" not in source
        assert evidence and evidence[0].endswith("#L3")
    finally:
        cleanup()


def test_wiki_graph_source_ranks_nonidentical_chinese_proposition_by_bigrams():
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    wiki = TEMP_TEST_DIR / "cjk-ranking-page.md"
    try:
        wiki.write_text(
            """## 零空间与非热本征态
零空间提供非热本征态。[^r1]

## 面积律标度与强热化假设的破缺
最不纠缠零模式在宽参数区域服从面积律，并据此提出局域哈密顿量打破强热化假设的猜想。[^r2]

## Sources
[^r1]: academic/raw/references/demo/paper.md#L1
[^r2]: academic/raw/references/demo/paper.md#L2
""",
            encoding="utf-8",
        )
        source, evidence = module.wl.graph_wiki_source(
            wiki, "具有零空间的局域哈密顿量拥有面积律纠缠标度的零模式并打破强热化假设",
        )
        assert source.endswith("#面积律标度与强热化假设的破缺")
        assert evidence == ["academic/raw/references/demo/paper.md#L2"]
    finally:
        cleanup()


def test_abbr_envelope():
    """abbr 复用图 search，并在无命中时返回 empty envelope。"""
    orig = module.subprocess.run
    module.subprocess.run = lambda *a, **kw: FakeCompleted(
        json.dumps({"keyword": "XYZ", "count": 0, "nodes": []}))
    try:
        d = capture_call(module.cmd_abbr, type("A", (), {"term": "XYZ"})())
        assert d["ok"] is False
        assert d["status"] == "empty"
        assert d["result"]["matches"] == []
    finally:
        module.subprocess.run = orig


def test_frontier_wrapper_json_envelope():
    """frontier ask 复用 frontier.py 并保留 Raw evidence sources。"""
    orig = module.subprocess.run
    module.subprocess.run = lambda *a, **kw: FakeCompleted(json.dumps({
        "status": "captured", "question_id": "Q-test",
        "raw_evidence": ["academic/raw/references/demo/paper.md#L7"],
    }))
    try:
        args = type("A", (), {
            "frontier_cmd": "ask", "question": "问题", "topk": 6, "no_ai": True,
        })()
        d = capture_call(module.cmd_frontier, args)
        assert d["ok"] is True
        assert d["result"]["question_id"] == "Q-test"
        assert d["sources"] == ["academic/raw/references/demo/paper.md#L7"]
    finally:
        module.subprocess.run = orig


def test_frontier_answer_wrapper():
    orig = module.subprocess.run
    module.subprocess.run = lambda *a, **kw: FakeCompleted(json.dumps({
        "id": "Q-test", "status": "completed", "kb_state": "partial",
    }))
    try:
        args = type("A", (), {
            "frontier_cmd": "answer", "record_id": "Q-test", "no_ai": False,
        })()
        d = capture_call(module.cmd_frontier, args)
        assert d["ok"] is True
        assert d["result"]["kb_state"] == "partial"
    finally:
        module.subprocess.run = orig


# ============ query_graph_json error 检测（修复项） ============

class FakeCompleted:
    def __init__(self, stdout, stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_query_graph_json_detects_error_dict():
    """query_graph 返回 {"error":...} 但 rc=0 时，wg 识别为 _error（修复项）。"""
    orig = module.subprocess.run
    module.subprocess.run = lambda *a, **kw: FakeCompleted(json.dumps({"error": "节点不存在: foo"}))
    try:
        res = module.query_graph_json("neighbors", ["foo"])
        assert "_error" in res, "应检测 error dict"
        assert "节点不存在" in res["_error"]
    finally:
        module.subprocess.run = orig


def test_query_graph_json_normal_dict():
    """正常 JSON 无 error key → 原样返回。"""
    orig = module.subprocess.run
    module.subprocess.run = lambda *a, **kw: FakeCompleted(json.dumps({"nodes": [{"path": "x"}]}))
    try:
        res = module.query_graph_json("search", ["x"])
        assert "_error" not in res
        assert res["nodes"] == [{"path": "x"}]
    finally:
        module.subprocess.run = orig


# ============ read-raw locator 逻辑 ============

def test_read_raw_present_section():
    """locator 指向存在的 section → 返回该 section 正文。"""
    content = "# Title\n\n## Navigation\n\n这是导航内容。\n\n## Content\n\n正文。\n"
    p = setup_temp_file("present_test", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#Navigation"})())
        assert d["ok"] is True
        assert d["status"] == "ok"
        assert "导航内容" in d["result"]["text"]
        assert "正文。" not in d["result"]["text"]
    finally:
        cleanup()


def test_read_raw_missing_section():
    """locator 指向不存在的 section → status=empty, ok=False（修复项）。"""
    content = "## Navigation\n\n导航。\n"
    p = setup_temp_file("missing_test", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#不存在段"})())
        assert d["ok"] is False
        assert d["status"] == "empty"
        assert d["result"]["locator_status"] == "missing"
    finally:
        cleanup()


def test_read_raw_full_doc():
    """locator=全篇 仅是文件级 provenance，不得把全文交给 LLM。"""
    content = "# Full Doc\n\n全文内容在这里。\n"
    p = setup_temp_file("full_test", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#全篇"})())
        assert d["ok"] is False
        assert d["status"] == "error"
        assert "不向 LLM 返回全文" in d["error"]
    finally:
        cleanup()


def test_read_raw_authors_is_precise_header_block():
    """#authors 只返回标题后的作者块，不静默预览 Abstract/正文。"""
    content = "# Paper\n\nAlice, Bob\nUniversity\n\n## Abstract\n\nSECRET ABSTRACT\n"
    p = setup_temp_file("authors_test", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#authors"})())
        assert d["ok"] is True
        assert "Alice, Bob" in d["result"]["text"]
        assert "SECRET ABSTRACT" not in d["result"]["text"]
    finally:
        cleanup()


def test_read_raw_participants_is_precise_line():
    """#participants 无标题时只返回参会人结构行。"""
    content = "会议主题：测试\n参会人员：张三、李四\n讨论：SECRET TIMELINE\n"
    p = setup_temp_file("participants_test", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#participants"})())
        assert d["ok"] is True
        assert d["result"]["text"] == "参会人员：张三、李四"
        assert "SECRET TIMELINE" not in d["result"]["text"]
    finally:
        cleanup()


def test_read_raw_line_range_exact():
    """Lx-Ly 只返回指定行，不回退全文。"""
    p = setup_temp_file("line_range_test", "alpha\nbeta\ngamma\ndelta\n")
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#L2-L3"})())
        assert d["ok"] is True
        assert d["result"]["text"] == "beta\ngamma"
    finally:
        cleanup()


def test_read_raw_line_range_out_of_bounds():
    """越界行号明确失败。"""
    p = setup_temp_file("line_range_missing", "one\ntwo\n")
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#L2-L3"})())
        assert d["ok"] is False
        assert d["result"]["locator_status"] == "missing"
    finally:
        cleanup()


def test_read_raw_explicit_fact_anchor_returns_only_bound_assertion():
    content = (
        "# 用户申明事实累积\n\n"
        "- [2026-09-01] **第一条事实。** {: #fact-first-20260901}\n\n"
        "- [2026-09-02] **第二条事实。**\n"
        "{: #fact-second-20260902}\n\n"
        "- [2026-09-03] **不得泄漏的相邻事实。** {: #fact-third-20260903}\n"
    )
    p = setup_temp_file("fact_anchor", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        first = capture_call(module.cmd_read_raw, type(
            "A", (), {"locator": f"{rel}#fact-first-20260901"},
        )())
        second = capture_call(module.cmd_read_raw, type(
            "A", (), {"locator": f"{rel}#fact-second-20260902"},
        )())
        assert first["ok"] is True
        assert first["result"]["text"] == "- [2026-09-01] **第一条事实。**"
        assert second["ok"] is True
        assert "第二条事实" in second["result"]["text"]
        assert "相邻事实" not in second["result"]["text"]
    finally:
        cleanup()


def test_read_raw_oversized_locator_requires_refinement():
    """命中片段过大时拒绝返回半截内容。"""
    content = "## Large\n\n" + ("x" * (module.RAW_PREVIEW_CHARS + 1)) + "\n"
    p = setup_temp_file("oversized_locator", content)
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#Large"})())
        assert d["ok"] is False
        assert d["status"] == "error"
        assert "请细化 locator" in d["error"]
        assert "x" * 100 not in d["error"]
    finally:
        cleanup()


def test_read_raw_pdf_page_native():
    """历史 PDF 没有 companion 时仍可回退原生页码 locator。"""
    import fitz
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    p = TEMP_TEST_DIR / "native_pages.pdf"
    document = fitz.open()
    document.new_page().insert_text((72, 72), "first page")
    document.new_page().insert_text((72, 72), "second page")
    document.save(str(p))
    document.close()
    try:
        rel = str(p.resolve().relative_to(REPO))
        d = capture_call(module.cmd_read_raw,
                         type("A", (), {"locator": f"{rel}#page-2"})())
        assert d["ok"] is True
        assert "second page" in d["result"]["text"]
        assert "first page" not in d["result"]["text"]
    finally:
        cleanup()


def test_read_raw_pdf_prefers_paginated_companion():
    """有 companion 的 PDF 从 Markdown 读取，但引用来源保持为 PDF。"""
    import fitz
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    original = TEMP_TEST_DIR / "managed_pages.pdf"
    companion = TEMP_TEST_DIR / "managed_pages.md"
    document = fitz.open()
    document.new_page().insert_text((72, 72), "native first")
    document.new_page().insert_text((72, 72), "native second")
    document.save(str(original))
    document.close()
    companion.write_text(
        "# Managed pages\n\n## Page 1\n\nprojected first\n\n## Page 2\n\nprojected second\n",
        encoding="utf-8",
    )
    record = module.sl.make_companion_record(
        original, companion, generator={"name": "test", "version": "1"},
        generated_at="2026-09-26T00:00:00+00:00", locator_scheme="page-heading",
        method="test-projection", limitations=["synthetic fixture"],
    )
    original.with_name(original.name + ".source.json").write_text(
        json.dumps({"schema": "document-source-context-v1", "companion": record}),
        encoding="utf-8",
    )
    try:
        original_rel = original.resolve().relative_to(REPO).as_posix()
        companion_rel = companion.resolve().relative_to(REPO).as_posix()
        result = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{original_rel}#page-2"})(),
        )
        assert result["ok"] is True
        assert result["result"]["text"] == "projected second"
        assert result["result"]["source_path"] == original_rel
        assert result["result"]["read_path"] == companion_rel
        assert result["result"]["companion_binding"]["status"] == "valid"
        assert result["sources"] == [original_rel]
        companion.write_text("tampered projection", encoding="utf-8")
        rejected = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{original_rel}#page-2"})(),
        )
        assert rejected["ok"] is False
        assert rejected["status"] == "error"
        assert rejected["result"]["companion_binding"]["reason"] == "companion_hash_mismatch"
        assert "text" not in rejected["result"]
    finally:
        cleanup()


def test_read_raw_binary_uses_companion_and_cites_original():
    """二进制原件可由同 stem companion 取证，但返回来源保持为原件。"""
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    original = TEMP_TEST_DIR / "managed_source.docx"
    companion = TEMP_TEST_DIR / "managed_source.md"
    original.write_bytes(b"synthetic docx fixture")
    companion.write_text("alpha\nbeta evidence\ngamma\n", encoding="utf-8")
    try:
        original_rel = original.resolve().relative_to(REPO).as_posix()
        companion_rel = companion.resolve().relative_to(REPO).as_posix()
        from_original = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{original_rel}#L2"})(),
        )
        assert from_original["ok"] is True
        assert from_original["result"]["text"] == "beta evidence"
        assert from_original["result"]["source_path"] == original_rel
        assert from_original["result"]["read_path"] == companion_rel
        assert from_original["sources"] == [original_rel]

        from_companion = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{companion_rel}#L2"})(),
        )
        assert from_companion["ok"] is True
        assert from_companion["result"]["source_path"] == original_rel
        assert from_companion["result"]["read_path"] == companion_rel
        assert from_companion["sources"] == [original_rel]
    finally:
        cleanup()


def test_read_raw_binary_without_companion_is_not_verified():
    """无原生文本且无 companion 时不得把 locator 提示冒充已读证据。"""
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    original = TEMP_TEST_DIR / "unreadable_source.docx"
    original.write_bytes(b"synthetic docx fixture")
    try:
        original_rel = original.resolve().relative_to(REPO).as_posix()
        result = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{original_rel}#L1"})(),
        )
        assert result["ok"] is False
        assert result["status"] == "empty"
        assert "text" not in result["result"]
    finally:
        cleanup()


def test_read_raw_text_image_uses_companion_without_decoding_image():
    """文字图片查询只读 companion locator；原图可保持为不可解码测试字节。"""
    TEMP_TEST_DIR.mkdir(parents=True, exist_ok=True)
    original = TEMP_TEST_DIR / "text_image.png"
    companion = TEMP_TEST_DIR / "text_image.md"
    original.write_bytes(b"not a decodable image: read_raw must not open it")
    companion.write_text("title\nform value: 42\nfooter\n", encoding="utf-8")
    try:
        original_rel = original.resolve().relative_to(REPO).as_posix()
        companion_rel = companion.resolve().relative_to(REPO).as_posix()
        result = capture_call(
            module.cmd_read_raw,
            type("A", (), {"locator": f"{original_rel}#L2"})(),
        )
        assert result["ok"] is True
        assert result["result"]["text"] == "form value: 42"
        assert result["result"]["source_path"] == original_rel
        assert result["result"]["read_path"] == companion_rel
        assert result["result"]["evidence_locator"] == f"{companion_rel}#L2"
        assert result["sources"] == [original_rel]
    finally:
        cleanup()


def test_read_raw_unresolvable_path():
    """路径不存在 → error。"""
    d = capture_call(module.cmd_read_raw,
                     type("A", (), {"locator": "nonexistent/path/xyz#全篇"})())
    assert d["ok"] is False
    assert d["status"] == "error"


# ============ main() 分发 ============

def test_core_entry_points_without_numeric_dependencies():
    """Fresh processes must not import optional numeric packages for Core work."""
    probe = r'''
import importlib.abc
import runpy
import sys
from unittest.mock import patch

class NoNumerics(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'numpy', 'scipy'}:
            raise ModuleNotFoundError('blocked optional dependency', name=fullname)

sys.meta_path.insert(0, NoNumerics())
sys.path.insert(0, '.scripts')
if len(sys.argv) > 1:
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name='__main__')
else:
    import embed_helper as eh
    import hub_semantics as hs
    import query_actions as qa
    with eh.offline():
        assert eh._OFFLINE.get()
    assert not eh._OFFLINE.get()
    with qa.query_scope('private'):
        assert eh._OFFLINE.get()
    with patch.object(eh.urllib.request, 'urlopen') as remote:
        for call in (
            lambda: eh.cosine_sim([1, 0], [[1, 0]]),
            lambda: eh.embed_batch(['synthetic']),
            lambda: eh.embed_cached_batch(['synthetic']),
            lambda: hs._embed(['synthetic']),
        ):
            try:
                call()
            except ModuleNotFoundError as exc:
                assert exc.name == 'numpy'
                assert 'uv sync --frozen --extra analysis' in str(exc)
            else:
                raise AssertionError('missing numeric dependency silently accepted')
        remote.assert_not_called()
    broken = ModuleNotFoundError('broken internal import', name='numpy.internal_test')
    with patch('builtins.__import__', side_effect=broken):
        try:
            eh.require_numpy()
        except ModuleNotFoundError as exc:
            assert exc is broken
        else:
            raise AssertionError('internal import error suppressed')
    assert 'numpy' not in sys.modules
'''
    for args in (
        (), ('.scripts/wg.py', '--help'), ('.scripts/frontier.py', '--help'),
        ('.scripts/workspace_state.py', '--help'), ('.scripts/oral_exam.py', 'help'),
    ):
        result = subprocess.run([sys.executable, '-c', probe, *args], cwd=REPO,
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr

def test_main_unknown_command_errors():
    """未知子命令 → argparse SystemExit(2)，不静默成功。"""
    try:
        module.main(["nope"])
        assert False, "未知子命令应 SystemExit"
    except SystemExit as e:
        assert e.code == 2, f"期望退出码 2，实际 {e.code}"


def main():
    test_wiki_claim_sections_reject_citation_only_and_placeholders()
    test_wiki_claim_sections_accept_substantive_cited_prose()
    test_wiki_claim_sections_distinguish_uncertainty_from_empty_placeholders()
    test_envelope_has_all_fields()
    test_envelope_error_status_implies_ok_false()
    test_envelope_explicit_ok_overrides_status()
    test_collect_sources_from_edges_normal()
    test_collect_sources_empty()
    test_collect_sources_skips_missing_source()
    test_parser_has_all_subcommands()
    test_hybrid_wrapper_forwards_explicit_history_flag()
    test_lookup_and_abbr_forward_history_and_keep_navigation_role()
    test_task_inspect_reports_missing_outputs_without_running_action()
    test_task_status_and_next_are_read_only_for_any_ingest_transaction()
    test_task_verify_reports_pass_incomplete_and_mismatch()
    test_task_advance_checks_before_commit()
    test_task_advance_stops_after_rejected_check()
    test_task_advance_requires_declared_outputs_before_running_action()
    test_cv_wrapper_preserves_json_and_failure_status()
    test_ingest_wrapper_routes_external_file_and_resume_through_inbox()
    test_parser_defaults()
    test_wiki_locator_reads_one_section_and_raw_citations()
    test_wiki_locator_minimal_validation()
    test_inline_raw_citation_reuse_preserves_prose_and_protected_markup()
    test_single_bracket_raw_citations_reuse_only_exact_unprotected_addresses()
    test_angle_raw_citations_preserve_evidence_and_protected_markup()
    test_raw_footnote_wrappers_preserve_evidence_and_query_locators()
    test_wiki_locator_rejects_raw_handle_and_truncated_footnote()
    test_wiki_graph_source_points_to_cited_section()
    test_wiki_graph_source_ranks_nonidentical_chinese_proposition_by_bigrams()
    test_abbr_envelope()
    test_frontier_wrapper_json_envelope()
    test_frontier_answer_wrapper()
    test_query_graph_json_detects_error_dict()
    test_query_graph_json_normal_dict()
    test_read_raw_present_section()
    test_read_raw_missing_section()
    test_read_raw_full_doc()
    test_read_raw_authors_is_precise_header_block()
    test_read_raw_participants_is_precise_line()
    test_read_raw_line_range_exact()
    test_read_raw_line_range_out_of_bounds()
    test_read_raw_explicit_fact_anchor_returns_only_bound_assertion()
    test_read_raw_oversized_locator_requires_refinement()
    test_read_raw_pdf_page_native()
    test_read_raw_pdf_prefers_paginated_companion()
    test_read_raw_binary_uses_companion_and_cites_original()
    test_read_raw_binary_without_companion_is_not_verified()
    test_read_raw_text_image_uses_companion_without_decoding_image()
    test_read_raw_unresolvable_path()
    test_core_entry_points_without_numeric_dependencies()
    test_main_unknown_command_errors()
    print("wg regression: PASS")


if __name__ == "__main__":
    main()
