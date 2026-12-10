"""Validate and ingest the CI owner's actual host-check planning record.

The collector checks structure and internal consistency. It never replays
product planning or treats PR-authored claims as trusted qualification.
"""
import hashlib
import json
import math
import re

from .record import EvidenceError
from .receipt import _keys, _require, decode_archive

_ID = re.compile(r"[a-z][a-z0-9_-]{0,127}")
_PROFILES = {"library", "catalog", "tool", None}
_ROOT_REASONS = {"FULL_REQUESTED", "SINGLE_ROOT", "SHARED_CHANGE", "ROOT_CHANGED", "ROOT_UNCHANGED"}
_CHECK_REASONS = {"LEGACY_OWNER", "HOST_TEST_TASK_NOT_SELECTED", "HOST_TESTS_NOT_CONFIGURED",
                  "HOST_TESTS_SELECTED"}


def _path(value, *, root=False):
    return (isinstance(value, str) and len(value) <= 512
            and (value == "." and root or
                 re.fullmatch(r"[A-Za-z0-9._/-]+", value)
                 and all(p not in {"", ".", ".."} and p.casefold() != ".git"
                         for p in value.split("/"))))


def _id(value):
    return isinstance(value, str) and _ID.fullmatch(value)


def validate(row, run):
    _keys(row, "schema kind owner scope changed_paths effective_configuration decisions plan "
          "plan_sha256 elapsed_seconds source_sha source_identity_basis")
    _require(type(row["schema"]) is int and row["schema"] == 1
             and row["kind"] == "host-check-plan" and row["owner"] == "ci"
             and row["scope"] == "host-checks-only", "invalid host plan schema")
    _require(row["source_sha"] == run["head_sha"]
             and row["source_identity_basis"] == "producer-checkout", "host plan source mismatch")
    elapsed = row["elapsed_seconds"]
    _require(type(elapsed) in {int, float} and 0 <= elapsed <= 86400
             and math.isfinite(elapsed), "invalid planning duration")
    changed = row["changed_paths"]
    _require(changed is None or isinstance(changed, list) and len(changed) <= 4096
             and all(_path(p) for p in changed), "invalid changed path inventory")

    config = row["effective_configuration"]
    _keys(config, "modules_root build_root projects evaluated_host_checks")
    _require(_path(config["modules_root"]) and _path(config["build_root"]),
             "invalid effective roots")
    projects, evaluated = config["projects"], config["evaluated_host_checks"]
    _require(isinstance(projects, list) and 0 < len(projects) <= 128
             and isinstance(evaluated, list) and len(evaluated) <= len(projects),
             "invalid project inventory")
    owners = {}
    for p in projects:
        _keys(p, "id path profile")
        _require(_id(p["id"]) and p["id"] not in owners and _path(p["path"], root=True)
                 and p["profile"] in ("library", "catalog", "tool", None),
                 "invalid project declaration")
        owners[p["id"]] = p
    effective = {}
    for p in evaluated:
        _keys(p, "project profile test_requested source tests")
        name = p["project"]
        _require(_id(name) and name in owners and name not in effective
                 and p["profile"] == owners[name]["profile"]
                 and type(p["test_requested"]) is bool
                 and all(p[key] is None or _path(p[key]) for key in ("source", "tests")),
                 "invalid evaluated host configuration")
        effective[name] = p

    decisions = row["decisions"]
    _require(isinstance(decisions, list) and len(decisions) <= 2 * len(owners),
             "invalid decision inventory")
    roots, checks = {}, {}
    for d in decisions:
        _keys(d, "subject selected reason")
        subject = d["subject"]
        _require(isinstance(subject, str) and type(d["selected"]) is bool
                 and isinstance(d["reason"], str), "invalid decision")
        parts = subject.split(":")
        _require(len(parts) in (2, 3) and parts[0] == "project" and parts[1] in owners,
                 "unknown decision subject")
        name = parts[1]
        if len(parts) == 2:
            _require(name not in roots and d["reason"] in _ROOT_REASONS
                     and d["selected"] == (d["reason"] != "ROOT_UNCHANGED"),
                     "invalid root decision")
            roots[name] = d
        else:
            _require(parts[2] == "host-tests" and name not in checks
                     and name in roots and roots[name]["selected"]
                     and d["reason"] in _CHECK_REASONS
                     and d["selected"] == (d["reason"] == "HOST_TESTS_SELECTED"),
                     "invalid host check decision")
            checks[name] = d
    selected = {name for name, d in roots.items() if d["selected"]}
    _require(set(roots) == set(owners) and set(checks) == selected,
             "incomplete decisions")
    _require(set(effective) == {n for n in selected if owners[n]["profile"] is not None},
             "incomplete evaluated configuration")
    for name in selected:
        p = effective.get(name)
        expected = ("LEGACY_OWNER" if p is None else
                    "HOST_TEST_TASK_NOT_SELECTED" if not p["test_requested"] else
                    "HOST_TESTS_NOT_CONFIGURED" if p["tests"] is None else "HOST_TESTS_SELECTED")
        _require(checks[name]["reason"] == expected, "host check/config mismatch")
    plan = row["plan"]
    _keys(plan, "include without_host_tests")
    _require(isinstance(plan["include"], list) and isinstance(plan["without_host_tests"], list),
             "invalid plan inventory")
    expected = {"include": [{"project": n} for n in sorted(selected) if checks[n]["selected"]],
                "without_host_tests": [n for n in sorted(selected) if not checks[n]["selected"]]}
    _require(plan == expected, "plan and decisions disagree")
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    _require(row["plan_sha256"] == digest, "host plan digest mismatch")
    return row


def ingest_plan(records, run, artifact, data):
    try:
        row = validate(decode_archive(data, artifact["digest"], "host-plan.json"), run)
    except (TypeError, KeyError, OverflowError) as exc:
        raise EvidenceError("invalid host plan data") from None
    trust = "producer-reported-not-qualification"
    provenance = {k: artifact[k] for k in ("id", "name", "digest", "size_in_bytes", "expires_at")}
    records["plan.json"] = {
        "schema": 1, "availability": "producer-reported", "trust": trust,
        "scope": row["scope"], "source_sha": row["source_sha"],
        "changed_paths": row["changed_paths"], "plan": row["plan"],
        "plan_sha256": row["plan_sha256"], "artifact": provenance,
    }
    records["decisions.json"] = {
        "schema": 1, "availability": "producer-reported", "trust": trust,
        "owner": "ci", "scope": row["scope"], "decisions": row["decisions"],
    }
    config = records["configuration.json"]
    # normalize initially shares its unavailable dict with other sections.
    records["configuration.json"] = {
        **config, "schema": 1, "availability": "producer-reported",
        "effective": {"host-checks": row["effective_configuration"]},
        "reason": "FULL_EFFECTIVE_CONFIGURATION_NOT_COLLECTED",
    }
    records["timing.json"]["host_planning"] = {
        "elapsed_seconds": row["elapsed_seconds"], "basis": "producer-monotonic", "trust": trust,
    }
    manifest = records["manifest.json"]
    manifest["host_plan"] = {"availability": "producer-reported", "artifact_id": artifact["id"],
                             "trust": "diagnostic-only"}
    remaining = [field for field in manifest["missing"]
                 if field not in {"plan", "decisions", "effective-configuration"}]
    manifest["missing"] = remaining + ["full-repository-plan", "full-decision-coverage",
                                       "full-effective-configuration"]
    return records
