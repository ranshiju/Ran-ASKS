#!/usr/bin/env python3
"""wg.py — ASKS 横向能力面：跨功能、回合中可调的轻量统一入口。

设计目标（借鉴 DSH 能力面思想，本土化，非运行时插件）：
- 统一调用面：所有能力同一入口、同一 JSON envelope，agent 记一套约定
- 可组合：写作/研究中可任意组合能力，不必"切换任务"（解痛点：跨功能调用差）
- 自描述溯源：每个能力返回带 sources，可接 read-raw 核验事实
- 渐进披露：默认只返回导航/关联层，省 token；要深挖用 read-section / read-raw

底层全部复用现有脚本（query_graph.py / wiki_locator.py / cv.py /
workspace_state.py / research_memory.py / query_actions.py / source_locator.py），本文件只做薄包统一。

输出 envelope（stdout 一行 JSON）:
  {"ok": bool, "action": str, "result": ..., "sources": [...],
   "status": str, "error": ""}
  status ∈ ok | empty | error

用法:
  wg.py lookup <term>
  wg.py neighbors <page> [--depth N]
  wg.py relations <page> [--predicate P]
  wg.py hub-of <page>
  wg.py read-section <page> <section>
  wg.py read-raw <locator>              # 精确 locator：path#标题 / #L5-L8 / #page-2-3
  wg.py recall <project>
  wg.py remember <project> --title "..." --intent <intent> [--content "..." | --stdin] [--tags a,b]
  wg.py workspace recall <workspace>
  wg.py workspace item add <workspace> --title "..." --state active --next-action "..."
  wg.py cv status --workspace <workspace>
  wg.py cv render <edition> --workspace <workspace>
  wg.py ingest <file> --subproject admin [--allow-remote-ocr]
  wg.py ingest --resume <transaction-id>
  wg.py task inspect <transaction-id>
  wg.py task status <transaction-id>
  wg.py task next <transaction-id>
  wg.py task verify <transaction-id>
  wg.py task advance <transaction-id>
  wg.py task run <transaction-id> --task-command check|commit|resume|refresh|read
  wg.py abbr <term>
  wg.py frontier ask "<academic question>"
  wg.py frontier list
  wg.py frontier show <ID>
  wg.py frontier answer <ID>
  wg.py functions list
  wg.py functions show knowledge.query
  wg.py functions resolve knowledge.query --caller main_agent --backend agent
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / ".scripts"
sys.path.insert(0, str(SCRIPTS))

import source_locator as sl
import wiki_locator as wl
import graph_lib as gl
import query_actions as qa
import function_registry as fr
import agent_task
from platform_compat import configure_stdio, run_python
import inbox_state

RAW_PREVIEW_CHARS = qa.RAW_PREVIEW_CHARS


def envelope(action, result, sources=None, status="ok", error="", ok=None):
    if ok is None:
        ok = status != "error"
    out = {
        "ok": ok,
        "action": action,
        "result": result,
        "sources": sources or [],
        "status": status,
        "error": error,
    }
    import artifact_usage
    usage = artifact_usage.for_action(action, ok=ok is True and not error, content=result)
    if usage:
        out["usage"] = usage
    print(json.dumps(out, ensure_ascii=False))
    return 0


def run_script(args: list[str], **kw) -> tuple[int, str, str]:
    p = run_python(args, capture_output=True, **kw)
    return p.returncode, p.stdout, p.stderr


def extract_last_json(text: str) -> dict:
    decoder = json.JSONDecoder()
    best = None
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and not text[index + end:].strip():
            best = value
    return best or {}


def query_graph_json(cmd: str, pos_args: list[str], opts: list[str] | None = None) -> dict:
    args = [sys.executable, str(SCRIPTS / "query_graph.py"), cmd, *pos_args, "--json",
            "--db", str(qa.query_db_path())]
    if opts:
        args.extend(opts)
    rc, out, err = run_script(args)
    if rc != 0:
        return {"_error": (err or out).strip()[:500]}
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return {"_error": f"非 JSON 输出: {out[:300]}",
                "_raw": out[:500]}
    if isinstance(data, dict) and data.get("error"):
        return {"_error": str(data["error"])[:500]}
    return data


def resolve_page_path(page: str) -> Path | None:
    return sl.resolve_path(page)


def collect_sources_from_edges(obj: dict) -> list[str]:
    srcs = []
    for edge in obj.get("edges", []) if isinstance(obj, dict) else []:
        s = edge.get("source") if isinstance(edge, dict) else None
        if s and s not in srcs:
            srcs.append(s)
    return srcs


def cmd_lookup(args):
    opts = ["--include-deprecated"] if getattr(args, "include_deprecated", False) else []
    res = query_graph_json("search", [args.term], opts)
    if "_error" in res:
        return envelope("lookup", None, status="error", error=res["_error"])
    hits = res.get("nodes") or res.get("results") or []
    if not hits:
        return envelope("lookup", [], status="empty", error="无命中")
    return envelope("lookup", hits, sources=[], status="ok")


def cmd_neighbors(args):
    opts = ["--depth", str(args.depth)]
    for name in ("max_nodes", "max_edges", "max_scanned_rows", "top_k"):
        value = getattr(args, name, None)
        if value is not None:
            opts += ["--" + name.replace("_", "-"), str(value)]
    res = query_graph_json("neighbors", [args.page], opts)
    if "_error" in res:
        return envelope("neighbors", None, status="error", error=res["_error"])
    srcs = collect_sources_from_edges(res)
    return envelope("neighbors", res, sources=srcs, status="ok")


def cmd_relations(args):
    opts = ["--predicate", args.predicate] if args.predicate else []
    res = query_graph_json("relations", [args.page], opts)
    if "_error" in res:
        return envelope("relations", None, status="error", error=res["_error"])
    srcs = collect_sources_from_edges(res)
    return envelope("relations", res, sources=srcs, status="ok")


def cmd_hub_of(args):
    res = query_graph_json("hub_of", [args.page])
    if "_error" in res:
        return envelope("hub-of", None, status="error", error=res["_error"])
    return envelope("hub-of", res, sources=[], status="ok")


def cmd_abbr(args):
    opts = ["--include-deprecated"] if getattr(args, "include_deprecated", False) else []
    res = query_graph_json("search", [args.term], opts)
    if "_error" in res:
        return envelope("abbr", None, status="error", error=res["_error"])
    nodes = res.get("nodes", [])
    if not nodes:
        return envelope("abbr", {"term": args.term, "matches": []},
                        status="empty", ok=False,
                        error=f"未找到缩写: {args.term}")
    return envelope("abbr", {"term": args.term, "matches": nodes},
                    sources=[node.get("path", "") for node in nodes if node.get("path")],
                    status="ok")


def cmd_read_section(args):
    try:
        if args.with_context:
            result = qa.wiki_context_data(
                args.page, args.section or "", args.profile, args.topk
            )
            sources = result["wiki"]["raw_citations"]
        else:
            result = qa.read_wiki_data(args.page, args.section or "")
            sources = result["raw_citations"]
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return envelope("read-section", None, status="error", error=str(exc))
    return envelope("read-section", result,
                    sources=sources, status="ok")


def cmd_project_search(args):
    text, _ = qa.project_search(args.query, args.scope, args.lead, str(args.topk))
    return envelope("project-search", json.loads(text))


def cmd_project_read(args):
    text, _ = qa.project_read(args.ref)
    return envelope("project-read", json.loads(text))


def cmd_hybrid_recall(args):
    text, _tokens = qa.hybrid_recall(args.query, args.intent, args.domain, str(args.topk),
                                    include_deprecated=args.include_deprecated,
                                    subjects=getattr(args, "subjects", None))
    if text.startswith("[ERROR"):
        return envelope("hybrid-recall", None, status="error", error=text)
    return envelope("hybrid-recall", json.loads(text), status="ok")


def cmd_read_raw(args):
    raw = args.locator
    access = qa.evidence.current()
    if access.limited:
        excerpt = access.read(REPO, raw, RAW_PREVIEW_CHARS)
        return envelope("read-raw", excerpt, sources=[raw], status="ok")
    path_part, loc = sl.split_locator(raw)
    if not path_part:
        path_part = raw
    target = sl.resolve_path(path_part)
    if target is None:
        return envelope("read-raw", {"locator": raw}, status="error",
                        error=f"raw 路径未解析: {path_part}")
    qa.check_original_path(target)
    requested_rel = str(target.resolve().relative_to(REPO)) if target.is_absolute() else str(target)
    if not loc or loc == "全篇":
        return envelope("read-raw", {"locator": raw, "path": requested_rel}, status="error",
                        error="read-raw 需要精确 locator（标题、Lx-Ly 或 page-x-y）；不向 LLM 返回全文")
    companion_binding = sl.companion_binding_for_target(target)
    if companion_binding and companion_binding["status"] == "invalid":
        return envelope(
            "read-raw", {"locator": raw, "path": requested_rel,
                         "companion_binding": companion_binding}, status="error", ok=False,
            error="companion 与原件绑定失效，须重新生成后再查询",
        )
    source_target, read_target = sl.evidence_targets(target, loc)
    qa.check_original_path(source_target)
    qa.check_original_path(read_target)
    source_rel = str(source_target.resolve().relative_to(REPO))
    read_rel = str(read_target.resolve().relative_to(REPO))
    status = sl.locator_status(loc, read_target)
    result = {"locator": raw, "path": source_rel, "source_path": source_rel,
              "read_path": read_rel, "evidence_locator": f"{read_rel}#{loc}", "section": loc,
              "locator_status": status,
              "companion_binding": companion_binding,
              "is_binary": source_target.suffix.lower() in sl.BINARY_SUFFIXES}
    if status == "missing":
        return envelope("read-raw", result, sources=[source_rel], status="empty", ok=False,
                        error=f"locator '{loc}' 在 {read_rel} 中未找到")
    seg = sl.read_locator_text(read_target, loc)
    if seg is None:
        return envelope("read-raw", result, sources=[source_rel], status="empty", ok=False,
                        error=f"locator '{loc}' 已验证但无法精确截取；未返回全文")
    if len(seg) > RAW_PREVIEW_CHARS:
        result["read_size"] = sl.read_size_guidance(f"{read_rel}#{loc}", seg, RAW_PREVIEW_CHARS)
        return envelope("read-raw", result, sources=[source_rel], status="error", ok=False,
                        error=f"locator '{loc}' 命中 {len(seg)} 字符，上限 {RAW_PREVIEW_CHARS}；"
                              "范围过大，请细化 locator。可选择read_size.suggested_reads再读取；"
                              "候选未读，未返回半截内容")
    result["text"] = seg
    return envelope("read-raw", result, sources=[source_rel], status="ok")


def cmd_recall(args):
    rc, out, err = run_script([sys.executable, str(SCRIPTS / "research_memory.py"),
                               "recall", args.project])
    if rc != 0:
        return envelope("recall", None, status="error",
                        error=(err or out).strip()[:300])
    return envelope("recall", {"project": args.project, "text": out.strip()},
                    sources=[], status="ok")


def cmd_source_search(args):
    result = qa.execute("source_search", {"query": args.query, "domain": args.domain, "topk": str(args.topk),
                         "source_id": getattr(args, "source_id", ""), "retrieval": getattr(args, "retrieval", "lexical")})
    if not result["ok"]:
        return envelope("source-search", None, status="error", error=result["error"])
    return envelope("source-search", json.loads(result["text"]), status="ok")


def cmd_source_outline(args):
    result = qa.execute("source_outline", {"source_id": args.source_id, "query": args.query,
                       "start_line": str(args.start_line), "limit": str(args.limit),
                       "include_sections": getattr(args, "include_sections", False)})
    return envelope("source-outline", json.loads(result["text"]) if result["ok"] else None,
                    status="ok" if result["ok"] else "error", error=result.get("error", ""))


def cmd_ingest(args):
    pasted = getattr(args, "stdin", False)
    keep_source = getattr(args, "keep_source", False)
    if sum(bool(value) for value in (args.file, args.resume, pasted)) != 1:
        return envelope("ingest", None, status="error",
                        error="必须且只能提供一个 file、--stdin 或 --resume")
    as_document = getattr(args, "as_document", False)
    if as_document and (not args.file or Path(args.file).suffix.lower() != ".pdf" or args.subproject == "academic"):
        return envelope("ingest", None, status="error", error="--as-document 需要单个 PDF 和非学术域")
    if keep_source and not args.file:
        return envelope("ingest", None, status="error", error="--keep-source 只能用于文件附件")
    command = [sys.executable, str(SCRIPTS / "ingest_inbox.py"), "--run"]
    profile = getattr(args, "profile", "legacy")
    if profile == "source-first":
        if (pasted or args.subproject != "academic" or args.name or args.document_type
                or args.ocr_result or args.allow_remote_ocr or getattr(args, "allow_remote_ppt", False)):
            return envelope("ingest", None, status="error",
                            error="source-first 只支持 academic PDF/MD/TXT 文件或 S-ID 恢复；不支持旧分类、改名或 OCR 参数")
        command.extend(["--profile", profile])
        command.extend(["--knowledge", getattr(args, "knowledge", "skip")])
        if getattr(args, "strategy", "survey") != "survey":
            if args.knowledge not in {"agent", "api"}:
                return envelope("ingest", None, status="error", error="--strategy selective 需要 --knowledge agent|api")
            command.extend(["--strategy", args.strategy])
        if getattr(args, "focus", ""):
            if args.knowledge not in {"agent", "api"}:
                return envelope("ingest", None, status="error", error="--focus 需要 --knowledge agent|api")
            command.extend(["--focus", args.focus])
    elif any(getattr(args, k, False) for k in ("reuse_parse", "refresh_parse", "allow_paddleocr", "focus")) or getattr(args, "knowledge", "skip") != "skip" or getattr(args, "strategy", "survey") != "survey":
        return envelope("ingest", None, status="error", error="来源解析/知识整理参数需要 --profile source-first")
    if getattr(args, "reuse_parse", None):
        command.extend(["--reuse-parse", args.reuse_parse])
    for flag in ("refresh_parse", "allow_paddleocr"):
        if getattr(args, flag, False):
            command.append("--" + flag.replace("_", "-"))
    input_options = {}
    if args.resume:
        command.extend(["--resume", args.resume])
    elif pasted:
        command.extend(["--stdin", "--subproject", args.subproject])
        if args.name:
            command.extend(["--import-name", args.name])
        if args.document_type:
            command.extend(["--document-type", args.document_type])
        input_options["input"] = sys.stdin.buffer.read()
    else:
        supplied = Path(args.file).expanduser()
        source = supplied.absolute() if keep_source or profile == "source-first" else supplied.resolve()
        try:
            rel = source.relative_to(REPO)
        except ValueError:
            rel = None
        if not keep_source and rel is not None and rel.parts and rel.parts[0] == "inbox":
            command.extend(["--file", str(rel)])
        else:
            command.extend(["--import-file", str(source)])
            if keep_source:
                command.append("--keep-source")
            if args.name:
                command.extend(["--import-name", args.name])
        command.extend(["--subproject", args.subproject])
        if args.document_type:
            command.extend(["--document-type", args.document_type])
    if as_document:
        command.append("--as-document")
    if args.ocr_result:
        command.extend(["--ocr-result", args.ocr_result])
    if getattr(args, "allow_remote_ppt", False):
        command.append("--allow-remote-ppt")
    if args.allow_remote_ocr:
        command.append("--allow-remote-ocr")
    rc, out, err = run_script(command, cwd=REPO, **input_options)
    result = extract_last_json(out)
    if not result:
        return envelope("ingest", None, status="error",
                        error=(err or out or "摄入入口未返回 JSON").strip()[:500])
    sources = []
    for item in result.get("files", []) if isinstance(result.get("files"), list) else []:
        for key in ("raw_dir", "wiki_path", "source_path"):
            if item.get(key) and item[key] not in sources:
                sources.append(item[key])
    for key in ("raw_dir", "wiki_path", "source_path"):
        if result.get(key) and result[key] not in sources:
            sources.append(result[key])
    failed = result.get("status") in {"failed", "validation_error", "backend_mismatch"}
    knowledge_error = result.get("knowledge_error") if profile == "source-first" else None
    if profile == "source-first" and (rc != 0 or result.get("error") or knowledge_error):
        failed = True
    if failed and (rc != 0 or knowledge_error):
        return envelope("ingest", result, sources=sources, status="error",
                        error=(f"知识整理失败（来源状态见 result）：{knowledge_error}" if knowledge_error else
                               str(result.get("errors") or result.get("error") or "摄入失败"))[:500])
    return envelope("ingest", result, sources=sources, status="ok")


def cmd_knowledge_query(args):
    action = "knowledge_search" if args.cmd == "ku-search" else "knowledge_read"
    inputs = {"query": args.query, "domain": args.domain, "topk": str(args.topk), "retrieval": getattr(args, "retrieval", "lexical")} if action == "knowledge_search" else {"unit_id": args.unit_id}
    result = qa.execute(action, inputs, subproject=getattr(args, "domain", "academic"))
    return envelope(args.cmd, json.loads(result["text"]) if result["ok"] else None,
                    status="ok" if result["ok"] else "error", error=result["error"])


def cmd_knowledge(args):
    import knowledge_compile as kc
    try:
        if (args.target or args.source_locators or args.comparison_ids) and args.knowledge_action not in {"prepare", "run"}:
            raise ValueError("--target/--source-locator/--compare-with are only valid for prepare or run")
        if args.paper and args.knowledge_action != "attribution-impact":
            raise ValueError("--paper is only valid for attribution-impact")
        if args.knowledge_action.startswith("attribution-"):
            import claim_attribution as ca
            apply = args.knowledge_action == "attribution-apply"
            if apply != (args.reviewed_sha256 is not None):
                raise ValueError("--reviewed-sha256 is required only for attribution-apply")
            with qa.query_scope("academic"):
                if args.knowledge_action == "attribution-impact":
                    result = ca.impact(REPO, [args.identifier, *args.paper], qa.paper_section_version)
                    return envelope("knowledge", result, status="ok" if result["complete"] else "partial")
                patch = None if args.knowledge_action == "attribution-check" else ca.parse_json(sys.stdin.read(256001))
                result = ca.manage(REPO, args.identifier, qa.read_wiki_data, patch=patch, reviewed=args.reviewed_sha256)
        elif args.reviewed_sha256 is not None:
            raise ValueError("--reviewed-sha256 is only valid for attribution-apply")
        elif args.knowledge_action == "prepare":
            result = kc.prepare(args.identifier, repo=REPO, focus=args.focus, refresh=args.refresh,
                                target=args.target, source_locators=args.source_locators, comparison_ids=args.comparison_ids,
                                strategy=getattr(args, "strategy", "survey"))
        elif args.knowledge_action == "run":
            from knowledge_compile_api import run
            result = run(args.identifier, repo=REPO, focus=args.focus, refresh=args.refresh, retry=args.retry,
                         target=args.target, source_locators=args.source_locators, comparison_ids=args.comparison_ids,
                         strategy=getattr(args, "strategy", "survey"))
        elif args.knowledge_action == "show":
            state, packet = kc.load_job(REPO, args.identifier)
            result = {"state": state, "packet": packet}
        elif args.knowledge_action == "rebuild-index":
            import knowledge_store as ks
            result = ks.rebuild_index(repo=REPO)
        else:
            result = getattr(kc, args.knowledge_action)(args.identifier, repo=REPO)
        failed = result.get("status") == "failed" or result.get("ready") is False
        return envelope("knowledge", result, status="error" if failed else "ok",
                        error=str(result.get("error") or "") if failed else "")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        return envelope("knowledge", None, status="error", error=str(exc))


def _task_execution_payload(execution: dict) -> dict:
    parsed = extract_last_json(execution.get("stdout", ""))
    return {
        "action": execution["action"],
        "returncode": execution["returncode"],
        "command": execution["command"],
        "environment_overrides": execution["environment_overrides"],
        "result": parsed,
        "error": "" if parsed else (execution.get("stderr") or execution.get("stdout") or "受管 action 未返回 JSON").strip()[:500],
    }


def _run_task_action(state: dict, action: str) -> dict:
    return _task_execution_payload(agent_task.run_action(state, action, REPO))


def _load_host_task(transaction_id: str) -> dict | None:
    if transaction_id.startswith("KJ-"):
        import knowledge_compile
        return knowledge_compile.host_state(transaction_id, repo=REPO)
    return inbox_state.load(transaction_id)


def _host_task_view(state: dict) -> dict:
    view = agent_task.control_view(state, REPO)
    if state.get("schema") == "knowledge-job-v1":
        view.update(source_id=state["source_id"], executor=state["executor"],
                    results=state.get("results", {}), unresolved=state.get("unresolved", []))
        if state["status"] == "partial":
            # Pending scope is not an instruction to reapply already committed work.
            view["next_action"] = "review_partial"
    return view


def cmd_task(args):
    """Expose one content-agnostic host loop for persisted Agent tasks."""
    try:
        if args.transaction_id.startswith("KJ-") and args.task_action in {"status", "next"}:
            import knowledge_compile
            job, _ = knowledge_compile.load_job(REPO, args.transaction_id)
            if job["executor"] != "agent":
                result = {key: job.get(key) for key in
                          ("schema", "job_id", "source_id", "executor", "status", "results", "unresolved", "error")}
                result["next_action"] = "none" if job["status"] == "completed" else "inspect_api_job"
                result["read_command"] = f"python3 .scripts/wg.py knowledge show {job['job_id']}"
                return envelope(f"task.{args.task_action}", result)
        state = _load_host_task(args.transaction_id)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        return envelope(f"task.{args.task_action}", None, status="error", error=str(exc))
    if not state:
        return envelope(
            f"task.{args.task_action}", None, status="error",
            error=f"事务不存在: {args.transaction_id}",
        )
    knowledge_job = state.get("schema") == "knowledge-job-v1"
    if knowledge_job and args.task_action in {"status", "next"}:
        return envelope(f"task.{args.task_action}", _host_task_view(state))
    if args.task_action == "status":
        return envelope("task.status", inbox_state.operation_view(state, REPO))
    if args.task_action == "verify":
        if knowledge_job:
            return envelope("task.verify", None, status="error",
                            error="KJ 任务不使用摄入最终回执校验；用 knowledge check 检查 Delta，并按知识读取结果核验依据")
        receipt = inbox_state.verify_receipt(state, REPO)
        if receipt["status"] == "PASS":
            return envelope("task.verify", receipt)
        return envelope(
            "task.verify", receipt,
            status="empty" if receipt["status"] == "INCOMPLETE" else "error",
            ok=False,
            error=str(receipt.get("error") or "事务尚未形成可验证的最终回执"),
        )
    if args.task_action == "next":
        operation = inbox_state.operation_view(state, REPO)
        result = {
            "schema": "ingest-next-action-v1",
            "transaction_id": operation["transaction_id"],
            "workflow_status": operation["workflow_status"],
            "internal_status": operation["internal_status"],
            "next_action": operation["next_action"],
            "allowed_actions": operation["allowed_actions"],
            "artifact_refs": operation["artifact_refs"],
        }
        if isinstance(state.get("agent_task"), dict):
            try:
                control = agent_task.control_view(state, REPO)
            except ValueError as exc:
                return envelope("task.next", result, status="error", error=str(exc))
            result["next_action"] = control["next_action"]
            result["missing_outputs"] = control["missing_outputs"]
        return envelope("task.next", result)
    try:
        view = _host_task_view(state)
    except ValueError as exc:
        return envelope(f"task.{args.task_action}", None, status="error", error=str(exc))
    if args.task_action == "inspect":
        return envelope("task.inspect", view)
    if view["workflow_status"] in {"completed", "failed"}:
        return envelope(f"task.{args.task_action}", {"control": view, "executions": []})
    reading_only = args.task_action == "run" and args.task_command == "read"
    if view["missing_outputs"] and not reading_only:
        return envelope(
            f"task.{args.task_action}", {"control": view, "executions": []},
            status="empty", ok=False,
            error="请先写完 task.outputs 中的 required 暂存产物",
        )

    commands = (view["task"].get("commands") or {})
    executions = []
    try:
        if args.task_action == "advance":
            if "check" in commands:
                checked = _run_task_action(state, "check")
                executions.append(checked)
                checked_result = checked.get("result") or {}
                ready = (
                    checked_result.get("workflow_status") == "ready_to_commit"
                    or checked_result.get("status") == "ready_to_commit"
                )
                if not ready or checked["returncode"] != 0:
                    return envelope("task.advance", {
                        "control": view, "executions": executions,
                        "next_action": "repair_outputs" if checked_result else "inspect_error",
                    }, status="ok" if checked_result else "error",
                    error=checked.get("error", ""))
                if "commit" in commands:
                    executions.append(_run_task_action(state, "commit"))
            elif "resume" in commands:
                executions.append(_run_task_action(state, "resume"))
            elif "commit" in commands:
                executions.append(_run_task_action(state, "commit"))
            else:
                return envelope("task.advance", {"control": view, "executions": []},
                                status="error", error="任务未声明可推进的受管 action")
        else:
            action = args.task_command
            if action == "read":
                executions.append(_run_task_action(state, "read"))
            else:
                executions.append(_run_task_action(state, action))
    except ValueError as exc:
        return envelope(f"task.{args.task_action}", {
            "control": view, "executions": executions,
        }, status="error", error=str(exc))

    try:
        refreshed = _load_host_task(args.transaction_id) or state
        refreshed_view = _host_task_view(refreshed)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        return envelope(f"task.{args.task_action}", {"executions": executions},
                        status="error", error=str(exc))
    last = executions[-1] if executions else {}
    failed = last.get("returncode", 0) != 0 or bool(last.get("error"))
    last_result = last.get("result") or {}
    if (state.get("job_id", "").startswith("KJ-") and last.get("returncode") == 1
            and last_result.get("status") == "partial" and not last.get("error")
            and not last_result.get("error")
            and all(op.get("status") in {"saved", "deferred"}
                    for op in last_result.get("results", {}).values())):
        # knowledge CLI uses 1 for incomplete scope too; the job remains
        # resumable and the original process outcome stays in executions.
        failed = False
    failure_error = last.get("error") or last_result.get("error") or (
        "受管操作未完成；具体状态和失败原因见 executions.result" if failed else "")
    return envelope(
        f"task.{args.task_action}",
        {"control": refreshed_view, "executions": executions},
        status="error" if failed else "ok",
        error=failure_error if failed else "",
    )


def cmd_remember(args):
    if args.stdin:
        content = sys.stdin.read()
    else:
        content = args.content or ""
    cmd = [sys.executable, str(SCRIPTS / "research_memory.py"), "add",
           args.project, "--title", args.title, "--intent", args.intent]
    if content:
        cmd += ["--content", content]
    if args.tags:
        cmd += ["--tags", args.tags]
    rc, out, err = run_script(cmd)
    if rc != 0:
        return envelope("remember", None, status="error",
                        error=(err or out).strip()[:300])
    return envelope("remember", {"project": args.project, "output": out.strip()},
                    sources=[], status="ok")


def cmd_oral(args):
    import oral_exam
    parsed = oral_exam.build_parser().parse_args(args.oral_args)
    result = oral_exam.run(parsed)
    return envelope("oral", result, status="ok" if result.get("ok") else "error", ok=result.get("ok", True))


def cmd_retention(args):
    import workspace_retention
    return envelope("retention", workspace_retention.command(args.retention_args))


def cmd_checkpoint(args):
    """Shared storage CLI; preserve its nonzero failure status."""
    config_args = ["--config", args.checkpoint_config] if args.checkpoint_config else []
    rc, out, err = run_script([sys.executable, str(SCRIPTS / "workspace_checkpoint.py"),
                               *config_args, *args.checkpoint_args])
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        result = {"ok": rc == 0, "text": out, "error": err.strip()}
    ok = rc == 0 and result.get("ok", True)
    envelope("checkpoint", result, status="ok" if ok else "error", ok=ok,
             error="" if ok else result.get("error", err.strip()))
    return 0 if ok else 1


def cmd_workspace(args):
    """Generic workspace-state thin wrapper; the target script owns its schema."""
    command = [sys.executable, str(SCRIPTS / "workspace_state.py"), *args.workspace_args]
    rc, out, err = run_script(command)
    if rc != 0:
        try:
            diagnostic = json.loads(out)
        except json.JSONDecodeError:
            diagnostic = None
        if isinstance(diagnostic, dict) and diagnostic.get("ok") is False:
            return envelope("workspace", {"command": args.workspace_args, "output": diagnostic},
                            sources=[], status="error", ok=False,
                            error="workspace doctor reported errors")
        return envelope("workspace", None, status="error",
                        error=(err or out).strip()[:500])
    output = out.strip()
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        result = {"text": output}
    ok = result.get("ok") if isinstance(result, dict) and "ok" in result else True
    return envelope("workspace", {"command": args.workspace_args, "output": result},
                    sources=[], status="ok" if ok else "error", ok=ok,
                    error="" if ok else "workspace doctor reported errors")


def cmd_library_or_graph(args):
    """Expose deterministic functions through the standard WG result envelope."""
    if args.cmd == 'public-knowledge':
        script, forwarded = 'public_knowledge.py', args.edition_args
        if forwarded[:1] == ['serve']:
            return envelope(args.cmd, None, status='error', ok=False,
                            error='Use python3 .scripts/public_knowledge.py serve <edition> for an interactive preview.')
    elif args.cmd == 'slide-library':
        script, forwarded = 'slide_library.py', args.library_args
    elif args.cmd == 'presentation-asset':
        script, forwarded = 'presentation_asset.py', args.asset_args
    else:
        script, forwarded = 'graph_visualize.py', []
        for field in ('output','graph','atlas','node','query','radius','max_nodes','max_edges','predicates','types','dpi'):
            value = getattr(args, field, None)
            if value is not None:
                forwarded.extend(['--'+field.replace('_','-'), str(value)])
        forwarded.extend('--'+field for field in ('html','sim','open') if getattr(args,field,False))
    rc,out,err = run_script([sys.executable,str(SCRIPTS/script),*forwarded])
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        return envelope(args.cmd, None, status='error', error=(err or out or 'No JSON result').strip()[:500])
    failed = rc != 0 or (isinstance(result,dict) and result.get('status') == 'error')
    sources = []
    if isinstance(result,dict):
        sources = list(result.get('sources', []))
        sources.extend(result[k] for k in ('source','manifest') if isinstance(result.get(k),str))
    return envelope(args.cmd,result,sources=sources,status='error' if failed else 'ok',ok=not failed,
                    error=(result.get('error') or err.strip())[:500] if failed and isinstance(result,dict) else '')


def cmd_cv(args):
    """Thin wrapper around the deterministic CV workspace function."""
    command = [sys.executable, str(SCRIPTS / "cv.py"), *args.cv_args]
    rc, out, err = run_script(command)
    try:
        result = json.loads(out.strip())
    except json.JSONDecodeError:
        return envelope("cv", None, status="error",
                        error=(err or out or "cv.py returned no JSON").strip()[:500])
    sources = [value for key in ("source", "manifest", "artifact")
               if isinstance((value := result.get(key)), str) and value]
    failed = rc != 0 or result.get("status") in {"error", "blocked"}
    return envelope("cv", {"command": args.cv_args, "output": result},
                    sources=sources, status="error" if failed else "ok", ok=not failed,
                    error=(result.get("error") or err.strip())[:500] if failed else "")


def cmd_frontier(args):
    """Frontier 薄包；主逻辑和准入契约只定义在 frontier.py。"""
    cmd = [sys.executable, str(SCRIPTS / "frontier.py"), args.frontier_cmd]
    if args.frontier_cmd == "ask":
        cmd += ["--question", args.question, "--topk", str(args.topk)]
        if args.no_ai:
            cmd.append("--no-ai")
    elif args.frontier_cmd in {"show", "answer", "refresh", "review", "add-entry"}:
        cmd.append(args.record_id)
        if args.frontier_cmd in {"answer", "refresh"} and args.no_ai:
            cmd.append("--no-ai")
        elif args.frontier_cmd == "review":
            cmd += ["--status", args.status, "--reviewer", args.reviewer]
        elif args.frontier_cmd == "add-entry":
            cmd += ["--kind", args.kind, "--content", args.content,
                    "--origin", args.origin, "--epistemic", args.epistemic]
            for evidence in args.evidence or []:
                cmd += ["--evidence", evidence]
    elif args.frontier_cmd == "list":
        if args.kind:
            cmd += ["--kind", args.kind]
        if args.status:
            cmd += ["--status", args.status]
        if args.all:
            cmd.append("--all")
    elif args.frontier_cmd == "search":
        cmd.append(args.query)
    elif args.frontier_cmd == "capture-paper":
        cmd += [args.page, "--limit", str(args.limit)]
        if args.no_answer:
            cmd.append("--no-answer")
    rc, out, err = run_script(cmd)
    if rc != 0:
        return envelope("frontier", None, status="error", error=(err or out).strip()[:500])
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        return envelope("frontier", None, status="error", error=f"Frontier 非 JSON 输出: {out[:300]}")
    sources = result.get("raw_evidence", []) if isinstance(result, dict) else []
    return envelope("frontier", result, sources=sources,
                    status="empty" if isinstance(result, dict) and result.get("count") == 0 else "ok")


def cmd_extension(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "local_extension.py"), *args.extension_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        result = {"output": output}
    failed = code != 0 or (isinstance(result, dict) and result.get("ok") is False)
    return envelope("extension", result, status="error" if failed else "ok",
                    error=(error or (result.get("error", "") if isinstance(result, dict) else "")) if failed else "")


def cmd_functions(args):
    """Expose catalog discovery and policy resolution, never generic execution."""
    if args.functions_cmd == "list":
        result = fr.catalog(
            audience=args.audience,
            kind=args.kind,
            include_internal=args.include_internal,
        )
    elif args.functions_cmd == "show":
        result = fr.show(args.function_id)
    elif args.functions_cmd == "resolve":
        result = fr.resolve(
            args.function_id,
            caller=args.caller,
            backend=args.backend,
            state=args.state,
        )
    else:
        errors = fr.validate_runtime() if args.runtime else fr.validate_registry()
        result = {
            "schema": "function-registry-validation-v1",
            "status": "error" if errors else "ok",
            "errors": errors,
        }
        if errors:
            return envelope(
                "functions", result,
                sources=[str(fr.REGISTRY_PATH.relative_to(REPO))],
                status="error", error="; ".join(errors),
            )
    return envelope(
        "functions", result,
        sources=[str(fr.REGISTRY_PATH.relative_to(REPO))],
    )


def cmd_code_run(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "code_run.py"), *args.run_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("code-run", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or not result.get("ok", False)
    return envelope("code-run", result, sources=[], status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_code_library(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "code_library.py"), *args.library_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("code-library", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or not result.get("ok", False)
    return envelope("code-library", result, sources=result.get("sources", []),
                    status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_science_exhibit(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "science_exhibit.py"), *args.exhibit_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("science-exhibit", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or result.get("status") == "error"
    return envelope("science-exhibit", result, status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_project_prep(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "project_prep.py"), *args.prep_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("project-prep", None, status="error", error=(error or output).strip()[:500])
    return envelope("project-prep", result, status="error" if code else "ok",
                    ok=not code, error=result.get("error", ""))


def cmd_author_works(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "author_works.py"), *args.author_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("author-works", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or not result.get("ok", False)
    return envelope("author-works", result, status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_citing_papers(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "citing_papers.py"), *args.citing_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("citing-papers", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or not result.get("ok", False)
    return envelope("citing-papers", result, status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_paper_impact(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "paper_impact.py"), *args.impact_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("paper-impact", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or not result.get("ok", False)
    return envelope("paper-impact", result, status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_review(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "review.py"), *args.review_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("review", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or result.get("status") == "error"
    return envelope("review", result, status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def cmd_extract_data(args):
    code, output, error = run_script([sys.executable, str(SCRIPTS / "extract_data.py"), *args.extract_args])
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        return envelope("extract-data", None, status="error", error=(error or output).strip()[:500])
    failed = code != 0 or result.get("status") == "error"
    return envelope("extract-data", result, sources=[result["source_path"]] if result.get("source_path") else [],
                    status="error" if failed else "ok", ok=not failed,
                    error=result.get("error", error.strip())[:500] if failed else "")


def build_parser():
    ap = argparse.ArgumentParser(prog="wg.py", description="ASKS 能力面")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("lookup", help="关键词查节点（导航层）")
    p.add_argument("--include-deprecated", action="store_true", help="显式历史查询时包含废弃页")
    p.add_argument("term"); p.set_defaults(func=cmd_lookup)

    p = sub.add_parser("neighbors", help="节点关联召回 BFS")
    p.add_argument("page"); p.add_argument("--depth", type=int, default=2)
    for name in ("max-nodes", "max-edges", "max-scanned-rows", "top-k"):
        p.add_argument("--" + name, type=int, default=None)
    p.set_defaults(func=cmd_neighbors)

    p = sub.add_parser("relations", help="节点关系边（可按谓词）")
    p.add_argument("page"); p.add_argument("--predicate", default="")
    p.set_defaults(func=cmd_relations)

    p = sub.add_parser("hub-of", help="页所属 Hub")
    p.add_argument("page"); p.set_defaults(func=cmd_hub_of)

    p = sub.add_parser("abbr", help="缩写解析（导航层）")
    p.add_argument("--include-deprecated", action="store_true", help="显式历史查询时包含废弃页")
    p.add_argument("term"); p.set_defaults(func=cmd_abbr)

    p = sub.add_parser("read-section", help="按 heading slug 读 wiki 页及该节 Raw 引用")
    p.add_argument("page", help="wiki 路径，亦可直接写 page.md#heading-slug")
    p.add_argument("section", nargs="?", default="", help="heading 标题或 slug")
    p.add_argument("--with-context", action="store_true", help="动态附加受限 Graph 上下文")
    p.add_argument("--profile", default="explanation",
                   choices=("fact", "relation", "explanation", "exploration", "lineage"))
    p.add_argument("--topk", type=int, default=12)
    p.set_defaults(func=cmd_read_section)

    p = sub.add_parser("hybrid-recall", help="联合发现 Source、KU、Question 与 Wiki/Graph，返回分类型读取入口")
    p.add_argument("query")
    p.add_argument("--subject", dest="subjects", action="append", help="显式关注主体，可重复至多3次；完整问题保留在query")
    p.add_argument("--intent", default="exploration",
                   choices=("fact", "relation", "explanation", "exploration", "lineage"))
    p.add_argument("--domain", default="", choices=("", "academic", "admin", "teaching", "business", "private"))
    p.add_argument("--topk", type=int, default=8)
    p.add_argument("--include-deprecated", action="store_true", help="仅显式历史版本查询时包含废弃页")
    p.set_defaults(func=cmd_hybrid_recall)

    p = sub.add_parser("read-raw", help="按 locator 读 raw 片段溯源核验")
    p.add_argument("locator"); p.set_defaults(func=cmd_read_raw)

    p = sub.add_parser("source-search", help="检索 source-first 来源全文并返回可直接读取的 Raw locator")
    p.add_argument("--source-id", default="", help="先限定已知Source，再检索正文")
    p.add_argument("--retrieval", choices=("lexical", "hybrid"), default="lexical", help="hybrid显式使用查询embedding与已建来源向量；缺覆盖会披露")
    p.add_argument("query")
    p.add_argument("--domain", default="academic")
    p.add_argument("--topk", type=int, default=5)
    p.set_defaults(func=cmd_source_search)

    p = sub.add_parser("source-outline", help="定位已知Source的原文章节与表图题注；目录仍需read-raw核验")
    p.add_argument("source_id"); p.add_argument("--query", default="", help="原文标签的字面子串，留空列目录")
    p.add_argument("--start-line", type=int, default=1); p.add_argument("--limit", type=int, default=40)
    p.add_argument("--include-sections", action="store_true", help="按需附完整Markdown节边界/大小及8000字符内的可选读取入口")
    p.set_defaults(func=cmd_source_outline)

    p = sub.add_parser("ku-search", help="检索 Statement KU 和原生 Frontier Question")
    p.add_argument("query"); p.add_argument("--domain", default="academic")
    p.add_argument("--topk", type=int, default=5)
    p.add_argument("--retrieval", choices=("lexical", "hybrid"), default="lexical", help="hybrid显式查询已有Statement向量；Question仍为词汇检索")
    p.set_defaults(func=cmd_knowledge_query)
    p = sub.add_parser("ku-read", help="读取 KU 当前表述与来源依据")
    p.add_argument("unit_id"); p.add_argument("--domain", default="academic"); p.set_defaults(func=cmd_knowledge_query)
    p = sub.add_parser("knowledge", help="Source-first 知识任务：prepare 为宿主 Agent，run 为显式 API")
    p.add_argument("knowledge_action", choices=("prepare", "run", "show", "check", "apply", "expand", "rebuild-index",
                                                  "attribution-check", "attribution-plan", "attribution-apply",
                                                  "attribution-impact"))
    p.add_argument("--paper", action="append", default=[], help="attribution-impact 额外检查的论文导读路径，可重复")
    p.add_argument("--reviewed-sha256", help="分项归属提交须匹配当前预览摘要，补丁经标准输入传入")
    p.add_argument("identifier", nargs="?", default="")
    p.add_argument("--focus", default=""); p.add_argument("--refresh", action="store_true")
    p.add_argument("--strategy", choices=("survey", "selective"), default="survey")
    p.add_argument("--target", help="维护已定位的 Statement KU；须同时指定 source-locator")
    p.add_argument("--source-locator", action="append", dest="source_locators",
                   help="完整装入当前 Source 所选解析的明确行范围，最多五段；不带 target 时由调用方先比对旧知识")
    p.add_argument("--compare-with", action="append", dest="comparison_ids",
                   help="显式选片时只读比较已定位的 KU/Q，最多五个；不授权修改旧知识")
    p.add_argument("--retry", action="store_true"); p.set_defaults(func=cmd_knowledge)

    p = sub.add_parser("recall", help="研究记忆恢复")
    p.add_argument("project"); p.set_defaults(func=cmd_recall)

    p = sub.add_parser("ingest", help="统一 inbox 摄入入口；外部附件受管暂存后进入同一管线")
    p.add_argument("file", nargs="?", help="inbox 文件或仓库外附件路径")
    p.add_argument("--profile", choices=("legacy", "source-first"), default="legacy")
    p.add_argument("--knowledge", choices=("skip", "none", "agent", "api"), default="skip",
                   help="skip 暂缓整理；none 仅保存来源；agent/api 提取可复用知识")
    p.add_argument("--focus", default="", help="source-first agent/api: 本次知识整理用途")
    p.add_argument("--strategy", choices=("survey", "selective"), default="survey",
                   help="source-first agent/api: survey 现有供料；selective 精简首包及有界补读")
    p.add_argument("--reuse-parse", default="", help="source-first: 复用含同字节 paper.pdf/paper.md 的受管解析目录")
    p.add_argument("--refresh-parse", action="store_true", help="source-first: 按当前配置选择解析版本；默认固定复用已选版本")
    p.add_argument("--allow-paddleocr", action="store_true", help="source-first: 允许已启用的 PaddleOCR 在 MinerU 失败时接续")
    p.add_argument("--stdin", action="store_true", help="从 stdin 原样摄入粘贴正文")
    p.add_argument("--keep-source", action="store_true", help="对话附件复制摄入，原件不移动、不修改、不删除")
    p.add_argument("--resume", default="", help="恢复既有摄入事务")
    p.add_argument("--name", default="", help="外部附件进入 inbox 时使用的文件名")
    p.add_argument("--subproject", default="academic",
                   choices=("academic", "admin", "teaching", "business"))
    p.add_argument("--as-document", action="store_true", help="按指定非学术域的普通文档接收单个 PDF")
    p.add_argument("--document-type", default="",
                   choices=("", "editorial", "academic-reference", "conference-summary"))
    p.add_argument("--ocr-result", default="", help="已有源绑定 OCR JSON 回执")
    p.add_argument("--allow-remote-ppt", action="store_true", help="显式授权所选PPTX的API内容识读")
    p.add_argument("--allow-remote-ocr", action="store_true",
                   help="显式授权单张图片上传 GLM OCR API")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("task", help="摄入事务及 KJ 知识任务的跨 Agent 状态与受管推进入口")
    p.add_argument(
        "task_action",
        choices=("inspect", "status", "next", "verify", "advance", "run"),
    )
    p.add_argument("transaction_id")
    p.add_argument("--task-command", default="read",
                   choices=("read", "check", "commit", "resume", "refresh"),
                   help="task run 时执行任务显式声明的受管 action")
    p.set_defaults(func=cmd_task)

    p = sub.add_parser("remember", help="研究记忆沉淀")
    p.add_argument("project"); p.add_argument("--title", required=True)
    p.add_argument("--intent", required=True)
    p.add_argument("--content", default="")
    p.add_argument("--stdin", action="store_true")
    p.add_argument("--tags", default="")
    p.set_defaults(func=cmd_remember)

    p = sub.add_parser("retention", help="工作区盘点、退役清单、系统回收站与内容恢复")
    p.add_argument("retention_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_retention)

    p = sub.add_parser("checkpoint", help="群晖外工作副本：保存检查点与校验恢复")
    p.add_argument("--config", dest="checkpoint_config")
    p.add_argument("checkpoint_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_checkpoint)

    p = sub.add_parser("project-search", help="按项目归并本地材料命中，增量更新导航索引")
    p.add_argument("query")
    p.add_argument("--scope", default="", help="projects/ 下的项目或分类")
    p.add_argument("--lead", default="", help="牵头单位全称，保留待核候选")
    p.add_argument("--topk", default=5, type=int)
    p.set_defaults(func=cmd_project_search)

    p = sub.add_parser("project-read", help="按检索结果回读当前版本材料片段")
    p.add_argument("ref")
    p.set_defaults(func=cmd_project_read)

    p = sub.add_parser("workspace", help="通用持续工作区：事项、记忆与投影")
    p.add_argument("workspace_args", nargs=argparse.REMAINDER,
                   help="传给 workspace_state.py 的子命令与参数")
    p.set_defaults(func=cmd_workspace)

    p = sub.add_parser("oral", help="智能口试：准备方案、显式状态、完整记录和受管 Agent/API 回合")
    p.add_argument("oral_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_oral)

    p = sub.add_parser("cv", help="简历状态、校验、日期版本生成与差异比较")
    p.add_argument("cv_args", nargs=argparse.REMAINDER,
                   help="传给 cv.py 的子命令与参数")
    p.set_defaults(func=cmd_cv)

    p = sub.add_parser("frontier", help="研究前沿 Question/Trajectory")
    frontier_sub = p.add_subparsers(dest="frontier_cmd", required=True)

    fp = frontier_sub.add_parser("ask", help="用户学术问题先查库再进入 Frontier")
    fp.add_argument("question"); fp.add_argument("--topk", type=int, default=6)
    fp.add_argument("--no-ai", action="store_true"); fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("list", help="列出 triaged/active Frontier 对象")
    fp.add_argument("--kind", choices=("question", "trajectory"), default="")
    fp.add_argument("--status", default=""); fp.add_argument("--all", action="store_true")
    fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("search", help="检索 Frontier")
    fp.add_argument("query"); fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("show", help="读取 Frontier 对象")
    fp.add_argument("record_id"); fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("answer", help="在当前知识库内尝试回答 Question Page")
    fp.add_argument("record_id"); fp.add_argument("--no-ai", action="store_true")
    fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("review", help="人工确认 Frontier 状态")
    fp.add_argument("record_id"); fp.add_argument("--status", required=True)
    fp.add_argument("--reviewer", default="user"); fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("refresh", help="基于当前知识库刷新 Question Page 回答")
    fp.add_argument("record_id"); fp.add_argument("--no-ai", action="store_true")
    fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("add-entry", help="追加思路、答案或验证条目")
    fp.add_argument("record_id"); fp.add_argument("--kind", required=True)
    fp.add_argument("--content", required=True); fp.add_argument("--origin", default="user_proposed")
    fp.add_argument("--epistemic", default="untested"); fp.add_argument("--evidence", action="append")
    fp.set_defaults(func=cmd_frontier)

    fp = frontier_sub.add_parser("capture-paper", help="从论文 Raw 捕获作者明示问题")
    fp.add_argument("page"); fp.add_argument("--limit", type=int, default=3)
    fp.add_argument("--no-answer", action="store_true")
    fp.set_defaults(func=cmd_frontier)

    p = sub.add_parser('slide-library', help='PPT模板管理与复用')
    p.add_argument('library_args', nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_library_or_graph)
    p = sub.add_parser('presentation-asset', help='PPT局部素材制作、收藏、检索、参数化复用和原生插入')
    p.add_argument('asset_args', nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_library_or_graph)
    p = sub.add_parser("science-exhibit", help="论文到公众科普展板：源绑定创作、局部修订与本地草稿导出")
    p.add_argument("exhibit_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_science_exhibit)
    p = sub.add_parser("public-knowledge", help="独立线上知识系统的书目盘点、快照生成与离线查询")
    p.add_argument("edition_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_library_or_graph)
    p = sub.add_parser("project-prep", help="项目准备，核对材料、按需补充、凝练项目题目与核心科学问题")
    p.add_argument("prep_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_project_prep)
    p = sub.add_parser("author-works", help="按作者完整枚举库内成果候选、Raw证据、重复组和分类统计")
    p.add_argument("author_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_author_works)
    p = sub.add_parser("citing-papers", help="独立获取、保存、更新和导出指定论文的施引文献题录")
    p.add_argument("citing_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_citing_papers)
    p = sub.add_parser("paper-impact", help="单篇论文施引文献、人物/期刊优选、摄入建议与第三方评价证据")
    p.add_argument("impact_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_paper_impact)
    p = sub.add_parser("review", help="独立建议型审阅：准备任务、接收反馈和报告，不改稿或作内容门禁")
    p.add_argument("review_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_review)
    p = sub.add_parser("extract-data", help="离线图片曲线/散点数据提取：准备、校准检查与数字化")
    p.add_argument("extract_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_extract_data)
    p = sub.add_parser("code-library", help="科研代码能力元图：只读检索、关系上下文与精确证据读取")
    p.add_argument("library_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_code_library)
    p = sub.add_parser("code-run", help="显式固定 CPU 检查与只读运行回执；不是通用执行器")
    p.add_argument("run_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_code_run)
    import graph_visualize
    p = sub.add_parser('graph-visualize', parents=[graph_visualize.parser(add_help=False)],
                       help='按主题或节点生成有向知识图及来源清单')
    p.set_defaults(func=cmd_library_or_graph)

    p = sub.add_parser("extension", help="已安装本地扩展：静态发现、规范定位与显式执行")
    p.add_argument("extension_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_extension)

    p = sub.add_parser("functions", help="统一功能、持续工作和调用策略目录")
    functions_sub = p.add_subparsers(dest="functions_cmd", required=True)

    fp = functions_sub.add_parser("list", help="列出功能")
    fp.add_argument("--audience", choices=sorted(fr.VALID_AUDIENCE), default="")
    fp.add_argument("--kind", choices=sorted(fr.VALID_KINDS), default="")
    fp.add_argument("--include-internal", action="store_true")
    fp.set_defaults(func=cmd_functions)

    fp = functions_sub.add_parser("show", help="查看一个 canonical 功能")
    fp.add_argument("function_id")
    fp.set_defaults(func=cmd_functions)

    fp = functions_sub.add_parser("resolve", help="按调用者、后端和持续工作类型解析可用入口")
    fp.add_argument("function_id")
    fp.add_argument("--caller", required=True, choices=sorted(fr.VALID_CALLERS))
    fp.add_argument("--backend", required=True, choices=sorted(fr.VALID_BACKENDS))
    fp.add_argument("--state", default="", help="持续工作类型 ID（兼容参数名）")
    fp.set_defaults(func=cmd_functions)

    fp = functions_sub.add_parser("validate", help="校验功能注册表")
    fp.add_argument("--runtime", action="store_true")
    fp.set_defaults(func=cmd_functions)

    for name in ("lookup", "neighbors", "relations", "hub-of", "abbr", "read-section", "hybrid-recall", "read-raw"):
        sub.choices[name].add_argument("--subproject", default="",
            choices=("public", "academic", "admin", "teaching", "business", "private"),
            help="查询存储范围；private 仅访问隔离子库，空值按明确路径推断，否则使用公共库")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        if hasattr(args, "subproject") and args.cmd in {
                "lookup", "neighbors", "relations", "hub-of", "abbr", "read-section", "hybrid-recall", "read-raw"}:
            paths = [getattr(args, key, "") for key in ("page", "locator")]
            scope = qa.scope_for(args.subproject or getattr(args, "domain", ""), *paths)
            with qa.query_scope(scope):
                access = qa.evidence.current()
                if not access.workspace and args.cmd not in {"hybrid-recall", "read-raw"}:
                    raise ValueError("restricted: workspace not authorized")
                for path in paths:
                    if path and not (access.limited and args.cmd == "read-raw"):
                        qa.check_path_scope(path)
                return args.func(args)
        return args.func(args)
    except Exception as e:
        return envelope(args.cmd, None, status="error",
                        error=f"{type(e).__name__}: {str(e)[:300]}")


if __name__ == "__main__":
    configure_stdio()
    sys.exit(main())
