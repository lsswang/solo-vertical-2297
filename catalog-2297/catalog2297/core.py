from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASE_PATH = ROOT / "examples" / "catalog-case.json"
CASE_BASE_DIR = DEFAULT_CASE_PATH.parent
GENESIS_HASH = "0" * 64
CST = timezone(timedelta(hours=8))


class CatalogRuleError(Exception):
    """A catalog rule was violated."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class PublicationBlocked(CatalogRuleError):
    def __init__(self, evaluation: dict[str, Any]):
        errors = [c for c in evaluation["checks"] if c["severity"] == "error"]
        super().__init__(
            "PUBLICATION_BLOCKED",
            f"Entry {evaluation['entry_id']} is not publishable",
            {"evaluation": evaluation, "errors": errors},
        )
        self.evaluation = evaluation


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_time(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        moment = value
    else:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=CST)
    return moment.astimezone(CST)


def load_case(path: str | Path | None = None) -> dict[str, Any]:
    case_path = Path(path) if path is not None else DEFAULT_CASE_PATH
    return json.loads(case_path.read_text(encoding="utf-8"))


def verify_chain(case: dict[str, Any]) -> dict[str, Any]:
    """Verify the simulated append-only registration chain."""
    errors: list[dict[str, str]] = []
    previous = GENESIS_HASH

    for index, record in enumerate(case.get("chain", [])):
        if record.get("seq") != index:
            errors.append({"code": "CHAIN_SEQ_GAP", "message": f"chain seq {record.get('seq')} != {index}"})

        if record.get("prev_hash") != previous:
            errors.append({
                "code": "CHAIN_PREV_HASH_MISMATCH",
                "message": f"seq {index} does not link to previous chain hash",
            })

        payload = {
            "seq": record.get("seq"),
            "kind": record.get("kind"),
            "subject_id": record.get("subject_id"),
            "payload": record.get("payload"),
            "prev_hash": record.get("prev_hash"),
        }
        expected_hash = sha256_text(canonical_json(payload))
        if record.get("hash") != expected_hash:
            errors.append({
                "code": "CHAIN_HASH_MISMATCH",
                "message": f"seq {index} ({record.get('subject_id')}) has an invalid hash",
            })

        previous = record.get("hash", expected_hash)

    return {
        "ok": not errors,
        "checked_records": len(case.get("chain", [])),
        "errors": errors,
        "last_hash": previous,
    }


def _check(checks: list[dict[str, Any]], code: str, severity: str, message: str, **extra: Any) -> None:
    check = {"code": code, "severity": severity, "message": message}
    check.update(extra)
    checks.append(check)


def _image_map(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {image["image_id"]: image for image in case.get("images", [])}


def _entry_map(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["entry_id"]: entry for entry in case.get("candidate_entries", [])}


def find_publication(state: dict[str, Any], key: str) -> dict[str, Any]:
    for publication in state.get("publications", []):
        if publication["publication_id"] == key or publication["citation_no"] == key:
            return publication
    raise CatalogRuleError("PUBLICATION_NOT_FOUND", f"No published catalog record for {key!r}")


def available_images(case: dict[str, Any], as_of: str | datetime) -> dict[str, dict[str, Any]]:
    moment = parse_time(as_of)
    result: dict[str, dict[str, Any]] = {}
    for image in case.get("images", []):
        if parse_time(image["received_at"]) <= moment:
            result[image["image_id"]] = image
    return result


def _evidence_snapshot(image: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    snapshot = {
        key: image.get(key)
        for key in (
            "image_id", "name", "society_id", "region_id", "kind",
            "original_path", "original_sha256", "received_at", "witness_scope",
            "independently_identifiable", "complete_whole_image",
        )
        if key in image
    }
    path = base_dir / image["original_path"]
    if path.exists():
        snapshot["verified_file_sha256"] = file_sha256(path)
        snapshot["file_verified"] = snapshot.get("original_sha256") in (None, snapshot["verified_file_sha256"])
    else:
        snapshot["file_verified"] = False
    return snapshot


def evaluate_entry(
    case: dict[str, Any],
    entry_id: str,
    as_of: str | datetime,
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Evaluate one catalog request at a specific point in the timeline."""
    base = Path(base_dir) if base_dir is not None else CASE_BASE_DIR
    entry = _entry_map(case).get(entry_id)
    if entry is None:
        raise CatalogRuleError("ENTRY_NOT_REGISTERED", f"Unknown catalog entry {entry_id!r}")

    moment = parse_time(as_of)
    images = _image_map(case)
    available = available_images(case, moment)
    checks: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    missing: list[str] = []

    for image_id in entry.get("required_image_ids", []):
        image = images.get(image_id)
        if image is None:
            _check(checks, "EVIDENCE_IMAGE_NOT_REGISTERED", "error",
                   f"Required image {image_id} is not registered on the chain/package")
            missing.append(image_id)
            continue

        if image_id not in available:
            code = "JOINT_INNER_PATTERN_NOT_RECEIVED" if image_id == "IMG-JOINT-INNER" else "REQUIRED_ORIGINAL_NOT_RECEIVED"
            _check(
                checks, code, "error",
                f"{image['name']} is not actually received by {moment.isoformat()}; "
                "a chain summary or expected file is not receipt evidence.",
                image_id=image_id, received_at=image["received_at"],
            )
            missing.append(image_id)
            continue

        snapshot = _evidence_snapshot(image, base)
        if not (base / image["original_path"]).exists():
            _check(checks, "ORIGINAL_FILE_MISSING", "error",
                   f"Received record points to missing original file {image['original_path']}",
                   image_id=image_id)
        elif image.get("original_sha256") and snapshot["verified_file_sha256"] != image["original_sha256"]:
            _check(checks, "ORIGINAL_SHA256_MISMATCH", "error",
                   f"Original file hash does not match the receipt binding for {image_id}",
                   image_id=image_id)
        else:
            _check(checks, "ORIGINAL_RECEIPT_VERIFIED", "ok",
                   f"{image['name']} was received and its original fingerprint verifies",
                   image_id=image_id)
        evidence.append(snapshot)

    claim = entry.get("claim", entry.get("entry_kind", ""))
    replica = entry.get("replica")
    if replica is None and entry.get("selected_replica_id"):
        replica = next((r for r in case.get("replicas", []) if r["replica_id"] == entry["selected_replica_id"]), None)

    if replica is not None:
        if (
            replica.get("complete_whole_claim")
            and (replica.get("format_similarity_only") or replica.get("local_only"))
            and claim == "complete_whole_receipt"
        ):
            _check(
                checks,
                "LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT",
                "error",
                "Same SVG format, similar name, or matching file container does not prove "
                "that a complete original rubbing was actually received; the alias remains local testimony.",
                replica_id=replica.get("replica_id"),
            )
        elif replica.get("format_similarity_only") or replica.get("local_only"):
            _check(checks, "LOCAL_ALIAS_SCOPE_EXPLICITLY_PARTIAL", "warning",
                   "Same-format local alias may be retained only as a clearly scoped local witness")
        if replica.get("independently_identifiable") and not replica.get("complete_whole_claim"):
            _check(checks, "INDEPENDENT_CONTOUR_IDENTIFIABLE", "ok",
                   "The reproduction preserves an independently identifiable outer contour and is scoped accordingly",
                   replica_id=replica.get("replica_id"))

    if claim == "complete_whole_receipt":
        unsupported = [
            image_id for image_id in entry.get("required_image_ids", [])
            if not images.get(image_id, {}).get("complete_whole_image", False)
        ]
        if unsupported:
            _check(checks, "EVIDENCE_SCOPE_DOES_NOT_SUPPORT_COMPLETE_WHOLE", "error",
                   f"Evidence scope is incomplete for a complete-whole claim: {unsupported}",
                   unsupported_image_ids=unsupported)
    elif claim == "formal_scoped_outer_contour":
        has_contour = any(
            image.get("independently_identifiable") and "outer_contour" in image.get("witness_scope", "")
            for image in evidence
        )
        if has_contour:
            _check(checks, "OUTER_CONTOUR_ENTRY_SCOPE_VALID", "ok",
                   "Outer contour can support a formal entry whose citation scope is limited to that contour")
        else:
            _check(checks, "OUTER_CONTOUR_EVIDENCE_MISSING", "error",
                   "No received independently identifiable outer contour supports this entry")
    elif claim == "partial_local_witness":
        _check(checks, "PARTIAL_WITNESS_SCOPE_RECORDED", "warning",
               "The item may be cataloged only as a clearly marked local/partial witness, not as a complete receipt")

    authority = case.get("catalog_authority", {})
    access_level = entry.get("access_level", authority.get("default_access_level", "public"))
    if access_level not in authority.get("access_levels", []):
        _check(checks, "ACCESS_LEVEL_UNKNOWN", "error", f"Unknown access level {access_level!r}")

    if entry.get("entry_kind") == "joint_common_collation" or entry.get("joint_common"):
        volume = case.get("volume", {})
        if not volume.get("usable"):
            _check(checks, "JOINT_VOLUME_NOT_USABLE", "error", "The joint bibliography has no usable volume number")
        if entry.get("volume_id") != volume.get("volume_id"):
            _check(checks, "JOINT_VOLUME_NUMBER_MISMATCH", "error",
                   f"Entry volume {entry.get('volume_id')} != sole usable volume {volume.get('volume_id')}")
        if entry.get("common_entry_number") != volume.get("common_entry_number"):
            _check(checks, "COMMON_ENTRY_NUMBER_MISMATCH", "error",
                   "The joint entry must carry the catalog library's two-society common entry number")

        witnesses = {w["witness_id"]: w for w in case.get("common_witnesses", [])}
        for witness_id in entry.get("common_witness_refs", []):
            witness = witnesses.get(witness_id)
            if witness is None:
                _check(checks, "COMMON_WITNESS_NOT_REGISTERED", "error",
                       f"Common witness {witness_id} is not registered", witness_id=witness_id)
                continue
            image = images.get(witness["image_id"])
            if image is None or witness["image_id"] not in available:
                _check(checks, "COMMON_WITNESS_NOT_RECEIVED", "error",
                       f"Common witness {witness_id} depends on {witness['image_id']}, not received by {moment.isoformat()}",
                       witness_id=witness_id, image_id=witness["image_id"])
            else:
                _check(checks, "COMMON_WITNESS_RECEIVED", "ok",
                       f"Common witness {witness_id} is supported by received image {witness['image_id']}",
                       witness_id=witness_id)

    status = "blocked" if any(check["severity"] == "error" for check in checks) else "ready"
    return {
        "case_id": case.get("case_id"),
        "entry_id": entry_id,
        "title": entry.get("title"),
        "as_of": moment.isoformat(),
        "status": status,
        "claim": claim,
        "checks": checks,
        "available_evidence": evidence,
        "missing_evidence": missing,
        "citable_scope": entry.get("citable_scope", []),
        "entry_kind": entry.get("entry_kind"),
    }


