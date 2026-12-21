import json
from pathlib import Path

import tomlkit

from structure.mcp import reconcile_mcp


def test_adapters_and_cleanup(tmp_path: Path):
    binary = tmp_path / "tools/browser/bin/browser"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    (tmp_path / "structure.toml").write_text('[binaries]\ndirectories = ["tools/*/bin"]\n')
    spec = {
        "browser": {"command": "browser", "args": ["--test"]},
        "remote": {"type": "http", "url": "https://example.com"},
    }
    needs = {Path("child"): {"browser": "source", "remote": "source"}}
    files = {binary.relative_to(tmp_path)}
    assert reconcile_mcp(tmp_path, files, spec, needs, write=False)
    assert not reconcile_mcp(tmp_path, files, spec, needs, write=True)
    claude = json.loads((tmp_path / "child/.mcp.json").read_text())["mcpServers"]
    codex = tomlkit.parse((tmp_path / "child/.codex/config.toml").read_text())["mcp_servers"]
    agy = json.loads((tmp_path / "child/.agents/mcp_config.json").read_text())["mcpServers"]
    assert claude["browser"]["type"] == "stdio"
    assert codex["browser"]["command"] == str(binary)
    assert codex["remote"]["url"] == "https://example.com"
    assert agy["remote"]["serverUrl"] == "https://example.com"
    assert not reconcile_mcp(tmp_path, files, spec, needs, write=False)
    assert not reconcile_mcp(tmp_path, files, spec, {}, write=True)
    assert not (tmp_path / "child/.mcp.json").exists()


def test_preservation_conflict_and_modified_entry(tmp_path: Path):
    path = tmp_path / ".mcp.json"
    path.write_text('{"other": true, "mcpServers": {"hand": {"command": "hand"}}}')
    spec = {"a": {"command": "a"}}
    needs = {Path("."): {"a": "source"}}
    assert not reconcile_mcp(tmp_path, set(), spec, needs, write=True)
    data = json.loads(path.read_text())
    assert data["other"] and "hand" in data["mcpServers"]
    data["mcpServers"]["a"]["command"] = "changed"
    path.write_text(json.dumps(data))
    assert any("modified owned" in e for e in reconcile_mcp(tmp_path, set(), spec, {}, write=True))
    path.write_text('{"mcpServers": {"a": {"command": "different"}}}')
    (tmp_path / ".structure-mcp.json").unlink()
    assert any("conflicting unowned" in e for e in reconcile_mcp(tmp_path, set(), spec, needs, write=True))


def test_excluded_and_symlink_record(tmp_path: Path):
    (tmp_path / "structure.toml").write_text('[guidance]\nexclude = ["child"]\n')
    record = tmp_path / ".structure-mcp.json"
    record.write_text(json.dumps({"child/.mcp.json": {"created": True, "servers": {"a": {"command": "a"}}}}))
    assert not reconcile_mcp(tmp_path, set(), {}, {}, write=True)
    assert "child/.mcp.json" in json.loads(record.read_text())
    record.unlink()
    record.symlink_to("elsewhere")
    assert any("symlink" in e for e in reconcile_mcp(tmp_path, set(), {}, {}, write=True))


def test_recovery_and_toml_format_preserved(tmp_path: Path):
    spec = {"a": {"command": "a"}}
    needs = {Path("."): {"a": "source"}}
    codex = tmp_path / ".codex/config.toml"
    codex.parent.mkdir()
    original = '# Keep this comment\nsetting = "value" # inline\n'
    codex.write_text(original)
    assert not reconcile_mcp(tmp_path, set(), spec, needs, write=True)
    assert original in codex.read_text()
    before = codex.read_text()
    assert not reconcile_mcp(tmp_path, set(), spec, needs, write=True)
    assert codex.read_text() == before
    codex.unlink()
    assert not reconcile_mcp(tmp_path, set(), spec, needs, write=True)
    assert tomlkit.parse(codex.read_text())["mcp_servers"]["a"]["command"] == "a"
    codex.unlink()
    assert not reconcile_mcp(tmp_path, set(), spec, {}, write=True)
    assert ".codex/config.toml" not in json.loads((tmp_path / ".structure-mcp.json").read_text())


def test_unowned_canonical_entry_in_guide_is_reported(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("# Description\n")
    (tmp_path / ".mcp.json").write_text('{"mcpServers": {"a": {"command": "a"}, "other": {"command": "x"}}}')
    errors = reconcile_mcp(tmp_path, {Path("AGENTS.md")}, {"a": {"command": "a"}}, {}, write=True)
    assert any("unowned canonical MCP entry" in error for error in errors)


def test_failed_ownership_write_rolls_back_configs(tmp_path: Path, monkeypatch):
    from structure import mcp as module

    original_writer = module.write_config

    def fail_manifest(path, content, mode):
        if path.name == ".structure-mcp.json":
            raise OSError("simulated record write failure")
        original_writer(path, content, mode)

    monkeypatch.setattr(module, "write_config", fail_manifest)
    errors = reconcile_mcp(tmp_path, set(), {"a": {"command": "a"}}, {Path("."): {"a": "source"}}, write=True)
    assert any("simulated record write failure" in error for error in errors)
    for name in (".mcp.json", ".codex/config.toml", ".agents/mcp_config.json", ".structure-mcp.json"):
        assert not (tmp_path / name).exists()


def test_owned_name_migration(tmp_path):
    paths = [tmp_path / name for name in (".mcp.json", ".codex/config.toml", ".agents/mcp_config.json")]
    for path in paths:
        path.parent.mkdir(exist_ok=True)
        if path.suffix == ".toml":
            path.write_text('setting = true\n[mcp_servers.manual]\ncommand = "manual"\n')
        else:
            path.write_text('{"setting": true, "mcpServers": {"manual": {"command": "manual"}}}')
    spec = {"browser": {"command": "browser"}, "notion": {"type": "http", "url": "https://example.com"}}
    assert not reconcile_mcp(tmp_path, set(), spec, {Path("."): dict.fromkeys(spec, "source")}, write=True)
    renamed = {"xv-chrome-devtools": spec["browser"], "xv-3p-notion": spec["notion"]}
    needs = {Path("."): dict.fromkeys(renamed, "source")}
    assert not reconcile_mcp(tmp_path, set(), renamed, needs, write=True)
    for path in paths:
        data = tomlkit.parse(path.read_text()) if path.suffix == ".toml" else json.loads(path.read_text())
        assert data["setting"]
        servers = data["mcp_servers" if path.suffix == ".toml" else "mcpServers"]
        assert set(servers) == {"manual", *renamed}
        assert servers["manual"]["command"] == "manual"
        assert servers["xv-chrome-devtools"]["command"] == "browser"
        remote = servers["xv-3p-notion"]
        assert remote["serverUrl" if path.name == "mcp_config.json" else "url"] == "https://example.com"
    paths.append(tmp_path / ".structure-mcp.json")
    before = [path.read_bytes() for path in paths]
    assert not reconcile_mcp(tmp_path, set(), renamed, needs, write=True)
    assert [path.read_bytes() for path in paths] == before
