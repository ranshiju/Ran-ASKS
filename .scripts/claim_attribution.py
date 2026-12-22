"""Reviewed claim-to-paper links. No knowledge text storage or semantic inference."""
from __future__ import annotations

from contextlib import nullcontext
import json
import re

import knowledge_store as ks
import query_evidence as ev
import wiki_locator as wl

SCHEMA = "claim-attribution-v1"
WIKI = re.compile(r"academic/wiki/(comparisons|reviews)/[\w.-]+\.md")
PAPER_PAGE = re.compile(r"academic/wiki/papers/[\w.-]+\.md")
PAPER = re.compile(PAPER_PAGE.pattern + r"#[\w-]+")
DIRECTORY = "academic/knowledge/attributions"
SKIP = {"navigation", "sources", "来源", "导航", "references", "参考文献", "研究方向定位"}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def parse_json(text):
    def unique(pairs):
        _require(len(dict(pairs)) == len(pairs), "duplicate attribution key")
        return dict(pairs)
    _require(len(text) <= 256000, "attribution too large")
    return json.loads(text, object_pairs_hook=unique)


def _path(repo, target):
    _require(ev.current().workspace, "workspace products not authorized")
    _require(WIKI.fullmatch(target) or ks.KU_ID.fullmatch(target), "invalid attribution target")
    return ev.no_links(repo, f"{DIRECTORY}/{ev.digest(target)}.json")


def _validate(items):
    _require(isinstance(items, dict) and len(items) <= 100, "invalid claim map")
    papers = set()
    spans = {}
    for key, item in items.items():
        _require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", key) and isinstance(item, dict)
                 and set(item) == {"role", "papers", "section", "line", "start", "end", "context"},
                 "invalid claim fields")
        _require(isinstance(item["section"], str) and len(item["section"]) <= 300
                 and all(re.fullmatch("[a-f0-9]{64}", item[k]) for k in ("line", "context"))
                 and all(type(item[k]) is int for k in ("start", "end"))
                 and 0 <= item["start"] < item["end"], "invalid claim anchor")
        neighbors = spans.setdefault((item["section"], item["line"]), [])
        _require(all(item["end"] <= lo or hi <= item["start"] for lo, hi in neighbors),
                 "overlapping claim anchors")
        neighbors.append((item["start"], item["end"]))
        refs = item["papers"]
        _require(isinstance(refs, dict) and refs and all(
            PAPER.fullmatch(a) and re.fullmatch(r"K-[0-9a-f]{24}", ref) for a, ref in refs.items()),
            "expected paper Wiki section addresses and read IDs")
        n = len({a.partition("#")[0] for a in refs})
        _require((item["role"] == "reported" and n == 1) or
                 (item["role"] == "synthesis" and n >= 2) or item["role"] == "interpretation",
                 "invalid claim role or paper count")
        papers.update(refs)
    _require(len(papers) <= 32, "too many distinct paper sections")


def _registration(path):
    _require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 256000, "invalid attribution file")
    data = parse_json(path.read_text(encoding="utf-8"))
    _require(isinstance(data, dict) and set(data) == {"schema", "target", "items"}
             and data["schema"] == SCHEMA and isinstance(data["target"], str)
             and (WIKI.fullmatch(data["target"]) or ks.KU_ID.fullmatch(data["target"]))
             and path.name == ev.digest(data["target"]) + ".json", "invalid attribution identity")
    _validate(data["items"])
    return data


def _load(path, target):
    if not path.exists():
        return {}
    data = _registration(path)
    _require(data["target"] == target, "invalid attribution target")
    return data["items"]


def _target(target, record=None, snapshot=None, sections=None):
    if record is not None:
        _require(record["kind"] == "statement" and record["status"] in {"draft", "current", "accepted"}
                 and record.get("evidence") and record["origin_kind"] == "synthesis",
                 "expected active synthesis Statement")
        context = [record.get(k) for k in ("title", "status", "origin_kind", "claim_mode",
                                           "content_role", "unresolved")]
        return record["statement"], [], ev.digest(context)
    meta = wl.wiki_metadata(snapshot)
    _require(meta.get("type") == WIKI.fullmatch(target)[1][:-1] and meta.get("status") == "current",
             "expected current comparison or review")
    return snapshot, sections, ev.digest([meta.get("title"), meta["type"], meta["status"]])


def _lines(text, sections):
    """Bind the line to its actual section. Heading and navigation text is ineligible."""
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(("#", "[^", "---", "~~~", "```")):
            continue
        section = ""
        if sections:
            parents = [s for s in sections if s.start_line < number <= s.end_line and s.level >= 2]
            if not parents or any(s.slug in SKIP or not wl.unique_section(sections, s.slug) for s in parents):
                continue
            section = parents[-1].slug
        yield number, section, line


