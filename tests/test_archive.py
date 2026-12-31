import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "archive.py"
spec = importlib.util.spec_from_file_location("archive", SCRIPT)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

# 仅模拟文件头和结束标记，不含真实文献。
SAMPLE = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "download.pdf"
        self.source.write_bytes(SAMPLE)
        self.dest = self.base / "归档"
        self.digest = hashlib.sha256(SAMPLE).hexdigest()

    def save(self, **changes):
        args = dict(pdf=self.source, dest=self.dest, year="2024", author="甲", title="样例")
        return helper.archive(**dict(args, **changes))

    def test_copy_and_duplicate(self):
        result = self.save(expected=self.digest.upper())
        target = self.dest / "2024-甲-样例.pdf"
        self.assertEqual(result, dict(status="saved", path=str(target.resolve()),
                                      sha256=self.digest, bytes=len(SAMPLE)))
        self.assertEqual(target.read_bytes(), SAMPLE)
        self.assertEqual(self.source.read_bytes(), SAMPLE)
        self.assertEqual(self.save(title="另一标题"), dict(result, status="duplicate"))
        self.assertEqual(len(list(self.dest.iterdir())), 1)

    def test_cnki_journal_trailer_keeps_original_bytes(self):
        for doi in (b"<Doi />", b"<Doi>10.1234/j.cnki.test.2025.01.001</Doi>"):
            data = (SAMPLE + b"WebFastLoad\xef\xbb\xbf<FileProperty>" + doi
                    + b"<FileName>TEST202501001</FileName><TableName>CJFDTotal</TableName>"
                    + b"<Type>JOURNAL</Type></FileProperty>")
            self.source.write_bytes(data)
            saved = self.save(expected=hashlib.sha256(data).hexdigest())
            self.assertEqual(Path(saved["path"]).read_bytes(), data)
            self.assertEqual(self.save()["status"], "duplicate")

    def test_cnki_trailer_rejects_unknown_or_incomplete_data(self):
        meta = (b"WebFastLoad\xef\xbb\xbf<FileProperty><Doi /><FileName>TEST202501001</FileName>"
                b"<TableName>CJFDTotal</TableName><Type>JOURNAL</Type></FileProperty>")
        for data in (SAMPLE + b"extra", SAMPLE + meta[:-1], SAMPLE + meta + b"<html>",
                     SAMPLE + meta.replace(b"<Doi />", b"<Doi><script/></Doi>"),
                     SAMPLE + meta.replace(b"JOURNAL", b"UNKNOWN"), SAMPLE[:-6] + meta,
                     SAMPLE + b"junk\n" + meta):
            self.source.write_bytes(data)
            with self.subTest(tail=data[-20:]), self.assertRaises(ValueError):
                self.save()
        self.assertFalse(self.dest.exists())

    def test_same_name_different_content(self):
        first = self.save()
        other = SAMPLE.replace(b"1.7", b"1.6")
        self.source.write_bytes(other)
        second = self.save()
        self.assertEqual(second["status"], "saved")
        self.assertEqual(Path(first["path"]).read_bytes(), SAMPLE)
        self.assertEqual(Path(second["path"]).read_bytes(), other)
        self.assertIn(second["sha256"][:12], second["path"])

    def test_dangerous_name_and_unicode(self):
        result = self.save(author="../甲／乙", title="..\n\\../:<>*\u202e" + "文" * 300)
        target = Path(result["path"])
        self.assertEqual(target.parent, self.dest.resolve())
        self.assertLessEqual(len(target.name.encode()), 255)
        self.assertFalse(set('<>:"/\\|?*\u202e\n').intersection(target.name))

    def test_rejects_unconfirmed_inputs_before_copy(self):
        for changes in [dict(year="../1"), dict(title="  "), dict(author="../"),
                        dict(expected="0" * 64), dict(dest="")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.save(**changes)
        self.assertFalse(self.dest.exists())

    def test_rejects_html_and_incomplete_files(self):
        for data in (b"", b"<html>login</html>", b"%PDF-1.7\n<HTML>login</HTML>\n%%EOF",
                     SAMPLE[:-6], SAMPLE + b"<body>login</body>"):
            self.source.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.save()
        self.assertFalse(self.dest.exists())

    def test_partial_copy_cleanup(self):
        with patch.object(helper.shutil, "copyfileobj", return_value=None):
            with self.assertRaises(ValueError):
                self.save()
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertEqual(self.source.read_bytes(), SAMPLE)

    def test_cli(self):
        cmd = [sys.executable, str(SCRIPT), "--pdf", str(self.source), "--dest", str(self.dest),
               "--title", "样例", "--author", "甲", "--year", "2024"]
        for extra, status, code in [(["--sha256", "bad"], "error", 1),
                                    ([], "saved", 0), ([], "duplicate", 0)]:
            result = subprocess.run(cmd + extra, capture_output=True)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], status)


if __name__ == "__main__":
    unittest.main()
