"""Shared profile and runner selection from the existing Rust controllers."""

import platform

from .dependencies import prerequisite_order
from .roots import ConfigError


_RUNNERS = {"linux": "ubuntu-latest", "windows": "windows-latest",
            "macos": "macos-latest"}
_SYSTEMS = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}


def ci_profile(config, requested="", extended=False):
    """Choose the owner-defined ordinary or mandatory extended profile."""
    if not isinstance(requested, str) or type(extended) is not bool:
        raise ConfigError("invalid profile request")
    if extended:
        if requested:
            raise ConfigError("An extended build cannot override the configured profile")
        name = config.get("extended_profile")
    else:
        name = requested or config.get("selected_profile")
    _profile(config, name)
    return name


def secondary_runners(config, profile):
    """Return additional runner labels; the owner schedules the Linux primary."""
    spec = _profile(config, profile)
    platforms = _platforms(spec)
    if len(platforms) > 1:
        _secondary(config, spec)
    return [_RUNNERS[name] for name in platforms[1:]]


def dispatch_profile(config, requested="", target=""):
    """Resolve a profile for an explicit runner and verify the actual host."""
    name = ci_profile(config, requested)
    if not isinstance(target, str):
        raise ConfigError("invalid runner request")
    spec = _profile(config, name)
    platforms = _platforms(spec)
    if not target:
        return name
    selected = next((key for key, label in _RUNNERS.items() if label == target), None)
    if selected is None:
        raise ConfigError(f"Unknown runner: {target}")
    actual = _SYSTEMS.get(platform.system())
    if actual != selected:
        raise ConfigError(f"Runner mismatch: requested {selected}, got {actual}")
    if selected == "linux":
        return name
    if selected in platforms:
        return _secondary(config, spec)
    # A directly selected secondary profile is valid for a compatible parent.
    for parent in config["profiles"].values():
        if isinstance(parent, dict) and parent.get("secondary_profile") == name:
            if selected in _platforms(parent) and _secondary(config, parent) == name:
                return name
    raise ConfigError(f"Profile {name} does not support {selected}")


def profile_actions(config, profile):
    """Resolve the selected product action list in existing request order."""
    selected = _profile(config, profile).get("actions")
    actions = config.get("actions")
    if not isinstance(actions, dict) or not all(isinstance(spec, dict) for spec in actions.values()):
        raise ConfigError("invalid action declarations")
    needs = {name: spec.get("needs") for name, spec in actions.items()}
    return list(prerequisite_order(needs, selected, requested_order=True))


def _profile(config, name):
    profiles = config.get("profiles")
    if (not isinstance(profiles, dict) or not isinstance(name, str) or not name
            or not isinstance(profiles.get(name), dict)):
        raise ConfigError(f"Unknown or missing profile: {name}")
    return profiles[name]


def _platforms(spec):
    platforms = spec.get("platforms")
    if (not isinstance(platforms, list) or not platforms or platforms[0] != "linux"
            or not all(isinstance(name, str) and name in _RUNNERS for name in platforms)
            or len(set(platforms)) != len(platforms)):
        raise ConfigError("Invalid platforms; Linux must be first")
    return platforms


def _secondary(config, spec):
    name = spec.get("secondary_profile")
    if _platforms(_profile(config, name)) != ["linux"]:
        raise ConfigError("Invalid secondary profile: expected Linux-only declaration")
    return name
