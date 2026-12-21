"""Host-selected query resources and read receipts. No permissions from content."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
import json
import os
from pathlib import Path
import re

import lexical_relevance as lr
import source_locator as sl


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def receipt(kind, address, version, **metadata):
    identity = dict(kind=kind, address=address, version=version)
    return dict(id="K-" + digest(identity)[:24], **identity, **metadata)


def product_from_read(action, content):
    """Accept structured receipts only from completed content-reading actions."""
    if action not in {"knowledge_read", "read_section", "wiki_context"}:
        return None
    try:
        data = json.loads(content) if isinstance(content, str) else content
        if action == "wiki_context" or (action == "read_section" and "wiki" in data):
            data = data["wiki"]
        c = data["product_citation"]
        identity = {key: c[key] for key in ("kind", "address", "version")}
        if (c["id"] == receipt(**identity)["id"] and c["sources"]
                and ((action == "knowledge_read" and data["statement"] and c["address"] == data["id"])
                     or (action != "knowledge_read" and data["text"] and c["address"] == data["page"] + "#" + data["section"]))):
            return c
    except (TypeError, KeyError, ValueError):
        pass
    return None


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate access key")
    return dict(pairs)


def _manifest():
    location = os.environ.get("ASKS_QUERY_ACCESS")
    if location is None:
        return None
    path = Path(location)
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("invalid ASKS_QUERY_ACCESS")
    data = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    if (not isinstance(data, dict) or data.get("schema") != "query-access-v1"
            or set(data) - {"schema", "edition", "raw", "workspace_products", "scope"}
            or not isinstance(data.get("workspace_products", False), bool)
            or not isinstance(data.get("scope"), str) or not data["scope"].strip()
            or not isinstance(data.get("raw", {}), dict)):
        raise ValueError("invalid query access manifest")
    return data


def fingerprint():
    policy = _manifest()
    return digest(policy) if policy is not None else ""


def _range(locator):
    if isinstance(locator, str):
        path, _, lines = locator.partition("#")
        span = sl.line_range(lines)
        if (re.fullmatch(r"academic/raw/[^#\\\x00-\x1f]+\.(?:md|txt)", path)
                and Path(path).as_posix() == path and ".." not in Path(path).parts and span):
            return path, span
    raise ValueError("restricted: expected authorized academic text range")


def no_links(repo, relative):
    """Walk only a previously authorized path. Never resolve through a symlink."""
    p = repo
    for part in Path(relative).parts:
        if part in {"..", "/"}:
            raise ValueError("invalid query path")
        p = p / part
        if p.is_symlink():
            raise ValueError("query symlink forbidden")
    return p


class Access:
    def __init__(self, policy):
        self.limited = policy is not None
        self.workspace = not self.limited or policy.get("workspace_products", False)
        self.edition = None
        self.works = {}
        self.bindings = {}
        if not self.limited:
            return
        if "edition" in policy:
            import public_knowledge as pk
            spec = policy["edition"]
            if (not isinstance(spec, dict) or set(spec) != {"directory", "sha256"}
                    or not Path(spec["directory"]).is_absolute()):
                raise ValueError("invalid edition binding")
            data = pk.load_edition(Path(spec["directory"]))
            self.version = pk.describe(data)["sha256"]
            if self.version != spec["sha256"]:
                raise ValueError("edition version mismatch")
            self.edition = data
            self.works = {w["id"]: w for w in data["works"]}
        paths = set()
        for work, rule in policy.get("raw", {}).items():
            if work not in self.works and not (self.workspace and work.startswith("academic/raw/")):
                raise ValueError("unknown work binding")
            if rule in ("restricted", "not_distributed"):
                self.bindings[work] = rule
                continue
            if (not isinstance(rule, dict) or set(rule) != {"locator", "sha256"}
                    or not re.fullmatch("[0-9a-f]{64}", str(rule["sha256"]))):
                raise ValueError("invalid raw binding")
            path, span = _range(rule["locator"])
            if (path in paths or (work not in self.works and work != path)
                    or (work != path and path in policy["raw"])):
                raise ValueError("ambiguous raw binding")
            paths.add(path)
            self.bindings[work] = dict(rule, path=path, span=span)

    def authorized(self, locator):
        path, (start, end) = _range(locator)
        for binding in self.bindings.values():
            if (isinstance(binding, dict) and binding["path"] == path
                    and binding["span"][0] <= start <= end <= binding["span"][1]):
                return binding
        raise ValueError("restricted: no matching raw permission")

    @staticmethod
    def _snapshot(repo, binding):
        """Read only after authorization. A parsed text hash alone cannot authenticate its PDF."""
        try:
            path = binding["path"]
            target = no_links(repo, path)
            if not target.is_file():
                return "missing", [], {}
            data = target.read_bytes()
            if sha256(data).hexdigest() != binding["sha256"]:
                return "version_mismatch", [], {}
            origin = {}
            if path.startswith("academic/raw/sources/"):
                from source_ingest import binding_for_target
                receipt = binding_for_target(repo, target)
                if not receipt or receipt["status"] != "valid" or not receipt.get("parse_id"):
                    return "invalid_source", [], {}
                origin = {k: receipt[k] for k in ("source_id", "source_path", "parse_id")}
            lines = sl.split_source_lines(data.decode("utf-8"))
            if binding["span"][1] > len(lines):
                return "invalid_range", [], {}
            return "available", lines, origin
        except (ValueError, OSError):
            return "invalid_source", [], {}

    def availability(self, repo, work):
        binding = self.bindings.get(work, "not_distributed" if work in self.works else "restricted")
        if isinstance(binding, str):
            return {"status": binding}
        status, _, origin = self._snapshot(repo, binding)
        result = {"status": status, "sha256": binding["sha256"]}
        if status == "available":
            result.update(origin)
            result["read_input"] = {"locator": binding["locator"]}
        return result

    def references(self, repo, locators, issues=(), *, document_only=False):
        problems = {item.get("locator"): item["status"] for item in issues}
        sources = []
        for loc in dict.fromkeys(locators):
            path = loc.partition("#")[0]
            if not self.limited:
                raw = {"status": problems.get(loc, "not_checked")}
                if path.startswith("academic/raw/") and ".." not in Path(path).parts:
                    try:
                        if not no_links(repo, path).is_file():
                            raw = {"status": "missing"}
                    except (OSError, ValueError):
                        raw = {"status": "invalid_source"}
            else:
                raw = self.availability(repo, path)
                if raw["status"] == "available" and not document_only:
                    try:
                        self.authorized(loc)
                        raw["read_input"] = {"locator": loc}
                    except ValueError:
                        raw = {"status": "restricted"}
            sources.append({"location": loc, "raw": raw})
        return sources

    def read(self, repo, locator, limit):
        binding = self.authorized(locator)
        status, lines, origin = self._snapshot(repo, binding)
        if status != "available":
            raise ValueError(status)
        path, (start, end) = _range(locator)
        text = "\n".join(lines[start-1:end])
        if not text.strip() or len(text) > limit:
            raise ValueError(f"empty or oversized excerpt (limit {limit})")
        source = origin.get("source_path", path)
        return dict(locator=locator, path=source, read_path=path, **(origin or {"source_path": source}),
                    evidence_locator=locator, section=locator.split("#")[1], locator_status="present",
                    sha256=binding["sha256"], text=text, is_binary=source.endswith(".pdf"), companion_binding=None)

    def _address(self, entry):
        return f"edition:{self.edition['edition']}:{entry['id']}"

    def search(self, query, *, repo, topk, retrieval="lexical"):
        if self.workspace:
            import knowledge_store as ks
            if self.limited and retrieval != "lexical":
                raise ValueError("restricted: remote retrieval disabled")
            found = ks.search(query, repo=repo, topk=topk, retrieval=retrieval)
        else:
            found = dict(query=query, domain="academic", capability="lexical", candidates=[], issues=[])
        if not self.edition:
            return found
        for e in self.edition["entries"]:
            terms = [*e["topics"]]
            for ref in e["citations"]:
                work = self.works[ref["work"]]
                terms.extend([work["title"], *work["authors"], work["doi"], work["arxiv"]])
            body = e["body"] + "\n" + " ".join(terms)
            match = lr.match(query, e["title"], body)
            if match["term_coverage"]:
                address = self._address(e)
                found["candidates"].append(dict(id=address, kind=e["kind"], title=e["title"],
                    content_role=e["role"], lexical_match=match, **lr.excerpt(query, body),
                    evidence_read=False, read_action="knowledge_read", read_input={"unit_id": address}))
        found["candidates"].sort(key=lambda c: (*lr.rank_key(c["lexical_match"]), c["id"]))
        found["candidates"] = found["candidates"][:max(1, min(20, topk))]
        return found

    def entry(self, repo, address):
        for entry in self.edition["entries"] if self.edition else ():
            if self._address(entry) == address:
                sources = [dict(work=self.works[c["work"]], location=c["location"],
                                raw=self.availability(repo, c["work"])) for c in entry["citations"]]
                record = receipt("edition", address, self.version, title=entry["title"],
                                 role=entry["role"], sources=sources)
                return dict(id=address, title=entry["title"], kind=entry["kind"],
                            content_role=entry["role"], statement=entry["body"], product_citation=record)
        raise ValueError("unknown edition entry")


_ACCESS = ContextVar("query_access", default=None)


@contextmanager
def boundary():
    if _ACCESS.get() is not None:
        yield _ACCESS.get()
        return
    access = Access(_manifest())
    token = _ACCESS.set(access)
    try:
        yield access
    finally:
        _ACCESS.reset(token)


def current():
    return _ACCESS.get() or Access(_manifest())
