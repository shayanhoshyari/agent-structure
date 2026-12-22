"""Repository-local command line interface; checks always inspect the working tree."""

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import yaml

from structure.config import excluded, settings
from structure.diagram import diagram
from structure.graph import Graph, analyze
from structure.links import reconcile
from structure.mcp import reconcile_mcp


def git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], env=env).decode()


def working_files(root: Path, *, env: dict[str, str] | None = None) -> set[Path]:
    """Include tracked and unignored files, excluding generated symlink trees."""
    candidates = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", env=env)
    result = set()
    for name in candidates.split("\0"):
        if not name:
            continue
        path = Path(name)
        absolute = root / path
        if absolute.is_file() and not any(p.is_symlink() for p in [absolute, *absolute.parents] if p != root.parent):
            result.add(path)
    return result


def submodule_files(root: Path, config_root: Path) -> set[Path]:
    """Use the parent's index and configuration, but each child's working tree."""
    config = settings(config_root).get("guidance", {})
    if not config.get("submodules", False):
        return set()
    patterns = config.get("exclude", [])
    # Git hooks export repository-local variables, including GIT_INDEX_FILE.
    # Keep these for the parent's index, but never pass them to another repo.
    local_vars = git(root, "rev-parse", "--local-env-vars").splitlines()
    child_env = {key: value for key, value in os.environ.items() if key not in local_vars}
    files = set()
    for entry in git(root, "ls-files", "--stage", "-z").split("\0"):
        if not entry:
            continue
        metadata, name = entry.split("\t", 1)
        mode, _, stage = metadata.split()
        path = Path(name)
        if mode != "160000" or excluded(path, patterns):
            continue
        if stage != "0":
            raise ValueError(f"unmerged submodule: {path}")
        child = root / path
        if any(parent.is_symlink() for parent in (child, *child.parents) if parent != root.parent):
            raise ValueError(f"submodule path traverses a symlink: {path}")
        if not (child / ".git").exists():
            raise ValueError(
                f"submodule is not initialized: {path}; run git submodule update --init -- {shlex.quote(name)}"
            )
        files.update(path / source for source in working_files(child, env=child_env))
    return {path for path in files if not excluded(path, patterns)}


def filter_excluded(root: Path, files: set[Path]) -> set[Path]:
    patterns = settings(root).get("guidance", {}).get("exclude", [])
    return {path for path in files if not excluded(path, patterns)}


def reconcile_outputs(
    root: Path, files: set[Path], graph: Graph, *, write: bool, retain_missing: set[Path] | None = None
) -> list[str]:
    errors = reconcile(
        root,
        files,
        graph.skills,
        graph.needs,
        claude_needs=graph.claude_needs,
        write=write,
        retain_missing=retain_missing,
    )
    errors.extend(reconcile_mcp(root, files, graph.mcp, graph.mcp_needs, write=write))
    return errors


