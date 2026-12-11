"""Discover project roots and select affected projects without product inventories.

The schema-1 mapping and repository-relative path model follow the existing
CAD library/catalog CI configuration. This layer does not run product tasks.
"""
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
import yaml


_ID = re.compile(r"[a-z][a-z0-9_-]*")
_SCOPE = {"main", "test", "dev", "exp"}


class ConfigError(ValueError):
    """Invalid or ambiguous repository configuration."""


@dataclass(frozen=True)
class ProjectRoot:
    id: str
    path: PurePosixPath
    profile: str | None


@dataclass(frozen=True)
class RepositoryRoots:
    projects: tuple[ProjectRoot, ...]
    modules: PurePosixPath
    output: PurePosixPath
    multi: bool

    def selection(self, changed_paths=None):
        """Return the actual selected roots and a reason for every root."""
        paths = None if changed_paths is None else tuple(relative(value) for value in changed_paths)
        if paths is None:
            reasons = {p.id: "FULL_REQUESTED" for p in self.projects}
        elif not paths:
            reasons = {p.id: "ROOT_UNCHANGED" for p in self.projects}
        elif not self.multi:
            reasons = {p.id: "SINGLE_ROOT" for p in self.projects}
        elif any(not any(path.is_relative_to(p.path) for p in self.projects)
                 for path in paths):
            reasons = {p.id: "SHARED_CHANGE" for p in self.projects}
        else:
            reasons = {p.id: "ROOT_CHANGED" if any(path.is_relative_to(p.path) for path in paths)
                       else "ROOT_UNCHANGED" for p in self.projects}
        return tuple(p for p in self.projects if reasons[p.id] != "ROOT_UNCHANGED"), reasons

    def affected(self, changed_paths) -> tuple[ProjectRoot, ...]:
        """Any path outside product roots is shared; select all conservatively."""
        return self.selection(changed_paths)[0]

    def product_prefixes(self, config: dict) -> tuple[PurePosixPath, ...]:
        """Identify declared product ownership without claiming shared paths."""
        if self.multi:
            return tuple(project.path for project in self.projects)
        if self.projects[0].profile is None:
            return ()
        shared = (self.modules, self.output, PurePosixPath(".github"),
                  PurePosixPath(".git"), PurePosixPath(".reference"),
                  PurePosixPath(".agents"), PurePosixPath("site"),
                  PurePosixPath("ci.yml"), PurePosixPath("build.yml"))
        prefixes = {relative(value) for key, value in config["roots"].items()
                    if key not in {"modules", "output"}}
        return tuple(sorted(prefix for prefix in prefixes
                            if not any(overlaps(prefix, path) for path in shared)))

    def output_path(self, scope: str, project: str) -> PurePosixPath:
        if scope not in _SCOPE or project not in {p.id for p in self.projects}:
            raise ConfigError("unknown output scope or project")
        base = self.output / scope
        return base / project if self.multi else base


def load_roots(repo: Path) -> RepositoryRoots:
    config = mapping(repo / "ci.yml")
    modules, output, declared = declared_layout(config)
    contained(repo, modules)
    contained(repo, output)
    if not declared:
        profile = (_validate_project(repo, PurePosixPath("."), "default", config)
                   if "profile" in config else None)
        return RepositoryRoots((ProjectRoot("default", PurePosixPath("."), profile),),
                               modules, output, False)
    projects = []
    for name, path in declared:
        target = contained(repo, path)
        local = mapping(contained(repo, path / "ci.yml"))
        if set(local) - {"schema", "profile", "roots", "dependencies", "execution"}:
            raise ConfigError(f"repository policy must remain at repository root: {target}")
        profile = _validate_project(repo, path, name, local)
        projects.append(ProjectRoot(name, path, profile))
    return RepositoryRoots(tuple(projects), modules, output, True)


def declared_layout(config):
    """Validate root declarations independently of their checkout location."""
    roots = config.get("roots")
    if not isinstance(roots, dict):
        raise ConfigError("roots must be a mapping")
    modules = relative(roots.get("modules", "modules"))
    output = relative(roots.get("output", "build"))
    if overlaps(modules, output):
        raise ConfigError("shared modules and output roots overlap")
    if "projects" not in roots:
        return modules, output, ()
    declared = roots["projects"]
    if not isinstance(declared, dict) or not declared:
        raise ConfigError("roots.projects must be a non-empty mapping")
    projects = []
    for name, value in declared.items():
        if not isinstance(name, str) or not _ID.fullmatch(name):
            raise ConfigError(f"invalid project ID: {name!r}")
        path = relative(value)
        if any(overlaps(path, other) for other in
               (modules, output, PurePosixPath(".github"), PurePosixPath(".git"),
                PurePosixPath("docs"), PurePosixPath("site"), PurePosixPath(".reference"),
                PurePosixPath(".agents"))):
            raise ConfigError(f"project overlaps a shared root: {path}")
        if any(overlaps(path, existing) for _, existing in projects):
            raise ConfigError(f"overlapping project roots: {path}")
        projects.append((name, path))
    return modules, output, tuple(sorted(projects))


def mapping(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"cannot load {path}: {exc}") from exc
    return parse_mapping(text, path)


def parse_mapping(text, label) -> dict:
    """Parse schema-1 YAML configuration from a file or committed bytes."""
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, UnicodeError) as exc:
        raise ConfigError(f"cannot load {label}: {exc}") from exc
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ConfigError(f"invalid schema: {label}")
    return data


def relative(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ConfigError("expected repository-relative POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or value != path.as_posix() or ".." in path.parts or not path.parts:
        raise ConfigError(f"invalid relative path: {value}")
    return path


def contained(repo: Path, path: PurePosixPath) -> Path:
    root = repo.resolve()
    target = root.joinpath(*path.parts)
    if any((root.joinpath(*path.parts[:i])).is_symlink()
           for i in range(1, len(path.parts) + 1)):
        raise ConfigError(f"symlink root not permitted: {path}")
    if not target.resolve().is_relative_to(root):
        raise ConfigError(f"path escapes repository: {path}")
    return target


def overlaps(a: PurePosixPath, b: PurePosixPath) -> bool:
    # Reject collisions on case-insensitive consumer platforms as well.
    x, y = PurePosixPath(str(a).casefold()), PurePosixPath(str(b).casefold())
    return x.is_relative_to(y) or y.is_relative_to(x)


def _validate_project(repo, path, name, config):
    """Validate existing product configuration for either root layout."""
    profile = config.get("profile")
    if not isinstance(profile, str) or profile not in {"library", "catalog", "tool"}:
        raise ConfigError(f"unknown project profile: {name}")
    local_roots = config.get("roots")
    if not isinstance(local_roots, dict) or not local_roots:
        raise ConfigError(f"project roots must be a non-empty mapping: {name}")
    # A standalone root also declares shared repository roots.
    keys = set(local_roots) - {"modules", "output"} if path == PurePosixPath(".") else set(local_roots)
    if not keys:
        raise ConfigError(f"project roots must describe product paths: {name}")
    for key in keys:
        contained(repo, path / relative(local_roots[key]))
    build = mapping(contained(repo, path / "build.yml"))
    tasks = build.get("tasks")
    if not isinstance(tasks, list) or not tasks or not all(
            isinstance(task, str) and _ID.fullmatch(task) for task in tasks):
        raise ConfigError(f"invalid project task selection: {name}")
    return profile
