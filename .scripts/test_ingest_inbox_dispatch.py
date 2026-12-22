#!/usr/bin/env python3
"""ingest_inbox.py Agent/API 分发边界回归测试。"""
import builtins
import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("ingest_inbox.py")
spec = importlib.util.spec_from_file_location("ingest_inbox", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def test_agent_output_view_preserves_handoffs_and_compatibility():
    item = {"file": "paper.pdf", "status": "prepared", "transaction_id": "txn",
            "agent_task": {"schema": "agent-task-v1", "inputs": [{"path": "raw.md"}],
                           "commands": {"check": "managed check txn"}}}
    payload = {"schema": "ingest-result-v1", "status": "prepared", "committed": False,
               "items": [item], "files": [dict(item)], "report_path": "report.json",
               "maintenance": {"status": "deferred", "reason": "pending_inbox_files"}}
    assert module._output_view(payload, "compat") == payload
    projected = module._output_view(payload, "agent")
    assert "files" not in projected and "files" in payload
    assert projected == {k: v for k, v in payload.items() if k != "files"}
    distinct = {**payload, "files": [{**item, "extra_diagnostic": "retain"}]}
    assert module._output_view(distinct, "agent") == distinct
    for value in [{"status": "validation_error", "errors": ["bad input"]},
                  {"schema": "other", "items": [], "files": []},
                  {"schema": "ingest-result-v1", "files": []}]:
        assert module._output_view(value, "agent") == value
    for selected in ([], ["--output-view", "agent"]):
        stdout = io.StringIO()
        with patch.object(sys, "argv", ["ingest_inbox.py", "--reconcile-maintenance-report",
                                        "cross-domain/ingest-reports/test.json", *selected]), \
                patch.object(module, "reconcile_maintenance_report", return_value=payload), \
                contextlib.redirect_stdout(stdout):
            module.main()
        result = json.loads(stdout.getvalue())
        assert result == (projected if selected else payload)


def test_result_refs_can_describe_transactions_outside_inbox_state():
    state = {"status": "failed", "transaction_id": "external-plan"}
    default = module.inbox_state.output_payload(state, {})
    assert default["state_ref"] == "temp/inbox-state/external-plan.json"
    explicit = module.inbox_state.output_payload(
        {**state, "state_ref": None, "runtime_status_ref": None},
        {"artifacts": {"plan": "temp/other/plan.json"}, "next_actions": {"resume": "managed apply"}},
    )
    assert "state_ref" not in explicit and "runtime_status_ref" not in explicit
    assert explicit["transaction_id"] == "external-plan"
    assert explicit["artifact_refs"]["plan"] == "temp/other/plan.json"
    assert explicit["next_actions"]["resume"] == "managed apply"
    override = module.inbox_state.output_payload(state, {"state_ref": "temp/other/state.json", "runtime_status_ref": None})
    assert override["state_ref"] == "temp/other/state.json" and "runtime_status_ref" not in override


def test_extract_last_json_ignores_domain_status():
    content = (
        '{"hub_scope_route":{"candidates":[{"status":"active"}]}}\n'
        '{"status":"completed","paper_id":"p1","quality_status":"complete"}\n'
        'progress log'
    )
    parsed = module._extract_last_json(content)
    assert parsed["status"] == "completed"
    assert parsed["paper_id"] == "p1"


def test_result_entry_preserves_top_level_agent_task():
    task = module.agent_task.make_task(
        kind="ingest_paper", transaction_id="task-forwarding",
        inputs=[{"name": "paper", "path": "temp/paper.md"}],
        outputs=[{"name": "workspace", "path": "temp/workspace.txt"}],
        protocol={"name": "paper-agent-workspace-v1"},
        commands={"check": "python3 .scripts/wg.py task check task-forwarding"},
    )
    entry = module._result_entry("paper.pdf", "paper", task)
    assert entry["status"] == "prepared"
    assert entry["agent_task"] == task
    nested = module._result_entry("paper.pdf", "paper", {
        "status": "prepared", "transaction_id": "task-forwarding", "agent_task": task,
    })
    assert nested["agent_task"] == task
    report = {"files": [entry], "total": 1, "backend": "agent", "maintenance": {},
              **module._report_counts([entry])}
    compact = module._compact_summary(report, module.REPO / "cross-domain/ingest-reports/test-task.json")
    assert compact["files"][0]["agent_task"] == task
    assert compact["items"][0]["agent_task"] == task


def test_managed_external_file_staging_and_inbox_boundary():
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "attachment.txt"
        source.write_text("managed intake", encoding="utf-8")
        target = None
        receipt_paths = []
        try:
            target, receipt = module.stage_external_file(
                str(source), "test-managed-intake-20260911.txt"
            )
            receipt_paths.append(module.REPO / receipt["receipt_path"])
            assert target.parent.resolve() == module.INBOX.resolve()
            assert target.read_text(encoding="utf-8") == "managed intake"
            assert receipt["schema"] == "inbox-intake-v1"
            assert receipt["binary_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
            reused_target, reused = module.stage_external_file(
                str(source), "test-managed-intake-20260911.txt"
            )
            receipt_paths.append(module.REPO / reused["receipt_path"])
            assert reused_target == target
            assert reused["action"] == "reused_exact"
            assert receipt_paths[0] != receipt_paths[1]
            assert module._resolve_inbox_file(str(target.relative_to(module.REPO))) == target
            try:
                module._resolve_inbox_file(str(source))
                raise AssertionError("仓库外文件不应被 --file 接受")
            except ValueError as exc:
                assert "--import-file" in str(exc)
        finally:
            if target and target.exists():
                target.unlink()
            for receipt_path in receipt_paths:
                if receipt_path.exists():
                    receipt_path.unlink()


def test_managed_external_file_rejects_symlink_target():
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "source.txt"
        source.write_text("source", encoding="utf-8")
        link = module.INBOX / "test-managed-intake-symlink-20260911.txt"
        try:
            link.symlink_to(source)
            try:
                module.stage_external_file(str(source), link.name)
                raise AssertionError("受管暂存不得复用指向 inbox 外的符号链接")
            except ValueError as exc:
                assert "符号链接" in str(exc)
        finally:
            if link.is_symlink():
                link.unlink()


def test_document_dispatch_marks_inbox_entrypoint():
    command = module.dispatch_command("document", "inbox/a.md", "admin")
    assert command[-2:] == ["--entrypoint", "inbox"]
    tool, args = module.dsi_tool("document", "inbox/a.md", "admin")
    assert tool == "ingest_document_file"
    assert args["entrypoint"] == "inbox"


def test_agent_resume_uses_same_document_transaction():
    txn = "20260911-120000-测试图片"
    completed = types.SimpleNamespace(
        stdout=json.dumps({"status": "prepared", "transaction_id": txn,
                           "semantic_backend": "agent", "ocr_backend": None}),
        stderr="", returncode=0,
    )
    with patch.object(module.inbox_state, "load", return_value={
            "pipeline_script": "ingest_document.py", "semantic_backend": "agent"}), \
            patch.object(module.subprocess, "run", return_value=completed) as run:
        result = module.resume_transaction(txn, "agent")
    command = run.call_args.args[0]
    assert command[-2:] == ["--resume", txn]
    assert result["entrypoint"] == "inbox"
    assert result["semantic_backend"] == "agent"


def test_resume_ocr_parameters_only_apply_to_image_document_transaction():
    txn = "20260911-120000-notes"
    with patch.object(module.inbox_state, "load", return_value={
            "pipeline_script": "ingest_document.py",
            "semantic_backend": "agent",
            "source": "inbox/notes.md",
    }):
        try:
            module.resume_transaction(txn, "agent", allow_remote_ocr=True)
            raise AssertionError("非图片事务不应接受 OCR 参数")
        except ValueError as exc:
            assert "图片文档事务" in str(exc)


def test_extract_last_json_preserves_top_level_batch_envelope():
    payload = {
        "status": "partial",
        "phase": "paper_batch",
        "items": [{"file": "review.pdf", "status": "bibliographic_review_required"}],
    }
    parsed = module._extract_last_json("progress\n" + json.dumps(payload) + "\ndone")
    assert parsed == payload
    assert len(parsed["items"]) == 1


def test_scan_inbox_includes_only_nonempty_facts_pending():
    old_inbox = module.INBOX
    try:
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory) / "inbox"
            inbox.mkdir()
            facts = inbox / "facts-pending.md"
            facts.write_text("# Pending facts\n", encoding="utf-8")
            module.INBOX = inbox
            assert module.scan_inbox() == []

            facts.write_text(
                "# Pending facts\n\n- [2026-09-05] Alice advises Bob.\n",
                encoding="utf-8",
            )
            assert module.scan_inbox() == [facts]
    finally:
        module.INBOX = old_inbox


def test_facts_pending_run_returns_agent_task_without_raw_write():
    originals = (module.REPO, module.INBOX, module.sf.ensure_index, sys.argv)
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            inbox = root / "inbox"
            inbox.mkdir()
            facts = inbox / "facts-pending.md"
            original_text = (
                "# Pending facts\n\n"
                "- [2026-09-05] **Alice advises Bob.** {: #fact-alice-bob-20260905}\n"
                "- [2026-09-05] **Bob belongs to Lab C.** {: #fact-bob-lab-c-20260905}\n"
            )
            facts.write_text(original_text, encoding="utf-8")
            (inbox / "empty").mkdir()
            module.REPO = root
            module.INBOX = inbox
            module.sf.ensure_index = lambda: None
            sys.argv = ["ingest_inbox.py", "--run"]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()

            payload = json.loads(stdout.getvalue().splitlines()[-1])
            assert payload["status"] == "prepared"
            assert payload["awaiting_agent"] == 1
            assert payload["failed"] == 0
            assert payload["files"][0]["status"] == "prepared"
            assert payload["files"][0]["fact_entries"] == 2
            assert payload["files"][0]["next_action"] == \
                "complete_agent_task"
            assert payload["files"][0]["transaction_id"].startswith("user-assertions-")
            assert payload["files"][0]["write_to"].endswith("proposal.json")
            assert payload["files"][0]["agent_task"]["schema"] == "agent-task-v1"
            assert facts.read_text(encoding="utf-8") == original_text
            assert (inbox / "empty").is_dir()
            assert not (root / "cross-domain" / "raw").exists()
    finally:
        module.REPO, module.INBOX, module.sf.ensure_index, sys.argv = originals


def test_agent_run_directly_dispatches_without_importing_dsh(fail_publication=False):
    originals = (
        module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
        module.agent_task.ingest_backend, module.dispatch_command, module.subprocess.run,
        module.run_post_ingest_maintenance, sys.argv, builtins.__import__, module._write_json_atomic,
    )
    dispatched = []
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inbox = root / "inbox"
            inbox.mkdir()
            source = inbox / "notice.md"
            source.write_text("Routine administrative notice.\n", encoding="utf-8")
            nested = inbox / "archive" / source.name
            nested.parent.mkdir()
            nested.write_text("A separate notice.")
            (inbox / "stale").mkdir()
            (inbox / "stale" / ".DS_Store").write_bytes(b"Finder")
            module.REPO = root
            module.INBOX = inbox
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.agent_task.ingest_backend = lambda: "agent"

            def fake_dispatch(file_type, rel_path, subproject, **kwargs):
                dispatched.append((file_type, rel_path, subproject, kwargs))
                return ["deterministic-ingest", rel_path]

            module.dispatch_command = fake_dispatch
            module.subprocess.run = lambda command, **_kwargs: types.SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"status": "completed", "admin_id": "notice"}),
                stderr="",
            )
            module.run_post_ingest_maintenance = lambda *_args: {"status": "no_action"}
            if fail_publication:
                def fail_report_write(path, value):
                    raise OSError("simulated report persistence failure")
                module._write_json_atomic = fail_report_write

            original_import = builtins.__import__

            def reject_dsh_import(name, *args, **kwargs):
                if name == "dsh.agent_loop":
                    raise AssertionError("Agent inbox must not import DSH")
                return original_import(name, *args, **kwargs)

            builtins.__import__ = reject_dsh_import
            sys.argv = ["ingest_inbox.py", "--run", "--subproject", "admin"]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()

            payload = json.loads(stdout.getvalue().splitlines()[-1])
            assert not (inbox / "stale").exists() and nested.exists()
            assert payload["removed_directories"] == ["inbox/stale"]
            assert payload["removed_metadata"] == ["inbox/stale/.DS_Store"]
            if fail_publication:
                assert payload["file_status"] == "completed"
                assert payload["failed"] == 0
                assert payload["maintenance"]["status"] == "error"
                assert payload["maintenance"]["publication"]["report_persisted"] is False
                return
            report = json.loads((root / payload["report_path"]).read_text(encoding="utf-8"))
            assert payload["status"] == "completed"
            assert report["backend"] == "agent"
            assert report["dsh_log"] == ""
            assert {call[1] for call in dispatched} == {"inbox/notice.md", "inbox/archive/notice.md"}
            for file_type, _, domain, options in dispatched:
                assert (file_type, domain, options) == (
                    "document", "admin", {"document_type": None, "source_kind": "ordinary"})
            assert {row["file"] for row in report["files"]} == {"notice.md", "archive/notice.md"}
            for row in report["tool_outputs"]:
                assert row["command"] == ["deterministic-ingest", "inbox/" + row["file"]]
    finally:
        (
            module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
            module.agent_task.ingest_backend, module.dispatch_command, module.subprocess.run,
            module.run_post_ingest_maintenance, sys.argv, builtins.__import__, module._write_json_atomic,
        ) = originals


