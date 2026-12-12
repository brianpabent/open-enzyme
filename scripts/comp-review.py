#!/usr/bin/env python3
"""Exact-artifact push-review packetizer and deterministic receipt finalizer.

Every tracked design/input/output file, imported repository-local decision
library, and current wiki page that names the COMP is assigned to a complete
shard inventory. A subscription-backed Bazaar reviewer inspects the exact
packet and writes the structured review; this script validates the snapshot
binding, authoring gates, deterministic blocks, and manifest check before
writing receipts, updating state, committing, or pushing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)

DEFAULT_PROMPT = Path("scripts/comp-review-prompt.md")
SHARD_CHARS = 180_000
TEXT_SUFFIXES = {
    ".md", ".py", ".json", ".csv", ".tsv", ".txt", ".yaml", ".yml",
    ".fasta", ".fa", ".toml", ".sh", ".r", ".xml", ".html", ".jsonl", ".log",
    ".pdb", ".pdbqt", ".gitignore", ".gitkeep",
}
COMP_RE = re.compile(r"^(comp-\d{3})(?:-|$)")
ELIGIBILITY = {"eligible", "eligible_with_warning", "blocked"}
VERDICTS = {"clean", "clean_with_limitations", "action_required", "quantitative_verdict_invalid"}


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=check)


def safe_path(raw: str) -> Path:
    candidate = (ROOT / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
    if candidate != ROOT and ROOT not in candidate.parents:
        raise ValueError(f"path escapes repository: {raw}")
    return candidate


def resolve_comp(raw: str) -> tuple[Path, str, str]:
    direct = safe_path(raw.rstrip("/"))
    if direct.is_dir():
        candidates = [direct]
    else:
        token = Path(raw.rstrip("/")).name
        candidates = [Path(p).resolve() for p in glob.glob(f"wiki/etc/experiments/{token}*") if Path(p).is_dir()]
    if len(candidates) != 1:
        raise SystemExit(f"Expected one COMP for {raw!r}; found {len(candidates)}")
    comp_dir = candidates[0]
    match = COMP_RE.match(comp_dir.name)
    if not match:
        raise SystemExit(f"Not a comp-NNN directory: {comp_dir}")
    return comp_dir, comp_dir.relative_to(ROOT).as_posix(), match.group(1)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tracked_files(comp_rel: str) -> list[Path]:
    result = run(["git", "ls-files", "--", comp_rel])
    return [safe_path(line) for line in result.stdout.splitlines() if line and "/reviews/" not in f"/{line}/"]


def create_push_manifest(comp_rel: str, manifest_path: Path) -> str:
    command = [
        sys.executable, "scripts/comp-review-manifest.py", "create",
        "--phase", "push", "--comp-dir", comp_rel, "--output", str(manifest_path),
    ]
    result = run(command)
    return result.stdout.strip().splitlines()[-1]


def verify_authoring_gates(comp_dir: Path) -> dict[str, object]:
    if (comp_dir / "quarantine.json").is_file():
        result = run(
            [
                sys.executable,
                "scripts/check-comp-disposition.py",
                "--comp-dir",
                str(comp_dir),
            ],
            check=False,
        )
        if result.returncode:
            return {
                "status": "quarantined",
                "valid": False,
                "details": [
                    "quarantine binding invalid: "
                    + (result.stderr or result.stdout).strip()[:1000]
                ],
            }
        return {
            "status": "quarantined",
            "valid": True,
            "details": [
                "Current artifact is hash-bound by quarantine.json and excluded "
                "from execution, routine push review, propagation, and synthesis; "
                "historical authoring receipts remain provenance, not current approval"
            ],
        }
    reviews = comp_dir / "reviews"
    pre_paths = (
        reviews / "pre-run.manifest.json",
        reviews / "pre-run.md",
    )
    post_paths = (
        reviews / "post-run.manifest.json",
        reviews / "post-run.md",
    )
    paths = pre_paths + post_paths
    present = [path.exists() for path in paths]
    if not any(present):
        return {"status": "legacy", "valid": True, "details": ["COMP predates authoring-time gates"]}
    if not any(path.exists() for path in pre_paths) and all(
        path.is_file() for path in post_paths
    ):
        result = run(
            [
                sys.executable,
                "scripts/comp-review-manifest.py",
                "check-legacy-post",
                "--comp-dir",
                str(comp_dir),
            ],
            check=False,
        )
        if result.returncode:
            return {
                "status": "legacy_post_run_review",
                "valid": False,
                "details": [
                    "legacy post-run binding invalid: "
                    + (result.stderr or result.stdout).strip()[:1000]
                ],
            }
        return {
            "status": "legacy_post_run_review",
            "valid": True,
            "details": [
                "COMP predates Gate 1; an independent exact post-run review "
                "binds the current artifact and proposed interpretation surfaces"
            ],
        }
    result = run(
        [
            sys.executable,
            "scripts/comp-review-manifest.py",
            "check-lifecycle",
            "--comp-dir",
            str(comp_dir),
        ],
        check=False,
    )
    if result.returncode:
        return {
            "status": "modern",
            "valid": False,
            "details": [
                "authoring lifecycle invalid: "
                + (result.stderr or result.stdout).strip()[:1000]
            ],
        }
    return {
        "status": "modern",
        "valid": True,
        "details": [
            "pre-run design matches post-run design; current COMP artifact "
            "matches the post-run snapshot; later wiki evolution is push-reviewed"
        ],
    }


def _segments(path: Path, role: str) -> list[dict[str, object]]:
    rel = path.relative_to(ROOT).as_posix()
    raw = path.read_bytes()
    file_hash = sha256_bytes(raw)
    if path.suffix.lower() in {".pdb", ".pdbqt"}:
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        atoms = [line for line in lines if line.startswith(("ATOM  ", "HETATM"))]
        residues = sorted({line[17:20].strip() for line in atoms if len(line) >= 20})
        summary = (
            f"Deterministic complete-file representation for {rel}\n"
            f"sha256: {file_hash}\nbytes: {len(raw)}\nlines: {len(lines)}\n"
            f"ATOM/HETATM records: {len(atoms)}\nunique residue names: {', '.join(residues)}\n"
            "The raw coordinate file is manifest-bound. Review topology, provenance, and use through "
            "the generating/preparation code and derived tabular outputs; individual coordinate rows are not narrative evidence."
        )
        return [{
            "path": rel, "role": role, "start": 0, "end": len(raw),
            "file_sha256": file_hash, "content": summary, "binary": False,
            "representation": "deterministic_molecular_structure_summary",
        }]
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {".gitignore", ".gitkeep"}:
        return [{
            "path": rel, "role": role, "start": 0, "end": len(raw),
            "file_sha256": file_hash, "content": None, "binary": True,
        }]
    text = raw.decode("utf-8", errors="replace")
    if not text:
        return [{
            "path": rel, "role": role, "start": 0, "end": 0,
            "file_sha256": file_hash, "content": "", "binary": False,
        }]
    result = []
    for start in range(0, len(text), SHARD_CHARS):
        end = min(len(text), start + SHARD_CHARS)
        result.append({
            "path": rel, "role": role, "start": start, "end": end,
            "file_sha256": file_hash, "content": text[start:end], "binary": False,
        })
    return result


def build_shards(
    comp_rel: str,
    _comp_id: str,
    manifest_path: Path,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    segments: list[dict[str, object]] = []
    for path in tracked_files(comp_rel):
        segments.extend(_segments(path, "comp_artifact"))
    manifest = json.loads(manifest_path.read_text())
    for item in manifest.get("files", []):
        if item.get("kind") == "shared_dependency":
            segments.extend(
                _segments(safe_path(str(item["path"])), "shared_dependency")
            )
        elif item.get("kind") == "proposed_update":
            segments.extend(
                _segments(
                    safe_path(str(item["path"])),
                    "referencing_wiki_surface",
                )
            )

    binary = [segment for segment in segments if segment["binary"]]
    text_segments = [segment for segment in segments if not segment["binary"]]
    shards: list[dict[str, object]] = []
    current: list[dict[str, object]] = []
    current_chars = 0
    for segment in text_segments:
        size = len(str(segment["content"]))
        if current and current_chars + size > SHARD_CHARS:
            shards.append({"segments": current, "chars": current_chars})
            current, current_chars = [], 0
        current.append(segment)
        current_chars += size
    if current:
        shards.append({"segments": current, "chars": current_chars})
    for index, shard in enumerate(shards, start=1):
        shard["id"] = f"shard-{index:03d}"
        canonical = json.dumps(
            [{k: v for k, v in seg.items() if k != "content"} for seg in shard["segments"]],
            sort_keys=True, separators=(",", ":"),
        ).encode()
        shard["coverage_sha256"] = sha256_bytes(canonical)
    return shards, binary


def parse_final(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines()[:20]:
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    required = {
        "COMP_VERDICT", "PROPAGATION_ELIGIBILITY", "SYNTHESIS_ELIGIBILITY",
        "ACTION_REQUIRED", "REVIEWED_SNAPSHOT", "PROPAGATION_ALLOWED_SCOPE",
        "SYNTHESIS_ALLOWED_SCOPE", "FORBIDDEN_INFERENCES",
    }
    missing = required - fields.keys()
    if missing:
        raise SystemExit(f"Reviewer omitted structured fields: {sorted(missing)}")
    if fields["COMP_VERDICT"] not in VERDICTS:
        raise SystemExit("Reviewer returned invalid COMP_VERDICT")
    if fields["PROPAGATION_ELIGIBILITY"] not in ELIGIBILITY or fields["SYNTHESIS_ELIGIBILITY"] not in ELIGIBILITY:
        raise SystemExit("Reviewer returned invalid eligibility")
    if fields["ACTION_REQUIRED"] not in {"yes", "no"}:
        raise SystemExit("Reviewer returned invalid ACTION_REQUIRED")
    return fields


def queue_action_excerpt(final_text: str) -> str:
    """Keep the active queue actionable; Git and the receipt hold review detail."""
    sections: dict[str, str] = {}
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", final_text, re.M))
    for index, match in enumerate(matches):
        heading = match.group(1).strip().lower()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(final_text)
        sections[heading] = final_text[match.end():end].strip()

    verdict = sections.get("bottom-line verdict", "")
    actions = sections.get("required actions", "")
    if not actions:
        return "The review left an action open. Read the current receipt and resolve the finding."

    context = re.split(r"\n\s*\n", verdict, maxsplit=1)[0].strip() if verdict else ""
    parts = []
    if context:
        parts.append(f"**Why action remains open:** {context}")
    parts.append("## Required actions\n\n" + actions)
    return "\n\n".join(parts)


def write_receipts(
    *, comp_dir: Path, comp_rel: str, comp_id: str, commit_sha: str,
    manifest_sha: str, model: str, final_text: str, fields: dict[str, str],
    authoring_gates: dict[str, object], shards: list[dict[str, object]],
    binary: list[dict[str, object]], usage: dict[str, float] | None = None,
    projected_cost: float = 0.0,
) -> tuple[Path, Path, Path | None]:
    usage_data = {
        "input_tokens": 0.0,
        "output_tokens": 0.0,
        "tool_calls": 0.0,
        "cost_usd": 0.0,
    }
    if usage:
        usage_data.update(usage)
    reviews = comp_dir / "reviews"
    reviews.mkdir(parents=True, exist_ok=True)
    receipt_json = reviews / "push-review.json"
    receipt_md = reviews / "push-review.md"
    coverage = [
        {
            "shard_id": shard["id"], "coverage_sha256": shard["coverage_sha256"],
            "segments": [
                {k: v for k, v in segment.items() if k not in {"content"}}
                for segment in shard["segments"]
            ],
        }
        for shard in shards
    ]
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    document = {
        "schema_version": 1,
        "comp": comp_id,
        "comp_dir": comp_rel,
        "source_commit": commit_sha,
        "artifact_manifest_sha256": manifest_sha,
        "reviewer_model": model,
        "timestamp": now,
        "comp_verdict": fields["COMP_VERDICT"],
        "propagation_eligibility": fields["PROPAGATION_ELIGIBILITY"],
        "synthesis_eligibility": fields["SYNTHESIS_ELIGIBILITY"],
        "action_required": fields["ACTION_REQUIRED"] == "yes",
        "authoring_gates": authoring_gates,
        "coverage": coverage,
        "unsupported_binary_entries": [{k: v for k, v in item.items() if k != "content"} for item in binary],
        "projected_cost_usd": round(projected_cost, 6),
        "actual_cost_usd": round(float(usage_data["cost_usd"]), 6),
        "input_tokens": int(usage_data["input_tokens"]),
        "output_tokens": int(usage_data["output_tokens"]),
        "tool_calls": int(usage_data["tool_calls"]),
        "review_sha256": sha256_bytes(final_text.encode()),
        "lane_adjudication": {
            "date": now,
            "method": "exact push review",
            "new_artifact_review_performed": True,
            "queue_action_remains_open": fields["ACTION_REQUIRED"] == "yes",
            "propagation_allowed_scope": fields["PROPAGATION_ALLOWED_SCOPE"],
            "synthesis_allowed_scope": fields["SYNTHESIS_ALLOWED_SCOPE"],
            "forbidden_inferences": [
                item.strip() for item in fields["FORBIDDEN_INFERENCES"].split(";")
                if item.strip() and item.strip().lower() != "none"
            ],
        },
    }
    receipt_json.write_text(json.dumps(document, indent=2) + "\n")
    receipt_md.write_text(final_text.rstrip() + "\n")

    queue_path: Path | None = None
    stable_queue_path = ROOT / "synthesis" / "queue" / f"comp-review-{comp_id.removeprefix('comp-')}.md"
    if (
        document["action_required"]
        or fields["PROPAGATION_ELIGIBILITY"] == "blocked"
        or fields["SYNTHESIS_ELIGIBILITY"] == "blocked"
    ):
        queue_path = stable_queue_path
        queue_path.parent.mkdir(parents=True, exist_ok=True)
        queue_path.write_text(
            "---\n"
            "type: comp-review\n"
            f"comp: {comp_id}\n"
            f"source_commit: {commit_sha}\n"
            f"propagation_eligibility: {fields['PROPAGATION_ELIGIBILITY']}\n"
            f"synthesis_eligibility: {fields['SYNTHESIS_ELIGIBILITY']}\n"
            "---\n\n"
            f"# Current independent artifact review: {comp_id}\n\n"
            f"Current receipt: [`{receipt_md.relative_to(ROOT)}`](../../{receipt_md.relative_to(ROOT).as_posix()})\n\n"
            + queue_action_excerpt(final_text).rstrip() + "\n"
        )
    elif stable_queue_path.exists():
        stable_queue_path.unlink()
    return receipt_md, receipt_json, queue_path


def _deterministic_blocks(authoring_gates: dict[str, object], binary: list[dict[str, object]]) -> list[str]:
    blocks: list[str] = []
    if not authoring_gates["valid"]:
        blocks.append("authoring-time gate binding is incomplete or invalid")
    if binary:
        blocks.append("one or more binary artifacts lack an inspectable text/rendered representation")
    return blocks


def cmd_preflight(args: argparse.Namespace) -> None:
    comp_dir, comp_rel, comp_id = resolve_comp(args.comp_dir)
    commit_sha = run(["git", "rev-parse", args.commit_sha]).stdout.strip()
    reviews = comp_dir / "reviews"
    reviews_existed = reviews.exists()
    reviews.mkdir(parents=True, exist_ok=True)
    manifest_path = reviews / "push-review.preflight.manifest.json"
    try:
        manifest_sha = create_push_manifest(comp_rel, manifest_path)
        authoring_gates = verify_authoring_gates(comp_dir)
        shards, binary = build_shards(comp_rel, comp_id, manifest_path)
    finally:
        manifest_path.unlink(missing_ok=True)
        if not reviews_existed:
            try:
                reviews.rmdir()
            except OSError:
                pass
    metadata = {
        "comp": comp_id,
        "comp_dir": comp_rel,
        "commit_sha": commit_sha,
        "manifest_sha256": manifest_sha,
        "shards": len(shards),
        "segments": sum(len(s["segments"]) for s in shards),
        "binary_entries": len(binary),
        "authoring_gates": authoring_gates,
    }
    print(json.dumps(metadata))


def cmd_prepare_packet(args: argparse.Namespace) -> None:
    comp_dir, comp_rel, comp_id = resolve_comp(args.comp_dir)
    commit_sha = run(["git", "rev-parse", args.commit_sha]).stdout.strip()
    reviews = comp_dir / "reviews"
    reviews.mkdir(parents=True, exist_ok=True)
    manifest_path = reviews / "push-review.manifest.json"
    manifest_sha = create_push_manifest(comp_rel, manifest_path)
    authoring_gates = verify_authoring_gates(comp_dir)
    shards, binary = build_shards(comp_rel, comp_id, manifest_path)
    deterministic_blocks = _deterministic_blocks(authoring_gates, binary)
    prompt_template = safe_path(args.prompt_file).read_text()

    work_dir = Path(args.work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    shard_files: list[dict[str, object]] = []
    for shard in shards:
        shard_path = work_dir / f"{shard['id']}.md"
        parts = [
            f"# {comp_id} — {shard['id']} (coverage_sha256={shard['coverage_sha256']})\n"
        ]
        for segment in shard["segments"]:
            parts.append(
                f"\n--- {segment['path']} [{segment['start']}:{segment['end']}] "
                f"role={segment['role']} sha256={segment['file_sha256']} ---\n"
                f"{segment['content']}"
            )
        shard_path.write_text("".join(parts).rstrip() + "\n")
        shard_files.append({
            "id": shard["id"],
            "file": str(shard_path),
            "coverage_sha256": shard["coverage_sha256"],
            "chars": shard["chars"],
            "segments": [
                {k: v for k, v in seg.items() if k != "content"}
                for seg in shard["segments"]
            ],
        })

    packet = {
        "schema_version": 1,
        "comp": comp_id,
        "comp_dir": comp_rel,
        "source_commit": commit_sha,
        "manifest_sha256": manifest_sha,
        "manifest_path": str(manifest_path.relative_to(ROOT)),
        "authoring_gates": authoring_gates,
        "deterministic_blocks": deterministic_blocks,
        "shards": shard_files,
        "binary_entries": [{k: v for k, v in item.items() if k != "content"} for item in binary],
    }
    (work_dir / "packet.json").write_text(json.dumps(packet, indent=2) + "\n")

    shard_listing = "\n".join(f"- `{item['file']}` ({item['chars']} chars)" for item in shard_files) or "- (no text shards)"
    brief = (
        prompt_template.rstrip()
        + "\n\n---\n\n"
        + "## BAZAAR INDEPENDENT PUSH REVIEW PACKET\n\n"
        + f"- `COMP`: `{comp_id}`\n"
        + f"- `COMP_DIR`: `{comp_rel}`\n"
        + f"- `REVIEWED_SNAPSHOT`: `{manifest_sha}`\n"
        + f"- `SOURCE_COMMIT`: `{commit_sha}`\n"
        + f"- `AUTHORING_GATES`: `{json.dumps(authoring_gates)}`\n"
        + f"- `DETERMINISTIC_BLOCKS`: `{json.dumps(deterministic_blocks)}`\n\n"
        + "Any non-empty entry in `DETERMINISTIC_BLOCKS` forces both "
        + "`PROPAGATION_ELIGIBILITY: blocked` and `SYNTHESIS_ELIGIBILITY: blocked`.\n\n"
        + "### Shards to inspect in full\n\n"
        + f"{shard_listing}\n\n"
        + "### Submit review\n\n"
        + f"Write your complete structured review to `{work_dir / 'final-review.md'}` "
        + "(beginning with the exact required metadata lines), then finalize with:\n\n"
        + "```bash\n"
        + f"python3 scripts/comp-review.py apply-review --comp-dir {comp_rel} "
        + f"--commit-sha {commit_sha} --review-file {work_dir / 'final-review.md'} "
        + '--reviewer-model "bazaar:@<handle>/<model>" --commit --push\n'
        + "```\n"
    )
    (work_dir / "brief.md").write_text(brief)

    summary = {
        "comp": comp_id,
        "comp_dir": comp_rel,
        "commit_sha": commit_sha,
        "manifest_sha256": manifest_sha,
        "work_dir": str(work_dir),
        "brief": str(work_dir / "brief.md"),
        "shards": len(shards),
        "segments": sum(len(s["segments"]) for s in shards),
        "binary_entries": len(binary),
        "authoring_gates": authoring_gates,
        "deterministic_blocks": deterministic_blocks,
    }
    print(json.dumps(summary))


def _git_status_paths() -> list[str]:
    result = run(["git", "status", "--porcelain"])
    paths: list[str] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        raw = line[3:]
        if " -> " in raw:
            raw = raw.split(" -> ", 1)[1]
        paths.append(raw.strip())
    return paths


def cmd_apply_review(args: argparse.Namespace) -> None:
    comp_dir, comp_rel, comp_id = resolve_comp(args.comp_dir)
    commit_sha = run(["git", "rev-parse", args.commit_sha]).stdout.strip()
    review_file = Path(args.review_file).resolve()
    if not review_file.is_file():
        raise SystemExit(f"Review file not found: {review_file}")
    final_text = review_file.read_text()

    reviews = comp_dir / "reviews"
    reviews.mkdir(parents=True, exist_ok=True)
    manifest_path = reviews / "push-review.manifest.json"
    manifest_sha = create_push_manifest(comp_rel, manifest_path)
    authoring_gates = verify_authoring_gates(comp_dir)
    shards, binary = build_shards(comp_rel, comp_id, manifest_path)
    deterministic_blocks = _deterministic_blocks(authoring_gates, binary)

    fields = parse_final(final_text)
    if fields["REVIEWED_SNAPSHOT"] != manifest_sha:
        raise SystemExit(
            f"Reviewer did not bind verdict to exact push manifest: "
            f"{fields['REVIEWED_SNAPSHOT']} != {manifest_sha}"
        )
    if deterministic_blocks and (
        fields["PROPAGATION_ELIGIBILITY"] != "blocked"
        or fields["SYNTHESIS_ELIGIBILITY"] != "blocked"
    ):
        raise SystemExit("Reviewer attempted to override a deterministic eligibility block")

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".md", dir=ROOT, delete=False
    ) as handle:
        handle.write(final_text.rstrip() + "\n")
        verification_path = Path(handle.name)
    try:
        verification = run(
            [
                sys.executable, "scripts/comp-review-manifest.py", "check",
                "--manifest", str(manifest_path), "--review", str(verification_path),
                "--required-line", f"COMP_VERDICT: {fields['COMP_VERDICT']}",
            ],
            check=False,
        )
    finally:
        verification_path.unlink(missing_ok=True)
    if verification.returncode:
        raise SystemExit(
            "Push review receipt failed exact manifest verification: "
            + (verification.stderr or verification.stdout).strip()
        )

    receipt_md, receipt_json, queue = write_receipts(
        comp_dir=comp_dir, comp_rel=comp_rel, comp_id=comp_id,
        commit_sha=commit_sha, manifest_sha=manifest_sha, model=args.reviewer_model,
        final_text=final_text, fields=fields, authoring_gates=authoring_gates,
        shards=shards, binary=binary,
        usage={"input_tokens": 0.0, "output_tokens": 0.0, "tool_calls": 0.0, "cost_usd": 0.0},
        projected_cost=0.0,
    )

    if not args.skip_record_state:
        manifest_doc = json.loads(manifest_path.read_text())
        derived = sorted(
            str(item["path"])
            for item in manifest_doc.get("files", [])
            if item.get("kind") == "proposed_update"
        )
        run([
            sys.executable, "scripts/sweep-state.py", "record-comp-review",
            "--comp-id", comp_id,
            "--comp-dir", comp_rel,
            "--artifact-manifest-sha256", manifest_sha,
            "--source-commit", commit_sha,
            "--review-receipt", receipt_md.relative_to(ROOT).as_posix(),
            "--comp-verdict", fields["COMP_VERDICT"],
            "--propagation-eligibility", fields["PROPAGATION_ELIGIBILITY"],
            "--synthesis-eligibility", fields["SYNTHESIS_ELIGIBILITY"],
            "--derived-paths", ",".join(derived),
            "--cost-usd", "0",
        ])

    if args.commit:
        allowed_queue = f"synthesis/queue/comp-review-{comp_id.removeprefix('comp-')}.md"
        allowed_reviews_prefix = f"{comp_rel}/reviews/"
        dirty = _git_status_paths()
        unexpected = [
            p for p in dirty
            if p != "logs/sweep-state.json"
            and p != allowed_queue
            and not p.startswith(allowed_reviews_prefix)
        ]
        if unexpected:
            raise SystemExit(
                "Refusing --commit with unrelated working-tree changes: "
                + ", ".join(unexpected)
            )
        run(["git", "add", "-A", str(reviews.relative_to(ROOT))])
        if Path(ROOT / allowed_queue).exists() or run(["git", "ls-files", "--error-unmatch", allowed_queue], check=False).returncode == 0:
            run(["git", "add", "-A", allowed_queue])
        run(["git", "add", "logs/sweep-state.json"])
        if run(["git", "diff", "--cached", "--quiet"], check=False).returncode != 0:
            run(["git", "commit", "-m", "comp-review: replace current exact-artifact receipts [skip-knowledge-update]"])

    if args.push:
        run(["git", "pull", "--rebase", "origin", "main"])
        run(["git", "push", "origin", "HEAD:main"])

    pending_prop = run([sys.executable, "scripts/sweep-state.py", "pending-propagation-paths"], check=False)
    pending_count = len([line for line in pending_prop.stdout.splitlines() if line.strip()]) if pending_prop.returncode == 0 else -1

    print(f"COMP_ID={comp_id}")
    print(f"MANIFEST_SHA256={manifest_sha}")
    print(f"REVIEW_RECEIPT={receipt_md.relative_to(ROOT)}")
    print(f"REVIEW_JSON={receipt_json.relative_to(ROOT)}")
    print(f"COMP_VERDICT={fields['COMP_VERDICT']}")
    print(f"PROPAGATION_ELIGIBILITY={fields['PROPAGATION_ELIGIBILITY']}")
    print(f"SYNTHESIS_ELIGIBILITY={fields['SYNTHESIS_ELIGIBILITY']}")
    print(f"ACTION_REQUIRED={fields['ACTION_REQUIRED']}")
    if queue:
        print(f"QUEUE_FILE={queue.relative_to(ROOT)}")
    if pending_count >= 0:
        print(f"PENDING_PROPAGATION_COUNT={pending_count}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    pre = sub.add_parser("preflight", help="Run deterministic manifest and gate preflight")
    pre.add_argument("--comp-dir", required=True)
    pre.add_argument("--commit-sha", default="HEAD")

    prep = sub.add_parser("prepare-packet", help="Write complete shard packet and brief for Bazaar review")
    prep.add_argument("--comp-dir", required=True)
    prep.add_argument("--commit-sha", default="HEAD")
    prep.add_argument("--work-dir", required=True)
    prep.add_argument("--prompt-file", default=str(DEFAULT_PROMPT))

    app = sub.add_parser("apply-review", help="Validate review, write receipts, update state, and optionally commit/push")
    app.add_argument("--comp-dir", required=True)
    app.add_argument("--commit-sha", default="HEAD")
    app.add_argument("--review-file", required=True)
    app.add_argument("--reviewer-model", required=True)
    app.add_argument("--skip-record-state", action="store_true")
    app.add_argument("--commit", action="store_true")
    app.add_argument("--push", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> None:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Thin compatibility fallback for legacy `--prepare-only` callers.
    if raw_argv and raw_argv[0].startswith("-") and "--prepare-only" in raw_argv:
        legacy = argparse.ArgumentParser()
        legacy.add_argument("--comp-dir", required=True)
        legacy.add_argument("--commit-sha", default="HEAD")
        legacy.add_argument("--prepare-only", action="store_true")
        parsed, _unknown = legacy.parse_known_args(raw_argv)
        cmd_preflight(parsed)
        return

    args = build_parser().parse_args(raw_argv)
    if args.cmd == "preflight":
        cmd_preflight(args)
    elif args.cmd == "prepare-packet":
        cmd_prepare_packet(args)
    elif args.cmd == "apply-review":
        cmd_apply_review(args)


if __name__ == "__main__":
    main()
