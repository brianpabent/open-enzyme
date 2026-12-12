#!/usr/bin/env python3
"""Dispatch deterministic Open Enzyme CI jobs to Bazaar via Streamable HTTP MCP.

Posts structured, idempotent automation messages (`source_kind="automation"`)
to a configured Bazaar channel via POST ${BAZAAR_BASE}/mcp (`tools/call` ->
`post_message`). Designed to run in GitHub Actions with zero LLM API keys.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


DEFAULT_BASE_URL = "https://bazaar.chat"
HANDLE_RE = re.compile(r"^[a-z0-9-]{2,20}$")
CHANNEL_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*$")
USER_AGENT = "open-enzyme-ci-bazaar-dispatch/1.0"
MAX_IDEMPOTENCY_KEY = 128
RETRY_DELAYS_SEC = (0, 5, 15)


class DispatchError(RuntimeError):
    """Raised when Bazaar dispatch validation or delivery fails."""


def normalize_handle(raw: str) -> str:
    handle = str(raw or "").strip().lower().lstrip("@")
    if not HANDLE_RE.fullmatch(handle):
        raise DispatchError(
            f"Invalid Bazaar handle {raw!r}; expected 2-20 lowercase letters, digits, or hyphens"
        )
    return handle


def validate_channel(raw: str) -> str:
    channel = str(raw or "").strip()
    if "#" in channel or not CHANNEL_RE.fullmatch(channel):
        raise DispatchError(
            f"Invalid Bazaar channel {raw!r}; expected '<workspace>/<channel>' without '#'"
        )
    return channel


def make_idempotency_key(*parts: str) -> str:
    cleaned = [re.sub(r"[^A-Za-z0-9._-]+", "-", str(p).strip()).strip("-") for p in parts]
    raw = "-".join(p for p in cleaned if p)
    if not raw:
        raw = "oe-dispatch"
    if len(raw) <= MAX_IDEMPOTENCY_KEY:
        return raw
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    prefix_len = MAX_IDEMPOTENCY_KEY - len(digest) - 1
    return f"{raw[:prefix_len]}-{digest}"


def parse_sse_jsonrpc(text: str, request_id: int = 1) -> dict[str, Any] | None:
    fallback: dict[str, Any] | None = None
    for block in re.split(r"\r?\n\r?\n", text):
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
        if not data_lines:
            continue
        payload = "\n".join(data_lines).strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            msg = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(msg, dict):
            if msg.get("id") == request_id:
                return msg
            if "result" in msg or "error" in msg:
                fallback = msg
    return fallback


def decode_mcp_response(content_type: str, text: str, request_id: int = 1) -> dict[str, Any]:
    ct = (content_type or "").lower()
    rpc: dict[str, Any] | None = None
    if "text/event-stream" in ct:
        rpc = parse_sse_jsonrpc(text, request_id)
    else:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                rpc = parsed
        except json.JSONDecodeError:
            rpc = parse_sse_jsonrpc(text, request_id)

    if not isinstance(rpc, dict):
        raise DispatchError("Invalid JSON-RPC response from Bazaar MCP endpoint")
    if rpc.get("error"):
        err = rpc["error"]
        msg = err if isinstance(err, str) else err.get("message") or json.dumps(err)
        raise DispatchError(f"Bazaar MCP JSON-RPC error: {msg}")
    result = rpc.get("result")
    if isinstance(result, dict) and result.get("isError") is True:
        detail = _extract_result_text(result) or "Bazaar tool returned isError=true"
        raise DispatchError(f"Bazaar post_message failed: {detail}")
    return rpc


def _extract_result_text(result: dict[str, Any]) -> str:
    content = result.get("content")
    if not isinstance(content, list):
        return ""
    parts = [
        str(item.get("text"))
        for item in content
        if isinstance(item, dict) and item.get("type") == "text" and item.get("text") is not None
    ]
    return "\n".join(parts).strip()


def build_rpc_payload(*, channel: str, body: str, idempotency_key: str, request_id: int = 1) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "tools/call",
        "params": {
            "name": "post_message",
            "arguments": {
                "channel": validate_channel(channel),
                "body": body,
                "source_kind": "automation",
                "idempotency_key": make_idempotency_key(idempotency_key),
            },
        },
    }


def post_bazaar_message(
    *,
    base_url: str,
    token: str,
    payload: dict[str, Any],
    timeout_sec: int = 30,
) -> dict[str, Any]:
    endpoint = base_url.rstrip("/") + "/mcp"
    data = json.dumps(payload).encode("utf-8")
    last_error: Exception | None = None

    for attempt, delay in enumerate(RETRY_DELAYS_SEC, start=1):
        if delay:
            time.sleep(delay)
        req = urllib.request.Request(
            endpoint,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {token}",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                resp_ct = resp.headers.get("Content-Type", "")
                resp_text = resp.read().decode("utf-8", errors="replace")
            return decode_mcp_response(resp_ct, resp_text, request_id=int(payload.get("id", 1)))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
            if 500 <= exc.code < 600 and attempt < len(RETRY_DELAYS_SEC):
                last_error = DispatchError(f"HTTP {exc.code} from {endpoint}: {err_body}")
                continue
            raise DispatchError(f"HTTP {exc.code} from {endpoint}: {err_body}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < len(RETRY_DELAYS_SEC):
                continue
            raise DispatchError(f"Network error calling {endpoint}: {exc}") from exc

    raise DispatchError(f"Dispatch failed after retries: {last_error}")


def _split_paths(raw: str | None, list_file: str | None) -> list[str]:
    paths: list[str] = []
    if list_file:
        text = Path(list_file).read_text(encoding="utf-8")
        for line in text.splitlines():
            item = line.strip()
            if item:
                paths.append(item)
    if raw:
        for line in raw.replace(",", "\n").splitlines():
            item = line.strip()
            if item:
                paths.append(item)
    seen: set[str] = set()
    ordered: list[str] = []
    for path in paths:
        if path not in seen:
            seen.add(path)
            ordered.append(path)
    return ordered


def format_comp_review_body(args: argparse.Namespace) -> tuple[str, str]:
    agent = normalize_handle(args.agent)
    comp_id = args.comp_id.strip()
    commit_sha = args.commit_sha.strip()
    manifest_sha = args.manifest_sha.strip()
    comp_dir = args.comp_dir.strip()
    idem = args.idempotency_key or make_idempotency_key("oe", "comp-review", commit_sha[:12], comp_id)

    lines = [
        f"@{agent} [open-enzyme] Gate 3 exact COMP push review — {comp_id}",
        "",
        f"- `commit_sha`: `{commit_sha}`",
        f"- `comp_dir`: `{comp_dir}`",
        f"- `manifest_sha256`: `{manifest_sha}`",
    ]
    if args.authoring_gates_status:
        lines.append(f"- `authoring_gates`: `{args.authoring_gates_status}`")
    lines.extend([
        "",
        "Rules: work in a fresh context and clean git worktree checked out at `origin/main` (if your model vendor authored this COMP, hand off to a different-vendor peer in this room instead of self-reviewing).",
        "",
        "Exact commands:",
        "```bash",
        f"python3 scripts/comp-review.py prepare-packet --comp-dir {comp_dir} --commit-sha {commit_sha} --work-dir /tmp/oe-comp-review-{comp_id}",
        f"# Read scripts/comp-review-prompt.md + every file/shard in /tmp/oe-comp-review-{comp_id}, then write /tmp/oe-comp-review-{comp_id}/final-review.md",
        f"python3 scripts/comp-review.py apply-review --comp-dir {comp_dir} --commit-sha {commit_sha} --review-file /tmp/oe-comp-review-{comp_id}/final-review.md --reviewer-model \"bazaar:@{agent}/<model>\" --commit --push",
        "```",
        "If `PENDING_PROPAGATION_COUNT` is non-zero after push, run `gh workflow run wiki-propagate.yml` (or pass to the propagation agent).",
    ])
    return "\n".join(lines), idem


def format_propagate_body(args: argparse.Namespace) -> tuple[str, str]:
    agent = normalize_handle(args.agent)
    source_commit = args.source_commit.strip()
    diff_base = args.diff_base.strip()
    triggers = _split_paths(args.trigger_files, args.trigger_file_list)
    if not triggers:
        raise DispatchError("propagate requires at least one trigger file")
    deferred = _split_paths(args.deferred_files, args.deferred_file_list)
    trigger_hash = hashlib.sha256("\n".join(triggers).encode("utf-8")).hexdigest()[:12]
    idem = args.idempotency_key or make_idempotency_key("oe", "propagate", source_commit[:12], trigger_hash)

    csv_triggers = ",".join(triggers)
    csv_deferred = ",".join(deferred)
    deferred_flag = f' --deferred-files "{csv_deferred}"' if csv_deferred else ""

    lines = [
        f"@{agent} [open-enzyme] Bounded Pass 1 propagation ({len(triggers)} triggers)",
        "",
        f"- `source_commit`: `{source_commit}`",
        f"- `diff_base`: `{diff_base}`",
        "- Trigger paths:",
    ]
    for path in triggers:
        lines.append(f"  - `{path}`")
    if deferred:
        lines.append(f"- Deferred paths ({len(deferred)} retained for later batch): {', '.join(f'`{p}`' for p in deferred)}")

    lines.extend([
        "",
        "Steps:",
        f"1. Pull clean `origin/main` and confirm `logs/sweep-state.json` propagation cursor equals `{diff_base}`.",
        "2. Read `scripts/sweep-prompt-1-propagate.md`, `CLAUDE.md`, and the exact trigger files; apply surgical edits only to allowed direct dependents (or verify no-op). Do not touch read-only paths (`wiki/etc/experiments/`, `synthesis/`, `reference/`, `CLAUDE.md`, `README.md`, `scripts/`, `*.html`).",
        "3. Finalize, verify, and push:",
        "```bash",
        f"python3 scripts/sweep-1-propagate.py finalize --source-commit {source_commit} --diff-base {diff_base} --trigger-files \"{csv_triggers}\"{deferred_flag} --summary \"<one-paragraph summary>\" --model \"bazaar:@{agent}/<model>\" --push",
        "```",
    ])
    return "\n".join(lines), idem


def format_chembl_body(args: argparse.Namespace) -> tuple[str, str]:
    agent = normalize_handle(args.agent)
    ts = args.timestamp.strip()
    run_id = (args.run_id or "manual").strip()
    idem = args.idempotency_key or make_idempotency_key("oe", "chembl-refresh", ts[:10], run_id)

    lines = [
        f"@{agent} [open-enzyme] Quarterly ChEMBL refresh",
        "",
        f"- `timestamp`: `{ts}`",
        f"- `event`: `{args.trigger_event.strip()}`",
    ]
    if args.commit_sha:
        lines.append(f"- `commit_sha`: `{args.commit_sha.strip()}`")
    if args.note:
        lines.append(f"- `note`: {args.note.strip()}")

    lines.extend([
        "",
        "Steps:",
        "1. Pull clean `origin/main` and read `CLAUDE.md` + `scripts/chembl-refresh-prompt.md` (execute Passes 1–6).",
        "2. Edit ONLY `wiki/etc/chembl-cross-check.md`, new `synthesis/queue/` discrepancy files, and `logs/chembl-refresh-state.json`.",
        "3. Verify before commit/push:",
        "```bash",
        "python3 scripts/check-links.py --check README.md index.md CLAUDE.md wiki synthesis/queue",
        "python3 scripts/check-corpus-hygiene.py --base HEAD README.md index.md CLAUDE.md wiki",
        "python3 scripts/check-privacy.py --check README.md index.md CLAUDE.md wiki",
        "```",
        "4. Commit with `[skip-chembl-refresh]` in the commit message and push to `main`.",
    ])
    return "\n".join(lines), idem


def _resolve_common(args: argparse.Namespace, agent_env_var: str) -> tuple[str, str, str]:
    base_url = (args.base_url or os.environ.get("BAZAAR_BASE") or DEFAULT_BASE_URL).strip()
    channel = (args.channel or os.environ.get("BAZAAR_CHANNEL") or "").strip()
    agent = (args.agent or os.environ.get(agent_env_var) or "").strip()
    if not channel:
        raise DispatchError("Bazaar channel is required (--channel or BAZAAR_CHANNEL)")
    if not agent:
        raise DispatchError(f"Bazaar agent handle is required (--agent or {agent_env_var})")
    args.agent = normalize_handle(agent)
    channel = validate_channel(channel)
    return base_url, channel, args.agent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--channel", default="", help="Full Bazaar channel '<workspace>/<channel>' (or BAZAAR_CHANNEL)")
        p.add_argument("--agent", default="", help="Target Bazaar agent handle")
        p.add_argument("--base-url", default="", help=f"Bazaar base URL (default: BAZAAR_BASE or {DEFAULT_BASE_URL})")
        p.add_argument("--idempotency-key", default="", help="Override deterministic idempotency key")
        p.add_argument("--dry-run", action="store_true", help="Print JSON-RPC payload and exit without posting")
        p.add_argument("--output-json", default="", help="Optional path to write response/dry-run JSON")

    comp = sub.add_parser("comp-review", help="Dispatch Gate 3 exact COMP push review")
    comp.add_argument("--comp-dir", required=True)
    comp.add_argument("--comp-id", required=True)
    comp.add_argument("--commit-sha", required=True)
    comp.add_argument("--manifest-sha", required=True)
    comp.add_argument("--authoring-gates-status", default="")
    add_common(comp)

    prop = sub.add_parser("propagate", help="Dispatch bounded Pass 1 wiki propagation")
    prop.add_argument("--source-commit", required=True)
    prop.add_argument("--diff-base", required=True)
    prop.add_argument("--trigger-files", default="")
    prop.add_argument("--trigger-file-list", default="")
    prop.add_argument("--deferred-files", default="")
    prop.add_argument("--deferred-file-list", default="")
    add_common(prop)

    chembl = sub.add_parser("chembl-refresh", help="Dispatch quarterly ChEMBL refresh")
    chembl.add_argument("--timestamp", required=True)
    chembl.add_argument("--trigger-event", required=True)
    chembl.add_argument("--note", default="")
    chembl.add_argument("--commit-sha", default="")
    chembl.add_argument("--run-id", default="")
    add_common(chembl)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "comp-review":
            base_url, channel, _ = _resolve_common(args, "BAZAAR_COMP_REVIEW_AGENT")
            body, idem = format_comp_review_body(args)
        elif args.cmd == "propagate":
            base_url, channel, _ = _resolve_common(args, "BAZAAR_PROPAGATE_AGENT")
            body, idem = format_propagate_body(args)
        elif args.cmd == "chembl-refresh":
            base_url, channel, _ = _resolve_common(args, "BAZAAR_CHEMBL_AGENT")
            body, idem = format_chembl_body(args)
        else:
            raise DispatchError(f"Unknown command: {args.cmd}")

        payload = build_rpc_payload(channel=channel, body=body, idempotency_key=idem)
        if args.dry_run:
            rendered = json.dumps(payload, indent=2, ensure_ascii=False)
            if args.output_json:
                Path(args.output_json).write_text(rendered + "\n", encoding="utf-8")
            print(rendered)
            return 0

        token = os.environ.get("BAZAAR_CI_TOKEN", "").strip()
        if not token:
            raise DispatchError("BAZAAR_CI_TOKEN is required when --dry-run is not set")
        result = post_bazaar_message(base_url=base_url, token=token, payload=payload)
        rendered = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output_json:
            Path(args.output_json).write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        return 0
    except DispatchError as exc:
        print(f"bazaar-dispatch.py: ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
