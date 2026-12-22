"""Infer guidance dependencies from Markdown without persisting a graph."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

from structure.config import settings
from structure.markdown import links, markdown_body, split_frontmatter


@dataclass
class Graph:
    errors: list[str] = field(default_factory=list)
    skills: dict[str, Path] = field(default_factory=dict)
    needs: dict[Path, dict[str, str]] = field(default_factory=dict)
    # Skills reached only through extra-skills-claude; never repeats a name in needs.
    claude_needs: dict[Path, dict[str, str]] = field(default_factory=dict)
    mcp: dict[str, dict] = field(default_factory=dict)
    mcp_needs: dict[Path, dict[str, str]] = field(default_factory=dict)
    pages: set[Path] = field(default_factory=set)
    dependencies: dict[Path, set[Path]] = field(default_factory=dict)


def analyze(root: Path, files: set[Path], known_names: set[str] | None = None) -> Graph:
    root = root.resolve()
    files = {p.relative_to(root) if p.is_absolute() else p for p in files}
    graph = Graph()
    prefix = mcp_prefix = ""
    try:
        config = settings(root)
        prefix = config.get("skills", {}).get("prefix", "")
        mcp_prefix = config.get("mcp", {}).get("prefix", "")
    except (ValueError, OSError) as e:
        graph.errors.append(f"structure.toml: {e}")

    visibility: dict[str, list[Path] | None] = {}
    design_visibility: dict[Path, list[Path] | None] = {}
    mcp_visibility: dict[str, list[Path] | None] = {}
    mcp_paths: dict[str, Path] = {}

    def allowed_paths(value: object, owner: Path | None, public: bool = True) -> list[Path] | None:
        """Permitted requesters; None means public. Omitted visibility permits the owner's guide and design."""
        if value is None:
            if owner is None:
                return []
            return [p for p in (owner / "AGENTS.md", owner / "DESIGN.md") if p in files]
        if value == "public":
            if not public:
                raise ValueError("a design cannot be public")
            return None
        if not isinstance(value, list) or any(
            not isinstance(p, str) or not p or Path(p).is_absolute() or ".." in Path(p).parts or str(Path(p)) != p
            for p in value
        ):
            raise ValueError("visibility must be public or a list of exact repo-relative guidance paths")
        return [Path(p) for p in value]

    for path in sorted(p for p in files if p.name == "SKILL.md"):
        try:
            text = (root / path).read_text()
            match = re.match(r"\A---\r?\n(.*?)^---[ \t]*\r?$", text, re.MULTILINE | re.DOTALL)
            meta = yaml.safe_load(match.group(1)) if match else None
            if not isinstance(meta, dict) or not isinstance(meta.get("name"), str) or not meta["name"]:
                raise ValueError("missing frontmatter name")
            name = meta["name"]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or name != path.parent.name:
                raise ValueError(
                    "skill name must match its directory and contain lowercase letters, digits and single hyphens"
                )
            if not isinstance(meta.get("description"), str) or not meta["description"].strip():
                raise ValueError("missing frontmatter description")
            if name in graph.skills:
                raise ValueError(f"duplicate skill name {name} (also {graph.skills[name] / 'SKILL.md'})")
            owner = path.parent.parent.parent if path.parent.parent.name == "skills" else None
            allowed = allowed_paths(meta.get("visibility"), owner)
            graph.skills[name] = path.parent
            visibility[name] = allowed
        except (OSError, ValueError, yaml.YAMLError) as e:
            graph.errors.append(f"{path}:1: {e}")

    # Front matter keys, each with its reference kind, label in errors, and known names.
    declarations = {
        "extra-skills": ("skill", "skill", graph.skills),
        "extra-skills-claude": ("claude", "skill", graph.skills),
        "extra-mcp": ("mcp", "MCP", graph.mcp),
    }

    # Nodes are instruction files, design files, and skill entry points.
    cache: dict[Path, list[tuple[str, str, int]]] = {}

    def references(path: Path) -> list[tuple[str, str, int]]:
        if path in cache:
            return cache[path]
        refs: list[tuple[str, str, int]] = []
        cache[path] = refs
        try:
            text = (root / path).read_text()
        except OSError as e:
            graph.errors.append(f"{path}: {e}")
            return refs
        # Parse actual Markdown so examples, escaped delimiters and code fences
        # cannot accidentally introduce dependencies. Blank frontmatter to keep
        # source coordinates stable without interpreting YAML as Markdown.
        tokens = MarkdownIt().parse(markdown_body(text))
        excluded: set[int] = set()
        boundaries_level = 0
        for index, token in enumerate(tokens):
            if token.type == "heading_open":
                title = tokens[index + 1].content
                level = int(token.tag[1:])
                if title == "Boundaries":
                    boundaries_level = level
                elif level <= boundaries_level:
                    boundaries_level = 0
            if path.name == "AGENTS.md" and boundaries_level and token.map:
                excluded.update(range(token.map[0] + 1, token.map[1] + 1))
            if token.type != "inline" or not token.map:
                continue
            cursor = 0
            for child in token.children or []:
                if child.type != "code_inline":
                    continue
                # Inline tokens span paragraphs; locate each code span within
                # that paragraph to preserve diagnostics on continuation lines.
                position = token.content.find(child.content, cursor)
                if position < 0:
                    position = cursor
                number = token.map[0] + 1 + token.content[:position].count("\n")
                cursor = position + len(child.content)
                if number in excluded:
                    continue
                name = child.content
                if name in graph.skills and not path.is_relative_to(graph.skills[name]):
                    refs.append(("skill", name, number))
                elif (
                    name not in graph.skills
                    and ((prefix and name.startswith(prefix)) or name in (known_names or set()))
                    and name != prefix
                    and re.fullmatch(r"[a-z0-9-]+", name)
                ):
                    graph.errors.append(f"{path}:{number}: unknown skill {name}")
        if path.name == "AGENTS.md":
            try:
                source, _ = split_frontmatter(text)
                if source is not None:
                    loader = yaml.SafeLoader(source)
                    try:
                        node = loader.get_single_node()
                        meta = loader.construct_document(node) if node is not None else None
                    finally:
                        loader.dispose()
                    if not isinstance(meta, dict) or not isinstance(node, yaml.MappingNode):
                        raise ValueError("front matter must be a mapping")
                    seen_keys = set()
                    for key, value in node.value:
                        if key.tag != "tag:yaml.org,2002:str" or key.value not in declarations:
                            continue
                        number = key.start_mark.line + 2
                        if key.value in seen_keys:
                            graph.errors.append(f"{path}:{number}: duplicate {key.value} declaration")
                            continue
                        seen_keys.add(key.value)
                        if not isinstance(value, yaml.SequenceNode):
                            graph.errors.append(f"{path}:{number}: {key.value} must be a list of nonempty names")
                            continue
                        kind, label, catalog = declarations[key.value]
                        for item in value.value:
                            number = item.start_mark.line + 2
                            if (
                                not isinstance(item, yaml.ScalarNode)
                                or item.tag != "tag:yaml.org,2002:str"
                                or not item.value.strip()
                            ):
                                graph.errors.append(f"{path}:{number}: {key.value} must be a list of nonempty names")
                            elif item.value not in catalog:
                                graph.errors.append(f"{path}:{number}: unknown {label} {item.value}")
                            else:
                                refs.append((kind, item.value, number))
            except yaml.YAMLError as e:
                mark = getattr(e, "problem_mark", None)
                number = mark.line + 2 if mark else 1
                graph.errors.append(f"{path}:{number}: malformed front matter: {e}")
            except ValueError as e:
                graph.errors.append(f"{path}:1: {e}")
        for number, dest, _fragment in links(path, text):
            if number in excluded:
                continue
            if dest == path:
                continue
            if dest.name == "AGENTS.md":
                graph.errors.append(f"{path}:{number}: link to guide {dest}: an AGENTS.md is never a dependency")
            elif dest.name == "DESIGN.md":
                if dest in files:
                    refs.append(("design", str(dest), number))
                else:
                    graph.errors.append(f"{path}:{number}: missing design {dest}")
            elif dest.name == "SKILL.md":
                name = dest.parent.name
                if name in graph.skills and graph.skills[name] == dest.parent:
                    if not path.is_relative_to(graph.skills[name]):
                        refs.append(("skill", name, number))
                else:
                    graph.errors.append(f"{path}:{number}: missing skill {dest}")
        return refs

    # Parse all skill Markdown, even unused skills, so invalid references surface.
    skill_docs = {
        name: sorted(p for p in files if p.suffix == ".md" and p.is_relative_to(directory))
        for name, directory in graph.skills.items()
    }
    graph.pages = {p for docs in skill_docs.values() for p in docs} | {
        p for p in files if p.name in ("AGENTS.md", "DESIGN.md")
    }
    for path in sorted(p for p in files if p.name == "DESIGN.md"):
        try:
            text = (root / path).read_text()
            match = re.match(r"\A---\r?\n(.*?)^---[ \t]*\r?$", text, re.MULTILINE | re.DOTALL)
            meta = yaml.safe_load(match.group(1)) if match else {}
            if not isinstance(meta, dict):
                raise ValueError("frontmatter must be a mapping")
            value = meta.get("visibility")
            if value is None:
                adjoining_guide = path.with_name("AGENTS.md")
                allowed = [adjoining_guide] if adjoining_guide in files else []
            else:
                allowed = allowed_paths(value, None, public=False)
            design_visibility[path] = allowed
        except (OSError, ValueError, yaml.YAMLError) as e:
            graph.errors.append(f"{path}:1: {e}")
            design_visibility[path] = None
    for path in sorted(p for p in files if p.parent.name == "mcp" and p.suffix == ".json"):
        try:
            name = path.stem
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
                raise ValueError("invalid MCP name")
            if mcp_prefix and not name.startswith(mcp_prefix):
                raise ValueError(f"MCP name must start with {mcp_prefix}")
            if name in graph.mcp:
                raise ValueError(f"duplicate MCP name {name}")
            spec = json.loads((root / path).read_text())
            if not isinstance(spec, dict):
                raise ValueError("MCP definition must be an object")
            allowed = allowed_paths(spec.pop("visibility", None), path.parent.parent)
            if spec.get("type") == "stdio" and "command" in spec:
                spec.pop("type")
            if "command" in spec:
                if (
                    set(spec) - {"command", "args", "env"}
                    or not isinstance(spec["command"], str)
                    or not spec["command"]
                    or (
                        "args" in spec
                        and (not isinstance(spec["args"], list) or any(not isinstance(x, str) for x in spec["args"]))
                    )
                    or (
                        "env" in spec
                        and (
                            not isinstance(spec["env"], dict)
                            or any(not isinstance(k, str) or not isinstance(v, str) for k, v in spec["env"].items())
                        )
                    )
                ):
                    raise ValueError("invalid stdio MCP definition")
            elif (
                set(spec) != {"url", "type"}
                or spec.get("type") != "http"
                or not isinstance(spec.get("url"), str)
                or not spec["url"].startswith(("http://", "https://"))
            ):
                raise ValueError("invalid remote MCP definition")
            graph.mcp[name] = spec
            mcp_visibility[name] = allowed
            mcp_paths[name] = path
        except (OSError, ValueError) as e:
            graph.errors.append(f"{path}:1: {e}")
    for owner, allowed in (
        [(graph.skills[n] / "SKILL.md", v) for n, v in visibility.items()]
        + list(design_visibility.items())
        + [(mcp_paths[n], v) for n, v in mcp_visibility.items()]
    ):
        if allowed is not None:
            for source in allowed:
                if source not in graph.pages:
                    graph.errors.append(f"{owner}: visibility path {source} is not a managed guidance file")
    for path in sorted(graph.pages):
        references(path)

    # Keep direct edges, including those of unused definitions, for graph queries.
    def direct_targets(docs: list[Path]) -> set[Path]:
        targets = set()
        for doc in docs:
            for kind, target, _line in references(doc):
                if kind in ("skill", "claude"):
                    targets.add(graph.skills[target] / "SKILL.md")
                elif kind == "mcp":
                    targets.add(mcp_paths[target])
                else:
                    targets.add(Path(target))
        return targets

    graph.dependencies = {
        path: direct_targets([path]) for path in graph.pages if path.name in ("AGENTS.md", "DESIGN.md")
    }
    graph.dependencies.update(
        {graph.skills[name] / "SKILL.md": direct_targets(docs) for name, docs in skill_docs.items()}
    )
    graph.dependencies.update({path: set() for path in mcp_paths.values()})

    reported: set[str] = set()
    cycles: set[frozenset[Path]] = set()

    def visit(
        path: Path,
        consumer: Path,
        chain: list[str],
        stack: list[Path],
        found: dict[str, str],
        seen: set[Path],
        collect_mcp: bool = True,
        claude: bool = False,
    ) -> None:
        if path in stack:
            msg = f"{chain[-1]}: dependency cycle: {' -> '.join(map(str, stack + [path]))}"
            cycle = frozenset(stack[stack.index(path) :])
            if cycle not in cycles:
                graph.errors.append(msg)
                cycles.add(cycle)
            return
        if path in seen:
            return
        seen.add(path)
        for kind, target, line in references(path):
            if kind == "claude":
                if not claude:
                    continue
                kind = "skill"
            location = f"{path}:{line}"
            next_chain = chain + [location]
            allowed = (
                design_visibility.get(Path(target))
                if kind == "design"
                else (mcp_visibility[target] if kind == "mcp" else visibility[target])
            )
            if allowed is not None and path not in allowed:
                msg = f"{location}: {path} may not depend on {kind} {target}; add {path} to its visibility"
                if msg not in reported:
                    graph.errors.append(msg)
                    reported.add(msg)
            if kind == "mcp":
                if collect_mcp:
                    graph.mcp_needs.setdefault(consumer, {}).setdefault(target, " -> ".join(next_chain + [target]))
                continue
            if kind == "design":
                visit(Path(target), consumer, next_chain, stack + [path], found, seen, collect_mcp)
                continue
            found.setdefault(target, " -> ".join(next_chain + [target]))
            for doc in skill_docs[target]:
                visit(doc, consumer, next_chain, stack + [path], found, seen, collect_mcp)

    for path in sorted(p for p in files if p.name == "AGENTS.md"):
        graph.needs[path.parent] = {}
        visit(path, path.parent, [], [], graph.needs[path.parent], set())
        everything: dict[str, str] = {}
        visit(path, path.parent, [], [], everything, set(), claude=True)
        graph.claude_needs[path.parent] = {
            name: reason for name, reason in everything.items() if name not in graph.needs[path.parent]
        }
    # Standalone designs are guidance too, even before another page links them.
    for path in sorted(p for p in files if p.name == "DESIGN.md"):
        visit(path, path.parent, [], [], {}, set(), False)
    # Check unused skills for cycles and direct visibility as well.
    for name, directory in graph.skills.items():
        for doc in skill_docs[name]:
            visit(doc, directory, [], [], {}, set(), False)
    return graph
