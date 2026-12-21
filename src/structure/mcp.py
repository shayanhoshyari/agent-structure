"""Reconcile repository-local MCP server configurations."""

import json
import os
import stat
import tempfile
from pathlib import Path

import tomlkit

from structure.config import excluded, matches_directory, settings


def write_config(path: Path, content: str | None, mode: int | None) -> None:
    if content is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
        if mode is not None:
            temp.chmod(mode)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def reconcile_mcp(
    root: Path, files: set[Path], mcp: dict[str, dict], mcp_needs: dict[Path, dict[str, str]], *, write: bool
) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    config = settings(root)
    patterns = config.get("binaries", {}).get("directories", [])
    exclusions = config.get("guidance", {}).get("exclude", [])
    if not isinstance(patterns, list) or any(not isinstance(p, str) for p in patterns):
        return ["binaries.directories must be a list of patterns"]
    binaries: dict[str, Path] = {}
    for path in sorted(files):
        if any(matches_directory(path.parent, pattern) for pattern in patterns):
            try:
                mode = (root / path).stat().st_mode
                if stat.S_ISREG(mode) and mode & 0o111:
                    if path.name in binaries:
                        errors.append(f"duplicate binary {path.name}")
                    binaries[path.name] = path
            except OSError:
                pass
    record = root / ".structure-mcp.json"
    if record.is_symlink():
        return errors + ["refusing symlink ownership record: .structure-mcp.json"]
    try:
        owned = json.loads(record.read_text()) if record.exists() else {}
        if not isinstance(owned, dict):
            raise ValueError("expected a mapping")
        for key, value in owned.items():
            path = Path(key)
            if (
                not key
                or path.is_absolute()
                or ".." in path.parts
                or str(path) != key
                or not (
                    path.name == ".mcp.json"
                    or path.parts[-2:] in ((".codex", "config.toml"), (".agents", "mcp_config.json"))
                )
                or not isinstance(value, dict)
                or not isinstance(value.get("created"), bool)
                or not isinstance(value.get("servers"), dict)
            ):
                raise ValueError(f"invalid ownership entry {key!r}")
    except (OSError, ValueError, TypeError) as exc:
        return errors + [f".structure-mcp.json: {exc}"]

    desired: dict[str, dict[str, dict]] = {}
    for folder, names in mcp_needs.items():
        if folder.is_absolute() or ".." in folder.parts or excluded(folder, exclusions):
            continue
        for name in names:
            if name not in mcp:
                errors.append(f"{folder}: unknown MCP {name}")
                continue
            spec = dict(mcp[name])
            command = spec.get("command")
            if command in binaries:
                spec["command"] = str(root / binaries[command])
            claude = dict(spec)
            if "command" in claude:
                claude["type"] = "stdio"
            codex = {k: v for k, v in spec.items() if k != "type"}
            agy = {k: v for k, v in spec.items() if k != "type"}
            if "url" in agy:
                agy["serverUrl"] = agy.pop("url")
            for path, value in (
                (folder / ".mcp.json", claude),
                (folder / ".codex/config.toml", codex),
                (folder / ".agents/mcp_config.json", agy),
            ):
                desired.setdefault(str(path), {})[name] = value
    updated = dict(owned)
    changes: dict[Path, tuple[str | None, str | None, int | None]] = {}
    managed_folders = {parent for path in files for parent in path.parents}
    existing_paths = set()
    for folder in managed_folders:
        for suffix in (".mcp.json", ".codex/config.toml", ".agents/mcp_config.json"):
            relative = folder / suffix
            actual = root / relative
            if actual.exists() or actual.is_symlink():
                existing_paths.add(str(relative))
    for key in sorted(set(desired) | set(owned) | existing_paths):
        path = Path(key)
        if excluded(path, exclusions):
            continue
        dest = root / path
        current = root
        unsafe = False
        for part in path.parts:
            current /= part
            if current.is_symlink():
                errors.append(f"refusing symlink configuration path: {path}")
                unsafe = True
                break
        if unsafe:
            continue
        old = owned.get(key, {"created": False, "servers": {}})
        try:
            exists = dest.exists()
            raw = dest.read_text() if exists else ""
            toml = path.name == "config.toml"
            doc = tomlkit.parse(raw) if toml else (json.loads(raw) if raw else {})
            if not isinstance(doc, dict):
                raise ValueError("configuration must be an object")
            table_name = "mcp_servers" if toml else "mcpServers"
            table = doc.get(table_name, {})
            if not isinstance(table, dict):
                raise ValueError(f"{table_name} must be an object")
            previous = old["servers"]
            wanted = desired.get(key, {})
            conflict = False
            for name in set(previous) | set(wanted):
                actual = table.get(name)
                if name in previous and name in table and actual != previous[name]:
                    errors.append(f"modified owned MCP entry: {path}: {name}")
                    conflict = True
                elif name not in previous and name in table and actual != wanted[name]:
                    errors.append(f"conflicting unowned MCP entry: {path}: {name}")
                    conflict = True
            for name in set(table) & set(mcp) - set(previous) - set(wanted):
                errors.append(f"unowned canonical MCP entry: {path}: {name}")
                conflict = True
            if conflict:
                continue
            before = dict(table)
            for name in previous.keys() - wanted.keys():
                table.pop(name, None)
            for name, value in wanted.items():
                if table.get(name) != value:
                    table[name] = value
            if table and table_name not in doc:
                doc[table_name] = table
            elif not table and table_name in doc:
                doc.pop(table_name)
            created = old["created"] or not exists
            if wanted:
                updated[key] = {"created": created, "servers": wanted}
            else:
                updated.pop(key, None)
            if exists and before == dict(table):
                new = raw
            else:
                rendered = tomlkit.dumps(doc) if toml else json.dumps(doc, indent=2) + "\n"
                preserve_comments = toml and bool(rendered.strip())
                new = rendered if doc or not created or preserve_comments else None
            if not exists and new is None:
                continue
            if new != (raw if exists else None):
                changes[dest] = (raw if exists else None, new, stat.S_IMODE(dest.stat().st_mode) if exists else None)
        except (OSError, ValueError, TypeError) as exc:
            errors.append(f"{path}: {exc}")
    if errors:
        return errors
    if updated != owned:
        original = record.read_text() if record.exists() else None
        mode = stat.S_IMODE(record.stat().st_mode) if record.exists() else None
        changes[record] = (original, json.dumps(updated, indent=2, sort_keys=True) + "\n", mode)
    if not write:
        return [f"MCP configuration is out of date: {p.relative_to(root)}" for p in changes]

    applied = []
    try:
        for path, (original, content, mode) in changes.items():
            if path.is_symlink() or (path.read_text() if path.exists() else None) != original:
                raise OSError(f"{path.relative_to(root)} changed during sync")
            write_config(path, content, mode)
            applied.append(path)
    except (OSError, ValueError) as exc:
        errors.append(f"MCP reconciliation failed: {exc}")
        for path in reversed(applied):
            original, content, mode = changes[path]
            try:
                if path.is_symlink() or (path.read_text() if path.exists() else None) != content:
                    raise OSError("file changed during sync")
                write_config(path, original, mode)
            except (OSError, ValueError) as rollback_error:
                errors.append(f"could not restore {path.relative_to(root)}: {rollback_error}")
    return errors