def test_api_run_uses_dsh_loop_without_direct_dispatch():
    originals = (
        module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
        module.agent_task.ingest_backend, module.dispatch_command, module.subprocess.run,
        module.run_post_ingest_maintenance, sys.argv,
    )
    old_agent_loop = sys.modules.get("dsh.agent_loop")
    calls = []

    class FakeSessionLog:
        session_id = "api-session"

        @staticmethod
        def append(event, payload):
            calls.append(("audit", event, payload))

        @staticmethod
        def to_jsonl():
            return ""

    class FakeLoop:
        def __init__(self, mode):
            calls.append(("init", mode))
            self.session_log = FakeSessionLog()
            self.last_structured = None

        def execute(self, tool_name, tool_args):
            calls.append(("execute", tool_name, tool_args))
            self.last_structured = {"status": "completed", "admin_id": "notice"}
            return json.dumps(self.last_structured)

    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inbox = root / "inbox"
            inbox.mkdir()
            (inbox / "notice.md").write_text(
                "院务会会议纪要\n", encoding="utf-8"
            )
            (inbox / ".DS_Store").write_bytes(b"Finder")
            (inbox / "课程教学大纲.md").write_text("量子力学")
            module.REPO = root
            module.INBOX = inbox
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.agent_task.ingest_backend = lambda: "api"
            module.dispatch_command = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("API inbox must not use direct dispatch")
            )
            module.subprocess.run = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("API inbox must not invoke ingest subprocess directly")
            )
            module.run_post_ingest_maintenance = lambda *_args: {"status": "no_action"}
            fake_module = types.ModuleType("dsh.agent_loop")
            fake_module.IngestAgentLoop = FakeLoop
            sys.modules["dsh.agent_loop"] = fake_module
            sys.argv = ["ingest_inbox.py", "--run"]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()

            payload = json.loads(stdout.getvalue().splitlines()[-1])
            report = json.loads((root / payload["report_path"]).read_text(encoding="utf-8"))
            assert payload["status"] == "completed"
            assert report["backend"] == "api"
            assert report["removed_metadata"] == payload["removed_metadata"] == ["inbox/.DS_Store"]
            assert not (inbox / ".DS_Store").exists()
            assert report["dsh_log"].startswith("temp/inbox-dsh/")
            assert ("init", "api") in calls
            assert {c[2]["file"]: c[2]["subproject"] for c in calls if c[0] == "execute"} == {
                "inbox/notice.md": "admin", "inbox/课程教学大纲.md": "teaching"}
            assert report["inbox_remaining"] == payload["inbox_remaining"]
            assert payload["inbox_remaining"]["by_reason"] == {"still_present": 2}
            assert (
                "execute", "ingest_document_file",
                {
                    "file": "inbox/notice.md",
                    "subproject": "admin",
                    "entrypoint": "inbox",
                },
            ) in calls
    finally:
        (
            module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
            module.agent_task.ingest_backend, module.dispatch_command, module.subprocess.run,
            module.run_post_ingest_maintenance, sys.argv,
        ) = originals
        if old_agent_loop is None:
            sys.modules.pop("dsh.agent_loop", None)
        else:
            sys.modules["dsh.agent_loop"] = old_agent_loop


def test_api_run_resumes_unique_same_source_transaction():
    originals = (
        module.REPO, module.INBOX, module.inbox_state.REPO,
        module.sf.ensure_index, module.sf.lookup_exact,
        module.agent_task.ingest_backend, module.subprocess.run,
        module.run_post_ingest_maintenance, sys.argv,
    )
    old_agent_loop = sys.modules.get("dsh.agent_loop")
    calls = []

    class FakeSessionLog:
        session_id = "resume-session"

        @staticmethod
        def append(*_args):
            return None

        @staticmethod
        def to_jsonl():
            return ""

    class FakeLoop:
        def __init__(self, mode):
            self.session_log = FakeSessionLog()
            self.last_structured = None

        def execute(self, tool_name, tool_args):
            calls.append((tool_name, tool_args))
            self.last_structured = {
                "status": "completed", "transaction_id": "existing-txn",
                "admin_id": "notice",
            }
            return json.dumps(self.last_structured)

    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inbox = root / "inbox"
            inbox.mkdir()
            source = inbox / "notice.md"
            source.write_text("Routine administrative notice.\n", encoding="utf-8")
            module.REPO = root
            module.INBOX = inbox
            module.inbox_state.REPO = root
            module.inbox_state.save("existing-txn", {
                "status": "extract", "source": "inbox/notice.md",
                "pipeline_script": "ingest_document.py", "semantic_backend": "api",
                "errors": [],
            })
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.agent_task.ingest_backend = lambda: "api"
            module.subprocess.run = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("same-source API resume must use the DSH resume tool")
            )
            module.run_post_ingest_maintenance = lambda *_args: {"status": "no_action"}
            fake_module = types.ModuleType("dsh.agent_loop")
            fake_module.IngestAgentLoop = FakeLoop
            sys.modules["dsh.agent_loop"] = fake_module
            sys.argv = ["ingest_inbox.py", "--run", "--subproject", "admin"]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()
            payload = json.loads(stdout.getvalue().splitlines()[-1])
            report = json.loads((root / payload["report_path"]).read_text(encoding="utf-8"))
            assert calls == [("ingest_document_resume", {"txn": "existing-txn"})]
            assert report["files"][0]["resumed_transaction"] == "existing-txn"
    finally:
        (
            module.REPO, module.INBOX, module.inbox_state.REPO,
            module.sf.ensure_index, module.sf.lookup_exact,
            module.agent_task.ingest_backend, module.subprocess.run,
            module.run_post_ingest_maintenance, sys.argv,
        ) = originals
        if old_agent_loop is None:
            sys.modules.pop("dsh.agent_loop", None)
        else:
            sys.modules["dsh.agent_loop"] = old_agent_loop


def test_agent_low_confidence_classification_is_one_batch_task():
    originals = (
        module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
        module.agent_task.ingest_backend, module.review_low_confidence_classification,
        module.subprocess.run, sys.argv, builtins.__import__,
    )
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inbox = root / "inbox"
            inbox.mkdir()
            (inbox / "agenda.txt").write_text("会议安排\n", encoding="utf-8")
            (inbox / "attendees.txt").write_text("参会名单\n", encoding="utf-8")
            module.REPO = root
            module.INBOX = inbox
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.agent_task.ingest_backend = lambda: "agent"
            module.review_low_confidence_classification = lambda *_args: (
                (_ for _ in ()).throw(AssertionError("Agent classification must not call API"))
            )
            module.subprocess.run = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("Classification handoff must precede dispatch")
            )
            original_import = builtins.__import__

            def reject_dsh_import(name, *args, **kwargs):
                if name == "dsh.agent_loop":
                    raise AssertionError("Agent classification must not import DSH")
                return original_import(name, *args, **kwargs)

            builtins.__import__ = reject_dsh_import
            sys.argv = ["ingest_inbox.py", "--run", "--subproject-for", "inbox/agenda.txt", "admin"]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()

            payload = json.loads(stdout.getvalue())
            task = payload["agent_task"]
            assert payload["status"] == "prepared"
            assert payload["total"] == 2
            assert task["schema"] == "agent-task-v1"
            assert task["kind"] == "inbox_classification"
            assert len(task["inputs"]) == 1
            input_payload = json.loads(
                (root / task["inputs"][0]["path"]).read_text(encoding="utf-8")
            )
            assert [item["file"] for item in input_payload["items"]] == [
                "inbox/agenda.txt", "inbox/attendees.txt",
            ]
            assert len(task["outputs"]) == 1
            assert "--classification-file" in task["commands"]["resume"]
            assert "--subproject-for inbox/agenda.txt admin" in task["commands"]["resume"]
            assert "--subproject academic" not in task["commands"]["resume"]
            template = task["protocol"]["template"]
            assert [item["file"] for item in template["decisions"]] == [
                "inbox/agenda.txt", "inbox/attendees.txt",
            ]
            assert all(
                item["doc_type"] == "ambiguous"
                and item["confidence"] == "low"
                and module.classification_review_schema(item)
                for item in template["decisions"]
            )
    finally:
        (
            module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
            module.agent_task.ingest_backend, module.review_low_confidence_classification,
            module.subprocess.run, sys.argv, builtins.__import__,
        ) = originals


def test_exact_duplicate_cleanup_reverifies_and_writes_receipt():
    old_repo, old_trash = module.REPO, module.trash_util.trash_path
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "inbox" / "dir" / "sub" / "duplicate.pdf"
            raw = root / "academic" / "raw" / "references" / "paper" / "paper.pdf"
            source.parent.mkdir(parents=True)
            raw.parent.mkdir(parents=True)
            content = b"identical-pdf"
            source.write_bytes(content)
            (source.parent / ".DS_Store").write_bytes(b"Finder")
            raw.write_bytes(content)
            expected_hash = hashlib.sha256(content).hexdigest()
            trashed = root / "recoverable-trash" / source.name
            module.REPO = root

            def fake_trash(path):
                trashed.parent.mkdir(parents=True)
                Path(path).replace(trashed)

            module.trash_util.trash_path = fake_trash
            cleanup = module.cleanup_exact_duplicate(source, {
                "raw_path": "academic/raw/references/paper/paper.pdf",
                "binary_sha256": expected_hash,
            })
            receipt = json.loads(
                (root / cleanup["receipt_path"]).read_text(encoding="utf-8")
            )
            assert not source.parent.parent.exists() and (root / "inbox").is_dir()
            assert receipt["removed_directories"] == ["inbox/dir/sub", "inbox/dir"]
            assert trashed.read_bytes() == content
            assert raw.read_bytes() == content
            assert receipt["status"] == "trashed"
            assert receipt["binary_sha256"] == expected_hash
    finally:
        module.REPO, module.trash_util.trash_path = old_repo, old_trash


def test_exact_duplicate_cleanup_refuses_sha_mismatch():
    old_repo, old_trash = module.REPO, module.trash_util.trash_path
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "inbox" / "duplicate.pdf"
            raw = root / "academic" / "raw" / "references" / "paper" / "paper.pdf"
            source.parent.mkdir(parents=True)
            raw.parent.mkdir(parents=True)
            source.write_bytes(b"inbox-version")
            raw.write_bytes(b"raw-version")
            expected_hash = hashlib.sha256(b"inbox-version").hexdigest()
            module.REPO = root
            module.trash_util.trash_path = lambda _path: (_ for _ in ()).throw(
                AssertionError("SHA mismatch must not invoke Trash")
            )
            try:
                module.cleanup_exact_duplicate(source, {
                    "raw_path": "academic/raw/references/paper/paper.pdf",
                    "binary_sha256": expected_hash,
                })
                raise AssertionError("SHA mismatch must fail duplicate cleanup")
            except ValueError as exc:
                assert "SHA-256" in str(exc)
            assert source.read_bytes() == b"inbox-version"
            assert raw.read_bytes() == b"raw-version"
            assert not (root / "temp" / "inbox-duplicate-receipts").exists()
    finally:
        module.REPO, module.trash_util.trash_path = old_repo, old_trash


def test_report_counts_separate_duplicates_agent_waits_and_failures():
    counts = module._report_counts([
        {"ok": True, "status": "completed"},
        {"ok": True, "status": "duplicate_found"},
        {"ok": False, "status": "agent_required"},
        {"ok": False, "status": "failed"},
        {"ok": False, "skipped": True, "status": "classification_required"},
    ])
    assert counts == {
        "completed": 1,
        "duplicates": 1,
        "awaiting_agent": 1,
        "pending": 1,
        "degraded": 0,
        "failed": 1,
        "skipped": 1,
    }


def test_duplicate_only_report_has_duplicate_terminal_status():
    report = {
        "total": 1,
        **module._report_counts([{"ok": True, "status": "duplicate_found"}]),
        "files": [{"file": "duplicate.pdf", "ok": True, "status": "duplicate_found"}],
    }
    report_path = module.REPO / "cross-domain" / "ingest-reports" / "duplicate.json"
    compact = module._compact_summary(report, report_path)
    assert compact["status"] == "duplicate_found"
    assert compact["duplicates"] == 1
    assert compact["failed"] == 0
    assert compact["terminal"] is True
    assert compact["committed"] is False
    assert compact["counts"]["committed"] == 0


def test_dsi_tool_routes_file_types():
    assert module.dsi_tool("paper", "inbox/a.pdf", "academic") == \
        ("ingest_paper_pdf", {"pdf": "inbox/a.pdf"})
    assert module.dsi_tool("meeting", "inbox/a.txt", "academic") == \
        ("ingest_meeting_txt", {"file": "inbox/a.txt", "subproject": "academic"})
    assert module.dsi_tool("document", "inbox/a.md", "academic", "editorial") == \
        ("ingest_document_file", {"file": "inbox/a.md", "subproject": "academic",
                                  "entrypoint": "inbox", "document_type": "editorial"})
    assert module.dsi_tool("document", "inbox/a.md", "teaching") == \
        ("ingest_document_file", {"file": "inbox/a.md", "subproject": "teaching",
                                  "entrypoint": "inbox"})
    assert module.dsi_tool(
        "document", "inbox/部署会速记.docx", "admin", source_kind="meeting") == (
            "ingest_document_file",
            {"file": "inbox/部署会速记.docx", "subproject": "admin",
             "entrypoint": "inbox", "source_kind": "meeting"},
        )


def test_academic_document_classification_gate():
    assert module.classify_academic_document(Path("inbox/CCCF专题导言初排版-张鹏.pdf")) == "editorial"
    assert module.classify_academic_document(
        Path("inbox/第三届量子智能计算研讨会信息整理.md")) == "conference-summary"
    assert module.classify_academic_document(Path("inbox/量子计算背景资料.docx")) is None
    try:
        module.dsi_tool("document", "inbox/a.md", "academic")
        raise AssertionError("academic 文档缺少类型时应阻断")
    except ValueError as exc:
        assert "classification_required" in str(exc)
    command = module.dispatch_command(
        "document", "inbox/a.md", "academic", "academic-reference")
    assert command[-6:] == ["--subproject", "academic", "--entrypoint", "inbox",
                            "--document-type", "academic-reference"]
    command = module.dispatch_command(
        "document", "inbox/研讨会信息整理.md", "academic", "conference-summary")
    assert command[-6:] == ["--subproject", "academic", "--entrypoint", "inbox",
                            "--document-type", "conference-summary"]


def test_academic_conference_classification_uses_first_h1():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "材料.md"
        path.write_text(
            "# 第二届量子物理与智能计算交叉研讨会资料汇总\n\n正文。\n",
            encoding="utf-8",
        )
        assert module.classify_academic_document(path) == "conference-summary"


