import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.records import parse, parse_external_json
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
            proc = run("records", "本轮.txt", "--encoding", "gb18030", "-o", "a.json")
            self.assertEqual(json.loads(proc.stdout), {"records": 2})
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

    def test_cnki_search_json_adapter(self):
        data = {
            "query": {"q": "鲁迅乡土", "field": "topic", "from": 2020,
                      "to": 2025, "types": ["journal"], "sort": "relevance", "size": 5,
                      "cookie": "private", "headers": {"Authorization": "secret"}},
            "total_hits": 9,
            "fetched": 1,
            "results": [{"seq": 1, "title": "示例论文", "url":
                         "https://kns.cnki.net/kcms/detail?filename=TEST_1&token=secret",
                         "authors": ["甲"], "doc_type": "journal", "source": "示例刊",
                         "year": 2025, "volume": "12", "issue": "3", "pages": "7-9",
                         "doi": "10.1234/test", "cited": 4, "downloads": 0,
                         "filename": "TEST_1", "export_key": "private"}],
        }
        batch = parse_external_json(json.dumps(data), "cnki-search")
        self.assertEqual(batch["status"], "external_unverified")
        self.assertEqual(batch["source_tool"], "ExquisiteCore/CNKI-search")
        self.assertEqual((batch["source_total_hits"], batch["source_fetched"]), (9, 1))
        row = batch["records"][0]
        self.assertEqual((row["title"], row["authors"], row["year"], row["source"]),
                         ("示例论文", ["甲"], "2025", "示例刊"))
        self.assertEqual(row["evidence"], "题录")
        self.assertEqual((row["cited"], row["downloads"], row["record_id"]), (4, 0, "TEST_1"))
        self.assertNotIn("token", row["url"])
        self.assertNotIn("export_key", row)
        self.assertNotIn("cookie", batch["source_conditions"])
        self.assertNotIn("headers", batch["source_conditions"])

    def test_humlit_json_array_and_search_wrapper(self):
        raw = [{"title": "数组论文", "authors": "甲;乙", "journal": "示例刊",
                "year": 2024, "doi": "10.1234/humlit", "source": "cnki",
                "evidence_level": "全文", "abstract": "仅作为可用字段"}]
        batch = parse_external_json(json.dumps(raw, ensure_ascii=False), "humlit")
        self.assertEqual(batch["source_status"], "exported_json")
        self.assertEqual(batch["records"][0]["source"], "示例刊")
        self.assertEqual(batch["records"][0]["authors"], ["甲", "乙"])
        self.assertEqual(batch["records"][0]["evidence"], "题录")
        self.assertEqual(batch["records"][0]["source_evidence_claim"], "全文")

        wrapped = {
            "status": "success", "count": 1,
            "results": [{"title": "检索论文", "authors": ["作者"], "journal": "期刊",
                         "date": "2025-01-02", "source": "CNKI", "cited_by": 7,
                         "url": "https://example.org/paper?token=private"}],
            "source_statuses": {"cnki": {"status": "success", "count": 1}},
            "retrieval": {"requested": {"keyword": "研究问题", "field": "主题"}, "verified": True},
        }
        batch = parse_external_json(json.dumps(wrapped, ensure_ascii=False), "humlit")
        row = batch["records"][0]
        self.assertEqual((batch["query"], row["year"], row["tool"]),
                         ("研究问题", "2025", "HumLit"))
        self.assertEqual((row["database"], row["cited"]), ("CNKI", 7))
        self.assertEqual(row["source_conditions"]["verified"], True)
        self.assertEqual(row["source_statuses"]["cnki"]["status"], "success")
        self.assertNotIn("token", row["url"])
        self.assertEqual(row["evidence"], "题录")

    def test_humlit_preserves_data_source_and_unknown_publication(self):
        raw = [{"title": "刊名未知", "authors": "作者", "source": "NSSD", "source_id": "record-1"},
               {"title": "英文论文", "authors": "Jane Doe, Qi Zhang", "journal": "Article Venue",
                "source": "OpenAlex", "cited_by": 0}]
        batch = parse_external_json(json.dumps(raw), "humlit")
        nssd, openalex = batch["records"]
        self.assertEqual((nssd["database"], nssd["record_id"], nssd["source"]), ("NSSD", "record-1", ""))
        self.assertNotIn("cited", nssd)
        self.assertEqual((openalex["database"], openalex["source"], openalex["cited"]),
                         ("OpenAlex", "Article Venue", 0))
        self.assertEqual(openalex["authors"], ["Jane Doe", "Qi Zhang"])

    def test_external_json_rejects_partial_and_inconsistent_inputs(self):
        for data in (
            {"status": "partial", "count": 1, "results": [{"title": "甲"}]},
            {"status": "error", "count": 0, "results": []},
            {"status": "success", "count": 1, "results": [{"title": "甲"}],
             "source_statuses": {"cnki": {"status": "error", "error": "blocked"}}},
            {"status": "success", "count": 1, "results": [{"title": "甲"}],
             "source_statuses": {"cnki": {"status": "running"}}},
            {"status": "warning", "code": "OTHER_WARNING", "count": 0, "results": []},
            {"status": "warning", "code": "NO_RESULTS", "count": 1,
             "results": [{"title": "甲"}]},
            {"status": "warning", "code": "NO_RESULTS", "count": False, "results": []},
            {"status": "success", "count": 2, "results": [{"title": "甲"}]},
            {"status": "success", "count": 1, "results": [{"authors": ["甲"]}]},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_external_json(json.dumps(data), "humlit")

        bad_cnki = {"query": {"q": "检索"}, "total_hits": 2, "fetched": 1,
                    "results": [{"title": "甲"}, {"title": "乙"}]}
        with self.assertRaisesRegex(ValueError, "不一致"):
            parse_external_json(json.dumps(bad_cnki), "cnki-search")
        for change in ({"status": "blocked"}, {"error": "captcha"}, {"total_hits": 9}, {"query": {}}):
            empty_cnki = {"query": {"q": "检索"}, "total_hits": 0, "fetched": 0, "results": []}
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_external_json(json.dumps(dict(empty_cnki, **change)), "cnki-search")
        with self.assertRaisesRegex(ValueError, "有效 JSON"):
            parse_external_json("<html>验证码</html>", "humlit")

    def test_external_json_cli_merge_export_pipeline(self):
        cnki = {
            "query": {"q": "主题 鲁迅", "field": "topic", "sort": "relevance", "size": 2},
            "total_hits": 8, "fetched": 1,
            "results": [{"seq": 1, "title": "CLI 论文", "authors": ["作者"],
                         "source": "示例刊", "year": 2025, "doc_type": "journal",
                         "doi": "10.1234/cli", "citation": "引用预览", "downloads": 12,
                         "url": "https://cnki.net/item?filename=PUB_1&token=private"}],
        }
        humlit = {
            "status": "success", "count": 1,
            "results": [{"title": "CLI 论文", "authors": "作者", "source": "CNKI", "journal": "示例刊",
                         "year": 2025, "doi": "10.1234/cli", "evidence_level": "全文"}],
            "source_statuses": {"cnki": {"status": "success", "count": 1}},
            "retrieval": {"requested": {"keyword": "另一次检索"}},
        }
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            (tmp / "cnki.json").write_text(json.dumps(cnki), encoding="utf-8")
            (tmp / "humlit.json").write_text(json.dumps(humlit), encoding="utf-8")
            scripts = Path(__file__).resolve().parents[1] / "scripts"

            def run(name, *args):
                return subprocess.run([sys.executable, "-B", str(scripts / (name + ".py")), *args],
                                      cwd=tmp, capture_output=True, check=True)

            run("records", "cnki.json", "--format", "cnki-search-json", "-o", "cnki-batch.json")
            run("records", "humlit.json", "--format", "humlit-json", "--query", "仅作补充",
                "-o", "humlit-batch.json")
            run("merge", "cnki-batch.json", "humlit-batch.json", "-o", "merged.json")
            run("export", "merged.json", "--csv", "evidence.csv", "--ris", "library.ris")
            report = json.loads((tmp / "merged.json").read_text(encoding="utf-8"))
            self.assertEqual({batch["status"] for batch in report["batch_info"].values()}, {"external_unverified"})
            self.assertEqual(report["coverage"], {})
            self.assertEqual(report["groups"], 1)
            with (tmp / "evidence.csv").open(encoding="utf-8-sig", newline="") as stream:
                row, = csv.DictReader(stream)
            self.assertEqual(row["highest_evidence"], "题录")
            provenance = json.loads(row["provenance"])
            self.assertEqual(provenance[0]["tool"], "ExquisiteCore/CNKI-search")
            self.assertEqual(provenance[0]["source_total_hits"], 8)
            self.assertEqual(provenance[0]["query"], "主题 鲁迅")
            self.assertEqual(provenance[0]["downloads"], 12)
            self.assertEqual(provenance[0]["citation"], "引用预览")
            self.assertEqual(provenance[1]["source_status"], "success")
            self.assertEqual(provenance[1]["source_evidence_claim"], "全文")
            self.assertEqual(provenance[1]["query"], "另一次检索")
            self.assertNotIn("token", provenance[0]["url"])
            ris, = parse((tmp / "library.ris").read_text(encoding="utf-8"))
            self.assertEqual(ris["doi"], "10.1234/cli")

    def test_external_json_cli_writes_nothing_for_invalid_input(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder) / "upstream.json", Path(folder) / "out.json"
            script = Path(__file__).resolve().parents[1] / "scripts" / "records.py"
            for content in ('{', '{"status":"partial","results":[]}',
                            '{"results":[],"retrieval":{"total_hits":NaN}}'):
                with self.subTest(content=content):
                    src.write_text(content, encoding="utf-8")
                    result = subprocess.run([sys.executable, "-B", str(script), str(src),
                                             "--format", "humlit-json", "-o", str(dst)],
                                            capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(dst.exists())
                    self.assertEqual(src.read_text(encoding="utf-8"), content)
