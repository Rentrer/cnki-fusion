import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import install


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.conf = self.home / "独立配置"
        self.conf.mkdir()
        self.rule = self.conf / "AGENTS.md"
        self.skill = self.home / ".agents/skills/cnki-fusion"

    def execute(self, action):
        with contextlib.redirect_stdout(io.StringIO()):
            return install.run(action, self.home, self.conf)

    def test_repeat_and_disable(self):
        self.rule.write_bytes("已有内容\r\n".encode())
        self.assertEqual(self.execute("check"), 1)
        self.assertFalse(self.skill.exists())
        self.execute("install")
        self.execute("install")
        self.assertEqual(self.execute("check"), 0)
        self.assertEqual(self.rule.read_bytes().count(install.START.encode()), 1)
        self.assertTrue(self.rule.read_bytes().startswith("已有内容\r\n".encode()))
        self.assertIn("查文献", self.rule.read_text(encoding="utf8"))
        self.assertTrue(install.same_skill(self.skill))
        self.execute("disable")
        self.assertEqual(self.rule.read_bytes(), "已有内容\r\n".encode())
        self.assertFalse(self.skill.exists())

    def test_active_override(self):
        override = self.conf / "AGENTS.override.md"
        self.rule.write_bytes(b"unchanged")
        override.write_bytes(b"override")
        self.execute("install")
        self.assertEqual(self.rule.read_bytes(), b"unchanged")
        self.assertTrue(override.read_bytes().startswith(b"override\n"))
        self.assertEqual(self.execute("check"), 0)

    def test_installed_commands_from_external_working_directory(self):
        self.execute("install")
        capability_file = Path("evals/capability-contract.json")
        self.assertEqual((self.skill / capability_file).read_bytes(), (install.SRC / capability_file).read_bytes())
        (self.home / "input.txt").write_text(
            "RT Journal Article\nT1 示例\nA1 甲\nJF 示例刊\nYR 2025\nOP 3-5", encoding="utf8")

        def invoke(name, *args):
            script = self.skill / "scripts" / (name + ".py")
            proc = subprocess.run([sys.executable, "-B", str(script), *args],
                                  cwd=self.home, capture_output=True, text=True, check=True)
            return json.loads(proc.stdout)

        self.assertEqual(invoke("records", "input.txt", "-o", "batch.json")["records"], 1)
        self.assertEqual(invoke("merge", "batch.json", "-o", "m.json")["groups"], 1)
        self.assertEqual(invoke("export", "m.json", "--ris", "out.ris")["ris_records"], 1)
        self.assertIn("EP  - 5", (self.home / "out.ris").read_text(encoding="utf8"))

        (self.home / "humlit.json").write_text(json.dumps([{"title": "候选题录"}]), encoding="utf-8")
        self.assertEqual(invoke("records", "humlit.json", "--format", "humlit-json", "--query", "田野",
                                "-o", "external.json"), {"records": 1, "status": "external_unverified"})
        batch = json.loads((self.home / "external.json").read_text(encoding="utf-8"))
        self.assertEqual(batch["query"], "田野")
        self.assertEqual(batch["records"][0]["query"], "田野")

    def test_old_version_backed_up(self):
        self.skill.mkdir(parents=True)
        old = b"---\nname: cnki-fusion\n---\nold"
        (self.skill / "SKILL.md").write_bytes(old)
        self.execute("install")
        copies = list((self.home / ".agents/cnki-fusion-backups").glob("*/cnki-fusion/SKILL.md"))
        self.assertEqual([p.read_bytes() for p in copies], [old])
        self.assertEqual(self.execute("check"), 0)

    def test_foreign_directory(self):
        self.skill.mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.execute("install")
        self.assertFalse(self.rule.exists())

    def test_invalid_markers(self):
        self.rule.write_text(install.START, encoding="utf8")
        with self.assertRaises(ValueError):
            self.execute("install")
        self.assertFalse(self.skill.exists())

    def test_rollback(self):
        self.skill.mkdir(parents=True)
        old = b"---\nname: cnki-fusion\n---\nold"
        (self.skill / "SKILL.md").write_bytes(old)
        with patch.object(install, "replace_rules", side_effect=OSError("demo")):
            with self.assertRaises(OSError):
                self.execute("install")
        self.assertEqual((self.skill / "SKILL.md").read_bytes(), old)