def test_explicit_document_type_forces_complete_agent_dispatch():
    originals = (
        module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
        module.agent_task.ingest_backend, module.classify_file_details,
        module.dispatch_command, module.subprocess.run,
        module.run_post_ingest_maintenance, sys.argv,
    )
    dispatched = []
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            inbox = root / "inbox"
            inbox.mkdir()
            source = inbox / "ambiguous.pdf"
            source.write_bytes(b"not-a-real-pdf")
            module.REPO = root
            module.INBOX = inbox
            module.sf.ensure_index = lambda: None
            module.sf.lookup_exact = lambda _path: None
            module.agent_task.ingest_backend = lambda: "agent"
            module.classify_file_details = lambda _path: {
                "file_type": "paper", "score": 4, "threshold": 3,
                "confidence": "high", "needs_api_review": False,
                "source_kind": "ordinary", "markers": ["abstract"],
            }

            def fake_dispatch(file_type, rel_path, subproject, **kwargs):
                dispatched.append((file_type, rel_path, subproject, kwargs))
                return ["deterministic-ingest", rel_path]

            module.dispatch_command = fake_dispatch
            module.subprocess.run = lambda command, **_kwargs: types.SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"status": "completed", "admin_id": "summary"}),
                stderr="",
            )
            module.run_post_ingest_maintenance = lambda *_args: {"status": "no_action"}
            sys.argv = [
                "ingest_inbox.py", "--run", "--file", "inbox/ambiguous.pdf",
                "--subproject", "academic", "--document-type", "conference-summary",
            ]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                module.main()

            payload = json.loads(stdout.getvalue().splitlines()[-1])
            report = json.loads((root / payload["report_path"]).read_text(encoding="utf-8"))
            assert payload["status"] == "completed"
            assert dispatched == [(
                "document", "inbox/ambiguous.pdf", "academic",
                {"document_type": "conference-summary", "source_kind": "ordinary"},
            )]
            decision = report["classification_decisions"]["inbox/ambiguous.pdf"]
            assert decision["program_file_type"] == "paper"
            assert decision["file_type"] == "document"
            assert decision["document_type"] == "conference-summary"
            assert decision["document_type_source"] == "explicit"
            sys.argv = ["ingest_inbox.py", "--run", "--file", "inbox/ambiguous.pdf",
                        "--subproject", "admin", "--as-document"]
            with contextlib.redirect_stdout(io.StringIO()):
                module.main()
            assert dispatched[-1] == ("document", "inbox/ambiguous.pdf", "admin",
                                      {"document_type": None, "source_kind": "ordinary"})
            (inbox / "research.pdf").write_bytes(b"paper fixture")
            sys.argv = ["ingest_inbox.py", "--subproject", "admin", "--as-document", "inbox/ambiguous.pdf"]
            preview = io.StringIO()
            with contextlib.redirect_stdout(preview):
                module.main()
            lines = preview.getvalue().splitlines()
            assert any("ambiguous.pdf" in line and "ingest_document.py" in line for line in lines)
            assert any("research.pdf" in line and "ingest_paper.py" in line for line in lines)
    finally:
        (
            module.REPO, module.INBOX, module.sf.ensure_index, module.sf.lookup_exact,
            module.agent_task.ingest_backend, module.classify_file_details,
            module.dispatch_command, module.subprocess.run,
            module.run_post_ingest_maintenance, sys.argv,
        ) = originals


def test_abbreviation_todo_binds_field_and_filters_page_identity():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        page = "academic/wiki/conferences/20210924-QCAI-2021-summary"
        state = {
            "transaction_id": "txn",
            "wiki_path": page,
            "graph_report": {"descriptive_warnings": [
                {
                    "subject": page, "predicate": "涉及", "object": "量子算法",
                    "issue": "bare_abbreviation", "field": "subject", "value": page,
                },
                {
                    "subject": "QCAI", "predicate": "涉及", "object": "量子算法",
                    "issue": "bare_abbreviation", "field": "subject", "value": "QCAI",
                    "locator": "wiki.md#Navigation",
                },
                {
                    "subject": "研究团队", "predicate": "涉及", "object": "QCAI",
                    "issue": "bare_abbreviation", "field": "object", "value": "QCAI",
                    "locator": "wiki.md#Navigation",
                },
                {
                    "subject": "研究团队", "predicate": "涉及", "object": "QCAI",
                    "issue": "bare_abbreviation", "field": "object", "value": "QCAI",
                    "locator": "wiki.md#Navigation",
                },
            ]},
        }
        module.ic._record_abbreviation_warnings(state, root)
        todo = root / "cross-domain" / "abbreviation-todo.jsonl"
        entries, errors = module.ic._read_abbreviation_todo(todo)
        assert errors == []
        assert len(entries) == 2
        assert {(entry["field"], module.ic._abbreviation_occurrence_target(entry))
                for entry in entries} == {("subject", "QCAI"), ("object", "QCAI")}
        assert all(entry["subject"] != page for entry in entries)

        spec = importlib.util.spec_from_file_location(
            "resolve_abbreviations_field_test",
            Path(__file__).parent / "resolve_abbreviations.py",
        )
        resolver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resolver)
        resolver_entries, resolver_errors = resolver._read_todo(todo)
        assert resolver_errors == []
        occurrences = [resolver._todo_occurrence(entry) for entry in resolver_entries]
        assert {(item["field"], item["path"]) for item in occurrences} == {
            ("subject", "QCAI"), ("object", "QCAI"),
        }


def test_uncertain_scores_request_api_review_without_changing_program_type():
    original_read = module.inbox_plan.read_pdf_text
    original_metadata = module.inbox_plan._is_academic_by_metadata
    module.inbox_plan._is_academic_by_metadata = lambda _path: False
    try:
        module.inbox_plan.read_pdf_text = lambda *_args, **_kwargs: "Abstract\n" + ("正文 " * 100)
        decision = module.classify_file_details(Path("inbox/uncertain.pdf"))
        assert decision["file_type"] == "document"
        assert decision["score"] == 1
        assert decision["confidence"] == "low"
        assert decision["source_kind"] == "ordinary"
        assert decision["needs_api_review"]

        module.inbox_plan.read_pdf_text = lambda *_args, **_kwargs: "Abstract\nReferences\n" + ("正文 " * 100)
        decision = module.classify_file_details(Path("inbox/borderline.pdf"))
        assert decision["file_type"] == "document"
        assert decision["score"] == 2
        assert decision["needs_api_review"]

        module.inbox_plan.read_pdf_text = lambda *_args, **_kwargs: "Abstract\nReferences\nIntroduction\n" + ("正文 " * 100)
        decision = module.classify_file_details(Path("inbox/borderline.pdf"))
        assert decision["file_type"] == "paper"
        assert decision["score"] == 3
        assert decision["needs_api_review"]

        module.inbox_plan.read_pdf_text = lambda *_args, **_kwargs: "普通文档\n" + ("正文 " * 100)
        decision = module.classify_file_details(Path("inbox/document.pdf"))
        assert decision["score"] == 0
        assert decision["confidence"] == "high"
        assert not decision["needs_api_review"]

        module.inbox_plan.read_pdf_text = lambda *_args, **_kwargs: (
            "Abstract\nReferences\nIntroduction\nKeywords\n" + ("正文 " * 100)
        )
        decision = module.classify_file_details(Path("inbox/paper.pdf"))
        assert decision["score"] == 4
        assert decision["confidence"] == "high"
        assert not decision["needs_api_review"]
    finally:
        module.inbox_plan.read_pdf_text = original_read
        module.inbox_plan._is_academic_by_metadata = original_metadata

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "notes.txt"
        path.write_text("会议安排", encoding="utf-8")
        decision = module.classify_file_details(path)
        assert decision["file_type"] == "document"
        assert decision["score"] == 1
        assert decision["needs_api_review"]


def test_docx_meeting_transcript_keeps_document_extractor_and_explicit_source_kind():
    original_preview = module.read_document_preview
    module.read_document_preview = lambda _path: "方复全校长讲话\n部署新学期工作。"
    try:
        decision = module.classify_file_details(Path("inbox/新学期工作部署会 速记.docx"))
    finally:
        module.read_document_preview = original_preview
    assert decision["file_type"] == "document"
    assert decision["source_kind"] == "meeting"
    assert decision["confidence"] == "high"
    assert {"filename_meeting", "filename_transcript"} <= set(decision["markers"])
    command = module.dispatch_command(
        "document", "inbox/新学期工作部署会 速记.docx", "admin",
        source_kind=decision["source_kind"],
    )
    assert command[-2:] == ["--source-kind", "meeting"]


def test_api_classification_review_resolves_uncertain_program_decision():
    decision = {
        "file_type": "paper", "score": 3, "threshold": 3,
        "markers": ["abstract", "references", "introduction"],
        "review_text": "Abstract. Introduction. References.",
    }
    captured = []

    def fake_call(prompt, schema_check, **kwargs):
        captured.append((prompt, kwargs))
        parsed = {
            "doc_type": "paper", "confidence": "medium",
            "reasons": ["具有论文结构"], "evidence_quotes": ["Abstract"],
        }
        assert schema_check(parsed)
        return {"ok": True, "parsed": parsed}

    original_call = module.call_json
    original_backend = module.agent_task.ingest_backend
    module.call_json = fake_call
    module.agent_task.ingest_backend = lambda: "api"
    try:
        review = module.review_low_confidence_classification(
            Path("inbox/borderline.pdf"), decision)
    finally:
        module.call_json = original_call
        module.agent_task.ingest_backend = original_backend

    assert captured[0][1]["operation"] == "ingest_type_review"
    assert captured[0][1]["reasoning"] == "fast"
    assert module.reconcile_classification(decision, review) == ("paper", "")
    mismatch = review | {"doc_type": "document"}
    assert module.reconcile_classification(decision, mismatch) == ("document", "")
    low = review | {"confidence": "low"}
    assert module.reconcile_classification(decision, low)[0] is None
    ambiguous = review | {"doc_type": "ambiguous"}
    assert module.reconcile_classification(decision, ambiguous)[0] is None

    module.call_json = lambda *_args, **_kwargs: {
        "ok": True,
        "parsed": review | {"doc_type": "meeting"},
    }
    module.agent_task.ingest_backend = lambda: "api"
    try:
        invalid = module.review_low_confidence_classification(
            Path("inbox/borderline.pdf"), decision)
    finally:
        module.call_json = original_call
        module.agent_task.ingest_backend = original_backend
    assert invalid["status"] == "review_error"
    assert "不适用于 .pdf" in invalid["error"]


def test_agent_classification_evidence_allows_pdf_line_wrapping():
    decision = {
        "review_text": (
            "A Simple Tensor Network\nAlgorithm for Two-Dimensional Systems. "
            "We study the large-\ndistance limit."
        ),
    }
    review = {
        "doc_type": "paper",
        "evidence_quotes": [
            "A Simple Tensor Network Algorithm for Two-Dimensional Systems",
            "the large-distance limit",
        ],
    }
    module._validate_agent_classification(Path("inbox/paper.pdf"), decision, review)

    review["evidence_quotes"] = ["A Different Tensor Network Algorithm"]
    try:
        module._validate_agent_classification(Path("inbox/paper.pdf"), decision, review)
    except ValueError as exc:
        assert "evidence_quotes" in str(exc)
        assert "evidence_quotes[0]" in str(exc)
        assert "A Different Tensor Network Algorithm" in str(exc)
    else:
        raise AssertionError("Changed lexical evidence must still be rejected")


def test_plan_ingest_order_versions_last():
    from pathlib import Path
    primary = Path("inbox/contract.txt")
    version = Path("inbox/contract-盖章扫描版.txt")
    other = Path("inbox/paper.pdf")
    classified = [
        (version, "document", "inbox/contract-盖章扫描版.txt"),
        (other, "paper", "inbox/paper.pdf"),
        (primary, "document", "inbox/contract.txt"),
    ]
    ordered, notes = module._plan_ingest_order(classified)
    names = [item[0].name for item in ordered]
    assert names.index("contract.txt") < names.index("contract-盖章扫描版.txt")
    assert "paper.pdf" in names
    assert any("盖章扫描版" in note for note in notes)


def test_map_paper_batch_preserves_identity_in_every_state():
    statuses = ["graph_ready", "prepared", "agent_required", "partial", "failed",
                "completed", "duplicate_found", "finalize", "validation_error"]
    parsed = {"items": [{
        "source": f"inbox/{status}.pdf", "status": status,
        "transaction_id": f"txn-{status}", "paper_id": f"paper-{status}",
        "raw_dir": f"academic/raw/references/{status}",
        "wiki_path": f"academic/wiki/papers/{status}", "execution_backend": "api",
        "state_ref": f"temp/inbox-state/txn-{status}.json",
    } for status in statuses]}
    mapped = module._map_paper_batch_results(parsed)
    for original, result in zip(parsed["items"], mapped):
        for key in ("source", "transaction_id", "paper_id", "raw_dir", "wiki_path",
                    "execution_backend", "state_ref"):
            assert result[key] == original[key]
        assert result["ok"] == (result["status"] in {"completed", "duplicate_found"})


