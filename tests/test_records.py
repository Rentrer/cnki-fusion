import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.records import parse
from scripts.merge import merge

TEXT = """RT Journal Article
A1 甲;乙
T1 演示标题
JF 示例刊
YR 2025
DO 10.1234/test
AB 第一行
续行
RT Journal Article
T1 另一个标题
JF 示例刊
YR 2024"""
RIS = """TY  - JOUR
TI  - 演示标题
AU  - 甲
AU  - 乙
JO  - 示例刊
PY  - 2025/01/01
DO  - https://doi.org/10.1234/TEST
SP  - 7
EP  - 9
ER  -
"""


class RecordTests(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as path:
            tmp = Path(path)
            (tmp/"本轮.txt").write_text(TEXT, encoding="gb18030")
            (tmp/"补检.ris").write_text(RIS, encoding="utf-8-sig")
            def run(name, *args):
                script = Path(__file__).resolve().parents[1] / "scripts" / (name+".py")
                return subprocess.run([sys.executable, "-B", str(script), *args], cwd=tmp,
                                      capture_output=True, check=True)
            run("records", "本轮.txt", "--encoding", "gb18030", "-o", "a.json")
            run("records", "补检.ris", "-o", "b.json")
            run("merge", "a.json", "b.json", "-o", "m.json")
            run("export", "m.json", "--csv", "e.csv", "--ris", "z.ris")
            m = json.loads((tmp/"m.json").read_text(encoding="utf8"))
            self.assertEqual((m["groups"],m["exclusive_groups"]), (2,{"a":1,"b":0}))
            self.assertEqual(m["items"][0]["records"][0]["row"]["abstract"],"第一行 续行")
            with (tmp/"e.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["pages"],"7-9")
            self.assertEqual(len(rows), 2)
            self.assertIn("缺少 authors", rows[1]["review"])
            self.assertEqual(len(parse((tmp/"z.ris").read_text(encoding="utf8"))),1)
            with self.assertRaises(subprocess.CalledProcessError):
                run("records", "补检.ris", "-o", "b.json")

    def test_reject_broken(self):
        for data in ("", "RT Journal Article", "TY  - JOUR\nTI  - Title", "<html>验证码</html>"):
            with self.assertRaises(ValueError):
                parse(data)

    def test_ambiguous(self):
        row=parse(TEXT)[0]
        conflict=dict(row,doi="10.1234/OTHER")
        ambiguous=dict(row,doi="")
        data=merge([("a",[row]),("b",[conflict,ambiguous])])
        self.assertEqual((data["groups"],data["review_groups"]),(3,3))

    def test_no_false_empty(self):
        for blob in ({"error":"blocked"}, {"fields":["title"],"rows":[[]]}):
            with self.assertRaises(ValueError):
                merge([("a",blob)])

    def test_column_input(self):
        row = parse(RIS)[0]
        col = {"fields":list(row.keys()),"rows":[list(row.values())]}
        self.assertEqual(merge([("a",[row]),("b",col)])["groups"],1)

    def test_refworks_pages_and_links(self):
        data = ("RT 期刊论文\nT1 示例\nOP 12-15\n"
                "LK https://kns.cnki.net/kcms2/article/abstract?v=EXAMPLE\nAB 有摘要")
        row, = parse(data)
        self.assertEqual((row["pages"], row["doc_type"], row["evidence"]), ("12-15", "journal", "题录"))
        self.assertNotIn("url", row)
        self.assertEqual(parse(data + "\nSP 8\nEP 9")[0]["pages"], "8-9")
        self.assertNotIn("pages", parse("TY  - JOUR\nTI  - 示例\nOP  - 无关\nER  -")[0])
