"""Render direct guidance dependencies and guide inheritance."""

from pathlib import Path

from structure.graph import Graph


def diagram(graph: Graph, folder: Path | None, format: str) -> str:
    guides = {path for path in graph.dependencies if path.name == "AGENTS.md"}
    inheritance = {}
    for guide in guides:
        for parent in guide.parent.parents:
            ancestor = parent / "AGENTS.md"
            if ancestor in guides:
                inheritance[guide] = ancestor
                break

    if folder is None:
        nodes = set(graph.dependencies)
    else:
        nodes = {guide for guide in guides if folder.is_relative_to(guide.parent)}
        pending = list(nodes)
        while pending:
            for target in graph.dependencies[pending.pop()] - nodes:
                nodes.add(target)
                pending.append(target)

    def depth(guide: Path) -> int:
        return 1 + depth(inheritance[guide]) if guide in inheritance else 0

    # PlantUML places an arrow's target one column further per extra dash. Give each guide
    # level a column, and start everything the guides depend on after the deepest one.
    depths = {guide: depth(guide) for guide in guides & nodes}
    deepest = max(depths.values(), default=0)

    ids = {path: f"n{index}" for index, path in enumerate(sorted(nodes))}
    lines = ["@startuml", "left to right direction"] if format == "plantuml" else ["flowchart LR"]
    for path, node in ids.items():
        label = str(path)
        if format == "plantuml":
            label = "".join(f"<U+{ord(c):04X}>" if c in '\\"<>' or ord(c) < 32 else c for c in label)
            lines.append(f'rectangle "{label}" as {node}')
        else:
            label = "".join(f"#{ord(c)};" if c in '#"&<>' or ord(c) < 32 else c for c in label)
            lines.append(f'    {node}["{label}"]')
    for source, node in ids.items():
        for target in sorted(graph.dependencies[source]):
            extra = deepest - depths.get(source, deepest) if format == "plantuml" else 0
            lines.append(f"{node} --{'-' * extra}> {ids[target]}")
        if source in inheritance:
            parent = ids[inheritance[source]]
            lines.append(
                f"{parent} <.. {node} : inherits" if format == "plantuml" else f"{node} -. inherits .-> {parent}"
            )
    if format == "plantuml":
        lines.append("@enduml")
    return "\n".join(lines)