def test_map_paper_batch_results():
    parsed = {
        "status": "completed",
        "items": [
            {"source": "inbox/a.pdf", "status": "completed",
             "paper_id": "a-2024", "transaction_id": "t1",
             "proposition_status": "sparse: 2 propositions", "quality_status": "complete",
             "bibliographic_worker": {"api_called": False, "skip_reason": "deterministic_fast_path"},
             "relationship_worker": {"api_called": False, "skip_reason": "deterministic_fast_path"},
             "semantic_repair_worker": {"api_called": False, "skip_reason": "non_blocking_only"},
             "graph_report": {"hub_dynamics": {"membership": {"nodes": [{"candidates": [1, 2]}]}}},
             "quality_warnings": ["proposition: mock"]},
            {"source": "inbox/b.pdf", "status": "duplicate_found",
             "transaction_id": "t2"},
            {"source": "inbox/c.pdf", "status": "failed",
             "errors": ["extraction_failed"]},
        ],
    }
    mapped = module._map_paper_batch_results(parsed)
    assert [r["file"] for r in mapped] == ["a.pdf", "b.pdf", "c.pdf"]
    assert mapped[0]["ok"] is True and mapped[0]["paper_id"] == "a-2024"
    assert mapped[0]["quality_status"] == "complete"
    assert mapped[0]["proposition_status"] == "sparse: 2 propositions"
    assert mapped[0]["bibliographic_worker"]["skip_reason"] == "deterministic_fast_path"
    assert mapped[0]["relationship_worker"]["skip_reason"] == "deterministic_fast_path"
    assert mapped[0]["semantic_repair_worker"]["skip_reason"] == "non_blocking_only"
    assert mapped[0]["graph_report"]["hub_dynamics"], "完整图诊断必须保留给持久化报告"
    assert mapped[1]["ok"] is True and mapped[1]["status"] == "duplicate_found"
    assert mapped[2]["ok"] is False and mapped[2]["reason"] == "extraction_failed"


def test_map_paper_batch_preserves_bibliographic_review_contract():
    parsed = {"status": "partial", "items": [{
        "source": "inbox/review.pdf",
        "status": "bibliographic_review_required",
        "transaction_id": "txn-review",
        "errors": ["authors 候选校验失败"],
        "retryable": False,
        "next_action": "repair_bibliographic_review_then_resume",
        "bibliographic_review": {"status": "validation_error"},
    }]}
    entry = module._map_paper_batch_results(parsed)[0]
    assert entry["status"] == "bibliographic_review_required"
    assert entry["transaction_id"] == "txn-review"
    assert entry["retryable"] is False
    assert entry["next_action"] == "repair_bibliographic_review_then_resume"
    assert entry["bibliographic_review"]["status"] == "validation_error"


def test_result_entry_names_api_host_recovery_not_legacy_handoff():
    parsed = {
        "status": "agent_required",
        "execution_backend": "api",
        "transaction_id": "txn-api-repair",
        "next_action": "repair_api_workspace_then_resume",
        "workspace_worker": {
            "operation": "ingest_paper_workspace", "api_called": True,
        },
    }
    entry = module._result_entry("paper.pdf", "paper", parsed)
    assert entry["reason"] == "API 产物等待宿主 Agent 复核或修正"
    batch_entry = module._map_paper_batch_results({"items": [
        {**parsed, "source": "inbox/paper.pdf"},
    ]})[0]
    assert batch_entry["reason"] == entry["reason"]
    assert "耗尽" not in entry["reason"]
    assert "legacy" not in entry["reason"]
    parsed["errors"] = ["selections.authors.proposed[0]: 缺少 evidence；多余 locator"]
    for entry in (
        module._result_entry("paper.pdf", "paper", parsed),
        module._map_paper_batch_results({"items": [
            {**parsed, "source": "inbox/paper.pdf"},
        ]})[0],
    ):
        assert entry["reason"] == parsed["errors"][0]
        assert entry["status"] == "agent_required"
        assert entry["transaction_id"] == "txn-api-repair"
        assert entry["next_action"] == "repair_api_workspace_then_resume"
        assert not entry["ok"]


def test_auto_resolve_abbr_key_contract():
    import json
    from types import SimpleNamespace

    old_repo = module.REPO
    old_resolve = module.ic.lightweight_abbr_resolve
    old_run = module.subprocess.run
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            todo = module.REPO / "cross-domain/abbreviation-todo.jsonl"
            todo.parent.mkdir(parents=True)
            todo.write_text(json.dumps({
                "schema_version": "abbreviation-todo-v2",
                "token": "CONFLICTBANK", "page": "academic/wiki/papers/x",
                "subject": "x", "predicate": "包含", "object": "CONFLICTBANK",
                "field": "object",
            }) + "\n", encoding="utf-8")
            module.ic.lightweight_abbr_resolve = lambda _repo: {
                "status": "completed", "resolved": 0, "remaining": 1, "details": [],
            }
            module.subprocess.run = lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stderr="", stdout=json.dumps({
                    "status": "agent_required", "resolved_count": 0,
                    "warning_count": 1,
                    "candidates": [{
                        "token": "CONFLICTBANK", "suggested_kind": "canonical_name",
                        "allowed_kinds": ["canonical_name", "ambiguous"],
                    }, {
                        "token": "STALE", "suggested_kind": "ambiguous",
                        "allowed_kinds": ["canonical_name", "ambiguous"],
                    }],
                }),
            )
            summary = module._auto_resolve_abbreviations("session/unsafe")
            assert summary["status"] == "agent_required"
            assert summary["prop_resolved"] == 0
            assert summary["warning_count"] == 1
            assert summary["remaining_tokens"] == 1
            assert summary["remaining_occurrences"] == 1
            review = module.REPO / summary["review_file"]
            payload = json.loads(review.read_text(encoding="utf-8"))
            assert payload["candidates"][0]["token"] == "CONFLICTBANK"
            assert all(item["token"] != "STALE" for item in payload["candidates"])
            assert payload["candidate_token_count"] == 1
            assert review.name == "session-unsafe.json"
    finally:
        module.REPO = old_repo
        module.ic.lightweight_abbr_resolve = old_resolve
        module.subprocess.run = old_run


def test_compact_summary_excludes_graph_diagnostics_and_returns_report_path():
    report = {
        "total": 1, "completed": 1, "degraded": 0, "failed": 0, "skipped": 0,
        "backend": "api",
        "files": [{
            "file": "a.pdf", "status": "completed", "quality_status": "complete",
            "transaction_id": "t1", "graph_report": {"huge": [1, 2, 3]},
        }],
    }
    report_path = module.REPO / "cross-domain" / "ingest-reports" / "test.json"
    compact = module._compact_summary(report, report_path)
    assert compact["status"] == "completed"
    assert compact["schema"] == "ingest-result-v1"
    assert compact["workflow_status"] == "completed"
    assert compact["terminal"] is True
    assert compact["counts"]["total"] == 1
    assert compact["report_path"] == "cross-domain/ingest-reports/test.json"
    assert "graph_report" not in compact["files"][0]
    assert compact["backend"] == "api"
    assert compact["files"][0]["quality_warning_count"] == 0
    assert compact["files"][0]["quality_warning_history_count"] == 0
    stale = {**report, "degraded": 1}
    assert module._compact_summary(stale, report_path)["degraded"] == 0
    assert stale["degraded"] == 1
    warnings = [{"issue": "ambiguous", "detail": "long" * 100, "candidates": ["large"]}] * 8
    warned = {**report, "files": [{
        **report["files"][0], "quality_warnings": warnings,
        "quality_warning_history": [*warnings, {"issue": "resolved"}],
    }]}
    warning_summary = module._compact_summary(warned, report_path)["files"][0]
    assert warning_summary["quality_warning_count"] == 8
    assert len(warning_summary["quality_warnings"]) == 5
    assert len(warning_summary["quality_warnings"][0]["detail"]) == 240
    assert "candidates" not in warning_summary["quality_warnings"][0]
    assert warning_summary["quality_warning_history_count"] == 9
    for backend in ("agent", "api"):
        meeting_warning = {"issue": "meeting_entity_unresolved", "mention": "某老师",
                           "reason": "原文仅泛称，无身份证据" * 30,
                           "candidates": ["must not leak the full candidate catalog"]}
        meeting = {**report, "backend": backend, "files": [{
            **report["files"][0], "file": "meeting.txt",
            "quality_status": "degraded", "quality_warnings": [meeting_warning],
        }]}
        before = json.dumps(meeting, ensure_ascii=False)
        summary = module._compact_summary(meeting, report_path)
        warning = summary["files"][0]["quality_warnings"][0]
        assert warning == {"issue": "meeting_entity_unresolved", "mention": "某老师",
                           "reason": meeting_warning["reason"][:240]}
        assert summary["items"][0]["quality_warnings"] == [warning]
        assert summary["status"] == "completed" and summary["degraded"] == 1
        assert json.dumps(meeting, ensure_ascii=False) == before
    blocked = {**report, "completed": 0, "failed": 0, "awaiting_agent": 1,
               "pending": 1,
               "files": [{"file": "b.pdf", "status": "agent_required", "reason": "agent 接管"}]}
    assert module._compact_summary(blocked, report_path)["status"] == "agent_required"
    classification_blocked = {
        **report, "completed": 0, "skipped": 1,
        "files": [{"file": "c.docx", "status": "classification_required",
                   "reason": "需要显式分类"}],
    }
    assert module._compact_summary(
        classification_blocked, report_path)["status"] == "classification_required"
    bibliographic_blocked = {
        **report, "completed": 0, "failed": 0, "pending": 1,
        "files": [{
            "file": "review.pdf", "status": "bibliographic_review_required",
            "transaction_id": "txn-review", "retryable": False,
            "next_action": "repair_bibliographic_review_then_resume",
        }],
    }
    compact_review = module._compact_summary(bibliographic_blocked, report_path)
    assert compact_review["status"] == "bibliographic_review_required"
    assert compact_review["files"][0]["retryable"] is False
    assert compact_review["files"][0]["next_action"] == "repair_bibliographic_review_then_resume"
    unrelated_hubs = {**report, "maintenance": {
        "status": "agent_required", "receipt_path": "temp/maintenance.json",
        "actions": [{"component": "hubs", "next_action": "agent_define_and_apply_hub_maintenance"}],
        "errors": [], "components": {"hubs": {
            "status": "agent_required", "eligible_count": 82, "split_count": 1,
            "candidates_file": "temp/hubs.json",
            "split_candidates_file": "temp/splits.json",
            "next_action": "agent_define_and_apply_hub_maintenance",
        }},
    }}
    hub_compact = module._compact_summary(unrelated_hubs, report_path)
    assert hub_compact["status"] == "completed"
    assert hub_compact["file_status"] == "completed"
    assert "hub_auto_create" not in hub_compact, \
        "全库维护候选不得覆盖当前摄入终态"
    assert hub_compact["maintenance"]["components"]["hubs"] == {
        "status": "agent_required", "eligible_count": 82, "split_count": 1,
        "candidates_file": "temp/hubs.json",
        "split_candidates_file": "temp/splits.json",
        "next_action": "agent_define_and_apply_hub_maintenance",
    }
    import inspect
    assert "print(content)" not in inspect.getsource(module.main), \
        "--run 不应把底层完整 stdout 回显给 Agent"


def test_auto_create_hubs_writes_split_handoff():
    import json
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    old_repo = module.REPO
    old_run = module.subprocess.run
    check = {
        "status": "agent_required",
        "eligible": [],
        "split_candidates": [{
            "decision": "agent_definition_required",
            "hub": "academic/wiki/hubs/big",
            "clusters": [{"members": ["a"]}, {"members": ["b"]}],
        }],
        "redistribution_candidates": [{
            "decision": "redistribution_required",
            "hub": "academic/wiki/hubs/parent",
            "children": ["academic/wiki/hubs/child"],
        }],
        "backlog_count": 0,
        "split_backlog_count": 2,
    }
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            module.subprocess.run = lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=json.dumps(check), stderr="",
            )
            results = [{"graph_report": {"hub_dynamics": {"affected_nodes": ["a", "b"]}}}]
            summary = module._auto_create_hubs("session", results)
            assert summary["status"] == "agent_required"
            assert summary["eligible_count"] == 0
            assert summary["split_count"] == 1
            assert summary["redistribution_count"] == 1
            assert summary["affected_node_count"] == 2
            split_path = module.REPO / summary["split_candidates_file"]
            assert json.loads(split_path.read_text(encoding="utf-8")) == check["split_candidates"]
            redistribution_path = module.REPO / summary["redistribution_candidates_file"]
            assert json.loads(redistribution_path.read_text(encoding="utf-8")) == check["redistribution_candidates"]
    finally:
        module.REPO = old_repo
        module.subprocess.run = old_run


def test_low_margin_hub_route_writes_agent_handoff_without_maintenance_scan():
    import json
    import tempfile
    from pathlib import Path

    old_repo = module.REPO
    old_run = module.subprocess.run
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            module.subprocess.run = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("route-only handoff must not run Hub maintenance scan")
            )
            results = [{
                "file": "paper.pdf",
                "wiki_path": "academic/wiki/papers/paper",
                "transaction_id": "txn",
                "graph_report": {"hub_scope_route": {
                    "decision": "candidates",
                    "reason": "scope_margin_too_small",
                    "top_score": 0.52,
                    "margin": 0.01,
                    "profile": {"text": "quantum profile", "locator": "paper#scope"},
                    "candidates": [
                        {"path": "hub-a", "title": "A", "scope": "Scope A", "score": 0.52, "canonical": True},
                        {"path": "legacy", "title": "Legacy", "scope": "Legacy", "score": 0.9, "canonical": False},
                        {"path": "hub-b", "title": "B", "scope": "Scope B", "score": 0.51, "canonical": True},
                    ],
                }},
            }]
            summary = module._auto_create_hubs("route-session", results)
            assert summary["status"] == "agent_required"
            assert summary["route_review_count"] == 1
            assert summary["affected_node_count"] == 0
            payload = json.loads(
                (module.REPO / summary["route_review_file"]).read_text(encoding="utf-8")
            )
            assert payload[0]["wiki_path"] == "academic/wiki/papers/paper"
            assert [item["path"] for item in payload[0]["canonical_candidates"]] == [
                "hub-a", "hub-b",
            ]
            assert "route-apply" in payload[0]["apply_command_template"]
            assert "academic/wiki/papers/paper" in payload[0]["apply_command_template"]
            assert "--transaction-id 'txn'" in payload[0]["apply_command_template"]
            results[0]["graph_report"]["hub_scope_route"]["reason"] = \
                "child_specificity_unsupported"
            assert len(module._hub_route_reviews(results)) == 1
            results[0]["graph_report"]["hub_scope_route_current"] = {
                "decision": "resolved",
                "node_id": "hub-b",
                "reason": "agent_confirmed_override",
            }
            assert module._hub_route_reviews(results) == []
    finally:
        module.REPO = old_repo
        module.subprocess.run = old_run


