"""Compare committed durable policy; inspection never authorizes changes."""

from pathlib import PurePosixPath

from . import changes
from .roots import ConfigError, declared_layout, parse_mapping


def review(root, plan):
    """Compare the declared inventories of the exact PR target and candidate."""
    source = plan["source"]
    target = _target_inventory(root, source["target_sha"])
    names = {path for path in plan["configuration"]
             if PurePosixPath(path).name != "build.yml"}
    entries = changes.committed_entries(root, source["checkout_sha"], names)
    candidate = _inventory(entries, names)
    rows = []
    for name in sorted(target.keys() | candidate.keys()):
        old, new = target.get(name), candidate.get(name)
        status = ("added" if old is None else "removed" if new is None else
                  "unchanged" if old == new else "modified")
        rows.append({"path": name, "target": old, "candidate": new, "status": status})
    return {"schema": 1, "kind": "consumer-policy-review",
            "repository_id": source["repository_id"], "event_ref": source["event_ref"],
            "source_sha": source["source_sha"], "checkout_sha": source["checkout_sha"],
            "target_sha": source["target_sha"], "plan_sha256": plan["plan_sha256"],
            "unchanged": all(row["status"] == "unchanged" for row in rows),
            "paths": rows}


def permanent_receipt(root, plan):
    """Bind full permanent-event work to the exact committed source policy."""
    source = plan["source"]
    if (source["event"] not in ("push", "workflow_dispatch")
            or plan["route"]["kind"] != "permanent" or plan["scope"] != "full"
            or source["target_sha"] is not None
            or source["checkout_sha"] != source["event_sha"]):
        raise ConfigError("invalid permanent execution policy basis")
    inventory = _target_inventory(root, source["checkout_sha"])
    if set(inventory) != {name for name in plan["configuration"]
                          if PurePosixPath(name).name != "build.yml"}:
        raise ConfigError("permanent policy inventory differs from plan")
    return {"target_sha": None, "source_sha": source["checkout_sha"],
            "basis": "permanent-event", "plan_sha256": plan["plan_sha256"],
            "verified_paths": sorted(inventory)}


def _target_inventory(root, sha):
    root_entries = changes.committed_entries(root, sha, ["ci.yml"])
    content = changes.read_configuration_blob(root, root_entries.get("ci.yml"), "ci.yml")
    config = parse_mapping(content, f"{sha}:ci.yml")
    modules, _, projects = declared_layout(config)
    names = {"ci.yml", *((path / "ci.yml").as_posix() for _, path in projects)}
    entries = changes.committed_entries(root, sha, names | {modules.as_posix()})
    for name in entries:
        path = PurePosixPath(name)
        if path.name == "ci.yml" and path.parent.parent == modules:
            names.update((name, (path.parent / "pyproject.toml").as_posix()))
    return _inventory(entries, names)


def _inventory(entries, names):
    result = {}
    for name in sorted(names):
        row = entries.get(name)
        if row is None or row[0] not in ("100644", "100755") or row[1] != "blob":
            raise ConfigError(f"invalid durable policy inventory: {name}")
        result[name] = {"mode": row[0], "blob_sha": row[2]}
    return result
