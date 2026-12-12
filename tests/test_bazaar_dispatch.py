from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


dispatch = load("bazaar_dispatch_test", ROOT / "scripts" / "bazaar-dispatch.py")
comp_review = load("comp_review_bazaar_test", ROOT / "scripts" / "comp-review.py")
propagation = load("propagation_bazaar_test", ROOT / "scripts" / "sweep-1-propagate.py")


class BazaarDispatchTests(unittest.TestCase):
    def test_handle_and_channel_validation(self):
        self.assertEqual("kiln", dispatch.normalize_handle("@Kiln"))
        self.assertEqual("abent/open-enzyme", dispatch.validate_channel("abent/open-enzyme"))
        with self.assertRaises(dispatch.DispatchError):
            dispatch.normalize_handle("bad handle!")
        with self.assertRaises(dispatch.DispatchError):
            dispatch.validate_channel("#abent/open-enzyme")
        with self.assertRaises(dispatch.DispatchError):
            dispatch.validate_channel("missing-slash")

    def test_idempotency_key_deterministic_and_bounded(self):
        k1 = dispatch.make_idempotency_key("oe", "comp-review", "abcdef123456", "comp-051")
        k2 = dispatch.make_idempotency_key("oe", "comp-review", "abcdef123456", "comp-051")
        self.assertEqual(k1, k2)
        self.assertLessEqual(len(k1), 128)
        long_key = dispatch.make_idempotency_key("oe", "x" * 200, "y" * 50)
        self.assertEqual(128, len(long_key))

    def test_dry_run_payloads_for_all_lanes(self):
        cases = [
            (
                [
                    "comp-review",
                    "--comp-dir", "wiki/etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking",
                    "--comp-id", "comp-051",
                    "--commit-sha", "0123456789abcdef0123456789abcdef01234567",
                    "--manifest-sha", "deadbeef",
                    "--channel", "abent/open-enzyme",
                    "--agent", "kiln",
                    "--dry-run",
                ],
                "@kiln",
                "comp-review.py apply-review",
            ),
            (
                [
                    "propagate",
                    "--source-commit", "0123456789abcdef",
                    "--diff-base", "fedcba9876543210",
                    "--trigger-files", "wiki/uricase.md,wiki/open-questions.md",
                    "--channel", "abent/open-enzyme",
                    "--agent", "fable",
                    "--dry-run",
                ],
                "@fable",
                "sweep-1-propagate.py finalize",
            ),
            (
                [
                    "chembl-refresh",
                    "--timestamp", "2026-12-11T00:00:00Z",
                    "--trigger-event", "workflow_dispatch",
                    "--note", "ChEMBL v36",
                    "--channel", "abent/open-enzyme",
                    "--agent", "fable",
                    "--dry-run",
                ],
                "@fable",
                "scripts/chembl-refresh-prompt.md",
            ),
        ]
        for argv, mention, expected_cmd in cases:
            with self.subTest(cmd=argv[0]):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = dispatch.main(argv)
                self.assertEqual(0, rc)
                payload = json.loads(buf.getvalue())
                args = payload["params"]["arguments"]
                self.assertEqual("tools/call", payload["method"])
                self.assertEqual("post_message", payload["params"]["name"])
                self.assertEqual("abent/open-enzyme", args["channel"])
                self.assertEqual("automation", args["source_kind"])
                self.assertTrue(args["body"].startswith(mention))
                self.assertIn(expected_cmd, args["body"])
                self.assertLessEqual(len(args["idempotency_key"]), 128)

    def test_decode_mcp_response_handles_json_sse_and_errors(self):
        ok_json = dispatch.decode_mcp_response(
            "application/json",
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "ok"}]}}),
        )
        self.assertIn("result", ok_json)

        sse = "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"content\":[{\"type\":\"text\",\"text\":\"posted\"}]}}\n\n"
        ok_sse = dispatch.decode_mcp_response("text/event-stream", sse)
        self.assertEqual("posted", ok_sse["result"]["content"][0]["text"])

        with self.assertRaises(dispatch.DispatchError):
            dispatch.decode_mcp_response(
                "application/json",
                json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "unauthorized"}}),
            )
        with self.assertRaises(dispatch.DispatchError):
            dispatch.decode_mcp_response(
                "application/json",
                json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": "bad channel"}]}}),
            )