def test_hub_timeout_is_deferred_and_retryable():
    import subprocess
    import tempfile
    from pathlib import Path

    old_repo = module.REPO
    old_run = module.subprocess.run
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            module.subprocess.run = lambda *args, **kwargs: (_ for _ in ()).throw(
                subprocess.TimeoutExpired(args[0], 120)
            )
            results = [{"graph_report": {"hub_dynamics": {"affected_nodes": ["node"]}}}]
            summary = module._auto_create_hubs("session", results)
            assert summary["status"] == "deferred"
            assert summary["retryable"] is True
            assert summary["affected_node_count"] == 1
    finally:
        module.REPO = old_repo
        module.subprocess.run = old_run


def test_zero_success_skips_global_post_ingest_scans():
    originals = (module._auto_resolve_abbreviations,
                 module.ic.detect_people_page_candidates,
                 module._auto_create_hubs)
    calls = []
    old_repo = module.REPO
    module._auto_resolve_abbreviations = lambda _session: calls.append("abbr")
    module.ic.detect_people_page_candidates = lambda _repo: calls.append("people")
    module._auto_create_hubs = lambda _session, _results: calls.append("hub")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            envelope = module.run_post_ingest_maintenance([
                {"ok": False, "skipped": True, "status": "classification_required"}
            ], "session")
            assert calls == [], "零成功文件不得触发全库收尾扫描"
            assert envelope["status"] == "skipped"
            assert all(item == {"status": "skipped", "reason": "no_successful_files"}
                       for item in envelope["components"].values())
            assert (module.REPO / envelope["receipt_path"]).is_file()

            envelope = module.run_post_ingest_maintenance([
                {"ok": True, "status": "duplicate_found"}
            ], "session")
            assert calls == [], "精确重复没有改变知识库，不得触发全库收尾扫描"
            assert envelope["status"] == "skipped"
    finally:
        module.REPO = old_repo
        (module._auto_resolve_abbreviations,
         module.ic.detect_people_page_candidates,
         module._auto_create_hubs) = originals


def test_maintenance_error_does_not_override_completed_file_status():
    originals = (
        module.REPO, module._auto_resolve_abbreviations,
        module.ic.detect_people_page_candidates, module._auto_create_hubs,
    )
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            module._auto_resolve_abbreviations = lambda _session: (_ for _ in ()).throw(
                RuntimeError("resolver failed")
            )
            module.ic.detect_people_page_candidates = lambda _repo: {"status": "completed"}
            module._auto_create_hubs = lambda _session, _results: {"status": "no_action"}
            maintenance = module.run_post_ingest_maintenance(
                [{
                    "file": "paper.pdf", "ok": True, "status": "completed",
                    "graph_report": {"hub_dynamics": {"affected_nodes": []}},
                }], "session"
            )
            assert maintenance["status"] == "error"
            assert any("resolver failed" in error for error in maintenance["errors"])
            report = {
                "total": 1, "completed": 1, "degraded": 0, "failed": 0, "skipped": 0,
                "files": [{"file": "paper.pdf", "status": "completed"}],
                "maintenance": maintenance,
            }
            compact = module._compact_summary(
                report, module.REPO / "cross-domain" / "ingest-reports" / "report.json"
            )
            assert compact["status"] == "completed"
            assert compact["file_status"] == "completed"
            assert compact["maintenance"]["status"] == "error"
    finally:
        (module.REPO, module._auto_resolve_abbreviations,
        module.ic.detect_people_page_candidates, module._auto_create_hubs) = originals


def test_compact_maintenance_preserves_backlog_without_overriding_file_status():
    for remaining, split_backlog in ((1, 4), (0, 0)):
        maintenance = {
            "status": "completed", "actions": [], "errors": [],
            "components": {
                "people": {
                    "status": "completed", "pending_total": 2,
                    "candidates": [{"large_candidate": "not in compact output"}],
                    "auto_built": {
                        "created": 2 - remaining, "skipped_existing": 0,
                        "skipped_conflict": remaining, "remaining": remaining,
                        "details": [{"large_detail": "not in compact output"}],
                    },
                },
                "hubs": {
                    "status": "no_action", "backlog_count": remaining,
                    "split_backlog_count": split_backlog,
                    "candidates": [{"large_candidate": "not in compact output"}],
                },
            },
        }
        report = {
            "total": 1, "completed": 1, "degraded": 0, "failed": 0, "skipped": 0,
            "files": [{"file": "meeting.txt", "status": "completed"}],
            "maintenance": maintenance,
        }
        compact = module._compact_summary(
            report, module.REPO / "cross-domain/ingest-reports/report.json",
        )
        assert compact["file_status"] == "completed"
        assert compact["maintenance"]["status"] == "completed"
        assert compact["maintenance"]["actions"] == []
        components = compact["maintenance"]["components"]
        assert components["people"]["pending_total"] == 2
        assert components["people"]["auto_built"] == {
            "created": 2 - remaining, "skipped_existing": 0,
            "skipped_conflict": remaining, "remaining": remaining,
        }
        assert components["hubs"]["backlog_count"] == remaining
        assert components["hubs"]["split_backlog_count"] == split_backlog
        assert components["hubs"]["backlog_kind"] == "observation_only"
        assert all(components["hubs"][key] == 0 for key in (
            "eligible_count", "split_count", "redistribution_count", "route_review_count"))
        assert "candidates" not in components["people"]
        assert "candidates" not in components["hubs"]
        assert "details" not in components["people"]["auto_built"]


def test_compact_hub_backlog_does_not_hide_actions_or_unknown_counts():
    for status in ("agent_required", "deferred", "error"):
        envelope = {
            "status": status, "actions": [{"type": "hub_review"}],
            "components": {"hubs": {
                "status": status, "split_count": 2, "split_backlog_count": 4,
                "next_action": "agent_review_hub_routes_and_maintenance",
            }},
        }
        compact = module.compact_maintenance(envelope)
        hubs = compact["components"]["hubs"]
        assert hubs["split_count"] == 2
        assert hubs["split_backlog_count"] == 4
        assert hubs["backlog_kind"] == "observation_only"
        assert "eligible_count" not in hubs
        assert hubs["next_action"] == envelope["components"]["hubs"]["next_action"]
        assert compact["actions"] == envelope["actions"]
        assert module.compact_maintenance(compact) == compact


def test_people_maintenance_validates_created_and_relinked_pages():
    completed = module.subprocess.CompletedProcess(
        args=[], returncode=0, stdout="汇总: 2 文件, ERROR=0, WARN=0\n", stderr="",
    )
    with patch.object(module.subprocess, "run", return_value=completed) as run:
        report = module._validate_people_artifacts({"details": [{
            "page_path": "academic/wiki/authors/person-test",
            "updated_link_pages": ["academic/wiki/conferences/meeting-test"],
        }]})
    assert report["status"] == "completed"
    command = run.call_args.args[0]
    assert "academic/wiki/authors/person-test.md" in command
    assert "academic/wiki/conferences/meeting-test.md" in command


def test_people_maintenance_surfaces_validation_failure():
    completed = module.subprocess.CompletedProcess(
        args=[], returncode=1, stdout="ERROR=1\n", stderr="",
    )
    with patch.object(module.subprocess, "run", return_value=completed):
        report = module._validate_people_artifacts({"details": [{
            "page_path": "academic/wiki/authors/person-test",
        }]})
    assert report["status"] == "error"
    assert report["returncode"] == 1


def test_maintenance_rejects_incomplete_completed_result_envelope():
    calls = []
    original_repo = module.REPO
    original_abbr = module._auto_resolve_abbreviations
    try:
        with tempfile.TemporaryDirectory() as tmp:
            module.REPO = Path(tmp)
            module._auto_resolve_abbreviations = lambda _session: calls.append("abbr")
            maintenance = module.run_post_ingest_maintenance([{
                "file": "paper.pdf", "ok": True, "status": "completed",
                "transaction_id": "txn",
            }], "incomplete")
            assert maintenance["status"] == "validation_error"
            assert maintenance["invalid_results"][0]["missing"] == \
                "graph_report.hub_dynamics.affected_nodes"
            assert calls == []
            assert (module.REPO / maintenance["receipt_path"]).is_file()
    finally:
        module.REPO = original_repo
        module._auto_resolve_abbreviations = original_abbr


def test_abbreviation_decisions_require_exact_pending_tokens_and_atomic_todo():
    spec = importlib.util.spec_from_file_location(
        "resolve_abbreviations_test", Path(__file__).parent / "resolve_abbreviations.py"
    )
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    report = resolver.apply_decisions(
        None,
        [
            {"token": "UNKNOWN", "resolution_kind": "canonical_name"},
            {"token": "KNOWN", "resolution_kind": "canonical_name"},
            {"token": "KNOWN", "resolution_kind": "canonical_name"},
        ],
        [{"token": "KNOWN", "page": "academic/wiki/papers/x", "field": "object"}],
    )
    assert report["status"] == "validation_error"
    assert any("not pending" in error for error in report["errors"])
    assert any("duplicate token" in error for error in report["errors"])

    with tempfile.TemporaryDirectory() as tmp:
        todo = Path(tmp) / "abbreviation-todo.jsonl"
        entry = {
            "schema": "abbreviation-todo-v2", "token": "KNOWN",
            "page": "academic/wiki/papers/x", "subject": "x",
            "predicate": "包含", "object": "KNOWN", "field": "object",
        }
        resolver._write_todo(todo, [entry, dict(entry)])
        assert len(todo.read_text(encoding="utf-8").splitlines()) == 1
        assert not todo.with_name(todo.name + ".tmp").exists()


def test_abbreviation_decisions_accept_extracted_tokens_and_reject_malformed_batch():
    import sqlite3
    import resolve_abbreviations as resolver

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    resolver.gl.init_schema(conn)
    try:
        tokens = ["CMA-ES", "CV-IQP", "t-SNE", "iPEPS", "BERTScore", "MPS"]
        entries = [{"token": token, "page": "academic/wiki/papers/example",
                    "field": "object", "object": token} for token in tokens]
        assert resolver._extract_abbr_tokens(" ".join(tokens)) == tokens
        report = resolver.apply_decisions(conn, [
            {"token": token, "resolution_kind": "alias_to_full_name",
             "full_name": "Full name for " + token} for token in tokens
        ], entries)
        assert report["status"] == "completed", report
        assert {item["token"] for item in report["applied"]} == set(tokens)
        indexes = resolver.gl.build_name_index(conn)
        for token in tokens:
            resolved, ambiguous = resolver.gl.resolve_bare_name(token, *indexes)
            assert resolved and not ambiguous

        before = conn.total_changes
        for token in ["CMA--ES", "CMA-", "-CMA", "CMA ES", "CMA/ES", "CMA;ES"]:
            report = resolver.apply_decisions(conn, [
                {"token": "MPS", "resolution_kind": "canonical_name"},
                {"token": token, "resolution_kind": "canonical_name"},
            ], entries + [{"token": token}])
            assert report["status"] == "validation_error", (token, report)
            assert any("invalid token" in item for item in report["errors"])
        assert conn.total_changes == before
    finally:
        conn.close()


def test_abbreviation_decisions_close_only_matching_maintenance_action():
    spec = importlib.util.spec_from_file_location(
        "resolve_abbreviations_receipt_test", Path(__file__).parent / "resolve_abbreviations.py"
    )
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    old_repo = resolver.REPO
    try:
        with tempfile.TemporaryDirectory() as tmp:
            resolver.REPO = Path(tmp)
            review = resolver.REPO / "temp/abbreviation-review/session.json"
            review.parent.mkdir(parents=True)
            review.write_text(json.dumps({
                "candidates": [{"token": "QA", "occurrences": [{"page": "page"}]}],
            }), encoding="utf-8")
            receipt_path = resolver.REPO / "temp/inbox-maintenance/session.json"
            receipt_path.parent.mkdir(parents=True)
            receipt_path.write_text(json.dumps({
                "status": "agent_required", "errors": [],
                "actions": [
                    {"component": "abbreviations", "review_file": "temp/abbreviation-review/session.json"},
                    {"component": "hubs", "next_action": "agent_review"},
                ],
                "components": {
                    "abbreviations": {
                        "status": "agent_required",
                        "review_file": "temp/abbreviation-review/session.json",
                    },
                    "hubs": {"status": "agent_required"},
                },
            }), encoding="utf-8")
            path, receipt, tokens = resolver._load_maintenance_scope(
                "temp/inbox-maintenance/session.json"
            )
            summary = resolver._close_maintenance_receipt(
                path, receipt, tokens,
                {"applied": [{"token": "QA", "resolution_kind": "alias_to_full_name"}]},
                [],
            )
            updated = json.loads(receipt_path.read_text(encoding="utf-8"))
            assert summary["remaining_tokens"] == 0
            assert updated["components"]["abbreviations"]["status"] == "completed"
            assert updated["components"]["abbreviations"]["warning_count"] == 0
            assert updated["status"] == "agent_required"
            assert updated["actions"] == [{"component": "hubs", "next_action": "agent_review"}]
            # Report reconciliation can also close a finished Hub handoff.
            import ingest_inbox as publisher
            receipt["report_path"] = "cross-domain/ingest-reports/session.json"
            with patch.object(publisher, "reconcile_maintenance_report", return_value={
                "maintenance": {"status": "completed", "publication": {"status": "completed"}},
            }):
                refreshed = resolver._close_maintenance_receipt(
                    path, receipt, tokens, {"applied": [{"token": "QA"}]}, [],
                )
            assert refreshed["status"] == "completed"
    finally:
        resolver.REPO = old_repo


