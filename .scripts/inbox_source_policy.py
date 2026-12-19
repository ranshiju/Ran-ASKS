#!/usr/bin/env python3
"""Inbox source retention and bounded directory cleanup."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import stat
import sys
from collections.abc import Iterable
from contextlib import ExitStack, contextmanager
from itertools import chain
from pathlib import Path

SCHEMA = "inbox-source-retention-v1"
_MAX_MARKER_BYTES = 64 * 1024

_DIR_FD = ({os.open, os.stat, os.unlink, os.rmdir, os.readlink} <= os.supports_dir_fd
           and os.listdir in os.supports_fd and hasattr(os, "O_NOFOLLOW")
           and hasattr(os, "O_DIRECTORY"))
_EXPECTED_RACES = {errno.ENOENT, errno.ENOTEMPTY, errno.EEXIST, errno.ENOTDIR, errno.ELOOP}


@contextmanager
def _directory(root: Path, parts: tuple[str, ...]):
    """Anchor operations to a real directory, including each intervening parent."""
    if _DIR_FD:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with ExitStack() as stack:
            fd = os.open(root, flags)
            stack.callback(os.close, fd)
            for name in parts:
                fd = os.open(name, flags, dir_fd=fd)
                stack.callback(os.close, fd)
            yield Path(), fd
    else:
        path = root
        for name in ("", *parts):
            path = path / name
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                raise NotADirectoryError(errno.ENOTDIR, "unsafe inbox path", str(path))
        path.stat()  # Distinguish missing paths from inaccessible paths.
        yield path, None


def _rmdir_below(root: Path, parts: tuple[str, ...]) -> None:
    with _directory(root, parts[:-1]) as (base, fd):
        target = base / parts[-1]
        if stat.S_ISDIR(os.stat(target, dir_fd=fd, follow_symlinks=False).st_mode):
            os.rmdir(target, dir_fd=fd)
        else:
            raise NotADirectoryError(errno.ENOTDIR, "not a directory", str(target))


def _remove_finder_metadata(root: Path, parts: tuple[str, ...], removed: list[str]) -> None:
    with _directory(root, parts) as (base, fd):
        path = base / ".DS_Store"
        try:
            info = os.stat(path, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if stat.S_ISREG(info.st_mode):
            os.unlink(path, dir_fd=fd)
            removed.append(Path("inbox", *parts, path.name).as_posix())


def prune_empty_directories(repo: Path, directories: Iterable[Path], *,
                            removed_metadata: list[str] | None = None) -> list[str]:
    """Consume a postorder scan or a source's parents, never a recursive delete."""
    root = repo / "inbox"
    removed = []
    metadata = removed_metadata if removed_metadata is not None else []
    for directory in directories:
        if not directory.is_relative_to(root):
            continue
        parts = directory.relative_to(root).parts
        if any(p.startswith(".") or p in {"@eaDir", "#recycle", "source-retention"} for p in parts):
            continue
        try:
            _remove_finder_metadata(root, parts, metadata)
            if parts:  # The inbox root is permanent.
                _rmdir_below(root, parts)
                removed.append(directory.relative_to(repo).as_posix())
        except OSError as exc:
            if exc.errno not in _EXPECTED_RACES:
                print(f"WARN: inbox 目录清理失败 {directory}: {exc}", file=sys.stderr)
    return removed


def _policy_directory(repo: Path) -> str:
    return "source-retention" if (repo / "system-tools").is_dir() else ".source-retention"


def _marker_name(relative: str) -> str:
    return hashlib.sha256(relative.encode("utf-8")).hexdigest() + ".json"


def _policy(relative: str) -> dict:
    return {"schema": SCHEMA, "source": relative, "policy": "retain_original"}