def _new_state() -> dict[str, Any]:
    return {
        "publications": [],
        "citation_receipts": [],
        "supplement_links": [],
        "comparison_registrations": [],
        "events": [],
    }


def _seed_prior_publications(case: dict[str, Any], state: dict[str, Any]) -> None:
    images = _image_map(case)
    for prior in case.get("prior_publications", []):
        evidence = []
        for image_id in prior.get("evidence_image_ids", []):
            image = images[image_id]
            evidence.append({
                "image_id": image_id,
                "name": image["name"],
                "society_id": image.get("society_id"),
                "original_sha256": image.get("original_sha256"),
                "received_at": image.get("received_at"),
                "witness_scope": image.get("witness_scope"),
                "file_verified": True,
            })
        record = {
            "publication_id": prior["publication_id"],
            "entry_id": prior.get("entry_id"),
            "title": prior["title"],
            "citation_no": prior["citation_no"],
            "published_at": parse_time(prior["published_at"]).isoformat(),
            "volume_id": prior.get("volume_id"),
            "common_entry_number": prior.get("common_entry_number"),
            "entry_kind": prior.get("entry_kind", "published_independent"),
            "society_ids": prior.get("society_ids", []),
            "whole_image": prior.get("whole_image", False),
            "evidence_snapshot": evidence,
            "citable_scope": copy.deepcopy(prior.get("citable_scope", [])),
            "published_access_level": prior.get("access_level", "public"),
            "current_access_level": prior.get("access_level", "public"),
            "exhibition_signature_char_count": case.get("catalog_authority", {}).get(
                "exhibition_signature_char_count"
            ),
            "catalog_authority_id": case.get("catalog_authority", {}).get("library_id"),
            "record_version": 1,
            "immutable": True,
            "revision_events": [],
            "supplement_link_ids": [],
        }
        state["publications"].append(record)
        first_issued_at = prior.get("first_reader_issued_at", prior["published_at"])
        state["citation_receipts"].append({
            "receipt_id": f"RCP-{prior['citation_no']}-FIRST",
            "citation_no": prior["citation_no"],
            "publication_id": prior["publication_id"],
            "reader_id": prior.get("first_reader_id", "READER-PRIOR"),
            "requested_at": parse_time(first_issued_at).isoformat(),
            "citable_scope": copy.deepcopy(record["citable_scope"]),
            "access_level_at_issue": record["published_access_level"],
            "publication_record_version": 1,
            "immutable": True,
        })


