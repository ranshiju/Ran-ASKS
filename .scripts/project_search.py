"""Local project discovery. The disposable index never authorizes a source read."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
from math import log
from pathlib import Path

import query_evidence

ROOT = Path(__file__).resolve().parents[1] / "projects"
CACHE = Path.home() / ".cache" / "ran-asks" / "project-search"
VERSION = 2
SKIP = {
    "raw",
    "private",
    "temp",
    "tmp",
    "node_modules",
    "__pycache__",
    "build",
    "_templates",
    "venv",
    "before",
    "backups",
    "dist",
    "cache",
    "archives",
}
TEXT = {".md", ".txt", ".tex", ".rst", ".csv", ".org"}
OFFICE = {".docx", ".pptx", ".xlsx"}
PATH_ONLY = {".doc", ".xls", ".ppt", ".odp", ".odt", ".ods", ".pages", ".key"}
SUPPORT = {
    "notes",
    "outputs",
    "workspace-state",
    "research-memory",
    "assets",
    "figures",
    "images",
    "docs",
}
CARD = "project-search.json"
MAX_BYTES = 48 * 1024 * 1024
MAX_TEXT = 1_000_000
TOKEN = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+")
FIELDS = {"lead", "participant", "draft_title", "submitted_title", "title", "year", "person", "topic"}


def _guard():
    if query_evidence.current().limited:
        raise ValueError("restricted: project files unavailable")
    if ROOT.is_symlink() or not ROOT.is_dir():
        raise ValueError("projects root unavailable")


def _norm(text):
    return unicodedata.normalize("NFKC", text).casefold()


def _terms(text):
    for s in TOKEN.findall(_norm(text)):
        if s.isascii():
            if len(s) <= 64:
                yield s
            if len(s) == 8 and s.isdigit():
                yield s[:4]
        else:
            for i in range(len(s) - 1):
                yield s[i : i + 2]


def _visible(name):
    return name.casefold() not in SKIP and not name.startswith((".", "~", "#"))


def _eligible(name):
    return _visible(name) and (
        name in {"workspace.yaml", CARD}
        or os.path.splitext(name)[1].lower() in TEXT | OFFICE | PATH_ONLY | {".pdf"}
    )


def _signature(st):
    return f"{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}:{st.st_ino}"


def _inventory():
    """One metadata pass. Existing manifests win; old folders remain searchable."""
    files = {}

    def visit(folder, rel, owner, separate=False):
        with os.scandir(folder) as entries:
            visible = [e for e in entries if _visible(e.name) and not e.is_symlink()]
        names = {e.name for e in visible}
        managed = bool(names.intersection({"workspace.yaml", CARD, "research-memory", "workspace-state"}))
        if rel and (not owner or separate or managed or ("README.md" in names and "notes" in names)):
            owner = rel
        # Group old category folders even when a child is absent from their README.
        category = not managed and (
            rel.count("/") == 0
            or (
                rel.count("/") == 1
                and "README.md" in names
                and len([e for e in visible if e.is_dir()]) >= 3
                and not names & SUPPORT
            )
        )
        for e in visible:
            key = rel + "/" + e.name if rel else e.name
            if e.is_dir(follow_symlinks=False):
                visit(e.path, key, owner, category and e.name not in SUPPORT)
            elif _eligible(e.name) and e.is_file(follow_symlinks=False):
                st = e.stat(follow_symlinks=False)
                if st.st_nlink == 1 and st.st_mode & 0o444 and os.access(e.path, os.R_OK):
                    files[key] = (_signature(st), owner or ".")

    visit(ROOT, "", "")
    return files


def _bytes(key):
    # Open each component relative to its parent. Never follow an ancestor link.
    parts = key.split("/")
    if not all(_visible(x) and x and x != ".." for x in parts) or not _eligible(parts[-1]):
        raise ValueError("invalid project file")
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(ROOT, flags | os.O_DIRECTORY)
    try:
        for name in parts[:-1]:
            child = os.open(name, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        with os.fdopen(os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=fd), "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not st.st_mode & 0o444:
                raise ValueError("ineligible project file")
            if st.st_size > MAX_BYTES:
                raise ValueError("oversize")
            data = f.read(MAX_BYTES + 1)
            if len(data) != st.st_size or _signature(st) != _signature(os.fstat(f.fileno())):
                raise ValueError("file changed during read")
            return data, _signature(st)
    finally:
        os.close(fd)


def _office(data, ext):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()

        def xml(name):
            if z.getinfo(name).file_size > 12_000_000:
                raise ValueError("oversize XML")
            raw = z.read(name)
            if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                raise ValueError("unsupported XML")
            return ET.fromstring(raw)

        def text(node):
            return "".join(t.text or "" for t in node.findall(".//{*}t"))

        def members(pattern):
            return sorted((int(m[1]), n) for n in names if (m := re.fullmatch(pattern, n)))

        if ext == ".xlsx":
            shared = (
                [text(n) for n in xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
            )
            for i, name in members(r"xl/worksheets/sheet(\d+)\.xml"):
                for row in xml(name).findall(".//{*}row"):
                    cells = []
                    for cell in row.findall("{*}c"):
                        v = cell.findtext("{*}v") or text(cell)
                        cells.append(shared[int(v)] if cell.get("t") == "s" else v)
                    yield f"sheet{i}-row{row.get('r')}", " ".join(cells)
        else:
            docs = (
                [(0, "word/document.xml")] if ext == ".docx" else members(r"ppt/slides/slide(\d+)\.xml")
            )
            for i, name in docs:
                for j, p in enumerate(xml(name).findall(".//{*}p"), 1):
                    yield (f"slide{i}-" if i else "") + f"p{j}", text(p)


def _lines(data, ext):
    if ext in OFFICE:
        yield from _office(data, ext)
    elif ext == ".pdf":
        import fitz

        with fitz.open(stream=data, filetype="pdf") as doc:
            for i, page in enumerate(doc, 1):
                yield f"page-{i}", page.get_text()
    else:
        for i, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
            yield f"L{i}", line


def _chunks(key, data):
    buf, first, last, total = "", "", "", 0
    for loc, text in _lines(data, Path(key).suffix.lower()):
        text = text.strip().replace("\x00", "")
        if not text:
            continue
        if buf and (len(buf) + len(text) > 1100 or loc.startswith("page-")):
            yield first if first == last else f"{first}..{last}", buf
            buf = ""
        if total + len(text) > MAX_TEXT:
            raise ValueError("text limit")
        total += len(text)
        while len(text) > 1400:
            yield loc, text[:1400]
            text = text[1370:]
        if not buf:
            first = loc
        last = loc
        buf = (buf + "\n" + text).strip()
    if buf:
        yield first if first == last else f"{first}..{last}", buf


def _cache_path():
    return CACHE / (hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:24] + ".sqlite3")


def _connect():
    CACHE.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = _cache_path()
    if CACHE.is_symlink() or path.is_symlink() or CACHE.stat().st_mode & 0o077:
        raise ValueError("unsafe project cache")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("unsafe project cache file")
    db = sqlite3.connect(path, timeout=120)
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def _refresh(db):
    start = time.monotonic()
    db.execute("BEGIN IMMEDIATE")
    if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
        db.execute("DROP TABLE IF EXISTS hits")
        db.execute("DROP TABLE IF EXISTS files")
        db.execute("CREATE TABLE files(path TEXT PRIMARY KEY, stamp, project, digest, lo, hi, status)")
        db.execute(
            "CREATE VIRTUAL TABLE hits USING fts5(tokens, body UNINDEXED, loc UNINDEXED, path UNINDEXED, detail=none)"
        )
        db.execute(f"PRAGMA user_version={VERSION}")
    files = _inventory()
    old = {
        k: (s, p, lo, hi) for k, s, p, lo, hi in db.execute("SELECT path,stamp,project,lo,hi FROM files")
    }
    dirty = {k for k in files if old.get(k, ())[:2] != files[k]}
    removed = old.keys() - files.keys()
    for k in removed | (dirty & old.keys()):
        db.execute("DELETE FROM hits WHERE rowid BETWEEN ? AND ?", old[k][2:])
        db.execute("DELETE FROM files WHERE path=?", (k,))
    for k in sorted(dirty):
        stamp, project = files[k]
        digest, status = "", "ok"

        def add(loc, body, key=k):
            terms = " ".join(dict.fromkeys(_terms(body)))
            return db.execute("INSERT INTO hits VALUES(?,?,?,?)", (terms, body, loc, key)).lastrowid

        lo = hi = add("path", k)
        if Path(k).suffix.lower() in PATH_ONLY:
            db.execute(
                "INSERT INTO files VALUES(?,?,?,?,?,?,?)",
                (k, stamp, project, digest, lo, hi, "legacy_path_only"),
            )
            continue
        try:
            data, current = _bytes(k)
            if current != stamp:
                raise OSError("stale")
            digest = hashlib.sha256(data).hexdigest()
            for loc, body in _chunks(k, data):
                hi = add(loc, body)
            if hi == lo:
                status = "no_text"
        except (OSError, sqlite3.Error):
            raise
        except (
            ImportError,
            ValueError,
            RuntimeError,
            IndexError,
            KeyError,
            ET.ParseError,
            zipfile.BadZipFile,
        ) as exc:
            status = ("partial:" if hi != lo else "path_only:") + type(exc).__name__
        db.execute("INSERT INTO files VALUES(?,?,?,?,?,?,?)", (k, stamp, project, digest, lo, hi, status))
    counts = dict(db.execute("SELECT status,count(*) FROM files GROUP BY status"))
    return {
        "files": len(files),
        "projects": len({v[1] for v in files.values()}),
        "changed": len(dirty),
        "removed": len(removed),
        "coverage": counts,
        "refresh_ms": round((time.monotonic() - start) * 1000),
    }


def _ref(key, digest, offset):
    return hashlib.sha256((key + "\0" + digest).encode()).hexdigest() + "-" + str(offset)


def read(ref):
    """Verify the exact current source, independent of cached excerpts."""
    _guard()
    if not re.fullmatch(r"[a-f0-9]{64}-[1-9]\d{0,6}", ref) or not _cache_path().exists():
        raise ValueError("unknown project reference")
    index = int(ref.split("-")[1])
    with closing(_connect()) as db:
        for key, digest in db.execute("SELECT path,digest FROM files"):
            if _ref(key, digest, index) != ref:
                continue
            data, _ = _bytes(key)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("stale project reference; search again")
            for i, (loc, body) in enumerate(_chunks(key, data), 1):
                if i == index:
                    return {
                        "path": "projects/" + key,
                        "sha256": digest,
                        "location": loc,
                        "text": body,
                        "source_kind": "project_material",
                    }
            break
    raise ValueError("unknown or stale project reference")


def _cards(db, scope):
    """Resolve optional curated pointers only against indexed files in this project."""
    cards, warnings = {}, []
    for path, owner, lo, hi in db.execute(
        "SELECT path,project,lo,hi FROM files WHERE path LIKE ?", ("%/" + CARD,)
    ):
        if scope and not (owner == scope or owner.startswith(scope + "/")):
            continue
        try:
            if hi - lo > 32 or hi == lo:
                raise ValueError
            data, _ = _bytes(path)
            raw = json.loads(data)
            aliases = raw.get("aliases", [])
            hints = raw.get("unverified", [])
            if not all(
                isinstance(x, list)
                and len(x) <= 24
                and all(isinstance(t, str) and 0 < len(t) <= 160 for t in x)
                for x in (aliases, hints)
            ):
                raise ValueError
            card = {"aliases": aliases, "unverified": hints, "fields": []}
            for field in raw.get("fields", [])[:24]:
                name, value, source = field["name"], field["value"], field["source"]
                if name not in FIELDS or not isinstance(value, str) or not 0 < len(value) <= 220:
                    raise ValueError
                key = owner + "/" + source
                row = db.execute(
                    "SELECT digest,lo,hi FROM files WHERE path=? AND project=?", (key, owner)
                ).fetchone()
                if not row or key == path or row[0] != field["sha256"]:
                    warnings.append("stale field: " + path + " " + name)
                    continue
                match = db.execute(
                    "SELECT rowid FROM hits WHERE rowid BETWEEN ? AND ? AND instr(body,?)>0 LIMIT 1",
                    (row[1] + 1, row[2], value),
                ).fetchone()
                if not match:
                    warnings.append("missing field: " + path + " " + name)
                    continue
                card["fields"].append(
                    {
                        "name": name,
                        "value": value,
                        "source": source,
                        "read_input": {"ref": _ref(key, row[0], match[0] - row[1])},
                    }
                )
            cards[owner] = card
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            warnings.append("invalid card: " + path)
    return cards, warnings


def _preview(body, terms):
    text = _norm(body)
    pos = next((p for t in terms if (p := text.find(t)) >= 0), 0)
    start = max(0, pos - 35)
    return body[start : start + 150]


def _rank(db, terms, scope):
    # detail=none: use FTS postings directly. SQLite bm25 would retokenize every hit.
    files = list(db.execute("SELECT lo,hi,project,path,digest FROM files ORDER BY lo"))
    starts = [f[0] for f in files]
    weights = {}
    scores = defaultdict(float)
    n = sum(hi - lo + 1 for lo, hi, *_ in files)
    for t in terms:
        ids = [r[0] for r in db.execute("SELECT rowid FROM hits WHERE hits MATCH ?", ('"' + t + '"',))]
        w = weights[t] = 1 + log((n + 1) / (len(ids) + 1))
        for i in ids:
            scores[i] += w
    groups = defaultdict(list)
    best = {}
    for i, score in scores.items():
        lo, hi, owner, key, digest = files[bisect_right(starts, i) - 1]
        if (
            i > hi
            or key.endswith("/" + CARD)
            or (scope and owner != scope and not owner.startswith(scope + "/"))
        ):
            continue
        if key == "README.md":
            score *= 0.1
        if i == lo:
            score *= 0.85 if hi > lo else 1
        if key not in best or best[key][0] < score:
            best[key] = (score, key, i, digest, lo, owner)
    for hit in best.values():
        groups[hit[-1]].append(hit)
    for hits in groups.values():
        hits.sort(key=lambda h: (-h[0], h[1]))
    return groups, weights


def search(query, scope="", lead="", topk=5):
    _guard()
    if scope.startswith("/") or "\\" in scope:
        raise ValueError("invalid scope")
    scope = scope.removeprefix("projects/").rstrip("/")
    if any(not _visible(s) or not s for s in scope.split("/") if scope):
        raise ValueError("invalid scope")
    if len(query) > 320 or len(lead) > 100 or not 1 <= int(topk) <= 20:
        raise ValueError("invalid project query bounds")
    terms = list(dict.fromkeys(_terms(query + " " + lead)))[:64]
    if not query.strip() or not terms:
        raise ValueError("use a word or at least two Chinese characters")
    with closing(_connect()) as db, db:
        stats = _refresh(db)
        cards, warnings = _cards(db, scope)
        groups, weights = _rank(db, terms, scope)
        results, excluded = [], []
        for owner in sorted(groups.keys() | cards.keys()):
            card = cards.get(owner, {})
            fields = card.get("fields", [])
            leads = [_norm(f["value"]) for f in fields if f["name"] == "lead"]
            link = (
                "unknown" if not lead or not leads else ("match" if _norm(lead) in leads else "conflict")
            )
            hits = groups[owner]
            labels = [owner.split("/")[-1]] + card.get("aliases", []) + [f["value"] for f in fields]
            clues = card.get("unverified", [])
            matched = set(_terms(" ".join(labels))) & set(terms)
            weak = set(_terms(" ".join(clues))) & set(terms) - matched
            if not (hits or matched or weak):
                continue
            if link == "conflict":
                excluded.append(
                    {"project": "projects/" + owner, "reason": "lead_conflict", "lead": leads}
                )
                continue
            score = (
                (hits[0][0] if hits else 0)
                + 0.65 * sum(weights[t] for t in matched)
                + 0.5 * sum(weights[t] for t in weak)
            )
            if _norm(query) in _norm(owner.split("/")[-1]):
                score += 15
            if link == "match":
                score += 1000
            elif lead and any(_norm(lead) in _norm(hint) for hint in clues):
                score += weights.get(next(_terms(lead), ""), 1)
            results.append((score, owner, link))
        candidates = []
        for score, owner, link in sorted(results, key=lambda r: -r[0])[: int(topk)]:
            entry = dict(
                project="projects/" + (owner if owner != "." else ""), **cards.get(owner, {}), matches=[]
            )
            if lead:
                entry["lead_status"] = link
            for _, key, i, digest, lo, _ in groups[owner][:3]:
                body, loc = db.execute("SELECT body,loc FROM hits WHERE rowid=?", (i,)).fetchone()
                hit = {"path": "projects/" + key, "location": loc, "preview": _preview(body, terms)}
                if i > lo or db.execute("SELECT hi>lo FROM files WHERE path=?", (key,)).fetchone()[0]:
                    hit.update(
                        read_action="project_read", read_input={"ref": _ref(key, digest, max(1, i - lo))}
                    )
                entry["matches"].append(hit)
            candidates.append(entry)
        return {
            "navigation_only": True,
            "index": stats,
            "candidates": candidates,
            "excluded": excluded[:10],
            "warnings": warnings[:10],
        }
