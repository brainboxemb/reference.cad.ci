"""Order owner-defined work without owning its inventory or selection policy."""

from graphlib import CycleError, TopologicalSorter
from heapq import heappop, heappush

from .roots import ConfigError


def prerequisite_order(needs, selected, *, requested_order=False):
    """Expand upstream, using declaration or explicit request priority."""
    graph, ordered = _validate(needs)
    included = _selection(graph, selected)
    if type(requested_order) is not bool:
        raise ConfigError("invalid prerequisite ordering request")
    if requested_order:
        return _requested_order(graph, selected)
    pending = list(included)
    while pending:
        for dependency in graph[pending.pop()]:
            if dependency not in included:
                included.add(dependency)
                pending.append(dependency)
    return tuple(name for name in ordered if name in included)


def dependent_order(needs, changed):
    """Expand explicit impact seeds downstream, without adding upstream work."""
    graph, ordered = _validate(needs)
    impacted = _expand_downstream(graph, ordered, _selection(graph, changed), set(graph))
    return tuple(name for name in ordered if name in impacted)


def affected_selection(needs, selected, *, propagate=None, enabled=None):
    """Expand owner-selected work over exported impact, in declaration order.

    Direct selection does not imply propagation when explicit seeds are given.
    Only enabled owners may be added automatically. Explicit selection is
    preserved even for a disabled owner.
    """
    graph, ordered = _validate(needs)
    direct = _selection(graph, selected)
    seeds = set(direct) if propagate is None else _selection(graph, propagate)
    if not seeds <= direct:
        raise ConfigError("downstream impact seeds must be selected owners")
    eligible = set(graph) if enabled is None else _selection(graph, enabled)
    impacted = _expand_downstream(graph, ordered, seeds, eligible)
    return tuple(name for name in graph if name in direct or name in impacted)


def _expand_downstream(graph, ordered, seeds, enabled):
    for name in ordered:
        if name in enabled and any(dependency in seeds for dependency in graph[name]):
            seeds.add(name)
    return seeds


def _validate(needs):
    if not isinstance(needs, dict):
        raise ConfigError("dependency graph must be a mapping")
    graph = {}
    for name, required in needs.items():
        if (not isinstance(name, str) or not name
                or not isinstance(required, (list, tuple))
                or not all(isinstance(item, str) and item for item in required)
                or len(set(required)) != len(required)):
            raise ConfigError(f"invalid dependency declaration: {name!r}")
        graph[name] = tuple(required)
    for name, required in graph.items():
        if any(item not in graph for item in required):
            raise ConfigError(f"unknown prerequisite: {name}")
    sorter = TopologicalSorter(graph)
    try:
        sorter.prepare()
    except CycleError as exc:
        raise ConfigError("cyclic dependency graph") from exc
    position = {name: index for index, name in enumerate(graph)}
    ready = []
    ordered = []
    while sorter.is_active():
        for name in sorter.get_ready():
            heappush(ready, (position[name], name))
        _, name = heappop(ready)
        ordered.append(name)
        sorter.done(name)
    return graph, ordered


def _selection(graph, selected):
    if (not isinstance(selected, (list, tuple))
            or not all(isinstance(name, str) and name in graph for name in selected)
            or len(set(selected)) != len(selected)):
        raise ConfigError("invalid or unknown dependency selection")
    return set(selected)

def _requested_order(graph, selected):
    """Preserve the Rust controllers' prerequisite-first request traversal."""
    completed = set()
    ordered = []
    for name in selected:
        pending = [(name, False)]
        while pending:
            item, expanded = pending.pop()
            if item in completed:
                continue
            if expanded:
                completed.add(item)
                ordered.append(item)
            else:
                pending.append((item, True))
                pending.extend((required, False) for required in reversed(graph[item]))
    return tuple(ordered)
