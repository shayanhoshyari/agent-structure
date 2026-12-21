from pathlib import Path

from structure.markdown import anchors, check, links


def test_links():
    text = "[a][ref]\n\n[ref]: ../DESIGN.md#hello\n\n```\n[x](missing.md)\n```\n"
    assert links(Path("skills/SKILL.md"), text) == [(1, Path("DESIGN.md"), "hello")]


def test_anchors():
    assert anchors("# Hello\n# Hello\n```\n# Hidden\n```") == {"hello", "hello-1"}


def test_checks_guidance_only(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Description\n\n# Boundaries\n[x](missing.md)\n")
    (tmp_path / "content.md").write_text("[x](also-missing.md)")
    files = {Path("AGENTS.md"), Path("content.md")}
    errors = check(tmp_path, files, {Path("AGENTS.md")})
    assert errors == []


def test_setext_reference_heading():
    assert anchors("A [linked][ref] title\n====================\n\n[ref]: page.md") == {"a-linked-title"}


def test_skill_links_only_in_boundaries(tmp_path):
    skill = tmp_path / "catalog" / "demo" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("# Demo")
    page = Path("AGENTS.md")
    (tmp_path / page).write_text(
        "# Description\n# Boundaries\n[s](catalog/demo/SKILL.md)\n"
        "# Guidelines\n[s](catalog/demo/SKILL.md)\n[setup](SETUP.md)"
    )
    (tmp_path / "SETUP.md").write_text("Setup")
    errors = check(tmp_path, {page}, {page})
    assert errors == []


def test_symlink_escape(tmp_path):
    (tmp_path / "escape").symlink_to(tmp_path.parent, target_is_directory=True)
    page = Path("DESIGN.md")
    (tmp_path / page).write_text("[outside](escape/file.md)")
    assert check(tmp_path, {page}, {page}) == []


def test_malformed_url_does_not_crash(tmp_path):
    page = Path("DESIGN.md")
    (tmp_path / page).write_text("[bad](http://[invalid)")
    assert check(tmp_path, {page}, {page}) == []  # CommonMark treats this as plain text.


def test_frontmatter_is_excluded_from_markdown(tmp_path):
    page = Path("AGENTS.md")
    text = "---\nextra-skills: []\nexample: '[hidden](missing.md)'\n---\n# Description\n[visible](page.md)\n"
    (tmp_path / page).write_text(text)
    assert links(page, text) == [(6, Path("page.md"), "")]
    assert anchors(text) == {"description"}
    assert check(tmp_path, {page}, {page}) == []
