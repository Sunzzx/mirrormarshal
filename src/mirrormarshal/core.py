"""Build and compare deterministic SHA-256 manifests for directory trees."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
CHUNK_SIZE = 1024 * 1024


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise OSError("file changed while being hashed")
    return digest.hexdigest(), after.st_size


def _entry(path: Path) -> dict[str, Any]:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        return {"kind": "symlink", "target": os.readlink(path)}
    if stat.S_ISREG(info.st_mode):
        sha256, size = _hash_file(path)
        return {"kind": "file", "size": size, "sha256": sha256}
    if stat.S_ISDIR(info.st_mode):
        return {"kind": "directory"}
    return {"kind": "special", "mode": stat.S_IFMT(info.st_mode)}


def _root_hash(entries: dict[str, dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for name, entry in sorted(entries.items()):
        digest.update(name.encode("utf-8", errors="surrogateescape"))
        digest.update(b"\0")
        digest.update(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def create_manifest(root: str | Path) -> dict[str, Any]:
    """Scan a tree without following symlinks; fail closed on unreadable paths."""
    base = Path(root).expanduser().resolve(strict=True)
    if not base.is_dir():
        raise ValueError(f"root is not a directory: {base}")
    entries: dict[str, dict[str, Any]] = {}
    for current, dirs, files in os.walk(base, topdown=True, followlinks=False):
        directory = Path(current)
        dirs.sort()
        files.sort()
        symlink_dirs = [name for name in dirs if (directory / name).is_symlink()]
        dirs[:] = [name for name in dirs if name not in symlink_dirs]
        for name in dirs + files + symlink_dirs:
            item = directory / name
            entries[_relative(item, base)] = _entry(item)
    return {
        "format": "mirrormarshal-manifest",
        "version": FORMAT_VERSION,
        "algorithm": "sha256",
        "root_hash": _root_hash(entries),
        "entries": dict(sorted(entries.items())),
    }


def write_manifest(manifest: dict[str, Any], destination: str | Path) -> None:
    """Atomically write an indented UTF-8 manifest."""
    path = Path(destination).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    payload = json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def load_manifest(path: str | Path) -> dict[str, Any]:
    """Load and validate a manifest, including its aggregate root digest."""
    try:
        manifest = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read manifest: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != "mirrormarshal-manifest":
        raise ValueError("not a MirrorMarshal manifest")
    if manifest.get("version") != FORMAT_VERSION or manifest.get("algorithm") != "sha256":
        raise ValueError("unsupported manifest version or hash algorithm")
    entries = manifest.get("entries")
    if not isinstance(entries, dict) or any(not isinstance(k, str) or not isinstance(v, dict) for k, v in entries.items()):
        raise ValueError("manifest entries must map paths to objects")
    if manifest.get("root_hash") != _root_hash(entries):
        raise ValueError("manifest root hash does not match entries")
    return manifest


def compare_manifest(manifest: dict[str, Any], target: str | Path) -> dict[str, Any]:
    """Compare a trusted manifest against a restored directory tree."""
    expected = manifest["entries"]
    actual = create_manifest(target)["entries"]
    differences: list[dict[str, str]] = []
    matched = changed = missing = extra = 0
    for name in sorted(expected.keys() | actual.keys()):
        if name not in actual:
            status = "missing"
            missing += 1
        elif name not in expected:
            status = "extra"
            extra += 1
        elif expected[name] == actual[name]:
            matched += 1
            continue
        else:
            status = "changed"
            changed += 1
        differences.append({"path": name, "status": status})
    return {
        "format": "mirrormarshal-report",
        "expected_root_hash": manifest["root_hash"],
        "actual_root_hash": _root_hash(actual),
        "ok": not differences,
        "summary": {"matched": matched, "missing": missing, "extra": extra, "changed": changed, "errors": 0},
        "differences": differences,
    }
