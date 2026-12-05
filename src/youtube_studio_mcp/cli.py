"""Manage the local Google authorization or start a read-only MCP server."""
import argparse
import json
import sys
from importlib.metadata import version

from .auth import Account, SetupError


def main():
    parser = argparse.ArgumentParser(prog="youtube-studio-mcp")
    parser.add_argument("--version", action="version", version=version("youtube-studio-mcp"))
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help="Start the stdio MCP server (default).")
    commands.add_parser("status", help="Show credential presence without contacting Google.")
    login = commands.add_parser("login", help="Open Google consent and remember the read-only grant.")
    login.add_argument("--client-secrets", required=True, metavar="DESKTOP_CLIENT_JSON")
    commands.add_parser("logout", help="Revoke the OAuth grant with Google and delete the local token.")
    connect = commands.add_parser("connect-workspace", help="Register this installation in one local agent workspace.")
    connect.add_argument("path", nargs="?", default=".", help="Workspace directory (default: current directory).")
    args = parser.parse_args()
    account = Account()
    try:
        if args.command in (None, "serve"):
            from .server import create_server
            create_server().run(transport="stdio")
        elif args.command == "login":
            account.login(args.client_secrets)
            print("Read-only Google grant saved. Call get_channel() to check the selected channel.")
        elif args.command == "logout":
            account.logout()
            print("No local owner grant remains.")
        elif args.command == "connect-workspace":
            from .workspace import connect_workspace
            print(json.dumps(connect_workspace(args.path), indent=2))
        elif args.command == "status":
            print(json.dumps(account.status(), indent=2))
    except (SetupError, OSError) as exc:
        print(str(exc) if isinstance(exc, SetupError) else "Could not access the local configuration. Check directory permissions.", file=sys.stderr)
        return 1
    return 0
