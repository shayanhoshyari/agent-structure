from pathlib import Path

from structure.links import reconcile


def test_reconcile_creates_relative_links_and_is_idempotent(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("root guide")
    (tmp_path / "structure.toml").write_text('[binaries]\ndirectories = ["tools/*/bin"]\n')
    skill = tmp_path / "tools" / "proof" / "skills" / "xv-proof"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("skill")
    tool = tmp_path / "tools" / "proof" / "bin" / "proof"
    tool.parent.mkdir(parents=True)
    tool.write_text("#!/bin/sh\n")
    tool.chmod(0o755)

    files = {
        Path("AGENTS.md"),
        Path("tools/proof/skills/xv-proof/SKILL.md"),
        Path("tools/proof/bin/proof"),
    }
    skills = {"xv-proof": Path("tools/proof/skills/xv-proof")}
    needs = {Path("."): {"xv-proof": "mentioned by the guide"}}

    assert reconcile(tmp_path, files, skills, needs, write=True) == []
    assert reconcile(tmp_path, files, skills, needs, write=True) == []
    assert (tmp_path / "CLAUDE.md").resolve() == tmp_path / "AGENTS.md"
    assert (tmp_path / ".agents/skills/xv-proof").resolve() == skill
    assert (tmp_path / ".claude/skills").resolve() == tmp_path / ".agents/skills"
    assert (tmp_path / ".agents/bin/proof").resolve() == tool
    assert not Path((tmp_path / ".agents/skills/xv-proof").readlink()).is_absolute()


def test_check_mode_reports_drift_without_writing(tmp_path: Path) -> None:
    guide = tmp_path / "AGENTS.md"
    guide.write_text("guide")

    errors = reconcile(
        tmp_path,
        {Path("AGENTS.md")},
        {},
        {},
        write=False,
    )

    assert any("CLAUDE.md" in error for error in errors)
    assert not (tmp_path / "CLAUDE.md").exists()


def test_removed_guide_cleans_its_skill_links_but_keeps_real_files(tmp_path: Path) -> None:
    guide_dir = tmp_path / "nested"
    guide_dir.mkdir()
    (guide_dir / "AGENTS.md").write_text("guide")
    skill = tmp_path / "skills" / "xv-one"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("skill")
    keep = guide_dir / ".agents/skills/notes.txt"
    keep.parent.mkdir(parents=True)
    keep.write_text("user file")

    reconcile(
        tmp_path,
        {Path("nested/AGENTS.md"), Path("skills/xv-one/SKILL.md")},
        {"xv-one": Path("skills/xv-one")},
        {Path("nested"): {"xv-one": "used"}},
        write=True,
    )
    (guide_dir / "AGENTS.md").unlink()

    errors = reconcile(
        tmp_path,
        {Path("skills/xv-one/SKILL.md")},
        {"xv-one": Path("skills/xv-one")},
        {},
        write=True,
    )

    assert errors == []
    assert not (guide_dir / ".agents/skills/xv-one").exists()
    assert not (guide_dir / ".claude/skills").exists()
    assert not (guide_dir / "CLAUDE.md").exists()
    assert keep.read_text() == "user file"


def test_refuses_symlink_ancestor_escape_and_preserves_real_destination(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (tmp_path / "escape").symlink_to(outside, target_is_directory=True)
    (tmp_path / "AGENTS.md").write_text("guide")
    (tmp_path / ".agents").mkdir()
    real_file = tmp_path / ".agents/skills"
    real_file.write_text("keep")

    errors = reconcile(
        tmp_path,
        {Path("AGENTS.md")},
        {"xv-one": Path("escape/skill")},
        {Path("."): {"xv-one": "used"}},
        write=True,
    )

    assert any("symlink" in error for error in errors)
    assert real_file.read_text() == "keep"
    assert not list(outside.iterdir())


def test_local_claude_link_and_owning_source(tmp_path: Path) -> None:
    folder = Path("nested")
    source = folder / ".agents/skills/xv-local"
    (tmp_path / source).mkdir(parents=True)
    (tmp_path / source / "SKILL.md").write_text("source")
    (tmp_path / folder / "AGENTS.md").write_text("guide")
    files = {folder / "AGENTS.md", source / "SKILL.md"}
    assert reconcile(tmp_path, files, {"xv-local": source}, {folder: {"xv-local": "used"}}, write=True) == []
    assert (tmp_path / source / "SKILL.md").read_text() == "source"
    assert (tmp_path / folder / ".claude/skills").resolve() == tmp_path / folder / ".agents/skills"


def test_unowned_links_survive_and_collisions_are_refused(tmp_path: Path):
    ignored = tmp_path / "ignored/.agents/skills"
    ignored.mkdir(parents=True)
    unrelated = ignored / "custom"
    unrelated.symlink_to("../../custom-source")
    (tmp_path / "AGENTS.md").write_text("# Description\n")
    collision = tmp_path / "CLAUDE.md"
    collision.symlink_to("custom.md")
    errors = reconcile(tmp_path, {Path("AGENTS.md")}, {}, {}, write=True)
    assert any("unowned" in error for error in errors)
    assert unrelated.is_symlink()
    assert collision.readlink() == Path("custom.md")


def test_adoption_stale_cleanup_and_modified_owned_link(tmp_path: Path):
    guide = tmp_path / "AGENTS.md"
    guide.write_text("# Description\n")
    link = tmp_path / "CLAUDE.md"
    link.symlink_to("AGENTS.md")
    assert not reconcile(tmp_path, {Path("AGENTS.md")}, {}, {}, write=True)
    assert (tmp_path / ".structure-links.json").exists()
    link.unlink()
    link.symlink_to("personal.md")
    errors = reconcile(tmp_path, set(), {}, {}, write=True)
    assert any("modified" in error for error in errors)
    assert link.readlink() == Path("personal.md")
    link.unlink()
    link.symlink_to("AGENTS.md")
    assert not reconcile(tmp_path, set(), {}, {}, write=True)
    assert not link.is_symlink()


def test_symlink_ownership_record_refused(tmp_path: Path):
    target = tmp_path / "personal.json"
    target.write_text("{}")
    (tmp_path / ".structure-links.json").symlink_to("personal.json")
    assert reconcile(tmp_path, set(), {}, {}, write=True)
    assert target.read_text() == "{}"


def test_invalid_ownership_record_preserves_unrelated_links(tmp_path: Path):
    import json

    link = tmp_path / "personal"
    link.symlink_to("notes")
    manifest = tmp_path / ".structure-links.json"
    for record in ({"personal": "notes"}, {"CLAUDE.md": "../outside"}, {"CLAUDE.md": 3}):
        original = json.dumps(record)
        manifest.write_text(original)
        assert reconcile(tmp_path, set(), {}, {}, write=True)
        assert link.is_symlink()
        assert manifest.read_text() == original


def test_partial_sync_retains_successful_ownership(tmp_path: Path):
    import json

    (tmp_path / "AGENTS.md").write_text("# Description\n")
    (tmp_path / "child").mkdir()
    (tmp_path / "child/AGENTS.md").write_text("# Description\n")
    (tmp_path / "child/CLAUDE.md").write_text("personal")
    files = {Path("AGENTS.md"), Path("child/AGENTS.md")}
    assert reconcile(tmp_path, files, {}, {}, write=True)
    record = json.loads((tmp_path / ".structure-links.json").read_text())
    assert record == {"CLAUDE.md": "AGENTS.md"}
    assert not reconcile(tmp_path, set(), {}, {}, write=True)
    assert not (tmp_path / "CLAUDE.md").is_symlink()
    assert (tmp_path / "child/CLAUDE.md").read_text() == "personal"


def test_excluded_owned_links_are_preserved(tmp_path: Path):
    import json

    (tmp_path / "structure.toml").write_text('[guidance]\nexclude = ["old"]\n')
    (tmp_path / "old").mkdir()
    link = tmp_path / "old/CLAUDE.md"
    link.symlink_to("AGENTS.md")
    (tmp_path / ".structure-links.json").write_text(json.dumps({"old/CLAUDE.md": "AGENTS.md"}))
    assert reconcile(tmp_path, set(), {}, {}, write=True) == []
    assert link.is_symlink()


def test_unowned_links_in_unguided_folders_are_reported(tmp_path: Path):
    folder = tmp_path / "nested"
    (folder / ".agents/skills").mkdir(parents=True)
    (folder / ".claude").mkdir()
    (folder / "content.md").write_text("content")
    (folder / ".agents/skills/extra").symlink_to("nowhere")
    (folder / ".claude/skills").symlink_to("elsewhere")
    errors = reconcile(tmp_path, {Path("nested/content.md")}, {}, {}, write=True)
    assert len([e for e in errors if "unowned discovery link" in e]) == 2
    assert (folder / ".claude/skills").is_symlink()


def test_binary_glob_respects_directory_boundaries(tmp_path: Path) -> None:
    (tmp_path / "structure.toml").write_text('[binaries]\ndirectories = ["tools/*/bin"]\n')
    paths = [Path("tools/a/bin/direct"), Path("tools/a/b/bin/nested")]
    for path in paths:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("#!/bin/sh\n")
        (tmp_path / path).chmod(0o755)
    assert reconcile(tmp_path, set(paths), {}, {}, write=True) == []
    assert (tmp_path / ".agents/bin/direct").is_symlink()
    assert not (tmp_path / ".agents/bin/nested").is_symlink()
    (tmp_path / "structure.toml").write_text('[binaries]\ndirectories = ["tools/**/bin"]\n')
    assert reconcile(tmp_path, set(paths), {}, {}, write=True) == []
    assert (tmp_path / ".agents/bin/nested").is_symlink()


def test_claude_only_skills_switch_between_link_and_folder(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("guide")
    skills = {name: Path("skills") / name for name in ("shared", "extra")}
    for path in skills.values():
        (tmp_path / path).mkdir(parents=True)
        (tmp_path / path / "SKILL.md").write_text("skill")
    files = {Path("AGENTS.md")} | {path / "SKILL.md" for path in skills.values()}
    root = Path(".")
    needs = {root: {"shared": "used"}}
    claude = tmp_path / ".claude/skills"

    def run(claude_needs: dict[Path, dict[str, str]], write: bool) -> list[str]:
        return reconcile(tmp_path, files, skills, needs, claude_needs=claude_needs, write=write)

    for _ in range(2):
        assert run({}, True) == []
        assert claude.is_symlink()
        drift = run({root: {"extra": "used"}}, False)
        assert any(".claude/skills/extra" in e for e in drift)
        assert not any("traverses" in e for e in drift)
        assert claude.is_symlink()

        assert run({root: {"extra": "used"}}, True) == []
        assert run({root: {"extra": "used"}}, False) == []
        assert not claude.is_symlink()
        assert {p.name for p in claude.iterdir()} == {"shared", "extra"}
        assert (claude / "extra").resolve() == tmp_path / "skills/extra"
        assert {p.name for p in (tmp_path / ".agents/skills").iterdir()} == {"shared"}
        assert any(".claude/skills" in e for e in run({}, False))

    (claude / "mine").write_text("keep")
    assert any("real file at .claude/skills" in e for e in run({}, True))
    assert (claude / "mine").read_text() == "keep"


def test_unowned_link_in_a_claude_skills_folder_is_reported(tmp_path: Path) -> None:
    (tmp_path / "note.md").write_text("content")
    (tmp_path / ".claude/skills").mkdir(parents=True)
    (tmp_path / ".claude/skills/stray").symlink_to("nowhere")
    errors = reconcile(tmp_path, {Path("note.md")}, {}, {}, write=True)
    assert errors == ["unowned discovery link: .claude/skills/stray"]
