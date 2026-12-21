import subprocess
from pathlib import Path

from structure.cli import main, working_files


def test_working_files_ignores_generated_tree(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    source = tmp_path / "skills/xv-one"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("source")
    target = tmp_path / ".agents/skills"
    target.mkdir(parents=True)
    (target / "xv-one").symlink_to(source)
    assert working_files(tmp_path) == {Path("skills/xv-one/SKILL.md")}


def test_hook_accepts_unrelated_partial_staging(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    path = tmp_path / "note"
    path.write_text("staged")
    subprocess.run(["git", "-C", str(tmp_path), "add", "note"], check=True)
    path.write_text("unstaged")
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "hook"])
    assert main() == 0


def test_sync_check_and_nested_context(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "AGENTS.md").write_text("# Description\n\nExample.\n\n# Boundaries\n\n# Guidelines\n")
    nested = tmp_path / "nested"
    nested.mkdir()
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "sync"])
    assert main() == 0, capsys.readouterr().err
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "check"])
    assert main() == 0, capsys.readouterr().err
    monkeypatch.chdir(nested)
    monkeypatch.setattr("sys.argv", ["structure", "context"])
    assert main() == 0
    assert "guide: AGENTS.md" in capsys.readouterr().out


def test_install_hook_respects_hooks_path(tmp_path: Path, monkeypatch) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "core.hooksPath", ".hooks"], check=True)
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "install-hook"])
    assert main() == 0
    for name in ("pre-commit", "post-checkout", "post-merge", "post-rewrite"):
        assert (tmp_path / ".hooks" / name).is_file()
    assert main() == 0


def test_graph_formats_and_folder_filter(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    files = {
        "AGENTS.md": "# Description\nUse `xv-one`.\n",
        "local/AGENTS.md": "---\nextra-mcp: [test]\n---\n# Description\n",
        "other/AGENTS.md": "# Description\nOther\n",
        "tools/mcp/test.json": '{"command":"test","visibility":"public"}',
        "skills/xv-one/SKILL.md": "---\nname: xv-one\ndescription: One\nvisibility: public\n---\n",
        "skills/xv-one/details.md": "[design](../../DESIGN.md)\n",
        "DESIGN.md": "---\nvisibility: [skills/xv-one/details.md]\n---\n# Design\nUse `xv-two`.\n",
        "skills/xv-two/SKILL.md": "---\nname: xv-two\ndescription: Two\nvisibility: public\n---\n",
        "skills/xv-unused/SKILL.md": "---\nname: xv-unused\ndescription: Unused\n---\n",
    }
    for name, contents in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
    prefix = ["structure", "--root", str(tmp_path), "graph"]
    monkeypatch.setattr("sys.argv", prefix)
    assert main() == 0
    default_output = tmp_path / "tmp/structure-graph.md"
    assert capsys.readouterr().out.strip() == str(default_output.resolve())
    whole = default_output.read_text()
    assert whole.startswith("```plantuml\n@startuml\n") and whole.endswith("@enduml\n```\n")
    assert 'rectangle "skills/xv-unused/SKILL.md"' in whole
    assert 'rectangle "other/AGENTS.md"' in whole
    monkeypatch.chdir(tmp_path)
    for format in ("plantuml", "mermaid"):
        destination = Path(f"diagrams/{format}.md")
        monkeypatch.setattr("sys.argv", [*prefix, "local", "--format", format, "-o", str(destination)])
        assert main() == 0
        assert capsys.readouterr().out.strip() == str(destination.resolve())
        output = destination.read_text()
        assert output.startswith(f"```{format}\n") and output.endswith("\n```\n")
        assert "xv-unused" not in output and "other/AGENTS.md" not in output
        for name in (
            "AGENTS.md",
            "local/AGENTS.md",
            "DESIGN.md",
            "skills/xv-one/SKILL.md",
            "skills/xv-two/SKILL.md",
            "tools/mcp/test.json",
        ):
            assert f'"{name}"' in output
        # IDs follow sorted repo-relative paths in both formats.
        # PlantUML puts the root guide first, nested guides next and dependencies after both.
        root_edge = "n0 ---> n3" if format == "plantuml" else "n0 --> n3"
        inherits = "n0 <.. n2 : inherits" if format == "plantuml" else "n2 -. inherits .-> n0"
        for edge in (root_edge, "n3 --> n1", "n1 --> n4", "n2 --> n5", inherits):
            assert edge in output
        assert main() == 0
        assert capsys.readouterr().out.strip() == str(destination.resolve())
        assert destination.read_text() == output
    assert not (tmp_path / ".structure-links.json").exists()
    # Invalid graphs produce diagnostics and no partial diagram.
    (tmp_path / "DESIGN.md").write_text("---\nvisibility: [skills/xv-one/details.md]\n---\n# Design\nUse `xv-one`.\n")
    assert main() == 1
    result = capsys.readouterr()
    assert "dependency cycle" in result.err and not result.out
    assert destination.read_text() == output


def test_hook_rejects_untracked_dependency(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "AGENTS.md").write_text("# Description\n\nExample.\n\n# Boundaries\n\n# Guidelines\n\nUse `xv-one`.\n")
    (tmp_path / "structure.toml").write_text('[skills]\nprefix = "xv-"\n')
    skill = tmp_path / "skills/xv-one"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: xv-one\ndescription: Example\n---\n")
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "sync"])
    assert main() == 0
    subprocess.run(["git", "-C", str(tmp_path), "add", "AGENTS.md", "CLAUDE.md", "structure.toml"], check=True)
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "hook"])
    assert main() == 1
    assert "Git index validation failed" in capsys.readouterr().err


