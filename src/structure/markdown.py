"""Markdown references and checks, restricted to guidance rather than content pages."""

import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

_PARSER = MarkdownIt()


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """Return YAML and Markdown with the original body line numbers."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip(" \t\r\n") != "---":
        return None, text
    for index, line in enumerate(lines[1:], 1):
        if line.rstrip(" \t\r\n") == "---":
            return "".join(lines[1:index]), "\n" * (index + 1) + "".join(lines[index + 1 :])
    raise ValueError("unclosed front matter")


def markdown_body(text: str) -> str:
    try:
        return split_frontmatter(text)[1]
    except ValueError:
        return ""  # The guidance graph reports malformed front matter.


def links(path: Path, text: str) -> list[tuple[int, Path, str]]:
    """Return local references, including reference-style links, outside code blocks."""
    result = []
    for token in _PARSER.parse(markdown_body(text)):
        if token.type != "inline":
            continue
        for child in token.children or []:
            if child.type not in ("link_open", "image"):
                continue
            raw = child.attrGet("href" if child.type == "link_open" else "src") or ""
            try:
                url = urlsplit(str(raw))
            except ValueError:
                continue
            if url.scheme or url.netloc:
                continue
            dest = unquote(url.path)
            target = path if not dest else Path(posixpath.normpath(str(path.parent / dest)))
            result.append(((token.map or [0])[0] + 1, target, unquote(url.fragment)))
    return result


def anchors(text: str) -> set[str]:
    """GitHub-style heading slugs, including duplicate suffixes."""
    result: set[str] = set()
    tokens = _PARSER.parse(markdown_body(text))
    for index, token in enumerate(tokens):
        if token.type != "inline" or not token.map:
            continue
        if index == 0 or tokens[index - 1].type != "heading_open":
            continue
        title = "".join(c.content for c in token.children or [] if c.type in ("text", "code_inline"))
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        candidate, count = slug, 0
        while candidate in result:
            count += 1
            candidate = f"{slug}-{count}"
        result.add(candidate)
    return result


def check(root: Path, files: set[Path], pages: set[Path]) -> list[str]:
    """Check instruction sections and local links only in graph guidance pages."""
    errors = []
    root = root.resolve()
    for path in sorted(pages):
        text = (root / path).read_text()
        if path.name == "AGENTS.md":
            headings = [t for t in _PARSER.parse(markdown_body(text)) if t.type == "heading_open"]
            names = []
            lines = text.splitlines()
            for heading in headings:
                line = (heading.map or [0])[0]
                if heading.tag != "h1":
                    continue
                name = re.sub(r"^#\s+|\s+#+\s*$", "", lines[line]).strip()
                names.append(name)
                if name not in ("Description", "Boundaries", "Guidelines"):
                    errors.append(f"{path}:{line + 1}: unexpected section {name!r}")
            if not names or names[0] != "Description":
                errors.append(f"{path}:1: start with # Description")
            if len(names) != len(set(names)):
                errors.append(f"{path}:1: duplicate instruction section")
            order = {"Description": 0, "Boundaries": 1, "Guidelines": 2}
            valid = [order[name] for name in names if name in order]
            if valid != sorted(valid):
                errors.append(f"{path}:1: instruction sections out of order")
    return errors
