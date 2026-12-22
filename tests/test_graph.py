from pathlib import Path

import pytest

from structure.graph import analyze


def test_dependencies_and_visibility(tmp_path: Path):
    def write(path, text):
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return Path(path)

    files = {
        write("projects/book/AGENTS.md", "# Book\n## Guidelines\nSee [design](DESIGN.md).\n"),
        write("projects/book/DESIGN.md", "Use `draft`.\n"),
        write("tools/draft/SKILL.md", "---\nname: draft\ndescription: draft\nvisibility: public\n---\nUse `review`.\n"),
        write(
            "tools/review/SKILL.md",
            "---\nname: review\ndescription: review\nvisibility: [tools/draft/SKILL.md]\n---\nReview.\n",
        ),
    }
    graph = analyze(tmp_path, files)
    assert not graph.errors
    assert set(graph.needs[Path("projects/book")]) == {"draft", "review"}
    assert "projects/book/DESIGN.md:1" in graph.needs[Path("projects/book")]["review"]
    assert "tools/draft/SKILL.md:6" in graph.needs[Path("projects/book")]["review"]


def test_cycles_unknown_and_index(tmp_path: Path):
    def write(path, text):
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return Path(path)

    write("structure.toml", '[skills]\nprefix = "xv-"\n')
    files = {
        write("AGENTS.md", "## Boundaries\n`xv-index`\n## Guidelines\n`xv-a` `xv-typo`\n"),
        write("xv-a/SKILL.md", "---\nname: xv-a\ndescription: a\n---\n`xv-b`\n"),
        write("xv-b/SKILL.md", "---\nname: xv-b\ndescription: b\n---\n`xv-a`\n"),
    }
    graph = analyze(tmp_path, files)
    assert any("unknown skill xv-typo" in e for e in graph.errors)
    assert not any("xv-index" in e for e in graph.errors)
    assert any("cycle" in e for e in graph.errors)


def test_transitive_visibility_uses_direct_source(tmp_path: Path):
    def write(path, text):
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return Path(path)

    files = {
        write("outside/AGENTS.md", "`public`\n"),
        write("tools/public/SKILL.md", "---\nname: public\ndescription: public\nvisibility: public\n---\n`private`\n"),
        write(
            "tools/private/SKILL.md",
            "---\nname: private\ndescription: private\nvisibility: [tools/public/SKILL.md]\n---\n",
        ),
    }
    graph = analyze(tmp_path, files)
    assert not graph.errors


def test_invalid_metadata_and_config(tmp_path: Path):
    (tmp_path / "structure.toml").write_text('skills = "bad"\n')
    path = tmp_path / "safe" / "SKILL.md"
    path.parent.mkdir()
    path.write_text("---\nname: ../bad\ndescription: x\n---\n")
    graph = analyze(tmp_path, {Path("safe/SKILL.md")})
    assert any("skills must be a table" in error for error in graph.errors)
    assert any("skill name must match" in error for error in graph.errors)
    path.write_text("---\nname: safe\ndescription: x\n---extra\n")
    assert analyze(tmp_path, {Path("safe/SKILL.md")}).errors


def test_first_level_boundaries_and_inherited_visibility(tmp_path: Path):
    documents = {
        "AGENTS.md": (
            "# Description\nRoot\n# Boundaries\n`xv-index`\n### Index\n`xv-index`\n# Guidelines\n`xv-private`\n"
        ),
        "child/AGENTS.md": "# Description\nChild\n",
        "skills/xv-private/SKILL.md": "---\nname: xv-private\ndescription: private\nvisibility: [AGENTS.md]\n---\n",
    }
    for name, text in documents.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (tmp_path / "structure.toml").write_text('[skills]\nprefix = "xv-"\n')
    graph = analyze(tmp_path, {Path(name) for name in documents})
    assert not any("xv-index" in error for error in graph.errors)
    assert not graph.errors
    assert graph.needs[Path("child")] == {}
    assert "xv-private" in graph.needs[Path(".")]