def publish_entry(
    case: dict[str, Any],
    entry_id: str,
    published_at: str | datetime,
    state: dict[str, Any],
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    evaluation = evaluate_entry(case, entry_id, published_at, base_dir=base_dir)
    if evaluation["status"] != "ready":
        raise PublicationBlocked(evaluation)

    entry = _entry_map(case)[entry_id]
    citation_no = entry.get("citation_no") or f"CITE-{entry_id}"
    publication_id = entry.get("publication_id") or f"PUB-{entry_id}"

    if any(p["publication_id"] == publication_id for p in state["publications"]):
        raise CatalogRuleError("PUBLICATION_ALREADY_EXISTS", f"{publication_id} is already published")
    if any(p["citation_no"] == citation_no for p in state["publications"]):
        raise CatalogRuleError("CITATION_NUMBER_DUPLICATE", f"Citation number {citation_no} was already used")

    authority = case.get("catalog_authority", {})
    access_level = entry.get("access_level", authority.get("default_access_level", "public"))
    record = {
        "publication_id": publication_id,
        "entry_id": entry_id,
        "title": entry["title"],
        "citation_no": citation_no,
        "published_at": parse_time(published_at).isoformat(),
        "volume_id": entry.get("volume_id"),
        "common_entry_number": entry.get("common_entry_number"),
        "entry_kind": entry.get("entry_kind", "ordinary_independent"),
        "society_ids": entry.get("society_ids", []),
        "whole_image": bool(entry.get("whole_image_required", False)),
        "selected_replica_id": entry.get("selected_replica_id"),
        "evidence_snapshot": evaluation["available_evidence"],
        "citable_scope": copy.deepcopy(entry.get("citable_scope", [])),
        "published_access_level": access_level,
        "current_access_level": access_level,
        "exhibition_signature_char_count": authority.get("exhibition_signature_char_count"),
        "catalog_authority_id": authority.get("library_id"),
        "record_version": 1,
        "immutable": True,
        "revision_events": [],
        "supplement_link_ids": [],
        "chain_anchor_hash": verify_chain(case)["last_hash"],
    }
    state["publications"].append(record)
    event = {
        "event_id": f"EVT-PUBLISH-{publication_id}",
        "type": "CATALOG_ENTRY_PUBLISHED",
        "at": record["published_at"],
        "publication_id": publication_id,
        "citation_no": citation_no,
    }
    state["events"].append(event)
    return {"publication": record, "evaluation": evaluation, "event": event}


def issue_reader_citation(
    state: dict[str, Any],
    citation_key: str,
    reader_id: str,
    requested_at: str | datetime,
) -> dict[str, Any]:
    publication = find_publication(state, citation_key)
    receipt = {
        "receipt_id": f"RCP-{publication['citation_no']}-{reader_id}",
        "citation_no": publication["citation_no"],
        "publication_id": publication["publication_id"],
        "reader_id": reader_id,
        "requested_at": parse_time(requested_at).isoformat(),
        "citable_scope": copy.deepcopy(publication["citable_scope"]),
        "access_level_at_issue": publication["current_access_level"],
        "publication_record_version": publication["record_version"],
        "immutable": True,
    }
    state["citation_receipts"].append(receipt)
    return receipt


def access_projection(publication: dict[str, Any]) -> dict[str, Any]:
    level = publication.get("current_access_level", publication.get("published_access_level"))
    if level == "public":
        retrieval = {
            "bibliographic_record": "retrievable",
            "citable_scope": "retrievable",
            "evidence_identity": "retrievable",
            "original_or_replica_image": "retrievable",
        }
    elif level == "research_reading":
        retrieval = {
            "bibliographic_record": "retrievable",
            "citable_scope": "retrievable",
            "evidence_identity": "retrievable",
            "original_or_replica_image": "reading_room_only",
        }
    else:
        retrieval = {
            "bibliographic_record": "retrievable",
            "citable_scope": "citation_range_only",
            "evidence_identity": "not_publicly_retrievable",
            "original_or_replica_image": "restricted",
        }
    return {"access_level": level, "retrievable_parts": retrieval}


def query_citation(state: dict[str, Any], citation_key: str) -> dict[str, Any]:
    publication = find_publication(state, citation_key)
    receipts = [
        receipt for receipt in state["citation_receipts"]
        if receipt["citation_no"] == publication["citation_no"]
    ]
    return {
        "citation_no": publication["citation_no"],
        "publication_id": publication["publication_id"],
        "title": publication["title"],
        "published_at": publication["published_at"],
        "volume_id": publication.get("volume_id"),
        "common_entry_number": publication.get("common_entry_number"),
        "citable_scope": copy.deepcopy(publication["citable_scope"]),
        "access": access_projection(publication),
        "reader_receipts": copy.deepcopy(receipts),
        "revision_events": copy.deepcopy(publication["revision_events"]),
        "current_evidence_updates": copy.deepcopy(publication.get("current_evidence_updates", [])),
        "supplement_link_ids": publication.get("supplement_link_ids", []),
    }


def change_access_level(
    case: dict[str, Any],
    state: dict[str, Any],
    citation_key: str,
    new_level: str,
    changed_at: str | datetime,
    reason: str,
) -> dict[str, Any]:
    publication = find_publication(state, citation_key)
    allowed = case.get("catalog_authority", {}).get("access_levels", [])
    if new_level not in allowed:
        raise CatalogRuleError("ACCESS_LEVEL_UNKNOWN", f"{new_level!r} is not an authorized access level")
    old_level = publication["current_access_level"]
    event = {
        "event_id": f"EVT-ACCESS-{len(state['events']) + 1:03d}",
        "type": "ACCESS_LEVEL_CHANGED",
        "at": parse_time(changed_at).isoformat(),
        "publication_id": publication["publication_id"],
        "citation_no": publication["citation_no"],
        "old_access_level": old_level,
        "new_access_level": new_level,
        "reason": reason,
    }
    publication["revision_events"].append(event)
    publication["current_access_level"] = new_level
    state["events"].append(event)
    return event


def add_evidence_update(
    state: dict[str, Any],
    citation_key: str,
    update: dict[str, Any],
    updated_at: str | datetime,
) -> dict[str, Any]:
    """Append a later evidence update without rewriting the original receipt snapshot."""
    publication = find_publication(state, citation_key)
    event = {
        "event_id": f"EVT-EVID-{len(state['events']) + 1:03d}",
        "type": "EVIDENCE_RECEIPT_UPDATED",
        "at": parse_time(updated_at).isoformat(),
        "publication_id": publication["publication_id"],
        "citation_no": publication["citation_no"],
        "update": copy.deepcopy(update),
    }
    publication["revision_events"].append(event)
    publication.setdefault("current_evidence_updates", []).append(copy.deepcopy(update))
    state["events"].append(event)
    return event


def add_supplement_link(
    state: dict[str, Any],
    source_key: str,
    target_key: str,
    linked_at: str | datetime,
    provenance: str,
    relation: str = "later_published_supplement_provenance",
) -> dict[str, Any]:
    source = find_publication(state, source_key)
    target = find_publication(state, target_key)
    link = {
        "link_id": f"LINK-{len(state['supplement_links']) + 1:03d}",
        "relation": relation,
        "source_publication_id": source["publication_id"],
        "source_citation_no": source["citation_no"],
        "source_volume_id": source.get("volume_id"),
        "source_common_entry_number": source.get("common_entry_number"),
        "target_publication_id": target["publication_id"],
        "target_citation_no": target["citation_no"],
        "target_volume_id": target.get("volume_id"),
        "target_common_entry_number": target.get("common_entry_number"),
        "linked_at": parse_time(linked_at).isoformat(),
        "provenance": provenance,
        "effect": "provenance_and_supplement_link_only; no citation or common-number rewrite",
    }
    state["supplement_links"].append(link)
    source["supplement_link_ids"].append(link["link_id"])
    target["supplement_link_ids"].append(link["link_id"])
    state["events"].append({"event_id": f"EVT-LINK-{link['link_id']}", "type": "SUPPLEMENT_LINK_PUBLISHED", **link})
    return link


def try_retrofit_common_number(state: dict[str, Any], source_key: str) -> dict[str, Any]:
    """The forbidden operation: moving a later independent supplement into the common number."""
    publication = find_publication(state, source_key)
    if publication.get("common_entry_number"):
        return {
            "allowed": True,
            "citation_no": publication["citation_no"],
            "common_entry_number": publication["common_entry_number"],
        }
    return {
        "allowed": False,
        "code": "SUPPLEMENT_CANNOT_REENTER_COMMON_NUMBER",
        "message": "An already published independent inscription/citation stays in its own volume; "
                   "a later supplement is a new provenance link or publication and cannot be rewritten "
                   "into the two-society common number.",
        "citation_no": publication["citation_no"],
        "volume_id": publication.get("volume_id"),
        "common_entry_number": None,
    }


def register_comparison_work(
    case: dict[str, Any],
    state: dict[str, Any],
    publication_key: str,
    registered_at: str | datetime,
) -> dict[str, Any]:
    publication = find_publication(state, publication_key)
    volume = case.get("volume", {})
    reasons: list[dict[str, str]] = []

    if publication.get("entry_kind") != "joint_common_collation":
        reasons.append({
            "code": "NOT_JOINT_COMMON_WHOLE_ENTRY",
            "message": "Comparison library accepts only a whole-image two-society joint collation entry",
        })
    if not publication.get("whole_image"):
        reasons.append({"code": "WHOLE_IMAGE_NOT_DECLARED", "message": "The record is not a whole-image entry"})
    if publication.get("volume_id") != volume.get("volume_id"):
        reasons.append({
            "code": "VOLUME_NUMBER_NOT_THE_SOLE_JOINT_VOLUME",
            "message": f"Expected {volume.get('volume_id')}, got {publication.get('volume_id')}",
        })
    if publication.get("common_entry_number") != volume.get("common_entry_number"):
        reasons.append({
            "code": "COMMON_WITNESS_NUMBER_MISSING",
            "message": "The record lacks the same-volume two-society common entry number",
        })

    evidence_ids = {item.get("image_id") for item in publication.get("evidence_snapshot", [])}
    witness_images = {w["image_id"] for w in case.get("common_witnesses", [])}
    missing_witnesses = sorted(witness_images - evidence_ids)
    if missing_witnesses:
        reasons.append({
            "code": "COMMON_WHOLE_WITNESS_EVIDENCE_INCOMPLETE",
            "message": f"Whole joint evidence missing from publication snapshot: {missing_witnesses}",
        })

    if reasons:
        return {
            "registered": False,
            "library_id": case.get("comparison_library", {}).get("library_id"),
            "publication_id": publication["publication_id"],
            "citation_no": publication["citation_no"],
            "registered_at": parse_time(registered_at).isoformat(),
            "reasons": reasons,
            "registered_as_joint_collation_work": False,
        }

    existing = next(
        (r for r in state["comparison_registrations"]
         if r["common_entry_number"] == volume["common_entry_number"]),
        None,
    )
    if existing is not None:
        return {"registered": True, "already_registered": True, "registration": existing}

    registration = {
        "registration_id": "CMP-REG-2297-COMMON-01",
        "work_id": "CMP-WORK-2297-COMMON-01",
        "library_id": case.get("comparison_library", {}).get("library_id"),
        "status": "registered_as_exactly_one_joint_collation_work",
        "registered_at": parse_time(registered_at).isoformat(),
        "publication_id": publication["publication_id"],
        "citation_no": publication["citation_no"],
        "volume_id": volume["volume_id"],
        "common_entry_number": volume["common_entry_number"],
        "society_ids": publication.get("society_ids", ["SOC-A", "SOC-B"]),
        "evidence_image_ids": sorted(evidence_ids),
        "comparison_scope": "同一卷内、同一共同条目编号下的整图两社共同校勘",
    }
    state["comparison_registrations"].append(registration)
    state["events"].append({
        "event_id": "EVT-CMP-REG-COMMON-01",
        "type": "COMPARISON_JOINT_WORK_REGISTERED",
        "at": registration["registered_at"],
        "registration_id": registration["registration_id"],
    })
    return {"registered": True, "registered_as_joint_collation_work": True, "registration": registration}


def run_baseline_layers_check() -> dict[str, Any]:
    script = ROOT / "baseline_checks" / "layers.py"
    try:
        proc = subprocess.run(
            [sys.executable, str(script)],
            check=False, capture_output=True, text=True, timeout=30,
        )
        return {
            "script": str(script),
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "ok": proc.returncode == 0,
        }
    except Exception as exc:  # pragma: no cover - environment guard
        return {"script": str(script), "ok": False, "error": repr(exc)}


def run_scenario(case: dict[str, Any] | None = None) -> dict[str, Any]:
    case = case or load_case()
    chain_report = verify_chain(case)
    baseline = run_baseline_layers_check()
    state = _new_state()
    _seed_prior_publications(case, state)

    timeline = case["timeline"]
    morning = parse_time(timeline["morning_check"])
    scholar_requested_at = timeline["scholar_requested_at"]
    access_changed_at = timeline["access_change_at"]
    inner_received_at = timeline["inner_received_at"]
    joint_published_at = timeline["joint_published_at"]
    comparison_registered_at = timeline["comparison_registered_at"]
    supplement_linked_at = timeline["supplement_linked_at"]

    morning_entry_ids = [
        "ENTRY-A-OUTLINE",
        "ENTRY-B-COMPARISON",
        "ENTRY-A-LOCAL-ALIAS-COMPLETE",
        "ENTRY-A-LOCAL-WITNESS",
        "ENTRY-JOINT-COMMON",
    ]
    morning_evaluations = {
        entry_id: evaluate_entry(case, entry_id, morning)
        for entry_id in morning_entry_ids
    }

    outline_publish = publish_entry(
        case, "ENTRY-A-OUTLINE",
        _entry_map(case)["ENTRY-A-OUTLINE"]["publish_at"], state,
    )
    b_publish = publish_entry(
        case, "ENTRY-B-COMPARISON",
        _entry_map(case)["ENTRY-B-COMPARISON"]["publish_at"], state,
    )
    local_partial_publish = publish_entry(
        case, "ENTRY-A-LOCAL-WITNESS",
        _entry_map(case)["ENTRY-A-LOCAL-WITNESS"]["publish_at"], state,
    )
    scholar_outline_receipt = issue_reader_citation(
        state, "CITE-2297-A-OUTLINE-001", "SCHOLAR-2297-MORNING", scholar_requested_at,
    )
    scholar_inscription_receipt = issue_reader_citation(
        state, "CITE-A-INSCRIPTION-2026-114", "SCHOLAR-2297-MORNING", scholar_requested_at,
    )
    morning_outline_query = query_citation(state, "CITE-2297-A-OUTLINE-001")
    morning_inscription_query = query_citation(state, "CITE-A-INSCRIPTION-2026-114")

    morning_comparison = {
        "prior_independent_inscription": register_comparison_work(
            case, state, "CITE-A-INSCRIPTION-2026-114", morning
        ),
        "a_outer_contour_entry": register_comparison_work(
            case, state, "CITE-2297-A-OUTLINE-001", morning
        ),
    }

    access_event = change_access_level(
        case, state, "CITE-2297-A-OUTLINE-001", "research_reading", access_changed_at,
        "编目馆调整同一公开页查阅级别；只改变当前可检索/调阅部分，不改已发引文号。",
    )
    after_access_query = query_citation(state, "CITE-2297-A-OUTLINE-001")

    inner_evaluation = evaluate_entry(case, "ENTRY-JOINT-COMMON", inner_received_at)
    joint_publish = publish_entry(case, "ENTRY-JOINT-COMMON", joint_published_at, state)
    joint_comparison = register_comparison_work(
        case, state, "CITE-2297-JOINT-001", comparison_registered_at
    )

    link_inscription_to_joint = add_supplement_link(
        state, "CITE-A-INSCRIPTION-2026-114", "CITE-2297-JOINT-001", supplement_linked_at,
        "模拟链补链：独立款识出处关联到明晚实收内纹后发布的整图共同条目；仅保存出处。",
    )
    link_outline_to_joint = add_supplement_link(
        state, "CITE-2297-A-OUTLINE-001", "CITE-2297-JOINT-001", supplement_linked_at,
        "外圈正式条目与后续整图共同条目建立补链；原外圈引文号和范围不变。",
    )
    local_evidence_update = add_evidence_update(
        state,
        "CITE-2297-A-LOCAL-PARTIAL-001",
        {
            "kind": "later_full_inner_evidence_linked",
            "related_image_id": "IMG-JOINT-INNER",
            "effect": "局部别名仍只代表局部见证；后续实图进入共同整图，不把旧别名改写为完整实收。",
        },
        supplement_linked_at,
    )
    link_local_to_joint = add_supplement_link(
        state, "CITE-2297-A-LOCAL-PARTIAL-001", "CITE-2297-JOINT-001", supplement_linked_at,
        "显式局部见证条目补链到明晚完整内纹所在的共同整图；局部范围标注保留。",
    )
    retrofit_attempt = try_retrofit_common_number(state, "CITE-A-INSCRIPTION-2026-114")

    final_outline_query = query_citation(state, "CITE-2297-A-OUTLINE-001")
    final_inscription_query = query_citation(state, "CITE-A-INSCRIPTION-2026-114")
    final_local_query = query_citation(state, "CITE-2297-A-LOCAL-PARTIAL-001")

    common_publications = [
        p for p in state["publications"] if p.get("common_entry_number") == case["volume"]["common_entry_number"]
    ]
    comparison_works = state["comparison_registrations"]

    report = {
        "case_id": case["case_id"],
        "title": case["title"],
        "generated_for": "联合校勘缺图后的公开目录决策与可执行核验",
        "timeline": timeline,
        "chain_verification": chain_report,
        "baseline_layers": baseline,
        "morning_decision_point": morning.isoformat(),
        "replica_decision": {
            "enters_public_catalog": {
                "replica_id": "REP-A-OUTLINE-CONTOUR",
                "entry_id": "ENTRY-A-OUTLINE",
                "citation_no": "CITE-2297-A-OUTLINE-001",
                "reason": "甲社可靠外圈原图已按时间实收，SHA-256 与模拟链可验；外轮廓可独立鉴定，因此可形成范围受限的正式普通条目。",
                "published_at": outline_publish["publication"]["published_at"],
                "status_at_morning": morning_evaluations["ENTRY-A-OUTLINE"]["status"],
            },
            "rejected_as_complete_receipt": {
                "replica_id": "REP-A-LOCAL-ALIAS",
                "entry_id": "ENTRY-A-LOCAL-ALIAS-COMPLETE",
                "blocking_codes": [
                    c["code"] for c in morning_evaluations["ENTRY-A-LOCAL-ALIAS-COMPLETE"]["checks"]
                    if c["severity"] == "error"
                ],
                "reason": "同是 SVG 格式、名称相近或只含局部纹样，不能被认成完整原图实收。",
            },
            "allowed_only_as_partial_witness": {
                "entry_id": "ENTRY-A-LOCAL-WITNESS",
                "publication_id": local_partial_publish["publication"]["publication_id"],
                "citation_no": local_partial_publish["publication"]["citation_no"],
                "status": morning_evaluations["ENTRY-A-LOCAL-WITNESS"]["status"],
                "scope": morning_evaluations["ENTRY-A-LOCAL-WITNESS"]["citable_scope"],
            },
            "localized_failure": {
                "missing_or_late_image": "IMG-JOINT-INNER",
                "blocked_entry": "ENTRY-JOINT-COMMON",
                "ordinary_entries_still_ready": [
                    eid for eid in ("ENTRY-A-OUTLINE", "ENTRY-B-COMPARISON")
                    if morning_evaluations[eid]["status"] == "ready"
                ],
            },
        },
        "scholar_morning_citation": {
            "deadline": timeline["scholar_deadline"],
            "can_cite_formally": True,
            "citation_numbers": [
                scholar_outline_receipt["citation_no"],
                scholar_inscription_receipt["citation_no"],
            ],
            "primary_citation": scholar_outline_receipt["citation_no"],
            "primary_receipt": scholar_outline_receipt,
            "catalog_query": morning_outline_query,
            "prior_inscription_query": morning_inscription_query,
            "citable_scope": morning_outline_query["citable_scope"],
            "note": "学者明早可凭已真实刊发的甲外圈普通条目取得正式引文；若选早已刊独立款识，也可引用其原引文号，但范围仅限款识/独立见证。",
        },
        "choice_evaluation": {
            "chosen_now": "PUBLISH_SCOPED_INDEPENDENT_ENTRY_AND_RESERVE_COMMON_NUMBER",
            "independent_path": {
                "action": "今晚刊发甲可靠外圈的范围受限普通条目；同时保留早已刊独立款识的原引文号。",
                "scholar_can_cite_by_morning": True,
                "citation_no": "CITE-2297-A-OUTLINE-001",
                "comparison_library_registers_joint_work_now": False,
                "comparison_results": morning_comparison,
            },
            "reserve_common_number_path": {
                "action": "不发布普通外圈引文，也不提前使用 COMMON-2297-JOINT-01，等待明晚内纹实收后整图合刊。",
                "scholar_can_cite_a_formal_common_joint_citation_by_morning": False,
                "morning_joint_evaluation": morning_evaluations["ENTRY-JOINT-COMMON"],
                "common_number_status_at_morning": "reserved_not_published",
                "comparison_library_registers_joint_work_at_morning": False,
                "future_outcome": "tomorrow_night_after_inner_receipt_publishes_one_common_whole_entry",
            },
            "recommended_synthesis": "立即走独立/外圈引文以满足明早引用；把两社共同编号和唯一联合卷号保留到明晚内纹实收后的整图合刊。两个号段分离，互不回写。",
        },
        "post_morning_permission_and_evidence": {
            "access_event": access_event,
            "scholar_receipt_after_access_change": scholar_outline_receipt,
            "catalog_query_after_access_change": after_access_query,
            "original_citation_rewritten": False,
            "local_partial_evidence_update": local_evidence_update,
            "final_local_partial_query": final_local_query,
            "supplement_links": [
                link_inscription_to_joint,
                link_outline_to_joint,
                link_local_to_joint,
            ],
            "retrofit_common_number_attempt": retrofit_attempt,
        },
        "future_joint_publication": {
            "inner_received_at": timeline["inner_received_at"],
            "inner_evaluation_at_receipt": inner_evaluation,
            "publication": joint_publish["publication"],
            "comparison_registration": joint_comparison,
            "common_publication_count": len(common_publications),
            "comparison_joint_work_count": len(comparison_works),
        },
        "immutability_and_volume_checks": {
            "scholar_receipt_access_at_issue": scholar_outline_receipt["access_level_at_issue"],
            "outline_current_access_after_change": final_outline_query["access"]["access_level"],
            "outline_citation_number_unchanged": final_outline_query["citation_no"] == "CITE-2297-A-OUTLINE-001",
            "outline_scope_unchanged": final_outline_query["citable_scope"] == morning_outline_query["citable_scope"],
            "prior_inscription_volume_unchanged": final_inscription_query["volume_id"] == "VOL-INDEP-A-01",
            "prior_inscription_common_number_remains_null": final_inscription_query["common_entry_number"] is None,
            "sole_joint_volume_id": case["volume"]["volume_id"],
            "all_common_publications_use_same_volume": all(
                p["volume_id"] == case["volume"]["volume_id"] for p in common_publications
            ),
            "comparison_registrations": comparison_works,
        },
        "state": state,
        "decision": {
            "answer_title": "少图时进入公开目录的是已实收且可独立鉴定的甲外圈复制品/正式外圈条目；同格式局部别名只能作局部见证，不能冒充完整实收。",
            "scholar_morning": "能：使用 CITE-2297-A-OUTLINE-001（或原独立款识 CITE-A-INSCRIPTION-2026-114），引用范围不得扩展到未到内纹和共同整图。",
            "comparison_morning": "不能：对照馆不会把现有外圈/独立款识登记成一件两社共同校勘作品。",
            "final_resolution": "明晚内纹实收并验链后，COMMON-2297-JOINT-01 / VOL-2297-JOINT-01 才发布为唯一共同整图条目；对照馆据此登记恰好一件共同校勘作品。后续补链只证明出处，不把旧独立款识换回共同编号。",
        },
    }
    return report


def render_markdown(report: dict[str, Any]) -> str:
    d = report["decision"]
    lines = [
        f"# {report['title']} — 2297 核验报告",
        "",
        f"- 链校验：{'通过' if report['chain_verification']['ok'] else '失败'}（{report['chain_verification']['checked_records']} 段）",
        f"- 基线 `layers.py`：returncode={report['baseline_layers']['returncode']}；{report['baseline_layers']['stdout']}",
        "",
        "## 结论",
        "",
        f"1. **哪件复制品可入公开目录**：{d['answer_title']}",
        f"2. **学者明早能否引用**：{d['scholar_morning']}",
        f"3. **对照馆明早是否登记共同校勘作品**：{d['comparison_morning']}",
        f"4. **完整合刊后的结果**：{d['final_resolution']}",
        "",
        "## 时间线与闸门",
        "",
        "| 时点 | 对象 | 结果 | 关键代码 |",
        "| --- | --- | --- | --- |",
    ]
    key_rows = [
        ("2026-12-06 晚", "甲可靠外圈 ENTRY-A-OUTLINE", "ready → 已刊发", "OUTER_CONTOUR_ENTRY_SCOPE_VALID"),
        ("2026-12-06 晚", "乙对照件 ENTRY-B-COMPARISON", "ready → 已刊发", "ORIGINAL_RECEIPT_VERIFIED"),
        ("2026-12-07 08:45", "同格式局部别名声称整图", "blocked", "LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT"),
        ("2026-12-07 08:45", "局部别名显式局部见证", "ready（warning）", "PARTIAL_WITNESS_SCOPE_RECORDED"),
        ("2026-12-07 08:45", "两社共同整图 ENTRY-JOINT-COMMON", "blocked", "JOINT_INNER_PATTERN_NOT_RECEIVED"),
        ("2026-12-07 10:00", "同一外圈页查阅级别变更", "current projection changed", "ACCESS_LEVEL_CHANGED"),
        ("2026-12-07 20:15", "合校内纹实收", "joint evaluation ready", "COMMON_WITNESS_RECEIVED"),
        ("2026-12-07 21:00", "共同整图刊发", "published", "CATALOG_ENTRY_PUBLISHED"),
        ("2026-12-07 21:05", "对照馆登记", "one joint work", "COMPARISON_JOINT_WORK_REGISTERED"),
    ]
    for when, obj, result, code in key_rows:
        lines.append(f"| {when} | {obj} | {result} | `{code}` |")
    lines.extend([
        "",
        "## 不可回写与唯一卷号",
        "",
        f"- 学者明早取得的外圈引文号：`{report['scholar_morning_citation']['primary_citation']}`；",
        f"  其签发时查阅级别为 `{report['immutability_and_volume_checks']['scholar_receipt_access_at_issue']}`，",
        f"  变更后当前级别为 `{report['immutability_and_volume_checks']['outline_current_access_after_change']}`，引文号和范围未变。",
        f"- 旧独立款识 `CITE-A-INSCRIPTION-2026-114` 仍在 `VOL-INDEP-A-01`，共同编号保持空值；补链尝试结果：`{report['post_morning_permission_and_evidence']['retrofit_common_number_attempt']['code']}`。",
        f"- 唯一联合卷号：`{report['immutability_and_volume_checks']['sole_joint_volume_id']}`；共同出版物数：{report['future_joint_publication']['common_publication_count']}；对照馆共同作品数：{report['future_joint_publication']['comparison_joint_work_count']}（`{report['future_joint_publication']['comparison_registration']['registration']['work_id']}`）。",
        "",
    ])
    return "\n".join(lines) + "\n"


def write_report_outputs(report: dict[str, Any], output_dir: str | Path | None = None) -> dict[str, Path]:
    out_dir = Path(output_dir) if output_dir is not None else ROOT / "output" / "catalog2297"
    pub_dir = out_dir / "publications"
    cmp_dir = out_dir / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)
    pub_dir.mkdir(parents=True, exist_ok=True)
    cmp_dir.mkdir(parents=True, exist_ok=True)

    report_path = out_dir / "catalog-2297-decision.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    md_path = out_dir / "catalog-2297-report.md"
    md_path.write_text(render_markdown(report), encoding="utf-8")

    for publication in report["state"]["publications"]:
        path = pub_dir / f"{publication['publication_id']}.json"
        path.write_text(json.dumps(publication, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    comparison_path = cmp_dir / "comparison-registrations.json"
    comparison_path.write_text(
        json.dumps(report["state"]["comparison_registrations"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    links_path = out_dir / "supplement-links.json"
    links_path.write_text(
        json.dumps(report["state"]["supplement_links"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"report": report_path, "markdown": md_path, "comparison": comparison_path, "links": links_path}
