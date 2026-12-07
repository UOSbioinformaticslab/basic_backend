"""
Audit ICD-O topography coverage and regex validity in helpers/filter_rules.json.

Checks all 18 group-level (`0_0_0_X`) and 124 3-character `Cxx` (`0_0_0_X_Y`)
topography IDs from `key_label_dict.json` against `topography_rules` in
`helpers/filter_rules.json`, and compiles every `pattern` / `negative_pattern`.

Run directly:
    python basic/basic_backend/helpers/audit_topography_coverage.py
"""

import argparse
import json
import os
import re
import sys
from typing import Optional

_HELPERS_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RULES_PATH = os.path.join(_HELPERS_DIR, "filter_rules.json")
_FRONTEND_TAXONOMY_PATH = os.path.abspath(
    os.path.join(
        _HELPERS_DIR,
        "..",
        "..",
        "..",
        "CRUK_datahub_landing_page",
        "src",
        "utils",
        "key_label_dict.json",
    )
)
_BUNDLED_TAXONOMY_PATH = os.path.join(_HELPERS_DIR, "topography_taxonomy.json")
_BUNDLED_HISTOLOGY_TAXONOMY_PATH = os.path.join(_HELPERS_DIR, "histology_taxonomy.json")
_BUNDLED_DATA_TYPE_TAXONOMY_PATH = os.path.join(_HELPERS_DIR, "data_type_taxonomy.json")
DEFAULT_TAXONOMY_PATH = (
    _FRONTEND_TAXONOMY_PATH
    if os.path.isfile(_FRONTEND_TAXONOMY_PATH)
    else _BUNDLED_TAXONOMY_PATH
)
DEFAULT_HISTOLOGY_TAXONOMY_PATH = (
    _FRONTEND_TAXONOMY_PATH
    if os.path.isfile(_FRONTEND_TAXONOMY_PATH)
    else _BUNDLED_HISTOLOGY_TAXONOMY_PATH
)
DEFAULT_DATA_TYPE_TAXONOMY_PATH = (
    _FRONTEND_TAXONOMY_PATH
    if os.path.isfile(_FRONTEND_TAXONOMY_PATH)
    else _BUNDLED_DATA_TYPE_TAXONOMY_PATH
)

RULE_LIST_SECTIONS = (
    "topography_rules",
    "histology_rules",
    "data_type_rules",
    "parent_category_rules",
    "access_rules",
)


def _natural_id_key(filter_id: str) -> tuple[int, ...]:
    return tuple(int(part) for part in filter_id.split("_") if part.isdigit())


def _compile_all_regexes(rules_data: dict) -> list[dict]:
    """Compile all pattern and negative_pattern regexes; return list of error dicts."""
    errors: list[dict] = []
    for section in RULE_LIST_SECTIONS:
        for idx, rule in enumerate(rules_data.get(section, []) or []):
            if not isinstance(rule, dict):
                continue
            flags = 0 if rule.get("case_sensitive", False) else re.IGNORECASE
            for field in ("pattern", "negative_pattern"):
                expr = rule.get(field)
                if not expr:
                    continue
                try:
                    re.compile(expr, flags)
                except re.error as exc:
                    errors.append({
                        "section": section,
                        "index": idx,
                        "rule_name": rule.get("name", "<unnamed>"),
                        "field": field,
                        "error": str(exc),
                    })
    return errors


