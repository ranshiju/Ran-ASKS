"""Inventory workspace files and retire reviewed duplicates via the OS Trash only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / "WikiGraphData" / "retention" / hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:16]
BLOCKED = {"private", "raw", "wiki", "_templates", "node_modules", "__pycache__"}
PROTECTED = {
    "inputs",
    "input",
    "source",
    "sources",
    "originals",
    "workspace-state",
    "research-memory",
    "checkpoint",
    "checkpoints",
    "transactions",
    "session",
    "backup",
    "backups",
    "restore",
    "history",
    "历史版本",
    "原件",
}
EXPORT = {".pptx", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}
CACHE = re.compile(r"[0-9a-f]{32}-(?:le|be)\d+\.cache-\d+")


def safe_path(key, *, missing=False):
    parts = key.split("/")
    if (
        len(parts) < 2
        or parts[0] not in {"projects", "temp"}
        or "\\" in key
        or any(not s or s.startswith(".") or s.casefold() in BLOCKED for s in parts)
    ):
        raise ValueError("out of scope: " + key)
    p = ROOT
    for s in parts:
        p = p / s
        if p.is_symlink():
            raise ValueError("symlink: " + key)
    if p.resolve() != p or not p.parent.is_dir():
        raise ValueError("unsafe location")
    if not missing:
        st = p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise ValueError("requires one regular file")
    return p


def stamp(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino]


def identify(key):
    p = safe_path(key)
    before = stamp(p.lstat())
    with p.open("rb") as f:
        if stamp(os.fstat(f.fileno())) != before:
            raise ValueError("identity changed")
        h = hashlib.file_digest(f, "sha256").hexdigest()
    if stamp(p.lstat()) != before:
        raise ValueError("changed during hashing")
    return {"path": key, "stamp": before, "sha256": h}


def write(name, data):
    path = HOME / name
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    return str(path)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _walk(folder):
    with os.scandir(folder) as entries:
        for item in entries:
            if item.is_symlink() or item.name.startswith(".") or item.name.casefold() in BLOCKED:
                continue
            if item.is_dir(follow_symlinks=False):
                yield from _walk(item.path)
            elif item.is_file(follow_symlinks=False):
                st = item.stat(follow_symlinks=False)
                if st.st_nlink == 1:
                    yield os.path.relpath(item.path, ROOT).replace(os.sep, "/"), stamp(st)


def scan(min_bytes):
    if min_bytes < 1:
        raise ValueError("min-bytes must be positive")
    start = time.monotonic()
    cache = HOME / "inventory.json"
    old = json.loads(cache.read_text()) if cache.is_file() else {}
    files = {}
    sizes = defaultdict(list)
    totals = Counter()
    counts = Counter()
    groups = Counter()
    for area in ("projects", "temp"):
        folder = ROOT / area
        if folder.is_symlink():
            raise ValueError("symlink root")
        if not folder.exists():
            continue
        for key, st in _walk(folder):
            totals[area] += st[0]
            counts[area] += 1
            groups["/".join(key.split("/")[: 3 if area == "projects" else 2])] += st[0]
            files[key] = [st, old[key][1] if key in old and old[key][0] == st else ""]
            if st[0] >= min_bytes:
                sizes[st[0]].append(key)
    hashed = 0
    duplicates = []
    for size, keys in sizes.items():
        if len(keys) < 2:
            continue
        by_hash = defaultdict(list)
        for key in keys:
            if not files[key][1]:
                current = identify(key)
                if current["stamp"] != files[key][0]:
                    raise ValueError("changed during scan")
                files[key][1] = current["sha256"]
                hashed += 1
            by_hash[files[key][1]].append(key)
        for h, paths in by_hash.items():
            if len(paths) > 1:
                duplicates.append(
                    {
                        "bytes": size,
                        "extra_bytes": size * (len(paths) - 1),
                        "sha256": h,
                        "paths": sorted(paths),
                    }
                )
    duplicates.sort(key=lambda d: -d["extra_bytes"])
    summary = {
        "files": dict(counts),
        "bytes": dict(totals),
        "new_hashes": hashed,
        "min_bytes": min_bytes,
        "growth_bytes": sum(totals.values()) - sum(item[0][0] for item in old.values()) if old else None,
        "changed_files": sum(k not in old or v[0] != old[k][0] for k, v in files.items()),
        "removed_files": len(old.keys() - files.keys()),
        "duplicate_groups": len(duplicates),
        "duplicate_extra_bytes": sum(d["extra_bytes"] for d in duplicates),
        "largest_groups": groups.most_common(10),
    }
    inventory = write(f"inventory-{time.time_ns()}.json", files)
    os.replace(inventory, cache)
    report = write(
        f"scan-{time.time_ns()}.json",
        {
            **summary,
            "duplicates": duplicates,
            "largest_files": sorted(((k, v[0][0]) for k, v in files.items()), key=lambda x: -x[1])[:100],
        },
    )
    return {**summary, "report": report, "elapsed_seconds": round(time.monotonic() - start, 3)}


def _tracked(paths):
    if not (ROOT / ".git").exists():
        return set()
    result = subprocess.run(
        ["git", "--literal-pathspecs", "ls-files", "-z", "--", *paths],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    return set(os.fsdecode(result.stdout).split("\0")) - {""}


def check_kind(target, keep):
    a, b = Path(target), Path(keep)
    if target == keep or any(s.casefold() in PROTECTED for s in a.parts):
        raise ValueError("protected path")
    if (
        a.parts[0] == "temp"
        and CACHE.fullmatch(a.name)
        and a.name == b.name
        and all(p.parent.name in {"fontcache", "fcache", "fontconfig", "font-cache"} for p in (a, b))
    ):
        for item in (a, b):
            conf = safe_path((item.parent.parent / "fonts.conf").as_posix())
            if str(ROOT / item.parent) not in conf.read_text():
                raise ValueError("missing font cache configuration")
        return "fontcache"
    if (
        a.suffix.lower() in EXPORT
        and a.suffix.lower() == b.suffix.lower()
        and b.parts[0] == "projects"
        and (
            (a.parts[0] == "temp" and len(a.parts) >= 3)
            or (a.parts[0] == "projects" and a.parent.name in {"render-cache", "export-cache"})
        )
    ):
        return "export"
    raise ValueError("requires disposable export and project copy or matching font caches")


def review(pairs, evidence, reason):
    if not reason.strip() or not evidence.startswith("projects/") or not evidence.endswith(".md"):
        raise ValueError("require project completion record and reason")
    if not 1 <= len(pairs) <= 200:
        raise ValueError("review 1..200 pairs")
    targets = [a for a, b in pairs]
    if len(set(targets)) != len(targets) or set(targets) & {b for a, b in pairs}:
        raise ValueError("overlapping targets")
    rows = []
    for a, b in pairs:
        src = identify(a)
        kept = identify(b)
        kind = check_kind(a, b)
        if (
            src["stamp"][3:] == kept["stamp"][3:]
            or src["sha256"] != kept["sha256"]
            or src["stamp"][0] == 0
        ):
            raise ValueError("not exact duplicates")
        if kind == "fontcache":
            with safe_path(a).open("rb") as f:
                if f.read(4) not in (bytes.fromhex("04fc02fc"), bytes.fromhex("fc02fc04")):
                    raise ValueError("unknown cache header")
        rows.append({"kind": kind, "target": src, "keep": kept})
    if _tracked(targets):
        raise ValueError("tracked workspace files protected")
    return {"root": str(ROOT), "reason": reason, "evidence": identify(evidence), "items": rows}


def plan(pairs, evidence, reason):
    data = review(pairs, evidence, reason)
    data["created"] = datetime.now(UTC).isoformat()
    ident = digest(data)
    return {
        "plan": ident,
        "manifest": write("plan-" + ident + ".json", data),
        "files": len(pairs),
        "bytes": sum(r["target"]["stamp"][0] for r in data["items"]),
    }


def load_plan(ident):
    if not re.fullmatch("[a-f0-9]{64}", ident):
        raise ValueError("invalid plan id")
    data = json.loads((HOME / f"plan-{ident}.json").read_text())
    if digest(data) != ident or data["root"] != str(ROOT):
        raise ValueError("plan mismatch")
    return data


def system_trash(path):
    if sys.platform == "darwin" and Path("/usr/bin/trash").is_file():
        subprocess.run(["/usr/bin/trash", "-s", str(path)], check=True, capture_output=True)
    else:
        raise ValueError("native system Trash unavailable; no file moved")
    if os.path.lexists(path):
        raise OSError("system Trash did not move the file")


def trash(ident):
    data = load_plan(ident)
    if any(row["kind"] == "export" for row in data["items"]):
        age = datetime.now(UTC) - datetime.fromisoformat(data["created"])
        if age.days < 30:
            raise ValueError("export review window: 30 days in place")
    pairs = [(r["target"]["path"], r["keep"]["path"]) for r in data["items"]]
    current = review(pairs, data["evidence"]["path"], data["reason"])
    if {**current, "created": data["created"]} != data:
        raise ValueError("review expired: input drift")
    receipt = HOME / f"trash-{ident}.jsonl"
    moved = 0
    with receipt.open("x") as f:

        def record(state, path):
            print(
                json.dumps({"time": time.time(), "state": state, "path": path}, ensure_ascii=False),
                file=f,
                flush=True,
            )
            os.fsync(f.fileno())

        for row in data["items"]:
            key = row["target"]["path"]
            if identify(row["keep"]["path"]) != row["keep"] or identify(key) != row["target"]:
                raise ValueError("file changed before trash")
            record("pending", key)
            system_trash(safe_path(key))
            record("trashed", key)
            moved += row["target"]["stamp"][0]
    return {"receipt": str(receipt), "moved_bytes": moved, "files": len(pairs)}


def recover(ident):
    data = load_plan(ident)
    with (HOME / f"trash-{ident}.jsonl").open() as f:
        done = {r["path"] for r in map(json.loads, f) if r["state"] == "trashed"}
    recovered = []
    for row in data["items"]:
        key, keep = row["target"]["path"], row["keep"]["path"]
        if key not in done:
            continue
        check_kind(key, keep)
        dest = safe_path(key, missing=True)
        if dest.exists():
            if identify(key)["sha256"] == row["target"]["sha256"]:
                continue
            raise ValueError("destination occupied")
        if identify(keep)["sha256"] != row["target"]["sha256"]:
            raise ValueError("retained content changed; use system Trash")
        with safe_path(keep).open("rb") as src, dest.open("xb") as out:
            shutil.copyfileobj(src, out)
        if identify(key)["sha256"] != row["target"]["sha256"]:
            raise ValueError("recovery mismatch")
        recovered.append(key)
    return {"recovered": recovered}


def pending():
    plans = []
    for path in sorted(HOME.glob("plan-*.json")):
        ident = path.stem[5:]
        data = load_plan(ident)
        receipt = HOME / f"trash-{ident}.jsonl"
        age = datetime.now(UTC) - datetime.fromisoformat(data["created"])
        if receipt.exists():
            with receipt.open() as f:
                done = sum(json.loads(line)["state"] == "trashed" for line in f)
            if done == len(data["items"]):
                continue
            state = "interrupted"
        else:
            state = (
                "observe"
                if age.days < 30 and any(r["kind"] == "export" for r in data["items"])
                else "review"
            )
        plans.append(
            {
                "plan": ident,
                "files": len(data["items"]),
                "age_days": age.days,
                "state": state,
                "manifest": str(path),
            }
        )
    return {"plans": plans}


def command(argv):
    parser = argparse.ArgumentParser(prog="wg.py retention")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("scan").add_argument("--min-bytes", type=int, default=1000000)
    sub.add_parser("pending")
    p = sub.add_parser("plan")
    p.add_argument("--pair", action="append", nargs=2, required=True, metavar=("TARGET", "KEEP"))
    p.add_argument("--reason", required=True)
    p.add_argument("--evidence", required=True)
    for action in ("trash", "recover"):
        sub.add_parser(action).add_argument("ident")
    args = parser.parse_args(argv)
    if os.environ.get("ASKS_QUERY_ACCESS"):
        raise ValueError("unavailable under restricted query")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if HOME.resolve() != HOME or HOME.is_relative_to(ROOT) or HOME.stat().st_mode & 0o077:
        raise ValueError("unsafe local retention directory")
    if args.action == "scan":
        return scan(args.min_bytes)
    if args.action == "pending":
        return pending()
    if args.action == "plan":
        return plan(args.pair, args.evidence, args.reason)
    return (trash if args.action == "trash" else recover)(args.ident)
