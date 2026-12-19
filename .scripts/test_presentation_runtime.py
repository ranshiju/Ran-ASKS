#!/usr/bin/env python3
"""Phase-0 contract/probe regression; --render requires the real local toolchain."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import presentation_runtime as probe

REPO = Path(__file__).resolve().parent.parent


def route(*args):
    return subprocess.run([sys.executable, str(REPO / ".scripts/route.py"), *args],
                          cwd=REPO, capture_output=True, text=True)


class CapabilityTests(unittest.TestCase):
    def test_create_profile_is_explicit_and_bounded(self):
        result = route("--capability", "presentation", "--capability-profile", "create")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("profile: create", result.stderr)
        for text in ("当前阶段：1B", "presentation_runtime.py doctor", "presentation_runtime.py smoke",
                     "视觉工作交给独立", "私有来源的敏感性", "presentation_state.py", "整套 PPTX 最终组装",
                     "## 第一页（标题页）制作流程", "## 单篇论文制作方式选择",
                     "teaching_focus", "title_focus", "双线汇合图", "compare-previews", "专业术语", "兴趣点", "连读标题", "视觉主次", "缩小实际预览",
                     "**全自动**", "**先讨论思路，然后一键生成**", "**先讨论思路，然后逐页生成**",
                     "--mode auto|discuss-auto", "选择逐页模式后，一步一页"):
            self.assertIn(text, result.stdout)
        self.assertNotIn("## 持久状态与权威", result.stdout)
        self.assertNotIn("## 最小协议与批准", result.stdout)
        self.assertNotIn("PresentationPlanner", result.stdout)
        listing = route("--list").stdout
        tasks, capabilities = listing.split("按需能力:")
        self.assertNotIn("  presentation:", tasks)
        self.assertIn(
            "presentation: artifact.presentation profiles=citation-redact,create,evidence-check,form-check",
            capabilities,
        )

    def test_unknown_profile_and_mixed_state_are_rejected(self):
        for args in (("--capability", "presentation"),
                     ("--capability", "presentation", "--capability-profile", "template"),
                     ("--task", "research", "--capability", "presentation", "--capability-profile", "create")):
            self.assertNotEqual(route(*args).returncode, 0)

    def test_academic_title_guidance_reaches_the_creator(self):
        result = route("--capability", "presentation", "--capability-profile", "create")
        self.assertEqual(result.returncode, 0, result.stderr)
        start = result.stdout.index("### 学术报告页标题直接点明核心内容")
        guidance = result.stdout[start:result.stdout.index("\n### ", start)]
        for rule in ("新建、复用和修订", "标题不用设问句", "含蓄引导", "概念页", "方法页",
                     "结果页", "证据支持", "按实际页序", "书签", "必要时在标题中点明讲述目的",
                     "连续举例", "引入方法", "跨章节过渡", "建立比较基准", "原题已交代作用时保留",
                     "复用、插页或换序"):
            self.assertIn(rule, guidance)
        self.assertNotIn("标题用简短主题、问题或结论", result.stdout)

    def test_talk_continuity_reaches_creation_route(self):
        result = route("--capability", "presentation", "--capability-profile", "create")
        self.assertEqual(result.returncode, 0, result.stderr)
        start = result.stdout.index("### 让标题连成论证，让结尾回应开场")
        guidance = result.stdout[start:result.stdout.index("\n### ", start)]
        for phrase in ("只读标题", "段与段的交界", "过渡以补足缺失的一步为限", "章节小结与全场总结",
                       "回扣开场", "previous_content", "next_content", "title-outline --pptx"):
            self.assertIn(phrase, guidance)
        self.assertIn("保留文献原图", result.stdout)
        self.assertIn("能复算关键例子", result.stdout)

    def test_literature_resumption_is_delivered_only_with_creation_guidance(self):
        # Exercise the real route/Markdown section selection: keeping a rule in
        # the source document is insufficient if the creator never receives it.
        result = route("--capability", "presentation", "--capability-profile", "create")
        self.assertEqual(result.returncode, 0, result.stderr)
        start = result.stdout.index("### 关键文献缺口与摄入接续")
        end = result.stdout.index("### 减少重复返工的页内工作法", start)
        guidance = result.stdout[start:end]
        for action in ("按论证需求查库", "关键缺口主动提示摄入", "复用授权，调用受管入口",
                       "在原工作上下文保留接续位置", "摄入后回溯并接续", "按证据依赖限定暂停范围"):
            self.assertIn(action, guidance)
        for boundary in ("一次关键词未命中不能证明全库不存在", "报告制作授权不自动包含写库授权",
                         "入库成功不等于已读或论证充分", "普通背景缺失不阻断整份报告",
                         "不重新询问未变化的要求", "不自动触发“PPT证据核查”"):
            self.assertIn(boundary, guidance)
        for profile in ("form-check", "evidence-check", "citation-redact"):
            with self.subTest(profile=profile):
                auxiliary = route("--capability", "presentation", "--capability-profile", profile)
                self.assertEqual(auxiliary.returncode, 0, auxiliary.stderr)
                self.assertNotIn("### 关键文献缺口与摄入接续", auxiliary.stdout)

    def test_plain_write_is_still_available(self):
        result = route("--capability", "write")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("起草工作流", result.stdout)
        self.assertIn("--capability presentation --capability-profile create", result.stdout)

    def test_design_selection_reaches_creator_without_enabling_optional_checks(self):
        result = route("--capability", "presentation", "--capability-profile", "create")
        self.assertEqual(result.returncode, 0, result.stderr)
        start = result.stdout.index("## 模板发现与页面设计选择")
        end = result.stdout.index("## 创作边界", start)
        guidance = result.stdout[start:end]
        for action in ("先定表达任务，再选实现", "slide-library search", "slide-library show",
                       "use --template", "保存简短选择依据", "先检查代表页，再扩展同类页"):
            self.assertIn(action, guidance)
        for boundary in ("沿用有效选择不逐页重复检索", "无合适模板时可原创", "无需新增用户确认",
                         "pagewise仍按原页序", "不自动触发最终三项辅助检查",
                         "不接受这些单页PPTX", "不用机械通过覆盖反馈"):
            self.assertIn(boundary, guidance)
        for profile in ("form-check", "evidence-check", "citation-redact"):
            auxiliary = route("--capability", "presentation", "--capability-profile", profile)
            self.assertEqual(auxiliary.returncode, 0, auxiliary.stderr)
            self.assertNotIn("## 模板发现与页面设计选择", auxiliary.stdout)


class RuntimeTests(unittest.TestCase):
    def test_missing_dependency_is_not_ready(self):
        with patch.object(probe, "_load_pptx", side_effect=probe.RuntimeProbeError("missing fixture")):
            result = probe.doctor()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["dependencies"]["pptx"]["status"], "unavailable")
        self.assertFalse(result["authoring_available"])
        self.assertEqual(result["remote_calls"], 0)

    def test_cli_exit_code_and_dependency_failure_create_no_run(self):
        with patch.object(probe, "doctor", return_value={"status": "unavailable"}), \
             patch.object(probe, "_new_run") as new_run:
            result = probe.smoke()
            self.assertEqual(result["status"], "failed")
            new_run.assert_not_called()
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(probe.main(["smoke"]), 1)
            self.assertEqual(json.loads(output.getvalue())["stage"], "doctor")

    def test_symlink_cache_and_parent_are_rejected(self):
        for component in ("temp", "temp/presentation-runtime"):
            with self.subTest(component=component), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                repo, outside = base / "repo", base / "outside"
                repo.mkdir(); outside.mkdir()
                link = repo / component
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(outside, target_is_directory=True)
                with patch.object(probe, "REPO", repo):
                    with self.assertRaises(probe.RuntimeProbeError):
                        probe._new_run()
                self.assertEqual(list(outside.iterdir()), [])

    def test_failed_generation_has_receipt_and_keeps_old_runs(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(probe, "REPO", Path(tmp).resolve()), \
             patch.object(probe, "doctor", return_value={"status": "ready"}), \
             patch.object(probe, "_make_sample", side_effect=RuntimeError("synthetic failure")), \
             patch.object(probe, "_render_sample") as render:
            first = probe.smoke()
            old = Path(first["receipt"]).read_bytes()
            second = probe.smoke()
            self.assertEqual(first["status"], "failed")
            self.assertEqual(first["stage"], "native_generation")
            self.assertEqual(json.loads(old), first)
            self.assertNotEqual(first["run_dir"], second["run_dir"])
            self.assertEqual(Path(first["receipt"]).read_bytes(), old)
            render.assert_not_called()

    def test_render_failure_does_not_become_visual_pass(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(probe, "REPO", Path(tmp).resolve()), \
             patch.object(probe, "doctor", return_value={"status": "ready"}), \
             patch.object(probe, "_make_sample"), \
             patch.object(probe, "_native_check", return_value={"textboxes": 3}), \
             patch.object(probe, "_render_sample", side_effect=RuntimeError("local render failed")):
            result = probe.smoke()
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["stage"], "local_render")
            self.assertEqual(result["visual_review"], "not_checked")
            self.assertEqual(result["user_approval"], "not_requested")
            self.assertNotIn("artifacts", result)
            self.assertEqual(json.loads(Path(result["receipt"]).read_text()), result)

    def test_probe_does_not_register_model_or_material_inputs(self):
        import ast
        tree = ast.parse(Path(probe.__file__).read_text())
        imports = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imports.update(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertFalse(any(name and name.split(".")[0] in {"dsh", "llm_structured"} for name in imports))
        source = Path(probe.__file__).read_text()
        self.assertNotIn("run_visual_qa(", source)
        self.assertNotIn("load_visual_env(", source)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            probe.main(["smoke", "--input", "private/example.pdf"])


class RealRenderTests(unittest.TestCase):
    def test_native_pptx_pdf_png_roundtrip(self):
        # Never skip: this test is only selected when --render was explicitly requested.
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
            result = probe.smoke()
        self.assertEqual(result["status"], "passed", json.dumps(result, ensure_ascii=False))
        self.assertEqual(result["native_objects"], {
            "textboxes": 3, "shapes": 2, "connectors": 1, "images": 0, "bound_endpoints": 2})
        self.assertEqual(result["render"]["page_count"], 1)
        self.assertEqual(result["render"]["text_roundtrip"], "pass")
        self.assertTrue(result["render"]["observed_pdf_fonts"])
        self.assertEqual(result["visual_review"], "not_checked")
        self.assertEqual(result["user_approval"], "not_requested")
        self.assertFalse(result["authoring_available"])
        for artifact in result["artifacts"].values():
            self.assertEqual(probe._hash(Path(artifact["path"])), artifact["sha256"])
        self.assertEqual(json.loads(Path(result["receipt"]).read_text()), result)
        print(f"\nReal render receipt: {result['receipt']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    suite = unittest.TestSuite()
    for case in (CapabilityTests, RuntimeTests, *([RealRenderTests] if args.render else [])):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    if not args.render:
        print("Real LibreOffice render not executed; use --render to require it.")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
