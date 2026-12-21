"""Read and validate repository configuration."""

import fnmatch
import tomllib
from pathlib import Path


def settings(root: Path) -> dict:
    path = root / "structure.toml"
    data = tomllib.loads(path.read_text()) if path.exists() else {}
    for section, key in (("guidance", "exclude"), ("binaries", "directories")):
        table = data.get(section, {})
        if not isinstance(table, dict):
            raise ValueError(f"{section} must be a table")
        values = table.get(key, [])
        if not isinstance(values, list) or any(
            not isinstance(p, str) or not p or Path(p).is_absolute() or ".." in Path(p).parts for p in values
        ):
            raise ValueError(f"{section}.{key} must be a list of repo-relative patterns")
    for section in ("skills", "mcp"):
        table = data.get(section, {})
        if not isinstance(table, dict):
            raise ValueError(f"{section} must be a table")
        if not isinstance(table.get("prefix", ""), str):
            raise ValueError(f"{section}.prefix must be a string")
    if not isinstance(data.get("guidance", {}).get("submodules", False), bool):
        raise ValueError("guidance.submodules must be a boolean")
    return data


def excluded(path: Path, patterns: list[str]) -> bool:
    return any(matches_directory(parent, pattern) for parent in (path, *path.parents) for pattern in patterns)


def matches_directory(path: Path, pattern: str) -> bool:
    """Match repo-relative glob components, with ** spanning zero or more directories."""
    parts = path.parts
    patterns = Path(pattern).parts

    def match(i: int, j: int) -> bool:
        if j == len(patterns):
            return i == len(parts)
        if patterns[j] == "**":
            return match(i, j + 1) or (i < len(parts) and match(i + 1, j))
        return i < len(parts) and fnmatch.fnmatchcase(parts[i], patterns[j]) and match(i + 1, j + 1)

    return match(0, 0)
