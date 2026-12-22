#!/usr/bin/env python3
"""ingest_paper.py 纯代码函数回归测试。"""
import importlib.util
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("ingest_paper.py")
spec = importlib.util.spec_from_file_location("ingest_paper", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def test_paper_id_generation():
    md = "# Light cone tensor network and time evolution\n\nMiguel Frías-Pérez, Mari Carmen Bañuls\n\nPhys. Rev. B 106, 115117 (2022)\n"
    pid = module.generate_paper_id(md)
    assert pid == "frias-perez-2022-light-cone-tensor-network", f"got {pid}"


def test_paper_id_prefers_pdf_bibliographic_year_over_citation_year():
    md = "# FEVER: a Large-scale Dataset\n\nJames Thorne\n\nDagan et al. (2009) introduced NLI.\n"
    pid = module.generate_paper_id(md, year_hint="2018")
    assert pid == "thorne-2018-fever-large-scale-dataset", f"got {pid}"


def test_extract_title_from_md_strips_aps_volume_header_prefix():
    md = "# PHYSICAL REVIEW B 96, 195145 (2017) Machine learning topological states\n"
    assert module.extract_title_from_md(md) == "Machine learning topological states"


def test_extract_title_from_md_skips_aps_rapid_communication_header():
    md = (
        "# PHYSICAL REVIEW B 95, 041101(R) (2017)\n\n"
        "# Self-learning Monte Carlo method\n"
    )
    assert module.extract_title_from_md(md) == "Self-learning Monte Carlo method"


def test_extract_title_from_md_skips_generic_journal_section_headers():
    md = (
        "# PERSPECTIVES\n\n"
        "# New avenues for the large-scale harvesting of blue energy\n"
    )
    assert module.extract_title_from_md(md) == (
        "New avenues for the large-scale harvesting of blue energy"
    )


def test_chinese_paper_id_uses_stable_unicode_components():
    pid = module.generate_paper_id(
        "# CCCF专题导言初排版\n\n张鹏\n",
        year_hint="2023",
        title_hint="CCCF专题导言初排版",
        authors_hint=["张鹏"],
    )
    assert pid == "张鹏-2023-cccf专题导言初排版", f"got {pid}"
    assert pid != "paper-2023-paper"


def test_agent_wiki_handoff_resumes_from_declared_output():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "agent-wiki"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text("# Test Paper\n\n张鹏\n", encoding="utf-8")
        (extract_dir / "skeleton.md").write_text("---\ntitle: Test Paper\n---\n", encoding="utf-8")
        agent_output = extract_dir / "agent-wiki-slots.txt"
        agent_output.write_text(
            "<<<WIKI>>>\n---\ntitle: Test Paper\ntype: paper-summary\n"
            "sources:\n  - placeholder\nsource_type: paper\ndate: 2023\nstatus: final\n---\n"
            "## Navigation\n\n## Content\n\n正文。\n"
            "<<<SLOTS>>>\n三元组:\n本论文 | 核心方法 | 测试主题\n",
            encoding="utf-8",
        )
        state = {
            "transaction_id": "agent-wiki",
            "status": "agent_required",
            "pre_handoff_status": "write_wiki",
            "_awaiting_agent_wiki_slots": True,
            "agent_required": True,
            "agent_write_to": str(agent_output.relative_to(root)),
            "extract_dir": str(extract_dir.relative_to(root)),
            "paper_id": "张鹏-2023-test-paper",
            "raw_dir": "academic/raw/references/张鹏-2023-test-paper",
            "wiki_path": "academic/wiki/papers/张鹏-2023-test-paper",
            "bibliographic_meta": {},
            "wiki_retry": 0,
        }
        original_repo = module.REPO
        original_call = module.call_text
        try:
            module.REPO = root
            module.call_text = lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("resume must not call LLM"))
            assert module.resume_after_agent_generation(state)
            ok, msg = module.step_write_wiki(state)
        finally:
            module.REPO = original_repo
            module.call_text = original_call
        assert ok, msg
        assert "Test Paper" in state["wiki_content"]
        assert "测试主题" in state["slots_content"]
        assert "_awaiting_agent_wiki_slots" not in state
        assert not state["agent_required"]


def test_agent_required_result_includes_write_to():
    import contextlib
    import io
    state = {
        "status": "agent_required",
        "transaction_id": "agent-output-contract",
        "agent_prompt": "prompt",
        "agent_write_to": "temp/inbox-extract/t/agent-wiki-slots.txt",
    }
    output = io.StringIO()
    original_mode = module.ingest_mode
    try:
        module.ingest_mode = lambda: "agent"
        with contextlib.redirect_stdout(output):
            module.print_result(state)
    finally:
        module.ingest_mode = original_mode
    payload = __import__("json").loads(output.getvalue())
    assert payload["write_to"] == state["agent_write_to"]
    assert payload["execution_backend"] == "agent"
    assert payload["pipeline_plan"] == module.PIPELINE_PLAN_AGENT
    assert payload["message"] == "INGEST_BACKEND=agent，需要 agent 接管 3.3 wiki 撰写"


def test_api_required_result_reports_api_recovery_handoff():
    import contextlib
    import io
    state = {
        "status": "agent_required",
        "transaction_id": "api-output-contract",
        "agent_prompt": "repair semantic slots",
        "semantic_path": "temp/inbox-state/api-output-contract-semantic.txt",
    }
    output = io.StringIO()
    original_mode = module.ingest_mode
    try:
        module.ingest_mode = lambda: "api"
        with contextlib.redirect_stdout(output):
            module.print_result(state)
    finally:
        module.ingest_mode = original_mode
    payload = __import__("json").loads(output.getvalue())
    assert payload["execution_backend"] == "api"
    assert payload["write_to"] == state["semantic_path"]
    assert "等待宿主 Agent 复核或修正" in payload["message"]
    assert "耗尽" not in payload["message"]
    assert payload["pipeline_plan"][-1]["needs_agent"] is True
    assert payload["failure_disposition"]["owner"] == "host_agent"


def test_api_handoff_print_result_preserves_validation_diagnostics():
    import contextlib
    import io

    state = {
        "status": "agent_required", "transaction_id": "api-schema-diagnostic",
        "execution_backend": "api",
        "errors": ["selections.authors.proposed[0]: 缺少 evidence；多余 locator"],
        "next_action": "repair_api_workspace_then_resume", "retryable": False,
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "execution_backend": "api", "api_worker": {"status": "ok"},
        },
    }
    output = io.StringIO()
    with patch.object(module, "ingest_mode", return_value="api"), contextlib.redirect_stdout(output):
        module.print_result(state)
    payload = json.loads(output.getvalue())
    assert payload["errors"] == state["errors"]
    assert payload["next_action"].endswith("--agent-workspace api-schema-diagnostic")
    assert payload["next_actions"]["check"].endswith("--agent-check api-schema-diagnostic")
    assert payload["retryable"] is False
    assert payload["workflow_status"] == "awaiting_agent"
    assert payload["committed"] is False
    assert "耗尽" not in payload["message"]


def test_completed_result_reports_combined_workspace_worker():
    import contextlib
    import io
    state = {
        "status": "completed",
        "transaction_id": "api-completed",
        "agent_workspace": {
            "execution_backend": "api",
            "api_worker": {
                "operation": module.API_WORKSPACE_OPERATION,
                "api_called": True,
                "status": "ok",
            },
        },
        "bibliographic_review": {"worker": {
            "api_called": False, "skip_reason": "single_api_workspace",
        }},
        "quality_warnings": [],
    }
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        module.print_result(state)
    payload = json.loads(output.getvalue())
    assert payload["execution_backend"] == "api"
    assert payload["bibliographic_worker"]["api_called"] is False
    assert payload["workspace_worker"]["api_called"] is True
    assert payload["workspace_worker"]["operation"] == module.API_WORKSPACE_OPERATION


def test_agent_workspace_parser_requires_and_separates_all_artifacts():
    decision = {
        "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
        "doc_type": "paper",
        "review_status": "clean",
        "selections": {},
    }
    text = (
        f"{module.BIBLIOGRAPHIC_DELIMITER}\n{json.dumps(decision)}\n"
        f"{module.WIKI_DELIMITER}\n---\ntitle: Test\n---\n## Navigation\n"
        f"{module.SLOTS_DELIMITER}\n三元组:\n本论文 | 核心方法 | 测试\n"
    )
    parsed, wiki, slots = module._parse_agent_workspace(text)
    assert parsed == decision
    assert "title: Test" in wiki
    assert "本论文 | 核心方法 | 测试" in slots


def test_agent_workspace_parser_rejects_missing_bibliography_segment():
    try:
        module._parse_agent_workspace(
            f"{module.WIKI_DELIMITER}\nwiki\n{module.SLOTS_DELIMITER}\nslots"
        )
    except ValueError as exc:
        assert "必须同时包含" in str(exc)
    else:
        raise AssertionError("missing bibliography segment must be rejected")


def test_agent_workspace_hash_gate_detects_changed_output():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        output = extract_dir / "agent-workspace.txt"
        paper.write_text("paper", encoding="utf-8")
        output.write_text("first", encoding="utf-8")
        state = {
            "extract_dir": str(extract_dir.relative_to(root)),
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "paper_md_sha256": module._file_sha256(paper),
                "output_path": str(output.relative_to(root)),
                "output_sha256": module._file_sha256(output),
            },
        }
        original_repo = module.REPO
        try:
            module.REPO = root
            assert module.agent_workspace_hash_errors(state) == []
            output.write_text("changed", encoding="utf-8")
            errors = module.agent_workspace_hash_errors(state)
        finally:
            module.REPO = original_repo
    assert errors == ["agent-workspace.txt 在 Agent 校验后发生变化或缺少已验证哈希"]


def test_reopen_agent_workspace_reuses_original_output_and_review_gate():
    state = {
        "transaction_id": "txn",
        "status": "write_wiki", "agent_required": False,
        "extract_dir": "temp/inbox-extract/txn",
        "wiki_content": "draft", "slots_content": "slots",
        "bibliographic_review": {"status": "ok", "catalog": {}},
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "status": "submitted",
            "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
            "prompt": "original prompt",
            "output_sha256": "old",
            "validated_hashes": {"wiki.md": "old"},
        },
    }
    module.reopen_agent_workspace(state, "Wiki", ["missing citation"])
    assert state["status"] == "prepared"
    assert state["agent_workspace"]["status"] == "awaiting_output"
    assert state["agent_workspace"]["repair_scope"] == "wiki"
    assert state["bibliographic_review"]["status"] == "ok"
    assert state["agent_task"]["outputs"][0]["path"].endswith("agent-workspace.txt")
    assert state["agent_task"]["issues"] == [{
        "stage": "Wiki", "scope": "wiki", "error": "missing citation",
        "action": "edit_workspace_wiki_section",
    }]
    assert "output_sha256" not in state["agent_workspace"]
    assert state["wiki_content"] == ""
    assert state["slots_content"] == ""


def _assert_workspace_bibliography_resume(initial_status, review_status, decision_status="clean"):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text("# Test Paper\n\nAlice Example\n\n2026\n", encoding="utf-8")
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        (extract_dir / "source.yaml").write_text(
            "external_path: inbox/test-paper.pdf\n", encoding="utf-8",
        )
        manifest_state = {"source": "inbox/test-paper.pdf"}
        initial_bundle = module._write_paper_artifact_manifest(manifest_state, extract_dir)
        candidates = {
            "title": ["Test Paper"], "authors": ["Alice Example"], "year": ["2026"],
            "venue": ["npj Quantum Information"], "doi": [], "arxiv_id": [],
        }
        catalog = {
            "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
            "fields": {
                "title": [{"id": "title-01", "value": "Test Paper", "evidence": "paper.md#L1"}],
                "authors": [{"id": "author-01", "value": "Alice Example", "evidence": "paper.md#L3"}],
                "year": [{"id": "year-01", "value": "2026", "evidence": "paper.md#L5"}],
                "venue": [{"id": "venue-01", "value": "npj Quantum Information", "evidence": "pdf_metadata.subject"}],
                "doi": [], "arxiv_id": [],
            },
        }
        decision = {
            "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
            "doc_type": "paper", "review_status": decision_status,
            "selections": {
                "title": {"candidate_id": "title-01", "status": "confirmed"},
                "authors": {"accepted_ids": ["author-01"], "rejected_ids": [], "proposed": [], "status": "confirmed"},
                "year": {"candidate_id": "year-01", "kind": "published", "status": "confirmed"},
                "venue": {"candidate_id": "venue-01", "status": "confirmed"},
                "doi": {"candidate_id": "", "status": "ambiguous"},
                "arxiv_id": {"candidate_id": "", "status": "ambiguous"},
            },
            "conflicts": [], "review_notes": [],
        }
        output = extract_dir / "agent-workspace.txt"
        output.write_text(
            f"{module.BIBLIOGRAPHIC_DELIMITER}\n{json.dumps(decision)}\n"
            f"{module.WIKI_DELIMITER}\n---\ntitle: Test Paper\n---\n## Navigation\n"
            f"{module.SLOTS_DELIMITER}\n三元组:\n本论文 | 核心方法 | 测试\n",
            encoding="utf-8",
        )
        state = {
            "transaction_id": "txn", "status": initial_status, "agent_required": True,
            "extract_dir": str(extract_dir.relative_to(root)),
            "bibliographic_meta": {"venue": "npj Quantum Information"},
            "bibliographic_review": {
                "status": review_status, "candidates": candidates, "catalog": catalog,
                "input_hash": "input", "worker": {},
                "draft_path": str((extract_dir / "bibliographic-review.json").relative_to(root)),
            },
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "paper_md_sha256": module._file_sha256(paper),
                "artifact_bundle_sha256": initial_bundle,
                "output_path": str(output.relative_to(root)),
            },
        }
        original_repo = module.REPO
        try:
            module.REPO = root
            if review_status == "ok":
                state["agent_workspace"]["repair_scope"] = "wiki"
                state["bibliographic_review"]["decision"] = {"old": "locked"}
                with patch.object(module.inbox_state, "save"), patch.object(module, "read_agent_workspace", return_value={}):
                    module.explicit_agent_workspace_reopen(state)
            assert module.resume_agent_workspace(state)
        finally:
            module.REPO = original_repo
    if decision_status in {"ambiguous", "manual_required"}:
        assert state["status"] == "bibliographic_review_required"
        assert not state.get("_awaiting_agent_wiki_slots")
        return
    assert state["status"] == "write_wiki"
    assert state["bibliographic_meta"]["venue"] == "npj Quantum Information"
    assert state["_awaiting_agent_wiki_slots"] is True
    assert state["agent_workspace"]["status"] == "submitted"
    assert state["artifact_bundle_sha256"] != initial_bundle
    assert state["agent_workspace"]["artifact_bundle_sha256"] == state[
        "artifact_bundle_sha256"
    ]


def test_resume_agent_workspace_materializes_review_and_combined_output_once():
    _assert_workspace_bibliography_resume("agent_required", "agent_required")


def test_explicit_scope_reopen_revalidates_changed_bibliography():
    _assert_workspace_bibliography_resume("agent_required", "ok")


def test_resume_bibliographic_review_required_workspace_uses_existing_gates():
    for review_status in ("prepared", "agent_required"):
        _assert_workspace_bibliography_resume("bibliographic_review_required", review_status)


def test_unresolved_bibliography_still_blocks_workspace_downstream():
    for decision_status in ("ambiguous", "manual_required"):
        _assert_workspace_bibliography_resume(
            "bibliographic_review_required", "prepared", decision_status,
        )


def test_resume_workspace_does_not_reopen_terminal_state():
    for status in ("completed", "failed"):
        assert not module.resume_agent_workspace({
            "status": status,
            "agent_workspace": {"protocol_version": module.AGENT_WORKSPACE_PROTOCOL},
        })


def test_prepare_routes_bibliography_workspace_back_to_shared_validator():
    original_resume = module.resume_agent_workspace
    original_refresh = module.refresh_agent_workspace_handoff
    original_save = module.inbox_state.save
    calls = []

    def reject_workspace(state, **kwargs):
        calls.append(state["transaction_id"])
        state["errors"] = ["bibliography remains unresolved"]
        return False

    state = {
        "transaction_id": "txn", "status": "bibliographic_review_required",
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "status": "awaiting_output", "execution_backend": "api",
        },
    }
    try:
        module.resume_agent_workspace = reject_workspace
        module.refresh_agent_workspace_handoff = lambda state: False
        module.inbox_state.save = lambda *args: None
        module.run_prepare(state)
    finally:
        module.resume_agent_workspace = original_resume
        module.refresh_agent_workspace_handoff = original_refresh
        module.inbox_state.save = original_save
    assert calls == ["txn"]
    assert state["status"] == "bibliographic_review_required"
    assert state["errors"] == ["bibliography remains unresolved"]


def test_agent_workspace_bibliography_defers_without_api_call():
    original_mode = module.ingest_mode
    original_call = module.call_json
    try:
        module.ingest_mode = lambda: "agent"
        module.call_json = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("single Agent workspace must not call the API worker")
        )
        result = module.review_bibliographic_metadata(
            {"title": "Test Paper", "authors": ["Alice Example"], "year": "2026"},
            "# Test Paper\n\nAlice Example\n\n2026\n",
            "txn", agent_workspace=True,
        )
    finally:
        module.ingest_mode = original_mode
        module.call_json = original_call
    assert result["status"] == "prepared"
    assert result["worker"]["skip_reason"] == "single_agent_workspace"


def test_bibliographic_extractors_are_candidate_only_providers():
    bibliography = {
        "title": "Test Paper",
        "venue": "Test Journal",
        "evidence": {"title": "pdf_metadata.title", "venue": "pdf_metadata.subject"},
    }
    candidates = module.build_bibliographic_candidates(
        bibliography, "# Test Paper\n\nAlice Example\n",
    )
    catalog = module.build_bibliographic_candidate_catalog(
        candidates, bibliography, "# Test Paper\n\nAlice Example\n",
    )
    assert catalog["provider_contract"] == module.BIBLIOGRAPHIC_CANDIDATE_PROVIDER_VERSION
    assert catalog["fields"]["venue"][0]["provider"] == "pdf_metadata"
    assert catalog["fields"]["venue"][0]["authority"] == "candidate_only"
    assert all(provider["authority"] == "candidate_only" for provider in catalog["providers"])


def test_bibliographic_candidates_include_acm_reference_title_before_h2():
    md_text = (
        "AIDAN HOGAN, Universidad de Chile\n\n"
        "ACM Reference format:\n\n"
        "Aidan Hogan and Eva Blomqvist. 2021. Knowledge Graphs. "
        "ACM Comput. Surv. 54, 4, Article 71.\n\n"
        "## 1 INTRODUCTION\n"
    )
    candidates = module.build_bibliographic_candidates({}, md_text)
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, md_text)
    assert candidates["title"] == ["Knowledge Graphs", "1 INTRODUCTION"]
    assert candidates["venue"] == ["ACM Comput. Surv. 54, 4, Article 71"]
    assert catalog["fields"]["title"][0]["value"] == "Knowledge Graphs"
    assert catalog["fields"]["title"][0]["evidence"] == "paper.md#L5"
    assert catalog["fields"]["title"][0]["provider"] == "mineru_text"
    assert catalog["fields"]["venue"][0]["evidence"] == "paper.md#L5"


def test_acm_reference_venue_prefix_variants_are_evidence_bound():
    for venue in (
        "Proc. ACM Hum.-Comput. Interact. 7, Article 1",
        "J. ACM 70, 2, Article 14",
        "In Proceedings of Example Conference, pages 1-8",
    ):
        md_text = (
            "ACM Reference format:\n\n"
            f"Alice Example. 2024. Precise Title. {venue}. https://doi.org/10.1/example\n"
        )
        entries = module._acm_reference_bibliographic_entries(md_text)
        assert entries == [{
            "title": "Precise Title",
            "venue": venue,
            "evidence": "paper.md#L3",
        }]


def test_refresh_agent_workspace_handoff_rebuilds_stale_candidate_catalog():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text(
            "ACM Reference format:\n\n"
            "Alice Example. 2021. Knowledge Graphs. ACM Comput. Surv. 54.\n\n"
            "## 1 INTRODUCTION\n",
            encoding="utf-8",
        )
        (extract_dir / "paper.pdf").write_bytes(b"test-pdf")
        state = {
            "transaction_id": "txn",
            "status": "agent_required",
            "extract_dir": str(extract_dir.relative_to(root)),
            "bibliographic_meta": {"year": "2021"},
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "paper_md_sha256": module._file_sha256(paper),
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
                "candidate_provider_contract": "bibliographic-candidate-provider-v1",
            },
        }
        original_repo = module.REPO
        original_run = module.run
        try:
            module.REPO = root
            module.run = lambda cmd, **kwargs: (extract_dir / "agent-skeleton.md").write_text(
                "---\ntitle: \"__agent_locked_paper_id__\"\ndate: 2021\nvenue: \"\"\n---\n"
                "# __agent_locked_paper_id__\n",
                encoding="utf-8",
            )
            refreshed = module.refresh_agent_workspace_handoff(state)
        finally:
            module.REPO = original_repo
            module.run = original_run
    assert refreshed is True
    assert state["bibliographic_review"]["catalog"]["fields"]["title"][0]["value"] == "Knowledge Graphs"
    assert state["agent_workspace"]["candidate_provider_contract"] == module.BIBLIOGRAPHIC_CANDIDATE_PROVIDER_VERSION
    assert state["bibliographic_review"]["worker"]["skip_reason"] == "candidate_provider_upgrade"


def test_explicit_workspace_refresh_archives_existing_unsubmitted_output():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text(
            "ACM Reference format:\n\n"
            "Alice Example. 2021. Knowledge Graphs. ACM Comput. Surv. 54.\n",
            encoding="utf-8",
        )
        (extract_dir / "paper.pdf").write_bytes(b"test-pdf")
        output = extract_dir / "agent-workspace.txt"
        output.write_text("old reviewed output\n", encoding="utf-8")
        state = {
            "transaction_id": "txn",
            "status": "agent_required",
            "extract_dir": str(extract_dir.relative_to(root)),
            "bibliographic_meta": {"year": "2021"},
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "paper_md_sha256": module._file_sha256(paper),
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
                "candidate_provider_contract": "bibliographic-candidate-provider-v1",
            },
        }
        original_repo = module.REPO
        original_run = module.run
        original_save = module.inbox_state.save
        try:
            module.REPO = root
            module.run = lambda cmd, **kwargs: (extract_dir / "agent-skeleton.md").write_text(
                "---\ntitle: \"__agent_locked_paper_id__\"\ndate: 2021\nvenue: \"\"\n---\n"
                "# __agent_locked_paper_id__\n",
                encoding="utf-8",
            )
            module.inbox_state.save = lambda *_args, **_kwargs: None
            payload = module.explicit_agent_workspace_refresh(state)
        finally:
            module.REPO = original_repo
            module.run = original_run
            module.inbox_state.save = original_save
        history = state["workspace_refresh_history"]
        archived = root / history[-1]["archived_output"]
        assert payload["refreshed"] is True
        assert payload["refresh_receipt"] == history[-1]
        assert not output.exists()
        assert archived.read_text(encoding="utf-8") == "old reviewed output\n"
        assert history[-1]["output_sha256"] == module._file_sha256(archived)
    assert state["agent_workspace"]["candidate_provider_contract"] == module.BIBLIOGRAPHIC_CANDIDATE_PROVIDER_VERSION


def test_explicit_workspace_refresh_without_output_has_no_archive_receipt():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text(
            "ACM Reference format:\n\n"
            "Alice Example. 2021. Knowledge Graphs. ACM Comput. Surv. 54.\n",
            encoding="utf-8",
        )
        (extract_dir / "paper.pdf").write_bytes(b"test-pdf")
        state = {
            "transaction_id": "txn",
            "status": "agent_required",
            "extract_dir": str(extract_dir.relative_to(root)),
            "bibliographic_meta": {"year": "2021"},
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "paper_md_sha256": module._file_sha256(paper),
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
                "candidate_provider_contract": "bibliographic-candidate-provider-v1",
            },
        }
        original_repo = module.REPO
        original_run = module.run
        original_save = module.inbox_state.save
        try:
            module.REPO = root
            module.run = lambda cmd, **kwargs: (extract_dir / "agent-skeleton.md").write_text(
                "---\ntitle: \"__agent_locked_paper_id__\"\ndate: 2021\nvenue: \"\"\n---\n"
                "# __agent_locked_paper_id__\n",
                encoding="utf-8",
            )
            module.inbox_state.save = lambda *_args, **_kwargs: None
            payload = module.explicit_agent_workspace_refresh(state)
        finally:
            module.REPO = original_repo
            module.run = original_run
            module.inbox_state.save = original_save
    assert payload["refreshed"] is True
    assert payload["status"] == "prepared"
    assert payload["workflow_status"] == "awaiting_agent"
    assert "refresh_receipt" not in payload
    assert state["agent_workspace"]["candidate_provider_contract"] == \
        module.BIBLIOGRAPHIC_CANDIDATE_PROVIDER_VERSION


def test_agent_workspace_read_exposes_only_public_state_and_versions():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "inbox-extract" / "txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text("# Test\n", encoding="utf-8")
        state = {
            "transaction_id": "txn", "status": "agent_required",
            "extract_dir": str(extract_dir.relative_to(root)),
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "paper_md_sha256": module._file_sha256(paper),
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
                "prompt": "compile once",
            },
            "bibliographic_review": {"catalog": {"fields": {}}},
        }
        original_repo = module.REPO
        try:
            module.REPO = root
            payload = module.read_agent_workspace(state)
        finally:
            module.REPO = original_repo
    assert payload["status"] == "prepared"
    assert payload["workflow_status"] == "awaiting_agent"
    assert payload["workflow_status"] in module.AGENT_PUBLIC_WORKFLOW_STATES
    assert payload["internal_status"] == "agent_required"
    assert payload["schema"] == "agent-task-v1"
    assert payload["versions"]["workspace_task"] == module.AGENT_WORKSPACE_TASK_VERSION
    assert payload["versions"]["validators"]["graph_preflight"] == module.GRAPH_PREFLIGHT_VALIDATOR_VERSION
    assert payload["next_actions"]["refresh"].endswith("--agent-refresh txn")


def test_agent_workspace_check_aggregates_independent_diagnostics():
    originals = {
        "resume": module.resume_agent_workspace,
        "write_wiki": module.step_write_wiki,
        "validate_wiki": module.step_validate_wiki,
        "write_slots": module.step_write_slots,
        "fill": module.ic.step_fill_semantics,
        "validate_semantics": module.step_validate_semantics,
        "preflight": module.run_agent_graph_preflight,
    }
    try:
        module.resume_agent_workspace = lambda state: True
        module.step_write_wiki = lambda state: (True, "")
        module.step_validate_wiki = lambda state: ["wiki problem"]
        module.step_write_slots = lambda state: (True, "")
        module.ic.step_fill_semantics = lambda state, repo, normalize: (True, "")
        module.step_validate_semantics = lambda state: (["semantic problem"], [])
        module.run_agent_graph_preflight = lambda state: (_ for _ in ()).throw(
            AssertionError("dependent graph preflight must be skipped")
        )
        result = module.check_agent_workspace({
            "transaction_id": "txn", "status": "agent_required",
        })
    finally:
        module.resume_agent_workspace = originals["resume"]
        module.step_write_wiki = originals["write_wiki"]
        module.step_validate_wiki = originals["validate_wiki"]
        module.step_write_slots = originals["write_slots"]
        module.ic.step_fill_semantics = originals["fill"]
        module.step_validate_semantics = originals["validate_semantics"]
        module.run_agent_graph_preflight = originals["preflight"]
    assert result["status"] == "awaiting_agent"
    assert result["errors"] == ["wiki problem", "semantic problem"]
    by_stage = {item["stage"]: item for item in result["diagnostics"]}
    assert by_stage["wiki"]["errors"] == ["wiki problem"]
    assert by_stage["semantics"]["errors"] == ["semantic problem"]
    assert by_stage["graph_preflight"]["skipped_by"] == ["wiki", "semantics"]
    assert [(item["scope"], item["action"]) for item in result["repair_issues"]] == [
        ("wiki", "edit_workspace_wiki_section"),
        ("slots", "edit_workspace_slots_section"),
    ]
    assert result["agent_telemetry"]["check_attempts"] == 1
    assert result["agent_telemetry"]["first_pass_validation"] == "invalid"


def test_agent_repair_issues_keep_precise_validator_targets():
    result = module._agent_repair_issues([
        {"stage": "wiki", "errors": ["脚注 [^r7] locator 不存在: academic/raw/a.md#L99"]},
        {"stage": "bibliography", "errors": ["title: 书目证据 quote 未逐字出现\nyear 非空时必须提供 source/locator/quote"]},
        {"stage": "semantics", "blocking_warnings": [{
            "issue": "invalid_predicate", "section": "三元组", "line": "本论文 | 错误 | 方法",
            "field": "predicate", "is_triple": True, "reason": "核对关系谓词",
        }]},
        {"stage": "graph_preflight", "errors": ["graph: 作者集合与 wiki frontmatter 不一致 (missing=['Alice'])"]},
    ])
    assert result[0]["target"] == {"footnote_id": "r7"}
    assert result[1]["target"]["fields"] == ["bibliographic.title", "bibliographic.year"]
    assert result[2]["target"]["line"] == "本论文 | 错误 | 方法"
    assert result[2]["target"]["field"] == "predicate"
    assert result[2]["code"] == "invalid_predicate"
    assert result[3]["target"] == {"field": "authors"}
    assert "target" not in module._agent_repair_issue("workspace", "unknown failure")


def test_agent_reading_contract_uses_full_short_and_sections_long():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        paper = root / "temp/inbox-extract/txn/paper.md"
        paper.parent.mkdir(parents=True)
        original_repo = module.REPO
        try:
            module.REPO = root
            paper.write_text("short paper", encoding="utf-8")
            short = module._agent_reading_contract(paper)
            assert short["mode"] == "full"
            assert short["primary"]["action"] == "read_full"
            assert "--source-lines" in short["primary"]["command"]

            paper.write_text("x" * (module.AGENT_FULL_TEXT_MAX_CHARS + 1), encoding="utf-8")
            long = module._agent_reading_contract(paper)
            assert long["mode"] == "adaptive_sections"
            assert long["primary"]["action"] == "read_sections"
            assert ".scripts/read_paper.py" in long["primary"]["command"]
            assert "Method" in long["primary"]["command"]
            assert "--source-lines" in long["primary"]["command"]
            assert long["read_policy"]["sections"] == "batch_known_sections_then_follow_specific_evidence_gaps"
            assert long["fallback_rules"][0]["action"] == "read_relevant_source_ranges"
        finally:
            module.REPO = original_repo


def test_agent_reading_batches_include_handles_and_preserve_complete_coverage():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        paper = root / "temp/inbox-extract/txn/paper.md"
        paper.parent.mkdir(parents=True)
        text = "# Paper\n" + "Evidence line\n" * 20
        paper.write_text(text, encoding="utf-8")
        original_repo, original_budget = module.REPO, module.AGENT_READING_BATCH_MAX_CHARS
        try:
            module.REPO = root
            module.AGENT_READING_BATCH_MAX_CHARS = 200
            contract = module._agent_reading_contract(paper)
            batches = contract["primary"]["batches"]
            assert len(batches) > 1
            assert all(batch["required_output_chars"] <= 200 and not batch["over_budget"] for batch in batches)
            covered = [number for batch in batches
                       for number in range(batch["start_line"], batch["end_line"] + 1)]
            assert covered == list(range(1, len(text.splitlines()) + 1))
            paper.write_text("x" * 1000, encoding="utf-8")
            oversized = module._agent_reading_contract(paper)["primary"]["batches"]
            assert len(oversized) == 1 and oversized[0]["over_budget"] is True
            assert oversized[0]["required_output_chars"] > 1000
            paper.write_text("## Abstract\nAbstract evidence\n\n## Method\nMethod evidence\n", encoding="utf-8")
            adaptive = module._agent_reading_contract(paper, {"reading_strategy": "adaptive_sections"})
            assert [section for batch in adaptive["primary"]["batches"] for section in batch["sections"]] == list(module.AGENT_READING_SECTIONS)
        finally:
            module.REPO, module.AGENT_READING_BATCH_MAX_CHARS = original_repo, original_budget


def test_agent_check_telemetry_does_not_apply_to_api_workspace():
    state = {"agent_workspace": {"execution_backend": "api"}}
    module._record_agent_check_telemetry(state, {
        "validation": "invalid", "warnings": [],
        "repair_issues": [{"scope": "wiki"}],
    })
    assert not ((state.get("telemetry") or {}).get("agent_ingest"))


def test_agent_check_history_preserves_failure_after_success_without_repeating_payload():
    state = {
        "agent_workspace": {"execution_backend": "agent"},
        "telemetry": {"agent_ingest": {
            "check_attempts": 4, "first_pass_validation": "invalid",
        }},
    }
    result = {
        "validation": "invalid",
        "repair_issues": [{"stage": "bibliography", "scope": "bibliography",
                           "error": "title and year lack evidence",
                           "action": "edit_workspace_bibliography_section"}],
        "warnings": [{"issue": "bare_abbreviation"}],
        "versions": {"validators": {"bibliography": "test-version"}},
    }
    module._record_agent_check_telemetry(state, result)
    result["repair_issues"][0]["error"] = "later mutation"
    result["versions"]["validators"]["bibliography"] = "later-version"
    module._record_agent_check_telemetry(state, {"validation": "valid"})
    telemetry = state["telemetry"]["agent_ingest"]
    history = telemetry["check_history"]
    assert [item["attempt"] for item in history] == [5, 6]  # No invented legacy history.
    assert history[0]["repair_issues"][0]["error"] == "title and year lack evidence"
    assert history[0]["versions"]["validators"]["bibliography"] == "test-version"
    assert history[0]["warnings"] == [{"issue": "bare_abbreviation"}]
    assert history[1]["repair_issues"] == []
    assert telemetry["first_pass_validation"] == "invalid"
    assert telemetry["last_validation"] == "valid"
    assert telemetry["final_warnings"] == []
    assert "check_history" not in module._agent_telemetry_payload(state)
    assert len(telemetry["check_history"]) == 2


def test_agent_workspace_check_restores_hash_bound_input_artifacts():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/inbox-extract/txn"
        extract_dir.mkdir(parents=True)
        source = extract_dir / "source.yaml"
        sidecar = extract_dir / "paper.pdf.source.json"
        manifest = extract_dir / "manifest.json"
        source.write_text("external_path: inbox/demo.pdf\n", encoding="utf-8")
        sidecar.write_text('{"original": true}\n', encoding="utf-8")
        expected_source = source.read_bytes()
        expected_sidecar = sidecar.read_bytes()
        state = {
            "transaction_id": "txn",
            "status": "agent_required",
            "extract_dir": "temp/inbox-extract/txn",
        }
        original_repo = module.REPO
        original_check = module._check_agent_workspace_once

        def mutating_check(_state):
            source.write_text("bibliographic: changed\n", encoding="utf-8")
            sidecar.unlink()
            manifest.write_text('{"changed": true}\n', encoding="utf-8")
            return {"status": "ready_to_commit"}

        try:
            module.REPO = root
            module._check_agent_workspace_once = mutating_check
            result = module.check_agent_workspace(state)
        finally:
            module.REPO = original_repo
            module._check_agent_workspace_once = original_check
        assert result["status"] == "ready_to_commit"
        assert source.read_bytes() == expected_source
        assert sidecar.read_bytes() == expected_sidecar
        assert not manifest.exists()


def test_extract_pdf_bibliography_reads_metadata_and_first_page_footer():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "thorne-2018-fever.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "FEVER: a Large-scale Dataset for Fact Extraction and VERification")
        page.insert_text((72, 100), "Proceedings of NAACL-HLT 2018, pages 809-819")
        page.insert_text((72, 120), "2018 Association for Computational Linguistics")
        doc.set_metadata({
            "title": "FEVER: a Large-scale Dataset for Fact Extraction and VERification",
            "author": "James Thorne ; Andreas Vlachos",
            "subject": "N18-1 2018",
            "creationDate": "D:20180511125549-07'00'",
        })
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["title"].startswith("FEVER:")
    assert result["authors"] == ["James Thorne", "Andreas Vlachos"]
    assert result["year"] == "2018"
    assert result["venue"] == "NAACL-HLT 2018"
    assert result["evidence"]["year"] == "pdf_first_page"
    assert result["evidence"]["venue"] == "pdf_first_page"


def test_extract_pdf_bibliography_prefers_published_year_and_aps_doi_venue():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "(Received 18 December 2012; published 3 July 2013)")
        page.insert_text((72, 100), "DOI: 10.1103/PhysRevB.88.035103")
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["year"] == "2013"
    assert result["evidence"]["year"] == "pdf_first_page.published"
    assert result["venue"] == "Phys. Rev. B 88, 035103 (2013)"
    assert result["evidence"]["venue"] == "doi_aps"


def test_extract_pdf_bibliography_reads_aps_venue_from_metadata_subject():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        doc.new_page().insert_text((72, 72), "Quantum dimension reduction")
        doc.set_metadata({"subject": "Phys. Rev. A 113, 062461 (2026)"})
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["venue"] == "Phys. Rev. A 113, 062461 (2026)"
    assert result["year"] == "2026"
    assert result["evidence"]["venue"] == "pdf_metadata.subject"


def test_extract_pdf_bibliography_reads_npj_venue_from_metadata_subject():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        doc.new_page().insert_text((72, 72), "Dimension reduction via quantum sampling")
        doc.set_metadata({
            "subject": "npj Quantum Information, doi:10.1038/s41534-025-00978-2",
        })
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["venue"] == "npj Quantum Information"
    assert result["evidence"]["venue"] == "pdf_metadata.subject"


def test_metadata_subject_topic_is_not_guessed_as_venue():
    assert module.venue_from_metadata_subject("quantum information; sampling; dimension reduction") == ""


def test_bibliographic_review_blocks_empty_venue_when_candidate_exists():
    review = {
        "doc_type": "paper",
        "review_status": "clean",
        "bibliographic": {
            "title": {"value": "Test Paper", "evidence": "paper.md#L1"},
            "authors": {"value": [], "rejected": [], "evidence": ""},
            "year": {"value": "2026", "evidence": "pdf_metadata.subject"},
            "venue": {"value": "", "evidence": "", "status": "ambiguous"},
            "doi": {"value": "", "evidence": ""},
            "arxiv_id": {"value": "", "evidence": ""},
        },
    }
    candidates = {
        "title": ["Test Paper"], "authors": [], "year": ["2026"],
        "venue": ["Phys. Rev. A 113, 062461 (2026)"], "doi": [], "arxiv_id": [],
    }
    errors = module.validate_bibliographic_review(review, candidates, "# Test Paper\n")
    assert "venue 已有可靠程序候选但未锁定" in errors


def test_extract_pdf_bibliography_reads_published_conference_venue():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Published as a conference paper at ICLR 2025")
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["year"] == "2025"
    assert result["venue"] == "ICLR 2025"
    assert result["evidence"]["venue"] == "pdf_first_page"


def test_extract_pdf_bibliography_reads_iop_citation_venue():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            "To cite this article: Antonio Acin et al 2018 New J. Phys. 20 080201",
        )
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["year"] == "2018"
    assert result["venue"] == "New J. Phys. 20, 080201 (2018)"
    assert result["evidence"]["venue"] == "pdf_first_page"


def test_repeated_title_author_block_extends_candidates_and_quality_gate():
    md = """# Roadmap Paper

To cite this article: Alice Example et al 2024 New J. Phys. 20 123456

# Roadmap Paper

Alice Example<sup>1</sup>, Bob Builder<sup>2</sup> and Carol Researcher<sup>3</sup>

Example University, Department of Physics
"""
    candidates = module.build_bibliographic_candidates(
        {"title": "Roadmap Paper", "authors": ["Alice Example"], "year": "2024"},
        md,
    )
    assert {"Alice Example", "Bob Builder", "Carol Researcher"}.issubset(candidates["authors"])
    warnings = module.bibliographic_quality_warnings(
        {"title": "Roadmap Paper", "authors": ["Alice Example"]}, md,
    )
    assert [item["issue"] for item in warnings] == ["bibliographic_authors_incomplete"]


def test_repeated_title_author_block_skips_publisher_heading():
    md = """To cite this article: Tai-Danae Bradley et al 2020 Journal 1 035008

# Modeling sequences with quantum states: a look under the hood

## OPEN ACCESS

Tai-Danae Bradley<sup>1</sup>, E M Stoudenmire<sup>2</sup> and John Terilla<sup>3</sup>\ue9d9

RECEIVED 17 October 2019
"""
    expected = ["Tai-Danae Bradley", "E M Stoudenmire", "John Terilla"]
    assert module._repeated_title_authors(md) == expected
    candidates = module.build_bibliographic_candidates({
        "title": "Modeling sequences with quantum states: a look under the hood",
        "authors": ["Tai-Danae Bradley ,E M Stoudenmire ,John Terilla"],
        "year": "2020",
    }, md)
    assert all(author in candidates["authors"] for author in expected)


def test_title_author_superscripts_preserve_missing_comma_boundaries():
    md = ("# Example paper\n\nAlice Example<sup>1,2</sup> "
          "Bob Builder<sup>2</sup> and Carol Researcher<sup>3</sup>\n")
    expected = ["Alice Example", "Bob Builder", "Carol Researcher"]
    assert module._repeated_title_authors(md) == expected
    warnings = module.bibliographic_quality_warnings(
        {"title": "Example paper", "authors": expected[:2]}, md)
    assert any(w["issue"] == "bibliographic_authors_incomplete" for w in warnings)


def test_ieee_grades_preserve_author_boundaries_and_missing_author_check():
    byline = ("Alice Example, Senior Member, IEEE, Bob Builder, Student Member, IEEE "
              "Carol Researcher, Fellow, IEEE")
    expected = ["Alice Example", "Bob Builder", "Carol Researcher"]
    md = "# Example paper\n\n" + byline
    assert module._layout_person_names(byline) == expected
    assert module._repeated_title_authors(md) == expected
    candidates = module.build_bibliographic_candidates({}, md)
    review = {"doc_type": "paper", "bibliographic": {
        "title": {"value": "Example paper"}, "authors": {"value": expected},
    }}
    assert module.validate_bibliographic_review(review, candidates, md) == []
    review["bibliographic"]["authors"]["value"] = expected[:2]
    errors = module.validate_bibliographic_review(review, candidates, md)
    assert any("缺少标题作者块中的姓名: Carol Researcher" in e for e in errors)


def test_mixed_author_affiliation_row_uses_source_bound_review():
    for tail in (
        "<sup>1</sup>Example University, Singapore Research Group",
        "<sup>1</sup>Singapore Research Group alice@example.org",
    ):
        md = ("# Example paper\n\nAlice Example<sup>1</sup> "
              "Bob Builder<sup>2</sup>, Carol Researcher<sup>3</sup> " + tail + "\n")
        assert module._repeated_title_authors(md) == []
        candidates = module.build_bibliographic_candidates({}, md)
        catalog = module.build_bibliographic_candidate_catalog(candidates, {}, md)
        decision = module.api_bibliographic_decision_template()
        decision["review_status"] = "corrected"
        decision["selections"]["title"] = {"candidate_id": "title-01", "status": "confirmed"}
        decision["selections"]["authors"] = {
            "accepted_ids": [], "rejected_ids": [], "status": "corrected",
            "proposed": [{"value": name, "evidence": "paper.md#L3"} for name in
                         ["Alice Example", "Bob Builder", "Carol Researcher"]],
        }
        review = module.compile_bibliographic_decision(decision, catalog, md)
        assert module.validate_bibliographic_review(review, candidates, md) == []
        decision["selections"]["authors"]["proposed"].append(
            {"value": "Invented Person", "evidence": "paper.md#L3"})
        try:
            module.compile_bibliographic_decision(decision, catalog, md)
        except ValueError:
            pass
        else:
            raise AssertionError("source-unsupported author must still be rejected")


def test_bibliographic_author_coverage_ignores_trailing_affiliation_acronym():
    md = """# Area-Law Entangled Eigenstates from Nullspaces of Local Hamiltonians

Volker Karle, Maksym Serbyn, and Alexios A. Michailidis IST Austria, Am Campus 1, 3400 Klosterneuburg, Austria
"""
    candidates = {
        "title": ["Area-Law Entangled Eigenstates from Nullspaces of Local Hamiltonians"],
        "authors": ["Volker Karle", "Maksym Serbyn", "Alexios A. Michailidis"],
        "year": [], "venue": [], "doi": [], "arxiv_id": [],
    }
    review = {
        "doc_type": "paper", "review_status": "corrected",
        "bibliographic": {
            "title": {
                "value": candidates["title"][0], "evidence": "paper.md#L1",
                "status": "confirmed",
            },
            "authors": {
                "value": list(candidates["authors"]), "evidence": "paper.md#L3",
                "rejected": [], "status": "corrected",
            },
            "year": {"value": "", "evidence": "", "kind": "unknown", "status": "ambiguous"},
            "venue": {"value": "", "evidence": "", "status": "ambiguous"},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
    }
    errors = module.validate_bibliographic_review(review, candidates, md)
    assert not any("authors 缺少标题作者块中的姓名" in error for error in errors)
    assert module.bibliographic_quality_warnings(
        {"title": candidates["title"][0], "authors": candidates["authors"]}, md,
    ) == []

    review["bibliographic"]["authors"]["value"] = candidates["authors"][:2]
    errors = module.validate_bibliographic_review(review, candidates, md)
    assert any("Alexios A. Michailidis IST Austria" in error for error in errors)
    warnings = module.bibliographic_quality_warnings(
        {"title": candidates["title"][0], "authors": candidates["authors"][:2]}, md,
    )
    assert [item["issue"] for item in warnings] == ["bibliographic_authors_incomplete"]


def test_bibliographic_candidates_drop_mineru_affiliation_tail_fragments():
    md = """# Area-Law Entangled Eigenstates from Nullspaces of Local Hamiltonians

Volker Karle, Maksym Serbyn, and Alexios A. Michailidis IST Austria, Am Campus 1, 3400 Klosterneuburg, Austria
"""
    expected = ["Volker Karle", "Maksym Serbyn", "Alexios A. Michailidis"]
    assert module.extract_authors_from_text(md) == expected
    candidates = module.build_bibliographic_candidates({"authors": expected}, md)
    assert candidates["authors"] == expected
    assert "IST Austria" not in candidates["authors"]
    assert "Am Campus" not in candidates["authors"]
    assert "Alexios A. Michailidis IST Austria" not in candidates["authors"]


def test_bibliographic_candidates_drop_metadata_only_truncated_author():
    md = "# Paper title\n\nTakayoshi Sasaki\n"
    candidates = module.build_bibliographic_candidates(
        {"authors": ["Takayoshi Sasak"]}, md,
    )
    assert candidates["authors"] == ["Takayoshi Sasaki"]


def test_bibliographic_candidates_preserve_explicit_prefix_like_authors():
    md = "# Paper title\n\nAnn Li, Ann Liu\n"
    candidates = module.build_bibliographic_candidates(
        {"authors": ["Ann Li", "Ann Liu"]}, md,
    )
    assert candidates["authors"] == ["Ann Li", "Ann Liu"]


def test_repeated_title_author_block_skips_review_article_label():
    md = """# COMMUNICATIONS PHYSICS

REVIEW ARTICLE

https://doi.org/10.1038/example

OPEN

# Complex networks from classical to quantum

Jacob Biamonte, Mauro Faccin & Manlio De Domenico
"""
    assert module._repeated_title_authors(md) == []


def test_bibliographic_candidates_include_full_acl_first_page_venues():
    cases = [
        (
            "Findings of the Association for Computational Linguistics: ACL 2024, pages 11375-11388",
            "",
            "Findings of the Association for Computational Linguistics: ACL 2024",
        ),
        (
            "Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics "
            "(Volume 1: Long Papers), pages 6036-6063",
            "the 63rd Annual Meeting of the Association for Computational Linguistics "
            "(Volume 1: Long Papers)",
            "Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics "
            "(Volume 1: Long Papers)",
        ),
    ]
    for evidence, canonical_venue, expected in cases:
        candidates = module.build_bibliographic_candidates({
            "venue": canonical_venue,
            "first_page_evidence": [evidence],
        }, "# Test paper\n")
        assert expected in candidates["venue"], candidates["venue"]


def test_bibliographic_candidates_exclude_reference_only_arxiv_id():
    md_text = """# Paper without a preprint identifier

Alice Example

## References

Related Work, arXiv:1701.07056.
"""
    candidates = module.build_bibliographic_candidates({}, md_text)
    assert candidates["arxiv_id"] == []


def test_bibliographic_candidates_exclude_reference_arxiv_without_heading():
    md_text = """# Paper without a preprint identifier

Alice Example

Discussion of the results.

[1] First reference.

[18] Related Work, arXiv:1605.01735.
"""
    candidates = module.build_bibliographic_candidates({}, md_text)
    assert candidates["arxiv_id"] == []


def test_extract_pdf_bibliography_reads_iop_wrapper_second_page_header():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "paper.pdf"
        doc = fitz.open()
        wrapper = doc.new_page()
        wrapper.insert_text((72, 72), "This content has been downloaded from IOPscience.")
        wrapper.insert_text((72, 92), "Please scroll down to see the full text.")
        article = doc.new_page()
        article.insert_text((72, 72), "EPL, 104 (2013) 57009")
        article.insert_text((72, 92), "doi: 10.1209/0295-5075/104/57009")
        article.insert_text((72, 112), "published online 23 December 2013")
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["year"] == "2013"
    assert result["venue"] == "EPL"
    assert result["doi"] == "10.1209/0295-5075/104/57009"
    assert result["evidence"]["venue"] == "pdf_front_matter"
    assert result["evidence"]["year"] == "pdf_front_matter.published_online"


def test_bibliographic_review_schema_accepts_example():
    review = {
        "doc_type": "paper",
        "review_status": "corrected",
        "bibliographic": {
            "title": {"value": "Pyrochlore S=1/2 quantum spin liquid", "evidence": "paper.md#L1", "status": "corrected"},
            "authors": {
                "value": ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"],
                "evidence": "paper.md#L3",
                "rejected": ["Institutfur Theorie", "Kondensierten Materie"],
                "status": "corrected",
            },
            "year": {"value": "2011", "evidence": "paper.md#L7", "kind": "published", "status": "confirmed"},
            "venue": {"value": "Phys. Rev. B 84, 100406 (2011)", "evidence": "doi_aps", "status": "confirmed"},
            "doi": {"value": "10.1103/PhysRevB.84.100406", "evidence": "paper.md#L9", "status": "confirmed"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [],
        "review_notes": ["机构片段已从作者列表中剔除"],
    }
    assert module.bibliographic_review_schema(review)


def test_bibliographic_prompts_share_mutually_exclusive_author_modes():
    catalog = {
        "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
        "fields": {"authors": [{"id": "author-01", "value": "Alice Example"}]},
    }
    md_text = "# Example Paper\n\nAlice Example\n"
    standalone = module.build_bibliographic_review_prompt(catalog, md_text)
    combined = module.build_api_paper_workspace_prompt(
        md_text,
        Path("/tmp/example-paper.md"),
        "sources:\n  - academic/raw/references/example/paper.md\n",
        catalog,
    )
    conflicting_examples = (
        '"accepted_ids": ["author-01"], "rejected_ids": ["author-02"], "proposed": [',
        '"accepted_ids": ["author-01"], "rejected_ids": [], "proposed": [',
    )
    for prompt in (standalone, combined):
        template = json.dumps(module.api_bibliographic_decision_template(), ensure_ascii=False, indent=2)
        assert prompt.count(template) == 1
        assert prompt.count(module.BIBLIOGRAPHIC_AUTHOR_MODE_GUIDANCE) == 1
        assert all(example not in prompt for example in conflicting_examples)
        assert "accepted_ids=[]，proposed 给出完整、有序" in prompt
        assert "候选可完整覆盖原文作者时" in prompt
        assert '"value": "作者原文姓名", "evidence": "paper.md#L3"' in prompt
        assert "使用 evidence 键" in prompt
        assert "候选缺失或含多人合并值时" not in prompt


def test_salvage_slots_without_delimiter_accepts_misplaced_wrapper_only():
    content = "三元组:\n本论文 | 核心方法 | 张量网络\n\n<<<SLOTS>>>"
    assert module.salvage_slots_without_delimiter(content).startswith("三元组:")
    malformed = "<<<SLOTS>\n三元组:\n本论文 | 核心方法 | 张量网络\n<<<SLOTS>"
    assert module.salvage_slots_without_delimiter(malformed).startswith("三元组:")
    assert module.salvage_slots_without_delimiter("普通说明文字") == ""


def test_normalize_slots_preserves_two_column_concept_glosses():
    source = """三元组:
本论文 | 核心方法 | 影响泛函influence functional
概念说明:
影响泛函influence functional | 本文将其表示为时间方向的矩阵乘积态。
"""
    normalized = module.normalize_slots(source)
    assert "概念说明:\n影响泛函influence functional | 本文将其表示为时间方向的矩阵乘积态。" in normalized


def test_normalize_slots_keeps_legacy_and_current_section_headers():
    source = "核心方法: 张量网络\n概念说明:\n张量网络 | 本文用于表示量子态。\n"
    normalized = module.normalize_slots(source)
    assert "核心方法:\n张量网络" in normalized
    assert "概念说明:\n张量网络 | 本文用于表示量子态。" in normalized
    assert module.LEGACY_SLOT_SECTIONS | module.CURRENT_SLOT_SECTIONS == module.KNOWN_SECTIONS


def test_slots_prompts_assign_local_glosses_to_worker_without_locators():
    standalone = module.build_slots_prompt("# Example")
    combined = module.build_agent_wiki_slots_prompt(
        Path("/tmp/paper.md"), "sources:\n  - academic/raw/example/paper.md\n"
    )
    for prompt in (standalone, combined):
        assert "概念说明:" in prompt
        assert "locator 由程序" in prompt or "程序会从 wiki section 脚注" in prompt


def test_paper_semantic_contract_is_shared_by_api_and_agent_prompts():
    contract = module.build_paper_semantic_contract()
    standalone = module.build_slots_prompt("# Example")
    combined = module.build_agent_wiki_slots_prompt(
        Path("/tmp/paper.md"), "sources:\n  - academic/raw/example/paper.md\n"
    )
    assert module.PAPER_SEMANTIC_CONTRACT_VERSION in contract
    assert contract in standalone
    assert contract in combined
    for prompt in (standalone, combined):
        assert "研究基础`、`核心方法`、`对比方法`指向可复用的规范概念名" in prompt
        assert "核心创新点`、`局限性`、`未来展望`指向论文明确陈述的完整、简洁 proposition" in prompt
        assert "主要研究/涉及/应用于/探索/属于等方向标签由程序" in prompt
        assert "关系链至少有一个端点" in prompt
        assert "说明内的数学竖线属于正文并原样保留" in prompt
        assert "旧式“叙述节点 + 拆分边”不再生成" in prompt
        assert "必须输出 4 组三元组" not in prompt
    assert "主要适用于一维局域格点模型" not in standalone
    assert "作者明确指出长时间演化的计算成本较高" in standalone
    assert "\n   4. 不得补充论文未提及的事实" in combined
    assert "\n   6. 每个事实段落或事实列表项末尾" in combined


def test_agent_semantic_protocol_scopes_paper_subject_predicates():
    protocol = module.agent_paper_semantic_protocol()
    subject = protocol["paper_subject_predicates"]
    allowed = set(subject["concept"]) | set(subject["proposition"])
    disallowed = set(subject["disallowed"])

    assert protocol["contract"] == module.PAPER_SEMANTIC_CONTRACT_VERSION
    assert set(subject["concept"]) == module.PAPER_SUBJECT_CONCEPT_PREDICATES
    assert set(subject["proposition"]) == module.PROPOSITION_PREDICATES
    assert allowed.isdisjoint(disallowed)
    assert allowed | disallowed == module.SEMANTIC_PREDICATES
    assert set(protocol["concept_relation_predicates"]) == (
        module.CONCEPT_RELATION_PREDICATES
    )
    assert set(protocol["program_generated_predicates"]) == (
        module.PROGRAM_GENERATED_PREDICATES
    )
    assert module.PROGRAM_GENERATED_PREDICATES <= disallowed
    assert "涉及" in disallowed and "基于" in disallowed


def test_agent_semantic_protocol_example_parses_with_shared_parser():
    import graph_ingest

    protocol = module.agent_paper_semantic_protocol()
    sections, diagnostics = graph_ingest.parse_semantic_sections(protocol["example"])
    assert protocol["format"]["section_headers"] == ["三元组:", "概念说明:"]
    assert protocol["format"]["triple_line"] == "主体 | 谓词 | 客体"
    assert protocol["format"]["gloss_line"] == "概念名 | 一句文档局部说明"
    assert diagnostics["triple_section_present"]
    assert diagnostics["semantic_triple_count"] == 1
    assert not diagnostics["malformed_triple_lines"]
    assert not diagnostics["malformed_gloss_lines"]
    assert sections["三元组"] == ["本论文 | 核心方法 | 规范概念名"]
    assert len(sections["概念说明"]) == 1


def test_paper_wiki_claim_rules_are_shared_by_prompt_adapters():
    skeleton = "sources:\n  - academic/raw/example/paper.md\n"
    prompts = [
        module.build_wiki_prompt("# Example", skeleton),
        module.build_agent_wiki_slots_prompt(Path("/tmp/paper.md"), skeleton),
        module.build_api_paper_workspace_prompt(
            "# Example", Path("/tmp/paper.md"), skeleton, {},
        ),
    ]
    for prompt in prompts:
        for rule in module.PAPER_WIKI_CLAIM_RULES:
            assert rule in prompt
        for part in ("单读这一节", "固定量", "单步与总成本", "已核对且有助查阅", "勿从解析行号推造"):
            assert part in prompt
    # Standalone semantic API and structured Agent handoffs must not lose the
    # qualifications preserved by the Wiki-producing adapters above.
    semantic = module.build_slots_prompt("# Example")
    agent_rules = module.agent_paper_semantic_protocol()["rules"]
    for rule in module.PAPER_CLAIM_QUALIFICATION_RULES:
        assert rule in semantic
        assert rule in agent_rules


def test_bibliographic_review_merges_and_rejects_german_institutions():
    bibliography = {
        "title": "Pyrochlore S=1/2 quantum spin liquid",
        "authors": ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"],
        "year": "2011",
        "venue": "Phys. Rev. B 84, 100406 (2011)",
        "doi": "10.1103/PhysRevB.84.100406",
        "arxiv_id": "",
        "evidence": {"year": "pdf_first_page.published", "venue": "doi_aps"},
    }
    md_text = """# Pyrochlore S=1/2 quantum spin liquid

Johannes Reuther, Ronny Thomale, Simon Trebst

Institutfur Theorie der Kondensierten Materie, Karlsruhe Institute of Technology

Phys. Rev. B 84, 100406 (2011)

DOI: 10.1103/PhysRevB.84.100406
"""
    candidates = module.build_bibliographic_candidates(bibliography, md_text)
    assert "Institutfur Theorie" in candidates["authors"]
    review = {
        "doc_type": "paper",
        "review_status": "corrected",
        "bibliographic": {
            "title": {"value": "Pyrochlore S=1/2 quantum spin liquid", "evidence": "paper.md#L1", "status": "corrected"},
            "authors": {
                "value": ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"],
                "evidence": "paper.md#L3",
                "rejected": ["Institutfur Theorie", "Kondensierten Materie"],
                "status": "corrected",
            },
            "year": {"value": "2011", "evidence": "paper.md#L7", "kind": "published", "status": "confirmed"},
            "venue": {"value": "Phys. Rev. B 84, 100406 (2011)", "evidence": "doi_aps", "status": "confirmed"},
            "doi": {"value": "10.1103/PhysRevB.84.100406", "evidence": "paper.md#L9", "status": "confirmed"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [],
        "review_notes": [],
    }
    merged = module.merge_bibliographic_review(bibliography, review)
    assert merged["authors"] == ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"]
    assert "Institutfur Theorie" in merged["authors_rejected"]
    assert merged["review"]["locked"] is True


def test_bibliographic_normalization_moves_external_affiliation_and_locks_ids():
    review = {
        "bibliographic": {
            "authors": {
                "value": ["Alice Example"],
                "rejected": ["Example University"],
            },
        },
        "review_notes": [],
    }
    candidates = {
        "authors": ["Alice Example"],
        "doi": ["10.1234/example"],
        "arxiv_id": ["2401.01234"],
    }
    changes = module.normalize_bibliographic_review(review, candidates)
    bib = review["bibliographic"]
    assert bib["authors"]["rejected"] == []
    assert "Example University" in review["review_notes"][0]
    assert bib["doi"]["value"] == "10.1234/example"
    assert bib["arxiv_id"]["value"] == "2401.01234"
    assert len(changes) == 3


def test_bibliographic_normalization_preserves_explicit_empty_identifier_decision():
    review = {
        "bibliographic": {
            "authors": {"value": ["Alice Example"], "rejected": []},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "review_notes": [],
    }
    candidates = {
        "authors": ["Alice Example"],
        "doi": ["10.1234/cited-work"],
        "arxiv_id": ["1605.01735"],
    }
    changes = module.normalize_bibliographic_review(review, candidates)
    assert review["bibliographic"]["doi"]["value"] == ""
    assert review["bibliographic"]["arxiv_id"]["value"] == ""
    assert changes == []


def _candidate_id_decision(catalog, *, title_id=None):
    fields = catalog["fields"]
    only = lambda field: fields[field][0]["id"] if fields[field] else ""
    selected_title = title_id or only("title")
    return {
        "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
        "doc_type": "paper",
        "review_status": "clean",
        "selections": {
            "title": {"candidate_id": selected_title, "status": "confirmed"},
            "authors": {
                "accepted_ids": [item["id"] for item in fields["authors"]],
                "rejected_ids": [],
                "proposed": [],
                "status": "confirmed",
            },
            "year": {"candidate_id": only("year"), "kind": "published", "status": "confirmed"},
            "venue": {
                "candidate_id": only("venue"),
                "status": "confirmed" if fields["venue"] else "ambiguous",
            },
            "doi": {
                "candidate_id": only("doi"),
                "status": "confirmed" if fields["doi"] else "ambiguous",
            },
            "arxiv_id": {
                "candidate_id": only("arxiv_id"),
                "status": "confirmed" if fields["arxiv_id"] else "ambiguous",
            },
        },
        "conflicts": [],
        "review_notes": [],
    }


def test_candidate_id_catalog_compiles_without_free_form_values():
    bibliography = {
        "title": "Stable Paper",
        "authors": ["Alice Example", "Example University"],
        "year": "2024",
        "doi": "10.1234/stable",
        "evidence": {"year": "pdf_first_page.published"},
    }
    candidates = {
        "title": ["Stable Paper"],
        "authors": ["Alice Example", "Example University"],
        "year": ["2024"], "venue": [], "doi": ["10.1234/stable"], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(
        candidates, bibliography, "# Stable Paper\n\nAlice Example\n",
    )
    decision = _candidate_id_decision(catalog)
    decision["selections"]["authors"]["accepted_ids"] = ["author-01"]
    decision["selections"]["authors"]["rejected_ids"] = ["author-02"]
    review = module.compile_bibliographic_decision(decision, catalog)
    assert review["bibliographic"]["authors"]["value"] == ["Alice Example"]
    assert review["bibliographic"]["authors"]["rejected"] == ["Example University"]
    assert review["bibliographic"]["doi"]["value"] == "10.1234/stable"

    invalid = _candidate_id_decision(catalog, title_id="title-99")
    try:
        module.compile_bibliographic_decision(invalid, catalog)
    except ValueError as exc:
        assert "未知 candidate_id" in str(exc)
    else:
        raise AssertionError("unknown candidate IDs must be rejected")


def test_candidate_author_provider_rejection_does_not_reject_accepted_person():
    import copy
    text = "# Stable Paper\n\nAlice Example\n"
    candidates = {
        "title": ["Stable Paper"], "authors": ["Alice Example", "Example University"],
        "year": ["2024"], "venue": [], "doi": [], "arxiv_id": [],
        "candidate_records": {"authors": [
            {"value": "Alice Example", "evidence": "pdf_layout_front_matter.page1.block1"},
        ]},
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, text)
    records = catalog["fields"]["authors"]
    alice = [item["id"] for item in records if item["value"] == "Alice Example"]
    assert len(alice) == 2
    excluded = next(item["id"] for item in records if item["value"] == "Example University")
    decision = _candidate_id_decision(catalog)
    decision["selections"]["authors"].update(accepted_ids=[alice[0]], rejected_ids=[alice[1], excluded])
    before = copy.deepcopy((decision, catalog))
    review = module.compile_bibliographic_decision(decision, catalog, text)
    assert review["bibliographic"]["authors"]["value"] == ["Alice Example"]
    assert review["bibliographic"]["authors"]["rejected"] == ["Example University"]
    assert "pdf_layout_front_matter.page1.block1" in review["bibliographic"]["authors"]["evidence"]
    assert alice[1] in review["review_notes"][-1]
    assert (decision, catalog) == before
    assert module.validate_bibliographic_review(review, candidates, text) == []

    # A real same-ID conflict still fails before name-level compilation.
    decision["selections"]["authors"]["rejected_ids"].append(alice[0])
    try:
        module.compile_bibliographic_decision(decision, catalog, text)
    except ValueError as exc:
        assert "同时接受和拒绝" in str(exc)
    else:
        raise AssertionError("same-ID contradiction must remain blocked")

    # Free-form reviews do not get this candidate-record interpretation.
    review["bibliographic"]["authors"]["rejected"].append("Alice Example")
    assert "authors 不能同时出现在 value 和 rejected" in module.validate_bibliographic_review(review, candidates, text)


def test_candidate_author_rejection_keeps_distinct_spellings_and_proposal_conflicts():
    text = "# Stable Paper\n\nAlice Example, Alice Examples\n"
    candidates = {"title": ["Stable Paper"], "authors": ["Alice Example", "Alice Examples"],
                  "year": ["2024"], "venue": [], "doi": [], "arxiv_id": []}
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, text)
    decision = _candidate_id_decision(catalog)
    decision["selections"]["authors"].update(accepted_ids=["author-01"], rejected_ids=["author-02"])
    review = module.compile_bibliographic_decision(decision, catalog, text)
    assert review["bibliographic"]["authors"]["rejected"] == ["Alice Examples"]
    assert review["review_notes"] == []
    decision["review_status"] = "corrected"
    decision["selections"]["authors"].update(accepted_ids=[], rejected_ids=["author-01"],
        proposed=[{"value": "Alice Example", "evidence": "paper.md#L3"}], status="corrected")
    review = module.compile_bibliographic_decision(decision, catalog, text)
    diagnostics = module.validate_bibliographic_review(review, candidates, text)
    assert "authors 不能同时出现在 value 和 rejected" in diagnostics
    assert any("Alice Example" in error and "author-01" in error for error in diagnostics)


def test_candidate_id_v2_compiles_evidence_bound_author_proposals():
    md_text = """# Paper

## OPEN ACCESS

Alice Example<sup>1</sup>, Bob Builder<sup>2</sup> and Carol Researcher<sup>3</sup>
"""
    candidates = {
        "title": ["Paper"], "authors": ["Alice Example, Bob Builder, Carol Researcher"],
        "year": ["2024"], "venue": [], "doi": [], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, md_text)
    decision = _candidate_id_decision(catalog)
    decision["review_status"] = "corrected"
    decision["selections"]["authors"] = {
        "accepted_ids": [],
        "rejected_ids": ["author-01"],
        "proposed": [
            {"value": "Alice Example", "evidence": "paper.md#L5"},
            {"value": "Bob Builder", "evidence": "paper.md#L5"},
            {"value": "Carol Researcher", "evidence": "paper.md#L5"},
        ],
        "status": "corrected",
    }
    review = module.compile_bibliographic_decision(decision, catalog, md_text)
    assert review["bibliographic"]["authors"]["value"] == [
        "Alice Example", "Bob Builder", "Carol Researcher",
    ]
    assert module.validate_bibliographic_review(review, candidates, md_text) == []


def test_candidate_id_v2_rejects_unverified_or_compound_author_proposals():
    md_text = "# Paper\n\nAlice Example and Bob Builder\n"
    candidates = {
        "title": ["Paper"], "authors": [], "year": ["2024"],
        "venue": [], "doi": [], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, md_text)
    for proposal, expected in [
        ({"value": "Made Up Person", "evidence": "paper.md#L3"}, "未在"),
        ({"value": "Alice Example and Bob Builder", "evidence": "paper.md#L3"}, "multiple authors"),
        ({"value": "Alice Example, Bob Builder", "evidence": "paper.md#L3"}, "multiple authors"),
        ({"value": "Alice Example", "evidence": "paper.md#L41"}, "前 40 行"),
    ]:
        decision = _candidate_id_decision(catalog)
        decision["review_status"] = "corrected"
        decision["selections"]["authors"] = {
            "accepted_ids": [], "rejected_ids": [], "proposed": [proposal],
            "status": "corrected",
        }
        try:
            module.compile_bibliographic_decision(decision, catalog, md_text)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError("invalid evidence-bound author proposal must be rejected")

    decision = _candidate_id_decision(catalog)
    decision["review_status"] = "corrected"
    decision["selections"]["authors"] = {
        "accepted_ids": [], "rejected_ids": [],
        "proposed": [
            {"value": "Bob Builder", "evidence": "paper.md#L3"},
            {"value": "Alice Example", "evidence": "paper.md#L3"},
        ],
        "status": "corrected",
    }
    try:
        module.compile_bibliographic_decision(decision, catalog, md_text)
    except ValueError as exc:
        assert "顺序" in str(exc)
    else:
        raise AssertionError("out-of-order author proposals must be rejected")


def test_bibliographic_validation_rejects_compound_candidate_selected_as_one_author():
    md_text = "# Paper\n\nAlice Example, Bob Builder, Carol Researcher\n"
    candidates = {
        "title": ["Paper"], "authors": ["Alice Example, Bob Builder, Carol Researcher"],
        "year": ["2024"], "venue": [], "doi": [], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, md_text)
    decision = _candidate_id_decision(catalog)
    review = module.compile_bibliographic_decision(decision, catalog, md_text)
    errors = module.validate_bibliographic_review(review, candidates, md_text)
    assert any("不是单一人物" in error for error in errors)


def test_bibliographic_worker_manual_required_hands_off_to_agent():
    bibliography = {"title": "Paper", "authors": [], "year": "2024"}
    candidates = {
        "doc_type": "paper", "title": ["Paper"], "authors": [], "year": ["2024"],
        "venue": [], "doi": [], "arxiv_id": [], "evidence": {},
        "first_page_evidence": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, bibliography, "# Paper\n")
    decision = _candidate_id_decision(catalog)
    decision["review_status"] = "manual_required"
    decision["selections"]["authors"] = {
        "accepted_ids": [], "rejected_ids": [], "proposed": [], "status": "ambiguous",
    }
    originals = module.REPO, module.build_bibliographic_candidates, module.call_json
    with tempfile.TemporaryDirectory() as directory:
        module.REPO = Path(directory)
        module.build_bibliographic_candidates = lambda *_args: candidates
        module.call_json = lambda *_args, **_kwargs: {
            "ok": True, "parsed": decision, "history": [{"attempt": 1}],
        }
        try:
            result = module.review_bibliographic_metadata(
                bibliography, "# Paper\n", "txn-manual")
        finally:
            module.REPO, module.build_bibliographic_candidates, module.call_json = originals
    assert result["status"] == "agent_required"
    assert "candidate-id-v2" in result["agent_prompt"]
    assert result["decision"]["review_status"] == "manual_required"
    assert result["worker"]["api_called"] is True


def test_empty_optional_catalog_is_compiled_by_program():
    candidates = {
        "title": ["Stable Paper"], "authors": ["Alice Example"], "year": ["2024"],
        "venue": [], "doi": [], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, "# Stable Paper\n")
    decision = _candidate_id_decision(catalog)
    for field in ("venue", "doi", "arxiv_id"):
        decision["selections"][field]["status"] = "confirmed"
    review = module.compile_bibliographic_decision(decision, catalog)
    for field in ("venue", "doi", "arxiv_id"):
        assert review["bibliographic"][field] == {
            "value": "", "evidence": "", "status": "ambiguous",
        }


def test_empty_selection_with_candidates_still_requires_ambiguous_status():
    candidates = {
        "title": ["Stable Paper"], "authors": ["Alice Example"], "year": ["2024"],
        "venue": ["ICLR 2024"], "doi": [], "arxiv_id": [],
    }
    catalog = module.build_bibliographic_candidate_catalog(candidates, {}, "# Stable Paper\n")
    decision = _candidate_id_decision(catalog)
    decision["selections"]["venue"] = {"candidate_id": "", "status": "confirmed"}
    try:
        module.compile_bibliographic_decision(decision, catalog)
    except ValueError as exc:
        assert "venue 未选择 candidate_id" in str(exc)
    else:
        raise AssertionError("non-empty candidate catalogs still require an explicit decision")


def test_bibliographic_fast_path_skips_worker_call():
    bibliography = {
        "title": "Stable Paper", "authors": ["Alice Example"], "year": "2024",
        "venue": "Journal of Stable Results", "doi": "10.1234/stable", "arxiv_id": "",
        "evidence": {
            "title": "pdf_metadata.title", "authors": "pdf_metadata.author",
            "year": "pdf_first_page.published", "venue": "pdf_first_page",
        },
        "first_page_evidence": [
            "Journal of Stable Results. Published 1 January 2024. DOI 10.1234/stable",
        ],
    }
    candidates = {
        "doc_type": "paper", "title": ["Stable Paper"], "authors": ["Alice Example"],
        "year": ["2024"], "venue": ["Journal of Stable Results"],
        "doi": ["10.1234/stable"], "arxiv_id": [], "evidence": {},
        "first_page_evidence": bibliography["first_page_evidence"],
    }
    md_text = (
        "# Stable Paper\n\nAlice Example\n\nJournal of Stable Results. "
        "Published 1 January 2024. DOI 10.1234/stable\n\n## Abstract\nBody.\n"
    )
    originals = module.build_bibliographic_candidates, module.call_json
    module.build_bibliographic_candidates = lambda *_args: candidates
    module.call_json = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("deterministic fast path must not call worker"))
    try:
        result = module.review_bibliographic_metadata(
            bibliography, md_text, "txn-fast")
    finally:
        module.build_bibliographic_candidates, module.call_json = originals
    assert result["ok"] is True
    assert result["worker"]["skipped"] is True
    assert result["worker"]["skip_reason"] == "deterministic_fast_path"
    assert result["worker"]["api_called"] is False


def test_bibliographic_front_matter_without_pdf_authors_requires_semantic_workspace():
    bibliography = {
        "title": "Stable Paper", "authors": [], "year": "2024",
        "venue": "Journal", "doi": "10.1234/stable", "arxiv_id": "",
        "evidence": {"title": "pdf_metadata.title", "year": "pdf_first_page.published"},
    }
    md_text = "# Stable Paper\n\nAlice Example, Bob Example\n\n## Abstract\nBody text.\n"
    original_call, original_mode = module.call_json, module.ingest_mode
    module.call_json = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("combined workspace preparation must not call the old bibliography worker"))
    module.ingest_mode = lambda: "api"
    try:
        result = module.review_bibliographic_metadata(
            bibliography, md_text, "txn-front-matter-fast", agent_workspace=True)
    finally:
        module.call_json, module.ingest_mode = original_call, original_mode
    assert result["status"] == "prepared"
    assert result["worker"]["skip_reason"] == "single_api_workspace"
    assert result["worker"]["api_called"] is False


def test_bibliographic_multiple_h1_layout_requires_semantic_workspace():
    bibliography = {
        "title": "Stable Paper", "authors": ["Alice Example"], "year": "2024",
        "venue": "Journal of Stable Results", "doi": "10.1234/stable",
        "evidence": {
            "title": "pdf_metadata.title", "authors": "pdf_metadata.author",
            "year": "pdf_first_page.published", "venue": "pdf_first_page",
        },
        "first_page_evidence": [
            "Journal of Stable Results. Published 2024. DOI 10.1234/stable",
        ],
    }
    md_text = (
        "# Journal of Stable Results\n\n# Stable Paper\n\nAlice Example\n\n"
        "Published 2024. DOI 10.1234/stable\n"
    )
    original_call, original_mode = module.call_json, module.ingest_mode
    module.call_json = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("old bibliography worker must not run"))
    module.ingest_mode = lambda: "api"
    try:
        result = module.review_bibliographic_metadata(
            bibliography, md_text, "txn-multiple-h1", agent_workspace=True,
        )
    finally:
        module.call_json, module.ingest_mode = original_call, original_mode
    assert result["status"] == "prepared"
    assert result["worker"]["skip_reason"] == "single_api_workspace"


def test_bibliographic_fragmented_author_requires_semantic_workspace():
    bibliography = {
        "title": "Stable Paper", "authors": ["Zi Yang"], "year": "2024",
        "venue": "Journal of Stable Results", "doi": "10.1234/stable",
        "evidence": {
            "title": "pdf_metadata.title", "authors": "pdf_metadata.author",
            "year": "pdf_first_page.published", "venue": "pdf_first_page",
        },
        "first_page_evidence": [
            "Journal of Stable Results. Published 2024. DOI 10.1234/stable",
        ],
    }
    md_text = (
        "# Stable Paper\n\nZi Yang Meng\n\nJournal of Stable Results. "
        "Published 2024. DOI 10.1234/stable\n"
    )
    original_call, original_mode = module.call_json, module.ingest_mode
    module.call_json = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("old bibliography worker must not run"))
    module.ingest_mode = lambda: "api"
    try:
        result = module.review_bibliographic_metadata(
            bibliography, md_text, "txn-fragmented-author", agent_workspace=True,
        )
    finally:
        module.call_json, module.ingest_mode = original_call, original_mode
    assert result["status"] == "prepared"


def test_reference_only_identifier_is_not_a_self_bibliography_candidate():
    md_text = (
        "# Stable Paper\n\nAlice Example\n\n## Abstract\nNo self identifier.\n\n"
        "[1] Cited Work. doi:10.9999/cited-only\n"
    )
    candidates = module.build_bibliographic_candidates(
        {"title": "Stable Paper", "authors": ["Alice Example"]}, md_text,
    )
    assert candidates["doi"] == []


def test_bibliographic_review_view_stops_before_abstract_body():
    md_text = (
        "# Stable Paper\n\nAlice Example, Bob Example\n\n"
        "## Abstract\n" + "unrelated abstract sentence " * 300
        + "\nPublished 1 January 2024\n"
    )
    title_view, evidence_view = module._paper_md_review_view(md_text)
    assert "Alice Example" in title_view
    assert "unrelated abstract sentence" not in title_view
    assert "Published 1 January 2024" in evidence_view


def test_bibliographic_worker_cache_prevents_resume_recall():
    with tempfile.TemporaryDirectory() as directory:
        bibliography = {
            "title": "Stable Paper", "authors": ["Alice Example"], "year": "2024",
            "doi": "10.1234/stable", "evidence": {"year": "pdf_first_page.published"},
        }
        candidates = {
            "doc_type": "paper", "title": ["Stable Paper", "Stable Paper Extended"],
            "authors": ["Alice Example"], "year": ["2024"], "venue": [],
            "doi": ["10.1234/stable"], "arxiv_id": [], "evidence": {},
            "first_page_evidence": [],
        }
        original_repo = module.REPO
        original_candidates = module.build_bibliographic_candidates
        original_call = module.call_json
        calls = []
        module.REPO = Path(directory)
        module.build_bibliographic_candidates = lambda *_args: candidates

        def worker(prompt, schema, **_kwargs):
            catalog = module.build_bibliographic_candidate_catalog(
                candidates, bibliography, "# Stable Paper\n\nAlice Example\n",
            )
            decision = _candidate_id_decision(catalog)
            calls.append(prompt)
            return {"ok": True, "parsed": decision, "history": [{"attempt": 1}]}

        module.call_json = worker
        try:
            first = module.review_bibliographic_metadata(
                bibliography, "# Stable Paper\n\nAlice Example\n", "txn-cache")
            module.call_json = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("cache hit must not recall worker"))
            second = module.review_bibliographic_metadata(
                bibliography, "# Stable Paper\n\nAlice Example\n", "txn-cache")
        finally:
            module.REPO = original_repo
            module.build_bibliographic_candidates = original_candidates
            module.call_json = original_call
    assert first["ok"] is True and first["worker"]["api_called"] is True
    assert second["ok"] is True and second["worker"]["cache_hit"] is True
    assert second["worker"]["api_called"] is False
    assert len(calls) == 1


def test_validate_bibliographic_review_rejects_invented_author():
    bibliography = {
        "title": "Pyrochlore S=1/2 quantum spin liquid",
        "authors": ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"],
        "year": "2011",
        "venue": "Phys. Rev. B 84, 100406 (2011)",
        "doi": "10.1103/PhysRevB.84.100406",
        "arxiv_id": "",
        "evidence": {},
    }
    md_text = """# Pyrochlore S=1/2 quantum spin liquid

Johannes Reuther, Ronny Thomale, Simon Trebst

Institutfur Theorie der Kondensierten Materie, Karlsruhe Institute of Technology

Phys. Rev. B 84, 100406 (2011)

DOI: 10.1103/PhysRevB.84.100406
"""
    candidates = module.build_bibliographic_candidates(bibliography, md_text)
    review = {
        "doc_type": "paper",
        "review_status": "corrected",
        "bibliographic": {
            "title": {"value": "Pyrochlore S=1/2 quantum spin liquid", "evidence": "paper.md#L1", "status": "confirmed"},
            "authors": {
                "value": ["Johannes Reuther", "Made Up Person", "Simon Trebst"],
                "evidence": "paper.md#L3",
                "rejected": [],
                "status": "corrected",
            },
            "year": {"value": "2011", "evidence": "paper.md#L7", "kind": "published", "status": "confirmed"},
            "venue": {"value": "Phys. Rev. B 84, 100406 (2011)", "evidence": "doi_aps", "status": "confirmed"},
            "doi": {"value": "10.1103/PhysRevB.84.100406", "evidence": "paper.md#L9", "status": "confirmed"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [],
        "review_notes": [],
    }
    errors = module.validate_bibliographic_review(review, candidates)
    assert any("authors" in error and "候选之外" in error for error in errors)


def test_validate_bibliographic_review_accepts_evidence_bound_affiliation_rejections():
    affiliation = "Foundation Model Research Center, Institute of Automation, CAS"
    md_text = f"# Paper\n\nAlice, Bob\n\n{affiliation}\n"
    candidates = {
        "title": ["Paper"], "authors": ["Alice", "Bob"], "year": [],
        "venue": [], "doi": [], "arxiv_id": [],
    }
    review = {
        "doc_type": "paper", "review_status": "clean",
        "bibliographic": {
            "title": {"value": "Paper", "evidence": "paper.md#L1", "status": "confirmed"},
            "authors": {
                "value": ["Alice", "Bob"], "evidence": "paper.md#L3, paper.md#L5",
                "rejected": [affiliation], "status": "confirmed",
            },
            "year": {"value": "", "evidence": "", "kind": "unknown", "status": "ambiguous"},
            "venue": {"value": "", "evidence": "", "status": "ambiguous"},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [], "review_notes": [],
    }
    assert module.validate_bibliographic_review(review, candidates, md_text) == []
    review["bibliographic"]["authors"]["rejected"] = ["Invented Institute"]
    errors = module.validate_bibliographic_review(review, candidates, md_text)
    assert any("rejected 包含" in error for error in errors)


def test_resume_stored_bibliographic_validation_error_without_model_call():
    affiliation = "Foundation Model Research Center, Institute of Automation, CAS"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract_dir = root / "temp/inbox-extract/txn"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text(
            f"# Paper\n\nAlice, Bob\n\n{affiliation}\n", encoding="utf-8",
        )
        candidates = {
            "title": ["Paper"], "authors": ["Alice", "Bob"], "year": ["2025"],
            "venue": [], "doi": [], "arxiv_id": [],
        }
        review = {
            "doc_type": "paper", "review_status": "clean",
            "bibliographic": {
                "title": {"value": "Paper", "evidence": "paper.md#L1", "status": "confirmed"},
                "authors": {
                    "value": ["Alice", "Bob"], "evidence": "paper.md#L3, paper.md#L5",
                    "rejected": [affiliation], "status": "confirmed",
                },
                "year": {"value": "2025", "evidence": "candidate", "kind": "published", "status": "confirmed"},
                "venue": {"value": "", "evidence": "", "status": "ambiguous"},
                "doi": {"value": "", "evidence": "", "status": "ambiguous"},
                "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
            },
            "conflicts": [], "review_notes": [],
        }
        state = {
            "status": "bibliographic_review_required",
            "extract_dir": "temp/inbox-extract/txn",
            "bibliographic_meta": {},
            "bibliographic_review_required": True,
            "bibliographic_review": {
                "status": "validation_error", "review": review, "candidates": candidates,
            },
            "errors": ["old validation error"],
            "next_action": "repair_bibliographic_review_then_resume",
            "retryable": False,
        }
        old_repo = module.REPO
        module.REPO = root
        try:
            assert module._resume_bibliographic_review(state)
        finally:
            module.REPO = old_repo
        assert state["status"] == "write_wiki"
        assert state["bibliographic_review"]["status"] == "ok"
        assert state["bibliographic_review_required"] is False
        assert state["errors"] == []
        assert "next_action" not in state
        assert "retryable" not in state


def test_resume_candidate_id_decision_compiles_and_caches_without_worker():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract_dir = root / "temp/inbox-extract/txn-id"
        extract_dir.mkdir(parents=True)
        md_text = "# Paper\n\nAlice Example\n\nDOI: 10.1234/paper\n"
        (extract_dir / "paper.md").write_text(md_text, encoding="utf-8")
        bibliography = {
            "title": "Paper", "authors": ["Alice Example"], "year": "2025",
            "doi": "10.1234/paper", "evidence": {"year": "pdf_first_page.published"},
        }
        candidates = {
            "title": ["Paper"], "authors": ["Alice Example"], "year": ["2025"],
            "venue": [], "doi": ["10.1234/paper"], "arxiv_id": [],
        }
        catalog = module.build_bibliographic_candidate_catalog(
            candidates, bibliography, md_text,
        )
        decision = _candidate_id_decision(catalog)
        (extract_dir / "bibliographic-review.json").write_text(
            module.json.dumps(decision), encoding="utf-8",
        )
        state = {
            "transaction_id": "txn-id",
            "status": "agent_required",
            "extract_dir": "temp/inbox-extract/txn-id",
            "bibliographic_meta": bibliography,
            "bibliographic_review_required": False,
            "bibliographic_review": {
                "status": "agent_required", "candidates": candidates, "catalog": catalog,
                "input_hash": module._bibliographic_worker_input_hash(catalog, md_text),
                "worker": {"api_called": False},
            },
            "errors": [],
        }
        old_repo = module.REPO
        module.REPO = root
        try:
            assert module._resume_bibliographic_review(state)
        finally:
            module.REPO = old_repo
        assert state["status"] == "write_wiki"
        assert state["bibliographic_meta"]["authors"] == ["Alice Example"]
        assert state["bibliographic_review"]["decision"] == decision
        assert (root / "temp/inbox-state/txn-id-bibliographic-decision.json").is_file()


def test_validate_bibliographic_review_accepts_superscript_equivalent_title():
    candidates = {
        "title": [
            "Featureless quantum spin liquid, <sup>1</sup>-magnetization plateau state, "
            "and thermodynamics of the spin- <sup>1</sup> model"
        ],
        "authors": [], "year": [], "venue": [], "doi": [], "arxiv_id": [],
    }
    review = {
        "doc_type": "paper",
        "review_status": "clean",
        "bibliographic": {
            "title": {
                "value": "Featureless quantum spin liquid, 1-magnetization plateau state, "
                "and thermodynamics of the spin-1 model",
                "evidence": "paper.md#L1", "status": "confirmed",
            },
            "authors": {"value": [], "evidence": "", "rejected": [], "status": "ambiguous"},
            "year": {"value": "", "evidence": "", "kind": "unknown", "status": "ambiguous"},
            "venue": {"value": "", "evidence": "", "status": "ambiguous"},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [], "review_notes": [],
    }
    assert module.validate_bibliographic_review(review, candidates) == []


def test_validate_bibliographic_review_promotes_only_declared_line_evidence():
    md_text = """# 时间矩阵乘积态理论及其应用\\*

彭程 $^{1}$，冉仕举 $^{2}$

Published in Navigation Journal
"""
    candidates = {
        "title": [], "authors": [], "year": [], "venue": [], "doi": [], "arxiv_id": [],
    }
    review = {
        "doc_type": "paper", "review_status": "clean",
        "bibliographic": {
            "title": {"value": "时间矩阵乘积态理论及其应用", "evidence": "paper.md#L1", "status": "confirmed"},
            "authors": {"value": ["彭程", "冉仕举"], "evidence": "paper.md#L3", "rejected": [], "status": "confirmed"},
            "year": {"value": "", "evidence": "", "kind": "unknown", "status": "ambiguous"},
            "venue": {"value": "Navigation Journal", "evidence": "paper.md#L5", "status": "confirmed"},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": [], "review_notes": [],
    }
    assert module.validate_bibliographic_review(review, candidates, md_text) == []
    review["bibliographic"]["authors"]["value"].append("Made Up Person")
    errors = module.validate_bibliographic_review(review, candidates, md_text)
    assert any("Made Up Person" in error for error in errors)


def test_agent_workspace_exposes_first_two_pdf_pages_for_bibliography():
    import fitz

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/inbox-extract/txn-pages"
        extract_dir.mkdir(parents=True)
        paper_md = extract_dir / "paper.md"
        paper_md.write_text("# Complete Paper\n\nAlice Example, Bob Example\n", encoding="utf-8")
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), "Complete Paper\nAlice Example, Bob Example")
        page = document.new_page()
        page.insert_text((72, 72), "Journal of Reliable Metadata 2026")
        document.save(extract_dir / "paper.pdf")
        document.close()
        state = {
            "transaction_id": "txn-pages",
            "extract_dir": "temp/inbox-extract/txn-pages",
            "source": "inbox/paper.pdf",
            "bibliographic_meta": {},
            "errors": [],
        }
        review_result = {
            "catalog": {}, "input_hash": "input-hash", "worker": {},
            "candidates": {}, "review": {}, "decision": None,
        }
        old_repo, old_run = module.REPO, module.run

        def fake_run(command, **_kwargs):
            output = root / command[command.index("--output") + 1]
            output.write_text(
                "---\ntitle: placeholder\nauthors: []\nconfidence: 可追溯\n---\n"
                "# Placeholder\n\n> **作者**： | **发表**：\n",
                encoding="utf-8",
            )

        module.REPO, module.run = root, fake_run
        try:
            module.prepare_agent_workspace_handoff(state, review_result, paper_md)
        finally:
            module.REPO, module.run = old_repo, old_run

        pages_path = extract_dir / "first-two-pages.txt"
        pages_text = pages_path.read_text(encoding="utf-8")
        assert "[PAGE 1]" in pages_text and "Alice Example" in pages_text
        assert "[PAGE 2]" in pages_text and "Journal of Reliable Metadata" in pages_text
        task = state["agent_task"]
        assert task["inputs"][0]["name"] == "source_pdf_first_two_pages"
        assert task["inputs"][0]["read"] == "pages:1-2"
        assert task["inputs"][1]["name"] == "bibliographic_first_two_pages"
        assert all(item["name"] != "bibliographic_candidates" for item in task["inputs"])
        assert task["protocol"]["bibliography"]["contract"] == (
            module.AGENT_BIBLIOGRAPHIC_PROTOCOL
        )
        template = task["protocol"]["bibliography"]["template"]
        assert module.agent_bibliographic_decision_schema(template)
        assert template["bibliographic"]["doi"]["evidence"] == {
            "source": "", "locator": "", "quote": "",
        }
        assert "selection_source" not in task["protocol"]["bibliography"]
        assert task["protocol"]["bibliography"]["priority_evidence"][0][
            "read"
        ] == "pages:1-2"
        assert task["protocol"]["bibliography"]["priority_evidence"][1][
            "path"
        ].endswith("first-two-pages.txt")
        bibliography_protocol = task["protocol"]["bibliography"]
        assert bibliography_protocol["evidence_shape"]["quote_mode"] == (
            "verbatim; preserve Unicode and diacritics"
        )
        assert "contiguously" in bibliography_protocol["value_evidence_policy"][
            "non_empty"
        ]
        assert "ambiguous" in bibliography_protocol["value_evidence_policy"][
            "fragmented_layout"
        ]
        assert "ordinary line breaks" in bibliography_protocol["value_evidence_policy"][
            "fragmented_layout"
        ]
        assert bibliography_protocol["value_evidence_policy"]["empty"] == (
            "every empty field has empty evidence and status ambiguous"
        )
        assert "do not reconstruct text split by PDF layout" not in (
            bibliography_protocol["rule"]
        )
        assert "do not supply missing words" in bibliography_protocol["rule"]
        wiki_protocol = task["protocol"]["wiki"]
        assert wiki_protocol["evidence_format"]["reference"] == "[^r1]"
        assert wiki_protocol["evidence_format"]["definition"] == (
            "[^r1]: academic/raw/references/__agent_locked_paper_id__/paper.md#L1-L3"
        )
        assert wiki_protocol["claim_rules"] == list(module.PAPER_WIKI_CLAIM_RULES)
        assert task["protocol"]["semantics"]["example"] == (
            module.agent_paper_semantic_protocol()["example"]
        )
        assert task["protocol"]["task_version"] == (
            module.AGENT_WORKSPACE_TASK_VERSION
        )
        semantics = task["protocol"]["semantics"]
        assert "predicates" not in semantics
        assert set(semantics["paper_subject_predicates"]["concept"]) == {
            "研究基础", "核心方法", "对比方法",
        }
        assert "主要研究" in semantics["paper_subject_predicates"]["disallowed"]
        assert "发表于" in semantics["program_generated_predicates"]
        assert task["protocol"]["reading_strategy"]["mode"] == "full"
        assert task["protocol"]["reading_strategy"]["source_character_count"] == len(
            paper_md.read_text(encoding="utf-8")
        )
        lookup = task["protocol"]["existing_knowledge_lookup"]
        assert lookup["mode"] == "optional_read_only"
        assert lookup["argv_templates"]["search_hubs"][-1] == "hub"
        assert state["telemetry"]["agent_ingest"]["reading_strategy"] == "full"
        assert state["agent_workspace"]["source_pdf_sha256"]
        assert state["agent_workspace"]["bibliographic_pages_sha256"]
        assert state["agent_workspace"]["bibliography_contract"] == (
            module.AGENT_BIBLIOGRAPHIC_PROTOCOL
        )


def _direct_bibliographic_decision():
    evidence = {
        "source": "paper.md",
        "locator": "L1-L4",
        "quote": (
            "# Direct Evidence Paper\nAlice Example, Bob Builder\n"
            "Journal of Reliable Results 2026\nDOI: 10.1234/direct.1"
        ),
    }
    empty = {"source": "", "locator": "", "quote": ""}
    return {
        "protocol_version": module.AGENT_BIBLIOGRAPHIC_PROTOCOL,
        "doc_type": "paper",
        "review_status": "clean",
        "bibliographic": {
            "title": {"value": "Direct Evidence Paper", "evidence": evidence, "status": "confirmed"},
            "authors": {
                "value": ["Alice Example", "Bob Builder"],
                "evidence": evidence, "rejected": [], "status": "confirmed",
            },
            "year": {
                "value": "2026", "evidence": evidence,
                "kind": "published", "status": "confirmed",
            },
            "venue": {
                "value": "Journal of Reliable Results", "evidence": evidence,
                "status": "confirmed",
            },
            "doi": {
                "value": "10.1234/direct.1", "evidence": evidence,
                "status": "confirmed",
            },
            "arxiv_id": {"value": "", "evidence": empty, "status": "ambiguous"},
        },
        "conflicts": [],
        "review_notes": [],
    }


def test_agent_bibliography_template_and_empty_identifier_canonicalization():
    template = module.agent_bibliographic_decision_template()
    assert module.agent_bibliographic_decision_schema(template)

    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["doi"] = {
        "value": "", "evidence": None, "status": "ambiguous",
    }
    del decision["bibliographic"]["arxiv_id"]
    normalized = module.canonicalize_agent_bibliographic_decision(decision)
    assert normalized is not decision
    assert module.agent_bibliographic_decision_schema(normalized)
    assert normalized["bibliographic"]["doi"]["evidence"] == {
        "source": "", "locator": "", "quote": "",
    }
    assert normalized["bibliographic"]["arxiv_id"] == {
        "value": "",
        "evidence": {"source": "", "locator": "", "quote": ""},
        "status": "ambiguous",
    }

    nonempty = _direct_bibliographic_decision()
    nonempty["bibliographic"]["doi"]["evidence"] = None
    assert not module.agent_bibliographic_decision_schema(
        module.canonicalize_agent_bibliographic_decision(nonempty)
    )


def test_agent_bibliography_compiles_direct_evidence_without_candidate_whitelist():
    md_text = (
        "# Direct Evidence Paper\nAlice Example, Bob Builder\n"
        "Journal of Reliable Results 2026\nDOI: 10.1234/direct.1\n"
    )
    decision = _direct_bibliographic_decision()
    candidates = {field: [] for field in module.BIBLIOGRAPHIC_REVIEW_FIELDS}
    candidates["authors"] = ["Example University", "Example Institute"]
    review = module.compile_agent_bibliographic_decision(
        decision, {"paper.md": md_text}, candidates,
    )
    assert review["bibliographic"]["authors"]["value"] == [
        "Alice Example", "Bob Builder",
    ]
    assert any(
        conflict.get("kind") == "background_candidate_disagreement"
        for conflict in review["conflicts"] if isinstance(conflict, dict)
    )
    assert module.validate_bibliographic_review(
        review, candidates, md_text, enforce_candidate_boundary=False,
    ) == []


def test_agent_bibliography_rejects_quote_outside_declared_locator():
    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["title"]["evidence"] = {
        "source": "paper.md", "locator": "L1", "quote": "Invented Paper",
    }
    try:
        module.compile_agent_bibliographic_decision(
            decision, {"paper.md": "# Direct Evidence Paper\n"}, {},
        )
    except ValueError as exc:
        assert "quote" in str(exc)
    else:
        raise AssertionError("forged evidence quote must be rejected")


def test_agent_bibliography_complete_author_block_keeps_bounded_source_checks():
    decision = _direct_bibliographic_decision()
    md = decision["bibliographic"]["title"]["evidence"]["quote"]
    names = ["Alice Example", "Bob Builder", "Carol Reader", "David Writer", "Eva Scholar"]
    lines = [line for name in names for line in (name, "Example University", "contact@example.org")]
    quote = "\n".join(lines)
    sources = {"paper.md": md, "first-two-pages.txt": quote}
    decision["bibliographic"]["authors"].update({
        "value": names,
        "evidence": {"source": "first-two-pages.txt", "locator": "L1-L15", "quote": quote},
    })
    review = module.compile_agent_bibliographic_decision(decision, sources)
    assert review["bibliographic"]["authors"]["value"] == names
    for field, locator, test_quote in (
        ("title", "L1-L15", quote),
        ("authors", "L1-L41", "\n".join(["Alice Example"] * 41)),
        ("authors", "L1-L15", quote + " Invented Author"),
    ):
        evidence = {"source": "first-two-pages.txt", "locator": locator, "quote": test_quote}
        try:
            module._direct_evidence_text(
                evidence, {"first-two-pages.txt": quote + "\n" + "\n".join(["Alice Example"] * 26)},
                field=field,
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid {field} evidence must remain rejected")


def test_agent_bibliography_preserves_complete_title_across_pdf_line_breaks():
    title = "Direct Evidence Paper: Reliable Methods and Applications"
    quote = "Direct Evidence Paper:\nReliable Methods and\nApplications"
    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["title"] = {
        "value": title,
        "evidence": {"source": "first-two-pages.txt", "locator": "L1-L3", "quote": quote},
        "status": "confirmed",
    }
    sources = {
        "paper.md": (
            "# Direct Evidence Paper\nAlice Example, Bob Builder\n"
            "Journal of Reliable Results 2026\nDOI: 10.1234/direct.1\n"
        ),
        "first-two-pages.txt": quote,
    }
    review = module.compile_agent_bibliographic_decision(decision, sources, {})
    assert review["bibliographic"]["title"]["value"] == title
    assert review["bibliographic"]["title"]["evidence"] == "first-two-pages.txt#L1-L3"


def test_agent_bibliography_rejects_title_joined_across_unrelated_content():
    quote = "Direct Evidence Paper:\nExample University\nReliable Methods and Applications"
    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["title"] = {
        "value": "Direct Evidence Paper: Reliable Methods and Applications",
        "evidence": {"source": "first-two-pages.txt", "locator": "L1-L3", "quote": quote},
        "status": "confirmed",
    }
    sources = {
        "paper.md": (
            "# Direct Evidence Paper\nAlice Example, Bob Builder\n"
            "Journal of Reliable Results 2026\nDOI: 10.1234/direct.1\n"
        ),
        "first-two-pages.txt": quote,
    }
    try:
        module.compile_agent_bibliographic_decision(decision, sources, {})
    except ValueError as exc:
        assert "title 值未逐字出现在 evidence quote" in str(exc)
    else:
        raise AssertionError("unrelated text must not be skipped to reconstruct a title")


def test_agent_bibliography_reports_independent_field_and_author_errors_together():
    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["title"]["value"] = "Wrong title"
    decision["bibliographic"]["authors"]["value"] = ["Wrong author one", "Wrong author two"]
    decision["bibliographic"]["year"]["value"] = "1900"
    decision["bibliographic"]["venue"]["evidence"] = {
        "source": "untrusted.md", "locator": "L1", "quote": "Unknown venue",
    }
    before = json.dumps(decision, sort_keys=True)
    sources = {"paper.md": (
        "# Direct Evidence Paper\nAlice Example, Bob Builder\n"
        "Journal of Reliable Results 2026\nDOI: 10.1234/direct.1\n"
    )}
    try:
        module.compile_agent_bibliographic_decision(decision, sources)
    except ValueError as exc:
        errors = str(exc).splitlines()
        assert len(errors) == 5, errors
        assert any("Wrong title" in error for error in errors)
        assert any("Wrong author one" in error for error in errors)
        assert any("Wrong author two" in error for error in errors)
        assert any("1900" in error for error in errors)
        assert any("venue:" in error and "source" in error for error in errors)
    else:
        raise AssertionError("no partial review may pass with invalid evidence")
    assert json.dumps(decision, sort_keys=True) == before
    review = module.compile_agent_bibliographic_decision(_direct_bibliographic_decision(), sources)
    assert review["bibliographic"]["authors"]["value"] == ["Alice Example", "Bob Builder"]


def test_bibliographic_schema_accepts_descriptive_string_conflicts():
    review = {
        "doc_type": "paper", "review_status": "corrected",
        "bibliographic": {
            "title": {"value": "Paper", "evidence": "paper.md#L1", "status": "confirmed"},
            "authors": {"value": ["Author"], "evidence": "paper.md#L3", "rejected": [], "status": "confirmed"},
            "year": {"value": "2024", "evidence": "paper.md#L5", "kind": "published", "status": "confirmed"},
            "venue": {"value": "Journal", "evidence": "paper.md#L7", "status": "confirmed"},
            "doi": {"value": "", "evidence": "", "status": "ambiguous"},
            "arxiv_id": {"value": "", "evidence": "", "status": "ambiguous"},
        },
        "conflicts": ["Program author candidate contained an affiliation fragment."],
        "review_notes": [],
    }
    assert module.bibliographic_review_schema(review)


def test_bibliographic_evidence_locator_repairs_unique_exact_venue_hit():
    md_text = """# Article title

To cite: 2024 Quantum Sci. Technol. 9 015008

# Quantum Science and Technology
"""
    review = {"bibliographic": {"venue": {
        "value": "Quantum Science and Technology",
        "evidence": "paper.md#L3",
    }}}
    repairs = module.repair_bibliographic_evidence_locators(review, md_text)
    assert review["bibliographic"]["venue"]["evidence"] == "paper.md#L5"
    assert repairs[0]["action"] == "relocate_unique_exact_evidence"


def test_bibliographic_evidence_locator_repairs_unique_multiline_title_hit():
    md_text = """## Machine learning of chaotic characteristics in classical nonlinear dynamics using

## variational quantum circuit

Authors
"""
    title = (
        "Machine learning of chaotic characteristics in classical nonlinear dynamics "
        "using variational quantum circuit"
    )
    review = {"bibliographic": {"title": {
        "value": title,
        "evidence": "paper.md#L1, paper.md#L3",
    }}}
    repairs = module.repair_bibliographic_evidence_locators(review, md_text)
    assert review["bibliographic"]["title"]["evidence"] == "paper.md#L1-L3"
    assert repairs[0]["action"] == "relocate_unique_exact_evidence"


def test_bibliographic_evidence_locator_does_not_repair_repeated_multiline_title():
    title = "A title split across lines"
    md_text = """## A title split
## across lines

## A title split
## across lines
"""
    review = {"bibliographic": {"title": {
        "value": title,
        "evidence": "paper.md#L99",
    }}}
    repairs = module.repair_bibliographic_evidence_locators(review, md_text)
    assert repairs == []
    assert review["bibliographic"]["title"]["evidence"] == "paper.md#L99"


def test_salvage_slots_accepts_split_wrapper_around_valid_triples():
    text = """<<<
SLOTS>>>
本论文 | 核心方法 | 树状张量网络
树状张量网络 | 应用于 | 图像分类
<<<SLOTS>>>"""
    salvaged = module.salvage_slots_without_delimiter(text)
    assert salvaged.splitlines() == [
        "三元组:",
        "本论文 | 核心方法 | 树状张量网络",
        "树状张量网络 | 应用于 | 图像分类",
    ]


def test_salvage_slots_rejects_unstructured_prose_without_section():
    assert module.salvage_slots_without_delimiter(
        "这里是解释。\n本论文 | 核心方法 | 树状张量网络"
    ) == ""


def test_wiki_persists_only_reviewed_identifiers_without_rewriting_body():
    import yaml
    page = "---\ntitle: Demo\ndoi: guessed\narxiv: wrong\n---\n## Content\ndoi: prose\n"
    locked = dict(doi="10.1234/demo.2", arxiv_id="2101.12345v2", review=dict(locked=True, status="clean"))
    apply = module.apply_bibliographic_frontmatter
    updated = apply(page, locked)
    assert updated == apply(updated, locked)
    data = yaml.safe_load(updated.split("---", 2)[1])
    assert data == dict(title="Demo", doi=locked["doi"], arxiv_id=locked["arxiv_id"])
    assert updated.endswith("## Content\ndoi: prose\n")
    for bib in ({}, dict(locked, review={}), dict(locked, review=dict(locked=True, status="manual_required")),
                dict(locked, doi="malformed", arxiv_id="bad")):
        assert yaml.safe_load(apply(page, bib).split("---", 2)[1]) == dict(title="Demo")


def test_apply_bibliographic_frontmatter_overrides_locked_authors():
    markdown = ('---\ntitle: "Demo"\nauthors: ["Wrong A", "Wrong B"]\ndate: 2009\nvenue: ""  # <-- LLM 填\nconfidence: high\n---\n'
                '> **作者**：Wrong A, Wrong B | **发表**：错误期刊\n')
    updated = module.apply_bibliographic_frontmatter(
        markdown, {
            "authors": ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"],
            "year": "2011",
            "venue": "Phys. Rev. B 84, 100406 (2011)",
        })
    assert 'authors: ["Johannes Reuther", "Ronny Thomale", "Simon Trebst"]' in updated
    assert "Wrong A" not in updated.split('---', 2)[1]
    assert "> **作者**：Johannes Reuther、Ronny Thomale、Simon Trebst | **发表**：Phys. Rev. B 84, 100406 (2011)" in updated


def test_apply_bibliographic_frontmatter_inserts_authors_without_control_character():
    markdown = (
        '---\ntitle: "Demo"\ndate: 2021\nvenue: ""\nconfidence: high\n---\n'
        '> **作者**：Pending | **发表**：2021\n'
    )
    updated = module.apply_bibliographic_frontmatter(
        markdown, {"authors": ["Alice Example"], "year": "2021"},
    )
    assert 'authors: ["Alice Example"]\nconfidence: high' in updated
    assert "\x01" not in updated


def test_apply_bibliographic_frontmatter_replaces_markdown_escape_in_title():
    markdown = ('---\ntitle: "时间矩阵乘积态理论及其应用\\*"\ndate: 2019\nvenue: "Demo"\n'
                '---\n# 时间矩阵乘积态理论及其应用\\*\n')
    updated = module.apply_bibliographic_frontmatter(markdown, {
        "title": "时间矩阵乘积态理论及其应用", "year": "2019", "venue": "Demo",
    })
    assert 'title: "时间矩阵乘积态理论及其应用"' in updated
    assert "# 时间矩阵乘积态理论及其应用\n" in updated
    assert "\\*" not in updated


def test_apply_bibliographic_frontmatter_overrides_llm_guess():
    markdown = ('---\ntitle: "Demo"\ndate: 2009\nvenue: ""  # <-- LLM 填\n---\n'
                '> **作者**：A | **发表**：错误期刊\n')
    updated = module.apply_bibliographic_frontmatter(
        markdown, {"year": "2018", "venue": "NAACL-HLT 2018"})
    assert "date: 2018" in updated
    assert 'venue: "NAACL-HLT 2018"' in updated
    assert "2009" not in updated
    assert "LLM 填" not in updated
    assert "**发表**：NAACL-HLT 2018" in updated


def test_salvage_wiki_without_delimiter_requires_complete_structure():
    valid = ("---\ntitle: Demo\n---\n# Demo\n\n## Navigation\nx\n\n"
             "## 研究方向定位\n方向句。[^r1]\n\n## Content\ny\n")
    assert module.salvage_wiki_without_delimiter(valid) == valid.strip()
    assert module.salvage_wiki_without_delimiter("# Demo\n\n## Content\ny") == ""


def test_load_bibliographic_metadata_reuses_archived_source_yaml():
    with tempfile.TemporaryDirectory() as directory:
        raw_dir = Path(directory)
        (raw_dir / "source.yaml").write_text(
            "bibliographic:\n  year: '2018'\n  venue: NAACL-HLT 2018\n", encoding="utf-8")
        result = module.load_bibliographic_metadata(raw_dir)
    assert result["year"] == "2018"
    assert result["venue"] == "NAACL-HLT 2018"


def test_load_bibliographic_metadata_refreshes_derived_candidates_for_locked_record():
    with tempfile.TemporaryDirectory() as directory:
        raw_dir = Path(directory)
        (raw_dir / "paper.pdf").write_bytes(b"pdf")
        (raw_dir / "source.yaml").write_text(
            "bibliographic:\n"
            "  venue: Journal of Physics\n"
            "  doi: ''\n"
            "  review:\n"
            "    locked: true\n"
            "  layout_candidates:\n"
            "    venues:\n"
            "    - value: Journal of Physics\n"
            "      evidence: old-layout\n",
            encoding="utf-8",
        )
        original_extract = module.extract_pdf_bibliography
        module.extract_pdf_bibliography = lambda _path: {
            "venue": "Journal of Physics: Condensed Matter",
            "doi": "10.1088/0953-8984/19/8/083202",
            "front_matter_blocks": [{"text": "fresh layout"}],
            "layout_candidates": {
                "venues": [{
                    "value": "Journal of Physics: Condensed Matter",
                    "evidence": "pdf_layout_front_matter.page1.block1",
                }],
                "dois": [{
                    "value": "10.1088/0953-8984/19/8/083202",
                    "evidence": "pdf_layout_front_matter.page2.block2",
                }],
            },
            "first_page_evidence": ["fresh evidence"],
        }
        try:
            result = module.load_bibliographic_metadata(raw_dir)
        finally:
            module.extract_pdf_bibliography = original_extract
    assert result["venue"] == "Journal of Physics"
    assert result["doi"] == "10.1088/0953-8984/19/8/083202"
    assert result["layout_candidates"]["venues"][0]["value"] == (
        "Journal of Physics: Condensed Matter"
    )
    assert result["layout_candidates"]["dois"][0]["evidence"] == (
        "pdf_layout_front_matter.page2.block2"
    )
    assert result["front_matter_blocks"] == [{"text": "fresh layout"}]
    assert result["first_page_evidence"] == ["fresh evidence"]


def test_inbox_pdf_paths_are_sorted_and_pdf_only():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        inbox = root / "inbox"
        inbox.mkdir()
        (inbox / "zeta.PDF").write_bytes(b"pdf")
        (inbox / "Alpha.pdf").write_bytes(b"pdf")
        (inbox / "notes.txt").write_text("ignore", encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = root
            assert [path.name for path in module.inbox_pdf_paths()] == ["Alpha.pdf", "zeta.PDF"]
        finally:
            module.REPO = original_repo


def test_new_state_for_pdf_uses_relative_source_and_unique_transactions():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        inbox = root / "inbox"
        inbox.mkdir()
        source = inbox / "A Paper.pdf"
        source.write_bytes(b"pdf")
        original_repo = module.REPO
        try:
            module.REPO = root
            state = module.new_state_for_pdf(source)
        finally:
            module.REPO = original_repo
    assert state["source"] == "inbox/A Paper.pdf"
    assert state["status"] == "dedup_check"
    assert state["transaction_id"].endswith("-a-paper")


def test_paper_id_no_authors():
    # 无 Published 信息 → 有效 arxiv 编号 1204.5678 → 2012（提交年）
    md = "# Some Random Title\n\narXiv:1204.5678\n"
    pid = module.generate_paper_id(md)
    assert pid == "paper-2012-some-random-title", f"got {pid}"


def test_paper_id_no_year():
    md = "# Test Paper\n\nJohn Smith\n\nSome journal\n"
    pid = module.generate_paper_id(md)
    assert "0000" in pid, f"got {pid}"


def test_ensure_unique_disambiguates():
    existing = "frias-perez-2022-light-cone-tensor-network"
    original_repo = module.REPO
    with tempfile.TemporaryDirectory() as directory:
        module.REPO = Path(directory)
        page = module.REPO / "academic" / "wiki" / "papers" / f"{existing}.md"
        page.parent.mkdir(parents=True)
        page.write_text("# Existing\n", encoding="utf-8")
        try:
            unique = module.ensure_unique_paper_id(existing)
        finally:
            module.REPO = original_repo
    assert unique == existing + "-2", f"got {unique}"


def test_ensure_unique_passes_new():
    new_id = "nobody-2099-brand-new-slug"
    assert module.ensure_unique_paper_id(new_id) == new_id


def test_slugify_deaccent():
    assert module.slugify("Frías-Pérez") == "frias-perez"
    assert module.slugify("Guifré Vidal") == "guifre-vidal"
    assert module.slugify("  Multiple   Spaces  ") == "multiple-spaces"


def test_title_to_slug_stops_at_four():
    slug = module.title_to_slug("Light cone tensor network and time evolution")
    assert slug == "light-cone-tensor-network", f"got {slug}"


def test_parse_delimited_wiki():
    text = "<<<WIKI>>>\n---\ntitle: Test\n---\n# Test\n<<<SLOTS>>>\n期刊:\nPhys. Rev. B\n"
    wiki = module.parse_delimited(text, module.WIKI_DELIMITER)
    assert "title: Test" in wiki
    # wiki 段截到 SLOTS 之前
    assert "期刊:" not in wiki


def test_parse_delimited_slots():
    text = "<<<WIKI>>>\n# Just wiki\n<<<SLOTS>>>\n期刊:\nPhys. Rev. B\n"
    slots = module.parse_delimited(text, module.SLOTS_DELIMITER)
    assert "期刊:" in slots
    assert "Just wiki" not in slots


def test_parse_delimited_missing():
    wiki = module.parse_delimited("<<<WIKI>>>\n# Just wiki\n", module.WIKI_DELIMITER)
    assert wiki == "# Just wiki"
    slots = module.parse_delimited("<<<WIKI>>>\n# Just wiki\n", module.SLOTS_DELIMITER)
    assert slots == ""


def test_parse_delimited_strips_closing_delimiter():
    text = "<<<WIKI>>>\n# Just wiki\n<<<WIKI>>>\n<<<SLOTS>>>\n期刊:\nPhys. Rev. B\n"
    wiki = module.parse_delimited(text, module.WIKI_DELIMITER)
    assert wiki == "# Just wiki"
    slots = module.parse_delimited(text, module.SLOTS_DELIMITER)
    assert slots == "期刊:\nPhys. Rev. B"


def test_parse_delimited_empty():
    assert module.parse_delimited("", module.WIKI_DELIMITER) == ""


def test_parse_delimited_strips_slash_closing_delimiter():
    text = "<<<WIKI>>>\n# Just wiki\n<<</WIKI>>>\n<<<SLOTS>>>\n期刊:\nPhys. Rev. B\n"
    wiki = module.parse_delimited(text, module.WIKI_DELIMITER)
    assert wiki == "# Just wiki"
    slots = module.parse_delimited(text, module.SLOTS_DELIMITER)
    assert slots == "期刊:\nPhys. Rev. B"


def test_normalize_slots_splits_inline_header():
    text = "期刊: Phys. Rev. B 106\n三元组:\n本论文 | 研究基础 | MPS\n"
    result = module.normalize_slots(text)
    lines = result.splitlines()
    assert "期刊:" in lines
    assert "Phys. Rev. B 106" in lines
    assert "三元组:" in lines
    assert "本论文 | 研究基础 | MPS" in lines


def test_normalize_slots_keeps_free_edges():
    text = "三元组:\nVidal|所属|Caltech\n"
    result = module.normalize_slots(text)
    assert "Vidal|所属|Caltech" in result.splitlines()


def test_normalize_slots_normalizes_predicate_alias():
    text = "三元组:\n本论文 | 用于 | 张量网络\n"
    result = module.normalize_slots(text)
    assert "本论文 | 应用于 | 张量网络" in result.splitlines()


def test_normalize_slots_preserves_alce_proposition_identity():
    proposition = "该基准从流畅性、正确性和引文质量三个维度评估ALCE，并提供端到端可复现实验设置"
    result = module.normalize_slots(
        f"三元组:\n本论文 | 核心创新点 | {proposition}\n"
    )
    assert result.splitlines() == [
        "三元组:", f"本论文 | 核心创新点 | {proposition}",
    ]


def test_normalize_slots_preserves_ragtruth_proposition_identity():
    proposition = "RAGTruth构建近一万八千条响应，覆盖问答、数据到文本写作和新闻摘要任务"
    result = module.normalize_slots(
        f"三元组:\n本论文 | 核心创新点 | {proposition}\n"
    )
    assert result.count("核心创新点") == 1
    assert proposition in result


def test_normalize_slots_wraps_bare_triples_and_drops_protocol_end_marker():
    text = (
        "本论文 | 核心方法 | 多重网格算法multigrid algorithm\n"
        "多重网格算法multigrid algorithm | 改进 | 密度矩阵重整化群\n"
        "<<<END>>>\n"
    )
    result = module.normalize_slots(text)
    assert result.splitlines() == [
        "三元组:",
        "本论文 | 核心方法 | 多重网格算法multigrid algorithm",
        "多重网格算法multigrid algorithm | 改进 | 密度矩阵重整化群",
    ]


def test_graph_parser_recovers_bare_triples_with_structure_diagnostics():
    import graph_ingest

    text = (
        "本论文 | 核心方法 | 多重网格算法\n"
        "多重网格算法 | 改进 | 密度矩阵重整化群\n"
        "<<<END>>>\n"
    )
    sections, diagnostics = graph_ingest.parse_semantic_sections(text)
    assert sections["三元组"] == [
        "本论文 | 核心方法 | 多重网格算法",
        "多重网格算法 | 改进 | 密度矩阵重整化群",
    ]
    assert diagnostics["triple_section_present"] is False
    assert diagnostics["bare_triples_recovered"] == 2
    assert diagnostics["semantic_triple_count"] == 2


def test_normalize_slots_skips_unknown_inline():
    text = "arXiv: 2203.12345\n期刊:\nPRL\n"
    result = module.normalize_slots(text)
    assert "arXiv: 2203.12345" in result.splitlines()


def test_build_wiki_prompt_includes_skeleton():
    prompt = module.build_wiki_prompt("paper text", "skeleton content")
    assert "paper" in prompt and "text" in prompt
    assert "skeleton content" in prompt
    assert "<<<WIKI>>>" in prompt
    assert "<<<SLOTS>>>" not in prompt  # 语义槽移至第二阶段 build_slots_prompt
    assert "对象、条件和比较基准" in prompt
    assert "研究对象、实验设置和适用场景本身不是局限" in prompt
    assert "论文定向摘要" in prompt
    assert "关键证据包" not in prompt
    assert "<<<META>>>" not in prompt


def test_api_paper_context_keeps_full_short_paper_even_when_bounded():
    text = (
        "# Short Paper\n\n## Abstract\nAbstract evidence.\n\n"
        "## Results\nResult evidence.\n\n## Appendix\nAppendix evidence.\n"
    )
    assert module.build_paper_context(text, force_reduced=True) == text


def test_completed_resume_refreshes_only_derived_quality_warnings():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "paper"
        raw_dir.mkdir(parents=True)
        (raw_dir / "paper.md").write_text(
            "# Paper\n\nAlice Example, Bob Example\n", encoding="utf-8",
        )
        state = {
            "status": "completed",
            "transaction_id": "completed-refresh",
            "raw_dir": "academic/raw/references/paper",
            "bibliographic_meta": {
                "title": "Paper", "authors": ["Alice Example", "Bob Example"],
            },
            "quality_status": "degraded",
            "quality_warnings": [{
                "issue": "bibliographic_authors_incomplete", "detail": "stale",
            }],
            "semantic_coverage": {"selected_count": 5},
            "graph_report": {"graph_delta": {
                "subgraph": {"semantic_edges": 5},
                "query_probes": {
                    "boundary_total": 2,
                    "boundary_reachable_within_2": 2,
                    "ambiguous_mentions": 1,
                },
            }},
        }
        original_repo = module.REPO
        original_save = module.inbox_state.save
        saved = []
        try:
            module.REPO = root
            module.inbox_state.save = lambda transaction_id, current: saved.append(
                (transaction_id, list(current.get("quality_warnings", [])))
            )
            result = module.run_one(state, verbose=True)
        finally:
            module.REPO = original_repo
            module.inbox_state.save = original_save
    assert result["quality_status"] == "degraded"
    assert [warning["issue"] for warning in result["quality_warnings"]] == [
        "graph_navigation_ambiguous", "graph_quality_check_unavailable",
    ]
    assert not (root / "cross-domain/graph.db").exists()
    assert saved and saved[-1][0] == "completed-refresh"


def test_legacy_paper_meta_is_audit_only():
    state = {
        "paper_id": "example-2021-paper",
        "raw_dir": "academic/raw/references/example-2021-paper",
        "wiki_path": "academic/wiki/papers/example-2021-paper",
        "bibliographic_meta": {"year": "2021", "doc_type": "paper"},
    }
    module.record_legacy_paper_meta(state, """<<<META>>>
doc_date: 2022
doc_type: document
<<</META>>>
<<<WIKI>>>
# Example
""")
    assert state["paper_id"] == "example-2021-paper"
    assert state["raw_dir"].endswith("example-2021-paper")
    assert "type_mismatch" not in state
    assert "meta_year_corrected" not in state
    audit = state["legacy_meta_audit"]
    assert audit["ignored"] is True
    assert len(audit["mismatches"]) == 2


def test_build_paper_context_keeps_normal_paper_full():
    assert module.build_paper_context("short paper") == "short paper"


def test_build_paper_context_reduces_long_paper_without_path():
    long_md = "# Title\n\n" + ("x" * (module.FULL_TEXT_MAX_CHARS + 1_000))
    reduced = module.build_paper_context(long_md)
    assert len(reduced) < len(long_md)
    assert "fallback" in reduced
    assert "x" * 100 not in reduced, "超预算的单一原文行不得被截断后冒充完整证据"


def test_build_paper_evidence_packet_keeps_abstract_theorems_and_conclusion():
    paper = """# Title

Abstract claim.

Theorem 1: conditional result.

Conclusion.—Qualified conclusion.
"""
    packet = module.build_paper_evidence_packet(paper)
    assert "Abstract claim." in packet
    assert "Theorem 1: conditional result." in packet
    assert "Conclusion.—Qualified conclusion." in packet


def test_build_slots_prompt_references_wiki():
    prompt = module.build_slots_prompt("# Some wiki content")
    assert "Some wiki content" in prompt
    assert "<<<SLOTS>>>" in prompt
    assert "<<<WIKI>>>" in prompt  # 引用已写好的 wiki
    assert "优先使用以下已登记谓词" in prompt
    assert "研究方向也不写入三元组" in prompt
    assert "不得从“关联/构造/表示”自行推导“基于”" in prompt
    assert "研究对象、模型维度、实验设置和适用场景不得标为局限性" in prompt
    assert "<<</SLOTS>>>" in prompt
    assert "不得输出 `<<<END>>>`" in prompt
    assert "<主体 | 谓词 | 客体" not in prompt
    assert "<概念名 | 一句文档局部说明" not in prompt


def test_api_slots_strip_incomplete_closing_marker_prefix():
    captured = {}

    def fake_call(prompt, **kwargs):
        captured["prompt"] = prompt
        return {"ok": True, "status": "ok", "text": (
            "<<<SLOTS>>>\n三元组:\n本论文 | 核心方法 | 张量网络\n"
            "概念说明:\n张量网络 | 本文用于表示量子态。\n<"
        )}

    with tempfile.TemporaryDirectory() as directory:
        original_repo, original_call, original_mode = module.REPO, module.call_text, module.ingest_mode
        module.REPO = Path(directory)
        module.call_text = fake_call
        module.ingest_mode = lambda: "api"
        try:
            state = {
                "extract_dir": "temp/api-slots",
                "wiki_content": "# Paper\n\n## Content\n\n正文。",
                "transaction_id": "api-slots",
            }
            success, message = module.step_write_slots(state)
        finally:
            module.REPO, module.call_text, module.ingest_mode = original_repo, original_call, original_mode
    assert success, message
    assert state["slots_content"].endswith("张量网络 | 本文用于表示量子态。")
    assert state["api_incomplete_slots_closer_stripped"] is True


def test_api_slots_handoff_message_does_not_claim_agent_backend():
    def fake_call(_prompt, **_kwargs):
        return {"ok": False, "status": "agent_required", "prompt": "repair slots"}

    with tempfile.TemporaryDirectory() as directory:
        original_repo, original_call, original_mode = module.REPO, module.call_text, module.ingest_mode
        module.REPO = Path(directory)
        module.call_text = fake_call
        module.ingest_mode = lambda: "api"
        try:
            state = {
                "extract_dir": "temp/api-handoff",
                "wiki_content": "# Paper\n\n## Content\n\n正文。",
                "transaction_id": "api-handoff",
            }
            success, message = module.step_write_slots(state)
        finally:
            module.REPO, module.call_text, module.ingest_mode = original_repo, original_call, original_mode
    assert not success
    assert "API 自动恢复已耗尽" in message
    assert "INGEST_BACKEND=agent" not in message
    assert state["agent_write_to"].endswith("agent-slots.txt")


def test_api_wiki_handoff_message_does_not_claim_agent_backend():
    def fake_call(_prompt, **_kwargs):
        return {"ok": False, "status": "agent_required", "prompt": "repair wiki"}

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "api-wiki-handoff"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text("# Test Paper\n\nAlice Example\n", encoding="utf-8")
        (extract_dir / "skeleton.md").write_text(
            "---\ntitle: Test Paper\ntype: paper-summary\nsources:\n"
            "  - academic/raw/references/test/paper.md\nstatus: final\n---\n",
            encoding="utf-8",
        )
        original_repo, original_call, original_mode = module.REPO, module.call_text, module.ingest_mode
        module.REPO = root
        module.call_text = fake_call
        module.ingest_mode = lambda: "api"
        try:
            state = {
                "extract_dir": "temp/api-wiki-handoff",
                "transaction_id": "api-wiki-handoff",
                "paper_id": "example-2026-test-paper",
                "raw_dir": "academic/raw/references/example-2026-test-paper",
                "wiki_path": "academic/wiki/papers/example-2026-test-paper",
                "bibliographic_meta": {},
            }
            success, message = module.step_write_wiki(state)
        finally:
            module.REPO, module.call_text, module.ingest_mode = original_repo, original_call, original_mode
    assert not success
    assert "API 自动恢复已耗尽" in message
    assert "INGEST_BACKEND=agent" not in message
    assert state["agent_write_to"].endswith("agent-workspace.txt")


def test_paper_materialization_repairs_inline_citation_without_model_rewrite():
    cases = [(backend, wrapper, True) for backend in ("agent", "api")
             for wrapper in ("bare", "bracket", "angle")]
    cases.append(("api", "angle", False))  # New footnote from an actually supplied handle.
    for backend, wrapper, existing in cases:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            extract_dir = root / "temp/paper-inline-citation"
            extract_dir.mkdir(parents=True)
            (extract_dir / "paper.md").write_text("Bell inequalities\nClassical bounds\n", encoding="utf-8")
            raw_path = "academic/raw/references/demo/paper.md"
            address = f"{raw_path}#L{1 if existing else 2}"
            inline = {"bare": address, "bracket": f"[{address}]", "angle": f"<{address}>"}[wrapper]
            reference = "[^r1]" if existing else "[^r2]"
            wiki = (
                f"---\ntitle: Demo\nsources:\n  - {raw_path}\n---\n"
                f"# Demo\n\n## Navigation\n\n贝尔不等式 [^r1]。\n"
                f"\n## 研究方向定位\n\n贝尔不等式的经典界 {inline}。\n"
                f"\n## Content\n\n保持原条件 [^r1]。\n"
                f"\n## Sources\n\n[^r1]: {raw_path}#L1\n"
            )
            slots = "三元组:\n本论文|研究基础|贝尔不等式\n概念说明:\n"
            (extract_dir / "skeleton.md").write_text(wiki, encoding="utf-8")
            (extract_dir / "agent-wiki-slots.txt").write_text(
                f"<<<WIKI>>>\n{wiki}\n<<<SLOTS>>>\n{slots}", encoding="utf-8",
            )
            state = {
                "extract_dir": "temp/paper-inline-citation", "transaction_id": "txn-inline",
                "paper_id": "demo", "raw_dir": "academic/raw/references/demo",
                "wiki_path": "academic/wiki/papers/demo", "bibliographic_meta": {},
                "_awaiting_agent_wiki_slots": True, "api_workspace_initial_attempted": True,
            }
            original_repo, original_mode, original_call = module.REPO, module.ingest_mode, module.call_text
            module.REPO, module.ingest_mode = root, lambda: backend
            def reject_model_call(*_args, **_kwargs):
                raise AssertionError("citation representation must not trigger model rewriting")
            module.call_text = reject_model_call
            try:
                success, message = module.step_write_wiki(state)
                assert success, message
                assert module.step_write_slots(state)[0]
            finally:
                module.REPO, module.ingest_mode, module.call_text = original_repo, original_mode, original_call
            expected = wiki.replace(f"经典界 {inline}。", f"经典界 {reference}。")
            if not existing:
                expected += f"\n{reference}: {address}\n"
            expected = expected.replace(f"  - {raw_path}", f'  - "{raw_path}"').strip()
            assert state["wiki_content"].strip() == expected
            assert state["slots_content"].strip() == slots.strip()
            sections, _definitions = module.wl.parse_wiki_text(state["wiki_content"])
            direction = next(section for section in sections if section.title == "研究方向定位")
            assert direction.raw_citations == (address,)


def _exercise_api_paper_workspace(*, broken_initial=False):
    calls = []
    bibliography = {
        "title": "Stable Paper", "authors": ["Alice Example"], "year": "2024",
        "venue": "Journal of Stable Results", "doi": "10.1234/stable",
        "arxiv_id": "", "evidence": {
            "title": "pdf_metadata.title", "authors": "pdf_metadata.author",
            "year": "pdf_first_page.published", "venue": "pdf_first_page",
        },
    }
    md_text = (
        "# Stable Paper\n\nAlice Example\n\nJournal of Stable Results. "
        "Published 2024. DOI 10.1234/stable\n\n## Abstract\nBody.\n"
    )
    candidates = module.build_bibliographic_candidates(bibliography, md_text)
    catalog = module.build_bibliographic_candidate_catalog(
        candidates, bibliography, md_text,
    )
    decision = _candidate_id_decision(catalog)
    wiki = (
        "---\ntitle: Stable Paper\ntype: paper-summary\ndate: 2024\n"
        "authors: [\"Alice Example\"]\nvenue: \"Journal of Stable Results\"\n"
        "sources:\n  - academic/raw/references/stable/paper.md\nstatus: final\n---\n"
        "# Stable Paper\n\n## Navigation\nSummary. [^r1]\n\n"
        "## 研究方向定位\nStudy stable systems. [^r1]\n\n"
        "## Content\n\n### Result\nBody. [^r1]\n\n"
        "## Sources\n[^r1]: academic/raw/references/stable/paper.md#L1\n"
    )
    slots = "三元组:\n本论文 | 核心方法 | Stable method\n\n概念说明:\nStable method | Method."

    def fake_call(prompt, **kwargs):
        calls.append({"prompt": prompt, **kwargs})
        if broken_initial and len(calls) == 1:
            return {"ok": True, "status": "ok", "history": [{"attempt": 1}],
                    "text": "<<<WIKI>>>\n" + wiki}
        return {
            "ok": True, "status": "ok", "history": [{"attempt": 1}],
            "text": (
                "<<<BIBLIOGRAPHIC>>>\n{\"ignored\": true}\n"
                f"<<<WIKI>>>\n{wiki}\n<<<SLOTS>>>\n{slots}\n"
            ),
        }

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "combined-api"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text(md_text, encoding="utf-8")
        (extract_dir / "skeleton.md").write_text(wiki, encoding="utf-8")
        original_repo, original_call, original_mode = module.REPO, module.call_text, module.ingest_mode
        module.REPO = root
        module.call_text = fake_call
        module.ingest_mode = lambda: "api"
        try:
            state = {
                "status": "write_wiki", "extract_dir": "temp/combined-api",
                "transaction_id": "combined-api", "paper_id": "stable",
                "raw_dir": "academic/raw/references/stable",
                "wiki_path": "academic/wiki/papers/stable",
                "bibliographic_meta": bibliography,
                "bibliographic_review": {
                    "status": "ok", "review": {}, "decision": decision,
                    "candidates": candidates, "catalog": catalog,
                    "input_hash": "combined-input", "worker": {},
                },
            }
            success, message = module.step_write_wiki(state)
            slots_success, slots_message = module.step_write_slots(state)
        finally:
            module.REPO, module.call_text, module.ingest_mode = original_repo, original_call, original_mode
    assert success, message
    assert slots_success, slots_message
    assert len(calls) == (2 if broken_initial else 1)
    if broken_initial:
        assert calls[1]["operation"] == "ingest_content_repair"
        assert state["wiki_retry"] == 1
        assert calls[1]["retries"] == 0 and calls[1]["recovery_limits"] is None
        assert calls[1]["allow_profile_fallback"] is False
        telemetry = state["telemetry"]["api_ingest"]
        assert telemetry["first_pass_validation"]["workspace_protocol"] == "failed"
        assert telemetry["last_validation"]["workspace_protocol"] == "passed"
        assert state["agent_workspace"]["api_worker"]["history"] == [{"attempt": 1}]
        assert state["agent_workspace"]["api_protocol_repair"]["status"] == "applied"
    assert calls[0]["operation"] == module.API_WORKSPACE_OPERATION
    assert '"protocol_version": "candidate-id-v2"' in calls[0]["prompt"]
    assert calls[0]["prompt"].count("[唯一输出格式]") == 1
    assert state["slots_content"].startswith("三元组:")
    assert state["agent_workspace"]["execution_backend"] == "api"
    assert state["agent_workspace"]["bibliographic_segment_source"] == (
        "deterministic_locked_decision"
    )
    context = state["telemetry"]["api_ingest"]["evidence_context"]
    assert context["mode"] == "full"
    assert context["source_character_count"] == len(md_text)
    assert context["selected_raw_ranges"]
    assert calls[0]["reasoning_context"]["input_chars"] == len(calls[0]["prompt"])
    assert calls[0]["reasoning_context"]["context_chars"] == context["context_character_count"]
    assert "agent_ingest" not in state["telemetry"]
    assert state["telemetry"]["api_ingest"]["last_validation"]["bibliography"] == "passed"
    assert sum(item["stage"] == "bibliography" for item in state["telemetry"]["api_ingest"]["validation_history"]) == 1


def test_api_initial_paper_workspace_uses_one_combined_model_call():
    with patch.object(module.inbox_state, "save"):
        _exercise_api_paper_workspace()


def test_api_protocol_repair_returns_through_shared_materializer():
    with patch.object(module.inbox_state, "save"):
        _exercise_api_paper_workspace(broken_initial=True)


def test_api_protocol_repair_budget_failure_and_drift_boundaries():
    scenarios = ["success", "malformed", "transport", "exhausted", "unlocked", "ambiguous",
                 "agent", "presave_failure", "replace_failure", "paper.md", "paper.pdf", "skeleton.md",
                 "bibliographic-candidates.json", "agent-workspace.txt", "preexisting_drift", "bundle"]
    for scenario in scenarios:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "temp/repair"
            folder.mkdir(parents=True)
            paths = [folder / name for name in ("paper.md", "paper.pdf", "skeleton.md", "bibliographic-candidates.json")]
            for path in paths:
                path.write_text("original " + path.name)
            output = folder / "agent-workspace.txt"
            failed_text = "<<<WIKI>>>\nold candidate missing slots"
            output.write_text(failed_text)
            guarded = {path: module._file_sha256(path) for path in paths}
            decision = {"review_status": "clean", "locked": True}
            state = {"transaction_id": "repair", "status": "prepared", "agent_workspace": {
                "execution_backend": "api", "output_path": "temp/repair/agent-workspace.txt",
                "api_worker": {"history": ["original-call"]}}}
            if scenario == "exhausted":
                state["wiki_retry"] = 1
            if scenario == "unlocked":
                decision = None
            if scenario == "ambiguous":
                decision["review_status"] = "manual_required"
            if scenario == "agent":
                state["agent_workspace"]["execution_backend"] = "agent"
            if scenario == "bundle":
                state["agent_workspace"]["artifact_bundle_sha256"] = "bundle-before"
            if scenario == "preexisting_drift":
                paths[0].write_text("changed before repair")
            saved = []
            calls = []
            original_replace = module.os.replace
            def replace(source, target):
                if scenario == "replace_failure":
                    raise OSError("disk unavailable during replacement")
                return original_replace(source, target)
            def save(_txn, value):
                if scenario == "presave_failure":
                    raise OSError("disk unavailable")
                saved.append(json.loads(json.dumps(value)))
            def call(_prompt, **kwargs):
                assert saved[-1]["recovery"]["attempts"]["wiki_revision"] == 1
                assert saved[-1]["agent_workspace"]["api_protocol_repair"]["status"] == "prepared"
                assert kwargs["allow_profile_fallback"] is False
                assert kwargs["retries"] == 0 and kwargs["recovery_limits"] is None
                calls.append(kwargs)
                if scenario in {p.name for p in paths} | {output.name}:
                    (folder / scenario).write_text("changed during request")
                if scenario == "transport":
                    return {"ok": False, "status": "error", "error": "timeout", "history": ["failed-call"]}
                return {"ok": True, "status": "ok", "history": ["repair-call"],
                        "text": "still malformed" if scenario == "malformed" else
                        '<<<BIBLIOGRAPHIC>>>\n{"tampered": true}\n<<<WIKI>>>\nnew wiki\n<<<SLOTS>>>\nnew slots'}
            with patch.object(module, "REPO", root), patch.object(module.inbox_state, "save", side_effect=save), \
                    patch.object(module, "call_text", side_effect=call), \
                    patch.object(module.os, "replace", side_effect=replace), \
                    patch.object(module, "_current_artifact_bundle_sha256", side_effect=["bundle-before", "bundle-after"]):
                try:
                    success, message = module._repair_api_workspace_protocol(
                        state, "original prompt", output, decision, guarded, "missing slots")
                except (ValueError, OSError) as exc:
                    success, message = False, str(exc)
            assert success == (scenario == "success"), (scenario, message)
            no_call = scenario in {"exhausted", "unlocked", "ambiguous", "agent", "presave_failure", "preexisting_drift"}
            assert len(calls) == (0 if no_call else 1), scenario
            if success:
                parsed, wiki, slots = module._parse_agent_workspace(output.read_text())
                assert parsed == decision and wiki == "new wiki" and slots == "new slots"
            else:
                assert output.read_text() == ("changed during request" if scenario == output.name else failed_text)
            assert state["agent_workspace"]["api_worker"]["history"] == ["original-call"]
            if calls:
                trace = state["agent_workspace"]["api_protocol_repair"]
                assert (root / trace["original_path"]).read_text() == failed_text
                assert trace["history"] == (["failed-call"] if scenario == "transport" else ["repair-call"])
                assert saved[-1]["agent_workspace"]["api_protocol_repair"]["status"] == trace["status"]
                with patch.object(module, "REPO", root), patch.object(module, "call_text", side_effect=AssertionError("extra call")):
                    # Exhaustion survives serialization and a second invocation.
                    reloaded = json.loads(json.dumps(state))
                    current = {p: module._file_sha256(p) for p in paths}
                    reloaded["agent_workspace"].pop("artifact_bundle_sha256", None)
                    assert not module._repair_api_workspace_protocol(reloaded, "prompt", output, decision, current, "bad")[0]


def test_api_workspace_transport_or_unlocked_protocol_failure_skips_ev():
    for failure in ("transport", "unlocked", "ambiguous"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "temp/check"
            folder.mkdir(parents=True)
            paper_md = folder / "paper.md"
            paper_md.write_text("# Evidence\n")
            skeleton = folder / "skeleton.md"
            skeleton.write_text("# Skeleton\n")
            state = {"status": "extract", "transaction_id": "check", "extract_dir": "temp/check"}
            decision = {"review_status": "clean"} if failure == "transport" else (
                {"review_status": "manual_required"} if failure == "ambiguous" else None)
            response = ({"ok": False, "status": "error", "error": "timeout", "history": ["failed"]}
                        if failure == "transport" else {"ok": True, "status": "ok", "text": "missing segments"})
            with patch.object(module, "REPO", root), patch.object(module.inbox_state, "save"), \
                    patch.object(module, "call_text", return_value=response) as call, \
                    patch.object(module, "resume_agent_workspace", side_effect=AssertionError("invalid materialization")):
                ok, message = module.execute_api_paper_workspace(
                    state, {"decision": decision}, paper_md,
                    skeleton_bundle=(skeleton, skeleton.read_text(), "raw-placeholder"))
            assert not ok and call.call_count == 1, (failure, message)
            assert state.get("wiki_retry", 0) == 0
            assert "api_protocol_repair" not in state["agent_workspace"]


def test_api_workspace_persists_prepared_checkpoint_before_worker_call():
    events = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "api-checkpoint"
        extract_dir.mkdir(parents=True)
        paper_md = extract_dir / "paper.md"
        paper_md.write_text("# Stable Paper\n", encoding="utf-8")
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        state = {
            "status": "extract",
            "transaction_id": "api-checkpoint",
            "extract_dir": "temp/api-checkpoint",
            "errors": [],
        }
        review = {
            "catalog": {}, "review": {}, "decision": None,
            "candidates": {}, "input_hash": "input", "worker": {},
        }
        originals = module.REPO, module.call_text, module.inbox_state.save

        def fake_save(transaction_id, current):
            events.append(("save", transaction_id, current["status"],
                           current["agent_workspace"]["status"]))

        def fake_call(*_args, **_kwargs):
            events.append(("call",))
            return {"ok": False, "status": "agent_required", "prompt": "repair"}

        try:
            module.REPO = root
            module.inbox_state.save = fake_save
            module.call_text = fake_call
            success, _message = module.execute_api_paper_workspace(
                state,
                review,
                paper_md,
                skeleton_bundle=(extract_dir / "skeleton.md", "# Skeleton\n", "raw-placeholder"),
            )
        finally:
            module.REPO, module.call_text, module.inbox_state.save = originals

    assert not success
    assert events[:2] == [
        ("save", "api-checkpoint", "prepared", "awaiting_output"),
        ("call",),
    ]


def test_run_phase_discards_stale_transition_receipt_when_recording_failure():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        original_repo = module.inbox_state.REPO
        module.inbox_state.REPO = root
        state = {"transaction_id": "phase-failure", "status": "extract", "errors": []}
        module.inbox_state.save(state["transaction_id"], state)

        def fail_after_unpersisted_transition(current):
            current["status"] = "write_wiki"
            current["_pending_transition"] = {
                "from": "prepared", "to": "write_wiki", "reason": "stale",
            }
            raise RuntimeError("boom")

        try:
            result = module._run_phase(state, True, fail_after_unpersisted_transition)
            persisted = module.inbox_state.load(state["transaction_id"])
        finally:
            module.inbox_state.REPO = original_repo

    assert result["status"] == "failed"
    assert persisted["status"] == "failed"
    assert persisted["telemetry"]["events"][-1]["transition"]["from"] == "extract"
    assert persisted["telemetry"]["events"][-1]["transition"]["to"] == "failed"


def test_slots_reopen_preserves_validated_bibliography_and_wiki():
    state = {
        "transaction_id": "targeted-repair", "status": "write_wiki",
        "extract_dir": "temp/targeted-repair",
        "bibliographic_review": {"status": "ok", "decision": {"locked": True}},
        "bibliographic_meta": {"title": "Stable Paper"},
        "wiki_content": "# Stable Paper\n\nValidated Wiki\n",
        "slots_content": "三元组:\ninvalid",
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "execution_backend": "agent", "status": "submitted",
            "output_path": "temp/targeted-repair/agent-workspace.txt",
        },
        "agent_task": module.agent_task.make_task(
            kind="ingest_paper", transaction_id="targeted-repair",
            inputs=[{"name": "paper", "path": "temp/targeted-repair/paper.md"}],
            outputs=[{
                "name": "workspace", "path": "temp/targeted-repair/agent-workspace.txt",
                "format": module.AGENT_WORKSPACE_PROTOCOL,
            }],
            protocol={"name": module.AGENT_WORKSPACE_PROTOCOL},
        ),
    }
    module.reopen_agent_workspace(state, "语义结构", ["invalid triple"])
    assert state["agent_workspace"]["repair_scope"] == "slots"
    assert state["bibliographic_review"]["status"] == "ok"
    assert state["wiki_content"].endswith("Validated Wiki\n")
    assert state["slots_content"] == ""


def test_api_semantic_handoff_reuses_single_workspace_output():
    state = {
        "transaction_id": "api-semantic-repair",
        "status": "write_wiki",
        "semantic_path": "temp/api-semantic-repair-semantic.txt",
        "bibliographic_review": {"status": "ok"},
        "wiki_content": "# Validated Wiki\n",
        "slots_content": "三元组:\ninvalid\n",
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "execution_backend": "api",
            "status": "submitted",
            "output_path": "temp/api-semantic-repair/agent-workspace.txt",
        },
    }
    module.handoff_after_semantic_recovery(
        state, ["invalid triple"], "manual semantic decision",
    )
    assert state["status"] == "agent_required"
    assert state["agent_write_to"] == "temp/api-semantic-repair/agent-workspace.txt"
    assert state["agent_workspace"]["repair_scope"] == "slots"
    assert state["wiki_content"] == "# Validated Wiki\n"
    assert state["semantic_recovery_message"] == "manual semantic decision"


def test_semantic_bundle_reuses_unambiguous_canonical_abbreviation():
    semantic = (
        "三元组:\n"
        "本论文 | 对比方法 | 时间相关密度矩阵重正化群TDMRG(TDMRG)\n"
        "TDMRG | 扩展 | 自适应基态方法\n"
        "概念说明:\n"
        "时间相关密度矩阵重正化群TDMRG(TDMRG) | 本文采用的精确方法。\n"
    )
    result = module.ic.canonicalize_semantic_abbreviations(semantic)
    assert (
        "时间相关密度矩阵重正化群TDMRG(TDMRG) | 扩展 | 自适应基态方法"
        in result
    )
    assert "\nTDMRG | 扩展 |" not in result


def test_build_slots_retry_prompt_includes_previous_output_and_exact_count():
    previous = "三元组:\n本论文 | 核心方法 | 张量网络"
    error = "格式校验已通过，成功解析 1 条 Worker 三元组，至少需要 4 条"
    prompt = module.build_slots_prompt("# Wiki", [error], previous)
    assert error in prompt
    assert "[上次语义槽输出]" in prompt
    assert previous in prompt
    assert prompt.index("<<<SLOTS>>>") < prompt.index("<<</SLOTS>>>")


def test_paper_wiki_revision_uses_specialist_without_changing_initial_route():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/revision"
        extract.mkdir(parents=True)
        (extract / "paper.md").write_text("# Paper\nSource evidence.")
        (extract / "skeleton.md").write_text("# Skeleton")
        (extract / "wiki.md").write_text("# Previous Wiki")
        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "call_text", return_value={"ok": False, "error": "stop"}) as call:
            for retry, errors in ((0, []), (1, []), (1, ["缺少 <<<WIKI>>> 段"])):
                state = {"transaction_id": "revision", "extract_dir": "temp/revision",
                         "paper_id": "revision", "raw_dir": "academic/raw/references/revision",
                         "wiki_path": "academic/wiki/papers/revision", "wiki_retry": retry,
                         "wiki_errors": errors, "api_workspace_initial_attempted": True}
                ok, _ = module.step_write_wiki(state)
                assert not ok
                kwargs = call.call_args.kwargs
                assert kwargs["operation"] == ("ingest_content_repair" if errors else "ingest_wiki_write")
                if errors:
                    assert errors[0] in call.call_args.args[0]
                    assert "# Previous Wiki" in call.call_args.args[0]
                    assert kwargs["allow_profile_fallback"] is False
                    assert kwargs["retries"] == 0 and kwargs.get("recovery_limits") is None
            assert call.call_count == 3


def test_paper_slots_retry_passes_semantic_reasoning_context():
    captured = {}

    def fake_call(prompt, **kwargs):
        captured["prompt"] = prompt
        captured.update(kwargs)
        return {"ok": True, "status": "ok", "text": (
            "<<<SLOTS>>>\n三元组:\n本论文 | 核心方法 | 张量网络\n")}

    with tempfile.TemporaryDirectory() as directory:
        original_repo, original_call, original_mode = module.REPO, module.call_text, module.ingest_mode
        module.REPO = Path(directory)
        module.call_text = fake_call
        module.ingest_mode = lambda: "api"
        try:
            state = {
                "extract_dir": "temp/reasoning-paper",
                "wiki_content": "# Paper\n\n## Content\n\n正文。",
                "slots_retry": 1,
                "slots_errors": ["谓词不合法"],
                "_sparse_slots_best": {
                    "count": 1,
                    "content": "三元组:\n本论文 | 核心方法 | 旧方法",
                },
                "transaction_id": "reasoning-paper",
            }
            success, message = module.step_write_slots(state)
        finally:
            module.REPO, module.call_text, module.ingest_mode = original_repo, original_call, original_mode
    assert success, message
    assert captured["operation"] == "ingest_content_repair"
    assert captured["allow_profile_fallback"] is False
    assert captured["retries"] == 0 and captured.get("recovery_limits") is None
    assert captured["reasoning_context"]["document_kind"] == "paper"
    assert captured["reasoning_context"]["failure_kind"] == "semantic"
    assert captured["reasoning_context"]["retry"] == 1
    assert "[上次语义槽输出]" in captured["prompt"]
    assert "本论文 | 核心方法 | 旧方法" in captured["prompt"]


def test_predicate_candidate_validation():
    assert module.is_valid_predicate_candidate("表示")
    assert module.is_valid_predicate_candidate("relatesTo")
    assert not module.is_valid_predicate_candidate("表示，关联")
    assert not module.is_valid_predicate_candidate("关系谓词长度超过十二个汉字")


def test_semantic_predicate_guide_matches_registered_set():
    guide = set(module.semantic_predicate_guide().split("、"))
    assert guide == module.SEMANTIC_PREDICATES


def test_validate_before_commit_returns_semantic_errors():
    original = module.step_validate_semantics
    try:
        module.step_validate_semantics = lambda state: (["谓词格式不合法"], [])
        assert module.ic.validate_before_commit({}, module.step_validate_semantics, module.NON_BLOCKING_ISSUES) == ["谓词格式不合法"]
    finally:
        module.step_validate_semantics = original


def test_semantic_coverage_count_excludes_deterministic_metadata_edges():
    import graph_ingest

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text(
            "三元组:\n"
            "本论文 | 核心方法 | 张量网络\n"
            "本论文 | 研究基础 | 量子多体系统\n",
            encoding="utf-8",
        )
        page = "academic/wiki/papers/demo"
        parsed = [
            {"subject": page, "predicate": "核心方法", "object": "张量网络"},
            {"subject": page, "predicate": "研究基础", "object": "量子多体系统"},
            {"subject": "作者甲", "predicate": "第一作者", "object": page},
            {"subject": "作者乙", "predicate": "作者", "object": page},
            {"subject": "作者丙", "predicate": "作者", "object": page},
            {"subject": "作者丁", "predicate": "作者", "object": page},
            {"subject": page, "predicate": "发表于", "object": "物理评论快报"},
        ]
        original_repo = module.REPO
        original_parse = graph_ingest.parse_semantic_text
        module.REPO = root
        graph_ingest.parse_semantic_text = lambda *_args: (
            parsed, [], None, set(), [], [],
        )
        state = {
            "semantic_path": "semantic.txt",
            "wiki_path": page,
        }
        try:
            hard_errors, _warnings = module.step_validate_semantics(state)
        finally:
            module.REPO = original_repo
            graph_ingest.parse_semantic_text = original_parse
        assert not hard_errors
        assert state["semantic_triple_count"] == 2
        assert state["semantic_slot_diagnostics"]["semantic_triple_count"] == 2


def test_semantic_validator_rejects_paper_level_predicates_retired_by_graph():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text(
            "三元组:\n"
            "本论文 | 涉及 | 矩阵乘积态\n"
            "本论文 | 应用于 | 光捕获复合体\n"
            "本论文 | 研究关键词 | 复杂网络\n"
            "本论文 | 核心方法 | 数值优化\n"
            "量子社区检测 | 应用于 | 光捕获复合体\n",
            encoding="utf-8",
        )
        original_repo = module.REPO
        module.REPO = root
        try:
            hard_errors, _warnings = module.step_validate_semantics({
                "semantic_path": "semantic.txt",
                "wiki_path": "academic/wiki/papers/test",
            })
        finally:
            module.REPO = original_repo
    retired = [error for error in hard_errors if "图编译时被忽略" in error]
    assert len(retired) == 3, hard_errors
    assert any("本论文 | 涉及 | 矩阵乘积态" in error for error in retired)
    assert any("本论文 | 应用于 | 光捕获复合体" in error for error in retired)
    assert any("本论文 | 研究关键词 | 复杂网络" in error for error in retired)


def test_proposition_abbreviation_is_not_a_keyword_format_warning():
    import graph_ingest

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text(
            "三元组:\n本论文 | 核心创新点 | ALCE提供端到端可复现实验设置\n",
            encoding="utf-8",
        )
        original_repo = module.REPO
        original_connect = graph_ingest.gl.connect
        module.REPO = root
        graph_ingest.gl.connect = lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("proposition abbreviation must not open the graph")
        )
        try:
            hard_errors, warnings = module.step_validate_semantics({
                "semantic_path": "semantic.txt",
                "wiki_path": "academic/wiki/papers/alce",
            })
        finally:
            module.REPO = original_repo
            graph_ingest.gl.connect = original_connect
    assert not hard_errors
    assert not [warning for warning in warnings if warning["issue"] == "bare_abbreviation"]


def test_descriptive_object_matches_graph_rule():
    assert module.is_clearly_descriptive("矩阵乘积态matrix product state(MPS)表示")
    assert not module.is_clearly_descriptive("自洽方程")


def test_long_term_passes_shared_and_paper_checks_without_loosening_hard_errors():
    name = "基于自注意力的查询构造Query Formulation based on Self-attention(QFS)"
    good = "三元组:\n检索模块 | 结合 | " + name + "\n"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / "semantic.txt"
        for backend in ("agent", "api"):
            for invalid in (False, True):
                text = good + ("检索模块 | 不合法 谓词 | 方法\n" if invalid else "")
                path.write_text(text)
                state = {"semantic_path": "semantic.txt", "wiki_path": "academic/wiki/papers/test"}
                with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value=backend):
                    hard, warnings = module.step_validate_semantics(state)
                    shared_hard, shared_warnings = module.ic.validate_semantics(
                        dict(state), root, {"结合"}, module.NON_BLOCKING_ISSUES)
                assert bool(hard) == invalid and bool(shared_hard) == invalid, (backend, invalid, hard, shared_hard)
                assert not warnings and not shared_warnings, (warnings, shared_warnings)
                assert path.read_text() == text


def test_concept_predicate_role_overrides_descriptive_phrase_heuristic():
    import graph_ingest
    triple = {
        "subject": "academic/wiki/papers/demo",
        "predicate": "核心方法",
        "object": "P-表示采样P-representation sampling",
    }
    assert not graph_ingest._is_proposition_slot(triple["object"], triple, "object")
    normalized, warnings = graph_ingest._build_subgraph([triple], triple["subject"])
    assert normalized == [triple]
    assert not [warning for warning in warnings if warning["issue"] == "descriptive_phrase"]


def test_stop_for_semantic_errors_preserves_resume_context():
    state = {"transaction_id": "txn-1", "semantic_path": "temp/slots.txt"}
    original_backend = module.ic.agent_task.ingest_backend
    try:
        module.ic.agent_task.ingest_backend = lambda: "agent"
        module.ic.stop_for_semantic_errors(
            state, ["谓词格式不合法: 用于说明"], module._resume_cmd(state),
        )
    finally:
        module.ic.agent_task.ingest_backend = original_backend
    assert state["status"] == "prepared"
    assert state["errors"] == ["谓词格式不合法: 用于说明"]
    assert "--resume txn-1" in state["agent_task"]["commands"]["resume"]


def test_record_predicate_candidates_keeps_source():
    import json
    import tempfile
    original_path, original_govern = module.PREDICATE_CANDIDATES_PATH, module.govern_predicates
    try:
        with tempfile.TemporaryDirectory() as directory:
            queue = Path(directory) / "predicate-candidates.jsonl"
            module.PREDICATE_CANDIDATES_PATH = queue
            module.govern_predicates = lambda: None
            state = {
                "transaction_id": "txn-1", "paper_id": "paper-1", "wiki_path": "academic/wiki/papers/paper-1",
                "source": "inbox/source.pdf", "predicate_candidates": [{"predicate": "表示", "subject": "A", "object": "B"}],
            }
            module.record_predicate_candidates(state)
            assert json.loads(queue.read_text(encoding="utf-8"))["source"] == "inbox/source.pdf"
    finally:
        module.PREDICATE_CANDIDATES_PATH, module.govern_predicates = original_path, original_govern


def test_build_wiki_prompt_with_errors():
    prompt = module.build_wiki_prompt("paper", "skeleton", ["ERROR: missing title"])
    assert "ERROR: missing title" in prompt
    assert "上次输出的问题" in prompt



def test_find_slot_section_期刊():
    sem = "期刊:\nPhys. Rev. Lett. 102, 240603\n三元组:\n本论文 | 研究基础 | MPS\n"
    assert module.find_slot_section("发表于", sem, "Phys. Rev. Lett. 102, 240603") == "期刊"


def test_find_slot_section_研究基础():
    sem = "期刊:\nPRL\n三元组:\n本论文 | 研究基础 | MPS\nA|所属|B\n"
    assert module.find_slot_section("研究基础", sem, "MPS") == "三元组"


def test_find_slot_section_自由边():
    sem = "三元组:\nHastings|所属|Microsoft Research, Station Q\n"
    assert module.find_slot_section("所属", sem, "Microsoft Research, Station Q") == "三元组"


def test_patch_semantic_lines_期刊():
    sem = "期刊:\nPhys. Rev. Lett. 102, 240603 (2009)\n三元组:\n本论文 | 研究基础 | MPS\n"
    repaired = "期刊: PRL\n"
    warnings = [{"line": "Phys. Rev. Lett. 102, 240603 (2009)", "section": "期刊", "issue": "descriptive_phrase"}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "PRL" in result
    assert "Phys. Rev. Lett. 102, 240603" not in result
    assert "MPS" in result


def test_patch_semantic_lines_自由边():
    sem = "三元组:\nHastings|所属|Microsoft Research, Station Q\n"
    repaired = "Hastings|所属|Microsoft Research\n"
    warnings = [{"line": "Microsoft Research, Station Q", "section": "三元组", "issue": "descriptive_phrase"}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "Microsoft Research" in result
    assert "Station Q" not in result


def test_patch_semantic_lines_bare_abbrev():
    sem = "三元组:\n本论文 | 核心创新点 | 避免MPS键维度的显式截断\n"
    repaired = "本论文 | 核心创新点 | 避免矩阵积态(MPS)键维度的显式截断\n"
    warnings = [{"line": "避免MPS键维度的显式截断", "section": "三元组", "issue": "bare_abbreviation"}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "矩阵积态(MPS)" in result


def test_validate_and_patch_paper_keyword_triples_repairs_bare_abbreviations():
    sem = (
        "三元组:\n"
        "本论文 | 核心方法 | DMRG\n"
        "本论文 | 研究基础 | TEE\n"
    )
    # 临时空图：确保 DMRG/TEE resolve miss → 保留 bare_abbreviation warning，独立于真实图状态
    import graph_lib
    old_db = graph_lib.GRAPH_DB
    try:
        with tempfile.TemporaryDirectory() as db_dir:
            graph_lib.GRAPH_DB = Path(db_dir) / "graph.db"
            conn = graph_lib.connect()
            graph_lib.init_schema(conn)
            conn.close()
            with tempfile.TemporaryDirectory() as directory:
                semantic_path = Path(directory) / "semantic.txt"
                semantic_path.write_text(sem, encoding="utf-8")
                state = {"semantic_path": str(semantic_path), "wiki_path": "academic/wiki/papers/test"}
                errors, warnings = module.step_validate_semantics(state)
                assert not errors
                assert all(warning["is_triple"] for warning in warnings)
                assert warnings[0]["line"] == "academic/wiki/papers/test | 核心方法 | DMRG"
                repaired = (
                    "academic/wiki/papers/test | 核心方法 | 密度矩阵重整化群density matrix renormalization group(DMRG)\n"
                    "academic/wiki/papers/test | 研究基础 | 拓扑纠缠熵topological entanglement entropy(TEE)\n"
                )
                result = module.patch_semantic_lines(sem, repaired, warnings)
                assert result is not None
                assert "密度矩阵重整化群density matrix renormalization group(DMRG)" in result
                assert "拓扑纠缠熵topological entanglement entropy(TEE)" in result
    finally:
        graph_lib.GRAPH_DB = old_db


def test_slot_validation_skips_warning_when_abbr_resolves_to_keyword():
    """缩写已在图里注册 alias（keyword 节点）→ resolve 命中 → 不产生 warning。"""
    import graph_lib
    old_db = graph_lib.GRAPH_DB
    try:
        with tempfile.TemporaryDirectory() as db_dir:
            graph_lib.GRAPH_DB = Path(db_dir) / "graph.db"
            conn = graph_lib.connect()
            graph_lib.init_schema(conn)
            # 图里已有 TPA keyword 节点 + alias
            graph_lib.ensure_node(conn, "TPA", "张量积注意力tensor product attention(TPA)",
                                  "entity", entity_subtype="keyword")
            graph_lib.insert_aliases(conn, "TPA", ["TPA", "张量积注意力", "tensor product attention"])
            conn.commit()
            conn.close()
            # 语义槽裸写 TPA（无括号）→ 应 resolve 命中 → 不 warn
            sem = "三元组:\n本论文 | 核心方法 | TPA\n"
            with tempfile.TemporaryDirectory() as directory:
                sp = Path(directory) / "semantic.txt"
                sp.write_text(sem, encoding="utf-8")
                state = {"semantic_path": str(sp), "wiki_path": "academic/wiki/papers/t"}
                errors, warnings = module.step_validate_semantics(state)
            assert not errors
            bare = [w for w in warnings if w["issue"] == "bare_abbreviation"]
            assert bare == [], f"已注册 alias 的缩写不应 warn: {bare}"
    finally:
        graph_lib.GRAPH_DB = old_db


def test_slot_validation_warns_for_unregistered_abbr():
    """缩写图里无 keyword 节点 → resolve miss → 保留 warning。"""
    import graph_lib
    old_db = graph_lib.GRAPH_DB
    try:
        with tempfile.TemporaryDirectory() as db_dir:
            graph_lib.GRAPH_DB = Path(db_dir) / "graph.db"
            conn = graph_lib.connect()
            graph_lib.init_schema(conn)
            conn.close()
            # 空图：ZZQT 无对应 keyword
            sem = "三元组:\n本论文 | 核心方法 | ZZQT\n"
            with tempfile.TemporaryDirectory() as directory:
                sp = Path(directory) / "semantic.txt"
                sp.write_text(sem, encoding="utf-8")
                state = {"semantic_path": str(sp), "wiki_path": "academic/wiki/papers/t"}
                errors, warnings = module.step_validate_semantics(state)
            assert not errors
            bare = [w for w in warnings if w["issue"] == "bare_abbreviation"]
            assert len(bare) == 1, f"未注册缩写应保留 warning: {warnings}"
    finally:
        graph_lib.GRAPH_DB = old_db


def test_bare_tokens_resolvable_proposition_not_counted():
    """resolve 到 proposition 节点不算 resolved（非概念端点，防歧义）。"""
    import graph_lib
    import graph_ingest
    old_db = graph_lib.GRAPH_DB
    try:
        with tempfile.TemporaryDirectory() as db_dir:
            graph_lib.GRAPH_DB = Path(db_dir) / "graph.db"
            conn = graph_lib.connect()
            graph_lib.init_schema(conn)
            # 图里只有同名的 proposition 节点（非 keyword）
            graph_lib.ensure_node(conn, "TPA", "TPA", "entity",
                                  status="current", entity_subtype="proposition")
            conn.commit()
            ti, ai, si = graph_lib.build_name_index(conn)
            # proposition 不进 resolve 索引 → bare_tokens_resolvable 应返回 False
            assert graph_ingest.bare_tokens_resolvable("TPA", conn, ti, ai, si) is False
            conn.close()
    finally:
        graph_lib.GRAPH_DB = old_db

def test_semantic_patch_prompt_and_candidate_boundary():
    import ingest_common as ic

    catalog = ic.build_semantic_patch_catalog([{
        "section": "三元组",
        "line": "academic/wiki/papers/test | 核心方法 | DMRG",
        "issue": "bad_object",
        "reason": "裸缩写",
        "is_triple": True,
    }])
    prompt = ic._build_semantic_patch_prompt(catalog)
    assert "issue-01" in prompt
    assert "主体 | 谓词 | 客体" in prompt
    assert "不得输出完整 Wiki 或完整语义槽" in prompt

    valid = {
        "protocol_version": ic.SEMANTIC_PATCH_PROTOCOL,
        "review_status": "patched",
        "patches": [{
            "issue_id": "issue-01",
            "action": "replace",
            "replacement_lines": ["academic/wiki/papers/test | 核心方法 | 密度矩阵重整化群(DMRG)"],
        }],
        "review_notes": [],
    }
    assert ic._compile_semantic_patch(valid, catalog).startswith("academic/wiki/papers/test |")

    for invalid_patches in ([], [dict(valid["patches"][0], issue_id="issue-02")]):
        invalid = dict(valid, patches=invalid_patches)
        try:
            ic._compile_semantic_patch(invalid, catalog)
        except ValueError:
            pass
        else:
            raise AssertionError("semantic patch must cover exactly the catalog issue IDs")


def test_patch_semantic_lines_no_match():
    sem = "期刊:\nPRL\n"
    repaired = "期刊: Nature\n"
    warnings = [{"line": "不存在这一行", "section": "期刊", "issue": "descriptive_phrase"}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is None


def test_extract_arxiv_id():
    assert module.extract_arxiv_id("arXiv:0907.0401v2") == "0907.0401v2"
    assert module.extract_arxiv_id("see arxiv 1307.0401 for details") == "1307.0401"
    assert module.extract_arxiv_id("no id here") == ""


def test_extract_doi():
    assert module.extract_doi("DOI: 10.1103/PhysRevLett.106.127202") == "10.1103/PhysRevLett.106.127202"
    assert module.extract_doi("no doi here") == ""


def test_detect_raw_relationship_none():
    state = {"source": "nonexistent.pdf"}
    result = module.detect_raw_relationship(state, [])
    assert result["type"] is None


def test_detect_raw_relationship_supplementary():
    state = {"source": "supplementary_info.pdf"}
    dup_graph = [{"path": "academic/wiki/papers/test", "title": "Test", "ratio": 0.9}]
    result = module.detect_raw_relationship(state, dup_graph)
    assert result["type"] == "supplementary"
    assert result["target_page"] == "academic/wiki/papers/test"
    assert not result["uncertain"]


def test_detect_raw_relationship_translation():
    state = {"source": "paper-zh.pdf"}
    dup_graph = [{"path": "academic/wiki/papers/test", "title": "Test", "ratio": 0.9}]
    result = module.detect_raw_relationship(state, dup_graph)
    assert result["type"] == "translation"
    assert result["target_page"] == "academic/wiki/papers/test"


def test_detect_raw_relationship_does_not_match_transport():
    state = {"source": "Quantum Transport.pdf"}
    dup_graph = [{"path": "academic/wiki/papers/test", "title": "Test", "ratio": 0.9}]
    result = module.detect_raw_relationship(state, dup_graph)
    assert result["type"] != "translation"


def test_resume_after_semantic_fix_loads_disk_content():
    with tempfile.TemporaryDirectory() as directory:
        semantic_path = Path(directory) / "semantic.txt"
        semantic_path.write_text("三元组:\n本论文 | 研究关键词 | 修正概念\n", encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = Path(directory)
            state = {
                "status": "agent_required",
                "semantic_path": "semantic.txt",
                "pre_handoff_status": "",
                "slots_content": "过期内容",
                "agent_required": True,
                "errors": ["warning"],
            }
            assert module.resume_after_semantic_fix(state)
        finally:
            module.REPO = original_repo
    assert state["status"] == "finalize"
    assert state["slots_content"] == "三元组:\n本论文 | 研究关键词 | 修正概念\n"
    assert not state["agent_required"]
    assert state["errors"] == []


def test_resume_after_semantic_fix_defers_to_awaiting_workspace():
    with tempfile.TemporaryDirectory() as directory:
        semantic_path = Path(directory) / "semantic.txt"
        semantic_path.write_text("三元组:\n本论文 | 核心方法 | 修正概念\n", encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = Path(directory)
            state = {
                "status": "agent_required",
                "semantic_path": "semantic.txt",
                "pre_handoff_status": "extract",
                "slots_content": "过期内容",
                "agent_required": True,
                "errors": ["workspace repair pending"],
                "agent_workspace": {
                    "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                    "status": "awaiting_output",
                },
            }
            assert module.resume_after_semantic_fix(state) is False
        finally:
            module.REPO = original_repo
    assert state["status"] == "agent_required"
    assert state["slots_content"] == "过期内容"
    assert state["errors"] == ["workspace repair pending"]


def test_handoff_to_agent_records_pre_handoff_status():
    """handoff 前若已落位(graph_ready)，应记录 pre_handoff_status 供 resume 恢复。"""
    sem = "期刊:\nPRX Quantum\n三元组:\n本论文 | 核心创新点 | 首次将DMRG方法系统性应用于基态能量计算\n"
    with tempfile.TemporaryDirectory(dir=module.REPO / "temp") as directory:
        sp = Path(directory) / "semantic.txt"
        sp.write_text(sem, encoding="utf-8")
        state = {
            "transaction_id": "txn-p",
            "semantic_path": str(sp.relative_to(module.REPO)),
            "wiki_path": "academic/wiki/papers/p",
            "status": "graph_ready",
        }
        original_backend = module.ic.agent_task.ingest_backend
        try:
            module.ic.agent_task.ingest_backend = lambda: "agent"
            module.ic.handoff_to_agent(
                state, "恢复前语义槽校验未通过", module.step_validate_semantics,
                module._resume_cmd(state), module._validate_cmd(state),
            )
        finally:
            module.ic.agent_task.ingest_backend = original_backend
    assert state["status"] == "prepared"
    assert state["agent_task"]["schema"] == "agent-task-v1"
    assert state["pre_handoff_status"] == "graph_ready"


def test_resume_after_semantic_fix_restores_pre_handoff_status():
    """落位后 handoff 的论文，resume 应恢复到 graph_ready 而非 finalize，避免重跑落位。"""
    with tempfile.TemporaryDirectory() as directory:
        semantic_path = Path(directory) / "semantic.txt"
        semantic_path.write_text("三元组:\n本论文 | 研究关键词 | 修正概念\n", encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = Path(directory)
            state = {
                "status": "agent_required",
                "semantic_path": "semantic.txt",
                "pre_handoff_status": "graph_ready",
                "slots_content": "过期内容",
                "agent_required": True,
                "errors": ["warning"],
            }
            assert module.resume_after_semantic_fix(state)
        finally:
            module.REPO = original_repo
            assert state["status"] == "graph_ready"
    assert state["slots_content"] == "三元组:\n本论文 | 研究关键词 | 修正概念\n"
    assert not state["agent_required"]
    assert state["errors"] == []


def test_run_one_dispatches_failed_graph_retry_directly_to_commit():
    state = {
        "transaction_id": "graph-retry",
        "status": "failed",
        "resume_from": "graph_ready",
    }
    calls = []
    original_run_phase = module._run_phase
    try:
        module._run_phase = lambda current, verbose, fn: calls.append(fn.__name__) or {
            **current, "status": "completed",
        }
        result = module.run_one(state, False)
    finally:
        module._run_phase = original_run_phase
    assert result["status"] == "completed"
    assert calls == ["run_commit"]


def test_run_one_blocks_unchanged_graph_failure_context():
    state = {
        "transaction_id": "graph-retry",
        "status": "failed",
        "resume_from": "graph_ready",
        "failure_context": "same-context",
    }
    original_context = module._graph_retry_context
    original_run_phase = module._run_phase
    original_save = module.inbox_state.save
    try:
        module._graph_retry_context = lambda _state: "same-context"
        module._run_phase = lambda *_args: (_ for _ in ()).throw(
            AssertionError("unchanged graph failure must not rerun"))
        module.inbox_state.save = lambda *_args: None
        result = module.run_one(state, False)
    finally:
        module._graph_retry_context = original_context
        module._run_phase = original_run_phase
        module.inbox_state.save = original_save
    assert result["resume_blocked"] == "unchanged_failure_context"
    assert result["retryable"] is False
    assert result["next_action"] == "repair_graph_identity_or_metadata_then_resume"


def test_run_one_allows_graph_resume_after_context_changes():
    state = {
        "transaction_id": "graph-retry",
        "status": "failed",
        "resume_from": "graph_ready",
        "failure_context": "old-context",
        "retryable": False,
        "next_action": "repair_graph_identity_or_metadata_then_resume",
    }
    calls = []
    original_context = module._graph_retry_context
    original_run_phase = module._run_phase
    try:
        module._graph_retry_context = lambda _state: "new-context"
        module._run_phase = lambda current, verbose, fn: calls.append(fn.__name__) or {
            **current, "status": "completed",
        }
        result = module.run_one(state, False)
    finally:
        module._graph_retry_context = original_context
        module._run_phase = original_run_phase
    assert result["status"] == "completed"
    assert calls == ["run_commit"]
    assert "retryable" not in result
    assert "next_action" not in result


def test_detect_raw_relationship_uncertain_duplicate():
    state = {"source": "paper.pdf"}
    dup_graph = [{"path": "academic/wiki/papers/test", "title": "Test Paper", "ratio": 0.97}]
    result = module.detect_raw_relationship(state, dup_graph)
    assert result["type"] == "duplicate"
    assert result["uncertain"] is True


def test_detect_raw_relationship_uncertain_version():
    state = {"source": "paper.pdf"}
    dup_graph = [{"path": "academic/wiki/papers/test", "title": "Test Paper", "ratio": 0.88}]
    result = module.detect_raw_relationship(state, dup_graph)
    assert result["type"] is None


def test_detect_raw_relationship_raw_candidate_without_page():
    """raw-only candidate (no graph page) with high title ratio → uncertain duplicate."""
    state = {"source": "paper.pdf"}
    cand = [{"dir": "test-2020-paper", "title": "Test Paper", "ratio": 0.97,
             "raw_path": "academic/raw/references/test-2020-paper/paper.md"}]
    result = module.detect_raw_relationship(state, cand)
    assert result["type"] == "duplicate"
    assert result["uncertain"] is True
    assert result.get("target_raw_dir") == "test-2020-paper"


def test_relationship_schema_forbids_worker_duplicate_decision():
    decision = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "review_status": "decided",
        "selection": {
            "candidate_id": "relation-01", "relation": "duplicate", "status": "confirmed",
        },
        "review_notes": [],
    }
    assert not module.relationship_decision_schema(decision)


def test_relationship_compile_rejects_unknown_candidate_id():
    catalog = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "current": {},
        "candidates": [{"id": "relation-01"}],
    }
    decision = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "review_status": "decided",
        "selection": {
            "candidate_id": "relation-99", "relation": "version", "status": "confirmed",
        },
        "review_notes": [],
    }
    try:
        module._compile_relationship_decision(decision, catalog)
    except ValueError as exc:
        assert "未知 relationship candidate_id" in str(exc)
    else:
        raise AssertionError("unknown relationship candidate ID must fail")


def test_relationship_deterministic_fast_path_uses_locked_identity():
    bibliography = {
        "title": "A Study", "authors": ["Ada Lovelace"], "year": "2025",
        "doi": "", "arxiv_id": "",
    }
    catalog = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "current": {"bibliographic": bibliography, "opening_excerpt": "new"},
        "candidates": [{
            "id": "relation-01", "bibliographic": bibliography,
            "title": "A Study", "similarity": 1.0, "opening_excerpt": "old",
        }],
    }
    decision = module._deterministic_relationship_decision(catalog)
    assert decision["selection"] == {
        "candidate_id": "relation-01", "relation": "version", "status": "confirmed",
    }


def test_relationship_decision_cache_reuses_identical_input():
    decision = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "review_status": "decided",
        "selection": {
            "candidate_id": "relation-01", "relation": "unrelated", "status": "confirmed",
        },
        "review_notes": [],
    }
    with tempfile.TemporaryDirectory() as directory:
        old_repo = module.REPO
        try:
            module.REPO = Path(directory)
            module._save_relationship_cache("txn", "same-input", decision)
            assert module._load_relationship_cache("txn", "same-input") == decision
            assert module._load_relationship_cache("txn", "changed-input") is None
        finally:
            module.REPO = old_repo


def test_relationship_worker_single_call_then_cache_hit():
    catalog = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "current": {"bibliographic": {"title": "Study", "authors": [], "year": ""}},
        "candidates": [{
            "id": "relation-01", "title": "Study revised", "similarity": 0.97,
            "bibliographic": {"title": "Study revised", "authors": [], "year": ""},
            "opening_excerpt": "old",
        }],
    }
    decision = {
        "protocol_version": module.RELATION_DECISION_PROTOCOL,
        "review_status": "decided",
        "selection": {
            "candidate_id": "relation-01", "relation": "unrelated", "status": "confirmed",
        },
        "review_notes": [],
    }
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        paper_md = root / "paper.md"
        paper_md.write_text("# Study\n", encoding="utf-8")
        old_repo, old_builder, old_call = (
            module.REPO, module.build_relationship_candidate_catalog, module.call_json,
        )
        calls = []
        try:
            module.REPO = root
            module.build_relationship_candidate_catalog = lambda _state, _paper: catalog

            def fake_call(*args, **kwargs):
                calls.append(kwargs)
                return {"ok": True, "status": "ok", "parsed": decision, "history": [{}]}

            module.call_json = fake_call
            state = {"transaction_id": "rel", "relation_candidates": [{"path": "target"}]}
            first = module.review_uncertain_relationship(state, paper_md)
            second = module.review_uncertain_relationship(state, paper_md)
        finally:
            module.REPO = old_repo
            module.build_relationship_candidate_catalog = old_builder
            module.call_json = old_call
        assert first["ok"] and first["worker"]["api_called"] is True
        assert second["ok"] and second["worker"]["cache_hit"] is True
        assert len(calls) == 1
        assert calls[0]["retries"] == 0


def test_relationship_handoff_is_not_consumed_as_semantic_fix():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text("三元组:\nA | 涉及 | B\n", encoding="utf-8")
        state = {
            "status": "agent_required",
            "semantic_path": "semantic.txt",
            "relationship_review": {"status": "agent_required"},
        }
        old_repo = module.REPO
        try:
            module.REPO = root
            assert module.resume_after_semantic_fix(state) is False
        finally:
            module.REPO = old_repo


def test_uncertain_title_match_defers_until_post_extract():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "inbox").mkdir()
        (root / "inbox" / "test-paper.pdf").write_bytes(b"not-a-real-pdf")
        raw_dir = root / "academic" / "raw" / "references" / "test-paper"
        raw_dir.mkdir(parents=True)
        (raw_dir / "paper.md").write_text("# Test Paper\n\nAda Lovelace\n", encoding="utf-8")
        old_repo = module.REPO
        old_ensure, old_lookup = module.sf.ensure_index, module.sf.lookup_exact
        old_extract = module.extract_pdf_bibliography
        try:
            module.REPO = root
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.extract_pdf_bibliography = lambda _path: {
                "title": "Test Paper", "authors": [], "year": "", "doi": "", "arxiv_id": "",
            }
            state = {"source": "inbox/test-paper.pdf"}
            is_duplicate, _message = module.step_dedup_check(state)
        finally:
            module.REPO = old_repo
            module.sf.ensure_index, module.sf.lookup_exact = old_ensure, old_lookup
            module.extract_pdf_bibliography = old_extract
        assert not is_duplicate
        assert state["raw_relationship"]["uncertain"] is True
        assert state["dedup_result"]["duplicate"] is False


def test_semantic_duplicate_cleanup_skips_worker():
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text("三元组:\nA | 涉及 | B\nA | 涉及 | B\n", encoding="utf-8")
        state = {"transaction_id": "dedup", "semantic_path": "semantic.txt"}
        warning = {
            "section": "三元组", "line": "A | 涉及 | B",
            "issue": "duplicate_line", "reason": "重复", "is_triple": True,
        }
        old_call = ic.call_json
        try:
            ic.call_json = lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("duplicate cleanup must not call Worker")
            )

            def validate(_state):
                text = semantic.read_text(encoding="utf-8")
                return ([], [warning] if text.count("A | 涉及 | B") > 1 else [])

            ok, message = ic.repair_slots(state, root, [warning], validate)
        finally:
            ic.call_json = old_call
        assert ok, message
        assert semantic.read_text(encoding="utf-8").count("A | 涉及 | B") == 1
        assert state["semantic_repair_worker"]["skip_reason"] == "deterministic_duplicate_cleanup"
        assert state["semantic_repair_worker"]["api_called"] is False


def test_semantic_patch_worker_single_call_and_cache():
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        original_text = "三元组:\nA | 涉及 | bad\n"
        semantic.write_text(original_text, encoding="utf-8")
        warning = {
            "section": "三元组", "line": "A | 涉及 | bad", "issue": "bad_object",
            "field": "object", "reason": "测试问题", "is_triple": True,
        }
        calls = []
        decision = {
            "protocol_version": ic.SEMANTIC_PATCH_PROTOCOL,
            "review_status": "patched",
            "patches": [{
                "issue_id": "issue-01", "action": "replace",
                "replacement_lines": ["A | 涉及 | good"],
            }],
            "review_notes": [],
        }
        old_call = ic.call_json
        old_backend = ic.agent_task.ingest_backend
        try:
            def fake_call(*args, **kwargs):
                calls.append(kwargs)
                return {"ok": True, "status": "ok", "parsed": decision, "history": [{}]}

            ic.call_json = fake_call
            ic.agent_task.ingest_backend = lambda: "api"

            def validate(_state):
                return ([], [warning] if "bad" in semantic.read_text(encoding="utf-8") else [])

            first = {"transaction_id": "patch", "semantic_path": "semantic.txt"}
            ok, message = ic.repair_slots(first, root, [warning], validate)
            assert ok, message
            assert len(calls) == 1
            assert calls[0]["retries"] == 0
            assert first["semantic_repair_worker"]["api_called"] is True

            semantic.write_text(original_text, encoding="utf-8")
            second = {"transaction_id": "patch", "semantic_path": "semantic.txt"}
            ok, message = ic.repair_slots(second, root, [warning], validate)
            assert ok, message
            assert len(calls) == 1
            assert second["semantic_repair_worker"]["cache_hit"] is True
        finally:
            ic.call_json = old_call
            ic.agent_task.ingest_backend = old_backend


def test_dedup_low_title_ratio_not_duplicate():
    """标题相似度 ≤ 0.95 不应判重（回归：NIPS workshop 误判为 biamonte 重复）。"""
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)
        inbox = repo / "inbox"
        inbox.mkdir()
        pdf = inbox / "test.pdf"
        pdf.write_bytes(b"pdf")
        raw_refs = repo / "academic" / "raw" / "references" / "existing-2017-paper"
        raw_refs.mkdir(parents=True)
        (raw_refs / "paper.md").write_text("# Existing Paper Title\\n", encoding="utf-8")
        old_repo, old_extract = module.REPO, module.extract_title_from_pdf
        module.REPO = repo
        module.extract_title_from_pdf = lambda _p: "Completely Different Topic"
        try:
            state = module.new_state_for_pdf(pdf)
            ok, msg = module.step_dedup_check(state)
        finally:
            module.REPO = old_repo
            module.extract_title_from_pdf = old_extract
    assert ok is False
    assert "疑似已摄入" not in msg


def test_exact_fingerprint_stops_before_pdf_metadata_and_mineru():
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)
        pdf = repo / "inbox" / "same.pdf"
        pdf.parent.mkdir()
        pdf.write_bytes(b"same-pdf")
        state = {"source": "inbox/same.pdf", "quality_warnings": []}
        originals = (
            module.REPO, module.sf.ensure_index, module.sf.lookup_exact,
            module.extract_pdf_bibliography, module.extract_title_from_pdf,
        )
        module.REPO = repo
        module.sf.ensure_index = lambda **_kwargs: None
        module.sf.lookup_exact = lambda _path, **_kwargs: {
            "raw_path": "academic/raw/references/existing/paper.pdf",
            "binary_sha256": "abc123",
            "size_bytes": 8,
        }
        module.extract_pdf_bibliography = lambda _path: (_ for _ in ()).throw(
            AssertionError("exact fingerprint must stop before PDF metadata"))
        module.extract_title_from_pdf = lambda _path: (_ for _ in ()).throw(
            AssertionError("exact fingerprint must stop before title extraction"))
        try:
            duplicate, message = module.step_dedup_check(state)
        finally:
            (module.REPO, module.sf.ensure_index, module.sf.lookup_exact,
             module.extract_pdf_bibliography, module.extract_title_from_pdf) = originals
    assert duplicate is True
    assert state["dedup_result"]["match"] == "binary_sha256"
    assert "academic/raw/references/existing/paper.pdf" in message


def test_post_extract_text_candidate_requires_locked_bibliography():
    with tempfile.TemporaryDirectory() as directory:
        paper_md = Path(directory) / "paper.md"
        paper_md.write_text("Normalized paper text", encoding="utf-8")
        candidate = {
            "raw_path": "academic/raw/references/existing/paper.pdf",
            "match": "normalized_text_sha256",
            "text_sha256": "text123",
        }
        current = {
            "title": "A Stable Title",
            "authors": ["Alice Example", "Bob Example"],
            "year": "2024",
            "doi": "",
            "arxiv_id": "",
        }
        original_lookup = module.sf.lookup_text_candidate
        original_bibliography = module._bibliography_for_raw_artifact
        try:
            module.sf.lookup_text_candidate = lambda _path: candidate
            module._bibliography_for_raw_artifact = lambda _path: dict(current)
            assert module._post_extract_duplicate(
                {"bibliographic_meta": dict(current)}, paper_md) == candidate
            mismatch = {**current, "year": "2025"}
            assert module._post_extract_duplicate(
                {"bibliographic_meta": mismatch}, paper_md) is None
        finally:
            module.sf.lookup_text_candidate = original_lookup
            module._bibliography_for_raw_artifact = original_bibliography


def test_patch_semantic_lines_collision_no_loss():
    """同一 (主体,谓词) 多条客体不同时，修复不应丢失也不应造成重复（deque 保序消费）。"""
    sem = "三元组:\n本论文 | 研究基础 | MPS\n本论文 | 研究基础 | PEPS\n"
    repaired = (
        "academic/wiki/papers/test | 研究基础 | 矩阵乘积态matrix product state(MPS)\n"
        "academic/wiki/papers/test | 研究基础 | 投影纠缠对态projected entangled pair state(PEPS)\n"
    )
    warnings = [
        {"section": "三元组", "line": "本论文 | 研究基础 | MPS", "issue": "bare_abbreviation", "field": "object", "is_triple": True},
        {"section": "三元组", "line": "本论文 | 研究基础 | PEPS", "issue": "bare_abbreviation", "field": "object", "is_triple": True},
    ]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "矩阵乘积态matrix product state(MPS)" in result
    assert "投影纠缠对态projected entangled pair state(PEPS)" in result
    # 不应出现重复行
    assert result.count("投影纠缠对态") == 1
    assert result.count("矩阵乘积态") == 1


def test_patch_preserves_original_subject_not_full_path():
    """修复行 subject 是全路径时，写回应保留原行 subject（本论文），不替换为全路径。"""
    sem = "三元组:\n本论文 | 核心创新点 | 辅助分布重要性采样\n"
    repaired = "academic/wiki/papers/test | 核心创新点 | 辅助分布重要性采样方法\n"
    warnings = [{"section": "三元组", "line": "本论文 | 核心创新点 | 辅助分布重要性采样",
                 "issue": "descriptive_phrase", "field": "object", "is_triple": True}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "辅助分布重要性采样方法" in result
    # 主体应保留「本论文」，不应出现全路径
    assert "本论文 | 核心创新点 | 辅助分布重要性采样方法" in result
    assert "academic/wiki/papers/test" not in result


def test_patch_repairs_subject_when_field_is_subject():
    """warning field=subject 时，应只替换 subject 列，object 保留原行。"""
    sem = "三元组:\niPEPS | 基于 | 投影纠缠对态projected entangled-pair state(PEPS)\n"
    repaired = "无限投影纠缠对态infinite projected entangled-pair state(iPEPS) | 基于 | 投影纠缠对态projected entangled-pair state(PEPS)\n"
    warnings = [{"section": "三元组",
                 "line": "iPEPS | 基于 | 投影纠缠对态projected entangled-pair state(PEPS)",
                 "issue": "bare_abbreviation", "field": "subject", "is_triple": True}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    assert "无限投影纠缠对态infinite projected entangled-pair state(iPEPS)" in result
    # object 保留原行（含完整 PEPS 释义），未被 LLM 输出替换
    assert "投影纠缠对态projected entangled-pair state(PEPS)" in result
    # object 列只出现一次（原行未被整行替换造成重复）
    assert result.count("projected entangled-pair state(PEPS)") == 1


def test_patch_decomposes_long_object_into_new_triples():
    """长客体含主谓宾时，LLM 拆解输出多行：替换行 + 新三元组，新行应追加到三元组段。"""
    sem = "三元组:\n本论文 | 核心创新点 | 基于自动微分的变分iPEPS方法\n"
    repaired = (
        "本论文 | 核心创新点 | 变分iPEPS\n"
        "变分iPEPS | 基于 | 自动微分\n"
    )
    warnings = [{"section": "三元组",
                 "line": "本论文 | 核心创新点 | 基于自动微分的变分iPEPS方法",
                 "issue": "descriptive_phrase", "field": "object", "is_triple": True}]
    result = module.patch_semantic_lines(sem, repaired, warnings)
    assert result is not None
    # 原行客体被替换为规范概念名
    assert "本论文 | 核心创新点 | 变分iPEPS" in result
    # 新三元组被追加到三元组段
    assert "变分iPEPS | 基于 | 自动微分" in result
    # 原长客体已消失
    assert "基于自动微分的变分iPEPS方法" not in result


def test_normalize_slots_dedups_duplicate_triples():
    """完全相同的三角组行应被机械去重，只留首条。"""
    text = "三元组:\n本论文 | 对比方法 | AlexNet\n本论文 | 对比方法 | AlexNet\n本论文 | 核心方法 | PEPS\n"
    result = module.normalize_slots(text)
    assert result.count("本论文 | 对比方法 | AlexNet") == 1
    assert result.count("本论文 | 核心方法 | PEPS") == 1


def test_validate_flags_duplicate_line():
    """修复后若引入重复三元组，validator 应作为 duplicate_line warning 检出。"""
    sem = (
        "三元组:\n"
        "本论文 | 未来展望 | 轻量级网络\n"
        "本论文 | 未来展望 | 轻量级网络\n"
    )
    with tempfile.TemporaryDirectory() as directory:
        semantic_path = Path(directory) / "semantic.txt"
        semantic_path.write_text(sem, encoding="utf-8")
        state = {"semantic_path": str(semantic_path), "wiki_path": "academic/wiki/papers/test"}
        errors, warnings = module.step_validate_semantics(state)
    assert not errors
    dup = [w for w in warnings if w.get("issue") == "duplicate_line"]
    assert len(dup) == 1
    assert dup[0]["is_triple"] is True

def test_handoff_to_agent_includes_full_warnings():
    sem = (
        "期刊:\nPRX Quantum\n三元组:\n"
        "本论文 | 核心方法 | DMRG\n"
        "本论文 | 核心创新点 | 首次将DMRG方法系统性应用于基态能量计算\n"
    )
    # 临时空图：确保 PRX/DMRG resolve miss → 保留 warning，独立于真实图状态
    import graph_lib
    old_db = graph_lib.GRAPH_DB
    with tempfile.TemporaryDirectory() as db_dir:
        graph_lib.GRAPH_DB = Path(db_dir) / "graph.db"
        conn = graph_lib.connect()
        graph_lib.init_schema(conn)
        conn.close()
        try:
            with tempfile.TemporaryDirectory(dir=module.REPO / "temp") as directory:
                sp = Path(directory) / "semantic.txt"
                sp.write_text(sem, encoding="utf-8")
                state = {
                    "transaction_id": "txn-h",
                    "semantic_path": str(sp.relative_to(module.REPO)),
                    "wiki_path": "academic/wiki/papers/h",
                    "status": "agent_required",
                }
                original_backend = module.ic.agent_task.ingest_backend
                try:
                    module.ic.agent_task.ingest_backend = lambda: "agent"
                    module.ic.handoff_to_agent(
                        state, "两级模型修复未通过", module.step_validate_semantics,
                        module._resume_cmd(state), module._validate_cmd(state),
                    )
                finally:
                    module.ic.agent_task.ingest_backend = original_backend
            assert state["status"] == "prepared"
            assert state["agent_task"]["schema"] == "agent-task-v1"
            assert state["semantic_path"].startswith("temp/")
            # 期刊/作者已改由确定性 metadata 生成，不再交弱 LLM 修复；语义 warning 仍完整保留。
            serialized_issues = json.dumps(state["agent_task"]["issues"], ensure_ascii=False)
            assert "PRX Quantum" not in serialized_issues
            assert "DMRG" in serialized_issues
            assert "--resume txn-h" in state["agent_task"]["commands"]["resume"]
        finally:
            graph_lib.GRAPH_DB = old_db


def test_validate_transaction_reports_warnings():
    import graph_lib as gl
    sem = (
        "期刊:\nPRX Quantum\n三元组:\n"
        "本论文 | 核心方法 | DMRG\n"
        "本论文 | 核心创新点 | 首次将DMRG方法系统性应用于基态能量计算\n"
    )
    with tempfile.TemporaryDirectory() as directory:
        sp = Path(directory) / "semantic.txt"
        sp.write_text(sem, encoding="utf-8")
        graph_path = Path(directory) / "graph.db"
        conn = sqlite3.connect(graph_path)
        gl.init_schema(conn)
        conn.close()
        original_graph_db = gl.GRAPH_DB
        state = {"semantic_path": str(sp), "wiki_path": "academic/wiki/papers/v",
                 "transaction_id": "txn-v", "paper_id": "v"}
        try:
            gl.GRAPH_DB = graph_path
            report = module.validate_transaction(state)
        finally:
            gl.GRAPH_DB = original_graph_db
    # proposition 不检查 keyword 缩写格式；概念 DMRG 仍上报非阻断 warning。
    assert report["status"] == "pass", f"全非阻断应 pass，got {report['status']}"
    assert not any(w["line"] == "PRX Quantum" for w in report["warnings"])
    assert any("DMRG" in w["line"] for w in report["warnings"])
    assert not any(w["issue"] == "descriptive_phrase" for w in report["warnings"])
    # 改革后所有 warning 均非阻断
    assert all(not w.get("blocking") for w in report["warnings"]), \
        f"不应有阻断型 warning: {[w for w in report['warnings'] if w.get('blocking')]}"


def test_find_ready_txn_matches_graph_ready_only():
    import json as _json
    with tempfile.TemporaryDirectory() as directory:
        original_repo = module.REPO
        try:
            module.REPO = Path(directory)
            sd = Path(directory) / "temp" / "inbox-state"
            sd.mkdir(parents=True)
            (sd / "a.json").write_text(_json.dumps({"source": "inbox/a.pdf", "status": "graph_ready"}))
            (sd / "b.json").write_text(_json.dumps({"source": "inbox/b.pdf", "status": "agent_required"}))
            (sd / "c.json").write_text(_json.dumps({"source": "inbox/c.pdf", "status": "completed"}))
            r = module.find_ready_txn("inbox/a.pdf")
            assert r and r["source"] == "inbox/a.pdf"
            assert module.find_ready_txn("inbox/b.pdf") is None
            assert module.find_ready_txn("inbox/c.pdf") is None
        finally:
            module.REPO = original_repo


def test_validate_before_commit_proposition_object_is_nonblocking():
    """proposition 改革：命题谓词(核心创新点)的 object 是命题，不再阻断校验。

    改革前 descriptive_phrase(field=object) 阻断 → 触发 3.6b 修复/agent handoff；
    改革后作为 proposition 节点入图，validate_before_commit 应返回空（无硬错误、无阻断 warning）。
    handoff 机制由 test_stop_for_semantic_errors_preserves_resume_context /
    test_handoff_to_agent_includes_full_warnings 单独覆盖。
    """
    sem = "期刊:\n物理学期刊\n三元组:\n本论文 | 核心创新点 | 首次将密度矩阵重整化群方法系统性应用于基态能量计算\n"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "semantic.txt").write_text(sem, encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = root
            state = {"semantic_path": "semantic.txt",
                     "wiki_path": "academic/wiki/papers/z", "transaction_id": "txn-z"}
            errors = module.ic.validate_before_commit(state, module.step_validate_semantics, module.NON_BLOCKING_ISSUES)
        finally:
           module.REPO = original_repo
    assert errors == [], f"命题 object 不应阻断，但仍返回错误: {errors}"


def test_nonblocking_semantic_warning_persists_quality_status():
    state = {
        "quality_warnings": [{"issue": "bibliographic_authors_incomplete", "detail": "x"}],
    }
    module._record_semantic_quality_warnings(state, [{
        "issue": "bare_abbreviation", "section": "三元组",
        "line": "本论文 | 核心方法 | DMRG", "reason": "unresolved abbreviation",
    }])
    assert state["quality_status"] == "degraded"
    assert state["semantic_warnings"][0]["issue"] == "bare_abbreviation"
    assert {warning["issue"] for warning in state["quality_warnings"]} == {
        "bibliographic_authors_incomplete", "semantic_bare_abbreviation",
    }
    module._record_semantic_quality_warnings(state, [])
    assert state["quality_status"] == "degraded", "bibliographic warning must remain"
    assert [warning["issue"] for warning in state["quality_warnings"]] == [
        "bibliographic_authors_incomplete"
    ]
    assert {warning["issue"] for warning in state["quality_warning_history"]} == {
        "bibliographic_authors_incomplete", "semantic_bare_abbreviation",
    }


def test_validate_before_commit_records_nonblocking_semantic_warning():
    state = {"quality_warnings": []}
    warning = {
        "issue": "bare_abbreviation", "section": "三元组",
        "line": "本论文 | 核心方法 | DMRG", "reason": "unresolved abbreviation",
    }
    errors = module.ic.validate_before_commit(
        state, lambda _state: ([], [warning]), module.NON_BLOCKING_ISSUES,
        module._record_semantic_quality_warnings,
    )
    assert errors == []
    assert state["semantic_warnings"] == [warning]
    assert state["quality_status"] == "degraded"


def test_step_extract_propositions_skips_when_no_propositions():
    """无命题谓词时 step_extract_propositions 直接跳过，不调 LLM。"""
    module.progress = lambda *a, **k: None
    sem = "三元组:\n本论文 | 研究关键词 | 纠缠熵\n本论文 | 核心方法 | MPS\n"
    called = []
    orig = module.call_json
    module.call_json = lambda *a, **k: called.append(1) or {"ok": True}
    try:
        with tempfile.TemporaryDirectory() as d:
            sp = Path(d) / "semantic.txt"
            sp.write_text(sem, encoding="utf-8")
            orig_repo = module.REPO
            try:
                module.REPO = Path(d)
                state = {"semantic_path": "semantic.txt", "wiki_path": "academic/wiki/papers/t"}
                ok, msg = module.step_extract_propositions(state)
                assert ok and msg == ""
                assert called == [], "无命题不应调 LLM"
                assert state["proposition_details"] == {
                    "proposition_count": 0,
                    "execution_mode": "deterministic",
                }
            finally:
                module.REPO = orig_repo
    finally:
        module.call_json = orig
        del module.progress


def test_step_extract_propositions_is_zero_llm_and_preserves_semantic():
    """有命题时也不调 LLM、不改 semantic，只登记稀疏编译状态。"""
    module.progress = lambda *a, **k: None
    sem = "三元组:\n本论文 | 核心创新点 | 证明ANTN超越矩阵乘积态matrix product state(MPS)\n"
    orig = module.call_json
    called = []
    module.call_json = lambda *a, **k: called.append((a, k)) or {"ok": False}
    try:
        with tempfile.TemporaryDirectory() as d:
            sp = Path(d) / "semantic.txt"
            sp.write_text(sem, encoding="utf-8")
            orig_repo = module.REPO
            try:
                module.REPO = Path(d)
                state = {"semantic_path": "semantic.txt", "wiki_path": "academic/wiki/papers/t"}
                ok, msg = module.step_extract_propositions(state)
                assert ok and msg == ""
                assert called == [], "稀疏命题编译不应调用 LLM"
                assert sp.read_text(encoding="utf-8") == sem, "稀疏编译不应改写 semantic"
                assert state["proposition_status"] == "sparse: 1 propositions"
                assert state["proposition_details"] == {
                    "proposition_count": 1,
                    "execution_mode": "deterministic",
                    "concept_links": "deterministic_graph_ingest",
                }
                assert not state.get("quality_warnings"), "确定性未匹配不是 degraded"
            finally:
                module.REPO = orig_repo
    finally:
        module.call_json = orig
        del module.progress


def test_run_prepare_does_not_record_proposition_llm_call():
    """3.6c 已是纯代码步骤，不得残留 LLM 计数。"""
    import inspect
    source = inspect.getsource(module.run_prepare)
    assert 'record_llm_call(state, "extract_propositions")' not in source


def test_run_prepare_passes_through_terminal_status():
    """resume 已完成/已就绪事务应原样返回（不重跑、不返回 None），由 run_one 决定是否写图。"""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "semantic.txt").write_text("三元组:\n本论文 | 核心方法 | 测试\n", encoding="utf-8")
        original_repo = module.REPO
        original_save = module.inbox_state.save
        try:
            module.REPO = root
            module.inbox_state.save = lambda tid, s: None
            for status in ("graph_ready", "completed"):
                state = {"status": status, "semantic_path": "semantic.txt",
                         "wiki_path": "academic/wiki/papers/g", "transaction_id": "txn-g",
                         "paper_id": "g", "source": "inbox/g.pdf"}
                result = module.run_prepare(state)
                assert result is not None, f"run_prepare returned None for status={status}"
                assert result["status"] == status, f"status changed: {status} → {result['status']}"
        finally:
            module.REPO = original_repo
            module.inbox_state.save = original_save


def _inbox_batch_harness(prep_states, commit_to="completed", selected=None):
    """跑 run_inbox_batch，用桩替换 prepare/commit；返回 (exit_code, stdout, calls)。"""
    import io, contextlib
    calls = {"prepare": [], "commit": []}
    def fake_phase(state, verbose, fn):
        name = state["source"].split("/")[-1]
        if fn is module.run_prepare:
            calls["prepare"].append(name)
            return dict(prep_states[name])
        calls["commit"].append(name)
        s = dict(prep_states[name]); s["status"] = commit_to; return s
    orig = (module.REPO, module.inbox_pdf_paths, module.find_ready_txn,
            module.new_state_for_pdf, module._run_phase)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        inbox = root / "inbox"; inbox.mkdir()
        names = list(prep_states)
        for n in names:
            (inbox / n).write_bytes(b"x")
        try:
            module.REPO = root
            module.inbox_pdf_paths = lambda: [inbox / n for n in names]
            module.find_ready_txn = lambda src: None
            module.new_state_for_pdf = lambda p: {
                "source": "inbox/" + p.name, "transaction_id": "t-" + p.stem,
                "paper_id": p.stem, "status": "init"}
            module._run_phase = fake_phase
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = module.run_inbox_batch(False, selected)
        finally:
            (module.REPO, module.inbox_pdf_paths, module.find_ready_txn,
             module.new_state_for_pdf, module._run_phase) = orig
    return code, buf.getvalue(), calls


def test_paper_batch_uses_only_classified_paths():
    states = {name: {"source": "inbox/" + name, "transaction_id": name, "paper_id": name,
                     "status": "graph_ready"} for name in ("selected.pdf", "later.pdf")}
    _, _, calls = _inbox_batch_harness(states, selected=["inbox/selected.pdf"])
    assert calls == {"prepare": ["selected.pdf"], "commit": ["selected.pdf"]}


def test_run_inbox_batch_barrier_holds_when_not_ready():
    code, out, calls = _inbox_batch_harness({
        "a.pdf": {"source": "inbox/a.pdf", "status": "graph_ready", "transaction_id": "t-a", "paper_id": "a"},
        "b.pdf": {"source": "inbox/b.pdf", "status": "agent_required", "transaction_id": "t-b", "paper_id": "b", "errors": ["w"]},
    })
    assert code == 1
    assert sorted(calls["prepare"]) == ["a.pdf", "b.pdf"]
    assert calls["commit"] == [], "barrier must hold: no commit when a paper is not ready"
    assert '"phase": "prepare"' in out and '"status": "partial"' in out
    payload = json.loads(out)
    assert payload["schema"] == "ingest-result-v1"
    assert payload["workflow_status"] == "awaiting_agent"
    assert payload["terminal"] is False
    assert payload["counts"]["total"] == 2
    assert sum(payload["counts"][key] for key in module.inbox_state.PUBLIC_WORKFLOW_STATUSES) == 2
    failed_item = next(item for item in payload["items"] if item["status"] == "agent_required")
    assert failed_item["failure_disposition"]["category"] == "semantic_decision"
    assert failed_item["failure_disposition"]["owner"] == "host_agent"


def test_run_inbox_batch_commits_when_all_ready():
    code, out, calls = _inbox_batch_harness({
        "a.pdf": {"source": "inbox/a.pdf", "status": "graph_ready", "transaction_id": "t-a", "paper_id": "a"},
        "b.pdf": {"source": "inbox/b.pdf", "status": "graph_ready", "transaction_id": "t-b", "paper_id": "b"},
    })
    assert code == 0
    assert sorted(calls["prepare"]) == ["a.pdf", "b.pdf"]
    assert calls["commit"] == ["a.pdf", "b.pdf"], "phase 2 must commit all ready papers"
    assert '"phase": "commit"' in out and '"status": "completed"' in out
    payload = json.loads(out)
    assert payload["workflow_status"] == "completed"
    assert payload["terminal"] is True
    assert payload["counts"]["completed"] == 2


def test_ingest_result_distinguishes_invocation_from_commit():
    state = {
        "status": "prepared", "transaction_id": "txn-await",
        "agent_task": {"schema": "agent-task-v1", "commands": {"check": "check-it"}},
    }
    payload = module.inbox_state.output_payload(state, {
        "status": "prepared", "agent_task": state["agent_task"],
    })
    assert payload["schema"] == "ingest-result-v1"
    assert payload["invocation_status"] == "ok"
    assert payload["workflow_status"] == "awaiting_agent"
    assert payload["terminal"] is False
    assert payload["committed"] is False
    assert payload["state_ref"].endswith("txn-await.json")
    assert payload["next_actions"] == {"check": "check-it"}


def test_generic_graph_input_cannot_create_protected_hub_route():
    import graph_ingest
    try:
        graph_ingest.reject_protected_edge_proposals([{
            "subject": "academic/wiki/papers/a",
            "predicate": "主要研究",
            "object": "academic/wiki/hubs/h",
        }], "academic/wiki/papers/a")
    except ValueError as exc:
        assert "受保护边" in str(exc)
    else:
        raise AssertionError("generic graph input must not create protected route")


def test_run_inbox_batch_prepare_uses_bounded_parallelism_and_serial_commit():
    import contextlib
    import io
    import threading
    import time
    active = 0
    max_active = 0
    commit_order = []
    lock = threading.Lock()
    original = (module.REPO, module.inbox_pdf_paths, module.find_ready_txn,
                module.new_state_for_pdf, module._run_phase)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        inbox = root / "inbox"
        inbox.mkdir()
        paths = [inbox / name for name in ("a.pdf", "b.pdf", "c.pdf")]
        for path in paths:
            path.write_bytes(b"x")
        def fake_phase(state, verbose, fn):
            nonlocal active, max_active
            if fn is module.run_prepare:
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                time.sleep(0.03)
                with lock:
                    active -= 1
                return {**state, "status": "graph_ready"}
            commit_order.append(state["source"])
            return {**state, "status": "completed"}
        try:
            module.REPO = root
            module.inbox_pdf_paths = lambda: paths
            module.find_ready_txn = lambda source: None
            module.new_state_for_pdf = lambda path: {
                "source": "inbox/" + path.name,
                "transaction_id": "t-" + path.stem,
                "paper_id": path.stem,
                "status": "init",
            }
            module._run_phase = fake_phase
            with contextlib.redirect_stdout(io.StringIO()):
                assert module.run_inbox_batch(False) == 0
        finally:
            (module.REPO, module.inbox_pdf_paths, module.find_ready_txn,
             module.new_state_for_pdf, module._run_phase) = original
    assert max_active == 2, f"prepare 并发上限应为2，got {max_active}"
    assert commit_order == ["inbox/a.pdf", "inbox/b.pdf", "inbox/c.pdf"]


def test_is_blocking_warning_descriptive_phrase_is_nonblocking():
    """proposition 改革：descriptive_phrase（subject 与 object）均为非阻断。

    命题谓词(核心创新点/局限性/未来展望)的 object 现作为 proposition 节点入图，
    不再触发 3.6b LLM 局部重写；bare_abbreviation 仍非阻断；
    duplicate_line / 未知 issue 仍阻断。
    """
    is_blocking = lambda w: module.ic.is_blocking_warning(w, module.NON_BLOCKING_ISSUES)
    # 命题 object 现非阻断（改革核心）
    assert is_blocking({"issue": "descriptive_phrase", "field": "object"}) is False
    # 主体侧仍非阻断
    assert is_blocking({"issue": "descriptive_phrase", "field": "subject"}) is False
    # 图入库期 warning 不带 field，也应非阻断
    assert is_blocking({"issue": "descriptive_phrase"}) is False
    # bare_abbreviation 仍非阻断
    assert is_blocking({"issue": "bare_abbreviation"}) is False
    # duplicate_line 仍阻断（机械去重）
    assert is_blocking({"issue": "duplicate_line"}) is True
    # 未知 issue 默认阻断
    assert is_blocking({"issue": "unknown_issue"}) is True



# ===== from_raw / reingest / clean 对齐测试 =====

def test_raw_cli_uses_archived_paper_owner_and_preserves_exit_status():
    """The compatibility CLI must not create the obsolete content-only task."""
    from unittest.mock import patch
    raw_arg = "academic/raw/references/paper with spaces $(literal)/paper.md"
    for exit_code, verbose in ((0, False), (7, True)):
        argv = ["ingest_paper.py", "--raw", raw_arg]
        if verbose:
            argv.append("--verbose")
        with patch.object(sys, "argv", argv), \
                patch.object(module, "new_state_for_raw", side_effect=AssertionError(
                    "raw CLI entered the obsolete content-only task path")), \
                patch.object(module.subprocess, "run") as delegated:
            delegated.return_value.returncode = exit_code
            try:
                module.main()
            except SystemExit as exc:
                assert exc.code == exit_code
            else:
                raise AssertionError("delegated exit status was not propagated")
            command = delegated.call_args.args[0]
            assert command[:3] == [sys.executable, str(module.REPO / ".scripts/re_ingest.py"), "--raw"]
            assert command[3] == raw_arg  # One literal argument, no shell expansion.
            assert ("--verbose" in command) == verbose
            assert "--force" not in command
            assert not delegated.call_args.kwargs.get("shell")
            assert "env" not in delegated.call_args.kwargs  # Preserve the caller's backend.
            assert not delegated.call_args.kwargs.get("capture_output")


def test_new_state_for_raw_sets_from_raw_flag():
    """from_raw 模式：raw 已在位，跳过 dedup+extract，状态从 write_wiki 开始。"""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "smith-2020-test-paper"
        raw_dir.mkdir(parents=True)
        (raw_dir / "paper.md").write_text("# Test", encoding="utf-8")
        original_repo = module.REPO
        try:
            module.REPO = root
            state = module.new_state_for_raw(raw_dir / "paper.md")
        finally:
            module.REPO = original_repo
    assert state["from_raw"] is True
    assert state["status"] == "write_wiki"
    assert state["paper_id"] == "smith-2020-test-paper"
    assert state["raw_dir"] == "academic/raw/references/smith-2020-test-paper"
    assert state["wiki_path"] == "academic/wiki/papers/smith-2020-test-paper"
    assert state["source"].endswith("paper.md")
    assert state["bibliographic_meta"] == {}


def test_step_update_graph_clean_passes_flag():
    """clean=True 时 graph_ingest 命令含 --clean；clean=False 时不含。"""
    import ingest_common as ic
    captured = []
    original_run = ic.run_tracked
    try:
        def fake_run(cmd, repo, state=None, label=None):
            captured.append(cmd)
            return '{"edges_added": 5}'
        ic.run_tracked = fake_run
        state = {"wiki_path": "academic/wiki/papers/test", "semantic_path": "temp/test.sem"}
        ic.step_update_graph(state, module.REPO, clean=True)
        assert "--clean" in captured[0]
        state2 = {"wiki_path": "academic/wiki/papers/test2", "semantic_path": "temp/test2.sem"}
        ic.step_update_graph(state2, module.REPO, clean=False)
        assert "--clean" not in captured[1]
    finally:
        ic.run_tracked = original_run


def test_step_update_graph_default_no_clean():
    """默认（不传 clean）不加 --clean，保持 inbox create 行为不变。"""
    import ingest_common as ic
    captured = []
    original_run = ic.run_tracked
    try:
        def fake_run(cmd, repo, state=None, label=None):
            captured.append(cmd)
            return '{"edges_added": 3}'
        ic.run_tracked = fake_run
        state = {"wiki_path": "academic/wiki/papers/test", "semantic_path": "temp/test.sem"}
        ic.step_update_graph(state, module.REPO)
        assert "--clean" not in captured[0]
    finally:
        ic.run_tracked = original_run


def test_graph_navigation_soft_gaps_degrade_quality_status():
    state = {
        "quality_warnings": [],
        "graph_report": {"graph_delta": {
            "subgraph": {"semantic_edges": 3},
            "query_probes": {
                "boundary_total": 11,
                "boundary_reachable_within_2": 8,
                "ambiguous_mentions": 3,
            },
        }},
    }
    module._record_graph_quality_warnings(state)
    assert [warning["issue"] for warning in state["quality_warnings"]] == [
        "graph_semantic_coverage_sparse",
        "graph_navigation_incomplete",
        "graph_navigation_ambiguous",
    ]

    state["graph_report"]["graph_delta"]["subgraph"]["semantic_edges"] = 4
    state["graph_report"]["graph_delta"]["query_probes"] = {
        "boundary_total": 4,
        "boundary_reachable_within_2": 4,
        "ambiguous_mentions": 0,
    }
    module._record_graph_quality_warnings(state)
    assert state["quality_warnings"] == []


def test_sparse_slots_retry_is_bounded_and_keeps_higher_coverage():
    import tempfile
    from pathlib import Path

    old_repo = module.REPO
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            semantic_path = module.REPO / "slots.txt"
            semantic_path.write_text("first", encoding="utf-8")
            state = {
                "semantic_path": "slots.txt",
                "slots_content": "first",
                "semantic_triple_count": 2,
                "slots_retry": 0,
            }
            assert module._handle_sparse_slots(state) == "retry"
            assert state["sparse_slots_retry"] == 1
            assert state["slots_content"] == ""
            assert state["_skip_wiki_for_slots_resume"] is True
            assert "成功解析 2 条 Worker 三元组" in state["slots_errors"][0]
            assert state["_sparse_slots_best"]["content"] == "first"

            semantic_path.write_text("worse", encoding="utf-8")
            state["slots_content"] = "worse"
            state["semantic_triple_count"] = 1
            assert module._handle_sparse_slots(state) == "restored"
            assert state["slots_content"] == "first"
            assert semantic_path.read_text(encoding="utf-8") == "first"
            assert state["semantic_coverage"] == {
                "minimum": module.MIN_SEMANTIC_TRIPLES,
                "selected_count": 2,
                "retry_count": 1,
                "status": "sparse",
            }
    finally:
        module.REPO = old_repo


def test_step_finalize_tail_skip_index():
    """skip_index=True 时跳过 index.md，仅写 log.md + catalog。"""
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "academic" / "wiki").mkdir(parents=True)
        log_path = root / "academic" / "wiki" / "log.md"
        index_path = root / "academic" / "wiki" / "index.md"
        config = {
            "doc_id_key": "paper_id",
            "get_log_path": lambda state, REPO: log_path,
            "get_index_path": lambda state, REPO: index_path,
            "skip_index": True,
            "build_log_entry": lambda ctx: f"## re-ingest {ctx['doc_id']}\n",
        }
        original_run = ic.run
        try:
            ic.run = lambda cmd, repo: ''
            state = {"paper_id": "test-2020", "wiki_path": "academic/wiki/papers/test-2020",
                     "graph_report": {"edges_added": 10}}
            ok, msg = ic.step_finalize_tail(state, root, config)
            assert ok, f"should succeed: {msg}"
            assert log_path.exists(), "log.md should be written"
            assert not index_path.exists(), "index.md should be skipped"
        finally:
            ic.run = original_run


def test_step_finalize_tail_no_skip_writes_index():
    """skip_index 未设或 False 时正常写 index.md。"""
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "academic" / "wiki").mkdir(parents=True)
        log_path = root / "academic" / "wiki" / "log.md"
        index_path = root / "academic" / "wiki" / "index.md"
        config = {
            "doc_id_key": "paper_id",
            "get_log_path": lambda state, REPO: log_path,
            "get_index_path": lambda state, REPO: index_path,
            "build_log_entry": lambda ctx: f"## ingest {ctx['doc_id']}\n",
        }
        original_run = ic.run
        try:
            ic.run = lambda cmd, repo: ''
            state = {"paper_id": "test-2020", "wiki_path": "academic/wiki/papers/test-2020",
                     "graph_report": {"edges_added": 5}}
            ok, msg = ic.step_finalize_tail(state, root, config)
            assert ok, f"should succeed: {msg}"
            assert log_path.exists(), "log.md should be written"
            assert index_path.exists(), "index.md should be written"
        finally:
            ic.run = original_run


def test_step_finalize_tail_registers_declared_source_fingerprint():
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        log_path = root / "academic/wiki/log.md"
        index_path = root / "academic/wiki/index.md"
        source = root / "academic/raw/conferences/demo.txt"
        source.parent.mkdir(parents=True)
        source.write_text("meeting source", encoding="utf-8")
        config = {
            "doc_id_key": "meeting_id",
            "get_log_path": lambda state, REPO: log_path,
            "get_index_path": lambda state, REPO: index_path,
            "build_log_entry": lambda ctx: f"## ingest {ctx['doc_id']}\n",
            "fingerprint_artifact": lambda state, REPO: {
                "source_path": source, "text_path": source, "source_kind": "txt",
            },
        }
        original_run = ic.run
        try:
            ic.run = lambda cmd, repo: ""
            state = {"meeting_id": "demo", "wiki_path": "academic/wiki/conferences/demo",
                     "graph_report": {"edges_added": 1}}
            ok, msg = ic.step_finalize_tail(state, root, config)
            assert ok, msg
            assert state["source_fingerprint"]["raw_path"] == "academic/raw/conferences/demo.txt"
            assert ic.sf.lookup_exact(
                source, db_path=root / "cross-domain/source-fingerprints.db", repo=root,
            )
        finally:
            ic.run = original_run


def test_step_finalize_tail_fingerprint_failure_is_nonblocking():
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "academic/raw/conferences/demo.txt"
        source.parent.mkdir(parents=True)
        source.write_text("meeting source", encoding="utf-8")
        config = {
            "doc_id_key": "meeting_id",
            "get_log_path": lambda state, REPO: root / "academic/wiki/log.md",
            "get_index_path": lambda state, REPO: root / "academic/wiki/index.md",
            "build_log_entry": lambda ctx: f"## ingest {ctx['doc_id']}\n",
            "fingerprint_artifact": lambda state, REPO: {"source_path": source},
        }
        original_run, original_register = ic.run, ic.sf.register_source
        try:
            ic.run = lambda cmd, repo: ""
            ic.sf.register_source = lambda *args, **kwargs: (_ for _ in ()).throw(OSError("index unavailable"))
            state = {"meeting_id": "demo", "wiki_path": "academic/wiki/conferences/demo",
                     "graph_report": {"edges_added": 1}}
            ok, msg = ic.step_finalize_tail(state, root, config)
            assert ok, msg
            assert state["quality_warnings"] == [{
                "issue": "fingerprint_register_failed", "detail": "index unavailable",
            }]
        finally:
            ic.run, ic.sf.register_source = original_run, original_register


def test_step_finalize_tail_frontier_failure_is_nonblocking():
    """Frontier 后置候选捕获失败只记 warning，不得让事实摄入失败。"""
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "academic" / "wiki").mkdir(parents=True)
        log_path = root / "academic" / "wiki" / "log.md"
        index_path = root / "academic" / "wiki" / "index.md"
        config = {
            "doc_id_key": "paper_id",
            "get_log_path": lambda state, REPO: log_path,
            "get_index_path": lambda state, REPO: index_path,
            "build_log_entry": lambda ctx: f"## ingest {ctx['doc_id']}\n",
            "frontier_capture": True,
        }
        original_run, original_subprocess = ic.run, ic.subprocess.run
        try:
            ic.run = lambda cmd, repo: ''
            ic.subprocess.run = lambda *a, **kw: type("R", (), {
                "returncode": 1, "stdout": "", "stderr": "simulated frontier failure",
            })()
            state = {"paper_id": "test-2020", "wiki_path": "academic/wiki/papers/test-2020",
                     "graph_report": {"edges_added": 5}}
            ok, msg = ic.step_finalize_tail(state, root, config)
            assert ok, f"Frontier 失败不应阻断 ingest: {msg}"
            assert any("Frontier 候选捕获失败" in item for item in state.get("warnings", []))
        finally:
            ic.run, ic.subprocess.run = original_run, original_subprocess


def test_finalize_tail_config_from_raw_log():
    """from_raw=True 时 log 文案含「raw 已在位」，不含「inbox PDF」。"""
    config = module.FINALIZE_TAIL_CONFIG
    ctx_from_raw = {
        "today": "2026-08-13", "doc_id": "smith-2020-test", "page_name": "smith-2020-test",
        "title": "Test Paper", "edges": 15,
        "report": {"derived_directions": {}}, "state": {"from_raw": True}, "fm": {},
    }
    entry = config["build_log_entry"](ctx_from_raw)
    assert "raw 已在位" in entry
    assert "inbox PDF" not in entry

    ctx_inbox = {**ctx_from_raw, "state": {}}
    entry_inbox = config["build_log_entry"](ctx_inbox)
    assert "inbox PDF" in entry_inbox
    assert "raw 已在位" not in entry_inbox


def test_reingest_state_has_reingest_flag():
    """re-ingest 状态带 reingest=True，run_prepare 会走 propositions_done 分支。"""
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "doe-2019-example"
        raw_dir.mkdir(parents=True)
        (raw_dir / "paper.md").write_text("# Example", encoding="utf-8")
        original_repo, original_ri_repo = module.REPO, ri.REPO
        original_temp = ri.TEMP_REINGEST
        try:
            module.REPO = root
            ri.REPO = root
            ri.TEMP_REINGEST = root / "temp" / "reingest-extract"
            state = ri.new_state_for_reingest("doe-2019-example", "academic/raw/references/doe-2019-example/paper.md")
        finally:
            module.REPO = original_repo
            ri.REPO = original_ri_repo
            ri.TEMP_REINGEST = original_temp
    assert state["reingest"] is True
    assert state["paper_id"] == "doe-2019-example"
    assert state["status"] == "write_wiki"
    assert state["bibliographic_meta"] == {}


def test_reingest_prepare_persists_declared_proposition_transition():
    state = {"transaction_id": "txn-reingest-transition", "status": "finalize", "reingest": True}
    saved_statuses = []
    originals = (
        module.inbox_state.save,
        module.step_extract_propositions,
        module.record_predicate_candidates,
        module.agent_workspace_hash_errors,
        module.ic.validate_before_commit,
    )
    try:
        module.inbox_state.save = lambda _txn, current: saved_statuses.append(current["status"])
        module.step_extract_propositions = lambda _state: (True, "")
        module.record_predicate_candidates = lambda _state: None
        module.agent_workspace_hash_errors = lambda *_args, **_kwargs: []
        module.ic.validate_before_commit = lambda *_args, **_kwargs: []
        result = module.run_prepare(state)
    finally:
        (
            module.inbox_state.save,
            module.step_extract_propositions,
            module.record_predicate_candidates,
            module.agent_workspace_hash_errors,
            module.ic.validate_before_commit,
        ) = originals
    assert result["status"] == "propositions_done"
    assert saved_statuses == ["propositions", "propositions", "propositions_done"]


def test_reingest_state_copies_archived_pdf_for_agent_workspace():
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "doe-2019-example"
        raw_dir.mkdir(parents=True)
        (raw_dir / "paper.md").write_text("# Example", encoding="utf-8")
        (raw_dir / "paper.pdf").write_bytes(b"archived-pdf")
        original_repo, original_ri_repo = module.REPO, ri.REPO
        original_temp = ri.TEMP_REINGEST
        try:
            module.REPO = root
            ri.REPO = root
            ri.TEMP_REINGEST = root / "temp" / "reingest-extract"
            state = ri.new_state_for_reingest(
                "doe-2019-example",
                "academic/raw/references/doe-2019-example/paper.md",
            )
            copied_pdf = (root / state["extract_dir"] / "paper.pdf").read_bytes()
        finally:
            module.REPO = original_repo
            ri.REPO = original_ri_repo
            ri.TEMP_REINGEST = original_temp
    assert copied_pdf == b"archived-pdf"


def test_reingest_repairs_archived_bibliography_without_mutating_raw():
    """旧 Raw 锁错书目只在事务状态修正，source.yaml 保持不可变。"""
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "acin-2018-roadmap"
        raw_dir.mkdir(parents=True)
        raw_md = raw_dir / "paper.md"
        raw_md.write_text(
            "# The roadmap\n\nwrapper\n\n# The roadmap\n"
            "Antonio Acín, Immanuel Bloch, Harry Buhrman\n",
            encoding="utf-8",
        )
        source_yaml = raw_dir / "source.yaml"
        original_source = (
            "bibliographic:\n"
            "  title: PHYSICAL REVIEW B 96, 195145 (2017) Machine learning topological states\n"
            "  authors:\n"
            "  - Antonio Acín\n"
        )
        source_yaml.write_text(original_source, encoding="utf-8")
        original_repo, original_ri_repo = module.REPO, ri.REPO
        original_temp = ri.TEMP_REINGEST
        try:
            module.REPO = root
            ri.REPO = root
            ri.TEMP_REINGEST = root / "temp" / "reingest-extract"
            state = ri.new_state_for_reingest(
                "acin-2018-roadmap",
                "academic/raw/references/acin-2018-roadmap/paper.md",
            )
            source_after = source_yaml.read_text(encoding="utf-8")
        finally:
            module.REPO = original_repo
            ri.REPO = original_ri_repo
            ri.TEMP_REINGEST = original_temp
    assert state["bibliographic_meta"]["title"] == "Machine learning topological states"
    assert state["bibliographic_meta"]["authors"] == [
        "Antonio Acín", "Immanuel Bloch", "Harry Buhrman",
    ]
    assert {item["field"] for item in state["bibliographic_corrections"]} == {"title", "authors"}
    assert source_after == original_source


def test_repair_archived_bibliography_expands_truncated_surname_particle():
    md_text = (
        "# Energy as a Detector of Nonlocality of Many-Body Spin Systems\n\n"
        "J. Tura, G. De las Cuevas, R. Augusiak, M. Lewenstein, A. Acín, and J. I. Cirac\n"
    )
    bibliography = {
        "authors": [
            "J. Tura", "G. De", "R. Augusiak", "M. Lewenstein", "A. Acín", "J. I. Cirac",
        ],
    }
    repaired, corrections = module.repair_archived_bibliography(bibliography, md_text)
    assert repaired["authors"] == [
        "J. Tura", "G. De las Cuevas", "R. Augusiak", "M. Lewenstein",
        "A. Acín", "J. I. Cirac",
    ]
    assert corrections == [{
        "field": "authors",
        "reason": "complete_repeated_title_author_block",
        "before": bibliography["authors"],
        "after": repaired["authors"],
    }]


def test_reingest_runs_evidence_bound_bibliographic_review():
    """re-ingest must not bypass the candidate-id bibliography Worker gate."""
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_dir = root / "academic" / "raw" / "references" / "terilla-2020-example"
        raw_dir.mkdir(parents=True)
        raw_md = raw_dir / "paper.md"
        raw_md.write_text(
            "# Modeling sequences with quantum states\n\n"
            "Tai-Danae Bradley, E M Stoudenmire and John Terilla\n",
            encoding="utf-8",
        )
        source_yaml = raw_dir / "source.yaml"
        original_source = (
            "bibliographic:\n"
            "  title: Modeling sequences with quantum states\n"
            "  authors:\n"
            "  - Tai-Danae Bradley ,E M Stoudenmire ,John Terilla\n"
        )
        source_yaml.write_text(original_source, encoding="utf-8")
        corrected = {
            "title": "Modeling sequences with quantum states",
            "authors": ["Tai-Danae Bradley", "E M Stoudenmire", "John Terilla"],
            "year": "2020",
        }
        calls = []
        original_repo, original_ri_repo = module.REPO, ri.REPO
        original_temp = ri.TEMP_REINGEST
        original_review = ri.ip.review_bibliographic_metadata
        original_record = ri.ip._record_bibliographic_quality_warnings
        try:
            module.REPO = root
            ri.REPO = root
            ri.TEMP_REINGEST = root / "temp" / "reingest-extract"
            state = ri.new_state_for_reingest(
                "terilla-2020-example",
                "academic/raw/references/terilla-2020-example/paper.md",
            )
            ri.ip.review_bibliographic_metadata = lambda bibliography, text, txn, **_kwargs: (
                calls.append((bibliography, text, txn))
                or {
                    "ok": True,
                    "status": "ok",
                    "bibliographic": corrected,
                    "review": {"review_status": "corrected"},
                    "decision": {"protocol_version": "candidate-id-v2"},
                    "candidates": {},
                    "catalog": {},
                    "input_hash": "hash",
                    "worker": {"api_called": True},
                }
            )
            ri.ip._record_bibliographic_quality_warnings = lambda *_args: None
            assert ri.review_reingest_bibliography(state) is True
            source_after = source_yaml.read_text(encoding="utf-8")
        finally:
            module.REPO = original_repo
            ri.REPO = original_ri_repo
            ri.TEMP_REINGEST = original_temp
            ri.ip.review_bibliographic_metadata = original_review
            ri.ip._record_bibliographic_quality_warnings = original_record
    assert len(calls) == 1
    assert calls[0][2] == state["transaction_id"]
    assert state["bibliographic_meta"]["authors"] == corrected["authors"]
    assert state["bibliographic_review"]["worker"]["api_called"] is True
    assert source_after == original_source


def test_reingest_api_defers_bibliography_to_combined_workspace():
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "reingest-extract" / "txn-api-combined"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text("# Paper\n\nAlice Example\n", encoding="utf-8")
        state = {
            "transaction_id": "txn-api-combined", "status": "write_wiki",
            "extract_dir": "temp/reingest-extract/txn-api-combined",
            "bibliographic_meta": {},
        }
        seen = {}
        original_repo = ri.REPO
        original_backend = ri.agent_task.ingest_backend
        original_review = ri.ip.review_bibliographic_metadata
        original_prepare = ri.ip.prepare_agent_workspace_handoff
        try:
            ri.REPO = root
            ri.agent_task.ingest_backend = lambda: "api"
            ri.ip.review_bibliographic_metadata = lambda *_args, **kwargs: (
                seen.update(kwargs)
                or {
                    "ok": False, "status": "prepared", "candidates": {"title": ["Paper"]},
                    "catalog": {"fields": {}}, "input_hash": "combined", "worker": {},
                }
            )
            ri.ip.prepare_agent_workspace_handoff = lambda *_args, **_kwargs: (
                _ for _ in ()
            ).throw(AssertionError("API re-ingest must not prepare an Agent task"))
            assert ri.review_reingest_bibliography(state) is True
        finally:
            ri.REPO = original_repo
            ri.agent_task.ingest_backend = original_backend
            ri.ip.review_bibliographic_metadata = original_review
            ri.ip.prepare_agent_workspace_handoff = original_prepare
    assert seen["agent_workspace"] is True
    assert state["bibliographic_review"]["status"] == "prepared"
    assert "agent_task" not in state


def test_reingest_bibliographic_worker_escalates_without_prepare_commit():
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "reingest-extract" / "txn-review"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text("# Paper\nAlice and Bob\n", encoding="utf-8")
        state = {
            "transaction_id": "txn-review",
            "status": "write_wiki",
            "extract_dir": "temp/reingest-extract/txn-review",
            "bibliographic_meta": {"authors": ["Alice and Bob"]},
        }
        original_repo = ri.REPO
        original_review = ri.ip.review_bibliographic_metadata
        try:
            ri.REPO = root
            ri.ip.review_bibliographic_metadata = lambda *_args, **_kwargs: {
                "ok": False,
                "status": "agent_required",
                "agent_prompt": "review authors",
                "input_hash": "hash",
                "worker": {"api_called": True},
            }
            assert ri.review_reingest_bibliography(state) is False
        finally:
            ri.REPO = original_repo
            ri.ip.review_bibliographic_metadata = original_review
    assert state["status"] == "agent_required"
    assert state["pre_handoff_status"] == "write_wiki"
    assert "re_ingest.py --resume txn-review" in state["agent_prompt"]


def test_reingest_agent_backend_returns_current_agent_task():
    """Agent re-ingest uses one prepared workspace and never the API handoff state."""
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp" / "reingest-extract" / "txn-agent"
        extract_dir.mkdir(parents=True)
        paper_md = extract_dir / "paper.md"
        paper_md.write_text("# Paper\nAlice and Bob\n", encoding="utf-8")
        state = {
            "transaction_id": "txn-agent",
            "status": "write_wiki",
            "extract_dir": "temp/reingest-extract/txn-agent",
            "source": "academic/raw/references/paper/paper.md",
            "raw_dir": "academic/raw/references/paper",
            "wiki_path": "academic/wiki/papers/paper",
            "paper_id": "paper",
            "bibliographic_meta": {},
            "errors": [],
        }
        original_repo = ri.REPO
        original_backend = ri.agent_task.ingest_backend
        original_review = ri.ip.review_bibliographic_metadata
        original_prepare = ri.ip.prepare_agent_workspace_handoff
        seen = {}
        try:
            ri.REPO = root
            ri.agent_task.ingest_backend = lambda: "agent"
            ri.ip.review_bibliographic_metadata = lambda *_args, **kwargs: (
                seen.update(kwargs)
                or {"ok": False, "status": "prepared", "catalog": {}, "worker": {}}
            )

            def fake_prepare(current, _result, source):
                assert source == paper_md
                current["agent_workspace"] = {
                    "protocol_version": ri.ip.AGENT_WORKSPACE_PROTOCOL,
                    "output_path": "temp/reingest-extract/txn-agent/agent-workspace.txt",
                }
                ri.agent_task.prepare(
                    current,
                    kind="ingest_paper",
                    transaction_id=current["transaction_id"],
                    inputs=[{"name": "paper", "path": str(source.relative_to(root))}],
                    outputs=[{
                        "name": "workspace",
                        "path": "temp/reingest-extract/txn-agent/agent-workspace.txt",
                        "format": ri.ip.AGENT_WORKSPACE_PROTOCOL,
                    }],
                    protocol={"name": ri.ip.AGENT_WORKSPACE_PROTOCOL},
                )

            ri.ip.prepare_agent_workspace_handoff = fake_prepare
            assert ri.review_reingest_bibliography(state) is False
        finally:
            ri.REPO = original_repo
            ri.agent_task.ingest_backend = original_backend
            ri.ip.review_bibliographic_metadata = original_review
            ri.ip.prepare_agent_workspace_handoff = original_prepare
    assert seen["agent_workspace"] is True
    assert state["status"] == "prepared"
    assert state["agent_task"]["kind"] == "re_ingest_paper"
    assert state["agent_task"]["commands"]["resume"].endswith(
        "re_ingest.py --resume txn-agent"
    )
    assert "agent_required" not in state


def test_reingest_api_bibliographic_handoff_resumes_through_review_gate():
    """API manual bibliography review must not skip directly to propositions."""
    import contextlib
    import io
    import re_ingest as ri

    state = {
        "transaction_id": "txn-api-review",
        "status": "agent_required",
        "agent_required": True,
        "paper_id": "paper",
        "bibliographic_review": {"status": "agent_required"},
        "errors": [],
    }
    calls = []
    originals = (
        ri.inbox_state.load, ri.inbox_state.save,
        ri.ip._resume_bibliographic_review, ri.ip.run_prepare,
        ri.commit_wiki_and_graph,
    )
    try:
        ri.inbox_state.load = lambda _txn: state
        ri.inbox_state.save = lambda *_args: None

        def resume_review(current):
            calls.append("bibliography")
            current["status"] = "write_wiki"
            current["bibliographic_review"] = {"status": "ok"}
            return True

        ri.ip._resume_bibliographic_review = resume_review
        ri.ip.run_prepare = lambda current: ({**current, "status": "propositions_done"})
        ri.commit_wiki_and_graph = lambda current: ({**current, "status": "completed"})
        with contextlib.redirect_stdout(io.StringIO()):
            result = ri.resume_reingest("txn-api-review", verbose=True)
    finally:
        (
            ri.inbox_state.load, ri.inbox_state.save,
            ri.ip._resume_bibliographic_review, ri.ip.run_prepare,
            ri.commit_wiki_and_graph,
        ) = originals
    assert result == 0
    assert calls == ["bibliography"]
    assert state["status"] != "propositions"


def test_reingest_api_workspace_handoff_resumes_shared_materializer():
    import contextlib
    import io
    import re_ingest as ri

    state = {
        "transaction_id": "txn-api-workspace", "status": "agent_required",
        "agent_required": True, "paper_id": "paper", "errors": [],
        "bibliographic_review": {"status": "prepared"},
        "agent_workspace": {
            "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
            "execution_backend": "api", "status": "awaiting_output",
            "output_path": "temp/reingest-extract/txn-api-workspace/agent-workspace.txt",
        },
    }
    calls = []
    originals = (
        ri.inbox_state.load, ri.inbox_state.save, ri.ip.resume_agent_workspace,
        ri.ip.run_prepare, ri.commit_wiki_and_graph,
    )
    try:
        ri.inbox_state.load = lambda _txn: state
        ri.inbox_state.save = lambda *_args: None

        def resume_workspace(current, **kwargs):
            calls.append(kwargs)
            current["status"] = "write_wiki"
            current["bibliographic_review"] = {"status": "ok"}
            return True

        ri.ip.resume_agent_workspace = resume_workspace
        ri.ip.run_prepare = lambda current: ({**current, "status": "propositions_done"})
        ri.commit_wiki_and_graph = lambda current: ({**current, "status": "completed"})
        with contextlib.redirect_stdout(io.StringIO()):
            result = ri.resume_reingest("txn-api-workspace", verbose=True)
    finally:
        (
            ri.inbox_state.load, ri.inbox_state.save, ri.ip.resume_agent_workspace,
            ri.ip.run_prepare, ri.commit_wiki_and_graph,
        ) = originals
    assert result == 0
    assert calls == [{"check_duplicate": False, "check_relationship": False}]


def test_reingest_api_semantic_handoff_revalidates_and_clears_stale_warnings():
    import contextlib
    import io
    import re_ingest as ri

    state = {
        "transaction_id": "txn-api-semantic",
        "status": "agent_required",
        "agent_required": True,
        "paper_id": "paper",
        "bibliographic_review": {"status": "ok"},
        "semantic_warnings": [{"issue": "bare_abbreviation"}],
        "quality_warnings": [{"issue": "semantic_bare_abbreviation"}],
        "errors": ["old semantic error"],
    }
    calls = []
    originals = (
        ri.inbox_state.load, ri.inbox_state.save,
        ri.ip.resume_after_semantic_fix, ri.ip.run_prepare,
        ri.commit_wiki_and_graph,
    )
    try:
        ri.inbox_state.load = lambda _txn: state
        ri.inbox_state.save = lambda *_args: None

        def resume_semantic(current):
            calls.append("resume_semantic")
            current["status"] = "finalize"
            current["agent_required"] = False
            current["errors"] = []
            return True

        def run_prepare(current):
            calls.append(f"prepare:{current['status']}")
            ri.ip._record_semantic_quality_warnings(current, [])
            current["status"] = "propositions_done"
            return current

        ri.ip.resume_after_semantic_fix = resume_semantic
        ri.ip.run_prepare = run_prepare
        ri.commit_wiki_and_graph = lambda current: ({**current, "status": "completed"})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = ri.resume_reingest("txn-api-semantic", verbose=True)
    finally:
        (
            ri.inbox_state.load, ri.inbox_state.save,
            ri.ip.resume_after_semantic_fix, ri.ip.run_prepare,
            ri.commit_wiki_and_graph,
        ) = originals
    rendered = output.getvalue()
    payload = json.loads(rendered[rendered.rfind("\n{") + 1:])
    assert result == 0
    assert calls == ["resume_semantic", "prepare:finalize"]
    assert payload["quality_status"] == "complete"
    assert payload["quality_warnings"] == []


def test_reingest_restores_wiki_when_graph_update_fails():
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        wiki_path = root / "academic" / "wiki" / "papers" / "demo.md"
        wiki_path.parent.mkdir(parents=True)
        wiki_path.write_text("old wiki\n", encoding="utf-8")
        extract_dir = root / "temp" / "reingest-extract" / "txn"
        extract_dir.mkdir(parents=True)
        (extract_dir / "wiki.md").write_text("new wiki\n", encoding="utf-8")
        state = {
            "transaction_id": "txn", "paper_id": "demo",
            "wiki_path": "academic/wiki/papers/demo",
            "extract_dir": "temp/reingest-extract/txn",
            "status": "propositions_done",
        }
        original_repo = ri.REPO
        original_update = ri.ic.step_update_graph
        original_save = ri.inbox_state.save
        try:
            ri.REPO = root
            ri.ic.step_update_graph = lambda *_args, **_kwargs: (False, "simulated graph failure")
            ri.inbox_state.save = lambda *_args, **_kwargs: None
            result = ri.commit_wiki_and_graph(state)
            wiki_after = wiki_path.read_text(encoding="utf-8")
        finally:
            ri.REPO = original_repo
            ri.ic.step_update_graph = original_update
            ri.inbox_state.save = original_save
    assert result["status"] == "failed"
    assert result["wiki_restored"] is True
    assert result["errors"] == ["simulated graph failure"]
    assert wiki_after == "old wiki\n"


def test_reingest_commit_persists_declared_forward_stages():
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        wiki_path = root / "academic/wiki/papers/demo.md"
        wiki_path.parent.mkdir(parents=True)
        wiki_path.write_text("old wiki\n", encoding="utf-8")
        extract_dir = root / "temp/reingest-extract/txn"
        extract_dir.mkdir(parents=True)
        (extract_dir / "wiki.md").write_text("new wiki\n", encoding="utf-8")
        state = {
            "transaction_id": "txn", "paper_id": "demo",
            "wiki_path": "academic/wiki/papers/demo",
            "extract_dir": "temp/reingest-extract/txn",
            "status": "propositions_done", "errors": [],
        }
        saved_statuses = []
        originals = (
            ri.REPO, ri.ic.step_update_graph, ri.ic.step_validate_graph,
            ri.ic.step_finalize_tail, ri.ip._record_graph_quality_warnings,
            ri.inbox_state.save,
        )
        try:
            ri.REPO = root

            def update_graph(current, *_args, **_kwargs):
                current["graph_report"] = {"edges_added": 1, "edges_removed": 1}
                return True, ""

            ri.ic.step_update_graph = update_graph
            ri.ic.step_validate_graph = lambda *_args, **_kwargs: []
            ri.ic.step_finalize_tail = lambda *_args, **_kwargs: (True, "")
            ri.ip._record_graph_quality_warnings = lambda _state: None
            ri.inbox_state.save = lambda _txn, current: saved_statuses.append(current["status"])
            result = ri.commit_wiki_and_graph(state)
        finally:
            (
                ri.REPO, ri.ic.step_update_graph, ri.ic.step_validate_graph,
                ri.ic.step_finalize_tail, ri.ip._record_graph_quality_warnings,
                ri.inbox_state.save,
            ) = originals
    assert result["status"] == "completed"
    assert saved_statuses == [
        "graph_ready", "update_graph", "validate_graph", "finalize_tail", "completed",
    ]


def test_reingest_current_raw_skips_generation_without_force():
    import contextlib
    import io
    import re_ingest as ri
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw_path = root / "academic" / "raw" / "references" / "demo" / "paper.md"
        raw_path.parent.mkdir(parents=True)
        raw_path.write_text("# Demo\n", encoding="utf-8")
        original_repo = ri.REPO
        original_version = ri.page_ingest_version
        original_argv = sys.argv
        try:
            ri.REPO = root
            ri.page_ingest_version = lambda _paper_id: 999
            sys.argv = ["re_ingest.py", "--raw", str(raw_path.relative_to(root))]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = ri.main()
        finally:
            ri.REPO = original_repo
            ri.page_ingest_version = original_version
            sys.argv = original_argv
    payload = json.loads(output.getvalue())
    assert result == 0
    assert payload["status"] == "completed"
    assert payload["items"][0]["status"] == "up_to_date"
    assert payload["items"][0]["api_called"] is False


def test_pdf_layout_candidates_separate_authors_affiliations_and_date_kinds():
    blocks = [
        {
            "page": 1, "block": 1, "relative_bbox": [0.1, 0.1, 0.9, 0.2],
            "text": "Stable Layout Paper",
            "evidence": "pdf_layout_front_matter.page1.block1",
        },
        {
            "page": 1, "block": 2, "relative_bbox": [0.1, 0.22, 0.9, 0.3],
            "text": "Alice Example\nBob Builder",
            "evidence": "pdf_layout_front_matter.page1.block2",
        },
        {
            "page": 1, "block": 3, "relative_bbox": [0.1, 0.31, 0.9, 0.4],
            "text": "Department of Physics, Example University",
            "evidence": "pdf_layout_front_matter.page1.block3",
        },
        {
            "page": 1, "block": 4, "relative_bbox": [0.1, 0.65, 0.9, 0.72],
            "text": "Received 12 May 2022; revised 3 June 2023; published online 4 July 2024",
            "evidence": "pdf_layout_front_matter.page1.block4",
        },
        {
            "page": 2, "block": 1, "relative_bbox": [0.1, 0.08, 0.9, 0.14],
            "text": (
                "Journal of Physics: Condensed Matter\n"
                "doi:10.1088/0953-8984/19/8/083202"
            ),
            "evidence": "pdf_layout_front_matter.page2.block1",
        },
    ]
    layout = module._layout_bibliographic_candidates(blocks, "Stable Layout Paper")
    assert [item["value"] for item in layout["authors"]] == [
        "Alice Example", "Bob Builder",
    ]
    assert [item["value"] for item in layout["affiliations"]] == [
        "Department of Physics, Example University",
    ]
    assert [(item["value"], item["kind"]) for item in layout["dates"]] == [
        ("2024", "published_online"),
        ("2022", "received"),
        ("2023", "revised"),
    ]
    assert layout["venues"] == [{
        "value": "Journal of Physics: Condensed Matter",
        "evidence": "pdf_layout_front_matter.page2.block1",
    }]
    assert layout["dois"] == [{
        "value": "10.1088/0953-8984/19/8/083202",
        "evidence": "pdf_layout_front_matter.page2.block1",
    }]


def test_pdf_layout_mixed_block_never_parses_affiliation_as_author():
    blocks = [
        {
            "page": 1, "block": 1, "relative_bbox": [0.1, 0.1, 0.9, 0.2],
            "text": "Stable Layout Paper",
            "evidence": "pdf_layout_front_matter.page1.block1",
        },
        {
            "page": 1, "block": 2, "relative_bbox": [0.1, 0.22, 0.9, 0.4],
            "text": (
                "Alice Example\nBob Builder\n"
                "Department of Physics, Example University\n"
                "alice@example.edu"
            ),
            "evidence": "pdf_layout_front_matter.page1.block2",
        },
    ]
    layout = module._layout_bibliographic_candidates(blocks, "Stable Layout Paper")
    assert [item["value"] for item in layout["authors"]] == [
        "Alice Example", "Bob Builder",
    ]
    assert all("University" not in item["value"] for item in layout["authors"])
    assert all("@" not in item["value"] for item in layout["authors"])


def test_pdf_layout_catalog_keeps_typed_candidate_only_evidence():
    bibliography = {
        "title": "Stable Layout Paper",
        "evidence": {"title": "pdf_metadata.title"},
        "layout_candidates": {
            "authors": [{
                "value": "Alice Example",
                "evidence": "pdf_layout_front_matter.page1.block2",
            }],
            "affiliations": [{
                "value": "Example University",
                "evidence": "pdf_layout_front_matter.page1.block3",
            }],
            "dates": [{
                "value": "2024", "kind": "published_online",
                "evidence": "pdf_layout_front_matter.page1.block4",
            }],
            "venues": [{
                "value": "Journal of Stable Results",
                "evidence": "pdf_layout_front_matter.page1.block5",
            }],
            "dois": [{
                "value": "10.1234/stable",
                "evidence": "pdf_layout_front_matter.page1.block6",
            }],
        },
    }
    md_text = "# Stable Layout Paper\n\nAlice Example\n"
    candidates = module.build_bibliographic_candidates(bibliography, md_text)
    catalog = module.build_bibliographic_candidate_catalog(
        candidates, bibliography, md_text,
    )
    assert catalog["fields"]["authors"][0]["provider"] == "pdf_layout_front_matter"
    assert catalog["fields"]["venue"][0]["evidence"].endswith("block5")
    assert catalog["fields"]["doi"][0]["provider"] == "pdf_layout_front_matter"
    assert catalog["fields"]["doi"][0]["evidence"].endswith("block6")
    assert catalog["fields"]["year"][0]["kind"] == "published_online"
    assert catalog["excluded_affiliations"][0]["authority"] == "excluded_candidate"
    decision = _candidate_id_decision(catalog)
    decision["selections"]["year"]["kind"] = "published"
    try:
        module.compile_bibliographic_decision(decision, catalog, md_text)
    except ValueError as exc:
        assert "year.kind" in str(exc)
    else:
        raise AssertionError("typed PDF date evidence must reject a mismatched year kind")


def test_extract_pdf_bibliography_preserves_front_matter_block_geometry():
    import fitz
    with tempfile.TemporaryDirectory() as directory:
        pdf_path = Path(directory) / "layout.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 90), "Stable Layout Paper")
        page.insert_text((72, 125), "Alice Example, Bob Builder")
        page.insert_text((72, 155), "Department of Physics, Example University")
        page.insert_text((72, 700), "Published online 4 July 2024")
        doc.set_metadata({"title": "Stable Layout Paper"})
        doc.save(pdf_path)
        doc.close()
        result = module.extract_pdf_bibliography(pdf_path)
    assert result["front_matter_blocks"]
    assert all(len(block["bbox"]) == 4 for block in result["front_matter_blocks"])
    assert all(len(block["relative_bbox"]) == 4 for block in result["front_matter_blocks"])
    assert "Alice Example" in [
        item["value"] for item in result["layout_candidates"]["authors"]
    ]
    assert "Example University" not in result["authors"]


def test_artifact_manifest_hash_covers_nested_bundle_and_workspace_detects_drift():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/inbox-extract/txn"
        (extract_dir / "images").mkdir(parents=True)
        (extract_dir / "mineru").mkdir()
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        (extract_dir / "paper.md").write_text("# Demo\n![](images/a.png)\n", encoding="utf-8")
        (extract_dir / "images/a.png").write_bytes(b"image-v1")
        (extract_dir / "mineru/layout.json").write_text("{}", encoding="utf-8")
        state = {"extract_dir": "temp/inbox-extract/txn"}
        digest = module._write_paper_artifact_manifest(state, extract_dir)
        manifest = json.loads((extract_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["schema"] == "inbox-artifact-manifest-v2"
        assert {item["path"] for item in manifest["raw_artifacts"]} == {
            "paper.pdf", "paper.md", "paper.pdf.source.json",
            "images/a.png", "mineru/layout.json",
        }
        assert module.sl.companion_binding_status(
            extract_dir / "paper.pdf", extract_dir / "paper.md")["status"] == "valid"
        state.update({
            "status": "prepared",
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "paper_md_sha256": module._file_sha256(extract_dir / "paper.md"),
                "artifact_bundle_sha256": digest,
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
            },
        })
        original_repo = module.REPO
        module.REPO = root
        try:
            (extract_dir / "images/a.png").write_bytes(b"image-v2")
            assert not module.resume_agent_workspace(state)
        finally:
            module.REPO = original_repo
        assert state["errors"] == ["Agent workspace 输入论文文档包在交接后发生变化"]


def test_managed_workspace_bundle_rebase_requires_matching_state_and_bibliography():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/inbox-extract/txn"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        (extract_dir / "paper.md").write_text("# Demo\n", encoding="utf-8")
        bibliography = {
            "title": "Demo", "authors": ["Alice Example"], "year": "2026",
            "venue": "Example Journal",
        }
        (extract_dir / "source.yaml").write_text(
            module.yaml.safe_dump({"bibliographic": bibliography}, sort_keys=False),
            encoding="utf-8",
        )
        bundle_state = {}
        current_bundle = module._write_paper_artifact_manifest(bundle_state, extract_dir)
        output = extract_dir / "agent-workspace.txt"
        output.write_text("workspace", encoding="utf-8")
        state = {
            "transaction_id": "txn", "status": "agent_required",
            "extract_dir": "temp/inbox-extract/txn",
            "artifact_bundle_sha256": current_bundle,
            "bibliographic_meta": bibliography,
            "errors": ["stale bundle"],
            "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "artifact_bundle_sha256": "legacy-bundle",
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
            },
        }
        original_repo = module.REPO
        try:
            module.REPO = root
            receipt = module._refresh_managed_workspace_bundle_baseline(state)
            assert receipt["reason"] == "managed_bibliographic_manifest_rebase"
            assert state["agent_workspace"]["artifact_bundle_sha256"] == current_bundle
            assert state["errors"] == []

            state["agent_workspace"]["artifact_bundle_sha256"] = "legacy-bundle"
            state["artifact_bundle_sha256"] = "untrusted-bundle"
            assert module._refresh_managed_workspace_bundle_baseline(state) is None
            assert state["agent_workspace"]["artifact_bundle_sha256"] == "legacy-bundle"
        finally:
            module.REPO = original_repo


def test_explicit_refresh_restores_legacy_agent_check_bibliography_drift():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/inbox-extract/txn"
        extract_dir.mkdir(parents=True)
        paper = extract_dir / "paper.md"
        paper.write_text("# Demo\n\nAlice Example\n\n2026\n", encoding="utf-8")
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        (extract_dir / "source.yaml").write_text(
            module.yaml.safe_dump({"external_path": "inbox/demo.pdf"}, sort_keys=False),
            encoding="utf-8",
        )
        candidates = {
            "title": ["Demo"], "authors": ["Alice Example"], "year": ["2026"],
            "venue": ["Example Journal"], "doi": [], "arxiv_id": [],
        }
        catalog = {
            "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
            "fields": {
                "title": [{"id": "title-01", "value": "Demo", "evidence": "paper.md#L1"}],
                "authors": [{"id": "author-01", "value": "Alice Example", "evidence": "paper.md#L3"}],
                "year": [{"id": "year-01", "value": "2026", "evidence": "paper.md#L5", "kind": "published"}],
                "venue": [{"id": "venue-01", "value": "Example Journal", "evidence": "pdf_metadata.subject"}],
                "doi": [], "arxiv_id": [],
            },
        }
        decision = {
            "protocol_version": module.BIBLIOGRAPHIC_DECISION_PROTOCOL,
            "doc_type": "paper", "review_status": "clean",
            "selections": {
                "title": {"candidate_id": "title-01", "status": "confirmed"},
                "authors": {"accepted_ids": ["author-01"], "rejected_ids": [], "proposed": [], "status": "confirmed"},
                "year": {"candidate_id": "year-01", "kind": "published", "status": "confirmed"},
                "venue": {"candidate_id": "venue-01", "status": "confirmed"},
                "doi": {"candidate_id": "", "status": "ambiguous"},
                "arxiv_id": {"candidate_id": "", "status": "ambiguous"},
            },
            "conflicts": [], "review_notes": [],
        }
        output = extract_dir / "agent-workspace.txt"
        output.write_text(
            f"{module.BIBLIOGRAPHIC_DELIMITER}\n{json.dumps(decision)}\n"
            f"{module.WIKI_DELIMITER}\n# Demo\n"
            f"{module.SLOTS_DELIMITER}\n三元组:\n本论文|核心方法|测试方法\n",
            encoding="utf-8",
        )
        state = {
            "transaction_id": "txn", "status": "prepared",
            "source": "inbox/demo.pdf", "extract_dir": "temp/inbox-extract/txn",
            "bibliographic_meta": {}, "errors": ["bundle drift"],
            "bibliographic_review": {"candidates": candidates, "catalog": catalog},
        }
        original_repo = module.REPO
        try:
            module.REPO = root
            expected_bundle = module._write_paper_artifact_manifest(state, extract_dir)
            state["agent_workspace"] = {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "status": "awaiting_output",
                "artifact_bundle_sha256": expected_bundle,
                "output_path": "temp/inbox-extract/txn/agent-workspace.txt",
            }
            review = module.compile_bibliographic_decision(decision, catalog, paper.read_text())
            module.normalize_bibliographic_review(review, candidates)
            locked = module.merge_bibliographic_review({}, review)
            module.persist_bibliographic_metadata(extract_dir, locked)
            assert module._current_artifact_bundle_sha256(extract_dir) != expected_bundle
            receipt = module._restore_agent_check_bundle_drift(state)
            assert receipt["reason"] == "legacy_agent_check_input_restore"
            assert module._current_artifact_bundle_sha256(extract_dir) == expected_bundle
            source = module.yaml.safe_load(
                (extract_dir / "source.yaml").read_text(encoding="utf-8")
            )
            assert "bibliographic" not in source
            assert state["errors"] == []
        finally:
            module.REPO = original_repo


def test_step_extract_reuses_complete_mineru_bundle_without_rerunning_extractor(engine="mineru"):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "inbox/paper.pdf"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"pdf")
        extract_dir = root / "temp/inbox-extract/txn"
        (extract_dir / "images").mkdir(parents=True)
        (extract_dir / "paper.pdf").write_bytes(b"pdf")
        (extract_dir / "paper.md").write_text("# Stable Paper\n", encoding="utf-8")
        (extract_dir / "images/a.png").write_bytes(b"image")
        digest = module._file_sha256(source)
        record = {"input_sha256": digest}
        if engine == "paddleocr":
            record.update(source="paddleocr_official_api", model="PaddleOCR-VL-1.6",
                          task="doc_parsing", page_count=1, job_id="job-1",
                          request_sha256="b" * 64, upload_authorization="public_pdf",
                          fallback_reason="quota")
        (extract_dir / "parse_meta.yaml").write_text(module.yaml.safe_dump({
            "preferred": engine, "engines": {engine: record},
        }), encoding="utf-8")
        state = {
            "transaction_id": "txn", "source": "inbox/paper.pdf",
            "bibliographic_meta": {}, "errors": [],
        }
        originals = (
            module.REPO, module.TEMP_EXTRACT, module.run,
            module.review_bibliographic_metadata, module.prepare_agent_workspace_handoff,
            module.ingest_mode,
        )
        try:
            module.REPO = root
            module.TEMP_EXTRACT = root / "temp/inbox-extract"
            module.run = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("complete MinerU extraction must be reused"))
            module.ingest_mode = lambda: "agent"
            module.review_bibliographic_metadata = lambda *_args, **_kwargs: {
                "status": "prepared", "catalog": {}, "candidates": {},
                "input_hash": "hash", "worker": {},
            }
            module.prepare_agent_workspace_handoff = lambda current, *_args: current.update({
                "agent_workspace": {"status": "awaiting_output"},
            })
            ok, message = module.step_extract(state)
        finally:
            (
                module.REPO, module.TEMP_EXTRACT, module.run,
                module.review_bibliographic_metadata, module.prepare_agent_workspace_handoff,
                module.ingest_mode,
            ) = originals
        assert not ok and message == "Agent task prepared"
        assert (extract_dir / "images/a.png").read_bytes() == b"image"
        extraction_spans = [span for span in state["telemetry"]["step_spans"]
                            if span["name"] == "pdf_extraction"]
        assert len(extraction_spans) == 1 and extraction_spans[0]["cache_hit"] is True
        manifest = json.loads((extract_dir / "manifest.json").read_text(encoding="utf-8"))
        assert "images/a.png" in [item["path"] for item in manifest["raw_artifacts"]]
        assert state["artifact_bundle_sha256"]


def test_step_extract_reuses_official_paddleocr_bundle_without_rerunning_extractor():
    test_step_extract_reuses_complete_mineru_bundle_without_rerunning_extractor("paddleocr")


def _extraction_recovery_roundtrip(*, failure="poll", backend="agent", legacy=False, baseline=False):
    """Exercise real checkpoint and bundle code with offline provider transport."""
    from contextlib import ExitStack
    import shutil
    import zipfile
    import mineru_api as ma
    import extractor as ex

    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        root = Path(directory)
        source = root / "inbox/demo.pdf"
        source.parent.mkdir()
        source.write_bytes(b"%PDF-1.4 offline test")
        extract = root / "temp/inbox-extract/txn"
        calls = dict(reserve=0, upload=0, poll=0, download=0, extractor=0, handoff=0)
        for obj, key, value in (
            (module, "REPO", root), (module.inbox_state, "REPO", root),
            (module, "TEMP_EXTRACT", root / "temp/inbox-extract"),
            (module, "ingest_mode", lambda: backend),
            (module, "prepare_external_bibliography", lambda *args: None),
            (module, "review_bibliographic_metadata", lambda *args, **kwargs: {"status": "prepared"}),
        ):
            stack.enter_context(patch.object(obj, key, value))

        def reserve(*args, **kwargs):
            calls["reserve"] += 1
            return "one-batch", "https://upload.invalid/one"

        def upload(*args, **kwargs):
            calls["upload"] += 1

        def poll(*args, **kwargs):
            calls["poll"] += 1
            assert args[1] == "one-batch"
            if failure == "poll" and calls["poll"] == 1:
                raise ma.MinerUTransientError("local poll timeout; remote pending", retryable=True)
            return {"state": "done", "full_zip_url": "https://download.invalid/one"}

        def download(url, target, *args, **kwargs):
            calls["download"] += 1
            if failure == "download" and calls["download"] == 1:
                raise ma.MinerUTransientError("download interrupted", retryable=True)
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("full.md", "# Example\n\n![](images/a.png)\n")
                archive.writestr("images/a.png", b"image")
                archive.writestr("layout.json", "{}")

        for key, value in (("apply_upload_url", reserve), ("upload_file", upload),
                           ("poll_result", poll), ("download_file", download)):
            stack.enter_context(patch.object(ma, key, value))
        stack.enter_context(patch.object(ma.requests, "request", side_effect=AssertionError("no network")))

        def extract_command(command):
            calls["extractor"] += 1
            assert str(extract.name) == command[command.index("--paper") + 1]
            shutil.copyfile(source, extract / "paper.pdf")
            try:
                bundle = ma.extract_pdf_bundle_with_mineru(
                    extract / "paper.pdf", "offline-token", work_dir=extract / ".mineru")
            except ma.MinerUError as error:
                raise RuntimeError("extractor exited: " + str(error)) from error
            installed = ex._commit_document_bundle(extract, extract / "paper.md", ex.ExtractionContent(
                bundle.markdown, metadata=bundle.meta, mineru_bundle=bundle))
            (extract / "parse_meta.yaml").write_text(module.yaml.safe_dump({
                "preferred": "mineru", "engines": {"mineru": installed},
            }))
            shutil.rmtree(extract / ".mineru")
            return ""

        def handoff(state, *args):
            calls["handoff"] += 1
            state.update(status="prepared", agent_task={"schema": "agent-task-v1"},
                         agent_workspace={"protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                                          "status": "awaiting_output", "execution_backend": backend})
            return False, "prepared"

        stack.enter_context(patch.object(module, "run", extract_command))
        stack.enter_context(patch.object(module, "prepare_agent_workspace_handoff", handoff))
        stack.enter_context(patch.object(module, "execute_api_paper_workspace", handoff))
        state = {"transaction_id": "txn", "status": "extract", "source": "inbox/demo.pdf",
                 "execution_backend": backend, "bibliographic_meta": {}, "errors": []}
        module.inbox_state.save("txn", state)
        module.run_one(state, True)
        if failure:
            assert state["status"] == "failed", state
            assert state["resume_from"] == "extract"
            assert module.inbox_state.classify_failure(state)["domain"] == "extraction"
            checkpoint = json.loads((extract / ".mineru/MinerU_paper/mineru-job-v1.json").read_text())
            assert checkpoint["batch_id"] == "one-batch" and checkpoint["uploaded"]
            if legacy:
                state.pop("resume_from")
                state.pop("next_action")
                # Old failure had the same stage spans, but no explicit resume pointer.
                assert state["telemetry"]["events"][-1]["from"] == "extract"
            if baseline:
                with patch.object(module, "_resume_failed_extraction", return_value=False):
                    module.run_one(state, True)
                assert state["status"] == "failed" and calls["handoff"] == 0
                return calls
            module.run_one(state, True)
        assert state["status"] == "prepared", state
        assert state["execution_backend"] == backend
        assert "resume_from" not in state
        assert (extract / "images/a.png").read_bytes() == b"image"
        assert calls["reserve"] == calls["upload"] == calls["handoff"] == 1
        assert calls["extractor"] == (2 if failure else 1)
        # Waiting for semantic work does not restart extraction on another resume.
        with patch.object(module, "refresh_agent_workspace_handoff", return_value=False), \
                patch.object(module, "resume_agent_workspace", return_value=False):
            module.run_one(state, True)
        assert calls["extractor"] == (2 if failure else 1)
        # An already-installed bundle is reusable without the provider checkpoint.
        before = dict(calls)
        module.step_extract(state)
        assert {k:v for k,v in calls.items() if k != "handoff"} == {k:v for k,v in before.items() if k != "handoff"}
        if failure:
            assert any(e.get("transition", {}).get("reason") == "same_source_extraction_resume"
                       for e in state["telemetry"]["events"])
        return before


def test_extraction_timeout_resume_preserves_one_remote_job_both_backends():
    for backend in ("agent", "api"):
        counts = _extraction_recovery_roundtrip(backend=backend)
        assert counts == dict(reserve=1, upload=1, poll=2, download=1, extractor=2, handoff=1)


def test_extraction_download_resume_preserves_remote_result():
    counts = _extraction_recovery_roundtrip(failure="download")
    assert counts == dict(reserve=1, upload=1, poll=1, download=2, extractor=2, handoff=1)


def test_extraction_legacy_failure_recovery_and_old_dispatch_counterfactual():
    baseline = _extraction_recovery_roundtrip(legacy=True, baseline=True)
    improved = _extraction_recovery_roundtrip(legacy=True)
    assert baseline["handoff"] == 0 and improved["handoff"] == 1
    assert baseline["reserve"] == improved["reserve"] == 1


def test_extraction_success_path_needs_no_extra_invocation():
    counts = _extraction_recovery_roundtrip(failure="")
    assert counts == dict(reserve=1, upload=1, poll=1, download=1, extractor=1, handoff=1)


def test_extraction_resume_rejects_changed_source_and_downstream_states():
    from copy import deepcopy
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "inbox/demo.pdf"
        source.parent.mkdir()
        source.write_bytes(b"pdf")
        base = {"transaction_id": "txn", "status": "failed", "source": "inbox/demo.pdf",
                "resume_from": "extract", "telemetry": {"source_hash": module._file_sha256(source)}}
        with patch.object(module, "REPO", root), patch.object(module.inbox_state, "REPO", root), \
                patch.object(module, "TEMP_EXTRACT", root / "temp/inbox-extract"):
            cases = [{"telemetry": {}}, {"source": "inbox/missing.pdf"},
                     {"source": "../demo.pdf"}, {"raw_dir": "academic/raw/references/demo"},
                     {"agent_workspace": {"status": "awaiting_output"}}, {"committed": True},
                     {"receipt_path": "receipt.json"}, {"graph_report": {"edges_added": 1}}]
            for change in cases:
                state = {**deepcopy(base), **change}
                assert not module._resume_failed_extraction(state)
                assert state["status"] == "failed"
                assert state["resume_blocked"] == "extraction_source_or_stage_changed"
            source.write_bytes(b"different")
            state = deepcopy(base)
            assert not module._resume_failed_extraction(state)
            assert "哈希" in state["errors"][0]
            source.write_bytes(b"pdf")
            assert module._resume_failed_extraction(state) and state["status"] == "extract"
            for status in ("completed", "prepared", "graph_ready"):
                state = {**deepcopy(base), "status": status}
                assert not module._resume_failed_extraction(state) and state["status"] == status
            # A bibliography/code failure in the same broad stage is not a legacy parser failure.
            state = deepcopy(base)
            state.pop("resume_from")
            state["telemetry"].update(events=[{"from": "extract", "to": "failed"}],
                                     step_spans=[{"name": "bibliographic_evidence", "outcome": "exception"},
                                                 {"name": "step_extract", "outcome": "exception"}])
            assert not module._resume_failed_extraction(state)
            assert "resume_blocked" not in state


def test_extraction_completed_cache_rejects_missing_images_and_locked_drift():
    import extractor as ex
    for failure in ("missing_image", "modified_image", "modified_text"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "inbox/demo.pdf"
            source.parent.mkdir()
            source.write_bytes(b"pdf")
            extract = root / "temp/inbox-extract/txn"
            (extract / "images").mkdir(parents=True)
            (extract / "paper.pdf").write_bytes(b"pdf")
            (extract / "paper.md").write_text("# Demo\n![](images/a.png)")
            (extract / "images/a.png").write_bytes(b"image")
            (extract / "parse_meta.yaml").write_text(module.yaml.safe_dump({
                "preferred": "mineru", "engines": {"mineru": {"input_sha256": module._file_sha256(source)}}}))
            state = {"transaction_id": "txn", "source": "inbox/demo.pdf"}
            module._write_paper_artifact_manifest(state, extract)
            if failure == "missing_image":
                (extract / "images/a.png").unlink()
            elif failure == "modified_image":
                (extract / "images/a.png").write_bytes(b"changed")
            else:
                (extract / "paper.md").write_text("changed")
            with patch.object(module, "REPO", root), patch.object(module, "TEMP_EXTRACT", root / "temp/inbox-extract"), \
                    patch.object(module, "run", side_effect=AssertionError("must not discard/reparse damaged bundle")):
                try:
                    module.step_extract(state)
                except (ValueError, ex.MinerUError):
                    pass
                else:
                    raise AssertionError("damaged cache must be rejected: " + failure)


def test_step_extract_preserves_only_mineru_checkpoint_before_retry():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "inbox/paper.pdf"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"pdf")
        extract_dir = root / "temp/inbox-extract/txn"
        (extract_dir / ".mineru").mkdir(parents=True)
        (extract_dir / ".mineru/mineru-job-v1.json").write_text("{}", encoding="utf-8")
        (extract_dir / ".paddleocr").mkdir()
        (extract_dir / ".paddleocr/paddleocr-job-v1.json").write_text("{}", encoding="utf-8")
        (extract_dir / "stale.txt").write_text("stale", encoding="utf-8")
        state = {
            "transaction_id": "txn", "source": "inbox/paper.pdf",
            "bibliographic_meta": {}, "errors": [],
        }
        originals = (
            module.REPO, module.TEMP_EXTRACT, module.run,
            module.review_bibliographic_metadata, module.prepare_agent_workspace_handoff,
            module.ingest_mode,
        )
        try:
            module.REPO = root
            module.TEMP_EXTRACT = root / "temp/inbox-extract"

            def fake_run(_command):
                assert (extract_dir / ".mineru/mineru-job-v1.json").is_file()
                assert (extract_dir / ".paddleocr/paddleocr-job-v1.json").is_file()
                assert "--allow-paddleocr" in _command
                assert not (extract_dir / "stale.txt").exists()
                (extract_dir / "paper.pdf").write_bytes(b"pdf")
                (extract_dir / "paper.md").write_text("# Stable Paper\n", encoding="utf-8")
                (extract_dir / "parse_meta.yaml").write_text(
                    "preferred: mineru\n", encoding="utf-8",
                )

            module.run = fake_run
            module.ingest_mode = lambda: "agent"
            module.review_bibliographic_metadata = lambda *_args, **_kwargs: {
                "status": "prepared", "catalog": {}, "candidates": {},
                "input_hash": "hash", "worker": {},
            }
            module.prepare_agent_workspace_handoff = lambda current, *_args: current.update({
                "agent_workspace": {"status": "awaiting_output"},
            })
            ok, message = module.step_extract(state)
        finally:
            (
                module.REPO, module.TEMP_EXTRACT, module.run,
                module.review_bibliographic_metadata, module.prepare_agent_workspace_handoff,
                module.ingest_mode,
            ) = originals
        assert not ok and message == "Agent task prepared"
        assert (extract_dir / ".mineru/mineru-job-v1.json").is_file()
        extraction_spans = [span for span in state["telemetry"]["step_spans"]
                            if span["name"] == "pdf_extraction"]
        assert len(extraction_spans) == 1 and extraction_spans[0]["cache_hit"] is False


def test_agent_bibliography_schema_reports_independent_field_errors():
    decision = _direct_bibliographic_decision()
    decision["bibliographic"]["year"]["kind"] = "publication"
    decision["bibliographic"]["authors"]["status"] = "invented"
    decision["bibliographic"]["doi"]["evidence"] = {"locator": "L1"}
    errors = module.agent_bibliographic_schema_errors(decision)
    assert not module.agent_bibliographic_decision_schema(decision)
    assert any("year:" in error and "published_online" in error for error in errors)
    assert any("authors:" in error and "status" in error for error in errors)
    assert any("doi:" in error and "evidence" in error for error in errors)
    issues = module._agent_repair_issues([{"stage": "bibliography", "errors": errors}])
    assert {issue["target"]["fields"][0] for issue in issues} == {
        "bibliographic.year", "bibliographic.authors", "bibliographic.doi",
    }
    decision["bibliographic"]["year"]["kind"] = ["invalid"]
    assert module.agent_bibliographic_schema_errors(decision)
    assert not module.agent_bibliographic_decision_schema(None)


def test_agent_reading_contract_exposes_individual_section_commands():
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "paper with spaces.md"
        source.write_text("text " * 10000, encoding="utf-8")
        contract = module._agent_reading_contract(source)
        assert contract["mode"] == "adaptive_sections"
        commands = contract["primary"]["section_commands"]
        assert set(commands) == set(module.AGENT_READING_SECTIONS)
        assert commands["Abstract"].endswith(" Abstract")
        assert "Introduction" not in commands["Abstract"]
        assert contract["read_policy"]["protocol"] == "read_once_then_reuse"


def test_agent_commit_returns_summary_and_preserves_detailed_state():
    state = {
        "transaction_id": "compact-test", "status": "completed", "errors": [],
        "graph_report": {
            "graph_delta": {"subgraph": {"edge_count": 18, "semantic_edges": 8,
                                         "hard_errors": []},
                            "large_detail": "detail" * 10000},
            "hub_scope_route": {"decision": "candidates", "reason": "scope_below_floor",
                                "top_score": 0.44, "candidates": ["detail"] * 1000},
        },
        "agent_workspace": {"validation_receipt": {"schema": "receipt",
                                                     "hashes": {"test": "hash"}}},
        "maintenance": {
            "status": "completed", "actions": ["large detail"] * 10000,
            "next_action": "inspect_review", "components": {
                "hubs": {"status": "pending", "next_action": "review_scope",
                         "review_file": "temp/hub-review.json", "large_detail": "detail" * 10000},
            },
        },
        "frontier_capture": {"backend": "agent", "answer_policy": "host_agent",
                             "captured": ["Q-test"], "count": 1,
                             "related_question_candidates": "detail" * 10000},
    }
    result = module.agent_workspace_commit_payload(state)
    assert result["committed"] is True
    assert "graph_report" not in result
    assert result["graph_summary"]["edge_count"] == 18
    assert result["graph_report_ref"]["path"] == "temp/inbox-state/compact-test.json"
    assert result["maintenance"]["status"] == "completed"
    assert result["maintenance"]["action_count"] == 10000
    assert result["maintenance"]["next_action"] == "inspect_review"
    assert result["maintenance"]["components"]["hubs"]["review_file"] == "temp/hub-review.json"
    assert result["frontier_capture"]["answer_policy"] == "host_agent"
    assert len(json.dumps(result)) < 5000
    assert len(state["graph_report"]["graph_delta"]["large_detail"]) > 5000


def test_frontier_tail_respects_ingest_backend_and_parent_transaction():
    import ingest_common as common
    for backend in ("agent", "api"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            calls = []
            original_run, original_subprocess = common.run, common.subprocess.run
            try:
                common.run = lambda *_: ""
                common.subprocess.run = lambda command, **kwargs: (
                    calls.append((command, kwargs)) or type("Result", (), {
                        "returncode": 0, "stdout": '{"captured":[],"count":0}', "stderr": "",
                    })()
                )
                state = {"paper_id": "demo", "wiki_path": "academic/wiki/papers/demo",
                         "transaction_id": "ingest-parent", "semantic_backend": "api",
                         "agent_workspace": {"execution_backend": backend}}
                config = {
                    "doc_id_key": "paper_id", "frontier_capture": True,
                    "get_log_path": lambda *_: root / "log.md",
                    "get_index_path": lambda *_: root / "index.md",
                    "build_log_entry": lambda *_: "## demo\n",
                }
                success, message = common.step_finalize_tail(state, root, config)
                assert success, message
            finally:
                common.run, common.subprocess.run = original_run, original_subprocess
            command, kwargs = calls[-1]
            assert ("--no-answer" in command) == (backend == "agent")
            assert command[command.index("--transaction-id") + 1] == "ingest-parent"
            assert kwargs["env"]["QUERY_BACKEND"] == backend
            assert state["frontier_capture"]["backend"] == backend


def test_api_condition_evidence_keeps_complete_probability_and_scope_lines():
    import ingest_common as common
    abstract = "Abstract evidence, including its scope. " * 65
    lines = ["# Paper", "## Abstract", abstract, "## Results"]
    lines.extend("Ordinary result evidence " * 25 for _index in range(90))
    lines.extend([
        "The argument works with probability approaching one for sufficiently large dimensions.",
        "The construction applies when the physical dimension scales as a power of the bond dimension, with probability approaching one.",
        "## Discussion",
        "Our results do not conclusively answer the general problem; optimization remains an important open question.",
        "## References",
        "Reference-only result with probability one must not be selected.",
    ])
    source = "\n".join(lines)
    details = {}
    with tempfile.TemporaryDirectory() as directory:
        source_path = Path(directory) / "paper.md"
        source_path.write_text(source)
        context = module._api_paper_context(
            source, source_path, "academic/raw/references/example/paper.md", details,
        )
    assert len(context) <= module.REDUCED_CONTEXT_MAX_CHARS
    assert abstract.strip() in context
    assert "Reference-only result" not in context
    for number in details["condition_evidence_lines"]:
        assert f"<academic/raw/references/example/paper.md#L{number}> {lines[number - 1]}" in context
    assert "with probability approaching one for sufficiently large dimensions" in context
    assert "do not conclusively answer the general problem" in context
    assert len(details["condition_evidence_lines"]) == 3
    assert common._paper_condition_evidence("No explicit conditions.", "raw/paper.md") == ("", [])


def test_api_partial_paper_sections_supplement_body_with_real_bounded_handles():
    source_lines = ["# Paper", "Alice", "Published 2026", "Abstract claim.", "DOI: 10.1/example"]
    source_lines.extend(f"Body evidence {index:03d}: " + "method result condition " * 24
                        for index in range(95))
    source_lines.extend(["[1] Reference-only sentinel (2024).", "", "[2] Citation two (2023).", "", "[3] Citation three (2022)."])
    source = "\n".join(source_lines)
    assert len(source) > module.FULL_TEXT_MAX_CHARS
    with tempfile.TemporaryDirectory() as directory:
        source_path = Path(directory) / "paper.md"
        source_path.write_text(source, encoding="utf-8")
        details = {}
        context = module._api_paper_context(source, source_path, "academic/raw/references/example/paper.md", details)
    assert details["hit_sections"] == ["abstract"]
    assert details["mode"] == "sections+body_windows"
    assert "method" in details["missing_sections"]
    assert "正文前部窗口" in context and "正文中部窗口" in context and "正文后部窗口" in context
    assert "Reference-only sentinel" not in context
    assert 10_000 < len(context) <= module.REDUCED_CONTEXT_MAX_CHARS
    displayed_numbers = []
    for line in context.splitlines():
        match = module.re.match(r"^<[^>]+#L(\d+)> (.*)$", line)
        if match:
            number = int(match.group(1))
            displayed_numbers.append(number)
            assert match.group(2).strip() == source_lines[number - 1].strip()
    recorded_numbers = [number for span in details["selected_raw_ranges"]
                        for number in range(span["start_line"], span["end_line"] + 1)]
    assert sorted(set(displayed_numbers)) == recorded_numbers
    assert min(displayed_numbers) < 15 and max(displayed_numbers) > 80


def test_api_paper_body_fallback_excludes_references_but_not_numbered_method_steps():
    lines = ["# Paper", "[1] First method step", "[2] Second method step", "[3] Third method step"]
    lines.extend(f"Result {index:03d} " + "observed method " * 40 for index in range(95))
    lines.extend(["## References", "REFERENCE_SENTINEL " * 3000])
    source = "\n".join(lines)
    with tempfile.TemporaryDirectory() as directory:
        source_path = Path(directory) / "paper.md"
        source_path.write_text(source, encoding="utf-8")
        details = {}
        context = module.build_paper_context(source, source_path, diagnostics=details)
    assert details["mode"] == "body_windows"
    assert details["hit_sections"] == []
    assert "First method step" in context
    assert "REFERENCE_SENTINEL" not in context
    assert len(context) <= module.REDUCED_CONTEXT_MAX_CHARS


def test_api_complete_paper_sections_keep_true_handles_across_trailing_blank_lines():
    lines = ["# Structured Paper", ""]
    for title in ("Abstract", "Introduction", "Method", "Results", "Discussion", "Conclusions"):
        lines.extend([f"## {title}", ""])
        lines.extend(f"{title} evidence {index:03d}: " + "scientific detail " * 20 for index in range(30))
        lines.extend([f"Final {title} evidence.", "", ""])
    source = "\n".join(lines)
    with tempfile.TemporaryDirectory() as directory:
        source_path = Path(directory) / "paper.md"
        source_path.write_text(source, encoding="utf-8")
        details = {}
        context = module._api_paper_context(source, source_path, "academic/raw/references/example/paper.md", details)
    assert details["mode"] == "sections"
    assert details["missing_sections"] == []
    assert len(context) <= module.REDUCED_CONTEXT_MAX_CHARS
    assert "Final Conclusions evidence." in context
    for line in context.splitlines():
        match = module.re.match(r"^<[^>]+#L(\d+)> (.*)$", line)
        if match:
            assert match.group(2).strip() == lines[int(match.group(1)) - 1].strip()


def test_reduced_section_budget_includes_all_headers_separators_and_markers():
    sections = [(f"Section {index}", "\n".join(["Evidence " + "x" * 90] * 400)) for index in range(10)]
    profile = {"reduced_context_max_chars": 500, "section_char_cap": 100}
    context = module.ic._assemble_reduced_context(profile, sections)
    assert len(context) <= 500
    assert len(module.ic._clip_context_section("source " * 500, 20)) <= 20
    lines = [f"Evidence {index:03d} " + "x" * 80 for index in range(100)]
    conclusion = "Final conclusion with conditions. " + "y" * 1700
    clipped = module.ic._clip_context_section("\n".join(lines + [conclusion]), 6000, preserve_lines=True)
    assert conclusion in clipped, "末段整行超过原尾部份额但仍在总预算内时，须重新分配预算而非丢弃"
    assert len(clipped) <= 6000


def test_api_bibliography_template_and_prompt_match_schema_and_actual_handles():
    template = module.api_bibliographic_decision_template()
    assert module.bibliographic_decision_schema(template)
    assert template["selections"]["year"] == {
        "candidate_id": "", "kind": "unknown", "status": "ambiguous",
    }
    context = {}
    prompt = module.build_api_paper_workspace_prompt(
        "# Paper\nEvidence.\n", Path("/nonexistent/short-paper.md"),
        "sources:\n  - academic/raw/references/example/paper.md\n", {}, context_diagnostics=context,
    )
    assert "<academic/raw/references/example/paper.md#L2> Evidence." in prompt
    assert "[^r1]: academic/raw/references/example/paper.md#L1" not in prompt
    assert "引用集合须覆盖整段的每项主张" in prompt
    assert "引用上下文已有 [^rN] handle" not in prompt
    assert '"doc_type": "paper|document|ambiguous"' not in prompt
    assert '"candidate_id": "title-01"' not in prompt
    assert json.dumps(template, ensure_ascii=False, indent=2) in prompt
    assert json.dumps(module.BIBLIOGRAPHIC_ENUMS, ensure_ascii=False) in prompt
    assert context["mode"] == "full"
    assert context["selected_raw_ranges"] == [{"start_line": 1, "end_line": 2}]


def _local_patch_wiki() -> str:
    return (
        "---\ntitle: Locked title\nauthors: [Alice]\n---\n"
        "# Locked title\n\n## Navigation\nKeep navigation.\n\n"
        "## 研究方向定位\nStable study. [^r1]\n\n"
        "## Content\n### Method\nKeep methods and conditions. [^r2]\n\n"
        "## Sources\n[^r1]: bad-locator\n[^r2]: academic/raw/references/example/paper.md#L2\n"
    )


def _local_patch_decision(catalog: dict, replacements: list[str]) -> dict:
    return {
        "protocol_version": module.API_WIKI_PATCH_PROTOCOL, "review_status": "patched",
        "patches": [{"target_id": target["target_id"], "replacement_text": replacement}
                    for target, replacement in zip(catalog["targets"], replacements)],
        "review_notes": [],
    }


def test_api_wiki_citation_patch_preserves_every_other_byte_and_fact():
    wiki = _local_patch_wiki()
    catalog = module._api_wiki_patch_catalog(wiki, ["脚注 [^r1] 不是精确 Raw locator: bad-locator"])
    locator = "academic/raw/references/example/paper.md#L1"
    decision = _local_patch_decision(catalog, [f"[^r1]: {locator}"])
    patched, changed = module._apply_api_wiki_patch(wiki, decision, catalog, {locator})
    assert patched == wiki.replace("bad-locator", locator)
    assert changed is False
    assert module._api_wiki_patch_schema(decision)


def test_api_wiki_missing_footnotes_append_without_rewriting_existing_definitions():
    wiki = _local_patch_wiki().rstrip()
    catalog = module._api_wiki_patch_catalog(wiki, ["脚注未定义: [^r3]", "脚注未定义: [^r4]"])
    locator = "academic/raw/references/example/paper.md#L2"
    decision = _local_patch_decision(catalog, [f"[^r3]: {locator}\n[^r4]: {locator}"])
    patched, changed = module._apply_api_wiki_patch(wiki, decision, catalog, {locator})
    assert patched.startswith(wiki + "\n")
    assert changed is False
    assert len(catalog["targets"]) == 1


def test_api_wiki_patch_rejects_unknown_ids_invented_evidence_and_scope_escape():
    wiki = _local_patch_wiki()
    locator = "academic/raw/references/example/paper.md#L1"
    catalog = module._api_wiki_patch_catalog(wiki, ["脚注 [^r1] 不是精确 Raw locator: bad-locator"])
    decisions = [
        _local_patch_decision(catalog, ["[^r1]: academic/raw/references/example/paper.md#L999"]),
        _local_patch_decision(catalog, [f"[^r2]: {locator}"]),
        _local_patch_decision(catalog, ["Changed unrelated fact.\n"]),
    ]
    extra_target = _local_patch_decision(catalog, [f"[^r1]: {locator}"])
    extra_target["patches"][0]["target_id"] = "outside-scope"
    decisions.append(extra_target)
    for decision in decisions:
        try:
            module._apply_api_wiki_patch(wiki, decision, catalog, {locator})
        except ValueError:
            pass
        else:
            raise AssertionError(f"不安全补丁被接受: {decision}")
    for errors in (["frontmatter: 缺失字段 'title'"], ["缺少 ## Content"]):
        try:
            module._api_wiki_patch_catalog(wiki.replace("[^r2]:", "body [^r2]:"), errors)
        except ValueError:
            pass
        else:
            raise AssertionError("未知局部目标必须拒绝")
    definition = "[^r2]: academic/raw/references/example/paper.md#L2\n"
    overlapping = wiki.replace(definition, "").replace("### Method\n", "### Method\n" + definition.replace("#L2", "待补充"))
    try:
        module._api_wiki_patch_catalog(overlapping, ["Content 含明确占位陈述", "脚注 [^r2] 不合法"])
    except ValueError:
        pass
    else:
        raise AssertionError("重叠目标必须拒绝")


def test_api_wiki_body_patch_tracks_fact_changes_and_rejects_boundary_changes():
    wiki = _local_patch_wiki()
    catalog = module._api_wiki_patch_catalog(wiki, ["研究方向定位没有精确 Raw locator 脚注"])
    citation_only = _local_patch_decision(catalog, ["Stable study. [^r1][^r2]\n\n"])
    patched, changed = module._apply_api_wiki_patch(wiki, citation_only, catalog, set())
    assert changed is False
    assert "Keep methods and conditions." in patched
    meaning_change = _local_patch_decision(catalog, ["Changed study object. [^r1]\n\n"])
    _patched, changed = module._apply_api_wiki_patch(wiki, meaning_change, catalog, set())
    assert changed is True
    combined = module._api_wiki_patch_catalog(
        wiki, ["研究方向定位没有精确 Raw locator 脚注", "脚注未定义: [^r9]"],
    )
    address = "academic/raw/references/example/paper.md#L2"
    replacements = ["Stable study. [^r9]\n\n" if target["scope"] == "body"
                    else f"[^r9]: {address}\n" for target in combined["targets"]]
    combined_result, changed = module._apply_api_wiki_patch(
        wiki, _local_patch_decision(combined, replacements), combined, {address},
    )
    assert f"[^r9]: {address}" in combined_result
    assert changed is False
    for replacement in ("---\ntitle: stolen\n---\n", "## Content\nChanged\n", "[^r9]: fake\n",
                        "<<<SLOTS>>>\nHijacked\n", "Unprovided RAW#L999 evidence.\n", "Stable study. [^r9]\n"):
        try:
            module._apply_api_wiki_patch(wiki, _local_patch_decision(catalog, [replacement]), catalog, set())
        except ValueError:
            pass
        else:
            raise AssertionError("正文补丁越过边界")


def test_api_local_repair_uses_one_patch_call_preserves_slots_and_records_validation():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/patch"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki()
        (extract / "wiki.md").write_text(wiki, encoding="utf-8")
        (extract / "paper.md").write_text("# Evidence\nSecond source line.\n", encoding="utf-8")
        state = {
            "transaction_id": "patch", "status": "write_wiki", "extract_dir": "temp/patch",
            "raw_dir": "academic/raw/references/example", "wiki_content": wiki,
            "slots_content": "validated original slots", "bibliographic_meta": {"title": "Locked title"},
        }
        calls = []

        def call_patch(_prompt, schema, **kwargs):
            calls.append(kwargs)
            catalog = module._api_wiki_patch_catalog(wiki, ["脚注 [^r1] 不是精确 Raw locator: bad-locator"])
            decision = _local_patch_decision(catalog, ["[^r1]: academic/raw/references/example/paper.md#L1"])
            assert schema(decision)
            return {"ok": True, "parsed": decision, "status": "ok", "history": [{"attempt": 1}]}

        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "call_json", side_effect=call_patch), \
                patch.object(module, "call_text", side_effect=AssertionError("引用修复不得重抽 slots")), \
                patch.object(module.inbox_state, "save"):
            module._record_api_validation(state, "wiki", ["bad locator"])
            success, message = module.step_repair_api_wiki(state, ["脚注 [^r1] 不是精确 Raw locator: bad-locator"])
            assert success, message
            module._record_api_validation(state, "wiki", [])
            assert module.step_write_slots(state) == (True, "")
            assert state["slots_content"] == "validated original slots"
            assert state["bibliographic_meta"] == {"title": "Locked title"}
            assert len(calls) == 1 and calls[0]["operation"] == "ingest_wiki_repair"
            assert calls[0]["retries"] == 0
            assert calls[0]["allow_profile_fallback"] is False
            telemetry = state["telemetry"]["api_ingest"]
            assert telemetry["first_pass_validation"]["wiki"] == "failed"
            assert telemetry["last_validation"]["wiki"] == "passed"
            assert telemetry["repair_attempts"][0]["validation"] == "passed"
            assert telemetry["repair_attempts"][0]["slots_invalidated"] is False
            assert "agent_ingest" not in state["telemetry"]


def test_api_placeholder_patch_preserves_substantive_uncertainty_and_code():
    wiki = _local_patch_wiki().replace(
        "Keep methods and conditions.",
        "作者认为该机制可能成立，但独立重复实验的证据仍待补充。",
    ).replace("### Method\n", "### Method\n```text\n待补充\n```\n待补充\n")
    catalog = module._api_wiki_patch_catalog(wiki, ["Content 含明确占位陈述"])
    assert len(catalog["targets"]) == 1
    assert catalog["targets"][0]["current_text"] == "待补充\n"
    target = catalog["targets"][0]
    assert wiki[:target["start"]].endswith("```\n")
    assert "证据仍待补充" not in target["current_text"]
    numbered = wiki.replace("```\n待补充\n", "```\n5. （待补充其他不足）\n")
    catalog = module._api_wiki_patch_catalog(numbered, ["Content 含明确占位陈述"])
    assert len(catalog["targets"]) == 1
    assert catalog["targets"][0]["current_text"] == "5. （待补充其他不足）\n"


def test_api_drafting_marker_handoff_prevents_downstream_and_extra_calls():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/marker"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki().replace("Stable study.", "研究对象……（此处为示例）")
        (extract / "wiki.md").write_text(wiki, encoding="utf-8")
        (extract / "paper.md").write_text("# Evidence\nSource fact.\n", encoding="utf-8")
        (extract / "agent-workspace.txt").write_text(
            f"<<<BIBLIOGRAPHIC>>>\n{{}}\n<<<WIKI>>>\n{wiki}<<<SLOTS>>>\nOriginal slots\n",
            encoding="utf-8",
        )
        state = {
            "transaction_id": "marker", "status": "write_wiki", "extract_dir": "temp/marker",
            "raw_dir": "academic/raw/references/example", "wiki_content": wiki,
            "slots_content": "Original slots", "agent_workspace": {
                "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                "execution_backend": "api", "output_path": "temp/marker/agent-workspace.txt",
            },
        }
        errors = module.wl.check_drafting_markers(wiki)
        assert errors
        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "step_write_wiki", return_value=(True, "")), \
                patch.object(module, "step_validate_wiki", return_value=errors), \
                patch.object(module, "call_json", side_effect=AssertionError("no new API calls")), \
                patch.object(module, "call_text", side_effect=AssertionError("no regeneration")), \
                patch.object(module, "step_write_slots", side_effect=AssertionError("no downstream")), \
                patch.object(module, "run_agent_graph_preflight", side_effect=AssertionError("no graph work")), \
                patch.object(module.inbox_state, "save"):
            result = module.run_prepare(state)
        assert result["status"] == "agent_required"
        assert result["agent_workspace"]["repair_scope"] == "wiki"
        attempt = result["telemetry"]["api_ingest"]["repair_attempts"][0]
        assert attempt["api_called"] is False
        assert not (root / "academic").exists()
        assert (extract / "wiki.md").read_text(encoding="utf-8") == wiki


def test_api_local_body_repair_invalidates_slots_and_syncs_only_workspace_segments():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/patch-body"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki().replace("Stable study.", "待补充")
        (extract / "wiki.md").write_text(wiki, encoding="utf-8")
        (extract / "paper.md").write_text("# Evidence\nChanged study object.\n", encoding="utf-8")
        original_prefix = '<<<BIBLIOGRAPHIC>>>\n{"locked": true}\n'
        workspace_path = extract / "agent-workspace.txt"
        workspace_path.write_text(original_prefix + f"<<<WIKI>>>\n{wiki}<<<SLOTS>>>\nstale slots\n", encoding="utf-8")
        state = {
            "transaction_id": "patch-body", "status": "write_wiki", "extract_dir": "temp/patch-body",
            "raw_dir": "academic/raw/references/example", "wiki_content": wiki, "slots_content": "stale slots",
            "_sparse_slots_best": {"content": "stale slots"},
            "agent_workspace": {"execution_backend": "api", "output_path": "temp/patch-body/agent-workspace.txt"},
        }
        catalog = module._api_wiki_patch_catalog(wiki, ["研究方向定位含明确占位陈述"])
        decision = _local_patch_decision(catalog, ["Changed study object. [^r2]\n\n"])
        calls = []

        def extract_slots(_prompt, **kwargs):
            calls.append(kwargs["operation"])
            return {"ok": True, "text": "<<<SLOTS>>>\n三元组:\n本论文 | 核心方法 | Method\n\n概念说明:\nMethod | New description.\n"}

        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "call_json", return_value={"ok": True, "parsed": decision}), \
                patch.object(module, "call_text", side_effect=extract_slots), patch.object(module.inbox_state, "save"):
            success, message = module.step_repair_api_wiki(state, ["研究方向定位含明确占位陈述"])
            assert success, message
            assert state["slots_content"] == ""
            assert "_sparse_slots_best" not in state
            assert state["agent_workspace"]["slots_invalidated"] is True
            assert module.step_write_slots(state) == (True, "")
        updated = workspace_path.read_text(encoding="utf-8")
        assert updated.startswith(original_prefix)
        assert "Keep methods and conditions." in updated
        assert "stale slots" not in updated
        assert calls == ["ingest_semantic_extract"]
        assert state["agent_workspace"]["slots_invalidated"] is False
        assert state["agent_workspace"]["output_sha256"] == module._file_sha256(workspace_path)


def test_api_wiki_unknown_targets_and_agent_backend_do_not_call_patch_worker():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/unknown-patch"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki()
        (extract / "wiki.md").write_text(wiki, encoding="utf-8")
        state = {"transaction_id": "unknown-patch", "extract_dir": "temp/unknown-patch", "wiki_content": wiki}
        with patch.object(module, "REPO", root), patch.object(module, "call_json", side_effect=AssertionError("不得调用 API")):
            with patch.object(module, "ingest_mode", return_value="api"):
                success, _message = module.step_repair_api_wiki(state, ["frontmatter: YAML 解析失败"])
                assert not success
            with patch.object(module, "ingest_mode", return_value="agent"):
                success, _message = module.step_repair_api_wiki(state, ["脚注未定义: [^r1]"])
                assert not success
        assert (extract / "wiki.md").read_text(encoding="utf-8") == wiki


def test_api_invalidated_slots_are_not_reused_after_workspace_materialization():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/invalidated-slots"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki()
        (extract / "skeleton.md").write_text(wiki, encoding="utf-8")
        (extract / "paper.md").write_text("# Evidence\nSecond source line.\n", encoding="utf-8")
        (extract / "agent-wiki-slots.txt").write_text(f"<<<WIKI>>>\n{wiki}<<<SLOTS>>>\nstale slots\n", encoding="utf-8")
        state = {
            "transaction_id": "invalidated-slots", "status": "write_wiki", "extract_dir": "temp/invalidated-slots",
            "paper_id": "example", "raw_dir": "academic/raw/references/example", "wiki_path": "academic/wiki/papers/example",
            "slots_content": "stale slots", "_awaiting_agent_wiki_slots": True,
            "agent_workspace": {"execution_backend": "api", "slots_invalidated": True},
        }
        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "call_text", return_value={"ok": True, "text": "<<<SLOTS>>>\n三元组:\n本论文 | 核心方法 | Fresh method\n"}) as worker:
            assert module.step_write_wiki(state) == (True, "")
            assert worker.call_count == 0
            assert state["slots_content"] == ""
            state["slots_content"] = "stale slots accidentally restored"
            assert module.step_write_slots(state) == (True, "")
        assert worker.call_count == 1
        assert worker.call_args.kwargs["operation"] == "ingest_semantic_extract"
        assert "Fresh method" in state["slots_content"]
        assert state["agent_workspace"]["slots_invalidated"] is False


def test_api_semantic_telemetry_records_actual_revalidation_after_repair():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/semantic-telemetry"
        extract.mkdir(parents=True)
        semantic_path = extract / "semantic.txt"
        semantic_path.write_text("invalid slots\n", encoding="utf-8")
        state = {
            "transaction_id": "semantic-telemetry", "extract_dir": "temp/semantic-telemetry",
            "semantic_path": "temp/semantic-telemetry/semantic.txt", "wiki_path": "academic/wiki/papers/example",
            "agent_workspace": {"execution_backend": "api"},
        }
        with patch.object(module, "REPO", root), patch.object(module.ic, "load_raw_abbr_map", return_value={}):
            errors, _warnings = module.step_validate_semantics(state)
            assert errors
            semantic_path.write_text("三元组:\n本论文 | 核心方法 | 稳定方法\n\n概念说明:\n稳定方法 | 局部方法说明。\n", encoding="utf-8")
            errors, warnings = module.step_validate_semantics(state)
            assert not errors, errors
            assert not [warning for warning in warnings if module.ic.is_blocking_warning(warning, module.NON_BLOCKING_ISSUES)]
        telemetry = state["telemetry"]["api_ingest"]
        assert telemetry["first_pass_validation"]["semantics"] == "failed"
        assert telemetry["last_validation"]["semantics"] == "passed"
        assert len(telemetry["validation_history"]) == 2


def test_missing_gloss_header_uses_shared_validator_without_worker_or_file_rewrite():
    text = ("三元组:\n本论文 | 核心方法 | 稳定方法\n"
            "稳定方法 | 本文用它生成低维表示，并保持数据之间的相似关系。\n")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        semantic = root / "semantic.txt"
        semantic.write_text(module.normalize_slots(text), encoding="utf-8")
        original = semantic.read_bytes()
        for backend in ("agent", "api"):
            state = {"transaction_id": "missing-gloss-" + backend,
                     "semantic_path": "semantic.txt", "wiki_path": "academic/wiki/papers/example",
                     "agent_workspace": {"execution_backend": backend}}
            with patch.object(module, "REPO", root), \
                    patch.object(module.ic, "load_raw_abbr_map", return_value={}), \
                    patch.object(module, "call_json", side_effect=AssertionError("no model needed")):
                errors, warnings = module.step_validate_semantics(state)
            assert not errors, errors
            assert not warnings, warnings
            assert state["semantic_triple_count"] == 1
            assert state["concept_gloss_count"] == 1
            assert state["semantic_slot_diagnostics"]["format_repairs"][0]["line_numbers"] == [3]
            assert semantic.read_bytes() == original


def test_api_prepare_uses_one_local_wiki_revision_then_hands_off_without_regeneration():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/patch-budget"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki()
        (extract / "wiki.md").write_text(wiki, encoding="utf-8")
        (extract / "paper.md").write_text("# Evidence\nSecond source line.\n", encoding="utf-8")
        output = extract / "agent-workspace.txt"
        output.write_text(f"<<<BIBLIOGRAPHIC>>>\n{{}}\n<<<WIKI>>>\n{wiki}<<<SLOTS>>>\nOriginal slots\n", encoding="utf-8")
        state = {
            "transaction_id": "patch-budget", "status": "write_wiki", "extract_dir": "temp/patch-budget",
            "raw_dir": "academic/raw/references/example", "wiki_content": wiki, "slots_content": "Original slots",
            "agent_workspace": {"protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                                "execution_backend": "api", "output_path": "temp/patch-budget/agent-workspace.txt"},
        }
        writes = []

        def write_wiki(current):
            skipped = current.pop("_skip_wiki_for_slots_resume", False)
            writes.append("reuse" if skipped else "initial")
            return True, ""

        def validate_wiki(current):
            errors = ["脚注 [^r1] 不是精确 Raw locator: bad-locator"]
            module._record_api_validation(current, "wiki", errors)
            return errors

        catalog = module._api_wiki_patch_catalog(wiki, ["脚注 [^r1] 不是精确 Raw locator: bad-locator"])
        decision = _local_patch_decision(catalog, ["[^r1]: academic/raw/references/example/paper.md#L1"])
        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module, "step_write_wiki", side_effect=write_wiki), \
                patch.object(module, "step_validate_wiki", side_effect=validate_wiki), \
                patch.object(module, "call_json", return_value={"ok": True, "parsed": decision}) as worker, \
                patch.object(module, "call_text", side_effect=AssertionError("不得全页重写")), \
                patch.object(module.inbox_state, "save"):
            result = module.run_prepare(state)
        assert writes == ["initial", "reuse"]
        assert worker.call_count == 1
        assert result["status"] == "agent_required"
        assert result["recovery"]["attempts"]["wiki_revision"] == 1
        assert result["agent_workspace"]["repair_scope"] == "wiki"
        assert result["agent_write_to"] == "temp/patch-budget/agent-workspace.txt"
        assert "Keep methods and conditions." in (extract / "wiki.md").read_text(encoding="utf-8")
        assert "academic/raw/references/example/paper.md#L1" in output.read_text(encoding="utf-8")
        assert "reading_strategy" not in result["agent_workspace"]


def test_candidate_bibliography_schema_reports_field_paths_without_repair():
    decision = module.api_bibliographic_decision_template()
    decision["selections"]["year"]["kind"] = ["published"]
    decision["selections"]["title"]["candidate_id"] = 123
    decision["selections"]["authors"]["accepted_ids"] = [123]
    decision["selections"]["authors"]["proposed"] = [
        {"value": "Alice Example", "locator": "paper.md#L3"},
        {"value": "", "evidence": ""},
    ]
    original = json.loads(json.dumps(decision))
    errors = module.bibliographic_decision_schema_errors(decision)
    assert not module.bibliographic_decision_schema(decision)
    for field_path in (
        "selections.year.kind", "selections.title.candidate_id",
        "selections.authors.accepted_ids[0]",
        "selections.authors.proposed[0]", "selections.authors.proposed[1].value",
        "selections.authors.proposed[1].evidence",
    ):
        assert any(field_path in error for error in errors), (field_path, errors)
    assert any("缺少 evidence" in error and "多余 locator" in error for error in errors)
    assert decision == original
    try:
        module.compile_bibliographic_decision(decision, {})
    except ValueError as exc:
        assert "selections.authors.proposed[0]" in str(exc)
    else:
        raise AssertionError("错误字段必须阻断书目编译")


def test_candidate_bibliography_schema_accepts_valid_modes_and_rejects_bad_shapes():
    for authors in (
        {"accepted_ids": [], "rejected_ids": [], "proposed": [], "status": "ambiguous"},
        {"accepted_ids": ["author-01"], "rejected_ids": [], "proposed": [], "status": "confirmed"},
        {"accepted_ids": [], "rejected_ids": [], "proposed": [
            {"value": "Alice Example", "evidence": "paper.md#L3"},
        ], "status": "corrected"},
    ):
        decision = module.api_bibliographic_decision_template()
        decision["selections"]["authors"] = authors
        assert module.bibliographic_decision_schema_errors(decision) == []
        assert module.bibliographic_decision_schema(decision)
    for decision in (None, [], {}, {"protocol_version": "candidate-id-v2"}):
        assert module.bibliographic_decision_schema_errors(decision)
        assert not module.bibliographic_decision_schema(decision)
    for field_name, field_value in (
        ("protocol_version", "wrong"), ("doc_type", ["paper"]),
        ("review_status", "unknown"), ("conflicts", [123]),
        ("review_notes", [123]), ("selections", []),
    ):
        decision = module.api_bibliographic_decision_template()
        decision[field_name] = field_value
        assert any(field_name in error for error in module.bibliographic_decision_schema_errors(decision))


def test_resume_candidate_bibliography_reports_proposal_field_error_without_api():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract_dir = root / "temp/review"
        extract_dir.mkdir(parents=True)
        (extract_dir / "paper.md").write_text("# Paper\n\nAlice Example\n", encoding="utf-8")
        decision = module.api_bibliographic_decision_template()
        decision["selections"]["authors"]["proposed"] = [
            {"value": "Alice Example", "locator": "paper.md#L3"},
        ]
        review_path = extract_dir / "bibliographic-review.json"
        review_path.write_text(json.dumps(decision), encoding="utf-8")
        state = {
            "status": "agent_required", "extract_dir": "temp/review",
            "bibliographic_review": {
                "status": "prepared", "draft_path": "temp/review/bibliographic-review.json",
                "catalog": {"fields": {}},
            },
        }
        with patch.object(module, "REPO", root), \
                patch.object(module, "call_text", side_effect=AssertionError("不得调用模型")), \
                patch.object(module, "call_json", side_effect=AssertionError("不得调用模型")):
            assert not module._resume_bibliographic_review(state)
        assert any("selections.authors.proposed[0]" in error for error in state["errors"])
        assert state["status"] == "agent_required"
        assert json.loads(review_path.read_text(encoding="utf-8")) == decision


def test_acm_family_author_candidates_support_inline_marker_and_markup():
    for marker in ("ACM Reference Format:", "## ACM Reference Format:\n\n"):
        text = (
            "# Precise Title\n\n" + marker
            + " Alice Example, Claudia d’Amato, and Sören Auer. 2024. "
            + "Precise <sub>Title</sub>. ACM Comput. Surv. 54, 4, Article 71. "
            + "https://doi.org/10.1145/1234567\n\n## 1 INTRODUCTION\n"
        )
        entries = module._acm_reference_author_entries(text)
        assert [entry["value"] for entry in entries] == [
            "Alice Example", "Claudia d’Amato", "Sören Auer",
        ]
        assert all(module._bibliographic_evidence_contains(entry["value"], entry["evidence"], text) for entry in entries)
        bibliography = {"front_matter_blocks": [{"text": text}]}
        candidates = module.build_bibliographic_candidates(bibliography, text)
        assert all(entry["value"] in candidates["authors"] for entry in entries)
        assert module._acm_reference_title_candidates(text) == ["Precise Title"]


def test_acm_family_profile_does_not_accept_body_references_partial_or_wrong_identity():
    citation = (
        "ACM Reference Format: Alice Example and Bob Sample. 2024. Precise Title. "
        "ACM Comput. Surv. 54, 4, Article 71. https://doi.org/10.1145/1234567\n"
    )
    for text in (
        "# Precise Title\n\n## References\n" + citation,
        "# Precise Title\n\n## 1 INTRODUCTION\n" + citation,
        "# Precise Title\n" + "\n" * 80 + citation,
        "# Different Paper\n\n" + citation,
        "# Precise Title\n\n" + citation.replace("Alice Example and Bob Sample", "Alice Example et al"),
        "# Precise Title\n\n" + citation.replace("Alice Example and Bob Sample", "Alice Example and University Example"),
        "# Precise Title\n\n" + citation.replace("Alice Example and Bob Sample", "Alice Example and Bob"),
    ):
        assert module._acm_reference_author_entries(text) == [], text


def test_acm_family_author_candidates_require_complete_pdf_agreement():
    text = (
        "# Precise Title\n\nACM Reference Format: Alice Example and Bob Sample. "
        "2024. Precise Title. ACM Comput. Surv. 54, 4, Article 71. "
        "https://doi.org/10.1145/1234567\n\n## 1 INTRODUCTION\n"
    )
    for pdf_text in (
        "", text.replace("Bob Sample", "Bob Sampler"),
        text.replace("Alice Example and Bob Sample", "Bob Sample and Alice Example"),
        text.replace("10.1145/1234567", "10.1145/7654321"),
        text.replace("Alice Example and Bob Sample", "Alice Example"),
    ):
        bibliography = {"front_matter_blocks": [{"text": pdf_text}]}
        assert module._acm_reference_author_entries(text, bibliography) == []
    bibliography = {"front_matter_blocks": [{"text": text}]}
    assert [entry["value"] for entry in module._acm_reference_author_entries(text, bibliography)] == ["Alice Example", "Bob Sample"]
    assert module._acm_reference_author_entries(text, {}) == []
    wrapped_pdf = (
        "ACM Reference Format:\nAlice Example and Bob Sample.\n2024. Precise\n"
        "Title. ACM\nComput. Surv.\n54, 4,\nArticle 71.\n\n"
        "https://doi.org/10.1145/1234567\nINTRODUCTION\n"
    )
    bibliography = {"front_matter_blocks": [{"text": wrapped_pdf}]}
    assert len(module._acm_reference_author_entries(text, bibliography)) == 2


def test_acm_family_candidates_supplement_only_missing_verified_authors():
    text = (
        "# Precise Title\n\nACM Reference Format: Alice Example and Bob Sample. "
        "2024. Precise Title. ACM Comput. Surv. 54, 4, Article 71. "
        "https://doi.org/10.1145/1234567\n\n## 1 INTRODUCTION\n"
    )
    bibliography = {
        "authors": ["Alice Example"],
        "front_matter_blocks": [{"text": text}],
    }
    with patch.object(module, "extract_authors_from_text", return_value=["Alice Example"]), patch.object(
        module, "_repeated_title_authors", return_value=[],
    ):
        candidates = module.build_bibliographic_candidates(bibliography, text)
        assert candidates["authors"] == ["Alice Example", "Bob Sample"]
        assert candidates["candidate_records"]["authors"] == [
            {"value": "Bob Sample", "evidence": "paper.md#L3"},
        ]
        catalog = module.build_bibliographic_candidate_catalog(candidates, bibliography, text)
        supplemented = [
            entry for entry in catalog["fields"]["authors"]
            if entry["value"] == "Bob Sample" and entry["evidence"] == "paper.md#L3"
        ]
        assert len(supplemented) == 1
        assert supplemented[0]["evidence"] == "paper.md#L3"
        assert supplemented[0]["authority"] == "candidate_only"
        bibliography["authors"].append("Bob Sample")
        assert module.build_bibliographic_candidates(bibliography, text)["candidate_records"]["authors"] == []
        bibliography["authors"] = ["Alice Example"]
        bibliography["front_matter_blocks"] = [{"text": text.replace("Bob Sample", "Bob Sampler")}]
        assert module.build_bibliographic_candidates(bibliography, text)["authors"] == ["Alice Example"]


def test_api_candidate_catalog_compaction_preserves_all_evidence_and_identity():
    text = "# Precise Title\n\nAlice Example\n\n2024. DOI 10.1145/1234567\n"
    bibliography = {
        "title": "Precise Title", "authors": ["Alice Example"], "year": "2024",
        "doi": "10.1145/1234567", "evidence": {"title": "pdf_metadata.title"},
        "layout_candidates": {"affiliations": [{
            "value": "Example University", "evidence": "pdf_layout_front_matter.page1.block4",
        }]},
    }
    candidates = module.build_bibliographic_candidates(bibliography, text)
    catalog = module.build_bibliographic_candidate_catalog(candidates, bibliography, text)
    original = json.loads(json.dumps(catalog))
    view = module._api_candidate_catalog(catalog)
    assert "providers" not in view
    for field, entries in catalog["fields"].items():
        rendered_entries = view["fields"][field]
        if field == "authors":
            rendered_entries = [
                {"value": group["value"], **candidate}
                for group in rendered_entries["exact_value_groups"] for candidate in group["candidates"]
            ]
        assert {entry["id"]: entry for entry in rendered_entries} == {
            entry["id"]: {key: value for key, value in entry.items() if key not in {"provider", "authority"}}
            for entry in entries
        }
    assert view["excluded_affiliations"][0]["value"] == "Example University"
    assert view["excluded_affiliations"][0]["evidence"] == "pdf_layout_front_matter.page1.block4"
    assert catalog == original
    assert len(json.dumps(view, ensure_ascii=False)) < len(json.dumps(catalog, ensure_ascii=False))
    rendered = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
    for prompt in (
        module.build_bibliographic_review_prompt(catalog, text),
        module.build_api_paper_workspace_prompt(text, Path("/nonexistent/paper.md"), "sources:\n  - academic/raw/references/example/paper.md\n", catalog),
    ):
        assert rendered in prompt
        assert "candidate_only" in prompt
    assert module.compile_bibliographic_decision(_candidate_id_decision(catalog), catalog, text)



def test_year_candidate_rejects_dimensions_body_citations_and_invalid_arxiv_months():
    for source in (
        "# Paper\nAlice Example\nThe model has dimension 2048.\n",
        "# Paper\n## Introduction\nPublished 2023 in an earlier study.\n",
        "# Paper\n" + "\n" * 70 + "Hidden dimension 2048.\n",
        "# Paper\narXiv:2699.12345\n",
        "# Paper\nMay use 2048 neurons.\n",
        "# Paper\nResults published between 2020 and 2024 were compared.\n",
        "# Paper\n## References\n[1] Paper, 2023.\n",
    ):
        assert module.extract_year_from_md(source) == "", source
    for source, expected, locator in (
        ("# Paper\nPublished 5 October 2026\narXiv:2509.12345\n", "2026", "paper.md#L2"),
        ("# Paper\narXiv:2609.12345v1\nHidden dimension 2048.\n", "2026", "paper.md#L2"),
        ("# Paper\n21 Sep 2026\n", "2026", "paper.md#L2"),
        ("# Paper\nReceived January 2025; Published February 2026\n", "2026", "paper.md#L2"),
        ("# Paper\nPhys. Rev. B 106, 115117 (2022)\n", "2022", "paper.md#L2"),
    ):
        assert module._markdown_year_evidence(source) == (expected, locator)
        catalog = module.build_bibliographic_candidate_catalog(
            module.build_bibliographic_candidates({}, source), {}, source)
        year = next(x for x in catalog["fields"]["year"] if x["value"] == expected)
        assert year["evidence"] == locator


def test_api_author_groups_preserve_duplicate_provider_evidence_and_distinct_names():
    catalog = {"fields": {"authors": [
        {"id": "author-01", "value": "Alice Example", "evidence": "pdf_metadata.author"},
        {"id": "author-02", "value": "Bob Example", "evidence": "paper.md#L3"},
        {"id": "author-03", "value": "Alice Example", "evidence": "pdf_layout_front_matter.page1.block3"},
        {"id": "author-04", "value": "Alice Examples", "evidence": "paper.md#L3"},
    ]}}
    original = json.loads(json.dumps(catalog))
    groups = module._api_candidate_catalog(catalog)["fields"]["authors"]["exact_value_groups"]
    assert [g["value"] for g in groups] == ["Alice Example", "Bob Example", "Alice Examples"]
    assert groups[0]["candidates"] == [
        {"id": "author-01", "evidence": "pdf_metadata.author"},
        {"id": "author-03", "evidence": "pdf_layout_front_matter.page1.block3"},
    ]
    assert catalog == original


def test_condition_packet_keeps_middle_method_equations_and_limits_together():
    lines = ["# Paper", "## Abstract", "A tractable model.", "## Introduction"]
    disclaimer = "We claim no computational advantage; the smallest variant remains below the baseline."
    lines += [disclaimer, ""] + ["Introductory background " * 35] * 40
    lines += ["## Methods", "### Encoding", "Setup description " * 35] * 20
    packet = [
        "### Local derivative analysis", "",
        "Let the readout be defined by the following expression.", "", "$$ z = a b c $$", "",
        "Under independent reference initialisation we obtain:", "", "$$ V_a = 1/48 $$", "",
        "while differentiation with respect to the other coordinates gives:", "", "$$ V_b = 1/32 $$", "",
        "This result does not characterise the full loss gradient and does not explain downstream accuracy.",
    ]
    offset = len(lines)
    lines += packet + ["### Training"] + ["Training details " * 35] * 40
    lines += ["## References", "This result does not guarantee REFERENCE_ONLY."]
    source = "\n".join(lines)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "paper.md"
        path.write_text(source)
        diagnostics = {}
        context = module._api_paper_context(source, path, "academic/raw/references/demo/paper.md", diagnostics)
    assert len(context) <= module.REDUCED_CONTEXT_MAX_CHARS
    for i, line in enumerate(packet[1:], offset + 2):
        if line:
            assert f"<academic/raw/references/demo/paper.md#L{i}> {line}" in context
    assert "REFERENCE_ONLY" not in context
    assert disclaimer in context


def test_api_validation_history_distinguishes_repaired_artifacts_and_legacy_unknowns():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        workspace = root / "workspace.txt"
        workspace.write_text("initial invalid bibliography")
        state = {"agent_workspace": {"execution_backend": "api", "output_path": "workspace.txt"}}
        with patch.object(module, "REPO", root):
            module._record_api_validation(state, "workspace_protocol", [])
            module._record_api_validation(state, "bibliography", ["conflict"])
            first_hash = state["telemetry"]["api_ingest"]["initial_workspace_sha256"]
            workspace.write_text("repaired bibliography and corrected wiki")
            state["wiki_content"] = "corrected wiki"
            module._record_api_validation(state, "bibliography", [])
            module._record_api_validation(state, "wiki", [])
            t = state["telemetry"]["api_ingest"]
            assert t["initial_artifact_validation"] == {"workspace_protocol": "passed", "bibliography": "failed"}
            assert t["last_validation"]["bibliography"] == "passed"
            assert t["first_pass_validation_scope"] == "first_check_per_stage"
            assert t["validation_history"][-1]["workspace_sha256"] != first_hash
            assert t["validation_history"][-1]["artifact_sha256"]["wiki_content"]
            legacy = {"agent_workspace": state["agent_workspace"], "telemetry": {"api_ingest": {
                "validation_history": [{"stage": "bibliography", "validation": "failed"}]}}}
            module._record_api_validation(legacy, "bibliography", [])
            assert "initial_workspace_sha256" not in legacy["telemetry"]["api_ingest"]
            assert "workspace_sha256" not in legacy["telemetry"]["api_ingest"]["validation_history"][0]



def test_bibliographic_author_variation_is_not_reported_as_omission():
    md = "# Stable Paper\n\nAlice M. Example and Bob Builder\n"
    result = module.bibliographic_quality_warnings(
        {"title": "Stable Paper", "authors": ["Alice Example", "Bob Builder"]}, md)
    assert [w["issue"] for w in result] == ["bibliographic_author_names_differ"]
    missing = module.bibliographic_quality_warnings(
        {"title": "Stable Paper", "authors": ["Alice M. Example"]}, md)
    assert [w["issue"] for w in missing] == ["bibliographic_authors_incomplete"]


def test_venue_candidates_reject_affiliations_preserve_publication_lines():
    blocks = [{"text": "Dartmouth College, Department of Computer Science\nScience", "evidence": "block1"},
              {"text": "Department of Cell Biology", "evidence": "block2"},
              {"text": "Journal of the National Cancer Institute", "evidence": "block3"}]
    values = [v["value"] for v in module._layout_venue_candidates(blocks)]
    assert values == ["Science", "Journal of the National Cancer Institute"], values
    assert module._layout_venue_candidates([{"text": "Science Department", "evidence": "x"}]) == []


def test_locked_bibliography_change_is_rejected_before_mutation():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "paper.md").write_text("# Paper")
        (root / "out.txt").write_text('<<<BIBLIOGRAPHIC>>>\n{}\n<<<WIKI>>>\n# Changed\n<<<SLOTS>>>\n三元组:\n')
        state = {"status": "agent_required", "extract_dir": ".", "transaction_id": "scope",
                 "bibliographic_review": {"status": "ok", "decision": {"locked": True}},
                 "agent_workspace": {"protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                                     "repair_scope": "wiki", "output_path": "out.txt",
                                     "paper_md_sha256": module._file_sha256(root / "paper.md")}}
        with patch.object(module, "REPO", root), patch.object(module.inbox_state, "transition") as advance:
            assert not module.resume_agent_workspace(state)
            advance.assert_not_called()
        assert "BIBLIOGRAPHIC" in state["errors"][0]
        assert "--agent-reopen" in state["errors"][0]
        assert state["status"] == "agent_required"


def test_landed_hash_drift_stops_run_one_before_commit():
    state = {"status": "graph_ready", "transaction_id": "landed-drift"}
    with patch.object(module, "refresh_agent_workspace_handoff", return_value=False), \
         patch.object(module, "agent_workspace_hash_errors", return_value=["changed workspace"]), \
         patch.object(module.inbox_state, "save"), \
         patch.object(module, "run_commit", side_effect=AssertionError("must not commit")):
        result = module.run_one(state, True)
    assert result["status"] == "graph_ready"
    assert result["resume_blocked"] == "landed_artifact_changed"


def test_explicit_reopen_preserves_input_baseline_and_old_decision():
    state = {"status": "agent_required", "transaction_id": "scope",
             "bibliographic_review": {"status": "ok", "decision": {"locked": True}},
             "agent_workspace": {"protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                                 "repair_scope": "wiki", "paper_md_sha256": "original",
                                 "validation_receipt": {"old": True}}}
    with patch.object(module.inbox_state, "save") as save, patch.object(module, "read_agent_workspace", return_value={"read": True}):
        assert module.explicit_agent_workspace_reopen(state) == {"read": True}
        save.assert_called_once()
    assert state["status"] == "agent_required"
    assert state["agent_workspace"]["repair_scope"] == "all"
    assert state["agent_workspace"]["paper_md_sha256"] == "original"
    assert "validation_receipt" not in state["agent_workspace"]
    assert state["bibliographic_review"]["decision"] == {"locked": True}
    assert state["workspace_refresh_history"][-1]["previous_bibliographic_decision"] == {"locked": True}


def test_landed_workspace_read_check_and_reopen_never_reopen_draft():
    for stage in ("graph_ready", "update_graph", "validate_graph", "finalize_tail", "completed", "failed"):
        state = {"status": stage, "transaction_id": "landed", "pipeline_script": ".scripts/ingest_paper.py"}
        if stage == "failed":
            state["resume_from"] = "graph_ready"
        before = json.dumps(state)
        for action in (module.read_agent_workspace, module.check_agent_workspace,
                       module.explicit_agent_workspace_reopen):
            with patch.object(module, "resume_agent_workspace", side_effect=AssertionError("must not materialize")):
                result = action(state)
            assert result["validation"] == "not_applicable"
            assert "resume" in result["next_actions"]
            assert "check" not in result["next_actions"]
            assert result["outputs"] == []
        # check telemetry is allowed, but the pipeline stage is not reopened.
        assert state["status"] == stage
        module.reopen_agent_workspace(state, "hash", ["changed"])
        assert state["status"] == stage
        assert state["resume_blocked"] == "landed_artifact_changed"


def test_api_handoff_telemetry_is_bounded_and_source_unchanged():
    import copy
    state = {"transaction_id": "range-test", "telemetry": {"api_ingest": {
        "evidence_context": {"mode": "full", "selected_raw_ranges": [{"start_line": i, "end_line": i} for i in range(100)]}
    }}}
    before = copy.deepcopy(state)
    result = module._api_telemetry_payload(state)
    context = result["evidence_context"]
    assert "selected_raw_ranges" not in context
    assert context["selected_raw_range_count"] == 100
    assert context["selected_raw_ranges_ref"]["path"].endswith("range-test.json")
    assert state == before


def test_paper_noisy_text_view_keeps_line_and_formula_coordinates():
    import read_paper
    sample = "re<sub>sea</sub>rch into op<sub>tim</sub>ization " * 6
    math = "$a<sub>i</sub>$ H<sub>2</sub>O"
    source = "\n".join(("## Abstract", sample+math, "$$", sample, "$$", "plain sentence"))
    details = {}
    view = read_paper.evidence_view(source, diagnostics=details)
    assert view.splitlines()[1] == "research into optimization " * 6 + math
    assert view.splitlines()[3] == sample
    assert details["paper_view"]["unresolved_lines"] == 1
    assert read_paper.evidence_view(math) == math
    for opening, closing in (("<table>", "</table>"), ("```", "```"), (r"\[", r"\]")):
        block = "\n".join((opening, sample, closing))
        assert read_paper.evidence_view(block) == block


def test_paper_pdf_recovery_needs_unique_match_and_unchanged_numbers():
    import read_paper
    text = "The reported experiment used 20 samples in a carefully controlled trial, with several different conditions."
    def native(s):
        return s, s.replace(" ", ""), [i for i, ch in enumerate(s) if ch != " "]
    noisy = text.replace("controlled", "con rolled")
    assert read_paper._native_paragraph(noisy, native(text)) == text
    assert read_paper._native_paragraph(noisy, native(text+" "+text)) is None
    assert read_paper._native_paragraph(noisy, native(text.replace("20", "21"))) is None


def test_long_paper_supplements_have_bounded_original_handles_and_no_bibliography():
    import read_paper
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)/"paper.md"
        text = ("## Abstract\nSee Appendix F.2 for details.\n## Results\n" + "Example findings.\n"*4800
                + "## References\n[1] Omitted bibliographic entry, 2023\n## F.2 Additional methods\n"
                + "The authors test held-out inputs.\n## G.3 Ablation\nNo gain on the smaller set.\n")
        p.write_text(text)
        d = {}
        selected = module._api_paper_context(text, p, "academic/raw/sample/paper.md", d)
        assert "Omitted bibliographic" not in selected
        assert len(selected) <= module.ic.context_profile("paper")["reduced_context_max_chars"]
        for h,k in d["supplement_lines"]:
            assert f"#L{k}> {text.splitlines()[k-1]}" in selected
        assert len(d["supplement_lines"]) == 2
        contract = module._agent_reading_contract(p, {"reading_strategy": "adaptive_sections"})
        assert len(contract["outline"]["supplement_candidates"]) == 2
        assert p.read_text() == text
        assert read_paper.evidence_view(text) == text
        before = "## Appendix A Limitations\nOnly validated locally.\n## References\n[1] 1999"
        assert module.ic._paper_supplements(before, None)[1] == [(1,2)]
        assert not module.ic._paper_supplements("## References\n[1] test\n", None)[0]
        p.write_text("## Abstract\nShort paper.\n")
        assert module.ic.build_source_context("paper", p.read_text(), source_path=p,
                                              force_reduced=True) == p.read_text()


def test_appendix_prioritizes_limit_over_preamble_caption_and_equation():
    text = ("## References\n[1] A reference\n## A.2 Limitations\nSetup follows.\n"
            "$$\n\\text{however, see Table 2}\n$$\nTable 2: However, this is a caption.\n"
            "However, the experiment is limited to small instances.\n## B Benchmarks\n"
            "Experimental setup.\nTable 3 reports the results.\n")
    result, selected = module.ic._paper_supplements(text, None, budget=190)
    assert selected == [(3, 9), (10, 12)]
    assert len(result) <= 190 and "caption" not in result and "setup" not in result
    assert module.ic._paper_supplements(text, None, budget=10) == ("", [])


def test_paper_venue_rejects_prose_preserves_publication_and_replay():
    evidence = "pdf_layout_front_matter.page1.block3"
    line = "We consider applications in materials science and related fields."
    b = {"venue":"science and related fields", "evidence":{"venue":evidence},
         "front_matter_blocks":[{"page":1, "block":3, "text":line}]}
    repaired, removed = module.repair_layout_venue(b)
    assert removed == b["venue"] and not repaired["venue"] and b["venue"]
    assert not module.repair_layout_venue(dict(b, external_receipt={"id":1}))[1]
    assert not module.repair_layout_venue(dict(b, front_matter_blocks=[]))[1]
    block = {"text":line+"\nNature Physics 17, 22 (2022)", "evidence":evidence}
    assert [v["value"] for v in module._layout_venue_candidates([block])] == ["Nature Physics"]


def test_paper_section_only_citation_detected_for_staged_and_readable_sources():
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td)/"paper.md"
        raw.write_text("# Paper\n## Abstract\n\nObserved effect.\n")
        wiki = Path(td)/"wiki.md"
        base = "academic/raw/sample/paper.md"
        for locator,bad in [("L2",True),("L2-L3",True),("L2-L4",False),("L4",False)]:
            wiki.write_text(f"---\ntype: paper-summary\n---\n## Content\nStatement.[^r1]\n"
                            f"## Sources\n[^r1]: {base}#{locator}\n")
            errors = module.wl.validate_wiki_page(wiki,raw_overrides={base:raw})
            assert any("仅指向章节标题" in e for e in errors) == bad, errors


def main():
    import graph_lib as gl
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    original_graph_db = gl.GRAPH_DB
    with tempfile.TemporaryDirectory() as directory:
        graph_path = Path(directory) / "graph.db"
        conn = sqlite3.connect(graph_path)
        gl.init_schema(conn)
        conn.close()
        gl.GRAPH_DB = graph_path
        try:
            for test in tests:
                try:
                    test()
                    passed += 1
                except AssertionError as exc:
                    print(f"FAIL {test.__name__}: {exc}")
                    return 1
        finally:
            gl.GRAPH_DB = original_graph_db
    print(f"ingest_paper regression: {passed}/{len(tests)} PASS")
    return 0



def test_api_wiki_patch_rejects_source_drift_before_write():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/patch"
        extract.mkdir(parents=True)
        wiki = _local_patch_wiki()
        (extract / "wiki.md").write_text(wiki)
        (extract / "paper.md").write_text("# Evidence\nSecond source line.\n")
        state = {"transaction_id": "patch", "extract_dir": "temp/patch",
                 "raw_dir": "academic/raw/references/example", "wiki_content": wiki,
                 "slots_content": "locked slots"}
        errors = ["脚注 [^r1] 不是精确 Raw locator: bad-locator"]
        def drifting_worker(_prompt, _schema, **_kwargs):
            catalog = module._api_wiki_patch_catalog(wiki, errors)
            (extract / "paper.md").write_text("source edited while waiting\n")
            return {"ok": True, "parsed": _local_patch_decision(catalog, [
                "[^r1]: academic/raw/references/example/paper.md#L1"]), "history": [{}]}
        with patch.object(module, "REPO", root), patch.object(module, "ingest_mode", return_value="api"), \
                patch.object(module.inbox_state, "save"), patch.object(module, "call_json", side_effect=drifting_worker):
            success, message = module.step_repair_api_wiki(state, errors)
        assert not success and "来源" in message
        assert (extract / "wiki.md").read_text() == wiki
        assert state["wiki_content"] == wiki and state["slots_content"] == "locked slots"


def test_workspace_handoff_upgrades_api_and_legacy_without_mutating_state():
    import copy
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        extract = root / "temp/handoff"
        extract.mkdir(parents=True)
        (extract / "paper.md").write_text("# Paper\nfront\fsecond\vthird\n## Conclusions\nSupported.\n")
        (extract / "agent-skeleton.md").write_text("# Skeleton")
        (extract / "bibliographic-candidates.json").write_text('{"fields": {}}')
        for backend in ("agent", "api"):
            for existing in (False, True):
                state = {
                    "transaction_id": "handoff", "status": "agent_required",
                    "extract_dir": "temp/handoff", "errors": ["invalid triple"],
                    "agent_workspace": {
                        "protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                        "execution_backend": backend, "repair_scope": "slots",
                        "output_path": "temp/handoff/agent-workspace.txt",
                    },
                    "bibliographic_review": {"status": "ok", "decision": {"locked": True}},
                    "attempts": {"semantic_revision": 2},
                }
                if existing:
                    state["agent_task"] = module.agent_task.make_task(
                        kind="ingest_paper", transaction_id="handoff",
                        inputs=[{"name": "paper", "path": "temp/handoff/paper.md"}],
                        outputs=[{"name": "workspace", "path": "temp/handoff/agent-workspace.txt"}],
                        protocol={"name": module.AGENT_WORKSPACE_PROTOCOL},
                        issues=[module._agent_repair_issue("workspace", "invalid triple")],
                        commands={"resume": "legacy command"},
                    )
                before = copy.deepcopy(state)
                with patch.object(module, "REPO", root):
                    task = module.read_agent_workspace(state)
                assert state == before, "read must not mutate locked state or budgets"
                assert task["protocol"]["wiki"]["claim_rules"] == list(module.PAPER_WIKI_CLAIM_RULES)
                assert task["protocol"]["semantics"]["format"]["section_headers"] == ["三元组:", "概念说明:"]
                assert task["protocol"]["repair_scope"] == "slots"
                assert task["protocol"]["bibliography"]["locked"] is True
                expected = module.BIBLIOGRAPHIC_DECISION_PROTOCOL if backend == "api" else module.AGENT_BIBLIOGRAPHIC_PROTOCOL
                assert task["protocol"]["bibliography"]["contract"] == expected
                assert task["protocol"]["bibliography"]["template"]["protocol_version"] == expected
                assert task["execution_backend"] == backend
                assert task["issues"][0]["scope"] == "slots"
                assert {"read", "check", "commit"} <= set(task["control"]["allowed_actions"])
                assert task["commands"]["read"].endswith("--agent-workspace handoff")
                assert all("bibliographic-candidates" not in item["path"] for item in task["inputs"])
                # Explicit widening exposes API candidates, while Agent keeps direct evidence.
                state["agent_workspace"]["repair_scope"] = "all"
                with patch.object(module, "REPO", root):
                    wide = module.read_agent_workspace(state)
                assert not wide["protocol"]["bibliography"]["locked"]
                assert any("bibliographic-candidates" in item["path"] for item in wide["inputs"]) == (backend == "api")


def test_agent_reading_batches_roundtrip_source_coordinates():
    import shlex
    import subprocess
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        paper = root / "paper.md"
        paper.write_text("# Title\r\nalpha\fform\vvertical\n## End\nConclusion.\n")
        with patch.object(module, "REPO", root), patch.object(module, "AGENT_READING_BATCH_MAX_CHARS", 65):
            contract = module._agent_reading_contract(paper)
        seen = []
        for batch in contract["primary"]["batches"]:
            args = shlex.split(batch["command"])
            args[1] = str(Path(__file__).with_name("read_paper.py"))
            output = subprocess.run(args, cwd=root, check=True, text=True, capture_output=True).stdout
            for line in output.splitlines():
                match = __import__("re").fullmatch(r"<paper.md#L(\d+)> (.*)", line)
                assert match
                n = int(match.group(1));seen.append(n)
                assert module.sl.read_locator_text(paper, f"L{n}") == match.group(2)
        assert seen == list(range(1, len(paper.read_text().splitlines()) + 1))


def test_api_workspace_handoff_actions_survive_single_batch_and_inbox():
    import io
    import contextlib
    import ingest_inbox
    state = {
        "transaction_id": "api-actions", "status": "agent_required", "source": "inbox/paper.pdf",
        "execution_backend": "api", "errors": ["slots invalid"],
        "next_action": "repair_api_workspace_then_resume",
        "agent_workspace": {"protocol_version": module.AGENT_WORKSPACE_PROTOCOL,
                            "execution_backend": "api"},
    }
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        module.print_result(state)
    single = json.loads(output.getvalue())
    batch = module._batch_item_payload(state)
    items = [single, batch, ingest_inbox._result_entry("inbox/paper.pdf", "paper", single),
             *ingest_inbox._map_paper_batch_results({"items": [batch]})]
    assert len(items) == 4
    for item in items:
        assert item["next_action"].endswith("--agent-workspace api-actions")
        assert item["next_actions"]["read"] == item["next_action"]
        assert item["next_actions"]["commit"].endswith("--agent-commit api-actions")
        assert item["execution_backend"] == "api"

if __name__ == "__main__":
    raise SystemExit(main())