def build_topography_coverage(
    rules_path: Optional[str] = None,
    taxonomy_path: Optional[str] = None,
) -> dict:
    """
    Build a structured coverage report for all group (`0_0_0_X`) and 3-char `Cxx`
    (`0_0_0_X_Y`) ICD-O topographies against `filter_rules.json`.
    """
    resolved_rules = rules_path or DEFAULT_RULES_PATH
    resolved_taxonomy = taxonomy_path or DEFAULT_TAXONOMY_PATH

    with open(resolved_rules, "r", encoding="utf-8") as f:
        rules_data = json.load(f)
    with open(resolved_taxonomy, "r", encoding="utf-8") as f:
        taxonomy = json.load(f)

    regex_errors = _compile_all_regexes(rules_data)

    rules_by_id: dict[str, list[dict]] = {}
    for rule in rules_data.get("topography_rules", []) or []:
        if not isinstance(rule, dict):
            continue
        rule_summary = {
            "name": rule.get("name", ""),
            "pattern": rule.get("pattern", ""),
            "negative_pattern": rule.get("negative_pattern", ""),
            "case_sensitive": bool(rule.get("case_sensitive", False)),
            "matched_term": rule.get("matched_term", ""),
            "rationale": rule.get("rationale", ""),
        }
        for fid in rule.get("filter_ids", []) or []:
            rules_by_id.setdefault(str(fid), []).append(rule_summary)

    items: list[dict] = []
    for fid, label in taxonomy.items():
        if not fid.startswith("0_0_0_"):
            continue
        depth = fid.count("_")
        if depth not in (3, 4):
            continue
        level = "group" if depth == 3 else "code"
        matched_rules = rules_by_id.get(fid, [])
        items.append({
            "filter_id": fid,
            "label": label,
            "level": level,
            "covered": len(matched_rules) > 0,
            "rules": matched_rules,
        })

    items.sort(key=lambda item: _natural_id_key(item["filter_id"]))

    groups = [i for i in items if i["level"] == "group"]
    codes = [i for i in items if i["level"] == "code"]
    covered_groups = sum(1 for i in groups if i["covered"])
    covered_codes = sum(1 for i in codes if i["covered"])

    return {
        "summary": {
            "total": len(items),
            "covered": covered_groups + covered_codes,
            "missing": len(items) - (covered_groups + covered_codes),
            "total_groups": len(groups),
            "covered_groups": covered_groups,
            "total_codes": len(codes),
            "covered_codes": covered_codes,
            "regex_error_count": len(regex_errors),
        },
        "regex_errors": regex_errors,
        "items": items,
    }


def build_histology_coverage(
    rules_path: Optional[str] = None,
    taxonomy_path: Optional[str] = None,
) -> dict:
    """
    Build a structured coverage report for all 49 ICD-O histology morphology groups
    (`0_0_1_X`) against `histology_rules` in `filter_rules.json`.
    """
    resolved_rules = rules_path or DEFAULT_RULES_PATH
    resolved_taxonomy = taxonomy_path or DEFAULT_HISTOLOGY_TAXONOMY_PATH

    with open(resolved_rules, "r", encoding="utf-8") as f:
        rules_data = json.load(f)
    with open(resolved_taxonomy, "r", encoding="utf-8") as f:
        taxonomy = json.load(f)

    regex_errors = _compile_all_regexes(rules_data)

    rules_by_id: dict[str, list[dict]] = {}
    for rule in rules_data.get("histology_rules", []) or []:
        if not isinstance(rule, dict):
            continue
        rule_summary = {
            "name": rule.get("name", ""),
            "pattern": rule.get("pattern", ""),
            "negative_pattern": rule.get("negative_pattern", ""),
            "case_sensitive": bool(rule.get("case_sensitive", False)),
            "matched_term": rule.get("matched_term", ""),
            "rationale": rule.get("rationale", ""),
        }
        for fid in rule.get("filter_ids", []) or []:
            rules_by_id.setdefault(str(fid), []).append(rule_summary)

    items: list[dict] = []
    for fid, label in taxonomy.items():
        if not fid.startswith("0_0_1_") or fid.count("_") != 3:
            continue
        matched_rules = rules_by_id.get(fid, [])
        items.append({
            "filter_id": fid,
            "label": label,
            "level": "group",
            "covered": len(matched_rules) > 0,
            "rules": matched_rules,
        })

    items.sort(key=lambda item: _natural_id_key(item["filter_id"]))
    covered_count = sum(1 for i in items if i["covered"])

    return {
        "summary": {
            "total": len(items),
            "covered": covered_count,
            "missing": len(items) - covered_count,
            "total_groups": len(items),
            "covered_groups": covered_count,
            "total_codes": 0,
            "covered_codes": 0,
            "regex_error_count": len(regex_errors),
        },
        "regex_errors": regex_errors,
        "items": items,
    }


