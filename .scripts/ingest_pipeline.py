"""ingest_pipeline.py — 摄入流程共享驱动器（run_pipeline）。

把 ingest_meeting / ingest_document 两编排器中逐行同构的 run_pipeline
骨架抽出，差异点用 spec 参数化。借鉴 DSH capability seam 思想：
各编排器只声明 provider（step 函数）+ config（行为开关），驱动器统管
调度循环、状态机、修复循环、resume 安全网。

spec 字段：
  script_name            resume_cmd 里的脚本名（如 "ingest_meeting.py"）
  preprocess_label       [3.2] 进度文本
  completion_label_key   完成时打印的 state key（如 "meeting_id"）；None 则不打印
  recovery_limits        typed RecoveryPolicy 各类别在首轮后的恢复次数
  cleanup_after          "validate_graph" / "finalize_tail"：清理 source/extract_dir 的时机
  rollback_fn            validate_graph 失败时的回滚函数；None 则不回滚
  finalize_tail_failure  "warn"（失败仍 completed）/ "hard"（失败→failed）
  steps                  dict：dedup_check/preprocess/write_wiki/validate_wiki/
                         write_slots/validate_semantics/repair_slots/finalize/
                         update_graph/validate_graph/finalize_tail；统一语义 Worker。
                         可另提供 post_commit_projection，在图校验后、完成态前执行
                         可另提供 prepare_unified_handoff(state, errors, handoff_reason)
                         API可选repair_wiki返回repaired/not_applicable/failed，使用原wiki_revision预算

step 签名约定：
  dedup_check(state)->(bool,str); preprocess(state)->(bool,str)
  write_wiki(state)->(bool,str); validate_wiki(state)->list[str]
  write_slots(state)->(bool,str); validate_semantics(state)->(hard,warnings)
  repair_slots(state,warnings)->(bool,str); finalize(state)->(bool,str)
  update_graph(state)->(bool,str); validate_graph(state)->list[str]
  post_commit_projection(state)->(bool,str)
  finalize_tail(state)->(bool,str)
"""
from __future__ import annotations

from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".scripts"))

import inbox_state
import agent_task
import ingest_common as ic
import recovery_policy as rp
import trash_util
import inbox_source_policy


def _resume_cmd(spec, txn_id: str) -> str:
    return f"python3 .scripts/{spec['script_name']} --resume {txn_id}"


def _save(state: dict) -> None:
    inbox_state.save(state["transaction_id"], state)


def _advance(state: dict, target: str, reason: str) -> None:
    inbox_state.advance(state, target, reason=reason)


def _revisionable_protocol_error(message: str) -> bool:
    text = str(message or "").lower()
    return any(marker in text for marker in (
        "缺少 <<<", "missing <<<", "invalid preprocess json",
        "invalid meeting compiler preprocess proposal",
        "invalid meeting-compiler-v1 preprocess proposal",
        "invalid meeting ir json", "invalid meeting-compiler-v2 meeting ir",
        "invalid meeting-compiler-v3 meeting ir", "meeting compiler meeting_ir",
    ))