def test_ambiguity_reused_only_for_same_evidence():
    import resolve_abbreviations as resolver
    candidate = {"token": "ASK", "raw": None, "occurrences": [{"title": "a"}, {"title": "b"}]}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        review_rel = "temp/abbreviation-review/one.json"
        review = root / review_rel
        review.parent.mkdir(parents=True)
        review.write_text(json.dumps({"candidates": [candidate]}))
        receipt = {"components": {"abbreviations": {"review_file": review_rel}}}
        with patch.object(resolver, "REPO", root):
            resolver._close_maintenance_receipt(root / "receipt.json", receipt, {"ASK"},
                {"remaining": [{"token": "ASK", "resolution_kind": "ambiguous"}]}, [{"token": "ASK"}])
        assert receipt["components"]["abbreviations"]["warning_count"] == 1
        receipt["components"]["abbreviations"]["reused_ambiguous_tokens"] = ["ASK"]
        with patch.object(resolver, "REPO", root):
            resolver._close_maintenance_receipt(root / "receipt.json", receipt, {"NEW"},
                {"applied": [{"token": "NEW"}]}, [{"token": "ASK"}])
        assert receipt["components"]["abbreviations"]["warning_count"] == 1
        assert receipt["components"]["abbreviations"]["status"] == "completed"
        reordered = {**candidate, "occurrences": list(reversed(candidate["occurrences"]))}
        with patch.object(module, "REPO", root), patch.object(module.ic, "lightweight_abbr_resolve", return_value={"remaining": 1}), \
             patch.object(module.ic, "_read_abbreviation_todo", return_value=([{"token": "ASK"}], [])):
            for item, expected in [(reordered, "completed"), ({**candidate, "raw": ["new definition"]}, "agent_required")]:
                result = types.SimpleNamespace(returncode=0, stdout=json.dumps({"warning_count": 1, "candidates": [item]}))
                with patch.object(module.subprocess, "run", return_value=result):
                    stats = module._auto_resolve_abbreviations("two")
                assert stats["status"] == expected and stats["warning_count"] == 1
                assert stats["reused_ambiguous"] == (expected == "completed")


def test_abbreviation_decisions_cli_closes_linked_maintenance_receipt():
    import contextlib
    import io
    import sys

    spec = importlib.util.spec_from_file_location(
        "resolve_abbreviations_cli_test", Path(__file__).parent / "resolve_abbreviations.py"
    )
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    old_repo = resolver.REPO
    old_connect = resolver.gl.connect
    old_apply_decisions = resolver.apply_decisions
    old_argv = sys.argv

    class FakeConnection:
        def close(self):
            pass

    try:
        with tempfile.TemporaryDirectory() as tmp:
            resolver.REPO = Path(tmp).resolve()
            todo = resolver.REPO / "cross-domain/abbreviation-todo.jsonl"
            resolver._write_todo(todo, [{
                "schema_version": "abbreviation-todo-v2", "token": "QA",
                "page": "academic/wiki/papers/x", "subject": "x",
                "predicate": "包含", "object": "QA", "field": "object",
            }])
            review = resolver.REPO / "temp/abbreviation-review/session.json"
            review.parent.mkdir(parents=True)
            review.write_text(json.dumps({
                "candidates": [{"token": "QA", "occurrences": [{"page": "page"}]}],
            }), encoding="utf-8")
            receipt = resolver.REPO / "temp/inbox-maintenance/session.json"
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps({
                "status": "agent_required", "errors": [],
                "actions": [
                    {"component": "abbreviations", "next_action": "agent_review"},
                    {"component": "hubs", "next_action": "agent_review"},
                ],
                "components": {
                    "abbreviations": {
                        "status": "agent_required",
                        "review_file": "temp/abbreviation-review/session.json",
                    },
                    "hubs": {"status": "agent_required"},
                },
            }), encoding="utf-8")
            decisions = resolver.REPO / "decisions.json"
            decisions.write_text(json.dumps({"decisions": [{
                "token": "QA", "resolution_kind": "canonical_name",
            }]}), encoding="utf-8")

            resolver.gl.connect = lambda: FakeConnection()
            resolver.apply_decisions = lambda _conn, _decisions, _todo: {
                "status": "completed",
                "applied": [{"token": "QA", "resolution_kind": "canonical_name"}],
                "remaining": [],
            }
            sys.argv = [
                "resolve_abbreviations.py", "--apply-decisions", str(decisions),
                "--todo", str(todo), "--maintenance-receipt",
                "temp/inbox-maintenance/session.json", "--json",
            ]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                resolver.main()

            report = json.loads(stdout.getvalue())
            updated = json.loads(receipt.read_text(encoding="utf-8"))
            assert report["maintenance"]["remaining_tokens"] == 0
            assert todo.read_text(encoding="utf-8") == ""
            assert updated["components"]["abbreviations"]["status"] == "completed"
            assert updated["actions"] == [
                {"component": "hubs", "next_action": "agent_review"},
            ]
    finally:
        resolver.REPO = old_repo
        resolver.gl.connect = old_connect
        resolver.apply_decisions = old_apply_decisions
        sys.argv = old_argv


def test_initial_maintenance_publication_and_historical_reconciliation(historical=True, interrupt_publication=False):
    import inbox_state
    import hub_semantics
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root), \
                patch.object(hub_semantics, "REPO", root), \
                patch.object(hub_semantics.gl, "connect", side_effect=AssertionError("no graph writes")):
            route_rel = "temp/hub-route-review/initial.json"
            receipt_rel = "temp/inbox-maintenance/initial.json"
            report_path = root / "cross-domain/ingest-reports/initial.json"
            reviews = []
            files = []
            for transaction_id in ("txn-first", "txn-second"):
                page = f"academic/wiki/papers/{transaction_id}"
                state = {
                    "transaction_id": transaction_id, "status": "completed",
                    "ok": True,
                    "wiki_path": page, "graph_report": {"hub_scope_route": {
                        "decision": "candidates", "reason": "scope_margin_too_small",
                        "candidates": [{"path": "academic/wiki/hubs/selected", "canonical": True}],
                    }},
                    "quality_status": "degraded",
                    "quality_warnings": [{"issue": "graph_navigation_ambiguous"}],
                }
                inbox_state.save(transaction_id, state)
                files.append(dict(state))
                reviews.append({"transaction_id": transaction_id, "wiki_path": page})
            receipt = {
                "status": "agent_required", "receipt_path": receipt_rel, "errors": [],
                "actions": [{"component": "hubs", "route_review_file": route_rel}],
                "components": {"hubs": {
                    "status": "agent_required", "route_review_count": 2,
                    "route_review_file": route_rel, "eligible_count": 0,
                    "split_count": 0, "redistribution_count": 0,
                }},
            }
            receipt["components"]["people"] = {
                "status": "completed", "pending_total": 1,
                "auto_built": {"created": 0, "skipped_conflict": 1, "remaining": 1},
            }
            receipt["components"]["hubs"].update({"backlog_count": 0, "split_backlog_count": 4})
            module._write_json_atomic(root / route_rel, reviews)
            module._write_json_atomic(root / receipt_rel, receipt)
            report = {"total": 2, **module._report_counts(files), "files": files, "maintenance": receipt}
            module.publish_maintenance_report(report_path, report)
            for transaction_id in ("txn-first", "txn-second"):
                linked = inbox_state.load(transaction_id)["maintenance"]
                assert linked["receipt_path"] == receipt_rel
                assert linked["report_path"] == str(report_path.relative_to(root))
            for transaction_id in ("txn-first", "txn-second"):
                page = f"academic/wiki/papers/{transaction_id}"
                result = {
                    "page": page, "hub": "academic/wiki/hubs/selected",
                    "evidence": f"{page}#研究方向定位",
                }
                if historical and transaction_id == "txn-second":
                    state = inbox_state.load(transaction_id)
                    del state["maintenance"]
                    inbox_state.save(transaction_id, state)
                interrupted = interrupt_publication and transaction_id == "txn-second"
                if interrupted:
                    original_save = inbox_state.save
                    saves = []
                    def interrupt_after_record(saved_transaction, saved_state):
                        if saved_transaction == "txn-second":
                            saves.append(saved_transaction)
                            if len(saves) == 2:
                                raise KeyboardInterrupt("interrupt publication after recording decision")
                        return original_save(saved_transaction, saved_state)
                    with patch.object(inbox_state, "save", side_effect=interrupt_after_record):
                        try:
                            hub_semantics.record_paper_route_correction(transaction_id, result)
                        except KeyboardInterrupt:
                            pass
                        else:
                            raise AssertionError("publication was not interrupted")
                    assert inbox_state.load(transaction_id)["route_corrections"][-1]["hub"] == result["hub"]
                else:
                    hub_semantics.record_paper_route_correction(transaction_id, result)
                current = json.loads(report_path.read_text())
                if interrupted:
                    assert current["maintenance"]["publication"]["status"] == "pending"
                    continue
                expected = "agent_required" if historical or transaction_id == "txn-first" else "completed"
                assert current["maintenance"]["status"] == expected
                if not historical:
                    for member in files:
                        assert inbox_state.load(member["transaction_id"])["maintenance"]["status"] == expected
            summary = module.reconcile_maintenance_report(report_path)
            assert summary["maintenance"]["status"] == "completed"
            assert summary["maintenance"]["components"]["people"]["auto_built"]["remaining"] == 1
            assert summary["maintenance"]["components"]["hubs"]["split_backlog_count"] == 4
            repaired = json.loads(report_path.read_text())
            assert repaired["maintenance"]["components"]["hubs"]["route_review_count"] == 0
            assert repaired["degraded"] == 2
            for member in files:
                linked = inbox_state.load(member["transaction_id"])["maintenance"]
                assert linked["status"] == "completed"
                assert linked["components"]["hubs"]["route_review_count"] == 0
                assert linked["components"]["hubs"]["split_backlog_count"] == 4
                assert linked["components"]["people"]["pending_total"] == 1
                assert linked["components"]["people"]["auto_built"]["skipped_conflict"] == 1
                assert linked == inbox_state.load(files[0]["transaction_id"])["maintenance"]
            assert not module._hub_route_reviews(repaired["files"])
            assert all(item["quality_warnings"] for item in repaired["files"])
            assert all(item["resolution"]["status"] == "applied"
                       for item in json.loads((root / route_rel).read_text()))
            module.reconcile_maintenance_report(report_path)
            assert json.loads(report_path.read_text()) == repaired
            receipt = json.loads((root / receipt_rel).read_text())
            receipt["actions"] = [{"component": "abbreviations", "next_action": "review"}]
            receipt["status"] = "agent_required"
            module._write_json_atomic(root / receipt_rel, receipt)
            repaired["maintenance"] = receipt
            module._write_json_atomic(report_path, repaired)
            summary = module.reconcile_maintenance_report(report_path)
            assert summary["maintenance"]["status"] == "agent_required"
            assert json.loads(report_path.read_text())["maintenance"]["actions"] == receipt["actions"]


def test_split_handoff_reconciliation(preserve_pending=False, interrupt_receipt=False, redistribution=False):
    count_key = "redistribution_count" if redistribution else "split_count"
    file_key = "redistribution_candidates_file" if redistribution else "split_candidates_file"
    resolved_status = "resolved" if redistribution else "applied"
    import inbox_state
    import hub_semantics
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root), \
                patch.object(hub_semantics, "REPO", root), \
                patch.object(hub_semantics.gl, "REPO", root), \
                patch.object(hub_semantics, "_embed", side_effect=AssertionError("no embedding")):
            graph_path = root / "cross-domain/graph.db"
            graph_path.parent.mkdir(parents=True)
            conn = hub_semantics.gl.connect(graph_path)
            hub_semantics.gl.init_schema(conn)
            parent = "academic/wiki/hubs/parent"
            hub_semantics.create_hub(
                conn, path=parent, title="父方向",
                scope="研究量子多体动力学和张量网络态表示中的方法、结构与计算问题。",
                agent_confirmed=True,
            )
            groups = [["open-system", "dissipation"], ["matrix-product", "isometric-state"]]
            for index, members in enumerate(groups):
                child = f"academic/wiki/hubs/child-{index}"
                hub_semantics.create_hub(
                    conn, path=child, title=f"子方向{index}", parent=parent,
                    scope=f"研究子方向{index}中量子多体系统的状态结构与高效数值模拟问题。",
                    agent_confirmed=True, lifecycle_operation="split",
                )
                for member in members:
                    hub_semantics.gl.ensure_node(conn, member, member, "entity", entity_subtype="keyword")
                    conn.execute(
                        "INSERT INTO edges(subject,predicate,object,confidence,source,is_sr) "
                        "VALUES(?, ?, ?, '推断', '', 0)",
                        (member, hub_semantics.MEMBERSHIP_PREDICATE, child),
                    )
            conn.commit()
            conn.close()
            graph_before = graph_path.read_bytes()
            split_rel = ("temp/hub-auto-redistribute/initial.json" if redistribution
                         else "temp/hub-auto-split/initial.json")
            receipt_rel = "temp/inbox-maintenance/initial.json"
            report_path = root / "cross-domain/ingest-reports/initial.json"
            candidates = [{"hub": parent, "clusters": [{"members": members} for members in groups]}]
            if redistribution:
                candidates = [{"hub": parent, "children": [
                    f"academic/wiki/hubs/child-{index}" for index in range(len(groups))]}]
            if preserve_pending:
                candidates.append({
                    "hub": "academic/wiki/hubs/unprocessed", "clusters": [{"members": members} for members in groups],
                    "resolution": {"status": "applied"},
                })
            module._write_json_atomic(root / split_rel, candidates)
            receipt = {
                "status": "agent_required", "receipt_path": receipt_rel, "errors": [],
                "actions": [{"component": "hubs", file_key: split_rel}],
                "components": {"hubs": {
                    "status": "agent_required", file_key: split_rel,
                    count_key: len(candidates), "eligible_count": 0,
                    ("split_count" if redistribution else "redistribution_count"): 0,
                    "route_review_count": int(preserve_pending),
                }},
            }
            if preserve_pending:
                receipt["actions"].append({"component": "abbreviations", "next_action": "review"})
            module._write_json_atomic(root / receipt_rel, receipt)
            files = []
            for transaction_id in ("txn-first", "txn-second"):
                state = {
                    "transaction_id": transaction_id, "status": "completed",
                    "wiki_path": f"academic/wiki/papers/{transaction_id}",
                    "ok": True,
                    "quality_status": "degraded", "quality_warnings": [{"issue": "unrelated_warning"}],
                }
                inbox_state.save(transaction_id, state)
                files.append(dict(state))
            report = {"total": 2, **module._report_counts(files), "files": files, "maintenance": receipt}
            assert module.publish_maintenance_report(report_path, report)
            original_write = module._write_json_atomic
            if interrupt_receipt:
                def interrupted_write(path, value):
                    if path == root / receipt_rel and value["components"]["hubs"][count_key] == 0:
                        raise OSError("receipt write interrupted")
                    return original_write(path, value)
                with patch.object(module, "_write_json_atomic", side_effect=interrupted_write):
                    interrupted = module.reconcile_maintenance_report(report_path)
                assert interrupted["completed"] == 2 and interrupted["failed"] == 0
                assert interrupted["maintenance"]["status"] == "error"
                assert interrupted["maintenance"]["retryable"] is True
                assert json.loads((root / split_rel).read_text())[0]["resolution"]["status"] == resolved_status
                assert json.loads((root / receipt_rel).read_text())["components"]["hubs"][count_key] == 1
            summary = module.reconcile_maintenance_report(report_path)
            expected = "agent_required" if preserve_pending else "completed"
            assert summary["completed"] == 2 and summary["failed"] == 0
            assert summary["maintenance"]["status"] == expected
            repaired = json.loads(report_path.read_text())
            hubs = repaired["maintenance"]["components"]["hubs"]
            assert hubs[count_key] == int(preserve_pending)
            assert hubs["route_review_count"] == int(preserve_pending)
            assert repaired["degraded"] == 2
            if preserve_pending:
                assert repaired["maintenance"]["actions"] == receipt["actions"]
            else:
                assert repaired["maintenance"]["actions"] == []
            for item in files:
                state = inbox_state.load(item["transaction_id"])
                assert state["status"] == "completed"
                assert state["quality_warnings"] == item["quality_warnings"]
                assert state["maintenance"]["status"] == expected
                assert state["maintenance"]["components"]["hubs"][count_key] == int(preserve_pending)
            module.reconcile_maintenance_report(report_path)
            assert json.loads(report_path.read_text()) == repaired
            assert graph_path.read_bytes() == graph_before