def _remove_stale_marker(root: Path, path: Path, fd: int | None) -> bool:
    """Only retire our own unchanged records for definitely absent paths."""
    info = os.stat(path, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_MARKER_BYTES:
        return False
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags, dir_fd=fd), "rb") as handle:
        if not os.path.samestat(os.fstat(handle.fileno()), info):
            return False
        data = json.loads(handle.read(_MAX_MARKER_BYTES + 1))
    relative = data.get("source") if isinstance(data, dict) else None
    if not isinstance(relative, str) or data != _policy(relative) or path.name != _marker_name(relative):
        raise ValueError("invalid source retention marker")
    source = Path(relative)
    if (not source.parts or source.anchor or ".." in source.parts
            or source.as_posix() != relative or "\x00" in relative):
        raise ValueError("unsafe retained path")
    try:
        with _directory(root, source.parts[:-1]) as (parent, parent_fd):
            os.stat(parent / source.name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        current = os.stat(path, dir_fd=fd, follow_symlinks=False)
        if (os.path.samestat(current, info) and current.st_size == info.st_size
                and current.st_mtime_ns == info.st_mtime_ns and current.st_ctime_ns == info.st_ctime_ns):
            os.unlink(path, dir_fd=fd)
            return True
    return False


def _prune_retention(repo: Path, removed: list[str], metadata: list[str]) -> None:
    root = repo / "inbox"
    name = _policy_directory(repo)
    try:
        _remove_finder_metadata(root, (name,), metadata)
        with _directory(root, (name,)) as (base, fd):
            for entry in sorted(os.listdir(base if fd is None else fd)):
                if not entry.endswith(".json"):
                    continue
                try:
                    if _remove_stale_marker(root, base / entry, fd):
                        metadata.append(f"inbox/{name}/{entry}")
                except (OSError, ValueError, RecursionError) as exc:
                    print(f"WARN: inbox 保留标记未清理 {entry}: {exc}", file=sys.stderr)
        _rmdir_below(root, (name,))
        removed.append(f"inbox/{name}")
    except FileNotFoundError:
        pass
    except OSError as exc:
        if exc.errno not in _EXPECTED_RACES:
            print(f"WARN: inbox 保留目录清理失败 {name}: {exc}", file=sys.stderr)
        return

    # Drive installs this exact relative link. Never follow it or unlink other targets.
    if name == "source-retention":
        try:
            with _directory(root, ()) as (base, fd):
                link = base / ".source-retention"
                if (stat.S_ISLNK(os.stat(link, dir_fd=fd, follow_symlinks=False).st_mode)
                        and os.readlink(link, dir_fd=fd) == name):
                    os.unlink(link, dir_fd=fd)
                    metadata.append("inbox/.source-retention")
        except OSError as exc:
            if exc.errno not in _EXPECTED_RACES:
                print(f"WARN: inbox 兼容链接清理失败: {exc}", file=sys.stderr)


def cleanup_scanned_inbox(repo: Path, directories: Iterable[Path]) -> dict[str, list[str]]:
    """Whole-queue cleanup, including a root-only or already empty queue."""
    metadata = []
    removed = prune_empty_directories(repo, chain(directories, [repo / "inbox"]),
                                      removed_metadata=metadata)
    _prune_retention(repo, removed, metadata)
    return {key: values for key, values in (("removed_directories", removed),
                                            ("removed_metadata", metadata)) if values}


def _location(repo: Path, source: Path) -> tuple[Path, str] | None:
    repo = repo.resolve()
    source = Path(os.path.abspath(source))  # Retention follows the original path, even if replaced by a symlink.
    try:
        relative = source.relative_to(repo / "inbox").as_posix()
    except ValueError:
        return None
    directory = repo / "inbox" / _policy_directory(repo)
    if directory.is_symlink():
        raise ValueError("source retention directory must not be a symlink")
    return directory / _marker_name(relative), relative


def is_retained(repo: Path, source: Path) -> bool:
    location = _location(repo, source)
    if location is None:
        return False
    marker, relative = location
    if marker.is_symlink():
        raise ValueError("source retention marker must not be a symlink")
    if not marker.exists():
        return False
    data = json.loads(marker.read_text(encoding="utf-8"))
    if data != _policy(relative):
        raise ValueError("invalid source retention marker; refusing source cleanup")
    return True


def retain_original(repo: Path, source: Path) -> None:
    """Retain an inbox original across transactions and future scans, even if edited."""
    location = _location(repo, source)
    if location is None or is_retained(repo, source):
        return
    marker, relative = location
    marker.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: never overwrite a pre-existing lifecycle policy.
    try:
        with marker.open("x", encoding="utf-8") as handle:
            json.dump(_policy(relative), handle, ensure_ascii=False)
    except FileExistsError:
        if not is_retained(repo, source):
            raise ValueError("unable to retain inbox original")


def remaining_summary(repo: Path, results: Iterable[dict], *, limit: int = 20) -> dict:
    """Observe the post-run filesystem independently of the ingest result. Never delete here."""
    root = repo / "inbox"
    statuses = {item.get("file"): item.get("status") for item in results}
    counts = {}
    samples = []
    permanent = []
    errors = []

    def record(relative: str, reason: str) -> None:
        counts[reason] = counts.get(reason, 0) + 1
        if len(samples) < limit:
            samples.append({"path": "inbox/" + relative, "reason": reason})

    def visit(parts: tuple[str, ...]) -> None:
        try:
            with _directory(root, parts) as (base, fd):
                entries = sorted(os.listdir(base if fd is None else fd))
                if parts and not entries:
                    record("/".join(parts), "empty_directory")
                for name in entries:
                    relative = "/".join((*parts, name))
                    try:
                        mode = os.stat(base / name, dir_fd=fd, follow_symlinks=False).st_mode
                        if stat.S_ISLNK(mode):
                            reason = "symlink"
                        elif relative in {".gitkeep", "facts-pending.md"} and stat.S_ISREG(mode):
                            permanent.append(relative)
                            continue
                        elif relative == _policy_directory(repo) and stat.S_ISDIR(mode):
                            reason = "retention_directory"
                        elif name.startswith(".") or name in {"@eaDir", "#recycle"}:
                            reason = "hidden_or_system"
                        elif stat.S_ISDIR(mode):
                            visit((*parts, name))
                            continue
                        elif not stat.S_ISREG(mode):
                            reason = "special_entry"
                        elif is_retained(repo, root / relative):
                            reason = "protected_original"
                        else:
                            status = statuses.get(relative)
                            reason = ("still_present" if status in {"completed", "duplicate_found"}
                                      else status or "unprocessed_or_new")
                        record(relative, reason)
                    except (OSError, ValueError, RecursionError):
                        errors.append(relative)
        except (OSError, RecursionError):
            errors.append("/".join(parts) or ".")

    visit(())
    total = sum(counts.values())
    return {"verified": not errors, "permanent": permanent, "count": total,
            "by_reason": counts, "items": samples, "omitted": total - len(samples),
            "error_count": len(errors), "unverified_paths": errors[:limit]}
