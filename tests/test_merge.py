import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.merge import merge


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(title="甲", source="示例刊（学报）", authors=["作者"], year="2025")
        self.query = "摘要 田野 AND 刊名 示例刊(学报)，2024–2026，按发表时间排序"
        self.page = dict(status="completed", query=self.query, verified=True, total=3,
                         page=1, page_size=2, first_title="甲", last_title="乙",
                         expected_source="示例刊(学报)", year_from=2024, year_to=2026,
                         records=[self.row, dict(self.row, title="乙")])

    def test_interruption_is_never_zero(self):
        for state in ("partial", "awaiting_user", "running", "blocked", "captcha",
                      "FAILED", "timed_out", "", None):
            for lines in ([], [["甲"]]):
                with self.subTest(state=state, lines=lines), self.assertRaisesRegex(ValueError, "断点"):
                    merge([("之前", [self.row]), ("断点", dict(status=state, fields=["title"], rows=lines))])
        for flags in (dict(isError=True), dict(partial=True), dict(success=False), dict(completed=False),
                      dict(verified=False), dict(retrieval={"verified": False}), dict(total=3)):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                merge([("断点", dict(fields=["title"], rows=[], **flags))])

    def test_cli_does_not_write_partial_report(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dest = Path(folder) / "interrupted.json", Path(folder) / "out.json"
            data = json.dumps(dict(status="partial", fields=["title"], rows=[["甲"]]))
            src.write_text(data)
            script = Path(__file__).resolve().parents[1] / "scripts/merge.py"
            result = subprocess.run([sys.executable, "-B", str(script), str(src), "-o", str(dest)],
                                    cwd=folder, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("interrupted", result.stderr)
            self.assertFalse(dest.exists())
            self.assertEqual(src.read_text(), data)

    def test_zero_and_unverified_are_distinct(self):
        zero = dict(query=self.query, verified=True, total=0, records=[])
        result = merge([("确认为零", zero), ("空表", []), ("旧版", [self.row])])
        self.assertEqual([m["status"] for m in result["batch_info"].values()],
                         ["verified_zero", "unverified_empty", "unverified"])
        for changed in (dict(records=[self.row]), dict(first_title="甲"), dict(verified=False),
                        dict(total=False), dict(query=""), dict(total=-1)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                merge([("错", dict(zero, **changed))])

    def test_external_batches_are_never_promoted_to_verified_coverage(self):
        external = {
            "status": "external_unverified", "source_tool": "HumLit",
            "source_status": "success", "query": self.query,
            "source_total_hits": 10, "source_fetched": 1,
            "source_conditions": {"verified": True},
            "records": [dict(self.row, title="外部候选", evidence_level="全文")],
        }
        result = merge([("外部", external)])
        info = result["batch_info"]["外部"]
        self.assertEqual(info["status"], "external_unverified")
        self.assertEqual(info["source_tool"], "HumLit")
        self.assertEqual(info["source_total_hits"], 10)
        self.assertEqual(result["coverage"], {})
        row = result["items"][0]["records"][0]["row"]
        self.assertEqual(row["evidence"], "题录")
        self.assertEqual(row["source_evidence_claim"], "全文")
        self.assertNotIn("evidence_level", row)

        empty_external = dict(external, source_total_hits=0, source_fetched=0, records=[])
        empty_result = merge([("外部空结果", empty_external)])
        self.assertEqual(empty_result["batch_info"]["外部空结果"]["status"], "external_unverified")
        self.assertEqual(empty_result["coverage"], {})

    def test_external_batch_contract_is_validated(self):
        external = {"status": "external_unverified", "source_tool": "HumLit",
                    "source_status": "success", "source_fetched": 1,
                    "records": [dict(self.row)]}
        for changed in (
            {"verified": True}, {"source_tool": ""}, {"source_status": ""},
            {"source_fetched": 2}, {"source_total_hits": -1},
            {"source_total_hits": 0}, {"query": {"q": "bad"}},
            {"source_status": "partial"}, {"source_status": "captcha"}, {"source_status": "warning"},
            {"success": False}, {"blocked": True}, {"source_statuses": {"cnki": {"status": "error"}}},
            {"source_fetched": None, "records": [], "source_total_hits": 2},
            {"source_fetched": None, "source_total_hits": 0},
            {"records": [{"source": "期刊"}]},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                merge([("外部", dict(external, **changed))])

    def test_external_batch_query_is_sanitized(self):
        external = {"status": "external_unverified", "source_tool": "HumLit",
                    "source_status": "exported_json", "records": [self.row],
                    "query": "https://example.org/study?token=private"}
        result = merge([("外部", external)])
        self.assertEqual(result["batch_info"]["外部"]["query"], "https://example.org/study")
        self.assertEqual(result["items"][0]["records"][0]["row"]["query"], "https://example.org/study")

    def test_readback_and_coverage(self):
        first = merge([("a", self.page)])
        self.assertFalse(first["coverage"][self.query]["all_pages"])
        self.assertEqual(first["items"][0]["records"][0]["row"]["query"], self.query)
        self.assertNotIn("query", self.row)
        last = dict(self.page, page=2, first_title="丙", last_title="丙", records=[dict(self.row, title="丙")])
        result = merge([("a", self.page), ("b", last), ("c", [self.row, self.row, dict(self.row, title="丁")])])
        coverage = result["coverage"][self.query]
        self.assertTrue(coverage["all_pages"])
        self.assertEqual(coverage["observed"], [1, 2])
        self.assertEqual(result["new_groups"], {"a": 2, "b": 1, "c": 1})
        self.assertEqual(result["exclusive_groups"], {"a": 1, "b": 1, "c": 1})
        self.assertEqual(result["groups"], 4)

    def test_reject_stale_readback(self):
        for changed in (dict(records=[self.row]), dict(page=3), dict(page_size=True),
                        dict(first_title="乙"), dict(last_title="甲"), dict(year_from=2026),
                        dict(year_to=2023), dict(expected_source="旧刊"), dict(query=""),
                        dict(expected_query="主题 田野"),
                        dict(records=[dict(self.row, query="旧检索"), self.page["records"][1]])):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                merge([("错", dict(self.page, **changed))])
        for changed in ({}, {"total": 4}, {"page_size": 3, "total": 2}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                merge([("a", self.page), ("b", dict(self.page, **changed))])

    def test_zero_does_not_override_pages(self):
        zero = dict(query=self.query, verified=True, total=0, records=[])
        for a, b in ((zero, self.page), (self.page, zero)):
            with self.assertRaisesRegex(ValueError, "零命中"):
                merge([("a", a), ("b", b)])
        with self.assertRaises(ValueError):
            merge([("旧条件", dict(zero, expected_query="另一检索"))])

    def test_repeated_result_table_with_changed_page_number(self):
        page = dict(self.page, total=4)
        with self.assertRaisesRegex(ValueError, "整页题录重复"):
            merge([("a", page), ("b", dict(page, page=2))])
        changed = dict(page, query="主题 田野")
        self.assertEqual(merge([("a", page), ("b", changed)])["groups"], 2)
