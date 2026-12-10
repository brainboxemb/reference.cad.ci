"""Read a bounded, exact-attempt producer receipt as diagnostic data.

An artifact digest binds bytes, not the truth of PR-authored assertions.
Never execute or extract the archive. Qualification is outside this module.
"""
import hashlib
import io
import json
import re
import stat
from zipfile import BadZipFile, ZipFile

from .record import EvidenceError, _sha, positive

MAX_RECEIPT = 128 * 1024
MAX_ARCHIVE = 256 * 1024
_HEX = re.compile(r"[0-9a-f]{64}")
_PATH = re.compile(r"[A-Za-z0-9._/-]{1,512}")
_REF = re.compile(r"[A-Za-z0-9._/-]{1,512}")


def _require(condition, message):
    if not condition:
        raise EvidenceError(message)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def _keys(row, fields):
    _require(isinstance(row, dict) and set(row) == set(fields.split()), "invalid receipt fields")


def _ref(value):
    return isinstance(value, str) and _REF.fullmatch(value) and ".." not in value


def decode_archive(data, digest, member="receipt.json"):
    _require(len(data) <= MAX_ARCHIVE, "receipt archive too large")
    _require(digest == "sha256:" + hashlib.sha256(data).hexdigest(), "artifact digest mismatch")
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            _require(len(members) == 1, "unexpected receipt archive members")
            item = members[0]
            _require(item.filename == member and not item.is_dir()
                     and not stat.S_ISLNK(item.external_attr >> 16)
                     and not item.flag_bits & 1 and item.file_size <= MAX_RECEIPT,
                     "invalid receipt archive member")
            with archive.open(item) as stream:
                raw = stream.read(MAX_RECEIPT + 1)
            _require(len(raw) <= MAX_RECEIPT, "receipt too large")
        return json.loads(raw, object_pairs_hook=_unique)
    except (BadZipFile, UnicodeError, ValueError, RuntimeError, NotImplementedError) as exc:
        if isinstance(exc, EvidenceError):
            raise
        raise EvidenceError("invalid receipt archive or JSON") from None


def select_artifact(run, artifacts, *, kind="producer-receipt", owner="run-evidence"):
    name = f"{kind}-{run['id']}-{run['run_attempt']}-{owner}"
    return select_named_artifact(run, artifacts, name)


def select_named_artifact(run, artifacts, name):
    """Validate a unique exact run-linked artifact selected by its expected name."""
    matches = [a for a in artifacts if a.get("name") == name]
    if not matches:
        return None
    _require(len(matches) == 1, "ambiguous receipt artifact")
    a = matches[0]
    wr = a.get("workflow_run") or {}
    _require(wr.get("id") == run["id"]
             and wr.get("repository_id") == run["repository"]["id"]
             and wr.get("head_repository_id") == run["head_repository"]["id"]
             and wr.get("head_sha") == run["head_sha"]
             and wr.get("head_branch") == run["head_branch"], "artifact run identity mismatch")
    _require(a.get("expired") is False, "receipt artifact expired")
    _require(isinstance(a.get("digest"), str) and re.fullmatch(r"sha256:[0-9a-f]{64}", a["digest"]),
             "missing artifact digest")
    _require(type(a.get("size_in_bytes")) is int and 0 < a["size_in_bytes"] <= MAX_ARCHIVE,
             "invalid artifact size")
    positive(a.get("id"))
    return a


