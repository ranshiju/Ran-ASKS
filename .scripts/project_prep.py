#!/usr/bin/env python3
"""Two-step proposal preparation. No model, fetch, or knowledge-base writes."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import tempfile
from urllib.parse import urlsplit
import uuid

from agent_task import make_task

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "project-prep-v1"
DOC = "operations/PROJECT_PREP.md"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def string(obj, key):
    require(isinstance(obj, dict) and isinstance(obj.get(key), str)
            and obj[key].strip(), f"请填写 {key}")
    return obj[key].strip()


def safe(root, rel):
    path = Path(rel)
    require(not path.is_absolute() and path.parts and ".." not in path.parts
            and not any(ord(x) < 32 for x in rel) and "\\" not in rel, "路径应为仓库内相对路径")
    for part in path.parts:
        root = root / part
        require(not root.is_symlink(), "目录或文件为符号链接，请指定实际路径")
    return root


def project_dir(project):
    name = project.removeprefix("projects/")
    path = safe(ROOT, "projects/" + name)
    require(name and not name.startswith("/") and path.parent != ROOT
            and "_templates" not in path.parts and not any(
                x.startswith(".") for x in path.relative_to(ROOT).parts), "请指定具体项目目录")
    return safe(ROOT, str(path.relative_to(ROOT) / "项目准备"))


def load(path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(obj, dict), "应为 JSON 对象")
    return obj


def raw_hash(locator):
    rel = locator.split("#", 1)[0]
    require(re.match(r"^(academic|admin|teaching|business)/raw/.+", rel), "需要公共域 Raw 原文定位")
    path = safe(ROOT, rel)
    require(path.is_file(), f"未找到 Raw 文件 {rel}")
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def public_url(value):
    parsed = urlsplit(value)
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError:
        address = None
    require(not address or address.is_global, "请输入公开资料地址")
    require(parsed.scheme in ("https", "http") and parsed.hostname
            and "." in parsed.hostname and parsed.username is None and not parsed.hostname.endswith((".local", ".localhost"))
            and not any(c.isspace() or c in '<>\\' for c in value)
            and not re.search(r"(?i)[?#&](token|key|signature|access_token|x-amz-signature)=", value),
            "请提供不含凭据的公开 HTTP(S) URL")
    require(parsed.port != 0, "请核对 URL 端口")


def snapshot(folder):
    files = sorted(folder.glob("[0-9]" * 8 + ".json"))
    if not files:
        return None, {"revision": 0, "sources": [], "requests": [], "topic": None}
    path = safe(ROOT, str(files[-1].relative_to(ROOT)))
    doc = load(path)
    require(doc.get("schema") == PROTOCOL and doc.get("revision") == int(path.stem),
            "项目准备记录版本异常")
    return path, doc


def report(doc, path):
    alerts = []
    for item in doc["sources"]:
        try:
            if raw_hash(item["locator"]) == item["sha256"]:
                continue
        except (OSError, ValueError):
            pass
        alerts.append(item["locator"])
    requests = [f"请补充《{i['name']}》，用于{i['why']}。"
                + (i["url"] if i["kind"] == "public" else i["delivery"])
                for i in doc["requests"]]
    next_step = "materials" if alerts or not doc["sources"] else "topic"
    return {"record": doc, "path": path.relative_to(ROOT).as_posix() if path else None,
            "source_changes": alerts, "ask_user": requests, "next_step": next_step,
            "confirmed": bool(not requests and not alerts and doc["topic"]
                              and doc["topic"]["status"] == "confirmed")}


def prepare(project, step):
    folder = project_dir(project)
    path, doc = snapshot(folder)
    view = report(doc, path)
    step = step or view["next_step"]
    require(step != "topic" or view["next_step"] == "topic", "请先盘点并核实材料")
    token = uuid.uuid4().hex
    staging = safe(ROOT, f"temp/project-prep/{token}")
    staging.mkdir(parents=True)
    draft = {"requests": doc["requests"], "resolution": "", "note": "", "next": ""}
    if step == "materials":
        draft["sources"] = [{k: v for k, v in i.items() if k != "sha256"} for i in doc["sources"]]
    else:
        draft["topic"] = doc["topic"] or {"mode": "draw", "candidates": [], "selected": None,
                                        "status": "draft", "applicant": ""}
    meta = {"project": project, "step": step, "revision": doc["revision"],
            "base": hashlib.sha256(path.read_bytes()).hexdigest() if path else None}
    for file, obj in (("base.json", meta), ("draft.json", draft)):
        (staging / file).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    inputs = [{"name": "protocol", "path": DOC}]
    if path:
        inputs.append({"name": "previous", "path": view["path"]})
    commands = {verb: shlex.join(["python3", ".scripts/wg.py", "project-prep", verb, project, token])
                for verb in ("check", "commit")}
    view["agent_task"] = make_task(kind="project-prep." + step, transaction_id=token,
        inputs=inputs, outputs=[{"name": "draft", "path": (staging / "draft.json").relative_to(ROOT).as_posix()}],
        protocol={"name": PROTOCOL, "step": step}, commands=commands, context=meta)
    return view


def validate(doc, step, draft):
    key = "sources" if step == "materials" else "topic"
    require(set(draft) == {"requests", "resolution", "note", "next", key}, "请按当前步骤填写草稿")
    for field in ("note", "next"):
        string(draft, field)
    requests = draft["requests"]
    require(isinstance(requests, list), "requests 应为列表")
    names = set()
    for item in requests:
        name = string(item, "name")
        string(item, "why")
        require(name not in names, "请合并同一材料的请求")
        names.add(name)
        if item.get("kind") == "public":
            public_url(string(item, "url"))
            require(item["url"] == item["url"].strip(), "URL 两端不能有空白")
        else:
            require(item.get("kind") == "internal" and "url" not in item, "请标明公开或内部材料")
            string(item, "delivery")
    public_links = [i["url"] for i in requests if i["kind"] == "public"]
    require(len(public_links) == len(set(public_links)), "请合并同一 URL 的补料需求")
    if step == "topic":
        require(all(i in requests for i in doc["requests"]), "补料处理请先接续 materials，核对原文或记录撤回原因")
    if any(i not in requests for i in doc["requests"]):
        string(draft, "resolution")
    old = doc["topic"]
    if step == "materials":
        sources = draft["sources"]
        require(isinstance(sources, list) and (sources or requests), "请提供已核实材料或补料需求")
        for item in sources:
            string(item, "basis")
            string(item, "locator")
            item["sha256"] = raw_hash(item["locator"])
        locators = [s["locator"] for s in sources]
        require(len(set(locators)) == len(locators), "请合并相同原文位置的依据")
        if old and locators[:len(doc["sources"])] != [s["locator"] for s in doc["sources"]]:
            # The historical candidate links belong to the earlier snapshot.
            doc["topic"] = None
        elif old and (sources != doc["sources"] or requests):
            old.update(status="draft", applicant="")
    else:
        require(report(doc, None)["next_step"] == "topic", "材料已变化，请复核")
        topic = draft["topic"]
        require(string(topic, "mode") in ("draw", "idea"), "请选择 draw 或 idea")
        options = topic.get("candidates")
        require(isinstance(options, list) and options, "请给出题目与核心科学问题")
        for option in options:
            for field in ("title", "question", "gap", "test"):
                string(option, field)
            refs = option.get("refs")
            require(isinstance(refs, list) and refs and all(type(i) is int and 1 <= i <= len(doc["sources"])
                    for i in refs), "refs 应引用已核实的材料编号（从 1 开始）")
        selected = topic.get("selected")
        string(topic, "status")
        status = topic["status"]
        require(status in ("draft", "working", "confirmed"), "题目状态无效")
        require((selected is None and status == "draft") or
                (type(selected) is int and 1 <= selected <= len(options)), "请核对候选编号")
        if status != "draft":
            string(topic, "applicant")
            if old and old.get("status") != "draft":
                changed = (old["candidates"][old["selected"] - 1] != options[selected - 1]
                           or status != old["status"])
                require(not changed or old["applicant"] != topic["applicant"], "请记录本轮申请人的新取舍")
        require(status != "confirmed" or not requests, "有待补材料时仅保存讨论稿或工作题目")
    return {**doc, **draft, "schema": PROTOCOL, "step": step, "revision": doc["revision"] + 1}


def advance(project, token, commit):
    require(re.fullmatch("[0-9a-f]{32}", token), "任务编号错误")
    folder = project_dir(project)
    path, doc = snapshot(folder)
    base = f"temp/project-prep/{token}/"
    meta = load(safe(ROOT, base + "base.json"))
    require(meta["project"] == project and meta["revision"] == doc["revision"] and
            meta["base"] == (hashlib.sha256(path.read_bytes()).hexdigest() if path else None),
            "项目或底稿版本不符，请从最新记录接续")
    require(meta.get("step") in ("materials", "topic"), "任务步骤无效")
    draft = load(safe(ROOT, base + "draft.json"))
    new = validate(doc, meta["step"], draft)
    view = report(new, None)
    require(not view["source_changes"], "来源在核对期间变化，请复查")
    if not commit:
        return view
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{new['revision']:08d}.json"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, mode="w", encoding="utf-8") as out:
        json.dump(new, out, ensure_ascii=False, indent=2)
    try:
        os.link(out.name, dest)  # atomic create, never replace a competing round
    finally:
        Path(out.name).unlink()
    return dict(view, path=dest.relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for verb in ("status", "prepare", "check", "commit"):
        sub = actions.add_parser(verb)
        sub.add_argument("project")
        if verb == "prepare":
            sub.add_argument("--step", choices=["materials", "topic"])
        if verb in ("check", "commit"):
            sub.add_argument("token")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            output = prepare(args.project, args.step)
        elif args.action == "status":
            path, doc = snapshot(project_dir(args.project))
            output = report(doc, path)
        else:
            output = advance(args.project, args.token, args.action == "commit")
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, **output}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
