import json
from pathlib import Path
import unittest

from scripts.merge import merge
from scripts.records import parse_external_json


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "evals" / "capability-contract.json"


class CapabilityContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

    def test_contract_has_unique_ids_and_known_maturity(self):
        contract = self.contract
        self.assertEqual(contract.get("schema_version"), 1)
        levels = contract.get("maturity_levels")
        capabilities = contract.get("capabilities")
        self.assertIsInstance(levels, dict)
        self.assertIsInstance(capabilities, list)
        self.assertTrue(capabilities)
        ids = [capability.get("id") for capability in capabilities]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(isinstance(value, str) and value for value in ids))
        for capability in capabilities:
            self.assertIn(capability.get("maturity"), levels)

    def test_capability_claims_have_testable_inputs_and_failure_modes(self):
        required_lists = ("entrypoints", "inputs", "outputs", "failure_modes", "smoke_tests")
        for capability in self.contract["capabilities"]:
            with self.subTest(capability=capability["id"]):
                for key in required_lists:
                    self.assertIsInstance(capability.get(key), list)
                    self.assertTrue(capability[key], key)
                for relative in capability["entrypoints"] + capability["smoke_tests"]:
                    self.assertTrue((ROOT / relative).is_file(), relative)
                if capability["maturity"] == "stable_offline":
                    self.assertEqual(capability.get("behavioral_evidence"), "fixture_tested")
                elif capability["maturity"] == "conditional_desktop":
                    self.assertIs(capability.get("manual_canary_required"), True)
                    self.assertEqual(capability.get("behavioral_evidence"),
                                     "manual_desktop_canary_required")

    def test_upstream_json_import_cannot_claim_verified_page_coverage(self):
        capability = next(item for item in self.contract["capabilities"]
                          if item["id"] == "upstream_json_import")
        self.assertIn("external_unverified", " ".join(capability["outputs"]))
        claim = capability["maximum_claim"].casefold()
        self.assertIn("unverified", claim)
        self.assertIn("operator readback", claim)

        query = "主题 田野调查"
        row = {"title": "操作者核验页的论文", "authors": ["作者"], "year": 2025}
        verified_page = {
            "status": "completed", "verified": True, "query": query,
            "page": 1, "page_size": 1, "total": 2, "records": [row],
            "first_title": row["title"], "last_title": row["title"],
        }
        cnki = {"query": {"q": query}, "total_hits": 2, "fetched": 1,
                "results": [{"title": "另一页的候选"}]}
        empty = {"status": "warning", "code": "NO_RESULTS", "count": 0, "results": [],
                 "query": query, "source_statuses": {"cnki": {"status": "empty", "count": 0}}}
        report = merge([
            ("浏览器", verified_page),
            ("外部命中", parse_external_json(json.dumps(cnki), "cnki-search")),
            ("外部无结果", parse_external_json(json.dumps(empty), "humlit")),
        ])
        self.assertEqual(report["coverage"][query]["observed"], [1])
        self.assertIs(report["coverage"][query]["all_pages"], False)
        self.assertEqual(report["batch_info"]["外部命中"]["status"], "external_unverified")
        self.assertEqual(report["batch_info"]["外部无结果"]["status"], "external_unverified")
        self.assertEqual(report["batch_info"]["外部无结果"]["source_code"], "NO_RESULTS")
        self.assertEqual(report["input"]["外部无结果"], 0)


if __name__ == "__main__":
    unittest.main()