def validate_receipt(row, run):
    _keys(row, "schema kind repository repository_id run_id attempt event event_sha source_ref "
          "checkout_sha checkout_tree checkout_basis workflow_ref workflow_sha pr "
          "requested_configuration effective_configuration effective_configuration_reason")
    _require(type(row["schema"]) is int and row["schema"] == 1 and row["kind"] == "producer-receipt",
             "invalid receipt schema")
    for field in ("repository_id", "run_id", "attempt"):
        positive(row[field])
    _require(row["repository"] == run["repository"]["full_name"]
             and row["repository_id"] == run["repository"]["id"]
             and row["run_id"] == run["id"] and row["attempt"] == run["run_attempt"]
             and row["event"] == run["event"], "receipt attempt identity mismatch")
    for key in ("event_sha", "checkout_sha", "checkout_tree", "workflow_sha"):
        _require(_sha(row[key]) is not None, "invalid receipt SHA")
    _require(_ref(row["source_ref"]), "invalid source ref")
    prefix = row["repository"] + "/" + run["path"] + "@"
    _require(isinstance(row["workflow_ref"], str) and row["workflow_ref"].startswith(prefix)
             and _ref(row["workflow_ref"][len(prefix):]), "workflow ref mismatch")
    if row["event"] == "pull_request":
        pr = row["pr"]
        _keys(pr, "number head_ref head_sha head_repository_id base_ref base_sha")
        positive(pr["number"])
        positive(pr["head_repository_id"])
        _require(pr["head_ref"] == run["head_branch"] and pr["head_sha"] == run["head_sha"]
                 and pr["head_repository_id"] == run["head_repository"]["id"]
                 and _ref(pr["base_ref"]) and _sha(pr["base_sha"]) is not None,
                 "PR receipt head/base mismatch")
        if row["checkout_basis"] == "pr-head":
            _require(row["checkout_sha"] == run["head_sha"], "checkout head mismatch")
        elif row["checkout_basis"] == "event-merge":
            _require(row["checkout_sha"] == row["event_sha"], "event merge mismatch")
        else:
            raise EvidenceError("invalid checkout basis")
        numbers = {p["number"] for p in (run.get("pull_requests") or [])
                   if (p.get("head") or {}).get("ref") == run["head_branch"]
                   and ((p.get("head") or {}).get("repo") or {}).get("id") == run["head_repository"]["id"]
                   and ((p.get("base") or {}).get("repo") or {}).get("id") == run["repository"]["id"]}
        _require(not numbers or pr["number"] in numbers, "PR number mismatch")
    elif row["event"] in {"push", "workflow_dispatch"}:
        _require(row["pr"] is None and row["checkout_basis"] == "event-sha"
                 and row["checkout_sha"] == row["event_sha"] == run["head_sha"], "checkout mismatch")
    else:
        raise EvidenceError("unsupported receipt event")
    _require(row["effective_configuration"] is None
             and row["effective_configuration_reason"] == "RESOLUTION_OWNED_BY_CI",
             "unsupported effective configuration")
    configs = row["requested_configuration"]
    _require(isinstance(configs, list) and len(configs) <= 128, "invalid config inventory")
    seen = set()
    for c in configs:
        _keys(c, "path source_sha size sha256")
        path = c["path"]
        _require(isinstance(path, str) and _PATH.fullmatch(path)
                 and all(p not in {"", ".", ".."} and p.casefold() != ".git" for p in path.split("/"))
                 and path.casefold() not in seen, "unsafe config path")
        seen.add(path.casefold())
        _require(c["source_sha"] == row["checkout_sha"]
                 and type(c["size"]) is int and 0 <= c["size"] <= 1024 * 1024
                 and isinstance(c["sha256"], str) and _HEX.fullmatch(c["sha256"]),
                 "invalid config identity")
    return row


def ingest(records, run, artifact, data):
    """Attach validated producer-reported values; keep acceptance fields unknown."""
    row = validate_receipt(decode_archive(data, artifact["digest"]), run)
    records["producer-receipt.json"] = {
        "schema": 1, "trust": "producer-reported-not-qualification",
        "artifact": {k: artifact[k] for k in ("id", "name", "digest", "size_in_bytes", "expires_at")},
        "receipt": row,
    }
    records["configuration.json"] = {
        "schema": 1, "availability": "producer-reported",
        "requested": row["requested_configuration"], "effective": None,
        "reason": "EFFECTIVE_CONFIGURATION_NOT_COLLECTED",
    }
    m = records["manifest.json"]
    m["producer_receipt"] = {"availability": "producer-reported",
                             "artifact_id": artifact["id"],
                             "trust": "diagnostic-only"}
    # Do not silently promote producer claims into verified event/qualification fields.
    m["missing"] = [field for field in m["missing"] if field != "configuration"]
    m["missing"].extend(["effective-configuration", "independent-producer-identity-verification"])
    return records
