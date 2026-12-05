"""Run the commit guard over synthetic Git indexes with no external credentials."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_credentials.py"


def git(repo, *args, check=True):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=check)


def guard(repo, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Credential Guard Test")
    git(tmp_path, "config", "user.email", "guard@example.invalid")
    shutil.copy(ROOT / ".gitignore", tmp_path)
    return tmp_path


@pytest.mark.parametrize("filename", [
    ".env", "nested/.env.local", "tools/prod.env", "prod.env.backup",
    "client_secret_fake.apps.googleusercontent.com.json", "client-secret.json",
    "credentials.json", "state/token.json", "key.p12",
])
def test_force_added_private_file_is_blocked(repo, filename):
    p = repo / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("synthetic-value-must-never-appear")
    assert git(repo, "check-ignore", "-q", "--", filename, check=False).returncode == 0
    git(repo, "add", "-f", "--", filename)
    result = guard(repo)
    assert result.returncode != 0 and b"private credential filename" in result.stderr
    assert b"synthetic-value" not in result.stderr + result.stdout


def test_blank_template_and_cleanup_of_accidentally_tracked_env(repo):
    (repo / ".env.example").write_text('# Configure locally\nYOUTUBE_API_KEY=\nexport OTHER="" # optional\n')
    git(repo, "add", "--", ".env.example")
    assert guard(repo).returncode == 0
    (repo / ".env.example").write_text("YOUTUBE_API_KEY=synthetic-value\n")
    git(repo, "add", "--", ".env.example")
    assert guard(repo).returncode == 1
    (repo / ".env.example").write_text("YOUTUBE_API_KEY=\n")
    (repo / "live.env").write_text("demo")
    git(repo, "add", "-f", "--", ".env.example", "live.env")
    git(repo, "commit", "-qm", "simulate a legacy tracked file")
    assert guard(repo).returncode == 0
    assert guard(repo, "--all").returncode == 1
    git(repo, "rm", "--cached", "--", "live.env")
    assert guard(repo, "--all").returncode == 0
    assert guard(repo).returncode == 0


def test_renamed_credential_document_uses_staged_bytes(repo):
    p = repo / "OAuth\nexamples 📄.txt"
    fake = "synthetic-client-credential"
    p.write_text(json.dumps({"installed": {"client_id": "test-client", "client_secret": fake}}))
    git(repo, "add", "--", p.name)
    p.write_text("clean worktree copy")
    result = guard(repo)
    assert result.returncode == 1
    assert b"credential JSON fields" in result.stderr
    assert b"OAuth\\nexamples" in result.stderr
    assert fake.encode() not in result.stderr + result.stdout
    git(repo, "add", "--", p.name)
    p.write_text(json.dumps({"refresh_token": "fake", "token_uri": "fake"}))
    assert guard(repo).returncode == 0


def test_installed_hook_blocks_commit_and_redacts_split_signature(repo):
    for relative in ("scripts/check_credentials.py", ".githooks/pre-commit"):
        target = repo / relative
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    git(repo, "config", "core.hooksPath", ".githooks")
    blob = repo / "transcript.bin"
    fake = b"AI" + b"za" + b"A" * 35
    blob.write_bytes(b"\x00" * (64 * 1024 - 3) + fake)
    git(repo, "add", "--", "transcript.bin")
    result = git(repo, "commit", "-qm", "blocked fixture", check=False)
    assert result.returncode != 0
    assert b"credential signature" in result.stderr
    assert fake not in result.stderr + result.stdout
    blob.write_text("safe file")
    git(repo, "add", "--", "transcript.bin")
    git(repo, "commit", "-qm", "safe fixture")


def test_embedded_generic_key_assignment_is_redacted(repo):
    value = "0123456789" * 4
    (repo / "notes.txt").write_text("Example:\nexport DEMO_API_KEY=" + value)
    git(repo, "add", "--", "notes.txt")
    result = guard(repo)
    assert result.returncode == 1
    assert value.encode() not in result.stderr + result.stdout