def run_pipeline(state: dict, spec: dict, progress) -> dict:
    """运行全流程，处理修复循环。progress 为进度打印函数。"""
    steps = {label: ic.timed_ingest_step(step, label)
             for label, step in spec["steps"].items()}
    txn = state["transaction_id"]
    state.setdefault("pipeline_script", spec["script_name"])
    recovery_limits = rp.limits_from_spec(spec)
    rp.ensure_state(state, recovery_limits)
    if state.get("status") == "completed":
        if state.get("cleanup_pending"):
            _finish_cleanup(state, spec, progress)
        return state

    if agent_task.is_prepared(state):
        missing = agent_task.missing_outputs(state, REPO)
        if missing:
            state["errors"] = [f"Agent 暂存产物尚未写入: {path}" for path in missing]
            _save(state)
            return state
        resume_target = state.get("pre_handoff_status") or "write_wiki"
        inbox_state.transition(
            state, resume_target, reason="consume_agent_task",
            allowed_targets={"preprocess", "write_wiki", "write_slots", "finalize", "update_graph",
                             "validate_graph", "post_commit_projection", "finalize_tail", "graph_ready"},
        )
        state["errors"] = []
        _save(state)

    # Migrate legacy meeting transactions that were incorrectly terminalized when
    # the API returned a malformed unified compiler envelope.
    if (state.get("status") == "failed" and spec.get("unified_semantic_worker")
            and any(_revisionable_protocol_error(error) for error in state.get("errors", []))):
        prepare_handoff = steps.get("prepare_unified_handoff")
        errors = [str(error) for error in state.get("errors", [])]
        prepared, prepare_msg = (
            prepare_handoff(state, errors, "legacy_worker_protocol_failure")
            if prepare_handoff else (False, "")
        )
        if prepared:
            if agent_task.is_prepared(state):
                state["pre_handoff_status"] = "write_wiki"
                state["errors"] = errors
                _save(state)
                return state
            inbox_state.transition(
                state, "agent_required", reason="migrate_legacy_protocol_failure",
                allowed_targets={"agent_required"},
            )
            state["pre_handoff_status"] = "write_wiki"
            state["agent_required"] = True
            state["errors"] = errors
            _save(state)
        elif prepare_handoff:
            state["errors"] = [prepare_msg or "统一语义 Worker handoff 准备失败"]
            _save(state)

    # A failed post-finalize transaction may be resumed after the temp artifact is repaired.
    if state.get("status") == "failed" and state.get("resume_from"):
        resume_target = state.get("resume_from")
        inbox_state.transition(state, resume_target, reason="resume_after_post_finalize_failure")
        state.pop("resume_from", None)
        state["errors"] = []
        _save(state)

    # agent 生成结果与手工 semantic 修复使用不同恢复点，避免 slots 交接重跑 wiki。
    if state["status"] == "agent_required":
        resume_cmd = _resume_cmd(spec, txn)
        semantic_path = REPO / state.get("semantic_path", "")
        awaiting_wiki = state.get("_awaiting_agent_wiki", False)
        awaiting_slots = state.get("_awaiting_agent_slots", False)
        awaiting_wiki_slots = state.get("_awaiting_agent_wiki_slots", False)
        if awaiting_wiki or awaiting_slots or awaiting_wiki_slots:
            write_to = REPO / state.get("agent_write_to", "")
            if not write_to.is_file():
                state["errors"] = [f"agent 输出尚未写入: {state.get('agent_write_to', '')}"]
                _save(state)
                return state
            inbox_state.transition(
                state,
                "write_wiki" if awaiting_wiki or awaiting_wiki_slots else "write_slots",
                reason="consume_agent_generation",
            )
            state.pop("agent_required", None)
            state["errors"] = []
        elif semantic_path.is_file():
            validation_errors = ic.validate_before_commit(
                state, steps["validate_semantics"], spec.get("non_blocking_issues", ()),
                spec.get("record_semantic_warnings"),
            )
            if validation_errors:
                ic.handoff_to_agent(state, "恢复前语义槽校验未通过",
                                    steps["validate_semantics"], resume_cmd)
                _save(state)
                return state
            resume_status = state.get("pre_handoff_status", "")
            resume_target = resume_status if resume_status in {
                "finalize", "update_graph", "validate_graph", "post_commit_projection",
                "finalize_tail", "graph_ready"
            } else "finalize"
            inbox_state.transition(state, resume_target, reason="resume_after_semantic_validation")
            state.pop("agent_required", None)
            state["errors"] = []
        else:
            inbox_state.transition(
                state, state.get("pre_handoff_status") or "write_wiki",
                reason="resume_agent_handoff_without_semantic_artifact",
            )
            state.pop("agent_required", None)
            state["errors"] = []
        _save(state)

    # 恢复或手工修复后，落位前全量复验（resume 安全网）
    if state["status"] in {
            "finalize", "update_graph", "validate_graph", "post_commit_projection",
            "finalize_tail", "graph_ready"}:
        validation_errors = ic.validate_before_commit(
            state, steps["validate_semantics"], spec.get("non_blocking_issues", ()),
            spec.get("record_semantic_warnings"),
        )
        if validation_errors:
            ic.handoff_to_agent(state, "恢复前语义槽校验未通过",
                                steps["validate_semantics"], _resume_cmd(spec, txn))
            _save(state)
            return state

    # 3.1 dedup_check
    if state["status"] in ("init", "dedup_check"):
        progress(f"\n{'='*60}", flush=True)
        progress("[3.1] 去重检查：查 graph.db + raw 目录...", flush=True)
        is_dup, msg = steps["dedup_check"](state)
        if is_dup:
            progress(f"  ↳ 已摄入：{msg}", flush=True)
            _advance(state, "duplicate_found", "dedup_match")
            _save(state)
            return state
        progress("  ↳ 未摄入，继续", flush=True)
        _advance(state, "preprocess", "dedup_clear")
        _save(state)

    # 3.2 preprocess
    if state["status"] == "preprocess":
        progress(f"[3.2] {spec['preprocess_label']}...", flush=True, end=" ")
        success, msg = steps["preprocess"](state)
        if not success:
            if agent_task.is_prepared(state):
                _save(state)
                return state
            _advance(state, "failed", "preprocess_failed")
            state["errors"] = [msg]
            _save(state)
            return state
        progress("完成", flush=True)
        _advance(state, "write_wiki", "preprocess_completed")
        _save(state)

    # 3.3-3.6 两阶段循环
    if state["status"] in {"write_wiki", "write_slots"}:
        state.setdefault("wiki_retry", 0)
        state.setdefault("slots_retry", 0)
    while state["status"] in {"write_wiki", "write_slots"}:
        # 第一阶段：写 wiki
        if state["status"] == "write_wiki":
            if state.get("wiki_retry", 0) == 0 and not state.get("wiki_content"):
                progress("\n[3.3a] 生成 wiki...", flush=True)
            elif state.get("wiki_retry", 0) > 0:
                progress(f"\n[3.3a] 撰写 wiki（修订第{state['wiki_retry']}/{recovery_limits['wiki_revision']}次）...", flush=True)
            success, msg = steps["write_wiki"](state)
            if agent_task.is_prepared(state):
                state["pre_handoff_status"] = "write_wiki"
                _save(state)
                return state
            if state.get("agent_required"):
                state["pre_handoff_status"] = "write_wiki"
                _advance(state, "agent_required", "wiki_agent_handoff")
                _save(state)
                return state
            if state.get("type_mismatch"):
                _advance(state, "type_mismatch", "source_type_mismatch")
                state["errors"] = [msg]
                _save(state)
                return state
            if not success:
                state["errors"] = [msg]
                progress(f"  ↳ 失败: {msg}", flush=True)
                if (_revisionable_protocol_error(msg)
                        and rp.consume(state, "wiki_revision", recovery_limits, msg)):
                    state["wiki_errors"] = [str(msg)]
                    state["wiki_content"] = ""
                    if spec.get("unified_semantic_worker"):
                        state["slots_content"] = ""
                        state["compiler_errors"] = [str(msg)]
                    _save(state)
                    continue
                if _revisionable_protocol_error(msg) and spec.get("unified_semantic_worker"):
                    prepare_handoff = steps.get("prepare_unified_handoff")
                    prepared, prepare_msg = (
                        prepare_handoff(
                            state, [str(msg)], "worker_protocol_revision_exhausted",
                        ) if prepare_handoff else (False, "")
                    )
                    if prepared:
                        if not agent_task.is_prepared(state):
                            _advance(state, "agent_required", "wiki_protocol_revision_exhausted")
                            state["agent_required"] = True
                        state["pre_handoff_status"] = "write_wiki"
                        state["errors"] = [str(msg)]
                        _save(state)
                        return state
                    if prepare_handoff:
                        state["errors"] = [prepare_msg or "统一语义 Worker handoff 准备失败"]
                _advance(state, "failed", "wiki_generation_failed")
                _save(state)
                return state
            progress("[3.4] wiki结构校验...", flush=True, end=" ")
            wiki_errors = steps["validate_wiki"](state)
            progress("通过" if not wiki_errors else f"{len(wiki_errors)}个错误", flush=True)
            if wiki_errors:
                state["wiki_errors"] = wiki_errors
                revision_available = rp.consume(
                    state, "wiki_revision", recovery_limits, "; ".join(wiki_errors))
                if (revision_available and "repair_wiki" in steps
                        and agent_task.ingest_backend() == "api"):
                    repair_status, repair_message = steps["repair_wiki"](state, wiki_errors)
                    if repair_status == "repaired":
                        wiki_errors = steps["validate_wiki"](state)
                        state["wiki_errors"] = wiki_errors
                        revision_available = not wiki_errors
                    elif repair_status != "not_applicable":
                        wiki_errors = [*wiki_errors, repair_message or "Wiki 局部修复失败"]
                        revision_available = False
                if wiki_errors and not revision_available:
                    if spec.get("unified_semantic_worker"):
                        prepare_handoff = steps.get("prepare_unified_handoff")
                        if prepare_handoff is None:
                            _advance(state, "failed", "missing_unified_handoff_contract")
                            state["errors"] = [
                                "unified_semantic_worker 缺少 prepare_unified_handoff 契约"
                            ]
                            _save(state)
                            return state
                        prepared, prepare_msg = prepare_handoff(
                            state, wiki_errors, "wiki_revision_budget_exhausted",
                        )
                        if not prepared:
                            _advance(state, "failed", "unified_handoff_prepare_failed")
                            state["errors"] = [prepare_msg or "统一语义 Worker handoff 准备失败"]
                            _save(state)
                            return state
                        if not agent_task.is_prepared(state):
                            _advance(state, "agent_required", "wiki_revision_budget_exhausted")
                            state["agent_required"] = True
                        state["pre_handoff_status"] = "write_wiki"
                        state["errors"] = wiki_errors
                        _save(state)
                        return state
                    wiki_path = Path(state.get("extract_dir", "")) / "wiki.md"
                    _advance(state, "agent_required", "wiki_manual_revision_required")
                    state["pre_handoff_status"] = "write_wiki"
                    state["agent_required"] = True
                    state["_awaiting_agent_wiki"] = True
                    state["agent_write_to"] = str(wiki_path)
                    state["agent_prompt"] = (
                        "API Wiki 已耗尽修订预算。只修复 write_to 现有草稿的下列问题，"
                        "保留已核对的事实内容与 Raw 证据：\n- " + "\n- ".join(wiki_errors)
                    )
                    state["errors"] = wiki_errors
                    _save(state)
                    return state
                if wiki_errors:
                    state["wiki_content"] = ""
                    if spec.get("unified_semantic_worker"):
                        state["slots_content"] = ""
                        state["compiler_errors"] = list(wiki_errors)
                    _save(state)
                    continue
            _advance(state, "write_slots", "wiki_validated")
            _save(state)
        # 第二阶段：写语义槽
        if state.get("slots_retry", 0) == 0:
            progress("[3.3b] 抽取语义槽（续接对话）...", flush=True, end=" ")
        else:
            progress(f"[3.3b] 抽取语义槽（修订第{state['slots_retry']}/{recovery_limits['semantic_revision']}次）...", flush=True, end=" ")
        success, msg = steps["write_slots"](state)
        if agent_task.is_prepared(state):
            state["pre_handoff_status"] = "write_slots"
            _save(state)
            return state
        if state.get("agent_required"):
            state["pre_handoff_status"] = "write_slots"
            _advance(state, "agent_required", "semantic_agent_handoff")
            _save(state)
            return state
        if not success:
            state["errors"] = [msg]
            progress(f"失败: {msg}", flush=True)
            if (_revisionable_protocol_error(msg)
                    and rp.consume(state, "semantic_revision", recovery_limits, msg)):
                state["slots_content"] = ""
                _save(state)
                continue
            _advance(state, "failed", "semantic_generation_failed")
            _save(state)
            return state
        progress("完成", flush=True)
        progress("[3.5] 语义槽格式化...", flush=True, end=" ")
        try:
            ic.step_fill_semantics(state, REPO, spec["normalize_slots"])
            progress("完成", flush=True)
            progress("[3.6] 语义槽校验...", flush=True, end=" ")
            sem_hard, slot_warnings = steps["validate_semantics"](state)
            progress(("通过" if not sem_hard and not slot_warnings
                      else f"{len(sem_hard)}硬错误,{len(slot_warnings)}可修warning"), flush=True)
        except Exception as exc:
            sem_hard = [f"语义槽处理失败: {exc}"]
            slot_warnings = []
            progress(f"异常: {exc}", flush=True)
        _save(state)
        blocking_warnings = [
            warning for warning in slot_warnings
            if ic.is_blocking_warning(warning, spec.get("non_blocking_issues", ()))
        ]
        if not sem_hard and slot_warnings and not blocking_warnings:
            slot_warnings = []
        if not sem_hard and blocking_warnings:
            if not rp.consume(
                    state, "deterministic_repair", recovery_limits,
                    f"blocking_warnings={len(blocking_warnings)}"):
                ic.stop_for_semantic_errors(
                    state, ["deterministic repair budget exhausted"],
                    _resume_cmd(spec, txn), blocking_warnings,
                )
                _save(state)
                return state
            repaired, repair_msg = steps["repair_slots"](state, blocking_warnings)
            if agent_task.is_prepared(state):
                state["pre_handoff_status"] = "write_slots"
                _save(state)
                return state
            if state.get("agent_required"):
                _advance(state, "agent_required", "semantic_repair_handoff")
                _save(state)
                return state
            if repaired:
                progress("  ↳ 修复完成", flush=True)
                slot_warnings = []
            else:
                progress(f"  ↳ 修复未完全: {repair_msg}", flush=True)
        _save(state)
        if not sem_hard and not slot_warnings:
            state["errors"] = []
            _advance(state, "finalize", "semantics_validated")
            _save(state)
            break
        # 结构错误早停
        if sem_hard:
            if rp.consume(
                    state, "semantic_revision", recovery_limits,
                    "; ".join(str(item) for item in sem_hard)):
                state["semantic_hard_retry"] = state["recovery"]["attempts"].get(
                    "semantic_revision", 0)
                state["slots_errors"] = sem_hard
                state["slots_content"] = ""
                state["errors"] = sem_hard
                if spec.get("unified_semantic_worker"):
                    state["wiki_content"] = ""
                    state["compiler_errors"] = list(sem_hard)
                    _advance(state, "write_wiki", "unified_semantic_revision")
                    progress("  ↳ 语义槽硬错误，回到统一语义 Worker 定向重写", flush=True)
                else:
                    _advance(state, "write_slots", "semantic_revision")
                    progress("  ↳ 语义槽硬错误，启动一次受限定向重写", flush=True)
                _save(state)
                continue
            recovered, recovery_msg = ic.try_semantic_recovery(
                state, Path(spec.get("repo") or REPO),
                sem_hard, slot_warnings, steps["validate_semantics"],
                tuple(spec.get("non_blocking_issues", ())),
            )
            if recovered:
                progress("  ↳ bounded semantic recovery 通过复验", flush=True)
                state["errors"] = []
                _advance(state, "finalize", "semantic_recovery_validated")
                _save(state)
                break
            progress(f"  ↳ 语义槽结构错误 {len(sem_hard)} 个，停止重复生成并交接修复", flush=True)
            ic.stop_for_semantic_errors(state, sem_hard,
                _resume_cmd(spec, txn), slot_warnings)
            state["semantic_recovery_message"] = recovery_msg
            _save(state)
            return state
        # A failed bounded repair changes strategy to specialist/manual handoff.
        ic.stop_for_semantic_errors(
            state, [repair_msg or "semantic repair did not resolve blocking warnings"],
            _resume_cmd(spec, txn), slot_warnings,
        )
        _save(state)
        return state

    # 落位
    if state["status"] == "finalize":
        progress("\n[落位] 原子复制 raw/wiki 到最终目录...", flush=True, end=" ")
        success, msg = steps["finalize"](state)
        if not success:
            _advance(state, "failed", "finalize_failed")
            state["errors"] = [msg]
            _save(state)
            return state
        progress("完成", flush=True)
        _advance(state, "update_graph", "artifacts_finalized")
        _save(state)

    # 3.7 update_graph
    if state["status"] in ("update_graph", "graph_ready"):
        progress("[3.7] 写图边（graph_ingest）...", flush=True, end=" ")
        success, msg = steps["update_graph"](state)
        if not success:
            _advance(state, "failed", "graph_update_failed")
            if spec.get("rollback_fn"):
                rolled = spec["rollback_fn"](state)
                state["resume_from"] = "finalize"
                state["errors"] = [msg, f"已回滚落位: {', '.join(rolled)}"]
            elif spec.get("retry_graph_with_clean"):
                state["resume_from"] = "graph_ready"
                state["reingest"] = True
                state["errors"] = [msg]
            else:
                state["resume_from"] = "graph_ready"
                state["errors"] = [msg]
            _save(state)
            return state
        report = state.get("graph_report", {})
        progress(f"完成（{report.get('edges_added', '?')}条边）", flush=True)
        _advance(state, "validate_graph", "graph_updated")
        _save(state)

    # 3.8 validate_graph
    if state["status"] == "validate_graph":
        progress("[3.8] 图校验（ingest_check --graph）...", flush=True, end=" ")
        graph_errors = steps["validate_graph"](state)
        if graph_errors:
            progress(f"{len(graph_errors)}个错误", flush=True)
            if spec.get("rollback_fn"):
                rolled = spec["rollback_fn"](state)
                _advance(state, "failed", "graph_validation_failed_with_rollback")
                state["resume_from"] = "finalize"
                state["errors"] = graph_errors + [f"已回滚落位: {', '.join(rolled)}"]
            else:
                _advance(state, "failed", "graph_validation_failed")
                state["errors"] = graph_errors
                if spec.get("retry_graph_with_clean"):
                    state["resume_from"] = "graph_ready"
                    state["reingest"] = True
                else:
                    state["resume_from"] = "validate_graph"
            _save(state)
            return state
        progress("PASS", flush=True)
        _advance(
            state,
            "post_commit_projection" if steps.get("post_commit_projection") else "finalize_tail",
            "graph_validated",
        )
        _save(state)

    # 3.9 optional same-transaction post-commit projection
    if state["status"] == "post_commit_projection":
        progress("[3.9] 同步项目投影...", flush=True, end=" ")
        projection_ok, projection_msg = steps["post_commit_projection"](state)
        if not projection_ok:
            progress(f"失败: {projection_msg}", flush=True)
            _advance(state, "failed", "post_commit_projection_failed")
            state["resume_from"] = "post_commit_projection"
            state["errors"] = [projection_msg]
            _save(state)
            return state
        progress("完成", flush=True)
        state["errors"] = []
        _advance(state, "finalize_tail", "post_commit_projection_completed")
        _save(state)

    # 3.10 finalize_tail
    if state["status"] == "finalize_tail":
        progress("[3.10] 收尾（log/index/派生同步）...", flush=True, end=" ")
        tail_ok, tail_msg = steps["finalize_tail"](state)
        if not tail_ok:
            if spec.get("finalize_tail_failure") == "hard":
                progress(f"失败: {tail_msg}", flush=True)
                _advance(state, "failed", "finalize_tail_failed")
                state["errors"] = [tail_msg]
                _save(state)
                return state
            progress(f"WARN: {tail_msg}", flush=True)
            state.setdefault("warnings", []).append(tail_msg)
        else:
            progress("完成", flush=True)
        completion_errors = ic.validate_completion(state, REPO)
        if completion_errors:
            progress(f"完成校验失败: {len(completion_errors)}个错误", flush=True)
            _advance(state, "failed", "completion_validation_failed")
            state["errors"] = completion_errors
            _save(state)
            return state
        _advance(state, "completed", "completion_validated")
        state["cleanup_pending"] = spec.get("cleanup_after") in {"validate_graph", "finalize_tail"}
        _save(state)
        if state["cleanup_pending"]:
            _finish_cleanup(state, spec, progress)
        label = ""
        if spec.get("completion_label_key"):
            label = state.get(spec["completion_label_key"], "")
        progress(f"\n{'='*60}\n✅ 摄入完成: {label}", flush=True)

    return state


