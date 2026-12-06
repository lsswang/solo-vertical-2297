from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalog2297.cli import main as cli_main  # noqa: E402
from catalog2297.core import (  # noqa: E402
    CASE_BASE_DIR,
    change_access_level,
    evaluate_entry,
    file_sha256,
    issue_reader_citation,
    load_case,
    publish_entry,
    query_citation,
    register_comparison_work,
    run_scenario,
    verify_chain,
    write_report_outputs,
)


class CatalogCollation2297Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.case = load_case(ROOT / "examples" / "catalog-case.json")
        cls.morning = cls.case["timeline"]["morning_check"]
        cls.inner_at = cls.case["timeline"]["inner_received_at"]
        cls.report = run_scenario(cls.case)

    def test_chain_and_all_bound_originals_verify(self) -> None:
        chain = verify_chain(self.case)
        self.assertTrue(chain["ok"], json.dumps(chain["errors"], ensure_ascii=False, indent=2))
        self.assertEqual(chain["checked_records"], 10)

        for image in self.case["images"]:
            path = CASE_BASE_DIR / image["original_path"]
            self.assertTrue(path.exists(), image["original_path"])
            self.assertEqual(file_sha256(path), image["original_sha256"], image["image_id"])

    def test_outer_contour_is_a_scoped_formal_entry_by_morning(self) -> None:
        result = evaluate_entry(self.case, "ENTRY-A-OUTLINE", self.morning)
        self.assertEqual(result["status"], "ready", json.dumps(result["checks"], ensure_ascii=False, indent=2))
        codes = {check["code"] for check in result["checks"]}
        self.assertIn("ORIGINAL_RECEIPT_VERIFIED", codes)
        self.assertIn("OUTER_CONTOUR_ENTRY_SCOPE_VALID", codes)
        self.assertIn("citable_scope", result)
        self.assertFalse(any("内纹" in scope and "不含" not in scope for scope in result["citable_scope"]))

    def test_same_format_local_alias_is_not_complete_receipt(self) -> None:
        blocked = evaluate_entry(self.case, "ENTRY-A-LOCAL-ALIAS-COMPLETE", self.morning)
        self.assertEqual(blocked["status"], "blocked")
        codes = {check["code"] for check in blocked["checks"] if check["severity"] == "error"}
        self.assertIn("LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT", codes)
        self.assertIn("EVIDENCE_SCOPE_DOES_NOT_SUPPORT_COMPLETE_WHOLE", codes)

        partial = evaluate_entry(self.case, "ENTRY-A-LOCAL-WITNESS", self.morning)
        self.assertEqual(partial["status"], "ready")
        self.assertTrue(any(check["code"] == "PARTIAL_WITNESS_SCOPE_RECORDED" for check in partial["checks"]))
        self.assertIn("局部见证", "".join(partial["citable_scope"]))

    def test_common_joint_entry_blocked_morning_and_ready_after_inner_receipt(self) -> None:
        morning = evaluate_entry(self.case, "ENTRY-JOINT-COMMON", self.morning)
        self.assertEqual(morning["status"], "blocked")
        self.assertIn(
            "JOINT_INNER_PATTERN_NOT_RECEIVED",
            {check["code"] for check in morning["checks"] if check["severity"] == "error"},
        )
        self.assertIn("IMG-JOINT-INNER", morning["missing_evidence"])

        after_inner = evaluate_entry(self.case, "ENTRY-JOINT-COMMON", self.inner_at)
        self.assertEqual(after_inner["status"], "ready", json.dumps(after_inner["checks"], ensure_ascii=False, indent=2))
        self.assertNotIn("IMG-JOINT-INNER", after_inner["missing_evidence"])

    def test_morning_scholar_has_citation_but_comparison_has_no_joint_work(self) -> None:
        report = self.report
        self.assertTrue(report["baseline_layers"]["ok"])
        self.assertTrue(report["scholar_morning_citation"]["can_cite_formally"])
        self.assertEqual(
            report["scholar_morning_citation"]["primary_citation"],
            "CITE-2297-A-OUTLINE-001",
        )
        independent = report["choice_evaluation"]["independent_path"]["comparison_results"][
            "a_outer_contour_entry"
        ]
        prior = report["choice_evaluation"]["independent_path"]["comparison_results"][
            "prior_independent_inscription"
        ]
        self.assertFalse(independent["registered"])
        self.assertFalse(prior["registered"])
        self.assertEqual(
            independent["reasons"][0]["code"],
            "NOT_JOINT_COMMON_WHOLE_ENTRY",
        )
        self.assertEqual(report["future_joint_publication"]["comparison_joint_work_count"], 1)
        registration = report["future_joint_publication"]["comparison_registration"]["registration"]
        self.assertEqual(registration["common_entry_number"], "COMMON-2297-JOINT-01")
        self.assertEqual(registration["volume_id"], "VOL-2297-JOINT-01")

    def test_access_change_does_not_rewrite_issued_citation(self) -> None:
        state = {"publications": [], "citation_receipts": [], "supplement_links": [],
                 "comparison_registrations": [], "events": []}
        published = publish_entry(
            self.case, "ENTRY-A-OUTLINE",
            self.case["candidate_entries"][0]["publish_at"], state,
        )
        receipt = issue_reader_citation(
            state, "CITE-2297-A-OUTLINE-001", "SCHOLAR-TEST",
            self.case["timeline"]["scholar_requested_at"],
        )
        self.assertEqual(receipt["access_level_at_issue"], "public")

        change_access_level(
            self.case, state, "CITE-2297-A-OUTLINE-001", "research_reading",
            self.case["timeline"]["access_change_at"], "test permission change",
        )
        query = query_citation(state, "CITE-2297-A-OUTLINE-001")
        self.assertEqual(query["access"]["access_level"], "research_reading")
        self.assertEqual(receipt["access_level_at_issue"], "public")
        self.assertEqual(receipt["citation_no"], "CITE-2297-A-OUTLINE-001")
        self.assertEqual(query["citable_scope"], published["evaluation"]["citable_scope"])
        self.assertEqual(len(state["citation_receipts"]), 1)

    def test_old_independent_citation_cannot_retrofit_common_number(self) -> None:
        checks = self.report["post_morning_permission_and_evidence"]
        retrofit = checks["retrofit_common_number_attempt"]
        self.assertFalse(retrofit["allowed"])
        self.assertEqual(retrofit["code"], "SUPPLEMENT_CANNOT_REENTER_COMMON_NUMBER")
        immutable = self.report["immutability_and_volume_checks"]
        self.assertTrue(immutable["prior_inscription_volume_unchanged"])
        self.assertTrue(immutable["prior_inscription_common_number_remains_null"])
        self.assertTrue(immutable["all_common_publications_use_same_volume"])
        self.assertEqual(immutable["comparison_registrations"][0]["work_id"], "CMP-WORK-2297-COMMON-01")

    def test_report_artifacts_are_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_report_outputs(self.report, tmp)
            self.assertTrue(paths["report"].exists())
            self.assertTrue(paths["markdown"].exists())
            data = json.loads(paths["report"].read_text(encoding="utf-8"))
            self.assertEqual(data["case_id"], "CAT-COLLATION-2297")
            markdown = paths["markdown"].read_text(encoding="utf-8")
            self.assertIn("CITE-2297-A-OUTLINE-001", markdown)
            self.assertIn("CMP-WORK-2297-COMMON-01", markdown)
            publications = list((Path(tmp) / "publications").glob("PUB-*.json"))
            self.assertEqual(len(publications), 5)

    def test_cli_verify_and_decide(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli_main(["verify", "--case", str(ROOT / "examples" / "catalog-case.json")]), 0)
        self.assertIn('"ok": true', output.getvalue())

        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli_main(["decide", "--case", str(ROOT / "examples" / "catalog-case.json")]), 0)
        summary = json.loads(output.getvalue())
        self.assertTrue(summary["scholar_can_cite_morning"])
        self.assertFalse(summary["comparison_joint_now"])
        self.assertEqual(summary["future_comparison_joint_work_count"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