def _anchor(spec, lines, context):
    _require(isinstance(spec, dict) and set(spec) == {"excerpt", "role", "papers"},
             "expected excerpt, role and papers")
    excerpt = spec["excerpt"]
    _require(isinstance(excerpt, str) and excerpt.strip(), "empty claim")
    matches = [(sec, line) for _, sec, line in lines if excerpt in line]
    _require(len(matches) == 1 and matches[0][1].find(excerpt) == matches[0][1].rfind(excerpt),
             "expected a unique single-line claim")
    section, line = matches[0]
    start = line.index(excerpt)
    return dict(role=spec["role"], papers=spec["papers"], section=section, line=ev.digest(line),
                start=start, end=start + len(excerpt), context=context)


def _check_paper(c, address):
    b = c["bibliography"]
    _require(c["address"] == address and b.get("status") == "current"
             and isinstance(b.get("title"), str) and b["title"].strip()
             and isinstance(b.get("authors"), list) and b["authors"]
             and all(isinstance(a, str) and a.strip() for a in b["authors"])
             and b.get("date"), "incomplete paper attribution")


def _paper(repo, address, reader):
    page, _, slug = address.partition("#")
    try:
        _require(ev.no_links(repo, page).is_file(), "missing paper")
        c = reader(page, slug)["product_citation"]
        _check_paper(c, address)
        return c
    except (KeyError, ValueError, OSError, TypeError):
        return None


def _paper_products(repo, page, addresses, identity):
    """One snapshot per requested paper, even when several products cite it."""
    try:
        path = ev.no_links(repo, page)
        _require(path.is_file(), "missing paper")
        text = path.read_text(encoding="utf-8")
        sections, _ = wl.parse_wiki_text(text)
        meta = wl.wiki_metadata(text)
    except (OSError, ValueError, RecursionError):
        return {}
    versions = {}
    for address in addresses:
        section = wl.unique_section(sections, address.partition("#")[2])
        if section is None:
            continue
        try:
            product = identity(page, sections, section, meta)
            if product:
                _check_paper(product, address)
                versions[address] = product
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return versions


def impact(repo, pages, identity):
    """Find direct, registered dependencies only. Never open targets or grant evidence."""
    _require(ev.current().workspace, "workspace products not authorized")
    _require(pages and all(PAPER_PAGE.fullmatch(page) for page in pages), "expected academic paper Wiki paths")
    requested = dict.fromkeys(pages)
    directory = ev.no_links(repo, DIRECTORY)
    matches, errors, dependencies = [], [], {}
    try:
        files = sorted(p for p in directory.iterdir() if p.suffix == ".json")
    except FileNotFoundError:
        files = []
    for path in files:
        try:
            data = _registration(path)
        except (ValueError, TypeError, KeyError, OSError, RecursionError):
            errors.append(dict(file=path.name, reason="invalid_or_unreadable_registration"))
            continue
        for key, item in data["items"].items():
            refs = {}
            for address, expected in item["papers"].items():
                page = address.partition("#")[0]
                if page in requested:
                    dependencies.setdefault(page, set()).add(address)
                    refs[address] = expected
            if refs:
                matches.append((data["target"], key, item["section"], item["role"], refs))
    versions = {}
    for page, addresses in dependencies.items():
        versions.update({a: c["id"] for a, c in _paper_products(repo, page, addresses, identity).items()})
    results, review = [], set()
    for target, key, section, role, refs in sorted(matches):
        issues = []
        for address, expected in refs.items():
            if versions.get(address) != expected:
                issues.append(dict(address=address, reason="paper_changed" if address in versions else "paper_unavailable"))
        if issues:
            review.add(target)
        results.append(dict(target=target, key=key, section=section, role=role,
                            status="needs_review" if issues else "unchanged", dependencies=sorted(refs), issues=issues))
    return dict(scope="registered_paper_versions_only", pages=list(requested),
                complete=not errors, errors=errors, registrations_checked=len(files) - len(errors),
                pages_checked=len(dependencies), sections_checked=sum(map(len, dependencies.values())),
                matched_claims=len(results), needs_review=sum(bool(r["issues"]) for r in results),
                review_targets=sorted(review), items=results)


def _inspect(repo, items, view, reader, selected=None, *, products=None):
    text, sections, context = view
    lines = {}
    for number, section, line in _lines(text, sections):
        lines.setdefault((section, ev.digest(line)), []).append((number, line))
    cache, results, refs = {}, [], {}
    for key, item in items.items():
        section = item["section"]
        if selected is not None:
            owner = wl.unique_section(sections, section)
            if not owner or not (selected.start_line <= owner.start_line <= selected.end_line):
                continue
        matches = lines.get((section, item["line"]), [])
        row = dict(key=key, role=item["role"], section=section, papers=[])
        issues = []
        if context != item["context"]:
            issues.append({"reason": "context_changed"})
        if len(matches) != 1 or item["end"] > len(matches[0][1]):
            issues.append({"reason": "target_changed_or_ambiguous"})
        else:
            number, line = matches[0]
            row["span"] = [number - (selected.start_line if selected else 1), item["start"], item["end"]]
            # The read already contains full lines. Retain inline excerpts for
            # shorter subclaims and for standalone maintenance reports.
            if selected is None or item["start"] or item["end"] < len(line):
                row["excerpt"] = line[item["start"]:item["end"]]
        for address, expected in item["papers"].items():
            if address not in cache:
                cache[address] = products.get(address) if products is not None else _paper(repo, address, reader)
                refs[address] = "p" + str(len(refs) + 1)
            row["papers"].append(refs[address])
            paper = cache[address]
            if not paper or expected != paper["id"]:
                issues.append(dict(reason="paper_changed" if paper else "paper_unavailable",
                                   address=address, expected=expected, current=paper and paper["id"]))
        row["status"] = "needs_review" if issues else "current"
        if issues:
            row["issues"] = issues
        results.append(row)
    return dict(scope="listed_spans_only", items=results, papers={
        refs[a]: {k: v for k, v in c.items() if k not in {"id", "kind"}} if c
        else dict(address=a, status="unavailable") for a, c in cache.items()})


