"""Read bounded Job artifacts as diagnostic evidence, never execute them.

This opt-in reader is for read-only collection. Producer claims are not
independent test acceptance and must not enter the public write projection.
"""
import hashlib
import io
import json
import math
import re
import stat
from zipfile import BadZipFile, ZipFile

from .record import EvidenceError, _sha
from .receipt import (MAX_ARCHIVE, MAX_RECEIPT, _keys, _require, _unique,
                      decode_archive, select_named_artifact)
from .host_plan import _path

_ID = re.compile(r"[a-z][a-z0-9_-]{0,79}")
_TEST = re.compile(r"test_[a-zA-Z0-9_]+\.py")
_HEX = re.compile(r"[0-9a-f]{64}")
_TRUST = "producer-reported-not-verification"


def ingest_suite(records, run, client, artifact):
    """Read the single-runner suite with one bounded artifact download.

    Historical matrix artifacts continue to use ingest_job. The suite itself
    reports local task outcomes; GitHub observes only the overall runner.
    """
    raw = client.download_receipt(artifact)
    _require(len(raw) <= MAX_ARCHIVE and artifact["digest"] ==
             "sha256:" + hashlib.sha256(raw).hexdigest(), "suite digest mismatch")
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            items = archive.infolist()
            _require(1 <= len(items) <= 64, "invalid suite inventory")
            data, total = {}, 0
            for item in items:
                name = item.filename
                _require(name not in data and _path(name) and name.endswith(".json")
                         and not item.is_dir() and not stat.S_ISLNK(item.external_attr >> 16)
                         and not item.flag_bits & 1 and item.file_size <= MAX_RECEIPT,
                         "invalid suite member")
                with archive.open(item) as stream:
                    content = stream.read(MAX_RECEIPT + 1)
                total += len(content)
                _require(len(content) <= MAX_RECEIPT and total <= MAX_ARCHIVE, "suite size exceeded")
                data[name] = json.loads(content, object_pairs_hook=_unique)
        summary = data.pop("suite.json")
        reference = data.pop("reference-target.json")
        _keys(summary, "schema kind selection reference_sha source_sha elapsed_seconds scenarios")
        _require(type(summary["schema"]) is int and summary["schema"] == 1
                 and summary["kind"] == "scenario-suite" and summary["source_sha"] == run["head_sha"]
                 and _duration(summary["elapsed_seconds"]), "suite identity mismatch")
        selection = summary["selection"]
        names = ["success", "failure", "skipped", "parallel"] if selection == "baseline" else [selection]
        _require(all(n in ("success", "failure", "skipped", "parallel") for n in names)
                 and isinstance(summary["scenarios"], list)
                 and [r["scenario"] for r in summary["scenarios"]] == names, "suite selection mismatch")
        plans, results, decisions, spans = [], [], [], []
        for row in summary["scenarios"]:
            _keys(row, "scenario actual_conclusion expected_conclusion plan_seconds execution_seconds verification_seconds tasks selected_tasks")
            name = row["scenario"]
            job = data.pop(name + "/job.json")
            job, ref = validate_plan({"job.json": job,
                                      "request.json": [{k: t[k] for k in ("id", "task", "selected")}
                                                       for t in job["tasks"]],
                                      "reference-target.json": reference}, run)
            _require(job["id"] == name and job["project"] == "minimal"
                     and job["execution"]["scheduler"] == ("local-parallel" if name == "parallel" else "local")
                     and summary["reference_sha"] == ref["reference_sha"]
                     and all(_duration(row[k]) for k in ("plan_seconds", "execution_seconds", "verification_seconds"))
                     and type(row["tasks"]) is int and row["tasks"] == len(job["tasks"])
                     and type(row["selected_tasks"]) is int
                     and row["selected_tasks"] == sum(t["selected"] for t in job["tasks"]), "suite Job mismatch")
            plans.append(job)
            task_results = []
            for t in job["tasks"]:
                receipt = validate_result(data.pop(f"{name}/results/{t['id']}/task-result.json"), job, t)
                task_results.append(receipt)
                decisions.append({"scenario": name, "task_id": t["id"], "selected": t["selected"], "reason": t["reason"]})
                spans.append({"scenario": name, "task_id": t["id"], "elapsed_seconds": receipt["elapsed_seconds"],
                              "basis": "producer-monotonic"})
            conclusion = "failure" if any(r["status"] == "failure" for r in task_results) else "success"
            _require(row["actual_conclusion"] == row["expected_conclusion"] == conclusion, "suite conclusion mismatch")
            results.append({"scenario": name, "conclusion": conclusion, "tasks": task_results})
        _require(not data, "unexpected suite files")
    except (KeyError, TypeError, ValueError, OverflowError, RuntimeError, BadZipFile, RecursionError):
        raise EvidenceError("invalid or incomplete suite evidence") from None
    manifest = records["manifest.json"]
    manifest["job_plan"] = {"availability": "producer-reported", "trust": "diagnostic-only",
                            "artifact_id": artifact["id"]}
    records["plan.json"] = {"schema": 1, "availability": "producer-reported", "trust": _TRUST,
                            "jobs": plans, "reference": reference, "artifact": _provenance(artifact)}
    records["configuration.json"] = {"schema": 1, "availability": "producer-reported", "trust": _TRUST,
                                     "effective": {"jobs": {p["id"]: p["configuration"] for p in plans}},
                                     "reason": "CONFIGURATION_HASHES_ONLY"}
    records["decisions.json"] = {"schema": 1, "availability": "producer-reported", "trust": _TRUST,
                                  "decisions": decisions}
    records["timing.json"]["suite"] = summary
    records["timing.json"]["task_spans"] = spans
    records["results.json"]["producer_results"] = {"trust": _TRUST, "scenarios": results}
    manifest["missing"] = [k for k in manifest["missing"] if k not in
                           {"configuration", "plan", "decisions", "producer-results", "task-spans"}]
    manifest["missing"].extend(["full-effective-configuration", "independent-job-result-verification"])
    return records


