#!/usr/bin/env python3
"""Inspect Git's index for credentials. Diagnostics omit blob content."""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys

PRIVATE_NAMES = (
    ".env", ".env.*", "*.env", "*.env.*", ".envrc", "client_secret*.json",
    "client-secret*.json", "credentials.json", "token.json", "service-account*.json",
    "service_account*.json", "*.pem", "*.key", "*.p12", "*.pfx",
)
SIGNATURES = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    rb"|\bAIza[A-Za-z0-9_-]{35}|\bGOCSPX-[A-Za-z0-9_-]{16,}"
    rb"|\bya29\.[A-Za-z0-9._-]{20,}|\b1//[A-Za-z0-9_-]{24,}"
    rb"|\b(?:sk-|xai-)[A-Za-z0-9_-]{24,}"
    rb"|\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"
    # Provider keys can also be unprefixed opaque strings in copied shell snippets.
    rb"|(?m:^[ \t]*(?:export[ \t]+)?[A-Z0-9_]*(?:API_KEY|CLIENT_SECRET|REFRESH_TOKEN|ACCESS_TOKEN)"
    rb"""[ \t]*=[ \t]*["']?[A-Za-z0-9_+/.-]{24,})"""
)
EMPTY_ASSIGNMENT = re.compile(rb"""(?:export\s+)?[a-zA-Z_][a-zA-Z0-9_]*\s*=\s*(?:''|"")?\s*(?:#.*)?""")
# Scan all bytes for signatures, but only deserialize realistically sized credential documents.
JSON_LIMIT = 2 * 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def index_entries(all_files):
    changed = None
    if not all_files:
        paths = git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=ACMT", "-z", "--")
        changed = set(paths.split(b"\0"))
    output = git("ls-files", "--stage", "-z", "--")
    for entry in output.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if stage == b"0" and (changed is None or path in changed):
            yield mode, oid.decode("ascii"), path


def credential_document(content):
    try:
        value = json.loads(content)
    except (ValueError, RecursionError):
        return False
    # Shell/desktop OAuth client downloads, authorized-user tokens and service accounts.
    todo = [value]
    while todo:
        obj = todo.pop()
        if isinstance(obj, list):
            todo.extend(obj)
        elif isinstance(obj, dict):
            if (obj.get("client_id") and obj.get("client_secret")
                or obj.get("refresh_token") and (obj.get("token") or obj.get("token_uri"))
                or obj.get("type") == "service_account" and obj.get("private_key")):
                return True
            todo.extend(obj.values())
    return False


def inspect_blob(oid, template):
    data = bytearray()
    tail = b""
    with subprocess.Popen(["git", "cat-file", "blob", oid], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        for chunk in iter(lambda: proc.stdout.read(64 * 1024), b""):
            if SIGNATURES.search(tail + chunk):
                proc.stdout.close()
                return "credential signature"
            tail = chunk[-256:]
            if len(data) <= JSON_LIMIT:
                data.extend(chunk)
        if proc.wait():
            raise RuntimeError("unreadable index blob")
    if template:
        if len(data) > JSON_LIMIT:
            return "oversized environment template"
        for line in data.splitlines():
            line = line.strip()
            if line and not line.startswith(b"#") and not EMPTY_ASSIGNMENT.fullmatch(line):
                return "environment template must use comments and blank assignments"
    if len(data) <= JSON_LIMIT and credential_document(data):
        return "credential JSON fields"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="check every indexed path (default: staged changes)")
    args = parser.parse_args()
    failed = False
    try:
        # git ls-files paths must always be relative to the repository root.
        root = git("rev-parse", "--show-toplevel").removesuffix(b"\n")
        os.chdir(os.fsdecode(root))
        for mode, oid, path in index_entries(args.all):
            name = os.fsdecode(path).rsplit("/", 1)[-1]
            template = name == ".env.example"
            if not template and any(fnmatch.fnmatchcase(name.lower(), pattern) for pattern in PRIVATE_NAMES):
                reason = "private credential filename"
            elif template and mode not in (b"100644", b"100755"):
                reason = "environment template must be a regular file"
            elif mode == b"160000":  # A gitlink stores a commit ID, not a local file.
                continue
            else:
                reason = inspect_blob(oid, template)
            if reason:
                display_path = ascii(os.fsdecode(SIGNATURES.sub(b"[redacted]", path)))
                print(f"Credential check blocked {display_path} ({reason}).", file=sys.stderr)
                failed = True
    except (OSError, subprocess.CalledProcessError, RuntimeError):
        print("Credential check could not read the index. Resolve the Git error and retry.", file=sys.stderr)
        return 1
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
