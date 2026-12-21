#!/usr/bin/env python3
"""Offline lifecycle test using a disposable project and synthetic evidence."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = "测试/同名 基金"
        # Use the same CLI with an isolated data root, including in a generated release.
        code = "import project_prep as p,sys; p.ROOT=p.Path(sys.argv.pop(1));sys.exit(p.main())"

        def cmd(*args, fail=False):
            r = subprocess.run([sys.executable, "-B", "-c", code, tmp, *args], cwd=HERE,
                               text=True, capture_output=True)
            result = json.loads(r.stdout)
            assert (r.returncode != 0) == fail and result["ok"] != fail, result
            return result

        def prepare(*step):
            task = cmd("prepare", project, *step)["agent_task"]
            assert task["schema"] == "agent-task-v1"
            path = root / task["outputs"][0]["path"]
            draft = json.loads(path.read_text())
            draft.update(note="本轮证据", next="待核对")
            return task["transaction_id"], path, draft

        def submit(fail=False):
            path.write_text(json.dumps(draft))
            cmd("check", project, token, fail=fail)
            return cmd("commit", project, token, fail=fail)

        cmd("prepare", "../bad", fail=True)
        cmd("prepare", ".", fail=True)
        cmd("prepare", "_templates/research", fail=True)
        (root / "projects").mkdir()
        (root / "projects/link").symlink_to(root)
        cmd("prepare", "link", fail=True)
        cmd("prepare", project, "--step", "topic", fail=True)
        assert cmd("status", project)["record"]["revision"] == 0
        token, path, draft = prepare()
        req = {"kind": "public", "name": "对照研究", "why": "核对适用条件"}
        draft["requests"] = [req]
        submit(True)
        for url in ("file:///tmp/test", "https://a:b@x.org", "https://127.0.0.1/x"):
            req["url"] = url
            submit(True)
        req["url"] = "https://example.org/paper"
        draft["requests"].append(dict(req, name="重复地址"))
        submit(True)
        draft["requests"].pop()
        assert req["url"] in submit()["ask_user"][0]
        submit(True)
        token, path, draft = prepare()
        src = root / "academic/raw/fixture/paper.md"
        src.parent.mkdir(parents=True)
        src.write_text("synthetic")
        draft.update(requests=[], sources=[{"locator": "temp/not-evidence", "basis": "条件"}])
        submit(True)
        draft["resolution"] = "已核实"
        submit(True)
        draft["sources"][0]["locator"] = "academic/raw/fixture/paper.md#L1"
        assert submit()["next_step"] == "topic"
        token, path, draft = prepare()
        opt = {"title": "候选一", "question": "新条件下是否成立？", "gap": "限定条件",
               "test": "独立样本", "refs": [2]}
        draft["topic"]["candidates"].append(opt)
        submit(True)
        opt["refs"] = [1]
        draft["requests"] = [req]
        draft["topic"].update(selected=1, status="confirmed", applicant="认可")
        submit(True)
        draft["topic"].update(status="working", applicant="倾向一")
        assert submit()["ask_user"]
        token, path, draft = prepare()
        draft["requests"] = []
        draft["resolution"] = "无"
        submit(True)
        token, path, draft = prepare("--step", "materials")
        draft.update(requests=[], resolution="用户明确撤回，缩小问题范围")
        submit()
        token, path, draft = prepare()
        draft["topic"].update(mode="idea", status="confirmed")
        submit(True)
        draft["topic"]["applicant"] = "明确接受本题和问题"
        assert submit()["confirmed"]
        assert cmd("status", project)["confirmed"]
        token, path, draft = prepare()
        src.write_text("changed")
        assert cmd("status", project)["source_changes"]
        submit(True)
        assert cmd("status", "另一份")["record"]["revision"] == 0
        cmd("commit", "另一份", token, fail=True)
        token, path, draft = prepare()
        draft["requests"] = [{"kind": "internal", "name": "内部项目书", "why": "辨别边界",
                              "delivery": "请提供授权脱敏版"}]
        path.write_text(json.dumps(draft))
        assert "授权脱敏版" in cmd("check", project, token)["ask_user"][0]
        assert len(list((root / "projects" / project / "项目准备").glob("*.json"))) == 5

    for entry, args, expected in [
        ("route.py", ["--capability", "project-prep"], "operations/PROJECT_PREP.md"),
        ("wg.py", ["functions", "show", "academic.project_prep"], "项目准备"),
        ("wg.py", ["project-prep", "status", "项目准备合成用例"], "next_step")
    ]:
        res = subprocess.run([sys.executable, "-B", str(HERE / entry), *args], cwd=REPO,
                             capture_output=True, text=True)
        assert res.returncode == 0 and expected in res.stdout, res.stderr + res.stdout[:300]
    print("PASS project-prep: discovery, lifecycle, source/URL safety, late requests, confirmation, resumption")


if __name__ == "__main__":
    run()
