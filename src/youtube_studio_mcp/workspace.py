"""Register a local stdio command in one workspace, without embedding credentials."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sysconfig
import tempfile
import tomllib

from filelock import FileLock, Timeout

from .auth import SetupError, config_dir


NAME = "youtube-studio"
MAX_CONFIG = 1024 * 1024


def installed_command():
    name = NAME + "-mcp" + (".exe" if os.name == "nt" else "")
    executable = Path(sysconfig.get_path("scripts")) / name
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise SetupError("Install youtube-studio-mcp into a persistent Python environment before connecting a workspace.")
    return str(executable.absolute())


def _read(path):
    if path.parent.is_symlink() or path.is_symlink():
        raise SetupError(f"Workspace settings must not follow symlinks: {path}")
    if not path.exists():
        return None
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONFIG:
        raise SetupError(f"Expected a regular workspace configuration file under 1 MiB: {path}")
    return path.read_bytes()


def _entry_exists(document, table, entry):
    servers = document.get(table, {})
    if not isinstance(servers, dict):
        raise SetupError(f"Invalid {table} workspace settings.")
    if NAME not in servers:
        return False
    if servers[NAME] != entry:
        raise SetupError(f"A different {NAME} entry already exists. Review the workspace configuration.")
    return True


def _codex(original, entry):
    text = (original or b"").decode("utf-8")
    if _entry_exists(tomllib.loads(text), "mcp_servers", entry):
        return original
    separator = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
    result = text + separator + f"[mcp_servers.{NAME}]\ncommand = {json.dumps(entry['command'], ensure_ascii=False)}\nargs = [\"serve\"]\n"
    # A pre-existing inline mcp_servers table, for instance, cannot be extended.
    _entry_exists(tomllib.loads(result), "mcp_servers", entry)
    return result.encode("utf-8")


def _generic(original, entry):
    doc = json.loads(original)
    if not isinstance(doc, dict):
        raise SetupError("Expected a JSON object in .agents/mcp_config.json.")
    if _entry_exists(doc, "mcpServers", entry):
        return original
    doc.setdefault("mcpServers", {})[NAME] = entry
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _install(path, content):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".youtube-studio-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def connect_workspace(directory):
    selected = Path(directory).expanduser()
    if selected.is_symlink():
        raise SetupError("Choose the actual workspace directory instead of a symlink.")
    root = selected.resolve(strict=True)
    if not root.is_dir():
        raise SetupError("Choose an existing workspace directory.")
    entry = {"command": installed_command(), "args": ["serve"]}
    lock_dir = config_dir() / "workspace-locks"
    lock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_name = hashlib.sha256(os.fsencode(root)).hexdigest() + ".lock"
    try:
        with FileLock(str(lock_dir / lock_name), timeout=15, mode=0o600):
            paths = ((root / ".codex/config.toml", _codex), (root / ".agents/mcp_config.json", _generic))
            changes = []
            for path, render in paths:
                original = _read(path)
                if original is None and render is _generic:
                    continue
                try:
                    updated = render(original, entry)
                except ValueError:
                    raise SetupError(f"Could not merge {path} safely. Review its syntax and table layout.") from None
                if updated != original:
                    changes.append((path, original, updated))
            applied = []
            try:
                for path, original, updated in changes:
                    if _read(path) != original:
                        raise SetupError(f"Workspace settings changed concurrently: {path}")
                    _install(path, updated)
                    applied.append((path, original, updated))
            except (OSError, SetupError):
                for path, original, updated in reversed(applied):
                    if _read(path) == updated:
                        if original is None:
                            path.unlink()
                        else:
                            _install(path, original)
                raise
    except Timeout:
        raise SetupError("Another workspace connection update is in progress. Retry shortly.") from None
    return {"workspace": str(root), "server": NAME, "updated": [str(path.relative_to(root)) for path, _, _ in changes]}
