import contextlib
import io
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