def test_markdown_code_and_unused_designs(tmp_path: Path):
    documents = {
        "AGENTS.md": (
            "# Description\nRoot\n# Guidelines\n    `xv-indented`\n\n~~~\n"
            "`xv-fenced`\n~~~\n\\`xv-escaped\\`\n\n``xv-real``\n"
        ),
        "xv-real/SKILL.md": "---\nname: xv-real\ndescription: real\n---\n",
        "private/SKILL.md": "---\nname: private\ndescription: private\nvisibility: []\n---\n",
        "unused/DESIGN.md": "Use `private`.\nSee [self](DESIGN.md).\n",
    }
    for name, text in documents.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (tmp_path / "structure.toml").write_text('[skills]\nprefix = "xv-"\n')
    graph = analyze(tmp_path, {Path(name) for name in documents})
    assert not any("unknown skill" in error for error in graph.errors)
    assert set(graph.needs[Path(".")]) == {"xv-real"}
    assert any("unused/DESIGN.md:1" in error and "may not depend on" in error for error in graph.errors)
    assert not any("dependency cycle" in error for error in graph.errors)


def test_extra_skills_frontmatter_and_self_links(tmp_path: Path):
    skill = tmp_path / "skills/alpha"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: alpha\ndescription: A\n---\n")
    (skill / "detail.md").write_text("[self](SKILL.md)\n")
    (tmp_path / "AGENTS.md").write_text(
        "---\nextra-skills: [alpha]\n---\n# Description\n```yaml\nextra-skills: [nope]\n```\n"
    )
    files = {Path("AGENTS.md"), Path("skills/alpha/SKILL.md"), Path("skills/alpha/detail.md")}
    graph = analyze(tmp_path, files)
    assert not graph.errors
    assert "alpha" in graph.needs[Path(".")]
    (tmp_path / "AGENTS.md").write_text("---\nextra-skills: [alpha\n---\n# Description\n")
    assert any("malformed" in e for e in analyze(tmp_path, files).errors)


def test_extra_skills_ignores_other_comments_and_inline_examples(tmp_path: Path):
    guide = tmp_path / "AGENTS.md"
    guide.write_text("# Description\n<!-- note: mention extra-skills -->\n`<!-- extra-skills: missing -->`\n")
    assert analyze(tmp_path, {Path("AGENTS.md")}).errors == []
    guide.write_text("# Description\n<!-- extra-skills missing -->\n")
    assert not analyze(tmp_path, {Path("AGENTS.md")}).errors


