#!/usr/bin/env python3
"""Regression checks for manifest-governed public release construction."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from unittest.mock import patch

import fitz
import open_source_release as release


REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".scripts/open_source_release.py"


def run(*args: str, expected: int = 0) -> subprocess.CompletedProcess:
    result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=REPO, text=True,
                            capture_output=True)
    assert result.returncode == expected, result.stdout + result.stderr
    return result


def check_version_preparation() -> None:
    assert release.next_version("0.4.9", "patch") == "0.4.10"
    assert release.next_version("0.4.9", "minor") == "0.5.0"
    assert release.next_version("0.4.9", "major") == "1.0.0"
    for version, level in [("01.2.3", "patch"), ("1.2", "minor"), ("1.2.3", "auto")]:
        try:
            release.next_version(version, level)
        except ValueError:
            pass
        else:
            raise AssertionError((version, level))
    with tempfile.TemporaryDirectory() as temporary:
        repository = Path(temporary)
        version_path = repository / "VERSION"
        changelog = repository / "public-CHANGELOG.md"
        mirror = repository / "CHANGELOG.md"
        original = (
            "# Changelog\n\n## [Unreleased]\n\n### Highlights\n\n- Image OCR.\n\n"
            "### 主要更新\n\n- 新增图片文字识别。\n\n"
            "## [0.4.0] - 2026-09-04\n\n- Earlier work.\n"
        )
        version_path.write_text("0.4.0\n", encoding="utf-8")
        changelog.write_text(original, encoding="utf-8")
        mirror.write_text("old mirror\n", encoding="utf-8")
        manifest = {"public_assets": {"CHANGELOG.md": changelog.name}}
        with patch.object(release, "REPO", repository), patch.object(release, "VERSION_PATH", version_path), patch.object(release, "load_manifest", return_value=manifest):
            arguments = {
                "level": "minor", "reason": "Compatible image ingestion capability",
                "reason_zh": "新增向后兼容的图片摄入能力", "from_version": "0.4.0",
                "release_date": "2026-09-08",
            }
            snapshot = {item: item.read_bytes() for item in (version_path, changelog, mirror)}
            planned = release.prepare_version(**arguments)
            assert planned["status"] == "planned" and planned["to"] == "0.5.0"
            assert all(item.read_bytes() == content for item, content in snapshot.items())
            for changes in [
                {"reason": " "}, {"reason": "two\nlines"}, {"reason_zh": " "},
                {"reason_zh": "English only"}, {"release_date": "invalid"},
            ]:
                try:
                    release.prepare_version(**(arguments | changes), apply=True)
                except ValueError:
                    pass
                else:
                    raise AssertionError(changes)
                assert all(item.read_bytes() == content for item, content in snapshot.items())
            for invalid in [
                "# Changelog\n",
                "## [Unreleased]\n\n### Highlights\n\n- English only.\n",
                "## [Unreleased]\n\n### 主要更新\n\n- 只有中文。\n",
                original + "\n## [0.5.0]\n",
            ]:
                changelog.write_text(invalid, encoding="utf-8")
                try:
                    release.prepare_version(**arguments, apply=True)
                except ValueError:
                    pass
                else:
                    raise AssertionError(invalid)
                assert version_path.read_bytes() == snapshot[version_path]
                assert mirror.read_bytes() == snapshot[mirror]
            changelog.write_text(original, encoding="utf-8")
            original_write = Path.write_text

            def fail_mirror(target, *args, **kwargs):
                if target == mirror:
                    raise OSError("injected write failure")
                return original_write(target, *args, **kwargs)

            with patch.object(Path, "write_text", fail_mirror):
                try:
                    release.prepare_version(**arguments, apply=True)
                except OSError:
                    pass
                else:
                    raise AssertionError("expected rollback")
            assert all(item.read_bytes() == content for item, content in snapshot.items())
            applied = release.prepare_version(**arguments, apply=True)
            assert applied["status"] == "applied"
            assert version_path.read_text() == "0.5.0\n"
            assert mirror.read_bytes() == changelog.read_bytes()
            updated = changelog.read_text()
            assert "## [Unreleased]\n\n## [0.5.0] - 2026-09-08" in updated
            assert "- MINOR: Compatible image ingestion capability" in updated
            assert "- MINOR（中文）：新增向后兼容的图片摄入能力" in updated
            assert "- Image OCR." in updated and "- Earlier work." in updated
            assert "[Unreleased]: https://github.com/ranshiju/Ran-ASKS/compare/v0.5.0...HEAD" in updated
            assert "[0.5.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.5.0" in updated
            try:
                release.prepare_version(**arguments, apply=True)
            except ValueError as error:
                assert "do not bump twice" in str(error)
            else:
                raise AssertionError("duplicate bump accepted")


def check_version_progression() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        repository = Path(temporary)

        def git(*arguments):
            return subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True, text=True)

        assert release.git_publication_diff(repository) == (set(), None)
        git("init", "-q")
        git("config", "user.name", "release-test")
        git("config", "user.email", "release-test@example.invalid")
        assert release.git_publication_diff(repository) == (set(), None)
        version_path = repository / "VERSION"
        version_path.write_text("0.4.0\n")
        git("add", "-A")
        git("commit", "-qm", "baseline")
        assert release.git_publication_diff(repository) == (set(), None)
        (repository / "README.md").write_text("New capability\n")
        changes, base = release.git_publication_diff(repository)
        assert changes == {"README.md"} and base == "HEAD"
        for candidate in ["0.4.0", "0.3.9"]:
            assert release.version_progression_errors(repository, candidate, changes, base)
        assert not release.version_progression_errors(repository, "0.5.0", changes, base)
        version_path.write_text("0.5.0\n")
        git("add", "-A")
        changes, base = release.git_publication_diff(repository)
        assert changes == {"VERSION", "README.md"} and base == "HEAD"
        git("commit", "-qm", "new capability")
        changes, base = release.git_publication_diff(repository)
        assert changes == {"VERSION", "README.md"} and base == "HEAD^"
        assert not release.version_progression_errors(repository, "0.5.0", changes, base)
        for candidate in ["0.4.0", "0.3.9"]:
            assert release.version_progression_errors(repository, candidate, changes, base)
        (repository / "README.md").write_text("Same-version edit\n")
        git("add", "-A")
        git("commit", "-qm", "unversioned update")
        changes, base = release.git_publication_diff(repository)
        assert release.version_progression_errors(repository, "0.5.0", changes, base)


def check_documentation_omissions() -> None:
    manifest = release.load_manifest()
    with tempfile.TemporaryDirectory() as temporary:
        destination = Path(temporary)
        for path, term in [
            ("README.md", "稿件诊断"),
            ("README.zh-CN.md", "manuscript-diagnosis"),
            ("CHANGELOG.md", "Manuscript Diagnosis"),
            ("docs/introduction/example.md", "MANUSCRIPT ASSESSMENT"),
            ("operations/engineering/open-source-assets/README.md", "manuscript_diagnosis"),
        ]:
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(term, encoding="utf-8")
            errors = release.documentation_omission_errors(destination, manifest, {path})
            assert len(errors) == 1 and path in errors[0], errors
        for runtime_path in (
            ".codex/skills/manuscript-diagnosis/SKILL.md",
            ".codex/skills/academic-abstract/SKILL.md",
            ".codex/skills/manuscript-improvement/SKILL.md",
            ".codex/skills/manuscript-evaluation/SKILL.md",
            "operations/research/manuscript-evaluation.md",
        ):
            target = destination / runtime_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("稿件诊断 manuscript-diagnosis", encoding="utf-8")
            assert not release.documentation_omission_errors(destination, manifest, {runtime_path})


def check_private_release_boundary() -> None:
    # Synthetic inputs only: never copy real private content into test releases.
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / 'source'
        root.mkdir()
        (root / 'private').mkdir()
        (root / 'private/synthetic.md').write_text('SYNTHETIC PRIVATE')
        (root / 'assets').mkdir()
        (root / 'assets/public.md').write_text('SYNTHETIC PUBLIC')
        (root / 'assets/link.md').symlink_to(root / 'private/synthetic.md')
        (root / 'linked').symlink_to(root / 'private', target_is_directory=True)
        destination = root.parent / 'release'
        destination.mkdir()
        sentinel = destination / 'keep.txt'
        sentinel.write_text('unchanged')
        base = {'include': [], 'exclude': [], 'public_assets': {}, 'template_dirs': []}
        invalid = [
            {'include': ['private/**']},
            {'include': ['**']},
            {'include': ['linked/**']},
            {'public_assets': {'docs/renamed.md': 'private/synthetic.md'}},
            {'public_assets': {'private/renamed.md': 'assets/public.md'}},
            {'public_assets': {'docs/renamed.md': 'assets/link.md'}},
            {'public_assets': {'docs/renamed.md': 'linked/synthetic.md'}},
            {'public_assets': {'../escape.md': 'assets/public.md'}},
            {'public_assets': {'/absolute.md': 'assets/public.md'}},
            {'public_assets': {'docs/renamed.md': '../outside.md'}},
            {'template_dirs': ['Private/wiki']},
            {'template_dirs': ['../escape']},
        ]
        with patch.object(release, 'REPO', root):
            assert release.release_preflight(base | {'include': ['assets/public.md']}) == {'assets/public.md'}
            for changes in invalid:
                with patch.object(release, 'load_manifest', return_value=base | changes):
                    try:
                        release.build(destination, clean=True, force=True)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError(f'private boundary accepted: {changes}')
                assert sentinel.read_text() == 'unchanged', 'preflight must precede cleanup'
                assert sorted(p.name for p in destination.iterdir()) == ['keep.txt']


def check_pdf_render_health() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        valid = root / "valid.pdf"
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), "Valid release page")
        document.save(valid)
        document.close()
        assert release.pdf_render_health(valid)["page_count"] == 1

        missing = root / "missing.pdf"
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), "missing □", fontname="china-s")
        document.save(missing)
        document.close()
        try:
            release.pdf_render_health(missing)
        except ValueError as error:
            assert "missing-glyph" in str(error)
        else:
            raise AssertionError("missing-glyph PDF accepted")

        blank = root / "blank.pdf"
        document = fitz.open(); document.new_page(); document.save(blank); document.close()
        try:
            release.pdf_render_health(blank)
        except ValueError as error:
            assert "renders blank" in str(error)
        else:
            raise AssertionError("blank PDF accepted")


def check_research_template_lifecycle(destination: Path) -> None:
    """Published resources must support creation and recovery in new processes."""
    manifest = release.load_manifest()
    template = Path("projects/_templates/research")
    expected = {p.relative_to(REPO).as_posix()
                for p in (REPO / template).rglob("*") if p.is_file()}
    published_projects = {p.relative_to(destination).as_posix()
                          for p in (destination / "projects").rglob("*") if p.is_file()}
    assert published_projects == expected
    assert expected <= set(manifest["include"]), "template files must be exact-allowlisted"
    assert not release.git_ignored_files(destination, expected)
    for path in ("projects/local-input/manuscript.pdf",
                 "projects/_templates/research/notes/private.md"):
        ignored = subprocess.run(["git", "check-ignore", path], cwd=destination,
                                 capture_output=True, text=True)
        assert ignored.returncode == 0, ignored.stderr

    project = "public-portability-probe"
    env = os.environ.copy()
    env.pop("WIKIGRAPH_PROJECTS_DIR", None)
    def command(script, *args):
        result = subprocess.run([sys.executable, "-B", f".scripts/{script}.py", *args],
                                cwd=destination, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout
    try:
        command("research_project", "init", project)
        command("research_project", "validate", project, "--strict")
        saved = json.loads(command("workspace_state", "memory", "add", project,
                                   "--title", "Synthetic decision", "--kind", "decision",
                                   "--content", "public-resume-marker"))
        command("workspace_state", "item", "add", project, "--title", "Synthetic task",
                "--state", "active", "--next-action", "Resume synthetic work")
        recalled = command("workspace_state", "recall", project)
        assert saved["id"] in recalled and "Resume synthetic work" in recalled
        assert "public-resume-marker" in command("workspace_state", "memory", "get", project, saved["id"])
        command("workspace_state", "doctor", project)
    finally:
        shutil.rmtree(destination / "projects" / project, ignore_errors=True)


def main() -> None:
    check_private_release_boundary()
    check_documentation_omissions()
    check_version_preparation()
    check_version_progression()
    check_pdf_render_health()
    expected_version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    with tempfile.TemporaryDirectory() as temporary:
        destination = Path(temporary) / "release"
        run("build", str(destination))
        manifest = release.load_manifest()
        assert "AGENTS.md" not in release.selected_files(manifest)
        public_instructions = REPO / "operations/engineering/open-source-assets/AGENTS.md"
        assert (destination / "AGENTS.md").read_bytes() == public_instructions.read_bytes()
        assert public_instructions.read_text(encoding="utf-8").startswith("# ASKS ")
        catalog_path = destination / "computing/code-library/graph.yaml"
        assert catalog_path.is_file(), "public scientific-code catalog must be an approved synthetic asset"
        assert catalog_path.read_bytes() == (
            REPO / "operations/engineering/open-source-assets/computing/code-library/graph.yaml"
        ).read_bytes()
        import yaml
        catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
        assert all(record["kind"] not in {"raw", "run"} for record in catalog["evidence"].values())
        assert all(record["path"].startswith("computing/code-library/") for record in catalog["evidence"].values())
        checked = subprocess.run(
            [sys.executable, ".scripts/code_library.py", "validate"],
            cwd=destination, text=True, capture_output=True, check=True,
        )
        assert json.loads(checked.stdout)["ok"]
        assert (destination / "computing/code-library/src/tensor_train.py").is_file()
        assert (destination / "computing/code-library/tests/test_tensor_train.py").is_file()
        subprocess.run(["git", "init", "-q"], cwd=destination, check=True)
        verified = run("verify", str(destination))
        assert "Public release verified" in verified.stdout
        (destination / "private").mkdir()
        blocked = run("verify", str(destination), expected=1)
        assert "private content path" in blocked.stderr
        (destination / "private").rmdir()
        skill = destination / ".codex/skills/manuscript-diagnosis"
        assert {p.relative_to(skill).as_posix() for p in skill.rglob("*") if p.is_file()} == {
            "SKILL.md", "agents/openai.yaml", "scripts/diagnosis_preflight.py",
            "scripts/test_diagnosis_preflight.py",
        }
        check_research_template_lifecycle(destination)
        for name in ("academic-abstract", "manuscript-improvement", "manuscript-evaluation"):
            root = destination / ".codex/skills" / name
            assert {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == {
                "SKILL.md", "agents/openai.yaml",
            }
        private_ignored = subprocess.run(
            ["git", "check-ignore", "projects/local-input/manuscript.pdf"],
            cwd=destination, text=True, capture_output=True,
        )
        assert private_ignored.returncode == 0, private_ignored.stderr
        skill_check = subprocess.run(
            [sys.executable, "-B", str(skill / "scripts/test_diagnosis_preflight.py")],
            cwd=destination, text=True, capture_output=True,
        )
        assert skill_check.returncode == 0, skill_check.stdout + skill_check.stderr
        readme_path = destination / "README.md"
        original_readme = readme_path.read_text(encoding="utf-8")
        readme_path.write_text(original_readme + "\n稿件诊断\n", encoding="utf-8")
        omitted = run("verify", str(destination), expected=1)
        assert "unlisted feature in public documentation: README.md" in omitted.stderr
        readme_path.write_text(original_readme, encoding="utf-8")
        assert (destination / "README.md").is_file()
        assert (destination / "README.zh-CN.md").is_file()
        assert (destination / "CHANGELOG.md").is_file()
        governance = (destination / "GOVERNANCE.md").read_text(encoding="utf-8")
        ecosystem = (destination / "ECOSYSTEM.md").read_text(encoding="utf-8")
        downstream_template = (
            destination / "templates/downstream/DOWNSTREAM.md"
        ).read_text(encoding="utf-8")
        assert "generated public release tree" in governance
        assert "contribution proposal" in governance
        normalized_ecosystem = " ".join(ecosystem.split())
        assert "Ran-ASKS currently lists none." in normalized_ecosystem
        assert "not an extension manifest" in downstream_template
        changelog = (destination / "CHANGELOG.md").read_text(encoding="utf-8")
        assert f"## [{expected_version}]" in changelog
        assert "[CHANGELOG.md](CHANGELOG.md)" in (
            destination / "README.md"
        ).read_text(encoding="utf-8")
        assert "[CHANGELOG.md](CHANGELOG.md)" in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        assert "MINERU_API_TOKEN=" in (destination / ".env.example").read_text(encoding="utf-8")
        assert "MINERU_API_TOKEN" in (destination / "README.md").read_text(encoding="utf-8")
        assert "MINERU_API_TOKEN" in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        introduction_markdown_relative = (
            "docs/introduction/ASKS-Chinese-Introduction-2026-09-03.md"
        )
        introduction_pdf_relative = (
            "docs/introduction/ASKS-Chinese-Introduction-2026-09-03.pdf"
        )
        introduction_markdown = destination / introduction_markdown_relative
        introduction_pdf = destination / introduction_pdf_relative
        assert introduction_markdown.is_file()
        assert introduction_markdown.stat().st_size > 10_000
        introduction_text = introduction_markdown.read_text(encoding="utf-8")
        assert introduction_text.startswith("# ASKS")
        assert "Agent-Native Scientific Knowledge System" in introduction_text
        assert "Interpret knowledge. Organize for use. Reason to solve." in introduction_text
        assert "assets/author-research-portrait.png" in introduction_text
        assert introduction_pdf_relative.rsplit("/", 1)[-1] in introduction_text
        assert "/tmp/" not in introduction_text
        assert (destination / "docs/introduction/assets/knowledge-compilation-zh.png").is_file()
        assert (destination / "docs/introduction/assets/author-research-portrait.png").is_file()
        assert introduction_pdf.is_file()
        assert introduction_pdf.stat().st_size > 100_000
        assert b"GPL Ghostscript" in introduction_pdf.read_bytes()
        assert (destination / "docs/introduction/README.md").is_file()
        assert introduction_markdown_relative in (
            destination / "README.md"
        ).read_text(encoding="utf-8")
        assert introduction_markdown_relative in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        assert introduction_pdf_relative in (
            destination / "README.md"
        ).read_text(encoding="utf-8")
        assert introduction_pdf_relative in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        assert "sjran@cnu.edu.cn" in (destination / "README.md").read_text(encoding="utf-8")
        assert "sjran@cnu.edu.cn" in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")

        original_introduction = introduction_pdf.read_bytes()
        introduction_pdf.write_bytes(
            original_introduction.replace(b"GPL Ghostscript", b"Word PDF export")
        )
        unnormalized = run("verify", str(destination), expected=1)
        assert "public introduction PDF is not normalized" in unnormalized.stderr
        introduction_pdf.write_bytes(original_introduction)
        assert (destination / "THIRD_PARTY_NOTICES.md").is_file()
        assert (destination / "VERSION").is_file()
        assert (destination / "VERSION").read_text(encoding="utf-8").strip() == expected_version
        assert f"> Current main version: v{expected_version}" in (destination / "README.md").read_text(encoding="utf-8")
        assert f"> 当前 main 版本: v{expected_version}" in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        assert "[简体中文](README.zh-CN.md)" in (
            destination / "README.md"
        ).read_text(encoding="utf-8")
        assert "[English](README.md)" in (
            destination / "README.zh-CN.md"
        ).read_text(encoding="utf-8")
        assert "[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)" in (
            destination / "README.md"
        ).read_text(encoding="utf-8")
        assert (destination / ".scripts/route.py").is_file()
        for registry_path in (
            ".scripts/function_registry.py",
            ".scripts/project_prep.py",
            ".scripts/test_project_prep.py",
            "operations/PROJECT_PREP.md",
            ".scripts/test_function_registry.py",
            "dsh/function_catalog.py",
            "operations/config/function-registry.yaml",
            "operations/engineering/adr/007-runtime-function-registry.md",
        ):
            assert (destination / registry_path).is_file(), registry_path
        registry_check = subprocess.run(
            [sys.executable, "-B", ".scripts/function_registry.py", "validate", "--runtime"],
            cwd=destination, text=True, capture_output=True,
        )
        assert registry_check.returncode == 0, registry_check.stdout + registry_check.stderr
        for presentation_path in (
            ".scripts/presentation_runtime.py", ".scripts/test_presentation_runtime.py",
            ".scripts/presentation_state.py", ".scripts/presentation_render.py",
            ".scripts/test_presentation_state.py", ".scripts/presentation_delivery.py",
            ".scripts/test_presentation_delivery.py",
            "operations/PRESENTATION.md", "operations/engineering/presentation-test-plan.md",
        ):
            assert (destination / presentation_path).is_file(), presentation_path
        presentation_route = subprocess.run(
            [sys.executable, "-B", ".scripts/route.py", "--capability", "presentation",
             "--capability-profile", "create"],
            cwd=destination, text=True, capture_output=True,
        )
        assert presentation_route.returncode == 0, presentation_route.stderr
        assert "当前阶段：1B" in presentation_route.stdout
        for profile, label in (("form-check", "PPT形式检查"), ("evidence-check", "PPT证据核查"),
                               ("citation-redact", "PPT引用脱敏")):
            optional_route = subprocess.run(
                [sys.executable, "-B", ".scripts/route.py", "--capability", "presentation",
                 "--capability-profile", profile], cwd=destination, text=True, capture_output=True)
            assert optional_route.returncode == 0, optional_route.stderr
            assert label in optional_route.stdout
        assert not (destination / "temp/presentation-runtime").exists()
        assert not (destination / ".scripts/e1_experiment.py").exists()
        assert not (destination / ".scripts/e1_order_robustness.py").exists()
        assert not (destination / ".scripts/test_e1_experiment.py").exists()
        assert not (destination / ".scripts/test_e1_order_robustness.py").exists()
        assert (destination / "operations/QUERY.md").is_file()
        assert (destination / "agents/writer/AGENT.md").is_file()
        assert (destination / "dsh/agent_loop.py").is_file()
        assert (destination / "paper-artifacts/v0.2.0/metadata.json").is_file()
        assert (destination / "paper-artifacts/v0.2.0/wiki/papers").is_dir()
        assert (destination / "paper-artifacts/v0.2.0/wiki/hubs").is_dir()
        assert (destination / "paper-artifacts/v0.2.0/graph/final-graph.jsonl").is_file()
        artifact_check = subprocess.run(
            [
                sys.executable,
                ".scripts/paper_artifact.py",
                "verify",
                "paper-artifacts/v0.2.0",
            ],
            cwd=destination, text=True, capture_output=True,
        )
        assert artifact_check.returncode == 0, artifact_check.stdout + artifact_check.stderr
        assert (destination / "paper-artifacts/v0.2.1/metadata.json").is_file()
        audit_artifact_check = subprocess.run(
            [sys.executable, "verify.py"],
            cwd=destination / "paper-artifacts/v0.2.1",
            text=True,
            capture_output=True,
        )
        assert audit_artifact_check.returncode == 0, (
            audit_artifact_check.stdout + audit_artifact_check.stderr
        )
        assert not any((destination / "paper-artifacts").rglob("*.db"))
        artifact_pdfs = {
            path.relative_to(destination).as_posix()
            for path in (destination / "paper-artifacts").rglob("*.pdf")
        }
        assert artifact_pdfs <= {
            "paper-artifacts/v0.2.1/figures/figure5-external-audit-evidence.pdf"
        }
        assert (destination / "academic/raw/.gitkeep").is_file()
        assert (destination / "academic/frontier/.gitkeep").is_file()
        assert (destination / "operations/ORAL_EXAM_AGENT.md").is_file()
        assert not (destination / "memory/playbooks/oral.md").exists()
        assert not (destination / "memory/playbooks/index.md").exists()
        oral_route = subprocess.run(
            [sys.executable, ".scripts/route.py", "--task", "oral_exam"],
            cwd=destination, text=True, capture_output=True, check=True,
        )
        assert "智能口试快路径" in oral_route.stdout
        assert not (destination / "academic/raw/example.pdf").exists()
        assert not any(destination.rglob(".DS_Store"))
        assert not (destination / ".scripts/speech_entity_index.json").exists()
        assert (destination / "operations/engineering/open-source-assets/README.md").is_file()
        graph_text = (destination / "operations/engineering/graph.yaml").read_text(encoding="utf-8")
        assert "frontier_store:" in graph_text
        assert "presentation_delivery:" in graph_text
        assert "presentation_delivery_test:" in graph_text
        assert "presentation_state:" in graph_text
        assert "presentation_render:" in graph_text
        assert "presentation_state_test:" in graph_text
        assert "presentation_runtime:" in graph_text
        assert "presentation_ops:" in graph_text
        assert "presentation_test_plan:" in graph_text
        assert "manuscript_diagnosis_skill:" in graph_text
        assert "manuscript_diagnosis_preflight:" in graph_text
        assert "manuscript_diagnosis_style:" not in graph_text
        assert "manuscript_diagnosis_style_library:" not in graph_text
        assert "0730 PRL" not in graph_text
        assert "e1_experiment_workspace:" not in graph_text
        assert "e1_experiment_plan:" not in graph_text
        assert "e1_analysis:" not in graph_text
        assert "path: projects/知识系统研究与建设/ASKS" not in graph_text
        assert "path: projects/ForBetterScience" not in graph_text
        graph_check = subprocess.run(
            [sys.executable, ".scripts/engineering_graph.py", "validate"],
            cwd=destination, text=True, capture_output=True,
        )
        assert graph_check.returncode == 0, graph_check.stdout + graph_check.stderr

        subprocess.run(["git", "config", "user.name", "release-test"], cwd=destination, check=True)
        subprocess.run(
            ["git", "config", "user.email", "release-test@example.invalid"],
            cwd=destination,
            check=True,
        )
        (destination / "VERSION").write_text("0.0.0\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=destination, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=destination, check=True)
        (destination / "VERSION").write_text(expected_version + "\n", encoding="utf-8")

        changed_path = destination / "AGENTS.md"
        original_changed = changed_path.read_bytes()
        changed_path.write_bytes(original_changed + b"\n")
        unsynchronized = run("verify", str(destination), expected=1)
        assert "public update must synchronize" in unsynchronized.stderr

        synchronized_paths = [
            destination / "README.md",
            destination / "README.zh-CN.md",
            destination / "docs/introduction/README.md",
            introduction_markdown,
        ]
        synchronized_originals = {path: path.read_bytes() for path in synchronized_paths}
        for path in synchronized_paths:
            path.write_bytes(path.read_bytes() + b"\n")
        provenance_path = destination / release.PROVENANCE_PATH
        provenance_original = provenance_path.read_bytes()
        provenance = release.json.loads(provenance_original)
        provenance["payload_sha256"] = release.release_payload_sha256(destination)
        provenance_path.write_text(
            release.json.dumps(provenance, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        synchronized = run("verify", str(destination))
        assert "Public release verified" in synchronized.stdout
        changed_path.write_bytes(original_changed)
        for path, content in synchronized_originals.items():
            path.write_bytes(content)
        provenance_path.write_bytes(provenance_original)

        gitignore = destination / ".gitignore"
        original_gitignore = gitignore.read_text(encoding="utf-8")
        gitignore.write_text(original_gitignore + "\npaper-artifacts/**\n", encoding="utf-8")
        ignored = run("verify", str(destination), expected=1)
        assert "release file ignored by destination .gitignore" in ignored.stderr
        gitignore.write_text(original_gitignore, encoding="utf-8")

        changelog_path = destination / "CHANGELOG.md"
        original_changelog = changelog_path.read_text(encoding="utf-8")
        changelog_path.write_text(
            original_changelog.replace(f"## [{expected_version}]", "## [9.9.9]", 1),
            encoding="utf-8",
        )
        stale_changelog = run("verify", str(destination), expected=1)
        assert "CHANGELOG.md missing current release heading" in stale_changelog.stderr
        changelog_path.write_text(original_changelog, encoding="utf-8")

        changelog_path.write_text(
            original_changelog.replace("## [Unreleased]", "## [Unreleased]\n\n## [9.9.9]", 1),
            encoding="utf-8",
        )
        misordered = run("verify", str(destination), expected=1)
        assert "newest release heading must match VERSION" in misordered.stderr
        changelog_path.write_text(original_changelog, encoding="utf-8")

        (destination / "academic/raw/leak.txt").write_text("private", encoding="utf-8")
        failed = run("verify", str(destination), expected=1)
        assert "unexpected file" in failed.stderr

    print("open source release regression: PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            details = traceback.format_exc().replace("%", "%25")
            details = details.replace("\r", "%0D").replace("\n", "%0A")
            print(
                f"::error title=Open source release regression failed::{details}",
                file=sys.stderr,
            )
        raise
