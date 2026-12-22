"""Reconcile the repository-local links used to deliver skills and tools."""

from __future__ import annotations

import json
import os
import posixpath
import stat
import tempfile
from pathlib import Path

from structure.config import excluded, matches_directory, settings


def reconcile(
    root: Path,
    files: set[Path],
    skills: dict[str, Path],
    needs: dict[Path, dict[str, str]],
    *,
    write: bool,
    claude_needs: dict[Path, dict[str, str]] | None = None,
    retain_missing: set[Path] | None = None,
) -> list[str]:
    """Reconcile generated links beneath ``root`` and return errors or drift.

    ``files``, skill directory values, and keys in ``needs`` are root-relative.
    A need maps a skill name to its explanation; the skill directory is looked
    up in ``skills``. ``claude_needs`` holds the additional skills only Claude
    Code gets. In check mode, every required addition, replacement, or
    removal is reported without changing the filesystem.
    """
    root = root.resolve()
    errors: list[str] = []

    def relative(path: Path, label: str) -> Path | None:
        if path.is_absolute() or ".." in path.parts or "\x00" in str(path):
            errors.append(f"{label} must be a safe path relative to the repository: {path}")
            return None
        return path

    def inside(path: Path) -> bool:
        try:
            path.resolve().relative_to(root)
            return True
        except (OSError, ValueError):
            return False

    def safe_source(rel: Path, label: str, *, allow_missing: bool = False) -> Path | None:
        current = root
        for part in rel.parts:
            current = current / part
            if current.is_symlink():
                errors.append(f"{label} traverses a symlink: {rel}")
                return None
        if not inside(root / rel) or (not allow_missing and not (root / rel).exists()):
            errors.append(f"{label} is missing or outside the repository: {rel}")
            return None
        return root / rel

    def safe_destination_parent(link: Path, *, create: bool) -> bool:
        try:
            rel_parent = link.parent.relative_to(root)
        except ValueError:
            errors.append(f"link destination is outside the repository: {link}")
            return False
        current = root
        for part in rel_parent.parts:
            current = current / part
            if current.is_symlink():
                errors.append(f"link destination traverses a symlink: {link.relative_to(root)}")
                return False
            if current.exists() and not current.is_dir():
                errors.append(f"link destination parent is not a directory: {current.relative_to(root)}")
                return False
        if not inside(link.parent):
            errors.append(f"link destination escapes the repository: {link.relative_to(root)}")
            return False
        if create:
            link.parent.mkdir(parents=True, exist_ok=True)
        return True

    desired: dict[Path, Path] = {}

    def want(link_path: Path, source_path: Path, label: str, *, allow_missing_source: bool = False) -> None:
        link_rel = relative(link_path, "link path")
        source_rel = relative(source_path, label)
        if link_rel is None or source_rel is None:
            return
        source = safe_source(source_rel, label, allow_missing=allow_missing_source)
        if source is None:
            return
        link = root / link_rel
        if link == source:
            return
        if not inside(link.parent):
            errors.append(f"link destination escapes the repository: {link_rel}")
            return
        previous = desired.get(link)
        if previous is not None and previous != source:
            errors.append(f"multiple sources claim the same link: {link_rel}")
            return
        desired[link] = source

    # Every handwritten guide gets its Claude sibling link.
    guide_folders = {
        path.parent for item in files if (path := relative(item, "file path")) is not None and path.name == "AGENTS.md"
    }
    for folder in guide_folders:
        want(folder / "CLAUDE.md", folder / "AGENTS.md", "guide")

    # Deliver only the skills declared as needed in each guided folder. Claude Code
    # shares the common folder unless it needs skills the other harnesses must not see.
    claude_needs = claude_needs or {}
    for folder_raw in needs.keys() | claude_needs.keys():
        folder = relative(folder_raw, "needs folder")
        if folder is None:
            continue
        shared, claude_only = needs.get(folder_raw, {}), claude_needs.get(folder_raw, {})
        for name in {**shared, **claude_only}:
            skill_rel = skills.get(name)
            if skill_rel is None:
                errors.append(f"{folder}: unknown skill {name!r}")
                continue
            skill_rel = relative(skill_rel, f"skill {name!r}")
            if skill_rel is None:
                continue
            if name in shared:
                want(folder / ".agents" / "skills" / name, skill_rel, f"skill {name!r}")
            if claude_only:
                want(folder / ".claude" / "skills" / name, skill_rel, f"skill {name!r}")
        if shared and not claude_only:
            want(
                folder / ".claude" / "skills",
                folder / ".agents/skills",
                "Claude skills directory",
                allow_missing_source=True,
            )

    # Configured directories expose their direct executable children.
    config = settings(root)
    patterns = config.get("binaries", {}).get("directories", [])
    if not isinstance(patterns, list) or any(not isinstance(p, str) for p in patterns):
        return errors + ["binaries.directories must be a list of patterns"]
    for tool in files:
        if not any(matches_directory(tool.parent, pattern) for pattern in patterns):
            continue
        try:
            mode = (root / tool).stat().st_mode
        except OSError:
            continue
        if stat.S_ISREG(mode) and mode & 0o111:
            want(Path(".agents/bin") / tool.name, tool, "tool")

    # Ownership is explicit: never infer it from names or scan ignored folders.
    manifest = root / ".structure-links.json"
    owned: dict[str, str] = {}
    if manifest.is_symlink():
        return errors + ["refusing symlink ownership record: .structure-links.json"]
    if manifest.exists():
        try:
            value = json.loads(manifest.read_text())
            if not isinstance(value, dict):
                raise ValueError("expected a map of relative link paths to targets")
            for key, target in value.items():
                if not isinstance(key, str) or not isinstance(target, str):
                    raise ValueError("link paths and targets must be strings")
                path = Path(key)
                parts = path.parts
                generated = (
                    path.name == "CLAUDE.md"
                    or (len(parts) >= 3 and parts[-3:-1] in ((".agents", "skills"), (".claude", "skills")))
                    or (len(parts) >= 2 and parts[-2:] == (".claude", "skills"))
                    or (len(parts) == 3 and parts[:2] == (".agents", "bin"))
                )
                resolved = Path(posixpath.normpath(str(path.parent / target)))
                if (
                    not generated
                    or not key
                    or str(path) != key
                    or path.is_absolute()
                    or ".." in parts
                    or "\x00" in key
                    or not target
                    or Path(target).is_absolute()
                    or "\x00" in target
                    or resolved.is_absolute()
                    or ".." in resolved.parts
                ):
                    raise ValueError(f"invalid generated link record: {key!r}")
            owned = value
        except (OSError, ValueError) as exc:
            return errors + [f".structure-links.json: {exc}"]
    updated = dict(owned)
    exclusions = config.get("guidance", {}).get("exclude", [])
    stale = {root / path for path in owned if not excluded(Path(path), exclusions)} - desired.keys()
    managed_folders = {parent for path in files for parent in (path.parent, *path.parent.parents)}
    discovery = {folder / name / "skills" for folder in managed_folders for name in (".agents", ".claude")}
    discovery.add(Path(".agents/bin"))
    for folder in managed_folders:
        link = root / folder / ".claude/skills"
        if link.is_symlink() and link not in desired and str(link.relative_to(root)) not in owned:
            errors.append(f"unowned discovery link: {link.relative_to(root)}")
    for directory in discovery:
        absolute = root / directory
        if absolute.is_dir() and not absolute.is_symlink():
            for child in absolute.iterdir():
                if child.is_symlink() and child not in desired and str(child.relative_to(root)) not in owned:
                    errors.append(f"unowned discovery link: {child.relative_to(root)}")

    def report_or_link(link: Path, source: Path) -> None:
        link_rel = link.relative_to(root)
        if not write and (link.parent in stale or any(old.parent == link for old in stale)):
            errors.append(f"link is missing or out of date: {link_rel}")
            return
        if not safe_destination_parent(link, create=write):
            return
        relative_target = os.path.relpath(source, start=link.parent)
        if link.is_symlink():
            try:
                actual = os.readlink(link)
                if actual == relative_target:
                    # Exact matches safely adopt links from clones/older versions.
                    updated[str(link_rel)] = relative_target
                    return
                if owned.get(str(link_rel)) != actual:
                    errors.append(f"refusing to replace an unowned or modified link: {link_rel}")
                    return
            except OSError as exc:
                errors.append(f"cannot read link {link_rel}: {exc}")
                return
        elif link.exists():
            errors.append(f"refusing to replace a real file at {link_rel}")
            return
        if not write:
            errors.append(f"link is missing or out of date: {link_rel}")
            return
        if link.is_symlink():
            link.unlink()
        link.symlink_to(relative_target)
        updated[str(link_rel)] = relative_target

    # Remove first: .claude/skills can change between a link and a folder of links.
    for link in sorted(stale, key=str):
        try:
            link_rel = link.relative_to(root)
            if not safe_destination_parent(link, create=False):
                continue
            if not link.is_symlink():
                if link.exists():
                    errors.append(f"refusing to remove a modified owned link: {link_rel}")
                    continue
                if link_rel not in (retain_missing or set()):
                    updated.pop(str(link_rel), None)
                continue
            if os.readlink(link) != owned[str(link_rel)]:
                errors.append(f"refusing to remove a modified owned link: {link_rel}")
                continue
            if write:
                link.unlink()
                if link.parent in desired and not any(link.parent.iterdir()):
                    link.parent.rmdir()  # .claude/skills goes back to being a link
                if link_rel not in (retain_missing or set()):
                    updated.pop(str(link_rel), None)
            else:
                errors.append(f"stale generated link: {link_rel}")

        except OSError as exc:
            errors.append(f"cannot remove {link.relative_to(root)}: {exc}")

    for link, source in sorted(desired.items(), key=lambda item: str(item[0])):
        try:
            report_or_link(link, source)
        except OSError as exc:
            errors.append(f"cannot reconcile {link.relative_to(root)}: {exc}")

    if write and (updated or manifest.exists()):
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=root, prefix=".structure-links-", delete=False) as stream:
                temporary = stream.name
                stream.write(json.dumps(updated, indent=2, sort_keys=True) + "\n")
            os.replace(temporary, manifest)
        except OSError as exc:
            errors.append(f"cannot save .structure-links.json: {exc}")
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)
    return errors
