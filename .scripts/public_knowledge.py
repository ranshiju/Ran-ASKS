#!/usr/bin/env python3
"""Independent knowledge editions. Only explicit editorial commands read the working library."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "public-knowledge-v1"
V2 = "public-knowledge-v2"
LOCAL_SELECTION = "local-claim-selection-v1"
LINKS = ("核心方法", "对比方法", "研究基础", "应用于")
LIMIT = 32 * 1024 * 1024
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
ARXIV = re.compile(r"(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v[1-9]\d*)?")
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
KINDS = ("paper", "statement", "question", "comparison", "review")
ROLES = ("summary", "author_claim", "interpretation", "conjecture", "open", "synthesis")
NOTICE = "仅依据本版整理条目。未读取原文，未收录的条件、原话和数值需另查相应版本。"
UNSAFE = re.compile(
    r"(?i)(?:[a-z]+://|www\.|[\w.+-]+@[\w.-]+\.|(?:^|\W)(?:raw|private|admin|temp|projects|inbox|academic|teaching|business|cross-domain)/"
    r"|raw-not-distributed|(?:/Users|/home|/var|/tmp|/Volumes)/|[a-z]:[\\/]|(?:^|[\\/])\.\.[\\/]"
    r"|#L\d+|(?:file|javascript|data):|!\[|<[/!]?[a-z]+\b[^>]*>|-----BEGIN |(?:sk-|ghp_)[\w-]{16,}"
    r"|[\x00-\x09\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069])")
FILES = {"library.json", "index.html", "SHA256SUMS"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def read_bytes(path, limit=LIMIT):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= limit,
            "expected a bounded regular file")
    return path.read_bytes()


def decode(content):
    return json.loads(content.decode("utf-8"), object_pairs_hook=unique)


def text(value, name, *, optional=False, limit=1000):
    require(isinstance(value, str) and (optional or value.strip()) and len(value) <= limit
            and not UNSAFE.search(value), f"{name}: empty, oversized or unsafe text")
    return value


def fields(obj, keys, location):
    require(isinstance(obj, dict) and set(obj) == set(keys.split()), f"{location}: unexpected or missing fields")


def identifiers(seq, label):
    require(isinstance(seq, list) and 0 < len(seq) <= 20000, f"invalid {label} list")
    ids = set()
    for item in seq:
        key = item.get("id") if isinstance(item, dict) else None
        require(isinstance(key, str) and KEY.fullmatch(key) and key not in ids,
                f"invalid or repeated {label} id")
        ids.add(key)
    return ids


def question_key(question):
    # Preserve mathematical operators, numbers and negation. Similarity only suggests leads.
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", question).lower()).strip().rstrip("?。").strip()


def validate(data):
    extended = isinstance(data, dict) and data.get("schema") == V2
    fields(data, "schema edition title rights works entries" + (" questions relations" if extended else ""), "library")
    require(data["schema"] in (SCHEMA, V2) and isinstance(data["edition"], str) and KEY.fullmatch(data["edition"]),
            "bad schema or edition")
    text(data["title"], "title")
    text(data["rights"], "rights", limit=2400)
    works = identifiers(data["works"], "work")
    identifiers(data["entries"], "entry")
    seen_ids = set()
    for w in data["works"]:
        fields(w, "id title authors year venue version doi arxiv", w["id"])
        for k in ("title", "version", "year"):
            text(w[k], k)
        require(re.fullmatch(r"\d{4}", w["year"]), "use a four digit bibliographic year")
        require(isinstance(w["authors"], list) and w["authors"], "missing authors")
        for a in w["authors"]:
            text(a, "author", limit=240)
        text(w["venue"], "venue", optional=True)
        require(w["venue"].strip() or w["doi"] or w["arxiv"], "missing venue and identifiers")
        for k, pattern in (("doi", DOI), ("arxiv", ARXIV)):
            value = text(w[k], k, optional=True, limit=240)
            if value:
                require(pattern.fullmatch(value), f"invalid {k}")
                # Record an arXiv version explicitly if it is the version that was read.
                identity = (k, value.casefold())
                require(identity not in seen_ids, f"duplicate {k}")
                seen_ids.add(identity)
    cited = set()
    for item in data["entries"]:
        fields(item, "id kind title body role topics citations", item["id"])
        require(item["kind"] in KINDS and item["role"] in ROLES, "unsupported kind or role")
        text(item["title"], "title")
        text(item["body"], "body", limit=12000)
        require(isinstance(item["topics"], list) and len(item["topics"]) <= 40, "invalid topics")
        for topic in item["topics"]:
            text(topic, "topic", limit=120)
        require(len(item["topics"]) == len(set(item["topics"])), "duplicate topic")
        require(isinstance(item["citations"], list) and item["citations"], "uncited entry")
        for c in item["citations"]:
            fields(c, "work location", "citation")
            require(isinstance(c["work"], str) and c["work"] in works, "missing cited work")
            text(c["location"], "location", limit=200)
            cited.add(c["work"])
    require(works == cited, "uncited bibliography records")
    if extended:
        by_id = {e["id"]: e for e in data["entries"]}
        for group in ("questions", "relations"):
            require(isinstance(data[group], list) and len(data[group]) <= 100000, f"invalid {group}")
            seen = set()
            for row in data[group]:
                fields(row, "entry question" if group == "questions" else "entry predicate concept", group)
                entry = text(row["entry"], "entry")
                require(entry in by_id, "unknown navigation target")
                if group == "questions":
                    key = question_key(text(row["question"], "question", limit=300))
                    require(key and by_id[entry]["role"] != "open", "empty or unresolved answer")
                else:
                    require(row["predicate"] in LINKS, "unsupported concept relation")
                    key = (entry, row["predicate"], text(row["concept"], "concept", limit=96))
                require(key not in seen, f"duplicate {group}")
                seen.add(key)
    require(len(encode(data)) <= LIMIT, "oversized edition")
    return data


def describe(data):
    return {"schema": data["schema"], "edition": data["edition"], "sha256": digest(encode(data)),
            "question_forms": len(data.get("questions", [])), "relations": len(data.get("relations", [])),
            "works": len(data["works"]), "doi": sum(bool(w["doi"]) for w in data["works"]),
            "entries": len(data["entries"]), "kinds": dict(Counter(e["kind"] for e in data["entries"])),
            "topics": len({t for e in data["entries"] for t in e["topics"]}),
            "raw_checked": False, "notice": NOTICE}


def render(data):
    template = Path(__file__).with_name("public_knowledge_reader.html").read_text(encoding="utf-8")
    require(template.count("__EDITION_JSON__") == 1, "missing edition placeholder")
    packed = encode(data).decode().replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    extended = data["schema"] == V2
    extra = Path(__file__).with_name("public_knowledge_explore.js").read_text(encoding="utf-8") if extended else ""
    template = template.replace("__EXPLORE__", extra).replace("__CONCEPTS__", "addConcepts(box,e);" if extended else "")
    return template.replace("__EDITION_JSON__", packed).encode()


def files_for(data):
    files = {"library.json": encode(data), "index.html": render(data)}
    files["SHA256SUMS"] = "".join(f"{digest(buf)}  {name}\n" for name, buf in files.items()).encode()
    return files


def load_edition(folder):
    require(folder.is_dir() and not folder.is_symlink() and {p.name for p in folder.iterdir()} == FILES,
            "edition requires exactly index.html, library.json and SHA256SUMS")
    data = validate(decode(read_bytes(folder / "library.json")))
    for name, expected in files_for(data).items():
        require(read_bytes(folder / name, len(expected)) == expected, f"edition mismatch: {name}")
    return data


def validate_export(data, *, bindings=None):
    """Check new exports without changing how archived editions are verified."""
    if isinstance(data, dict) and data.get("schema") == LOCAL_SELECTION:
        raise ValueError("local claim selection requires claim-check / claim-build with the complete draft")
    validate(data)
    packed = unicodedata.normalize("NFKC", encode(data).decode())
    require(not re.search(r"(?i)(?<![a-z0-9])(?:KU|K|S|P)-[a-f0-9]{24}(?![a-f0-9])", packed),
            "internal product, source or parse identifier in public text")
    require(not re.search(r"(?i)(?<![a-z0-9_.-])(?:raw|private|admin|temp|projects|inbox|academic|teaching|business|cross-domain)[/\\]"
                          r"|(?<![a-z0-9])[a-z]:\\\\|\\\\(?:Users|home|var|tmp|Volumes)\\\\", packed),
            "internal path in public text")
    if bindings:
        hashes = {b["binding"] for b in bindings.values()}
        require(not hashes.intersection(re.findall(r"[a-f0-9]{64}", packed.lower())),
                "private claim binding in public text")
    return data


def build(data, dest, reviewed):
    require(digest(encode(validate_export(data))) == reviewed, "reviewed digest differs from selection")
    require(not dest.exists() and not dest.is_symlink(), "edition destination must be new")
    target = dest.resolve()
    require(not any(p.casefold() in {"raw", ".git", "paper-artifacts", "gallery", "wiki",
                                     "cross-domain", "inbox"} for p in target.parts), "protected output path")
    if target.is_relative_to(ROOT):
        require(target.relative_to(ROOT).parts[0] in {"projects", "temp", "tmp", "build"},
                "keep working editions in projects, temp, tmp or build")
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".edition-", dir=target.parent))
    try:
        for name, buf in files_for(data).items():
            (stage / name).write_bytes(buf)
        load_edition(stage)
        require(not target.exists(), "edition already exists")
        stage.rename(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return {**describe(data), "directory": str(dest)}


def answer_hits(data, question, items):
    require(isinstance(question, str) and 0 < len(question) <= 512, "invalid question")
    key = question_key(question)
    require(key, "empty question")
    for q in data.get("questions", []):
        if question_key(q["question"]) == key:
            return [items[q["entry"]]], "answered"
    # Show likely reading material without promoting partial matches to answers.
    tokens = set(re.findall(r"[a-z][a-z0-9-]+", key))
    tokens.update(re.findall(r"(?=([\u3400-\u9fff]{2}))", key))
    tokens.difference_update({"什么", "怎么", "如何", "的是", "是否", "可以", "哪些", "为何", "the", "what", "how", "is"})
    concept = {}
    for r in data.get("relations", []):
        concept.setdefault(r["entry"], []).append(r["concept"])
    ranked = []
    for e in items.values():
        heading = " ".join([e["title"], *concept.get(e["id"], []), *e["topics"]]).lower()
        body = e["body"].lower()
        score = sum(3 if t in heading else 1 if t in body else 0 for t in tokens)
        if score:
            ranked.append((score, e))
    ranked.sort(key=lambda pair: -pair[0])
    return [e for _, e in ranked[:5]], "related_only" if ranked else "not_covered"


def query(data, action, terms, limit=12):
    """No lookup outside the validated edition, including on a miss."""
    require(1 <= limit <= 100, "limit must be 1..100")
    works = {w["id"]: w for w in data["works"]}
    items = {e["id"]: e for e in data["entries"]}
    info = {}
    if action == "ask":
        hits, status = answer_hits(data, terms[0], items)
        info = {"answer_status": status, "answer": hits[0]["body"] if status == "answered" else None}
    elif action == "concept":
        label = terms[0].strip().casefold()
        require(label and len(label) <= 96, "invalid concept")
        edges = [r for r in data.get("relations", []) if r["concept"].casefold() == label]
        hits = [items[k] for k in dict.fromkeys(r["entry"] for r in edges)]
    elif action == "search":
        words = terms[0].casefold().split()
        require(words and len(terms[0]) <= 512, "empty or oversized query")
        def score(e):
            head = " ".join([e["id"], e["title"], *e["topics"]]).casefold()
            body = (e["body"] + " " + " ".join(
                " ".join([w["id"], w["title"], *w["authors"], w["year"], w["venue"], w["doi"], w["arxiv"]])
                for w in (works[c["work"]] for c in e["citations"]))).casefold()
            if not all(t in head or t in body for t in words):
                return 0
            return 1 + sum(2 * (t in head) + (t == e["id"].casefold()) for t in words)
        ranks = [(score(e), e) for e in items.values()]
        hits = [e for s, e in sorted(ranks, key=lambda v: -v[0]) if s]
    else:
        require(all(t in items for t in terms), "unknown entry id")
        hits = [items[t] for t in terms]
        if action == "compare":
            require(len(set(terms)) == len(terms) and 2 <= len(terms) <= 8, "select 2..8 distinct entries")
        if action == "related":
            first = hits[0]
            affinities = {e["id"]: len(set(e["topics"]) & set(first["topics"])) for e in items.values()}
            hits = sorted((e for e in items.values() if e != first and affinities[e["id"]]),
                          key=lambda e: -affinities[e["id"]])
    shown = hits[:limit]
    ids = dict.fromkeys(c["work"] for e in shown for c in e["citations"])
    if data["schema"] == V2:
        keys = {e["id"] for e in shown}
        info["relations"] = [r for r in (edges if action == "concept" else data["relations"]) if r["entry"] in keys]
    return {**info, "schema": data["schema"], "edition": data["edition"], "action": action, "total": len(hits),
            "entries": shown, "works": [works[k] for k in ids], "rights": data["rights"],
            "raw_checked": False, "notice": NOTICE}


def first_page_ids(page, metadata):
    """Candidates only. Ignore prose mentions, reference lists and secondary reading lists."""
    candidates = set()
    for line in unicodedata.normalize("NFKC", page).splitlines()[:180]:
        line = line.strip()
        if re.match(r"^(?:references\b|bibliography\b|参考文献|you may also like|related (?:articles|content)|recommended articles)", line, re.I):
            break
        preprint = re.fullmatch(r"arxiv\s*:\s*(\d{4}\.\d{4,5}(?:v\d+)?)(?:\s+\[[\w.-]+\](?:\s+\d{1,2} \w+ \d{4})?)?", line, re.I)
        if preprint and 1 <= int(preprint[1][2:4]) <= 12:
            candidates.add(("arxiv_id", preprint[1].lower(), "pdf-title"))
        match = re.fullmatch(r"(?:DOI\s*[:.]|https?://(?:dx\.)?doi\.org/|Digital Object Identifier(?: no\.)?\s*|.{0,75}\|\s*https?://doi\.org/)\s*(10\.\d{4,9}/\S+)", line, re.I)
        if match and DOI.fullmatch(value := match[1].rstrip(".,;")):
            candidates.add(("doi", value, "pdf-title"))
    for key in ("doi", "subject", "keywords"):
        value = (metadata.get(key) or "").strip()
        match = re.fullmatch(r"(?:(?:doi\s*:|https?://(?:dx\.)?doi\.org/)\s*)?(10\.\d{4,9}/\S+)", value, re.I)
        if match and DOI.fullmatch(match[1]):
            candidates.add(("doi", match[1], "pdf-metadata"))
    return sorted(candidates)


def inventory(root=ROOT, pages=None, *, pdf=False):
    """Local candidates only. Never infer a work ID from an unverified filename or merge versions."""
    return _inventory(root, pages, pdf=pdf)


def _inventory(root, pages, *, pdf, editorial=None):
    import yaml
    import query_evidence
    import wiki_locator as wl
    access = query_evidence.current()
    require(access.workspace, "restricted: workspace not authorized")
    require(not (access.limited and pdf), "restricted: PDF inventory requires local source access")
    if not access.limited:
        from author_works import header, own_doi
    if pdf:
        try:
            import pymupdf
            if __name__ == "__main__":
                pymupdf.set_messages(stream=sys.stderr)
        except ImportError as exc:
            raise ValueError("inventory --pdf requires the pdf extra (PyMuPDF)") from exc
    base = root / "academic/wiki/papers"
    require(base.is_dir() and base.resolve() == base, "academic paper pages unavailable")
    records = []
    errors = []
    for path in sorted(base.glob("*.md")):
        if pages is not None and path.stem not in pages:
            continue
        if path.is_symlink():
            errors.append(path.name)
            continue
        src = read_bytes(path)
        markdown = src.decode("utf-8")
        head = wl.wiki_metadata(markdown)
        if not isinstance(head, dict) or not head:
            errors.append(path.name)
            continue
        if head.get("type") != "paper-summary" or head.get("status") != "current":
            continue
        if editorial is not None:
            editorial[path.stem] = (digest(src), *_editorial_context(path.stem, markdown))
        def clean(value):
            s = str(value or "").strip()
            return "" if s.casefold() in {"unknown", "?", "未知", "待定", "待核", "n/a"} else s
        date = re.match(r"^(\d{4})(?:\D|$)", clean(head.get("date")))
        authors = head.get("authors")
        record = {"title": clean(head.get("title")), "authors": [clean(a) for a in authors if clean(a)]
                  if isinstance(authors, list) else [], "year": date[1] if date else "",
                  "venue": clean(head.get("venue")), "page": path.stem}
        flags = {f"missing_{k}" for k, v in record.items() if not v}
        candidates = []
        def collect(obj, origin):
            for key, pattern in (("doi", DOI), ("arxiv_id", ARXIV)):
                value = clean(obj.get(key))
                if not value:
                    continue
                if not pattern.fullmatch(value):
                    flags.add("invalid_" + key)
                else:
                    candidates.append({"kind": key, "value": value, "from": origin})
        collect(head, "wiki")
        sources = head.get("sources")
        if not isinstance(sources, list) or not sources:
            flags.add("missing_source")
            sources = []
        if len(sources) > 1:
            flags.add("multiple_sources")
        pdfs = []
        for i, source in enumerate(sources, 1):
            rel = source.partition("#")[0] if isinstance(source, str) else ""
            if rel.startswith("raw/"):
                rel = "academic/" + rel
            if not rel.startswith("academic/raw/") or ".." in Path(rel).parts:
                flags.add("invalid_source")
                continue
            if access.limited:
                # A permitted excerpt does not authorize a header, PDF or sidecar scan.
                flags.add("wiki_only")
                continue
            origin = root / rel
            if origin.resolve() != origin or not origin.is_file():
                flags.add("unresolved_source")
                continue
            if pdf and (origin.name == "paper.md" or origin.suffix.lower() == ".pdf"):
                file = origin.with_suffix(".pdf") if origin.name == "paper.md" else origin
                if file.is_file() and file.resolve() == file:
                    pdfs.append((i, file))
            if origin.name == "paper.md":
                try:
                    lines, _ = header(origin)
                    doi = own_doi(lines)
                    if doi:
                        collect({"doi": doi}, f"header-{i}")
                except (OSError, UnicodeError):
                    flags.add("unreadable_header")
            sidecar = origin.with_name("source.yaml")
            if not sidecar.is_file() or sidecar.is_symlink():
                continue
            try:
                meta = yaml.safe_load(read_bytes(sidecar, 4*1024*1024)) or {}
                bib = meta.get("bibliographic") or {}
                collect(meta, f"source-{i}")
                collect(bib, f"bibliographic-{i}")
                for k in ("title", "year"):
                    if clean(bib.get(k)) and clean(bib[k]).casefold() != record[k].casefold():
                        flags.add(k + "_differs")
            except (ValueError, AttributeError, yaml.YAMLError, OSError):
                flags.add("invalid_metadata")
        if pdf and not candidates:
            for index, file in pdfs:
                try:
                    with pymupdf.open(file) as doc:
                        if not doc.is_pdf or doc.needs_pass or not len(doc):
                            flags.add("pdf_unavailable")
                            continue
                        ids = first_page_ids(doc[0].get_text(), doc.metadata or {})
                    for key, value, origin in ids:
                        collect({key: value}, f"{origin}-{index}")
                except (OSError, ValueError, RuntimeError):
                    flags.add("pdf_unavailable")
        if not candidates:
            flags.add("no_identifier")
        if any(re.search(r"(?:[.-]0{3,}|00ZZ)$", c["value"], re.I) for c in candidates):
            flags.add("possible_placeholder")
        for kind in ("doi", "arxiv_id"):
            if len({c["value"].casefold() for c in candidates if c["kind"] == kind}) > 1:
                flags.add("conflicting_" + kind)
        records.append({**record, "candidates": candidates, "flags": sorted(flags)})
    return {"schema": "local-bibliography-inventory-v1", "reviewed": False, "pdf_fallback": pdf, "count": len(records),
            "identified_candidates": sum(bool(r["candidates"]) for r in records), "unreadable": errors,
            "flags": dict(Counter(f for r in records for f in r["flags"])), "records": records}


def _editorial_context(page, markdown):
    """Private review copy only. Keep conditions intact or return a reading target."""
    import wiki_locator as wl
    sections, _ = wl.parse_wiki_text(markdown)
    nav = wl.unique_section(sections, "navigation")
    intro = ""
    if nav and nav.level == 2:
        intro = re.sub(r"\[\^[^\]\n]+\]", "", nav.text.partition("\n")[2]).strip()
    body = wl.unique_section(sections, "content")
    if not body or body.level != 2:
        return intro, {"status": "ambiguous" if any(s.slug == "content" for s in sections) else "missing"}
    if not any(line.strip() and not line.startswith("#") for line in body.text.splitlines()[1:]):
        return intro, {"status": "empty"}
    review = {"read_input": {"page": f"academic/wiki/papers/{page}.md", "section": body.slug}}
    if len(body.text) <= 12000:
        review.update(status="included", text=body.text)
    else:
        review.update(status="read_required", characters=len(body.text))
    return intro, review


def draft(pages, root=ROOT, *, pdf=False):
    """Make a private editorial starting point. No permission or version is inferred."""
    require(pages and len(pages) == len(set(pages)), "select distinct paper page names")
    editorial = {}
    rows = {r["page"]: r for r in _inventory(root, set(pages), pdf=pdf, editorial=editorial)["records"]}
    require(set(rows) == set(pages), "expected current paper page names without paths or extensions")
    selection = dict(schema=SCHEMA, edition="", title="", rights="", works=[], entries=[])
    bindings = []
    for page in pages:
        row = rows[page]
        page_hash, intro, review = editorial[page]
        # Keep internal provenance and ambiguous identifiers out of the editable public fields.
        key = "W-" + digest(page.encode())[:16]
        def single(kind):
            if any(flag in row["flags"] for flag in ("possible_placeholder", "multiple_sources", "unresolved_source")):
                return ""
            values = {c["value"].casefold(): c["value"] for c in row["candidates"] if c["kind"] == kind}
            return next(iter(values.values())) if len(values) == 1 else ""
        work = {k: row[k] for k in ("title", "authors", "year", "venue")}
        work.update(id=key, version="", doi=single("doi"), arxiv=single("arxiv_id"))
        selection["works"].append(work)
        selection["entries"].append(dict(id=key, kind="paper", role="summary", title=row["title"],
                                         body=intro, topics=[], citations=[dict(work=key, location="文献级定位")]))
        bindings.append({**row, "work": key, "page_sha256": page_hash, "content_review": review})
    return {"schema": "local-editorial-draft-v1", "reviewed": False, "bindings": bindings,
            "selection": selection}



def claim_draft(selectors, root=ROOT):
    """Local-only review envelope. No target prose enters the editable selection."""
    import claim_attribution
    import query_actions
    import query_evidence
    require(query_actions.scope_for() != "private", "private scope unavailable")
    with query_evidence.boundary():
        claims, products = claim_attribution.editorial_claims(root, selectors, query_actions.paper_section_version)
    selection = dict(schema=LOCAL_SELECTION, edition="", title="", rights="", works=[], entries=[], questions=[], relations=[])
    works = {}
    bindings = {}
    for selector in selectors:
        claim = claims[selector]
        entry = "E-" + digest(selector.encode())[:16]
        citations = {}
        for address in sorted(claim["papers"]):
            page = address.partition("#")[0]
            wid = "W-" + digest(Path(page).stem.encode())[:16]
            bib = products[address]["bibliography"]
            work = dict(id=wid, title=bib["title"], authors=bib["authors"], year=str(bib["date"])[:4],
                        venue=bib.get("venue") or "", version="", doi=bib.get("doi") or "",
                        arxiv=bib.get("arxiv_id") or bib.get("arxiv") or "")
            require(works.setdefault(wid, work) == work, "inconsistent paper identity")
            citations[wid] = dict(work=wid, location="文献级定位")
        role = "summary" if claim["role"] == "reported" else claim["role"]
        selection["entries"].append(dict(id=entry, kind="comparison" if role == "synthesis" else "statement",
                                         role=role, title="", body="", topics=[], citations=list(citations.values())))
        bindings[entry] = dict(selector=selector, **claim)
    selection["works"] = list(works.values())
    require(len(bindings) == len(selectors), "duplicate public entry identity")
    return dict(schema="local-claim-draft-v1", bindings=bindings, selection=selection)


def check_claims(draft, root=ROOT):
    """Validate the editable selection against live claims before projecting ordinary v2."""
    fields(draft, "schema bindings selection", "local claim draft")
    bindings = draft["bindings"]
    require(draft["schema"] == "local-claim-draft-v1" and isinstance(bindings, dict)
            and bindings and all(isinstance(b, dict) and isinstance(b.get("selector"), str)
                                 for b in bindings.values()), "invalid local claim bindings")
    live = claim_draft([b["selector"] for b in bindings.values()], root)
    require(encode(live["bindings"]) == encode(bindings), "claim bindings changed, review again")
    expected = live["selection"]
    selection = draft["selection"]
    # Earlier local envelopes used the public schema name inside the draft.
    require(isinstance(selection, dict) and selection.get("schema") in (LOCAL_SELECTION, V2),
            "expected editable claim selection")
    data = validate(dict(selection, schema=V2))
    works = {w["id"]: w for w in expected["works"]}
    entries = {e["id"]: e for e in expected["entries"]}
    require(set(entries) == {e["id"] for e in data["entries"]} and
            set(works) == {w["id"] for w in data["works"]}, "selection differs from bound entries or works")
    for w in data["works"]:
        for k, v in works[w["id"]].items():
            if v:
                require(w[k] == v, "bound bibliography changed: " + k)
    projected = []
    for entry in data["entries"]:
        ref = entries[entry["id"]]
        require(entry["role"] == ref["role"] and entry["kind"] == ref["kind"],
                "claim role or kind changed")
        require(sorted(c["work"] for c in entry["citations"]) == sorted(c["work"] for c in ref["citations"]),
                "claim citations do not match its papers")
        unit = bindings[entry["id"]]["unit"]
        body = entry["body"]
        if unit and unit["status"] == "draft":
            body = "【草稿，尚待复核】" + body
        if unit and unit["unresolved"]:
            body += "（仍有未核实的条件，使用前请核对相应文献。）"
        projected.append(dict(entry, body=body))
    public = validate_export(dict(data, entries=projected), bindings=bindings)
    review = digest(encode(dict(draft=draft, public=public)))
    return public, review


def build_claims(draft, dest, reviewed, root=ROOT):
    public, current = check_claims(draft, root)
    require(current == reviewed, "reviewed digest differs from claim draft")
    return build(public, dest, digest(encode(public)))


def preview_server(data, port):
    """Loopback preview. Requests cannot choose a filesystem path, another library or a provider."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    files = files_for(data)

    class Reader(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, payload, mime="application/json"):
            blob = payload if isinstance(payload, bytes) else encode(payload)
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(blob)))
            self.end_headers()
            self.wfile.write(blob)

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                if url.path in ("/", "/index.html"):
                    return self.reply(200, files["index.html"], "text/html")
                if url.path == "/library.json":
                    return self.reply(200, files["library.json"])
                if url.path == "/api/edition":
                    return self.reply(200, describe(data))
                action = {"/api/search": "search", "/api/ask": "ask", "/api/concept": "concept",
                          "/api/read": "read", "/api/related": "related",
                          "/api/compare": "compare"}.get(url.path)
                if action:
                    params = parse_qs(url.query, max_num_fields=10)
                    values = params.get("q" if action in ("search", "ask", "concept") else "id", [])
                    require(action == "compare" or len(values) == 1, "missing or repeated parameter")
                    return self.reply(200, query(data, action, values))
                self.reply(404, {"error": "not found"})
            except ValueError as e:
                self.reply(400, {"error": str(e)})

    return ThreadingHTTPServer(("127.0.0.1", port), Reader)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("inventory", help="private local metadata candidates, never a distributable manifest").add_argument(
        "--pdf", action="store_true", help="inspect local first-page identifiers for missing records")
    draft_cmd = sub.add_parser("draft", help="prepare explicitly selected local paper summaries for review")
    draft_cmd.add_argument("pages", nargs="+")
    draft_cmd.add_argument("--pdf", action="store_true")
    sub.add_parser("claim-draft", help="local review of explicit target::key claims").add_argument(
        "selectors", nargs="+")
    for cmd in ("check", "build", "claim-check", "claim-build"):
        p = sub.add_parser(cmd)
        p.add_argument("selection", type=Path)
        if cmd in ("build", "claim-build"):
            p.add_argument("destination", type=Path)
            p.add_argument("--reviewed-sha256", required=True)
    for cmd in ("verify", "serve", "search", "ask", "concept", "read", "related", "compare"):
        p = sub.add_parser(cmd)
        p.add_argument("directory", type=Path)
        if cmd == "serve":
            p.add_argument("--port", type=int, default=0)
        elif cmd != "verify":
            p.add_argument("terms", nargs="+" if cmd == "compare" else 1)
            if cmd in ("search", "related", "concept"):
                p.add_argument("--limit", type=int, default=12)
    args = parser.parse_args()
    if args.action == "inventory":
        return inventory(pdf=args.pdf)
    if args.action == "draft":
        return draft(args.pages, pdf=args.pdf)
    if args.action == "claim-draft":
        return claim_draft(args.selectors)
    if args.action in ("claim-check", "claim-build"):
        draft_data = decode(read_bytes(args.selection))
        if args.action == "claim-check":
            public, reviewed = check_claims(draft_data)
            return dict(**describe(public), reviewed_sha256=reviewed, preview=public)
        return build_claims(draft_data, args.destination, args.reviewed_sha256)
    if args.action in ("check", "build"):
        data = decode(read_bytes(args.selection))
        if args.action == "check":
            return describe(validate_export(data))
        return build(data, args.destination, args.reviewed_sha256)
    data = load_edition(args.directory)
    if args.action == "verify":
        return describe(data)
    if args.action == "serve":
        require(0 <= args.port <= 65535, "invalid port")
        with preview_server(data, args.port) as server:
            print(json.dumps({"preview": f"http://127.0.0.1:{server.server_port}/"}), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return {"stopped": True}
    return query(data, args.action, args.terms, getattr(args, "limit", 12))


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