def sizes(root: Path, guides: list[Path], skills: dict[str, Path]) -> str:
    """Tabulate guidance bytes; tokens are estimated at 4 bytes per token."""

    def row(size: int, label: str) -> str:
        return f"{size:>8} B {-(-size // 4):>7} tok  {label}\n"

    always = [(len((root / g).read_bytes()), f"guide {g}") for g in guides]
    on_use = []
    for name, directory in sorted(skills.items()):
        text = (root / directory / "SKILL.md").read_text()
        match = re.match(r"\A---\r?\n(.*?)^---[ \t]*\r?$", text, re.MULTILINE | re.DOTALL)
        meta = yaml.safe_load(match.group(1)) if match else {}
        always.append((len(f"{name}: {meta.get('description', '')}".encode()), f"skill list: {name}"))
        on_use.append((len(text.encode()), f"{directory / 'SKILL.md'}"))
    out = "Loaded every session\n"
    out += "".join(row(size, label) for size, label in always)
    out += row(sum(size for size, _ in always), "total") + "\nLoaded when the skill is used\n"
    out += "".join(row(size, label) for size, label in on_use)
    return out + row(sum(size for size, _ in on_use), "total if all used")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "sync", "hook", "install-hook"):
        commands.add_parser(command)
    context = commands.add_parser("context")
    context.add_argument("folder", nargs="?", default=None, help="repo-relative folder (default: current directory)")
    context.add_argument("--sizes", action="store_true", help="report the bytes and estimated tokens instead")
    why = commands.add_parser("why")
    why.add_argument("folder")
    why.add_argument("dependency")
    graph_command = commands.add_parser("graph")
    graph_command.add_argument("folder", nargs="?", help="repo-relative folder (default: whole repository)")
    graph_command.add_argument("--format", choices=("plantuml", "mermaid"), default="plantuml")
    graph_command.add_argument("-o", "--output", type=Path, help="Markdown file (default: repo tmp/structure-graph.md)")
    args = parser.parse_args()
    try:
        root = Path(git(args.root, "rev-parse", "--show-toplevel").strip())
        if args.command == "install-hook":
            command = shlex.quote(sys.executable) + " -m structure.cli"
            header = "#!/bin/sh\n# Installed by structure\n"
            hooks = {}
            for name in ("pre-commit", "post-checkout", "post-merge", "post-rewrite"):
                hook = root / git(root, "rev-parse", "--git-path", f"hooks/{name}").strip()
                if name == "pre-commit":
                    body = header + f"exec {command} hook\n"
                else:
                    body = header + ("cat >/dev/null\n" if name == "post-rewrite" else "")
                    body += (
                        f"{command} sync && exit 0\n"
                        "echo 'Guidance sync failed. Fix the diagnostics and retry structure sync.' >&2\n"
                        "exit 0\n"
                    )
                if hook.is_symlink() or (hook.exists() and hook.read_text() != body):
                    raise ValueError(f"refusing to replace existing hook: {hook}")
                hooks[hook] = body
            for hook, body in hooks.items():
                hook.parent.mkdir(parents=True, exist_ok=True)
                hook.write_text(body)
                hook.chmod(0o755)
            return 0
        files = filter_excluded(root, working_files(root) | submodule_files(root, root))
        graph = analyze(root, files)
        if args.command in ("context", "why", "graph"):
            requested = (
                root / args.folder if args.folder is not None else (root if args.command == "graph" else Path.cwd())
            )
            resolved = requested.resolve()
            try:
                folder = resolved.relative_to(root)
            except ValueError:
                raise ValueError("folder must be within the repository") from None
            if not resolved.is_dir():
                raise ValueError(f"folder does not exist: {requested}")
            if args.command == "graph":
                for error in graph.errors:
                    print(error, file=sys.stderr)
                if graph.errors:
                    return 1
                output = args.output or root / "tmp/structure-graph.md"
                if output.suffix.lower() != ".md":
                    raise ValueError("graph output must be a Markdown (.md) file")
                source = diagram(graph, folder if args.folder is not None else None, args.format)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(f"```{args.format}\n{source}\n```\n", encoding="utf-8")
                print(output.resolve())
                return 0
            shared = {}
            needs = {}
            mcp_needs = {}
            for ancestor in reversed([folder, *folder.parents]):
                shared.update(graph.needs.get(ancestor, {}))
                needs.update(graph.claude_needs.get(ancestor, {}))
                mcp_needs.update(graph.mcp_needs.get(ancestor, {}))
            needs.update(shared)
            if args.command == "why":
                name = args.dependency
                if name in needs and name in mcp_needs:
                    raise ValueError(f"{name} names both a skill and MCP server; use skill:{name} or mcp:{name}")
                if name.startswith("skill:"):
                    reason = needs.get(name.removeprefix("skill:"))
                elif name.startswith("mcp:"):
                    reason = mcp_needs.get(name.removeprefix("mcp:"))
                else:
                    reason = needs.get(name) or mcp_needs.get(name)
                if reason is None:
                    raise ValueError(f"{args.folder} does not depend on {name}")
                print(reason)
            elif args.sizes:
                guides = [a / "AGENTS.md" for a in reversed([folder, *folder.parents]) if a / "AGENTS.md" in files]
                print(sizes(root, guides, {name: graph.skills[name] for name in needs}), end="")
            else:
                for ancestor in reversed([folder, *folder.parents]):
                    guide = ancestor / "AGENTS.md"
                    if guide in files:
                        print(f"guide: {guide}")
                for name, reason in sorted(needs.items()):
                    print(f"{'' if name in shared else 'claude: '}{name}: {reason}")
                for name, reason in sorted(mcp_needs.items()):
                    print(f"mcp: {name}: {reason}")
            errors = graph.errors
        else:
            from structure.markdown import check

            errors = graph.errors + check(root, files, graph.pages)
            if not errors:
                errors += reconcile_outputs(
                    root,
                    files,
                    graph,
                    write=args.command != "check",
                    retain_missing={Path(name) for name in git(root, "ls-files", "-z").split("\0") if name},
                )
        if args.command == "hook" and not errors:
            # Export exactly what Git will commit, preserving symlinks and modes.
            # Untracked and unstaged dependencies cannot satisfy this validation.
            with tempfile.TemporaryDirectory(prefix="structure-index-") as temporary:
                snapshot = Path(temporary).resolve()
                git(root, "checkout-index", "--all", f"--prefix={snapshot}/")
                indexed = {Path(name) for name in git(root, "ls-files", "-z").split("\0") if name}
                for local_state in (Path(".structure-links.json"), Path(".structure-mcp.json")):
                    if local_state in indexed:
                        (snapshot / local_state).unlink()
                        errors.append(f"{local_state} is local state; remove it from the index and ignore it")
                source_files = {
                    path
                    for path in indexed
                    if (snapshot / path).is_file()
                    and not any(
                        parent.is_symlink()
                        for parent in [snapshot / path, *(snapshot / path).parents]
                        if parent != snapshot.parent
                    )
                }
                # Only direct submodules selected by the parent index and staged
                # config participate. Their files deliberately come from disk.
                child_files = submodule_files(root, snapshot)
                for path in child_files:
                    destination = snapshot / path
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(root / path, destination)
                source_files.update(child_files)
                known_names = set(graph.skills)
                # Deleted skills remain known through HEAD even without a prefix.
                head = subprocess.run(
                    ["git", "-C", str(root), "ls-tree", "-r", "--name-only", "-z", "HEAD"],
                    capture_output=True,
                    text=True,
                )
                head_config = subprocess.run(
                    ["git", "-C", str(root), "show", "HEAD:structure.toml"],
                    capture_output=True,
                    text=True,
                )
                try:
                    head_patterns = tomllib.loads(head_config.stdout).get("guidance", {}).get("exclude", [])
                except (ValueError, AttributeError):
                    head_patterns = []
                if not isinstance(head_patterns, list) or any(not isinstance(p, str) for p in head_patterns):
                    head_patterns = []
                staged_patterns = settings(snapshot).get("guidance", {}).get("exclude", [])
                for name in head.stdout.split("\0"):
                    path = Path(name)
                    if path.name == "SKILL.md" and not (
                        excluded(path, head_patterns) and excluded(path, staged_patterns)
                    ):
                        known_names.add(path.parent.name)
                source_files = filter_excluded(snapshot, source_files)
                staged_graph = analyze(snapshot, source_files, known_names)
                errors += staged_graph.errors
                errors += check(snapshot, source_files, staged_graph.pages)
                if not errors:
                    errors += reconcile_outputs(snapshot, source_files, staged_graph, write=True)

                if errors:
                    errors.insert(
                        0,
                        "Git index validation failed; stage the missing sources:",
                    )
        for error in errors:
            print(error, file=sys.stderr)
        return int(bool(errors))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
