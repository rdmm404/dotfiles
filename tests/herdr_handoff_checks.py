"""Tests for global/.local/bin/herdr-handoff."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "global/.local/bin/herdr-handoff"


class HerdrHandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.work = self.home / "repo"
        self.work.mkdir()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "XDG_DATA_HOME": str(self.home / "data"),
            "TMPDIR": str(self.home / "tmp"),
        }
        (self.home / "tmp").mkdir()

    def make_opencode_db(self):
        db = self.home / "data/opencode/opencode.db"
        db.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(db)
        con.execute("""CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY,
            parent_id TEXT,
            directory TEXT NOT NULL,
            title TEXT,
            agent TEXT,
            model TEXT,
            time_updated INTEGER NOT NULL,
            time_archived INTEGER
        )""")
        return con

    def run_cli(self, *args, env=None, check=True):
        merged = dict(self.env, **(env or {}))
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=merged,
            capture_output=True,
            text=True,
            check=check,
        )

    def test_resolve_prefers_exact_label_and_loads_model(self):
        con = self.make_opencode_db()
        con.execute(
            "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "ses_exact",
                None,
                str(self.work),
                "brief-2026-12-23",
                "general",
                json.dumps({"providerID": "google-vertex", "id": "gemini-4-hydrogen", "variant": "medium"}),
                1798000000000,
                None,
            ),
        )
        con.commit()
        con.close()

        term = {
            "address": "t17k",
            "cwd": str(self.home),
            "status": {"app": "opencode", "state": "idle"},
            "labels": {
                "session_id.opencode": "ses_exact",
                "session_title.opencode": "brief-2026-12-23",
            },
        }
        res = self.run_cli("resolve", "--terminal-json", json.dumps(term))
        got = json.loads(res.stdout)
        self.assertTrue(got["ok"])
        self.assertEqual(got["session_id"], "ses_exact")
        self.assertEqual(got["session_source"], "label")
        self.assertEqual(got["cwd"], str(self.work))
        self.assertEqual(got["session_agent"], "general")
        self.assertEqual(got["session_model"], "google-vertex/gemini-4-hydrogen#medium")

    def test_resolve_falls_back_to_title_even_if_terminal_cwd_differs(self):
        con = self.make_opencode_db()
        con.execute(
            "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_title", None, str(self.work), "brief-2026-12-23", "Brains", None, 1798000000000, None),
        )
        con.commit()
        con.close()

        term = {
            "address": "t17k",
            "cwd": str(self.home),
            "title": "OC | brief-2026-12-23",
            "status": {"app": "opencode", "state": "idle"},
            "labels": {"session_title.opencode": "brief-2026-12-23"},
        }
        res = self.run_cli("resolve", "--terminal-json", json.dumps(term))
        got = json.loads(res.stdout)
        self.assertTrue(got["ok"])
        self.assertEqual(got["session_id"], "ses_title")
        self.assertEqual(got["session_source"], "title_match")
        self.assertEqual(got["cwd"], str(self.work))

    def test_resolve_claude_and_pi_and_shell_error(self):
        claude_dir = self.home / ".claude/projects/demo"
        claude_dir.mkdir(parents=True)
        (claude_dir / "cid-99.jsonl").write_text(
            json.dumps({"type": "custom-title", "customTitle": "Fix auth", "cwd": str(self.work)}) + "\n"
        )
        term_c = {
            "address": "t2",
            "cwd": str(self.work),
            "status": {"app": "claude-code", "state": "idle"},
            "labels": {"session_id.claude": "cid-99"},
        }
        got_c = json.loads(self.run_cli("resolve", "--terminal-json", json.dumps(term_c)).stdout)
        self.assertTrue(got_c["ok"])
        self.assertEqual(got_c["agent"], "claude")
        self.assertEqual(got_c["session_id"], "cid-99")

        pi_dir = self.home / ".pi/agent/sessions/demo"
        pi_dir.mkdir(parents=True)
        pi_file = pi_dir / "2026_abc.jsonl"
        pi_file.write_text(
            json.dumps({"type": "session", "cwd": str(self.work)}) + "\n"
            + json.dumps({"type": "session_info", "name": "Refactor parser"}) + "\n"
        )
        term_p = {
            "address": "t3",
            "cwd": str(self.work),
            "status": {"app": "pi", "state": "idle"},
            "labels": {"session_title.pi": "Refactor parser"},
        }
        got_p = json.loads(self.run_cli("resolve", "--terminal-json", json.dumps(term_p)).stdout)
        self.assertTrue(got_p["ok"])
        self.assertEqual(got_p["agent"], "pi")
        self.assertEqual(got_p["session_id"], str(pi_file))

        term_sh = {"address": "t4", "cwd": str(self.work), "foreground": {"name": "zsh"}}
        got_sh = json.loads(self.run_cli("resolve", "--terminal-json", json.dumps(term_sh)).stdout)
        self.assertFalse(got_sh["ok"])

    def test_run_opencode_fork_writes_handoff_and_builds_target_argv(self):
        args_log = self.home / "opencode-args.json"
        fake = self.bin / "opencode"
        fake.write_text(
            f"#!{sys.executable}\n"
            f"import json, sys\n"
            f"open({str(args_log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
            f"print('# Handoff\\n\\nEverything needed to continue cleanly.')\n"
        )
        fake.chmod(0o755)

        skill = self.home / "SKILL.md"
        skill.write_text("---\nname: handoff\n---\nSummarize the work cleanly.\n")
        out = self.home / "tmp/handoff-out.md"

        res = self.run_cli(
            "run",
            "--source-agent", "opencode",
            "--session-id", "ses_123",
            "--title", "brief-2026-12-23",
            "--cwd", str(self.work),
            "--session-agent", "general",
            "--session-model", "google-vertex/gemini-4-hydrogen#medium",
            "--target-agent", "claude",
            "--focus", "investigate POV-2774",
            "--skill-path", str(skill),
            "--out", str(out),
            "--no-exec",
        )
        got = json.loads(res.stdout)
        self.assertTrue(got["ok"])
        self.assertEqual(got["out"], str(out))
        self.assertIn("# Handoff", out.read_text())

        called = json.loads(args_log.read_text())
        self.assertEqual(called[:6], ["run", "--session", "ses_123", "--fork", "--archived", "--auto"])
        self.assertIn("--agent", called)
        self.assertIn("general", called)
        self.assertIn("--model", called)
        self.assertIn("google-vertex/gemini-4-hydrogen#medium", called)
        self.assertIn("Summarize the work cleanly.", called[-1])
        self.assertIn("investigate POV-2774", called[-1])
        self.assertNotIn("name: handoff", called[-1])

        self.assertEqual(got["target_argv"], [
            "claude",
            f"Read the handoff document at {out} and continue from there.",
        ])

    def test_run_failure_does_not_close_old_tab(self):
        fake = self.bin / "opencode"
        fake.write_text("#!/bin/sh\necho 'boom' >&2\nexit 1\n")
        fake.chmod(0o755)
        herdr_log = self.home / "herdr-app.log"
        fake_herdr = self.bin / "herdr-app"
        fake_herdr.write_text(f"#!/bin/sh\necho \"$*\" >> {str(herdr_log)!r}\n")
        fake_herdr.chmod(0o755)

        res = self.run_cli(
            "run",
            "--source-agent", "opencode",
            "--session-id", "ses_123",
            "--cwd", str(self.work),
            "--replace-tab", "tb_old",
            "--no-exec",
            check=False,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertFalse(herdr_log.exists())


if __name__ == "__main__":
    unittest.main()