def test_maintenance_publication_rejects_mismatched_state_before_writing():
    import inbox_state
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root):
            receipt_rel = "temp/inbox-maintenance/initial.json"
            module._write_json_atomic(root / receipt_rel, {})
            inbox_state.save("txn-mismatch", {
                "transaction_id": "txn-mismatch", "status": "completed",
                "wiki_path": "academic/wiki/papers/original",
            })
            report_path = root / "cross-domain/ingest-reports/initial.json"
            report = {
                "files": [{"transaction_id": "txn-mismatch", "status": "completed",
                           "wiki_path": "academic/wiki/papers/different"}],
                "maintenance": {"receipt_path": receipt_rel},
            }
            assert module.publish_maintenance_report(report_path, report) is False
            assert "page mismatch" in report["maintenance"]["errors"][0]
            assert report["maintenance"]["retryable"] is False
            assert not report_path.exists()
            assert "maintenance" not in inbox_state.load("txn-mismatch")
            try:
                module.reconcile_maintenance_report(root / "outside.json")
            except ValueError:
                pass
            else:
                raise AssertionError("unmanaged report accepted")


def test_paper_batch_keeps_preclassified_fingerprint_results():
    import inspect
    source = inspect.getsource(module.main)
    assert "results.extend(batch_results)" in source


def test_maintenance_publication_recovers_write_failures():
    import inbox_state
    scenarios = ("initial_report", "first_state", "second_state", "final_report", "interruption")
    for scenario in scenarios:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root), \
                    patch.object(module, "run_post_ingest_maintenance", side_effect=AssertionError("no global maintenance")):
                receipt_rel = "temp/inbox-maintenance/batch.json"
                report_path = root / "cross-domain/ingest-reports/batch.json"
                receipt = {"status": "completed", "receipt_path": receipt_rel, "actions": [], "errors": [], "components": {}}
                module._write_json_atomic(root / receipt_rel, receipt)
                files = []
                for transaction_id in ("txn-first", "txn-second"):
                    state = {"status": "completed", "ok": True, "transaction_id": transaction_id,
                             "wiki_path": f"academic/wiki/papers/{transaction_id}",
                             "quality_status": "degraded", "quality_warnings": [{"issue": "independent"}]}
                    inbox_state.save(transaction_id, state)
                    files.append(dict(state))
                report = {"total": 2, **module._report_counts(files), "files": files, "maintenance": receipt}
                original_save = inbox_state.save
                original_write = module._write_json_atomic
                writes = []
                def injected_write(path, value):
                    if Path(path).resolve() == report_path.resolve():
                        writes.append(value["maintenance"]["publication"]["status"])
                        if (scenario == "initial_report"
                                or scenario == "final_report" and len(writes) >= 2):
                            raise OSError("simulated report write failure")
                    return original_write(path, value)
                def injected_save(transaction_id, state):
                    if scenario == "interruption" and transaction_id == "txn-second":
                        raise KeyboardInterrupt("simulated process interruption")
                    if (scenario == "first_state" and transaction_id == "txn-first"
                            or scenario == "second_state" and transaction_id == "txn-second"):
                        raise OSError("simulated transaction write failure")
                    return original_save(transaction_id, state)
                with patch.object(module, "_write_json_atomic", side_effect=injected_write), \
                        patch.object(inbox_state, "save", side_effect=injected_save):
                    if scenario == "interruption":
                        try:
                            module.publish_maintenance_report(report_path, report)
                        except KeyboardInterrupt:
                            pass
                        else:
                            raise AssertionError("interruption was swallowed")
                    else:
                        assert module.publish_maintenance_report(report_path, report) is False
                        compact = module._compact_summary(report, report_path)
                        assert compact["file_status"] == "completed" and compact["failed"] == 0
                        assert compact["maintenance"]["status"] == "error"
                        assert compact["maintenance"]["retryable"] is True
                if scenario == "initial_report":
                    assert not report_path.exists()
                    assert report["maintenance"]["publication"]["report_persisted"] is False
                    assert all("maintenance" not in inbox_state.load(item["transaction_id"]) for item in files)
                    assert module.publish_maintenance_report(report_path, report)
                else:
                    persisted = json.loads(report_path.read_text())
                    expected = "pending" if scenario in {"final_report", "interruption"} else "error"
                    assert persisted["maintenance"]["publication"]["status"] == expected
                    compact = module.reconcile_maintenance_report(report_path)
                    assert compact["maintenance"]["status"] == "completed"
                bound_receipt = json.loads((root / receipt_rel).read_text())
                assert bound_receipt["status"] == receipt["status"]
                assert bound_receipt["report_path"] == str(report_path.relative_to(root))
                assert bound_receipt["publication"]["status"] == "completed"
                for item in files:
                    state = inbox_state.load(item["transaction_id"])
                    assert state["status"] == "completed"
                    assert state["maintenance"]["status"] == "completed"
                    assert state["quality_warnings"] == [{"issue": "independent"}]
                repaired = json.loads(report_path.read_text())
                module.reconcile_maintenance_report(report_path)
                assert json.loads(report_path.read_text()) == repaired


def test_maintenance_separates_warning_history_from_unresolved_quality():
    record = {
        "quality_status": "degraded",
        "quality_warnings": [
            {"issue": "semantic_bare_abbreviation", "detail": "RIND"},
            {"issue": "graph_navigation_ambiguous", "detail": "1 mention"},
        ],
        "semantic_warnings": [{"issue": "bare_abbreviation", "line": "RIND"}],
    }
    maintenance = {"components": {"abbreviations": {
        "status": "completed", "remaining_occurrences": 0,
    }}}
    module._reconcile_quality_after_maintenance(record, maintenance)
    assert record["quality_status"] == "degraded"
    assert record["quality_warnings"] == [
        {"issue": "graph_navigation_ambiguous", "detail": "1 mention"},
    ]
    assert {warning["issue"] for warning in record["quality_warning_history"]} == {
        "semantic_bare_abbreviation", "graph_navigation_ambiguous",
    }
    assert record["semantic_warnings"] == []
    module._reconcile_quality_after_maintenance(record, maintenance)
    assert len(record["quality_warning_history"]) == 2


def test_maintenance_publication_recounts_current_quality():
    import inbox_state

    scenarios = (
        ("agent", "completed", 0, False),
        ("api", "completed", 0, False),
        ("api", "completed", 0, True),
        ("agent", "agent_required", 1, True),
        ("api", "error", 0, True),
    )
    for backend, abbreviation_status, remaining, independent_warning in scenarios:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root):
                receipt_rel = "temp/inbox-maintenance/quality.json"
                report_path = root / "cross-domain/ingest-reports/quality.json"
                maintenance = {
                    "status": abbreviation_status, "receipt_path": receipt_rel,
                    "actions": [], "errors": [],
                    "components": {"abbreviations": {
                        "status": abbreviation_status, "remaining_occurrences": remaining,
                    }},
                }
                module._write_json_atomic(root / receipt_rel, maintenance)
                files = []
                for transaction_id in ("resolved", "independent"):
                    warnings = [{"issue": "semantic_bare_abbreviation", "detail": "LM"}]
                    if transaction_id == "independent" and independent_warning:
                        warnings.append({"issue": "graph_navigation_ambiguous", "detail": "1 mention"})
                    state = {
                        "status": "completed", "ok": True, "transaction_id": transaction_id,
                        "wiki_path": f"academic/wiki/papers/{transaction_id}",
                        "quality_status": "degraded", "quality_warnings": warnings,
                    }
                    inbox_state.save(transaction_id, state)
                    files.append(dict(state))
                report = {
                    "total": len(files), **module._report_counts(files),
                    "files": files, "maintenance": maintenance, "backend": backend,
                }
                assert report["degraded"] == 2
                expected_degraded = int(independent_warning) if abbreviation_status == "completed" else 2
                snapshots = []
                original_write = module._write_json_atomic

                def capture_report(path, value):
                    if Path(path) == report_path:
                        snapshots.append((value["maintenance"]["publication"]["status"], value["degraded"]))
                    original_write(path, value)

                with patch.object(module, "_write_json_atomic", side_effect=capture_report):
                    assert module.publish_maintenance_report(report_path, report)
                assert snapshots == [("pending", expected_degraded), ("completed", expected_degraded)]
                persisted = json.loads(report_path.read_text(encoding="utf-8"))
                assert persisted["degraded"] == expected_degraded
                assert module._report_counts(persisted["files"])["degraded"] == expected_degraded
                compact = module._compact_summary(persisted, report_path)
                assert compact["degraded"] == expected_degraded
                assert compact["file_status"] == "completed"
                assert compact["backend"] == backend
                assert compact["completed"] == 2 and compact["failed"] == 0
                for item in persisted["files"]:
                    state = inbox_state.load(item["transaction_id"])
                    assert state["quality_status"] == item["quality_status"]
                    assert state["quality_warnings"] == item["quality_warnings"]
                    assert state["quality_warning_history"] == item["quality_warning_history"]
                module.reconcile_maintenance_report(report_path)
                assert json.loads(report_path.read_text(encoding="utf-8")) == persisted


