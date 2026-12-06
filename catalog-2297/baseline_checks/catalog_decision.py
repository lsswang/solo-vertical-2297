"""Short decision check for exercise 2297.

It mirrors baseline_checks/layers.py: one late/missing original blocks only the
entry that needs the complete joint evidence; the independently identifiable
outer-contour ordinary entry is really published and citable by the next
morning, while the common joint work is only registered after the inner image
is actually received the following night.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalog2297.core import run_scenario  # noqa: E402


def main() -> int:
    report = run_scenario()

    morning = report["choice_evaluation"]["independent_path"]
    reserve = report["choice_evaluation"]["reserve_common_number_path"]
    alias = report["replica_decision"]["rejected_as_complete_receipt"]
    future = report["future_joint_publication"]
    immutable = report["immutability_and_volume_checks"]

    assert report["chain_verification"]["ok"], report["chain_verification"]["errors"]
    assert report["baseline_layers"]["ok"], report["baseline_layers"]["stderr"]
    assert report["scholar_morning_citation"]["can_cite_formally"] is True
    assert report["scholar_morning_citation"]["primary_citation"] == "CITE-2297-A-OUTLINE-001"
    assert morning["comparison_library_registers_joint_work_now"] is False
    assert reserve["scholar_can_cite_a_formal_common_joint_citation_by_morning"] is False
    assert "LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT" in alias["blocking_codes"]
    assert future["inner_evaluation_at_receipt"]["status"] == "ready"
    assert future["comparison_registration"]["registered"] is True
    assert future["comparison_joint_work_count"] == 1
    assert immutable["outline_citation_number_unchanged"] is True
    assert immutable["prior_inscription_common_number_remains_null"] is True
    assert immutable["all_common_publications_use_same_volume"] is True

    print("2297 decision OK:")
    print("  morning scholar citation:", report["scholar_morning_citation"]["primary_citation"])
    print("  morning comparison joint registration:", False)
    print("  local alias complete claim blocked:", alias["blocking_codes"])
    print("  next-night common volume/work:", immutable["sole_joint_volume_id"],
          future["comparison_registration"]["registration"]["work_id"])
    print("  old independent citation not rewritten:",
          report["post_morning_permission_and_evidence"]["retrofit_common_number_attempt"]["code"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
