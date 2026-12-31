"""Synthetic data only. Run from the skill root with unittest discovery."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.export import export
from scripts.merge import merge


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.csv = self.folder / "evidence.csv"
        self.ris = self.folder / "library.ris"
        self.row = {"title": "模拟甲", "authors": ["甲", "Smith, Jane"], "year": 2024,
                    "source": "模拟刊", "doi": "10.1234/test", "doc_type": "journal"}

    def table(self):
        with self.csv.open(encoding="utf-8-sig", newline="") as fp:
            return list(csv.DictReader(fp))

    def test_cli_roundtrip(self):
        first = dict(self.row, database="示例库", tool="示例工具", round=1, cited=0, pages="1–10",
                     reason="示例相关理由", url="https://example.org/1", tiers=["CSSCI"],
                     keywords=["关键词甲", "关键词乙"])
        second = dict(self.row, doi="https://doi.org/10.1234/TEST", round=2, cited=3, abstract="示例摘要",
                      evidence="摘要", query="示例检索词", seed="示例种子", relation="citing")
        report = merge([("初查", [first]), ("补查", [second])])
        source = self.folder / "merged.json"
        source.write_text(json.dumps(report), encoding="utf-8-sig")
        script = Path(__file__).resolve().parents[1] / "scripts" / "export.py"
        done = subprocess.run([sys.executable, "-B", str(script), str(source),
                               "--csv", str(self.csv), "--ris", str(self.ris)],
                              check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(done.stdout)["ris_records"], 1)
        self.assertTrue(self.csv.read_bytes().startswith(b"\xef\xbb\xbf"))
        row, = self.table()
        self.assertEqual(row["cited"], "0 | 3")
        self.assertEqual(row["evidence"], "题录 | 摘要")
        self.assertEqual(row["highest_evidence"], "摘要")
        self.assertEqual(row["availability"], "含摘要文本")
        self.assertEqual(row["reason"], "示例相关理由")
        self.assertEqual(row["tiers"], "CSSCI")
        self.assertEqual(row["keywords"], "关键词甲; 关键词乙")
        origins = json.loads(row["provenance"])
        self.assertEqual([(o["batch"], o["index"], o["round"]) for o in origins],
                         [("初查", 1, 1), ("补查", 1, 2)])
        self.assertEqual(origins[1]["query"], "示例检索词")
        self.assertEqual(origins[1]["relation"], "citing")
        ris = self.ris.read_text(encoding="utf-8")
        for line in ("TY  - JOUR", "TI  - 模拟甲", "AU  - 甲", "AU  - Smith, Jane",
                     "DO  - 10.1234/test", "JO  - 模拟刊", "SP  - 1", "EP  - 10",
                     "UR  - https://example.org/1", "KW  - 关键词乙", "ER  - "):
            self.assertIn(line + "\n", ris)
        self.assertIn(row["provenance"], ris)
        self.assertEqual(ris.count("TY  - "), 1)

    def test_conflicts_only_in_table(self):
        records = [self.row, dict(self.row, year=2025), {"title": "同名"}, {"title": "同名"},
                   {"title": "异常标识", "doi": "暂无"}, {"title": "人工复核", "review": ["版本未核"]}]
        stats = export(merge([("一", records)]), self.csv, self.ris)
        self.assertEqual(stats["review_groups"], 5)
        self.assertEqual(self.ris.read_bytes(), b"")
        rows = self.table()
        self.assertIn("year", rows[0]["review"])
        self.assertIn("2025", rows[0]["year"])
        self.assertTrue(all(row["review"] and row["ris_eligible"] == "否" for row in rows))

    def test_sparse_and_trial(self):
        data = [{"title": "试读条目", "trial": True, "evidence": "全文"},
                {"title": "不完整", "complete_article": False, "evidence_level": "全文"},
                {"title": "未阅读", "downloaded": True}]
        export(merge([("一", data)]), self.csv, self.ris)
        self.assertEqual([r["evidence"] for r in self.table()], ["试读", "试读", "题录"])
        self.assertTrue(all(r["ris_eligible"] == "否" for r in self.table()))
        self.assertEqual(self.ris.read_bytes(), b"")

    def test_available_does_not_imply_read(self):
        records = [dict(self.row, title=str(i), doi="", **extra) for i, extra in enumerate([
            {"abstract": "未读"}, {"trial": True}, {"complete_article": False},
            {"complete_article": True, "downloaded": True}, {"pdf_page": 7},
        ])]
        export(merge([("甲", records)]), self.csv, self.ris)
        rows = self.table()
        self.assertEqual([r["evidence"] for r in rows], ["题录"] * 5)
        self.assertEqual([r["availability"] for r in rows],
                         ["含摘要文本", "试读版", "内容不完整", "已下载; 内容完整", ""])

    def test_reading_preserved_per_source(self):
        first = dict(self.row, doc_type="期刊", evidence="摘要")
        second = dict(self.row, doc_type="JOUR", evidence_level="部分正文",
                      print_page=[22, 24], pdf_page=[5, 7], locator="访谈 A、B")
        stats = export(merge([("甲", [first]), ("乙", [second])]), self.csv, self.ris)
        row, = self.table()
        self.assertEqual((stats["ris_records"], row["doc_type"], row["highest_evidence"]),
                         (1, "journal", "部分正文"))
        self.assertEqual((row["print_page"], row["pdf_page"], row["evidence_review"]), ("22; 24", "5; 7", ""))
        a, b = json.loads(row["provenance"])
        self.assertEqual((a["level"], b["level"], b["pdf_page"]), ("摘要", "部分正文", [5, 7]))
        self.assertNotIn("locator", a)

    def test_evidence_review_independent_from_ris(self):
        cases = [
            ({"evidence": "未定义"}, "题录"),
            ({"evidence": "全文", "evidence_level": "摘要"}, "摘要"),
            ({"evidence": "部分正文", "trial": True, "section": "节选"}, "试读"),
            ({"evidence": "全文", "trial": "true"}, "题录"),
            ({"evidence": "部分正文"}, "部分正文"),
            ({"evidence": "全文", "complete_article": False}, "试读"),
        ]
        records = [dict(self.row, title=str(i), doi="", **extra) for i, (extra, _) in enumerate(cases)]
        stats = export(merge([("甲", records)]), self.csv, self.ris)
        self.assertEqual((stats["ris_records"], stats["evidence_review_groups"]), (len(cases), len(cases)))
        self.assertEqual([r["evidence"] for r in self.table()], [level for _, level in cases])
        self.assertTrue(all(r["evidence_review"] and not r["review"] for r in self.table()))

    def test_required_metadata_and_real_type_conflict(self):
        records = [dict(self.row, title=key, doi="", **{key: ""}) for key in ("authors", "source", "year")]
        records.extend([dict(self.row, doc_type="硕士"), dict(self.row, doc_type="doctor")])
        stats = export(merge([("甲", records)]), self.csv, self.ris)
        self.assertEqual((stats["review_groups"], stats["ris_records"]), (4, 0))
        self.assertIn("doc_type 冲突", self.table()[-1]["review"])

    def test_urls_in_old_reports_and_new_origins(self):
        row = dict(self.row, url="https://kns.cnki.net/kcms2/article/abstract?filename=XX202502003"
                   "&dbcode=CJFD&dbname=CJFD2025&v=FAKE_TOKEN#FAKE_TOKEN",
                   seed_url="https://user:FAKE_TOKEN@example.org/a",
                   note="参见 https://example.org/work?access_token=FAKE_TOKEN",
                   access_token="FAKE_TOKEN", raw={"headers": {"Cookie": "FAKE_TOKEN"}})
        report = merge([("甲", [row])])
        self.assertNotIn("FAKE_TOKEN", json.dumps(report))
        self.assertIn("FAKE_TOKEN", row["url"])
        report["items"][0]["records"][0]["row"] = row
        export(report, self.csv, self.ris)
        for p in (self.csv, self.ris):
            content = p.read_text(encoding="utf-8-sig")
            self.assertNotIn("FAKE_TOKEN", content)
            self.assertIn("filename=XX202502003&dbcode=CJFD&dbname=CJFD2025", content)
            self.assertIn("https://example.org/work", content)
        self.assertEqual(self.table()[0]["evidence"], "题录")

    def test_spreadsheet_and_ris_injection(self):
        bad = {"title": "\t=1+1\r\nER  - \nTY  - BOOK", "author": "＋1", "journal": "-1", "year": 2025,
               "reason": " \ufeff@XYZ", "url": "javascript:invalid", "keywords": ["=1", "+2"]}
        export(merge([("=1", [bad])]), self.csv, self.ris)
        row, = self.table()
        for key in ("title", "authors", "source", "reason", "keywords", "batches"):
            self.assertTrue(row[key].startswith("'"), key)
        lines = self.ris.read_text(encoding="utf-8").splitlines()
        self.assertEqual([line for line in lines if line.startswith("TY  - ")], ["TY  - GEN"])
        self.assertFalse(any(line.startswith("UR  - ") for line in lines))

    def test_no_overwrite_or_identical_output_paths(self):
        report = merge([("一", [self.row])])
        with self.assertRaises(ValueError):
            export(report, self.csv, self.csv)
        with self.assertRaises(ValueError):
            export(report)
        self.ris.write_bytes(b"unchanged")
        with self.assertRaises(FileExistsError):
            export(report, self.csv, self.ris)
        self.assertFalse(self.csv.exists())
        self.assertEqual(self.ris.read_bytes(), b"unchanged")

    def test_bad_inputs_and_single_outputs(self):
        for obj in ([], {}, {"items": [], "groups": 1}, {"items": [{"records": []}], "groups": 1}):
            with self.assertRaises(ValueError):
                export(obj, self.csv)
        self.assertFalse(self.csv.exists())
        self.assertEqual(export(merge([("一", [])]), csv_path=self.csv)["csv_rows"], 0)
        self.assertEqual(self.table(), [])
        self.assertEqual(export(merge([("一", [self.row])]), ris_path=self.ris)["ris_records"], 1)


if __name__ == "__main__":
    unittest.main()
