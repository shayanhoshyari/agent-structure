"""Exercise direct submodules through discovery, delivery and real Git hooks."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from structure.cli import main, submodule_files


def git(root: Path, *args: str, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], env=env, capture_output=True, text=True, check=True)


def repository(root: Path) -> None:
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.com")


def setup_submodule(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    repository(source)
    skill = source / "skills/example/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: example\ndescription: Example\nvisibility: public\n---\n")
    command = source / "bin/example"
    command.parent.mkdir()
    command.write_text("#!/bin/sh\nexit 0\n")
    command.chmod(0o755)
    server = source / "mcp/example.json"
    server.parent.mkdir()
    server.write_text('{"command": "example", "visibility": "public"}')
    git(source, "add", ".")
    git(source, "commit", "-qm", "source")
    root = tmp_path / "parent"
    repository(root)
    git(root, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "tools/example")
    (root / ".gitignore").write_text(
        "CLAUDE.md\n.agents/\n.claude/\n.structure-links.json\n.structure-mcp.json\n.mcp.json\n.codex/\n"
    )
    return root


def run(root: Path, monkeypatch, command: str) -> int:
    monkeypatch.setattr("sys.argv", ["structure", "--root", str(root), command])
    return main()


def test_submodules_opt_in_and_delivery(tmp_path: Path, monkeypatch, capsys) -> None:
    root = setup_submodule(tmp_path)
    assert submodule_files(root, root) == set()
    (root / "structure.toml").write_text('[guidance]\nsubmodules = true\n[binaries]\ndirectories = ["tools/*/bin"]\n')
    (root / "AGENTS.md").write_text("---\nextra-mcp: [example]\n---\n# Description\nUse `example`.\n")
    child = root / "tools/example"
    (child / ".gitignore").write_text("ignored/\n")
    (child / "ignored").mkdir()
    (child / "ignored/AGENTS.md").write_text("invalid")
    (child / "untracked.md").write_text("untracked source")
    (child / "alias").symlink_to(child / "skills", target_is_directory=True)
    files = submodule_files(root, root)
    assert Path("tools/example/untracked.md") in files
    assert not any("ignored" in path.parts or "alias" in path.parts for path in files)
    assert run(root, monkeypatch, "sync") == 0, capsys.readouterr().err
    assert (root / ".agents/skills/example").resolve() == child / "skills/example"
    assert (root / ".agents/bin/example").resolve() == child / "bin/example"
    server = json.loads((root / ".mcp.json").read_text())["mcpServers"]["example"]
    assert server["command"] == str(child / "bin/example")
    assert run(root, monkeypatch, "check") == 0, capsys.readouterr().err
    # A parent reference still requires the existing skill visibility permission.
    (child / "skills/example/SKILL.md").write_text("---\nname: example\ndescription: Example\n---\n")
    assert run(root, monkeypatch, "check") == 1
    assert "visibility" in capsys.readouterr().err


def test_excluded_uninitialized_submodule(tmp_path: Path, monkeypatch, capsys) -> None:
    root = setup_submodule(tmp_path)
    git(root, "submodule", "deinit", "-f", "tools/example")
    (root / "structure.toml").write_text('[guidance]\nsubmodules = true\nexclude = ["tools/*"]\n')
    assert run(root, monkeypatch, "sync") == 0, capsys.readouterr().err
    (root / "structure.toml").write_text("[guidance]\nsubmodules = true\n")
    assert run(root, monkeypatch, "check") == 1
    assert "submodule is not initialized: tools/example" in capsys.readouterr().err


@pytest.mark.parametrize("value", ['"true"', "1", "[]"])
def test_submodules_requires_boolean(tmp_path: Path, monkeypatch, capsys, value: str) -> None:
    repository(tmp_path / "repo")
    root = tmp_path / "repo"
    (root / "structure.toml").write_text(f"[guidance]\nsubmodules = {value}\n")
    assert run(root, monkeypatch, "check") == 1
    assert "guidance.submodules must be a boolean" in capsys.readouterr().err


def test_actual_commit_uses_staged_settings_and_child_disk(tmp_path: Path, monkeypatch, capsys) -> None:
    root = setup_submodule(tmp_path)
    config = root / "structure.toml"
    config.write_text('[guidance]\nsubmodules = true\n[binaries]\ndirectories = ["tools/*/bin"]\n')
    guide = root / "AGENTS.md"
    guide.write_text("# Description\nUse `example`.\n")
    git(root, "add", ".")
    # The staged config enables submodules, while disk config excludes them.
    config.write_text('[guidance]\nsubmodules = false\nexclude = ["tools/*"]\n')
    guide.write_text("# Description\nWorking tree has no dependencies.\n")
    assert run(root, monkeypatch, "install-hook") == 0
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"), HOME=str(tmp_path))
    # Child HEAD differs from its staged gitlink, and a source is untracked.
    child = root / "tools/example"
    git(child, "config", "user.name", "Test")
    git(child, "config", "user.email", "test@example.com")
    git(child, "commit", "--allow-empty", "-qm", "different checkout")
    skill = child / "skills/example/SKILL.md"
    git(child, "rm", "--cached", "skills/example/SKILL.md")
    git(child, "commit", "-qm", "leave skill untracked")
    assert skill.exists()
    index_before = git(root, "diff", "--cached", "--raw").stdout
    git(root, "commit", "-qm", "staged settings", env=env)
    assert git(root, "show", "HEAD:structure.toml").stdout.startswith("[guidance]\nsubmodules = true")
    assert git(root, "diff", "--cached", "--raw").stdout == ""
    assert index_before
    # Staging the disabled config must reject a staged parent dependency, even
    # while the working config enables discovery and can resolve that dependency.
    git(root, "add", "structure.toml")
    config.write_text('[guidance]\nsubmodules = true\n[binaries]\ndirectories = ["tools/*/bin"]\n')
    failed = subprocess.run(
        ["git", "-C", str(root), "commit", "-qm", "disabled staged"], env=env, capture_output=True, text=True
    )
    assert failed.returncode != 0
    assert "Git index validation failed" in failed.stderr
    assert "example" in failed.stderr
