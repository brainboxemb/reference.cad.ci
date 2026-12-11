"""Discover module-local ownership."""
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from .roots import ConfigError, _ID, contained, mapping, relative

@dataclass(frozen=True)
class PythonModule:
    id: str
    root: Path
    impact: str
    watch: tuple[str, ...]

def discover_modules(repo, project):
    repo = repo.resolve()
    root = contained(repo, project.modules)
    result = {}
    for child in sorted(root.iterdir()):
        path = child / "ci.yml"
        if not child.is_dir() or not path.is_file():
            continue
        data = mapping(contained(repo, project.modules / child.name / "ci.yml"))
        item_id = data.get("id")
        impact = data.get("impact", "self")
        extra = data.get("watch", [])
        if (data.get("kind") != "python" or not isinstance(item_id, str)
                or not _ID.fullmatch(item_id) or item_id in result
                or impact not in ("self", "full") or not isinstance(extra, list)
                or not all(isinstance(x, str) and x for x in extra)):
            raise ConfigError(f"invalid module config: {path}")
        for pattern in extra:
            relative(pattern)
        contained(repo, project.modules / child.name / "src")
        contained(repo, project.modules / child.name / "tests")
        contained(repo, project.modules / child.name / "pyproject.toml")
        result[item_id] = PythonModule(item_id, child, impact, (child.relative_to(repo).as_posix() + "/**", *extra))
    return tuple(result.values())

def select(items, ids):
    if ids is None:
        return items
    by_id = {item.id: item for item in items}
    missing = set(ids) - by_id.keys()
    if missing:
        raise ConfigError("unknown modules: " + ", ".join(sorted(missing)))
    return tuple(by_id[item_id] for item_id in ids)


def classify_paths(repo, items, product_prefixes, changed):
    """Distinguish known product and self-impact module test ownership."""
    items = tuple(items)
    test_roots = tuple(PurePosixPath(item.root.relative_to(repo).as_posix()) / "tests"
                       for item in items)
    decisions = []
    for value in changed:
        path = relative(value)
        owners = matching_modules(items, path.as_posix())
        test_descendant = any(path != prefix and path.is_relative_to(prefix)
                              for prefix in test_roots)
        if test_descendant and owners and all(item.impact == "self" for item in owners):
            reason = "MODULE_TEST_ONLY"
        elif any(path.is_relative_to(prefix) for prefix in product_prefixes):
            reason = "PRODUCT_OWNED"
        else:
            reason = "SHARED_OR_UNKNOWN"
        decisions.append({"path": path.as_posix(), "reason": reason})
    return decisions


def select_affected(items, changed=None, *, product_owned=()):
    """Select module owners from explicitly permitted change paths."""
    items = tuple(items)
    if changed is None:
        return items, {item.id: "FULL_REQUESTED" for item in items}
    if isinstance(changed, (str, bytes)):
        raise ConfigError("expected changed path inventory")
    paths = tuple(relative(path).as_posix() for path in changed)
    known_product = {relative(path).as_posix() for path in product_owned}
    if not known_product.issubset(paths):
        raise ConfigError("product-owned paths must belong to the changed path inventory")
    reasons = {item.id: "MODULE_UNCHANGED" for item in items}
    unowned = full_impact = False
    for path in paths:
        owners = matching_modules(items, path)
        if not owners and path not in known_product:
            unowned = True
        for item in owners:
            if item.impact == "full":
                full_impact = True
            if fnmatchcase(path, item.watch[0]):
                reasons[item.id] = "MODULE_CHANGED"
            elif reasons[item.id] == "MODULE_UNCHANGED":
                reasons[item.id] = "WATCH_MATCH"
    if unowned or full_impact:
        reason = "UNOWNED_CHANGE" if unowned else "FULL_IMPACT"
        return items, {item.id: reason for item in items}
    return tuple(item for item in items if reasons[item.id] != "MODULE_UNCHANGED"), reasons


def matching_modules(items, path):
    """Return direct watch matches in inventory order, without impact expansion."""
    path = relative(path).as_posix()
    return tuple(item for item in items
                 if any(fnmatchcase(path, pattern) for pattern in item.watch))
