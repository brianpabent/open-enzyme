#!/usr/bin/env python3
"""Pass 1 bounded propagation validator and deterministic finalizer.

Subscription-backed Bazaar agents perform the surgical propagation edits
directly in a clean checkout. This script enforces the read-only path boundary,
runs the reader-contract verification suite, commits allowed changes, and
advances the propagation cursor in logs/sweep-state.json.
"""

from __future__ import annotations

import argparse
from fnmatch import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO_ROOT)

READ_ONLY_GLOBS = [
    "synthesis/**",
    "reference/**",
    "wiki/etc/experiments/**",
    "*.html",
    "CLAUDE.md",
    "README.md",
    "scripts/**",
    "tests/**",
    "logs/**",
    ".github/**",
    ".claude/**",
    ".obsidian/**",
    ".git/**",
    ".bazaar.md",
]


def is_read_only(rel_path: str) -> bool:
    """True if rel_path matches any read-only glob."""
    norm = rel_path.replace(os.sep, "/")
    while norm.startswith("./"):
        norm = norm[2:]
    for pat in READ_ONLY_GLOBS:
        if pat.endswith("/**"):
            prefix = pat[:-3]
            if norm == prefix or norm.startswith(prefix + "/"):
                return True
        elif fnmatch(norm, pat):
            return True
    return False


def validate_working_tree_changes(changed_paths: list[str]) -> list[str]:
    """Fail closed if any modified/untracked path violates READ_ONLY_GLOBS."""
    violations = sorted({p for p in changed_paths if is_read_only(p)})
    if violations:
        raise SystemExit(
            "Refusing propagation changes to read-only paths:\n"
            + "\n".join(f"  - {p}" for p in violations)
        )
    return sorted({p for p in changed_paths})


def git_status_paths() -> list[str]:
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    changed: list[str] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        changed.append(path.strip())
    return changed


def parse_path_list(raw: str) -> list[str]:
    if not raw:
        return []
    return [p.strip() for p in raw.replace(",", "\n").splitlines() if p.strip()]


def run_reader_contract_checks(source_commit: str) -> None:
    checks = [
        [
            sys.executable,
            "scripts/check-corpus-hygiene.py",
            "--base",
            source_commit,
            "README.md",
            "index.md",
            "CLAUDE.md",
            "wiki",
        ],
        [sys.executable, "scripts/check-validation-dashboard.py"],
        [
            sys.executable,
            "scripts/check-links.py",
            "--check",
            "README.md",
            "index.md",
            "CLAUDE.md",
            "wiki",
        ],
        [
            sys.executable,
            "scripts/check-privacy.py",
            "--check",
            "README.md",
            "index.md",
            "CLAUDE.md",
            "wiki",
        ],
    ]
    for cmd in checks:
        result = subprocess.run(cmd, cwd=REPO_ROOT, check=False)
        if result.returncode != 0:
            raise SystemExit(f"Reader-contract check failed: {' '.join(cmd)}")


def blocked_paths_from_state() -> list[str]:
    state_path = Path(REPO_ROOT) / "logs" / "sweep-state.json"
    data = json.loads(state_path.read_text(encoding="utf-8"))
    paths: set[str] = set()
    for record in data.get("comp_reviews", {}).values():
        if record.get("propagation_eligibility") == "blocked":
            comp_dir = str(record.get("comp_dir") or "").strip()
            if comp_dir:
                paths.add(comp_dir)
            for derived in record.get("derived_paths") or []:
                if str(derived).strip():
                    paths.add(str(derived).strip())
    return sorted(paths)


def stage_and_commit(
    *,
    changed_paths: list[str],
    trigger_files: list[str],
    diff_base: str,
    model: str,
    summary: str,
    dry_run: bool,
) -> tuple[bool, list[str]]:
    changed = validate_working_tree_changes(changed_paths)
    if not changed:
        print("Pass 1 produced no changes — no commit", file=sys.stderr)
        return False, []

    print(f"Staging {len(changed)} paths:", file=sys.stderr)
    for path in changed:
        print(f"  {path}", file=sys.stderr)

    if dry_run:
        print("(dry-run: skipping git add/commit)", file=sys.stderr)
        return False, changed

    subprocess.run(["git", "add", "--"] + changed, cwd=REPO_ROOT, check=True)

    basenames = ", ".join(os.path.basename(t).replace(".md", "") for t in trigger_files[:3])
    if len(trigger_files) > 3:
        basenames += f", +{len(trigger_files) - 3} more"
    n = len(changed)
    title = (
        f"propagate: {basenames} → {n} files updated "
        "[skip-wiki-sweep] [skip-knowledge-update]"
    )
    body_lines = [
        title,
        "",
        f"Pass 1 propagation via {model} (Bazaar).",
        "",
        f"Trigger files (since {diff_base or 'unknown'}):",
    ]
    for path in trigger_files:
        body_lines.append(f"  - {path}")
    body_lines += ["", "Model summary:", "", summary]
    subprocess.run(["git", "commit", "-m", "\n".join(body_lines)], cwd=REPO_ROOT, check=True)
    return True, changed