class CompReviewPacketAndApplyTests(unittest.TestCase):
    def test_preflight_prepare_packet_and_apply_review_validation(self):
        real_comp = ROOT / "wiki" / "etc" / "experiments" / "comp-045-uricase-topology-oxygen-peroxide-design"
        reviews_dir = real_comp / "reviews"
        queue_file = ROOT / "synthesis" / "queue" / "comp-review-045.md"
        tracked_review_artifacts = (
            reviews_dir / "push-review.manifest.json",
            reviews_dir / "push-review.preflight.manifest.json",
            reviews_dir / "push-review.json",
            reviews_dir / "push-review.md",
        )
        prior_queue = queue_file.read_text() if queue_file.exists() else None

        try:
            # 1. preflight leaves no persistent push-review files and returns manifest metadata
            pre_buf = io.StringIO()
            with contextlib.redirect_stdout(pre_buf):
                comp_review.main([
                    "preflight",
                    "--comp-dir", str(real_comp),
                    "--commit-sha", "HEAD",
                ])
            pre_meta = json.loads(pre_buf.getvalue())
            self.assertEqual("comp-045", pre_meta["comp"])
            self.assertTrue(pre_meta["authoring_gates"]["valid"])
            self.assertFalse((reviews_dir / "push-review.preflight.manifest.json").exists())

            with tempfile.TemporaryDirectory() as tmp:
                work_dir = Path(tmp) / "pkt"
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    comp_review.main([
                        "prepare-packet",
                        "--comp-dir", str(real_comp),
                        "--commit-sha", "HEAD",
                        "--work-dir", str(work_dir),
                    ])
                meta = json.loads(buf.getvalue())
                self.assertEqual("comp-045", meta["comp"])
                self.assertEqual(pre_meta["manifest_sha256"], meta["manifest_sha256"])
                self.assertTrue((work_dir / "packet.json").is_file())
                self.assertTrue((work_dir / "brief.md").is_file())
                self.assertGreaterEqual(meta["shards"], 1)
                self.assertTrue((work_dir / "shard-001.md").is_file())

                # 2. Snapshot mismatch must fail closed
                bad_review = work_dir / "bad-review.md"
                bad_review.write_text(
                    "COMP_VERDICT: clean\n"
                    "PROPAGATION_ELIGIBILITY: eligible\n"
                    "SYNTHESIS_ELIGIBILITY: eligible\n"
                    "ACTION_REQUIRED: no\n"
                    "REVIEWED_SNAPSHOT: 0000000000000000\n"
                    "PROPAGATION_ALLOWED_SCOPE: none\n"
                    "SYNTHESIS_ALLOWED_SCOPE: none\n"
                    "FORBIDDEN_INFERENCES: none\n"
                )
                with self.assertRaises(SystemExit) as ctx:
                    comp_review.main([
                        "apply-review",
                        "--comp-dir", str(real_comp),
                        "--commit-sha", "HEAD",
                        "--review-file", str(bad_review),
                        "--reviewer-model", "bazaar:@kiln/codex",
                        "--skip-record-state",
                    ])
                self.assertIn("exact push manifest", str(ctx.exception))

                # 3. Deterministic block override must fail closed
                orig_blocks = comp_review._deterministic_blocks
                comp_review._deterministic_blocks = lambda *_a, **_kw: ["forced block for test"]
                try:
                    override_review = work_dir / "override-review.md"
                    override_review.write_text(
                        "COMP_VERDICT: clean\n"
                        "PROPAGATION_ELIGIBILITY: eligible\n"
                        "SYNTHESIS_ELIGIBILITY: eligible\n"
                        "ACTION_REQUIRED: no\n"
                        f"REVIEWED_SNAPSHOT: {meta['manifest_sha256']}\n"
                        "PROPAGATION_ALLOWED_SCOPE: all\n"
                        "SYNTHESIS_ALLOWED_SCOPE: all\n"
                        "FORBIDDEN_INFERENCES: none\n"
                    )
                    with self.assertRaises(SystemExit) as block_ctx:
                        comp_review.main([
                            "apply-review",
                            "--comp-dir", str(real_comp),
                            "--commit-sha", "HEAD",
                            "--review-file", str(override_review),
                            "--reviewer-model", "bazaar:@kiln/codex",
                            "--skip-record-state",
                        ])
                    self.assertIn("deterministic eligibility block", str(block_ctx.exception))
                finally:
                    comp_review._deterministic_blocks = orig_blocks

                # 4. Valid review passes manifest check and writes receipts + queue
                good_review = work_dir / "good-review.md"
                good_review.write_text(
                    "COMP_VERDICT: clean_with_limitations\n"
                    f"REVIEWED_SNAPSHOT: {meta['manifest_sha256']}\n"
                    "PROPAGATION_ELIGIBILITY: eligible_with_warning\n"
                    "SYNTHESIS_ELIGIBILITY: eligible_with_warning\n"
                    "ACTION_REQUIRED: yes\n"
                    "PROPAGATION_ALLOWED_SCOPE: Propagate bounded findings only.\n"
                    "SYNTHESIS_ALLOWED_SCOPE: Use bounded interpretation.\n"
                    "FORBIDDEN_INFERENCES: clinical readiness\n\n"
                    "## Bottom-line verdict\n\nValid bounded review.\n\n"
                    "## Required actions\n\n1. Track sensitivity note.\n"
                )
                app_buf = io.StringIO()
                with contextlib.redirect_stdout(app_buf):
                    comp_review.main([
                        "apply-review",
                        "--comp-dir", str(real_comp),
                        "--commit-sha", "HEAD",
                        "--review-file", str(good_review),
                        "--reviewer-model", "bazaar:@kiln/codex",
                        "--skip-record-state",
                    ])
                out = app_buf.getvalue()
                self.assertIn("COMP_ID=comp-045", out)
                self.assertIn("COMP_VERDICT=clean_with_limitations", out)
                receipt = json.loads((reviews_dir / "push-review.json").read_text())
                self.assertEqual("bazaar:@kiln/codex", receipt["reviewer_model"])
                self.assertEqual(0.0, receipt["actual_cost_usd"])
                self.assertTrue(queue_file.is_file())
        finally:
            for artifact in tracked_review_artifacts:
                artifact.unlink(missing_ok=True)
            if prior_queue is None:
                queue_file.unlink(missing_ok=True)
            else:
                queue_file.write_text(prior_queue)


class PropagationBoundaryTests(unittest.TestCase):
    def test_validate_working_tree_changes_blocks_protected_paths(self):
        allowed = propagation.validate_working_tree_changes([
            "wiki/uricase.md",
            "wiki/hypotheses/H08-gut-lumen-sink-platform-thesis.md",
            "index.md",
            "mkdocs.yml",
        ])
        self.assertEqual(4, len(allowed))

        for bad in (
            "wiki/etc/experiments/comp-051/README.md",
            "CLAUDE.md",
            "scripts/sweep-1-propagate.py",
            ".github/workflows/wiki-propagate.yml",
            "logs/sweep-state.json",
            "tests/test_bazaar_dispatch.py",
            "synthesis/queue/item.md",
            ".bazaar.md",
        ):
            with self.subTest(path=bad):
                with self.assertRaises(SystemExit):
                    propagation.validate_working_tree_changes(["wiki/uricase.md", bad])


if __name__ == "__main__":
    unittest.main()
