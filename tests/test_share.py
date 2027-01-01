import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class ShareReviewCard(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.vault = self.base / "demo-vault"

    def run_pc(self, *args, root=None, ok=True):
        target_root = self.vault if root is None else root
        cmd = [sys.executable, "-m", "personal_context", "--root", str(target_root), *args]
        env = dict(os.environ)
        if os.name != "nt":
            env["TZ"] = "Asia/Shanghai"
        proc = subprocess.run(
            cmd, cwd=REPO, check=False, env=env,
            text=True, encoding="utf-8", capture_output=True,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr or proc.stdout)
        return json.loads(proc.stdout) if ok else proc.stderr

    def test_share_review_zero_leakage_svg_markdown_and_output_guards(self):
        demo = self.run_pc("demo", "--lang", "en", "--output", str(self.vault))
        report_id = demo["report_id"]

        card = self.run_pc("share-review", report_id)
        self.assertFalse(card["paused"])
        self.assertTrue(card["anonymized"])
        self.assertEqual(card["topics"], [])
        self.assertEqual(card["report_id"], report_id)
        self.assertEqual(
            set(card["providers"]),
            {"Claude Code", "Codex", "Cursor", "Antigravity"},
        )
        self.assertEqual(card["metrics"]["verified_decisions"], 3)
        self.assertEqual(card["metrics"]["background_isolated"], 1)
        self.assertEqual(card["metrics"]["hypotheses_held"], 1)
        self.assertEqual(card["metrics"]["counterexamples_tested"], 1)
        self.assertEqual(card["metrics"]["corrections_applied"], 1)

        # Privacy invariant: zero project paths, session IDs, tokens, or raw quotes
        combined = card["svg"] + "\n" + card["markdown"]
        for forbidden in (
            "/demo/acme-api",
            "/demo/mobile-reader",
            "/demo/cloud-loadtest",
            "claude-acme-01",
            "codex-acme-02",
            "agy-reader-03",
            "cursor-loadtest-04",
            "ghp_DemoToken9",
            "MongoDB Atlas",
        ):
            self.assertNotIn(forbidden, combined)
        self.assertTrue(card["svg"].lstrip().startswith("<svg"))

        # Opt-in --include-topics includes sanitized topic names and still omits paths
        with_topics = self.run_pc("share-review", report_id, "--include-topics")
        self.assertFalse(with_topics["anonymized"])
        self.assertGreaterEqual(len(with_topics["topics"]), 1)
        self.assertIn("Approved Topics:", with_topics["svg"])
        self.assertNotIn("/demo/", with_topics["svg"])

        # Chinese rendering override and file writing (.svg, .md, and directory bundle)
        out_dir = self.base / "exported-cards"
        exported = self.run_pc("share-review", "--lang", "zh", "--output", str(out_dir))
        self.assertEqual(exported["lang"], "zh")
        svg_file = Path(exported["written"]["svg_path"])
        md_file = Path(exported["written"]["markdown_path"])
        self.assertTrue(svg_file.is_file())
        self.assertTrue(md_file.is_file())
        self.assertIn("本人确认决策", svg_file.read_text(encoding="utf-8"))
        self.assertIn("每周 AI 协作认知快照", md_file.read_text(encoding="utf-8"))

        # Refuse overwriting without --force; allow with --force
        self.run_pc("share-review", "--output", str(out_dir), ok=False)
        self.run_pc("share-review", "--output", str(out_dir), "--force")

        # Refuse writing inside repository directory
        inside_repo = REPO / "tmp-card-should-fail.svg"
        self.addCleanup(lambda: inside_repo.unlink(missing_ok=True))
        self.run_pc("share-review", "--output", str(inside_repo), ok=False)

        # Respect paused state
        self.run_pc("pause")
        self.assertEqual(self.run_pc("share-review"), {"paused": True})


if __name__ == "__main__":
    unittest.main()
