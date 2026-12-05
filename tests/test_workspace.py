import json
import tomllib

import pytest

from youtube_studio_mcp import workspace
from youtube_studio_mcp.auth import SetupError


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_STUDIO_MCP_CONFIG_DIR", str(tmp_path / "private"))
    project = tmp_path / "episode"
    project.mkdir()
    return project


def test_merge_and_repeated_registration(root):
    old = '# generated block\n[mcp_servers.bigocast]\ncommand = "node"\nargs = ["studio.js"]\n'
    toml = root / ".codex/config.toml"
    toml.parent.mkdir()
    toml.write_text(old)
    generic = root / ".agents/mcp_config.json"
    generic.parent.mkdir()
    generic.write_text(json.dumps({"keep": 22, "mcpServers": {"bigocast": {"command": "node"}}}))
    result = workspace.connect_workspace(root)
    assert result["updated"] == [".codex/config.toml", ".agents/mcp_config.json"]
    assert toml.read_text().startswith(old)
    command = {"command": workspace.installed_command(), "args": ["serve"]}
    assert tomllib.loads(toml.read_text())["mcp_servers"]["youtube-studio"] == command
    assert json.loads(generic.read_text()) == {"keep": 22, "mcpServers": {"bigocast": {"command": "node"}, "youtube-studio": command}}
    first = [f.stat().st_mtime_ns for f in (toml, generic)]
    assert not workspace.connect_workspace(root)["updated"]
    assert first == [f.stat().st_mtime_ns for f in (toml, generic)]


def test_fresh_workspace_does_not_invent_other_client_config(root):
    assert workspace.connect_workspace(root)["updated"] == [".codex/config.toml"]
    assert not (root / ".agents").exists()


@pytest.mark.parametrize("setting", [
    '[mcp_servers.youtube-studio]\ncommand = "another"',
    'mcp_servers = { bigocast = {command="node"} }',
    'malformed toml',
])
def test_incompatible_codex_left_untouched(root, setting):
    toml = root / ".codex/config.toml"
    toml.parent.mkdir()
    toml.write_text(setting)
    with pytest.raises(SetupError):
        workspace.connect_workspace(root)
    assert toml.read_text() == setting


@pytest.mark.parametrize("setting", ['[]', '{"mcpServers":[]}', '{"mcpServers":{"youtube-studio":{"url":"http://localhost"}}}'])
def test_invalid_generic_does_not_commit_first_file(root, setting):
    generic = root / ".agents/mcp_config.json"
    generic.parent.mkdir()
    generic.write_text(setting)
    with pytest.raises(SetupError):
        workspace.connect_workspace(root)
    assert not (root / ".codex").exists()
    assert generic.read_text() == setting


def test_refuse_symlink_parent(root):
    external = root.parent / "elsewhere"
    external.mkdir()
    (root / ".codex").symlink_to(external, target_is_directory=True)
    with pytest.raises(SetupError):
        workspace.connect_workspace(root)
    assert not list(external.iterdir())


def test_restore_after_second_write_fails(root, monkeypatch):
    generic = root / ".agents/mcp_config.json"
    generic.parent.mkdir()
    generic.write_text("{}")
    original = workspace._install

    def fail_second(path, data):
        if path == generic:
            raise OSError("fixture")
        original(path, data)

    monkeypatch.setattr(workspace, "_install", fail_second)
    with pytest.raises(OSError):
        workspace.connect_workspace(root)
    assert generic.read_text() == "{}"
    assert not (root / ".codex/config.toml").exists()

def test_refuse_symlink_config_file_and_workspace(root):
    elsewhere = root.parent / "settings"
    elsewhere.write_text("original")
    (root / ".codex").mkdir()
    (root / ".codex/config.toml").symlink_to(elsewhere)
    alias = root.parent / "alias"
    alias.symlink_to(root, target_is_directory=True)
    for workspace_path in (root, alias):
        with pytest.raises(SetupError):
            workspace.connect_workspace(workspace_path)
    assert elsewhere.read_text() == "original"