def _finish_cleanup(state: dict, spec: dict, progress) -> None:
    try:
        _cleanup_sources(state, spec.get("skip_source_cleanup_if"))
    except Exception as exc:
        state["cleanup_pending"] = True
        state["cleanup_error"] = str(exc)[:500]
        warning = {"issue": "source_cleanup_pending", "detail": "摄入已提交，来源清理失败；resume 只重试清理"}
        if warning not in state.setdefault("quality_warnings", []):
            state["quality_warnings"].append(warning)
        progress("WARN: 摄入已提交，清理待重试: " + state["cleanup_error"], flush=True)
    else:
        state["cleanup_pending"] = False
        state.pop("cleanup_error", None)
        state["quality_warnings"] = [warning for warning in state.get("quality_warnings", [])
                                     if warning.get("issue") != "source_cleanup_pending"]
    _save(state)


def _cleanup_sources(state: dict, skip_source_if: str | None = None) -> None:
    """清理 inbox 源 + 临时提取目录（移入废纸篓，可恢复）。

    skip_source_if：state key，truthy 时跳过 source 清理（paper from_raw 场景）。
    """
    if not (skip_source_if and state.get(skip_source_if)):
        source_path = REPO / state["source"]
        if source_path.is_file() and not inbox_source_policy.is_retained(REPO, source_path):
            trash_util.trash_path(source_path)
            inbox_source_policy.prune_empty_directories(REPO, source_path.parents)
    extract_dir = REPO / state["extract_dir"]
    if extract_dir.exists():
        trash_util.trash_path(extract_dir)