def test_actual_commit_and_clone(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for key, value in [("user.name", "Test"), ("user.email", "test@example.com")]:
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True)
    (repo / "AGENTS.md").write_text("# Description\n\nExample.\n\n# Boundaries\n\n# Guidelines\n\nUse `xv-one`.\n")
    skill = repo / "skills/xv-one"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: xv-one\ndescription: Example\n---\n")
    (repo / ".gitignore").write_text(".agents/\n.claude/\n.structure-links.json\n")
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(repo), "sync"])
    assert main() == 0
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(repo), "install-hook"])
    assert main() == 0
    # Provide the editable package to the hook's Python in this disposable repo.
    import os

    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"), HOME=str(tmp_path))
    subprocess.run(["git", "-C", str(repo), "add", "AGENTS.md", "CLAUDE.md", ".gitignore"], check=True)
    failed = subprocess.run(["git", "-C", str(repo), "commit", "-qm", "missing skill"], env=env, capture_output=True)
    assert failed.returncode != 0
    subprocess.run(["git", "-C", str(repo), "add", "skills"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-f", ".claude/skills"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "complete skill"], env=env, check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(repo), str(clone)], check=True)
    for command in ["sync", "check"]:
        monkeypatch.setattr("sys.argv", ["structure", "--root", str(clone), command])
        assert main() == 0


def test_invalid_config_is_reported(tmp_path: Path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "structure.toml").write_text('[guidance]\nexclude = ["../outside"]\n')
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "check"])
    assert main() == 1
    assert "guidance.exclude" in capsys.readouterr().err


def test_wrapper_works_through_symlink(tmp_path: Path):
    wrapper = Path(__file__).resolve().parents[1] / "bin/structure"
    link = tmp_path / "structure"
    link.symlink_to(wrapper)
    result = subprocess.run([str(link), "--help"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "install-hook" in result.stdout


def test_hook_ignores_head_skill_excluded_in_both_configs(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "test@example.com"], check=True)
    (tmp_path / "structure.toml").write_text('[guidance]\nexclude = ["archive"]\n')
    (tmp_path / "AGENTS.md").write_text("# Description\nExample `oldskill`.\n")
    skill = tmp_path / "archive/oldskill/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: oldskill\ndescription: old\n---\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "initial"], check=True)
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "hook"])
    assert main() == 0, capsys.readouterr().err


def test_context_sizes(tmp_path: Path, monkeypatch, capsys) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "AGENTS.md").write_text("# Description\nUse `xv-one`.\n")
    skill = tmp_path / "skills/xv-one/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: xv-one\ndescription: One\nvisibility: public\n---\nBody\n")
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(tmp_path), "context", ".", "--sizes"])
    monkeypatch.chdir(tmp_path)
    assert main() == 0, capsys.readouterr().err
    out = capsys.readouterr().out
    assert "      28 B       7 tok  guide AGENTS.md" in out
    assert "      11 B       3 tok  skill list: xv-one" in out
    assert "      62 B      16 tok  skills/xv-one/SKILL.md" in out