def test_maintenance_recovers_quality_omitted_from_legacy_completed_output():
    import inbox_state

    for backend in ("agent", "api"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with patch.object(module, "REPO", root), patch.object(inbox_state, "REPO", root):
                warning = {"issue": "meeting_entity_unresolved", "mention": "unknown person"}
                state = {"status": "completed", "transaction_id": "legacy-meeting",
                         "wiki_path": "academic/wiki/conferences/legacy",
                         "quality_status": "degraded", "quality_warnings": [warning]}
                inbox_state.save(state["transaction_id"], state)
                maintenance = {"status": "completed", "actions": [], "errors": [],
                               "receipt_path": "temp/inbox-maintenance/quality.json",
                               "components": {"abbreviations": {
                                   "status": "completed", "remaining_occurrences": 0}}}
                module._write_json_atomic(root / maintenance["receipt_path"], maintenance)
                report = {"total": 1, "backend": backend, "maintenance": maintenance,
                          "files": [{"file": "legacy.txt", "status": "completed", "ok": True,
                                     "transaction_id": state["transaction_id"],
                                     "wiki_path": state["wiki_path"]}]}
                report_path = root / "cross-domain/ingest-reports/legacy.json"
                report.update(module._report_counts(report["files"]))
                assert module.publish_maintenance_report(report_path, report)
                persisted = json.loads(report_path.read_text())
                assert persisted["degraded"] == 1
                assert persisted["files"][0]["quality_warnings"] == [warning]
                compact = module._compact_summary(persisted, report_path)
                assert compact["files"][0]["quality_warning_count"] == 1
                assert compact["files"][0]["quality_warning_history_count"] == 1


def test_partial_batch_defers_all_maintenance():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as directory, patch.object(module, "REPO", Path(directory)), \
            patch.object(module, "_auto_resolve_abbreviations") as abbr, \
            patch.object(module, "_auto_create_hubs") as hubs:
        result = module.run_post_ingest_maintenance([
            {"ok": True, "status": "completed", "transaction_id": "first", "graph_report": {"hub_dynamics": {"affected_nodes": []}}},
            {"ok": True, "status": "agent_required", "transaction_id": "second"},
        ], "partial")
        assert result["status"] == "deferred" and result["reason"] == "pending_batch_items"
        abbr.assert_not_called()
        hubs.assert_not_called()


def test_maintenance_coverage_tracks_completed_transactions():
    import ingest_common as ic
    items = [{"transaction_id": "first", "status": "completed", "graph_report": {}}, {"transaction_id": "second", "status": "completed", "graph_report": {}}]
    old = {"trigger_files": [{"transaction_id": "first", "status": "completed"}, {"transaction_id": "second", "status": "agent_required"}]}
    assert not ic.maintenance_covers_results(old, items)
    assert ic.maintenance_covers_results({"trigger_files": [ic.maintenance_trigger(item) for item in items]}, items)
    changed = [dict(items[0], graph_report={"hub_scope_route": {"decision": "candidates"}}), items[1]]
    assert not ic.maintenance_covers_results({"trigger_files": [ic.maintenance_trigger(item) for item in items]}, changed)
    assert not ic.maintenance_covers_results({}, items)


def test_abbreviation_tokens_keep_hyphenated_terms_and_context():
    import graph_ingest as gi
    import resolve_abbreviations as ra
    assert gi.BARE_ABBREVIATION_TOKEN_RE.findall("参数化t-SNEparametric t-SNE") == ["t-SNE", "t-SNE"]
    assert gi.BARE_ABBREVIATION_TOKEN_RE.findall("CV-IQP与t-SNE及MLP") == ["CV-IQP", "t-SNE", "MLP"]
    assert gi.BARE_ABBREVIATION_TOKEN_RE.findall("iPEPS BERTScore LoRA") == ["iPEPS", "BERTScore"]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "todo.jsonl"
        path.write_text(json.dumps({"token": "SNEparametric", "object": "参数化t-SNEparametric t-SNE", "context": "参数化t-SNEparametric t-SNE", "page": "paper", "field": "object"}) + "\n")
        entries, errors = ra._read_todo(path)
        assert not errors and {item["token"] for item in entries} == {"t-SNE"}


def test_resume_replaces_uncovered_receipt_and_reuses_covered_publication():
    from unittest.mock import patch
    import ingest_common as ic
    items = [{"transaction_id": key, "status": "completed", "graph_report": {}}
             for key in ["first", "second"]]
    report = {"session_id": "mixed", "files": items, "maintenance": {
        "status": "agent_required", "publication": {"status": "completed"},
        "trigger_files": [ic.maintenance_trigger(items[0])],
    }}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / "cross-domain/ingest-reports/test.json"
        state = {"status": "completed", "repo": str(root), "transaction_id": "second"}
        covered = {"status": "agent_required", "trigger_files": [ic.maintenance_trigger(i) for i in items]}
        with patch.dict(sys.modules, {"ingest_inbox": module}), \
                patch.object(ic, "_reconcile_parent_batch_report", return_value=(path, report)), \
                patch.object(module, "run_post_ingest_maintenance", return_value=covered) as run, \
                patch.object(module, "publish_maintenance_report", return_value=True) as publish:
            ic.run_resume_post_maintenance(state)
            run.assert_called_once_with(items, "mixed")
            assert report["maintenance"] == covered
            report["maintenance"]["publication"] = {"status": "error"}
            ic.run_resume_post_maintenance(state)
            assert run.call_count == 1 and publish.call_count == 2


def test_pending_inbox_publishes_deferred_parent_without_scanning():
    from unittest.mock import patch
    import ingest_common as ic
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "inbox").mkdir()
        (root / "inbox/new.txt").write_text("new source")
        path = root / "cross-domain/ingest-reports/parent.json"
        report = {"files": [], "maintenance": {
            "status": "agent_required", "receipt_path": "temp/inbox-maintenance/old.json",
            "actions": [{"component": "abbreviations"}], "components": {},
        }}
        with patch.dict(sys.modules, {"ingest_inbox": module}), \
                patch.object(ic, "_reconcile_parent_batch_report", return_value=(path, report)), \
                patch.object(module, "run_post_ingest_maintenance") as run, \
                patch.object(module, "publish_maintenance_report", return_value=True) as publish:
            result = ic.run_resume_post_maintenance({"status": "completed", "repo": str(root)})
            assert result["status"] == "deferred"
            assert result["reason"] == "pending_inbox_files" and result["pending_count"] == 1
            assert report["maintenance"]["actions"] == [{"component": "abbreviations"}]
            assert json.loads((root / report["maintenance"]["receipt_path"]).read_text())["status"] == "deferred"
            run.assert_not_called()
            publish.assert_called_once()


def test_meeting_hints_require_compatible_session_identity():
    def hints(left, right):
        return module._relation_hints([(Path(name), "document", name) for name in (left, right)])

    assert not hints("纪要-学术委员会-20261104.docx", "纪要-学术委员会-20261119.docx")
    assert not hints("委员会-会议-第5次.md", "委员会-会议-第6次-修订.md")
    assert not hints("会议纪要-2026年11月4日.md", "会议纪要-2026-11-19-补充.md")
    assert hints("会议纪要-20261104.md", "会议纪要-2026-11-04-补充.md")
    assert hints("项目-合同.md", "项目-合同-盖章.md")


def test_mixed_document_domains_and_explicit_routing():
    with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
        root = Path(directory).resolve()
        inbox = root / "inbox"
        (inbox / "nested").mkdir(parents=True)
        files = {"纪要.md": "第十二届学术（学位）委员会\n第5次会议纪要",
                 "课程教学大纲.md": "课程说明", "商业计划书.md": "市场分析",
                 "专题导言.md": "专题导言", "nested/纪要.md": "材料", "待定.md": "材料"}
        for name, body in files.items():
            (inbox / name).write_text(body, encoding="utf-8")
        for obj, key, value in ((module, "REPO", root), (module, "INBOX", inbox),
                                (module.inbox_plan, "REPO", root)):
            stack.enter_context(patch.object(obj, key, value))
        stack.enter_context(patch.object(module.agent_task, "ingest_backend", return_value="agent"))
        stack.enter_context(patch.object(module.sf, "ensure_index", return_value=None))
        stack.enter_context(patch.object(module.sf, "lookup_exact", return_value=None))
        stack.enter_context(patch.object(module.inbox_state, "find_resumable_transaction", return_value=None))
        stack.enter_context(patch.object(module, "run_post_ingest_maintenance", return_value={"status": "no_action"}))
        plan = module.inbox_plan.build_plan(inbox)
        expected = {"纪要.md": "admin", "课程教学大纲.md": "teaching",
                    "商业计划书.md": "business", "专题导言.md": "academic"}
        assert {x["path"][6:]: x["subproject"] for x in plan["items"] if x["subproject"]} == expected
        calls = {}
        def run(cmd, **kwargs):
            name = cmd[cmd.index("--file") + 1].removeprefix("inbox/")
            calls[name] = cmd[cmd.index("--subproject") + 1]
            if calls[name] == "academic":
                assert cmd[cmd.index("--document-type") + 1] == "editorial"
            return types.SimpleNamespace(stdout='{"status":"completed"}', stderr="", returncode=0)
        stack.enter_context(patch.object(module.subprocess, "run", side_effect=run))
        def invoke(*args):
            with patch.object(sys, "argv", ["ingest_inbox.py", "--run", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                module.main()
            return json.loads(out.getvalue())
        payload = invoke("--subproject-for", "inbox/nested/纪要.md", "teaching")
        assert calls == {**expected, "nested/纪要.md": "teaching"}
        assert payload["status"] == "classification_required"
        assert payload["inbox_remaining"]["by_reason"]["classification_required"] == 1
        assert next(x for x in payload["items"] if x["file"] == "待定.md")["next_action"] == "rerun_with_subproject"
        calls.clear()
        invoke("--subproject", "admin", "--subproject-for", "inbox/纪要.md", "business")
        assert calls == {k: "business" if k == "纪要.md" else "admin" for k in files}
        calls.clear()
        for args in (["inbox/missing.md", "admin"], ["inbox/纪要.md", "private"],
                     ["inbox/纪要.md", "admin", "--subproject-for", "inbox/纪要.md", "teaching"]):
            with contextlib.redirect_stderr(io.StringIO()):
                try:
                    invoke("--subproject-for", *args)
                except SystemExit as exc:
                    assert exc.code == 2
                else:
                    raise AssertionError("invalid route accepted")
        assert not calls


def test_remaining_observation_is_explicit_on_historical_reconciliation():
    with tempfile.TemporaryDirectory() as directory, patch.object(module, "REPO", Path(directory).resolve()):
        root = Path(directory)
        inbox = root / "inbox"
        inbox.mkdir()
        (inbox / ".gitkeep").touch()
        (inbox / "facts-pending.md").touch()
        report_path = root / "cross-domain/ingest-reports/batch.json"
        report_path.parent.mkdir(parents=True)
        first = {"verified": True, "count": 1, "by_reason": {"prepared": 1}}
        report = {"files": [], "inbox_remaining": first, "total": 0, "completed": 0,
                  "failed": 0, "skipped": 0, "maintenance": {"status": "completed"}}
        report_path.write_text(json.dumps(report))
        with patch.object(module.inbox_source_policy, "remaining_summary", side_effect=AssertionError):
            previous = module.reconcile_maintenance_report(report_path)
            assert previous["inbox_remaining"] == first
        checked = module.reconcile_maintenance_report(report_path, check_remaining=True)
        assert checked["initial_inbox_remaining"] == first
        assert checked["inbox_remaining_checked_at"]
        assert checked["inbox_remaining"]["verified"] and checked["inbox_remaining"]["count"] == 0
        (inbox / ".DS_Store").touch()
        repeated = module.reconcile_maintenance_report(report_path, check_remaining=True)
        assert repeated["initial_inbox_remaining"] == first
        assert repeated["inbox_remaining"]["count"] == 1 and (inbox / ".DS_Store").is_file()
        assert json.loads(report_path.read_text())["initial_inbox_remaining"] == first
        del report["inbox_remaining"]
        report_path.write_text(json.dumps(report))
        try:
            module.reconcile_maintenance_report(report_path, check_remaining=True)
        except ValueError as exc:
            assert "whole-inbox" in str(exc)
        else:
            raise AssertionError("single-file report treated as a whole-inbox scan")


def main():
    test_remaining_observation_is_explicit_on_historical_reconciliation()
    test_meeting_hints_require_compatible_session_identity()
    test_mixed_document_domains_and_explicit_routing()
    test_pending_inbox_publishes_deferred_parent_without_scanning()
    test_resume_replaces_uncovered_receipt_and_reuses_covered_publication()
    test_partial_batch_defers_all_maintenance()
    test_maintenance_coverage_tracks_completed_transactions()
    test_abbreviation_tokens_keep_hyphenated_terms_and_context()
    test_result_refs_can_describe_transactions_outside_inbox_state()
    test_agent_output_view_preserves_handoffs_and_compatibility()
    test_maintenance_recovers_quality_omitted_from_legacy_completed_output()
    test_result_entry_preserves_top_level_agent_task()
    test_extract_last_json_ignores_domain_status()
    test_managed_external_file_staging_and_inbox_boundary()
    test_managed_external_file_rejects_symlink_target()
    test_document_dispatch_marks_inbox_entrypoint()
    test_agent_resume_uses_same_document_transaction()
    test_resume_ocr_parameters_only_apply_to_image_document_transaction()
    test_extract_last_json_preserves_top_level_batch_envelope()
    test_scan_inbox_includes_only_nonempty_facts_pending()
    test_facts_pending_run_returns_agent_task_without_raw_write()
    test_agent_run_directly_dispatches_without_importing_dsh()
    test_agent_run_directly_dispatches_without_importing_dsh(fail_publication=True)
    test_api_run_uses_dsh_loop_without_direct_dispatch()
    test_api_run_resumes_unique_same_source_transaction()
    test_agent_low_confidence_classification_is_one_batch_task()
    test_exact_duplicate_cleanup_reverifies_and_writes_receipt()
    test_exact_duplicate_cleanup_refuses_sha_mismatch()
    test_report_counts_separate_duplicates_agent_waits_and_failures()
    test_duplicate_only_report_has_duplicate_terminal_status()
    test_dsi_tool_routes_file_types()
    test_academic_document_classification_gate()
    test_academic_conference_classification_uses_first_h1()
    test_explicit_document_type_forces_complete_agent_dispatch()
    test_abbreviation_todo_binds_field_and_filters_page_identity()
    test_uncertain_scores_request_api_review_without_changing_program_type()
    test_docx_meeting_transcript_keeps_document_extractor_and_explicit_source_kind()
    test_api_classification_review_resolves_uncertain_program_decision()
    test_agent_classification_evidence_allows_pdf_line_wrapping()
    test_plan_ingest_order_versions_last()
    test_map_paper_batch_preserves_identity_in_every_state()
    test_map_paper_batch_results()
    test_map_paper_batch_preserves_bibliographic_review_contract()
    test_auto_resolve_abbr_key_contract()
    test_compact_summary_excludes_graph_diagnostics_and_returns_report_path()
    test_auto_create_hubs_writes_split_handoff()
    test_hub_timeout_is_deferred_and_retryable()
    test_zero_success_skips_global_post_ingest_scans()
    test_maintenance_error_does_not_override_completed_file_status()
    test_compact_maintenance_preserves_backlog_without_overriding_file_status()
    test_compact_hub_backlog_does_not_hide_actions_or_unknown_counts()
    test_people_maintenance_validates_created_and_relinked_pages()
    test_people_maintenance_surfaces_validation_failure()
    test_maintenance_rejects_incomplete_completed_result_envelope()
    test_abbreviation_decisions_require_exact_pending_tokens_and_atomic_todo()
    test_abbreviation_decisions_accept_extracted_tokens_and_reject_malformed_batch()
    test_abbreviation_decisions_close_only_matching_maintenance_action()
    test_ambiguity_reused_only_for_same_evidence()
    test_abbreviation_decisions_cli_closes_linked_maintenance_receipt()
    test_initial_maintenance_publication_and_historical_reconciliation()
    test_initial_maintenance_publication_and_historical_reconciliation(historical=False)
    test_initial_maintenance_publication_and_historical_reconciliation(historical=False, interrupt_publication=True)
    test_split_handoff_reconciliation()
    test_split_handoff_reconciliation(redistribution=True)
    test_split_handoff_reconciliation(preserve_pending=True, redistribution=True)
    test_split_handoff_reconciliation(interrupt_receipt=True, redistribution=True)
    test_split_handoff_reconciliation(preserve_pending=True)
    test_split_handoff_reconciliation(interrupt_receipt=True)
    test_maintenance_publication_rejects_mismatched_state_before_writing()
    test_maintenance_publication_recovers_write_failures()
    test_paper_batch_keeps_preclassified_fingerprint_results()
    test_maintenance_separates_warning_history_from_unresolved_quality()
    test_maintenance_publication_recounts_current_quality()
    print("ingest_inbox dispatch regression: PASS")


if __name__ == "__main__":
    main()