def build_data_type_coverage(
    rules_path: Optional[str] = None,
    taxonomy_path: Optional[str] = None,
) -> dict:
    """
    Build a structured coverage report for all 127 Data Type filters (`0_2_*`)
    against `data_type_rules` in `filter_rules.json`.
    """
    resolved_rules = rules_path or DEFAULT_RULES_PATH
    resolved_taxonomy = taxonomy_path or DEFAULT_DATA_TYPE_TAXONOMY_PATH

    with open(resolved_rules, "r", encoding="utf-8") as f:
        rules_data = json.load(f)
    with open(resolved_taxonomy, "r", encoding="utf-8") as f:
        taxonomy = json.load(f)

    regex_errors = _compile_all_regexes(rules_data)

    rules_by_id: dict[str, list[dict]] = {}
    for rule in rules_data.get("data_type_rules", []) or []:
        if not isinstance(rule, dict):
            continue
        rule_summary = {
            "name": rule.get("name", ""),
            "pattern": rule.get("pattern", ""),
            "negative_pattern": rule.get("negative_pattern", ""),
            "case_sensitive": bool(rule.get("case_sensitive", False)),
            "matched_term": rule.get("matched_term", ""),
            "rationale": rule.get("rationale", ""),
        }
        ids = []
        if rule.get("filter_id"):
            ids.append(str(rule["filter_id"]))
        for fid in rule.get("filter_ids", []) or []:
            ids.append(str(fid))
        for fid in dict.fromkeys(ids):
            rules_by_id.setdefault(fid, []).append(rule_summary)

    items: list[dict] = []
    for fid, label in taxonomy.items():
        if not fid.startswith("0_2_"):
            continue
        level = "group" if fid.count("_") == 2 else "code"
        matched_rules = rules_by_id.get(fid, [])
        items.append({
            "filter_id": fid,
            "label": label,
            "level": level,
            "covered": len(matched_rules) > 0,
            "rules": matched_rules,
        })

    items.sort(key=lambda item: _natural_id_key(item["filter_id"]))
    groups = [i for i in items if i["level"] == "group"]
    codes = [i for i in items if i["level"] == "code"]
    covered_groups = sum(1 for i in groups if i["covered"])
    covered_codes = sum(1 for i in codes if i["covered"])

    return {
        "summary": {
            "total": len(items),
            "covered": covered_groups + covered_codes,
            "missing": len(items) - (covered_groups + covered_codes),
            "total_groups": len(groups),
            "covered_groups": covered_groups,
            "total_codes": len(codes),
            "covered_codes": covered_codes,
            "regex_error_count": len(regex_errors),
        },
        "regex_errors": regex_errors,
        "items": items,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit ICD-O topography, histology & data type regex coverage.")
    parser.add_argument("--rules", default=DEFAULT_RULES_PATH, help="Path to filter_rules.json")
    parser.add_argument("--taxonomy", default=DEFAULT_TAXONOMY_PATH, help="Path to key_label_dict.json")
    args = parser.parse_args(argv)

    topo_report = build_topography_coverage(rules_path=args.rules, taxonomy_path=args.taxonomy)
    hist_taxonomy = args.taxonomy if args.taxonomy != DEFAULT_TAXONOMY_PATH else DEFAULT_HISTOLOGY_TAXONOMY_PATH
    hist_report = build_histology_coverage(rules_path=args.rules, taxonomy_path=hist_taxonomy)
    dt_taxonomy = args.taxonomy if args.taxonomy != DEFAULT_TAXONOMY_PATH else DEFAULT_DATA_TYPE_TAXONOMY_PATH
    dt_report = build_data_type_coverage(rules_path=args.rules, taxonomy_path=dt_taxonomy)

    ts = topo_report["summary"]
    hs = hist_report["summary"]
    ds = dt_report["summary"]

    print(
        f"Topography Coverage: {ts['covered']}/{ts['total']} "
        f"(Groups: {ts['covered_groups']}/{ts['total_groups']}, "
        f"Cxx Codes: {ts['covered_codes']}/{ts['total_codes']})"
    )
    print(f"Histology Coverage:  {hs['covered']}/{hs['total']} (Groups: {hs['covered_groups']}/{hs['total_groups']})")
    print(
        f"Data Type Coverage:  {ds['covered']}/{ds['total']} "
        f"(Top-level: {ds['covered_groups']}/{ds['total_groups']}, "
        f"Sub-types: {ds['covered_codes']}/{ds['total_codes']})"
    )

    if topo_report["regex_errors"]:
        print(f"\nRegex compilation errors ({len(topo_report['regex_errors'])}):")
        for err in topo_report["regex_errors"]:
            print(f"  - [{err['section']}#{err['index']} {err['rule_name']}] {err['field']}: {err['error']}")

    for label, rep in (("topographies", topo_report), ("histologies", hist_report), ("data types", dt_report)):
        missing = [i for i in rep["items"] if not i["covered"]]
        if missing:
            print(f"\nUncovered {label} ({len(missing)}):")
            for item in missing:
                print(f"  - {item['filter_id']}: {item['label']}")

    all_ok = (
        ts["missing"] == 0
        and hs["missing"] == 0
        and ds["missing"] == 0
        and ts["regex_error_count"] == 0
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
