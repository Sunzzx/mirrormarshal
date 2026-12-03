# MirrorMarshal

**A portable SHA-256 inventory for answering one recovery question: did the restored tree actually come back intact?**

MirrorMarshal creates a deterministic manifest of a directory, then compares a restored/extracted directory against that saved inventory. It flags missing, extra, changed, and mismatched filesystem entries without writing to either tree. It is intentionally backend-agnostic: use it after restoring from cloud backup, removable media, an archive, or a migration.

## Why

A backup job reporting success does not prove that a restore contains the files you expected. In a widely discussed Backblaze recovery incident, a user described being forced to manually cross-check millions of files and still lacking a clear account of what was missing or corrupted ([Hacker News discussion, 203 points](https://news.ycombinator.com/item?id=29533753)). Restore drills and integrity checks are also an active operational concern in current engineering issue threads ([example](https://github.com/RyderFreeman4Logos/verbatim/issues/334)). MirrorMarshal makes the comparison portable: capture a manifest before backup, then check the restored tree on any machine with Python.

## Features

- SHA-256 hashes files in bounded 1 MiB chunks; no content is held fully in memory.
- Deterministic root digest over sorted relative paths and entry metadata.
- Detects missing, extra, and content/type/metadata differences; preserves empty directories.
- Records symlinks as link text and never follows them.
- Detects files that change while being hashed rather than silently recording a torn read.
- Writes a JSON manifest atomically; validates its format and digest before comparison.
- Read-only comparison: the scanned source and restore are never modified.
- Python standard library only; no service, credentials, or external dependency.

## Install

Python 3.10+:

```sh
python -m pip install .
```

Or run from a checkout:

```sh
PYTHONPATH=src python -m mirrormarshal --help
```

## Usage

Create and store a baseline manifest somewhere *outside* the tree being backed up:

```sh
mirrormarshal snapshot /data/project --output /safe/offline/project.marshal.json
```

After restoring the backup:

```sh
mirrormarshal compare /safe/offline/project.marshal.json /restore/project
```

Example output:

```text
MISMATCH: 812 matched; 2 missing; 1 extra; 1 changed
changed notes/today.txt
missing archive/old.tar
extra restore/debug.log
Actual root SHA-256: 7d...c4
```

The compare command exits `0` for a complete match, `1` when differences are found, and `2` for invalid input or scan/manifest errors. Use `--json` for a stable machine-readable report suitable for CI:

```sh
mirrormarshal compare baseline.json restored-tree --json > restore-report.json
```

For backups stored as archives, extract to a disposable directory first and compare that extraction. Keep the manifest separately from the backup so one failure cannot destroy both the data and its reference inventory.

## Manifest format

A manifest is UTF-8 JSON with a format/version marker, algorithm, entries keyed by relative POSIX path, and a root SHA-256 digest. Regular files have size and file hash; symlinks have their literal target; directories are explicit (including empty directories). Filesystem timestamps and permissions are deliberately not part of equality, so restoration across filesystems does not create metadata-only mismatches. The root digest commits to entry paths and recorded content/type, not to absolute source paths.

## Python API

```python
from mirrormarshal import create_manifest, write_manifest, load_manifest, compare_manifest

baseline = create_manifest("/data/project")
write_manifest(baseline, "baseline.json")
report = compare_manifest(load_manifest("baseline.json"), "/restore/project")
assert report["ok"]
```

`compare_manifest` returns `ok`, expected/actual root hashes, summary counts (`matched`, `missing`, `extra`, `changed`, `errors`), and a sorted list of path/status differences. Filesystem read errors fail closed with an exception; the CLI reports these as exit status 2.

## Architecture

- `core.py`: bounded-memory file hashing, non-following tree traversal, atomic manifest persistence, schema/digest validation, and deterministic set comparison.
- `cli.py`: `snapshot` and `compare` commands with human and JSON output and automation-friendly exit codes.
- `tests/`: standard-library `unittest` cases for round-trip integrity, mismatch classes, symlink safety, and manifest rejection.

## Tests

```sh
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the suite on Python 3.10 through 3.13 and smoke-tests the installed CLI.

## Limitations

- The baseline must be created before the failure and stored independently; a manifest cannot recover deleted data.
- A full comparison reads and hashes every regular file in both the baseline operation and restored tree. It is I/O-bound for large datasets; no unsafe metadata-only shortcut is used.
- It scans ordinary files, directories, symlinks, and records special filesystem nodes by type. It does not capture ownership, permissions, ACLs, extended attributes, hard-link relationships, sparse extents, or application/database consistency.
- The scan is not a filesystem-wide atomic snapshot. Files that mutate during an individual hash are rejected, but use filesystem snapshots or quiesce writers for a globally consistent baseline.
- The SHA-256 manifest is an integrity reference, not an authenticity signature. Protect it from unauthorized replacement and sign it externally when adversarial tampering is in scope.
- Archive extraction security and archive-specific metadata verification are out of scope.

## Roadmap

Potential extensions include signed manifests, archive-aware safe extraction, resumable scans, and policy filters. These are not included in this release.

## License

MIT. See [LICENSE](LICENSE).
