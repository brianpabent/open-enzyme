#!/usr/bin/env python3
"""Fetch and checksum-verify frozen external inputs and pinned ProteinMPNN code/weights for COMP-051.

This script only retrieves and verifies preregistered source bytes under `.comp-runtime-env/inputs/`.
It performs no result-bearing analysis and writes nothing to `outputs/`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANIFEST_PATH = HERE / "inputs" / "source-manifest.json"
RULES_PATH = HERE / "inputs" / "design-rules.json"
DEST = HERE / ".comp-runtime-env" / "inputs"


def sha256_file(path: Path, chunk_bytes: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_bytes), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path: Path, expected_bytes: int, expected_sha: str, chunk_bytes: int) -> None:
    if not path.is_file():
        raise RuntimeError(f"Missing required file: {path}")
    actual_bytes = path.stat().st_size
    if actual_bytes != expected_bytes:
        raise RuntimeError(
            f"{path.name}: expected {expected_bytes} bytes, found {actual_bytes}"
        )
    actual_sha = sha256_file(path, chunk_bytes)
    if actual_sha != expected_sha:
        raise RuntimeError(
            f"{path.name}: expected SHA-256 {expected_sha}, found {actual_sha}"
        )


def download_url(url: str, destination: Path, user_agent: str, timeout: int, chunk_bytes: int) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        with destination.open("wb") as handle:
            shutil.copyfileobj(response, handle, chunk_bytes)


def fetch_direct(
    source: dict[str, object],
    user_agent: str,
    timeout: int,
    chunk_bytes: int,
) -> Path:
    target = DEST / str(source["local_name"])
    expected_bytes = int(source["bytes"])
    expected_sha = str(source["sha256"])
    if target.is_file():
        try:
            verify_file(target, expected_bytes, expected_sha, chunk_bytes)
            return target
        except RuntimeError:
            target.unlink()
    with tempfile.NamedTemporaryFile(dir=DEST, delete=False) as temp:
        partial = Path(temp.name)
    try:
        download_url(str(source["url"]), partial, user_agent, timeout, chunk_bytes)
        verify_file(partial, expected_bytes, expected_sha, chunk_bytes)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def safe_extract_tar_gz(archive_path: Path, extract_parent: Path) -> None:
    resolved_parent = extract_parent.resolve()
    with tarfile.open(archive_path, "r:gz") as bundle:
        for member in bundle.getmembers():
            if member.issym() or member.islnk():
                raise RuntimeError(f"Refusing symlink/hardlink tar member: {member.name}")
            candidate = (resolved_parent / member.name).resolve()
            if candidate != resolved_parent and resolved_parent not in candidate.parents:
                raise RuntimeError(f"Tar member escapes destination: {member.name}")
        bundle.extractall(resolved_parent, filter="data")


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    chunk_bytes = int(rules["runtime"]["hash_chunk_bytes"])
    timeout = int(rules["runtime"]["download_timeout_seconds"])
    user_agent = str(rules["runtime"]["download_user_agent"])

    DEST.mkdir(parents=True, exist_ok=True)
    receipt_path = DEST / "fetch-receipt.json"
    verified_committed: list[dict[str, object]] = []
    verified_external: list[dict[str, object]] = []

    try:
        for item in manifest["committed_inputs"]:
            path = HERE / str(item["relative_path"])
            verify_file(path, int(item["bytes"]), str(item["sha256"]), chunk_bytes)
            verified_committed.append(
                {
                    "id": item["id"],
                    "relative_path": item["relative_path"],
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path, chunk_bytes),
                }
            )

        for source in manifest["external_sources"]:
            archive = fetch_direct(source, user_agent, timeout, chunk_bytes)
            record: dict[str, object] = {
                "id": source["id"],
                "local_name": archive.name,
                "bytes": archive.stat().st_size,
                "sha256": sha256_file(archive, chunk_bytes),
            }
            if "extracted_root" in source:
                extracted_root = DEST / str(source["extracted_root"])
                members = list(source.get("verified_members", []))
                need_extract = not extracted_root.is_dir()
                if not need_extract:
                    for member in members:
                        m_path = extracted_root / str(member["member_path"])
                        try:
                            verify_file(
                                m_path,
                                int(member["bytes"]),
                                str(member["sha256"]),
                                chunk_bytes,
                            )
                        except RuntimeError:
                            need_extract = True
                            break
                if need_extract:
                    if extracted_root.exists():
                        shutil.rmtree(extracted_root)
                    safe_extract_tar_gz(archive, DEST)
                verified_members: list[dict[str, object]] = []
                for member in members:
                    m_path = extracted_root / str(member["member_path"])
                    verify_file(
                        m_path,
                        int(member["bytes"]),
                        str(member["sha256"]),
                        chunk_bytes,
                    )
                    verified_members.append(
                        {
                            "member_path": member["member_path"],
                            "bytes": m_path.stat().st_size,
                            "sha256": sha256_file(m_path, chunk_bytes),
                        }
                    )
                record["verified_members"] = verified_members
            verified_external.append(record)
    except Exception as exc:
        receipt_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "status": "FAILED",
                    "failure_type": type(exc).__name__,
                    "failure": str(exc),
                    "verified_committed": verified_committed,
                    "verified_external": verified_external,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"COMP-051 input verification failed: {exc}", file=sys.stderr)
        return 2

    receipt_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "VERIFIED",
                "verified_committed": verified_committed,
                "verified_external": verified_external,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"Verified {len(verified_committed)} committed inputs and "
        f"{len(verified_external)} external archives in {DEST}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