def attach(repo, result, reader, *, snapshot=None, sections=None, selected=None, record=None):
    target = result.get("page") or result["id"]
    if not (WIKI.fullmatch(target) or ks.KU_ID.fullmatch(target)):
        return
    try:
        items = _load(_path(repo, target), target)
        if not items:
            return
        view = _target(target, record, snapshot, sections)
        report = _inspect(repo, items, view, reader, selected)
        if report["items"]:
            for row in report["items"]:
                if row["status"] == "current":
                    row["id"] = ev.claim_receipt(result, row, report["papers"])["id"]
            result["claim_attribution"] = report
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        result["claim_attribution"] = dict(status="needs_review", reason="invalid_attribution_or_target")


def _target_snapshot(repo, target):
    record = None
    if ks.KU_ID.fullmatch(target):
        record = ks.read(target, repo=repo)
        view = _target(target, record=record)
        version = record["snapshot_sha256"]
    else:
        snapshot = ev.no_links(repo, target).read_text(encoding="utf-8")
        sections, _ = wl.parse_wiki_text(snapshot)
        _require(sections, "no Wiki sections")
        view = _target(target, snapshot=snapshot, sections=sections)
        version = ev.digest(snapshot)
    return view, version, record


def editorial_claims(repo, selectors, identity):
    """Private review input from explicit selectors. Resolve only their paper sections."""
    _require(ev.current().workspace, "workspace products not authorized")
    _require(isinstance(selectors, list) and 0 < len(selectors) <= 20000
             and all(isinstance(v, str) for v in selectors) and len(set(selectors)) == len(selectors),
             "select distinct registered claims")
    grouped, requested, dependencies = {}, {}, {}
    for selector in selectors:
        target, sep, key = selector.rpartition("::")
        _require(sep and key, "expected target::claim-key")
        grouped.setdefault(target, []).append(key)
    for target, keys in grouped.items():
        registered = _load(_path(repo, target), target)
        _require(all(k in registered for k in keys), "unregistered claim")
        requested[target] = {k: registered[k] for k in keys}
        for item in requested[target].values():
            for address in item["papers"]:
                dependencies.setdefault(address.partition("#")[0], set()).add(address)
    products = {}
    for page, addresses in dependencies.items():
        products.update(_paper_products(repo, page, addresses, identity))
    claims = {}
    for target, items in requested.items():
        view, _, record = _target_snapshot(repo, target)
        report = _inspect(repo, items, view, None, products=products)
        for row in report["items"]:
            key = row["key"]
            selector = target + "::" + key
            _require(row["status"] == "current", f"claim needs review: {selector}")
            source = items[key]
            claims[selector] = dict(section=row["section"], role=row["role"], excerpt=row["excerpt"],
                                    binding=ev.digest(source), papers=source["papers"],
                                    unit={k: record.get(k) for k in ("revision", "status", "claim_mode", "unresolved")}
                                    if record else None)
    return claims, products


def manage(repo, target, reader, *, patch=None, reviewed=None):
    """Check or preview one target. Apply only a matching preview, protecting other items."""
    path = _path(repo, target)
    with ks.lock(repo, "claims:" + target) if reviewed is not None else nullcontext():
        old = _load(path, target)
        view, version, _ = _target_snapshot(repo, target)
        if patch is None:
            _require(reviewed is None, "missing attribution patch")
            return _inspect(repo, old, view, reader)
        _require(isinstance(patch, dict) and patch, "empty attribution patch")
        updated = dict(old)
        lines = list(_lines(*view[:2]))
        for key, spec in patch.items():
            if spec is None:
                _require(key in old, "unknown claim removal")
                del updated[key]
            else:
                updated[key] = _anchor(spec, lines, view[2])
        _validate(updated)
        report = _inspect(repo, {k: updated[k] for k in patch if k in updated}, view, reader)
        _require(all(r["status"] == "current" for r in report["items"]), "stale or unavailable paper read")
        data = dict(schema=SCHEMA, target=target, items=updated)
        payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        _require(len(payload.encode()) <= 256000, "attribution file too large")
        digest = ev.digest([old, version, data])
        if reviewed is not None:
            _require(reviewed == digest, "stale or unreviewed attribution plan")
            if updated != old:
                ks.atomic_text(path, payload)
        return dict(target=target, reviewed_sha256=digest, applied=reviewed is not None,
                    changed=sorted(k for k in patch if updated.get(k) != old.get(k)),
                    removed=sorted(set(old) - set(updated)), preview=report)
