#!/usr/bin/env python3
"""Build the deterministic catalog-collation case for exercise 2297.

The script binds every SVG original to its SHA-256 and builds the simulated
hash chain.  Run it from the worktree root with:

    python3 scripts/build_catalog_case.py
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalog2297.core import canonical_json, file_sha256, sha256_text  # noqa: E402

ORIGINALS = ROOT / "examples" / "catalog-originals"
OUTPUT = ROOT / "examples" / "catalog-case.json"
GENESIS = "0" * 64


def svg_sha(filename: str) -> str:
    path = ORIGINALS / filename
    ET.parse(path)  # Fail the build if an original is not well-formed XML/SVG.
    return file_sha256(path)


def chain_record(seq: int, kind: str, subject_id: str, payload: dict, prev_hash: str) -> dict:
    record = {
        "seq": seq,
        "kind": kind,
        "subject_id": subject_id,
        "payload": payload,
        "prev_hash": prev_hash,
    }
    record["hash"] = sha256_text(canonical_json({
        "seq": seq,
        "kind": kind,
        "subject_id": subject_id,
        "payload": payload,
        "prev_hash": prev_hash,
    }))
    return record


def build_chain(image_hashes: dict[str, str]) -> list[dict]:
    raw_events: list[tuple[str, str, dict]] = [
        (
            "society_layer_registration",
            "REG-A-OUTER-LAYER",
            {
                "society_id": "SOC-A",
                "layer_id": "L-A-OUTER",
                "region_id": "R-A-OUTER",
                "image_id": "IMG-A-OUTLINE",
                "proposed_public": True,
                "layer_summary": {"name": "甲社陶器外圈", "shape": "circle", "feature": "reliable_outer_contour"},
            },
        ),
        (
            "regional_revision",
            "REV-A-INNER-R2",
            {
                "society_id": "SOC-A",
                "layer_id": "L-A-INNER",
                "region_id": "R-A-INNER",
                "image_id": "IMG-JOINT-INNER",
                "revision_id": "REV-A-INNER-R2",
                "change": "团云内纹 -> 回字内纹",
                "status": "approved_on_chain_awaiting_actual_original",
                "rework_scope": "inner_pattern_block_only",
            },
        ),
        (
            "society_layer_registration",
            "REG-B-COMPARE-LAYER",
            {
                "society_id": "SOC-B",
                "layer_id": "L-B-COMPARE",
                "region_id": "R-B-COMPARE",
                "image_id": "IMG-B-COMPARISON",
                "proposed_public": True,
                "layer_summary": {"name": "乙社对照件", "shape": "grid_and_circle", "feature": "comparison_witness"},
            },
        ),
        (
            "regional_revision",
            "REV-B-GRID-R1",
            {
                "society_id": "SOC-B",
                "layer_id": "L-B-COMPARE",
                "region_id": "R-B-GRID",
                "revision_id": "REV-B-GRID-R1",
                "change": "对照格线校订",
                "status": "registered",
            },
        ),
        (
            "image_receipt",
            "IMG-A-INSCRIPTION",
            {"image_id": "IMG-A-INSCRIPTION", "original_sha256": image_hashes["IMG-A-INSCRIPTION"], "received_at": "2026-12-01T10:00:00+08:00"},
        ),
        (
            "image_receipt",
            "IMG-B-COMPARISON",
            {"image_id": "IMG-B-COMPARISON", "original_sha256": image_hashes["IMG-B-COMPARISON"], "received_at": "2026-12-06T18:10:00+08:00"},
        ),
        (
            "image_receipt",
            "IMG-A-OUTLINE",
            {"image_id": "IMG-A-OUTLINE", "original_sha256": image_hashes["IMG-A-OUTLINE"], "received_at": "2026-12-06T19:30:00+08:00"},
        ),
        (
            "image_receipt",
            "IMG-A-LOCAL-ALIAS",
            {"image_id": "IMG-A-LOCAL-ALIAS", "original_sha256": image_hashes["IMG-A-LOCAL-ALIAS"], "received_at": "2026-12-06T20:00:00+08:00", "note": "same SVG format local alias; not a complete original"},
        ),
        (
            "catalog_publication",
            "PUB-A-INSCRIPTION-PRIOR",
            {
                "publication_id": "PUB-A-INSCRIPTION-PRIOR",
                "citation_no": "CITE-A-INSCRIPTION-2026-114",
                "volume_id": "VOL-INDEP-A-01",
                "published_at": "2026-12-02T10:00:00+08:00",
                "scope": "independent_inscription_only",
            },
        ),
        (
            "late_image_receipt_registered",
            "IMG-JOINT-INNER",
            {
                "image_id": "IMG-JOINT-INNER",
                "original_sha256": image_hashes["IMG-JOINT-INNER"],
                "planned_received_at": "2026-12-07T20:15:00+08:00",
                "note": "The jointly collatable inner pattern is not actually received by the scholar's morning deadline.",
            },
        ),
    ]

    chain: list[dict] = []
    previous = GENESIS
    for seq, (kind, subject_id, payload) in enumerate(raw_events):
        record = chain_record(seq, kind, subject_id, payload, previous)
        chain.append(record)
        previous = record["hash"]
    return chain


def build_case() -> dict:
    files = {
        "IMG-A-INSCRIPTION": "a-independent-inscription.svg",
        "IMG-A-OUTLINE": "a-outer-contour.svg",
        "IMG-B-COMPARISON": "b-comparison.svg",
        "IMG-A-LOCAL-ALIAS": "a-local-alias-same-format.svg",
        "IMG-JOINT-INNER": "joint-inner-pattern.svg",
    }
    hashes = {image_id: svg_sha(filename) for image_id, filename in files.items()}

    images = [
        {
            "image_id": "IMG-A-INSCRIPTION",
            "name": "甲社独立款识原图",
            "society_id": "SOC-A",
            "region_id": "R-A-INSCRIPTION",
            "kind": "independent_inscription",
            "original_path": f"catalog-originals/{files['IMG-A-INSCRIPTION']}",
            "original_sha256": hashes["IMG-A-INSCRIPTION"],
            "received_at": "2026-12-01T10:00:00+08:00",
            "witness_scope": "independent_inscription_only",
            "independently_identifiable": True,
            "complete_whole_image": False,
        },
        {
            "image_id": "IMG-B-COMPARISON",
            "name": "乙社对照件实图",
            "society_id": "SOC-B",
            "region_id": "R-B-COMPARE",
            "kind": "comparison_original",
            "original_path": f"catalog-originals/{files['IMG-B-COMPARISON']}",
            "original_sha256": hashes["IMG-B-COMPARISON"],
            "received_at": "2026-12-06T18:10:00+08:00",
            "witness_scope": "soc_b_comparison_layers",
            "independently_identifiable": True,
            "complete_whole_image": True,
        },
        {
            "image_id": "IMG-A-OUTLINE",
            "name": "甲社可靠外圈实图",
            "society_id": "SOC-A",
            "region_id": "R-A-OUTER",
            "kind": "outer_contour_original",
            "original_path": f"catalog-originals/{files['IMG-A-OUTLINE']}",
            "original_sha256": hashes["IMG-A-OUTLINE"],
            "received_at": "2026-12-06T19:30:00+08:00",
            "witness_scope": "outer_contour_only",
            "independently_identifiable": True,
            "complete_whole_image": False,
        },
        {
            "image_id": "IMG-A-LOCAL-ALIAS",
            "name": "同名格式局部别名复制品",
            "society_id": "SOC-A",
            "region_id": "R-A-INNER-LOCAL",
            "kind": "same_format_local_alias",
            "original_path": f"catalog-originals/{files['IMG-A-LOCAL-ALIAS']}",
            "original_sha256": hashes["IMG-A-LOCAL-ALIAS"],
            "received_at": "2026-12-06T20:00:00+08:00",
            "witness_scope": "local_pattern_fragment_only",
            "independently_identifiable": False,
            "complete_whole_image": False,
            "format": "image/svg+xml",
            "same_format_as": "IMG-A-OUTLINE",
            "format_identity_only": True,
        },
        {
            "image_id": "IMG-JOINT-INNER",
            "name": "两社真正可合校的内纹实图",
            "society_id": "SOC-A",
            "region_id": "R-A-INNER",
            "kind": "joint_collation_inner_pattern",
            "original_path": f"catalog-originals/{files['IMG-JOINT-INNER']}",
            "original_sha256": hashes["IMG-JOINT-INNER"],
            "received_at": "2026-12-07T20:15:00+08:00",
            "witness_scope": "inner_pattern_for_joint_collation",
            "independently_identifiable": True,
            "complete_whole_image": False,
            "late_required_for_common": True,
        },
    ]

    case = {
        "schema_version": "2297.1",
        "case_id": "CAT-COLLATION-2297",
        "title": "两地方志社陶器拓片联合校勘、公开编目与引用时效案",
        "source_exercise": "Vertical pilot 2297",
        "timeline": {
            "scenario_now": "2026-12-06T21:00:00+08:00",
            "scholar_requested_at": "2026-12-07T08:40:00+08:00",
            "scholar_deadline": "2026-12-07T09:00:00+08:00",
            "morning_check": "2026-12-07T08:45:00+08:00",
            "access_change_at": "2026-12-07T10:00:00+08:00",
            "inner_received_at": "2026-12-07T20:15:00+08:00",
            "joint_published_at": "2026-12-07T21:00:00+08:00",
            "comparison_registered_at": "2026-12-07T21:05:00+08:00",
            "supplement_linked_at": "2026-12-07T21:10:00+08:00",
        },
        "catalog_authority": {
            "library_id": "PUB-CATALOG-2297",
            "name": "公开馆统一编目部",
            "holds_exclusive_fields": ["exhibition_signature_char_count", "access_level", "common_entry_number"],
            "exhibition_signature_text": "两社陶器拓片联合校勘展",
            "exhibition_signature_char_count": len("两社陶器拓片联合校勘展"),
            "access_levels": ["public", "research_reading", "closed"],
            "default_access_level": "public",
        },
        "comparison_library": {
            "library_id": "CMP-LIB-2297",
            "name": "对照馆",
            "acceptance_rule": "Only whole images in the single joint volume carrying the same-volume two-society common witness number are registered as one joint collation work.",
        },
        "volume": {
            "volume_id": "VOL-2297-JOINT-01",
            "label": "联合书目给本批出版保留的唯一可用卷号",
            "usable": True,
            "common_entry_number": "COMMON-2297-JOINT-01",
            "morning_status": "reserved_not_published",
            "future_status": "published_after_complete_receipt",
        },
        "societies": [
            {"society_id": "SOC-A", "name": "甲地方志社", "customer": "甲"},
            {"society_id": "SOC-B", "name": "乙地方志社", "customer": "乙"},
        ],
        "chain": build_chain(hashes),
        "images": images,
        "common_witnesses": [
            {"witness_id": "WIT-A-OUTER", "society_id": "SOC-A", "image_id": "IMG-A-OUTLINE", "region_id": "R-A-OUTER"},
            {"witness_id": "WIT-B-COMPARE", "society_id": "SOC-B", "image_id": "IMG-B-COMPARISON", "region_id": "R-B-COMPARE"},
            {"witness_id": "WIT-A-INNER", "society_id": "SOC-A", "image_id": "IMG-JOINT-INNER", "region_id": "R-A-INNER"},
        ],
        "replicas": [
            {
                "replica_id": "REP-A-OUTLINE-CONTOUR",
                "source_image_id": "IMG-A-OUTLINE",
                "name": "甲外圈可独立鉴定轮廓复制品",
                "format": "image/svg+xml",
                "independently_identifiable": True,
                "format_similarity_only": False,
                "local_only": False,
                "complete_whole_claim": False,
                "identity_basis": "source SHA-256 receipt plus independently recognizable outer contour",
            },
            {
                "replica_id": "REP-A-LOCAL-ALIAS",
                "source_image_id": "IMG-A-LOCAL-ALIAS",
                "name": "同格式局部别名副本",
                "format": "image/svg+xml",
                "independently_identifiable": False,
                "format_similarity_only": True,
                "local_only": True,
                "complete_whole_claim": True,
                "identity_basis": "same SVG container/name pattern only; local region evidence",
            },
        ],
        "prior_publications": [
            {
                "publication_id": "PUB-A-INSCRIPTION-PRIOR",
                "entry_id": "ENTRY-A-INSCRIPTION-PRIOR",
                "title": "甲社独立款识（此前已刊）",
                "citation_no": "CITE-A-INSCRIPTION-2026-114",
                "published_at": "2026-12-02T10:00:00+08:00",
                "first_reader_id": "READER-PRIOR-001",
                "first_reader_issued_at": "2026-12-03T09:00:00+08:00",
                "volume_id": "VOL-INDEP-A-01",
                "common_entry_number": None,
                "entry_kind": "published_independent_inscription",
                "society_ids": ["SOC-A"],
                "whole_image": False,
                "access_level": "public",
                "evidence_image_ids": ["IMG-A-INSCRIPTION"],
                "citable_scope": [
                    "甲社独立款识文字与署名",
                    "可作为已刊独立款识引用",
                    "不证明外圈以外的整图，也不是两社共同校勘编号",
                ],
            }
        ],
        "candidate_entries": [
            {
                "entry_id": "ENTRY-A-OUTLINE",
                "publication_id": "PUB-A-OUTLINE-2297",
                "title": "甲社陶器外圈（可独立鉴定轮廓的正式普通条目）",
                "entry_kind": "ordinary_independent",
                "claim": "formal_scoped_outer_contour",
                "selected_replica_id": "REP-A-OUTLINE-CONTOUR",
                "required_image_ids": ["IMG-A-OUTLINE"],
                "society_ids": ["SOC-A"],
                "volume_id": None,
                "common_entry_number": None,
                "citation_no": "CITE-2297-A-OUTLINE-001",
                "access_level": "public",
                "publish_at": "2026-12-06T21:10:00+08:00",
                "citable_scope": [
                    "甲社可靠外圈的外轮廓形状、尺度关系和可独立鉴定特征",
                    "该条目的实收证据为 2026-12-06 19:30 实收且 SHA-256 绑定的外圈原图",
                    "不含明晚才实收的合校内纹；不得据此声称两社完整共同校勘",
                ],
            },
            {
                "entry_id": "ENTRY-B-COMPARISON",
                "publication_id": "PUB-B-COMPARISON-2297",
                "title": "乙社对照件普通编目条目",
                "entry_kind": "ordinary_independent",
                "claim": "complete_whole_receipt",
                "required_image_ids": ["IMG-B-COMPARISON"],
                "society_ids": ["SOC-B"],
                "volume_id": None,
                "common_entry_number": None,
                "citation_no": "CITE-2297-B-COMPARE-001",
                "access_level": "public",
                "publish_at": "2026-12-06T21:15:00+08:00",
                "citable_scope": [
                    "乙社已到对照件自身的格线、圆纹和对照层范围",
                    "可作为乙侧对照证据；不能替代甲侧未到内纹",
                ],
            },
            {
                "entry_id": "ENTRY-A-LOCAL-ALIAS-COMPLETE",
                "title": "同格式局部别名声称完整实收（应阻断）",
                "entry_kind": "ordinary_claim_complete",
                "claim": "complete_whole_receipt",
                "selected_replica_id": "REP-A-LOCAL-ALIAS",
                "required_image_ids": ["IMG-A-LOCAL-ALIAS"],
                "society_ids": ["SOC-A"],
                "access_level": "public",
                "citable_scope": ["错误地声称完整陶片实收；预期不可刊发"],
            },
            {
                "entry_id": "ENTRY-A-LOCAL-WITNESS",
                "publication_id": "PUB-A-LOCAL-PARTIAL-2297",
                "title": "甲社局部纹样见证（显式局部条目）",
                "entry_kind": "partial_local_witness",
                "claim": "partial_local_witness",
                "selected_replica_id": "REP-A-LOCAL-ALIAS",
                "required_image_ids": ["IMG-A-LOCAL-ALIAS"],
                "society_ids": ["SOC-A"],
                "access_level": "research_reading",
                "citation_no": "CITE-2297-A-LOCAL-PARTIAL-001",
                "publish_at": "2026-12-06T21:20:00+08:00",
                "citable_scope": [
                    "仅可引用该别名文件所示局部纹样区域",
                    "明确标注为局部见证，不是完整原图或整图实收",
                ],
            },
            {
                "entry_id": "ENTRY-JOINT-COMMON",
                "publication_id": "PUB-JOINT-COMMON-2297",
                "title": "甲乙两社陶器拓片联合校勘整图",
                "entry_kind": "joint_common_collation",
                "claim": "joint_common_whole",
                "required_image_ids": ["IMG-A-OUTLINE", "IMG-B-COMPARISON", "IMG-JOINT-INNER"],
                "society_ids": ["SOC-A", "SOC-B"],
                "common_witness_refs": ["WIT-A-OUTER", "WIT-B-COMPARE", "WIT-A-INNER"],
                "whole_image_required": True,
                "volume_id": "VOL-2297-JOINT-01",
                "common_entry_number": "COMMON-2297-JOINT-01",
                "citation_no": "CITE-2297-JOINT-001",
                "access_level": "public",
                "publish_at": "2026-12-07T21:00:00+08:00",
                "citable_scope": [
                    "同一唯一卷号 VOL-2297-JOINT-01 内、共同编号 COMMON-2297-JOINT-01 下的完整整图",
                    "甲外圈、乙对照件与明晚实收内纹的两社合校范围",
                    "对照馆可据此登记一件共同校勘作品",
                ],
            },
        ],
    }
    return case


def main() -> int:
    case = build_case()
    OUTPUT.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT}")
    print(f"chain entries: {len(case['chain'])}")
    print("image sha256:")
    for image_id, digest in ((i["image_id"], i["original_sha256"]) for i in case["images"]):
        print(f"  {image_id}: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