def cmd_check(args: argparse.Namespace) -> None:
    changed = git_status_paths()
    validate_working_tree_changes(changed)
    run_reader_contract_checks(args.source_commit)
    print(f"Propagation checks passed ({len(changed)} modified working-tree paths)")


def cmd_finalize(args: argparse.Namespace) -> None:
    summary = (args.summary or "").strip()
    if not summary:
        raise SystemExit(
            "Propagation summary is required; refusing to commit partial propagation"
        )

    trigger_files = parse_path_list(args.trigger_files)
    if not trigger_files:
        raise SystemExit("No trigger files provided")
    deferred_files = parse_path_list(args.deferred_files)

    changed_paths = git_status_paths()
    validate_working_tree_changes(changed_paths)
    run_reader_contract_checks(args.source_commit)

    trigger_set = {os.path.normpath(t) for t in trigger_files}
    propagated_files = sorted({
        os.path.normpath(p)
        for p in changed_paths
        if p.startswith("wiki/")
        and p.endswith(".md")
        and os.path.normpath(p) not in trigger_set
    })

    if args.dry_run:
        print(json.dumps({
            "dry_run": True,
            "changed_paths": changed_paths,
            "propagated_files": propagated_files,
            "trigger_files": trigger_files,
            "deferred_files": deferred_files,
        }, indent=2))
        return

    stage_and_commit(
        changed_paths=changed_paths,
        trigger_files=trigger_files,
        diff_base=args.diff_base,
        model=args.model,
        summary=summary,
        dry_run=False,
    )

    result_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    blocked = blocked_paths_from_state()

    subprocess.run(
        [
            sys.executable,
            "scripts/sweep-state.py",
            "update-propagation",
            "--coverage-commit",
            result_commit,
            "--source-commit",
            args.source_commit,
            "--result-commit",
            result_commit,
            "--expected-cursor",
            args.diff_base,
            "--changed-paths",
            ",".join(trigger_files),
            "--affected-paths",
            ",".join(propagated_files),
            "--blocked-paths",
            ",".join(blocked),
            "--deferred-paths",
            ",".join(deferred_files),
            "--cost-usd",
            "0",
        ],
        cwd=REPO_ROOT,
        check=True,
    )

    subprocess.run(["git", "add", "logs/sweep-state.json"], cwd=REPO_ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT, check=False).returncode != 0:
        subprocess.run(
            [
                "git",
                "commit",
                "-m",
                f"propagation-state: cover {args.source_commit} [skip-knowledge-update]",
            ],
            cwd=REPO_ROOT,
            check=True,
        )

    if args.push:
        subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=REPO_ROOT, check=True)
        subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=REPO_ROOT, check=True)

    print(f"RESULT_COMMIT={result_commit}")
    print(f"PROPAGATED_COUNT={len(propagated_files)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    chk = sub.add_parser("check", help="Validate read-only boundaries and reader contract")
    chk.add_argument("--source-commit", default="HEAD")

    fin = sub.add_parser("finalize", help="Validate, commit propagation edits, advance cursor, and optionally push")
    fin.add_argument("--source-commit", required=True)
    fin.add_argument("--diff-base", required=True)
    fin.add_argument("--trigger-files", required=True)
    fin.add_argument("--deferred-files", default="")
    fin.add_argument("--summary", required=True)
    fin.add_argument("--model", required=True)
    fin.add_argument("--dry-run", action="store_true")
    fin.add_argument("--push", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.cmd == "check":
        cmd_check(args)
    elif args.cmd == "finalize":
        cmd_finalize(args)


if __name__ == "__main__":
    main()