def test_unused_cycle_and_direct_design_visibility(tmp_path: Path):
    docs = {
        "AGENTS.md": "[design](unused/DESIGN.md)\n",
        "unused/DESIGN.md": "---\nvisibility: [private/SKILL.md]\n---\n`private`\n",
        "private/SKILL.md": "---\nname: private\ndescription: private\n---\n[design](../unused/DESIGN.md)\n",
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    graph = analyze(tmp_path, {Path(x) for x in docs})
    assert any("AGENTS.md:1" in e and "may not depend on" in e for e in graph.errors)
    assert any("dependency cycle" in e for e in graph.errors)
    (tmp_path / "AGENTS.md").write_text("No requirements.\n")
    assert any("dependency cycle" in e for e in analyze(tmp_path, {Path(x) for x in docs}).errors)


def test_default_design_visibility_and_explicit_override(tmp_path: Path):
    docs = {
        "owner/AGENTS.md": "# Description\n[Design](DESIGN.md)\n",
        "owner/DESIGN.md": "Use `proof`.\n",
        "owner/child/AGENTS.md": "# Description\n[Design](../DESIGN.md)\n",
        "outside/AGENTS.md": "# Description\n# Boundaries\n[Design](../owner/DESIGN.md)\n",
        "proof/SKILL.md": "---\nname: proof\ndescription: Proof\nvisibility: public\n---\n",
        "unused/SKILL.md": "---\nname: unused\ndescription: Unused\nvisibility: public\n---\n",
        "unused/details.md": "[Design](../owner/DESIGN.md)\n\n[Orphan](../orphan/DESIGN.md)\n",
        "orphan/DESIGN.md": "# Design\n",
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    files = {Path(name) for name in docs}
    graph = analyze(tmp_path, files)
    assert set(graph.errors) == {
        "owner/child/AGENTS.md:2: owner/child/AGENTS.md may not depend on design owner/DESIGN.md; "
        "add owner/child/AGENTS.md to its visibility",
        "unused/details.md:1: unused/details.md may not depend on design owner/DESIGN.md; "
        "add unused/details.md to its visibility",
        "unused/details.md:3: unused/details.md may not depend on design orphan/DESIGN.md; "
        "add unused/details.md to its visibility",
    }
    assert "proof" in graph.needs[Path("owner")]
    assert graph.dependencies[Path("outside/AGENTS.md")] == set()
    # The explicit list replaces the adjoining-guide default and applies to the
    # actual supporting file, even when the skill has no consumer.
    design = tmp_path / "owner/DESIGN.md"
    design.write_text("---\nvisibility: [unused/details.md]\n---\nUse `proof`.\n")
    (tmp_path / "orphan/DESIGN.md").write_text("---\nvisibility: [unused/details.md]\n---\n# Design\n")
    graph = analyze(tmp_path, files)
    assert set(graph.errors) == {
        "owner/AGENTS.md:2: owner/AGENTS.md may not depend on design owner/DESIGN.md; "
        "add owner/AGENTS.md to its visibility",
        "owner/child/AGENTS.md:2: owner/child/AGENTS.md may not depend on design owner/DESIGN.md; "
        "add owner/child/AGENTS.md to its visibility",
    }
    design.write_text("---\nvisibility: []\n---\nUse `proof`.\n")
    assert len(analyze(tmp_path, files).errors) == 3
    # When an adjoining guide is excluded from the managed inputs the default
    # does not produce an invalid visibility path of its own.
    (tmp_path / "unused/details.md").write_text("[Design](../owner/DESIGN.md)\n")
    (tmp_path / "owner/child/AGENTS.md").write_text("# Description\nChild\n")
    design.write_text("# Design\n")
    graph = analyze(tmp_path, files - {Path("owner/AGENTS.md")})
    assert graph.errors == [
        "unused/details.md:1: unused/details.md may not depend on design owner/DESIGN.md; "
        "add unused/details.md to its visibility"
    ]


def test_mcp_requirements_and_validation(tmp_path: Path):
    docs = {
        "AGENTS.md": "---\nextra-mcp: [browser]\n---\n# Description\n",
        "child/AGENTS.md": "---\nextra-mcp: [browser]\n---\n# Description\n",
        "tools/mcp/browser.json": '{"command":"browser", "args":[], "visibility":["AGENTS.md"]}',
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    files = {Path(x) for x in docs}
    graph = analyze(tmp_path, files)
    assert graph.mcp == {"browser": {"command": "browser", "args": []}}
    assert "AGENTS.md:2" in graph.mcp_needs[Path(".")]["browser"]
    assert any("child/AGENTS.md:2" in e and "may not depend on" in e for e in graph.errors)
    (tmp_path / "AGENTS.md").write_text("---\nextra-mcp: [missing]\nextra-mcp: [browser]\n---\n# Description\n")
    errors = analyze(tmp_path, files).errors
    assert any("duplicate extra-mcp" in e for e in errors)
    assert any("unknown MCP missing" in e for e in errors)


def test_bad_visibility_does_not_register_skill(tmp_path: Path):
    path = tmp_path / "alpha/SKILL.md"
    path.parent.mkdir()
    path.write_text("---\nname: alpha\ndescription: A\nvisibility: invalid\n---\n")
    (tmp_path / "AGENTS.md").write_text("`alpha`\n")
    graph = analyze(tmp_path, {Path("alpha/SKILL.md"), Path("AGENTS.md")})
    assert graph.errors
    assert "alpha" not in graph.skills


def test_private_default_public_and_guide_links(tmp_path: Path):
    docs = {
        "tools/one/AGENTS.md": "# Description\nUse `xv-one`, `xv-open`.\n",
        "tools/one/DESIGN.md": "Uses `xv-one`.\n",
        "tools/one/skills/xv-one/SKILL.md": "---\nname: xv-one\ndescription: One\n---\n",
        "tools/one/skills/xv-open/SKILL.md": "---\nname: xv-open\ndescription: Open\nvisibility: public\n---\n",
        "tools/one/skills/xv-listed/SKILL.md": (
            "---\nname: xv-listed\ndescription: Listed\nvisibility: [realms/a/AGENTS.md]\n---\n"
        ),
        "tools/one/mcp/srv.json": '{"command":"srv"}',
        "realms/a/AGENTS.md": (
            "---\nextra-mcp: [srv]\n---\n# Description\nUse `xv-one`, `xv-open`, `xv-listed`.\n"
            "# Boundaries\n[child](child/AGENTS.md)\n# Guidelines\nSee [tool](../../tools/one/AGENTS.md).\n"
        ),
        "realms/a/child/AGENTS.md": "# Description\nChild.\n",
        "realms/a/DESIGN.md": "---\nvisibility: public\n---\n",
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    graph = analyze(tmp_path, {Path(name) for name in docs})
    assert set(graph.errors) == {
        "realms/a/AGENTS.md:5: realms/a/AGENTS.md may not depend on skill xv-one; "
        "add realms/a/AGENTS.md to its visibility",
        "realms/a/AGENTS.md:2: realms/a/AGENTS.md may not depend on mcp srv; add realms/a/AGENTS.md to its visibility",
        "realms/a/AGENTS.md:9: link to guide tools/one/AGENTS.md: an AGENTS.md is never a dependency",
        "realms/a/DESIGN.md:1: a design cannot be public",
    }


@pytest.mark.parametrize(
    ("source", "error"),
    [
        ("extra-skills: alpha", "must be a list"),
        ("extra-mcp: null", "must be a list"),
        ("extra-skills: [1]", "must be a list"),
        ("extra-mcp: [' ']", "must be a list"),
        ("extra-skills: [missing]", "unknown skill missing"),
        ("extra-skills: []\nextra-skills: []", "duplicate extra-skills"),
        ("extra-skills-claude: [missing]", "unknown skill missing"),
        ("- alpha", "front matter must be a mapping"),
    ],
)
def test_invalid_declarations(tmp_path, source, error):
    guide = Path("AGENTS.md")
    (tmp_path / guide).write_text(f"---\n{source}\n---\n# Description\n")
    assert any(error in message for message in analyze(tmp_path, {guide}).errors)


def test_both_dependency_lists_and_prefix(tmp_path):
    docs = {
        "AGENTS.md": "---\nextra-skills:\n  - alpha\n  - beta\nextra-mcp: [xv-browser]\n---\n# Description\n",
        "child/AGENTS.md": "---\nextra-skills: []\nextra-mcp: []\n---\n# Description\n",
        "alpha/SKILL.md": "---\nname: alpha\ndescription: Alpha\nvisibility: public\n---\n",
        "beta/SKILL.md": "---\nname: beta\ndescription: Beta\nvisibility: public\n---\n",
        "tools/mcp/xv-browser.json": '{"command":"browser","visibility":["AGENTS.md"]}',
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    config = tmp_path / "structure.toml"
    config.write_text('[mcp]\nprefix = "xv-"\n')
    files = {Path(name) for name in docs}
    graph = analyze(tmp_path, files)
    assert not graph.errors
    assert set(graph.needs[Path(".")]) == {"alpha", "beta"}
    assert "AGENTS.md:4" in graph.needs[Path(".")]["beta"]
    assert set(graph.mcp_needs[Path(".")]) == {"xv-browser"}
    assert not graph.needs[Path("child")]
    assert not graph.mcp_needs.get(Path("child"))
    unused = Path("tools/mcp/unprefixed.json")
    (tmp_path / unused).write_text('{"command":"unused"}')
    assert any("MCP name must start with xv-" in e for e in analyze(tmp_path, files | {unused}).errors)
    config.write_text("[mcp]\nprefix = 1\n")
    assert any("mcp.prefix must be a string" in e for e in analyze(tmp_path, files).errors)
    (tmp_path / "AGENTS.md").write_text("---\nextra-skills: []\n# Description\n")
    assert any("unclosed front matter" in e for e in analyze(tmp_path, files).errors)


def test_claude_only_skills_and_their_dependencies(tmp_path):
    docs = {
        "AGENTS.md": "---\nextra-skills: [alpha]\nextra-skills-claude: [beta]\n---\n# Description\n",
        "alpha/SKILL.md": "---\nname: alpha\ndescription: Alpha\nvisibility: public\n---\n",
        "beta/SKILL.md": "---\nname: beta\ndescription: Beta\nvisibility: [AGENTS.md]\n---\nUse `alpha` and `gamma`.\n",
        "gamma/SKILL.md": "---\nname: gamma\ndescription: Gamma\nvisibility: public\n---\n",
        "child/AGENTS.md": "---\nextra-skills-claude: [beta]\n---\n# Description\n",
    }
    for name, content in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    graph = analyze(tmp_path, {Path(name) for name in docs})
    assert set(graph.needs[Path(".")]) == {"alpha"}
    assert set(graph.claude_needs[Path(".")]) == {"beta", "gamma"}
    assert Path("beta/SKILL.md") in graph.dependencies[Path("AGENTS.md")]
    # Visibility applies to Claude-only dependencies too.
    assert len(graph.errors) == 1 and "child/AGENTS.md may not depend on skill beta" in graph.errors[0]