def ingest_job(records, run, jobs, client, *, inventory=None):
    """Attach validated Job plan and per-task receipts to diagnostic sections.

    Missing or rejected artifacts remain explicit. No arbitrary archive member
    is extracted, and no producer value replaces the GitHub conclusion.
    """
    _require(run["path"] == ".github/workflows/scenario.yml", "not a Scenario CI run")
    if inventory is None:
        inventory = client.artifacts(run)
    prefix = f"{run['id']}-a{run['run_attempt']}"
    suite = select_named_artifact(run, inventory, f"scenario-suite-{prefix}")
    if suite is not None:
        return ingest_suite(records, run, client, suite)
    a = select_named_artifact(run, inventory, f"job-plan-{prefix}")
    manifest = records["manifest.json"]
    if a is None:
        manifest["job_plan"] = {"availability": "missing"}
        return records
    try:
        job, reference = validate_plan(decode_plan(client.download_receipt(a), a), run)
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        manifest["job_plan"] = {"availability": "rejected-or-unavailable"}
        return records
    manifest["job_plan"] = {"availability": "producer-reported", "trust": "diagnostic-only",
                            "artifact_id": a["id"]}
    records["plan.json"] = {"schema": 1, "availability": "producer-reported",
                            "trust": _TRUST, "job": job, "reference": reference,
                            "artifact": _provenance(a)}
    records["configuration.json"] = {"schema": 1, "availability": "producer-reported",
                                     "trust": _TRUST, "effective": {"job_configuration_hashes": job["configuration"]},
                                     "reason": "CONFIGURATION_HASHES_ONLY"}
    records["decisions.json"] = {"schema": 1, "availability": "producer-reported",
                                  "trust": _TRUST, "decisions": [
                                      {"task_id": t["id"], "selected": t["selected"], "reason": t["reason"]}
                                      for t in job["tasks"]]}
    results, spans = [], []
    for task in job["tasks"]:
        row = {"task_id": task["id"], "selected": task["selected"],
               "github": observed_task(jobs, task), "availability": "missing", "receipt": None}
        try:
            a = select_named_artifact(run, inventory, f"task-result-{prefix}-{task['id']}")
            if a is not None:
                result = validate_result(decode_archive(client.download_receipt(a), a["digest"],
                                                         "task-result.json"), job, task)
                row.update(availability="producer-reported", receipt=result, artifact=_provenance(a))
                spans.append({"task_id": task["id"], "elapsed_seconds": result["elapsed_seconds"],
                              "basis": "producer-monotonic"})
        except (EvidenceError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
            row["availability"] = "rejected-or-unavailable"
        results.append(row)
    records["results.json"]["producer_results"] = {"trust": _TRUST, "tasks": results}
    records["timing.json"]["task_spans"] = spans
    missing = [k for k in manifest["missing"] if k not in {"plan", "decisions", "configuration"}]
    missing.extend(["full-effective-configuration", "independent-job-result-verification"])
    if all(r["availability"] == "producer-reported" for r in results):
        missing = [k for k in missing if k not in {"producer-results", "task-spans"}]
    manifest["missing"] = missing
    return records


def decode_plan(data, artifact):
    """The existing Scenario CI artifact has exactly three small JSON members."""
    _require(len(data) <= MAX_ARCHIVE and artifact["digest"] ==
             "sha256:" + hashlib.sha256(data).hexdigest(), "invalid Job archive digest or size")
    names = {"job.json", "request.json", "reference-target.json"}
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            items = archive.infolist()
            _require(len(items) == len(names) and {i.filename for i in items} == names,
                     "unexpected Job archive members")
            result = {}
            total = 0
            for item in items:
                _require(not item.is_dir() and not stat.S_ISLNK(item.external_attr >> 16)
                         and not item.flag_bits & 1 and item.file_size <= MAX_RECEIPT,
                         "invalid Job archive member")
                with archive.open(item) as stream:
                    raw = stream.read(MAX_RECEIPT + 1)
                total += len(raw)
                _require(len(raw) <= MAX_RECEIPT and total <= MAX_ARCHIVE,
                         "Job archive exceeds decoded size limit")
                result[item.filename] = json.loads(raw, object_pairs_hook=_unique)
            return result
    except (BadZipFile, ValueError, UnicodeError, RuntimeError, NotImplementedError, RecursionError):
        raise EvidenceError("invalid Job archive or JSON") from None


def validate_plan(data, run):
    job = data["job.json"]
    _keys(job, "schema kind id project source_sha owner configuration execution tasks plan_sha256")
    _require(type(job["schema"]) is int and job["schema"] == 1 and job["kind"] == "job-plan"
             and _id(job["id"]) and _id(job["project"]) and job["source_sha"] == run["head_sha"],
             "Job source or identity mismatch")
    owner = job["owner"]
    _keys(owner, "root source tests")
    standalone = owner["root"] == "."
    _require(all(_path(owner[k]) for k in ("source", "tests"))
             and (standalone or (_path(owner["root"]) and all(
                 owner[k].startswith(owner["root"] + "/") for k in ("source", "tests")))),
             "invalid Job owner paths")
    config = job["configuration"]
    expected_paths = ({"ci.yml", "build.yml"} if standalone else
                      {"ci.yml", owner["root"] + "/ci.yml", owner["root"] + "/build.yml"})
    legacy_paths = expected_paths | {
        "tasks.yml" if standalone else owner["root"] + "/tasks.yml"}
    # Historical records retain the old registry hash and arbitrary mapping.
    # Current plans use direct unittest file selection, without a registry.
    _require(isinstance(config, dict) and set(config) in (expected_paths, legacy_paths)
             and all(isinstance(v, str) and _HEX.fullmatch(v) for v in config.values()),
             "invalid Job configuration hashes")
    _require(isinstance(job["execution"], dict)
             and set(job["execution"]) == {"scheduler", "fail_fast"}
             and job["execution"]["scheduler"] in ("github-matrix", "local", "local-parallel")
             and job["execution"]["fail_fast"] is False, "unsupported Job scheduler")
    tasks = job["tasks"]
    _require(isinstance(tasks, list) and 1 <= len(tasks) <= 16, "invalid Job task count")
    ids = set()
    for task in tasks:
        _keys(task, "id task selected reason test")
        _require(_id(task["id"]) and task["id"] not in ids and _id(task["task"])
                 and type(task["selected"]) is bool
                 and task["reason"] == ("REQUESTED" if task["selected"] else "NOT_REQUESTED")
                 and isinstance(task["test"], str) and _TEST.fullmatch(task["test"]),
                 "invalid Job task selection")
        if set(config) == expected_paths:
            _require(task["test"] == f"test_{task['task']}.py", "invalid direct test selection")
        ids.add(task["id"])
    requested = [{k: t[k] for k in ("id", "task", "selected")} for t in tasks]
    _require(data["request.json"] == requested, "Job request and resolved selection disagree")
    _require(job["plan_sha256"] == _digest({k: v for k, v in job.items() if k != "plan_sha256"}),
             "Job plan digest mismatch")
    ref = data["reference-target.json"]
    _keys(ref, "schema repository branch reference_sha candidate_version")
    _require(type(ref["schema"]) is int and ref["schema"] == 1
             and ref["repository"] == "brainboxemb/reference.cad.ci"
             and isinstance(ref["branch"], str) and re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", ref["branch"])
             and ".." not in ref["branch"] and _sha(ref["reference_sha"]) is not None
             and ref["candidate_version"] == "0.0.0", "invalid Job reference identity")
    return job, ref


def validate_result(row, job, task):
    _keys(row, "schema kind source_sha job_id project plan_sha256 task_id status exit_code elapsed_seconds")
    _require(type(row["schema"]) is int and row["schema"] == 1 and row["kind"] == "task-result"
             and (row["source_sha"], row["job_id"], row["project"], row["plan_sha256"], row["task_id"])
             == (job["source_sha"], job["id"], job["project"], job["plan_sha256"], task["id"]),
             "task result identity mismatch")
    status = row["status"]
    code = row["exit_code"]
    elapsed = row["elapsed_seconds"]
    _require(status in ("success", "failure", "skipped")
             and type(code) is int and 0 <= code <= 255
             and (code == 0) == (status in ("success", "skipped"))
             and (status == "skipped") == (not task["selected"])
             and type(elapsed) in (float, int) and 0 <= elapsed <= 86400 and math.isfinite(elapsed),
             "invalid task result")
    return row


def observed_task(jobs, task):
    """Keep actual GitHub step outcome separate from producer-reported status."""
    matches = [j for j in jobs if j.get("name") == f"Task ({task['id']})"]
    if len(matches) != 1:
        return None
    j = matches[0]
    steps = j.get("steps") or []
    outcomes = {}
    for key, name in (("execution", "Execute selected test"), ("skip_record", "Record explicitly skipped task")):
        found = [s for s in steps if s.get("name") == name]
        outcomes[key] = found[0].get("conclusion") if len(found) == 1 else None
    return {"job_id": j["id"], "conclusion": j.get("conclusion"), **outcomes}


def _id(value):
    return isinstance(value, str) and _ID.fullmatch(value)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def _provenance(artifact):
    return {key: artifact[key] for key in ("id", "name", "digest", "size_in_bytes", "expires_at")}


def _duration(value):
    return type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 86400
