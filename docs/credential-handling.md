# Credential-handling SOP

Use this procedure for Google Desktop OAuth clients, saved user grants and provider keys stored in `.env` files. The YouTube connector runs as your local user and works with read-only YouTube and Analytics permissions.

## Receive and store a credential

| Credential | Where it belongs | How to use it |
| --- | --- | --- |
| Downloaded Desktop app JSON | A private directory outside Git, shared folders and cloud-synced folders | Give the local login command the file path. Share only the path with an agent on your Mac. |
| Google access and refresh tokens | `token.json` in the connector’s private configuration directory | Complete consent in your browser. The connector saves and refreshes the grant. |
| Optional YouTube Data API key | `YOUTUBE_API_KEY` in the connector’s private `.env`, or injected into the server environment | Use Google Cloud’s API restrictions to limit the key to YouTube Data API v3. OAuth also covers public reads. |
| Other providers’ secrets | That application's private configuration directory or its documented, ignored local env file | Keep a separate file for each application or environment. Load only the variables it needs. |

On macOS or Linux, use a user-owned directory with mode `0700` and secret files with mode `0600`. The connector uses `YOUTUBE_STUDIO_MCP_CONFIG_DIR` if set, then `$XDG_CONFIG_HOME/youtube-studio-mcp`, then `~/.config/youtube-studio-mcp`. If you downloaded the Desktop JSON to Downloads, change its mode before use. For repeat sign-ins, you can move it to the private directory using Finder to keep one local copy. Retain it there while you need to renew consent.

From the repository root, this example passes only a path to the program. Replace the path with the actual local filename.

```sh
client_file="$HOME/Downloads/downloaded-client.json"
chmod 600 "$client_file"
.venv/bin/youtube-studio-mcp login --client-secrets "$client_file"
.venv/bin/youtube-studio-mcp status
```

Enter passwords and consent only in Google's browser window. Keep the callback URL, authorization code, keys and JSON contents out of terminal arguments, command history, logs, screenshots, AI chats and tickets. `status` reports credential presence without contacting Google. After login, call `get_channel()` in your MCP client and verify the channel ID in YouTube Studio.

## Use an env file

Prepare a new private file with `umask 077` before creation. For an existing file, change just that file's permissions. Edit values in a local editor. The [setup guide](setup.md#public-research-with-an-api-key) includes the commands for this connector. Parse env files as literal data. Avoid shell-sourcing a downloaded or copied file. The only supported env template filename in this repository is `.env.example`. Use blank assignments and comments:

```dotenv
YOUTUBE_API_KEY=
```

Give agents the filename and variable names when diagnosing configuration. Use a presence check that returns a boolean. A complete environment dump, a request containing an Authorization header, or even the first characters of a real key can end up in persistent support logs. For another provider, repeat the same process with the app's supported variable name and store, without copying the entire env file between projects.

## Optional production deployment with SOPS and age

This SOP is a procedure. The connector currently reads a local OAuth grant and an optional local API key. If a deployment needs Git-managed credentials, use [SOPS](https://getsops.io/docs/) in the **private deployment repository**. Keep the public MCP and episode repositories free of real grants. The deployment machine holds its private age identity outside Git. Its public age recipient can go in the private repo’s `.sops.yaml`. [SOPS creation rules](https://getsops.io/docs/reference/)

```yaml
creation_rules:
  - path_regex: '^secrets/youtube[.]enc[.]json$'
    age: REPLACE_WITH_DEPLOYMENT_PUBLIC_AGE_RECIPIENT
```

From that repository’s root, an authorized operator can seal the renewable part of a verified grant using `jq` and SOPS. This command reads the connector’s saved grant locally and sends the selected fields directly to SOPS through a pipe. The current access token and expiry stay out of Git.

```sh
set -o pipefail
umask 077
grant_dir="${YOUTUBE_STUDIO_MCP_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/youtube-studio-mcp}"
mkdir -p secrets
jq -e '{client_id, client_secret, refresh_token, scopes}' "$grant_dir/token.json" |
  sops encrypt --filename-override secrets/youtube.enc.json --output secrets/youtube.enc.json &&
  sops filestatus secrets/youtube.enc.json
```

Commit the recipient configuration and the ciphertext in the private deployment repo. On the runtime, provision its age identity separately, set `SOPS_AGE_KEY_FILE` to that private file and point `private_state_root` at an existing, service-owned directory outside the checkout. Bootstrap once into a **new** directory so a running grant cannot be overwritten.

```sh
umask 077
runtime="$(mktemp -d "${private_state_root:?set the private state directory}/youtube-studio.XXXXXXXX")" &&
  sops decrypt --output "$runtime/token.json" secrets/youtube.enc.json &&
  export YOUTUBE_STUDIO_MCP_CONFIG_DIR="$runtime"
```

Configure the MCP service to reuse that directory across restarts. It refreshes short-lived access tokens there. Reseal when consent or the underlying refresh credential changes. When disconnecting production, revoke the grant, remove its ciphertext from the active deployment and decommission its local copy. If an age identity is compromised, rotate the Google grant as well as the encryption recipient because old Git revisions retain old ciphertext. Other applications can keep their provider keys in separate SOPS files with recipients specific to their deployments.

## Before committing or sharing

From each new local clone or checkout, activate the repository’s credential hook once:

```sh
git config --local core.hooksPath .githooks
```

1. Keep live secrets outside the repository. For an application that explicitly reads a repo-local `.env`, use its ignored, untracked local file. Verify coverage for nested files and the project's naming conventions. From the repository root, these examples inspect pathnames only:

   ```sh
   git check-ignore --no-index -- .env .env.local token.json credentials.json client_secret_example.json
   git ls-files -- '.env' '.env.*' ':(glob)**/.env' ':(glob)**/.env.*' ':(glob)**/token.json' ':(glob)**/client_secret*.json'
   ```

   The first command should list every representative secret filename. Review any tracked path returned by the second. Git ignore rules do not protect files already tracked. A deliberately tracked example should contain blank assignments only.
2. Stage the intended public files explicitly. Check `git diff --cached --name-only`, especially fixtures, editor backups, OAuth JSON, exports and archives. Review the staged content locally for accidental values. Use synthetic credentials in tests. Keep Private Analytics exports outside the public repository too.
3. Check staged additions and whitespace before committing. Run the full-index scan before sharing an existing repository:

   ```sh
   python3 scripts/check_credentials.py
   git diff --cached --check
   python3 scripts/check_credentials.py --all
   ```

   These checks inspect the Git index. Human review still matters for unexpected credential formats. If an unwanted file is staged, remove it from the index while preserving the working copy. For an initial commit, `git rm --cached -- path/to/file` keeps the local file.

## Rotate, revoke or disconnect

- **API key:** In the provider console create a replacement with the required restrictions. Update its private local copy and restart any process that inherited an old environment variable. Verify a small read, then disable the old key. If the old key is actively exposed, disable it immediately.
- **OAuth grant:** Run `.venv/bin/youtube-studio-mcp logout` from the checkout to revoke with Google and remove the local token. If the token file was lost or revocation fails, remove the app in Google Account connections. Sign in again to issue a fresh grant when appropriate. [Google Account connections](https://myaccount.google.com/connections)
- **Desktop client JSON:** Treat an exposed client file separately from a user grant. Replace the client credential in Google Cloud, update your private local file, and sign in with the replacement. Revoke any exposed user grant as well. [Google OAuth credential practices](https://developers.google.com/identity/protocols/oauth2/resources/best-practices)
- **Accidental disclosure:** Revoke or rotate the affected credential first. Record its provider, scope and incident times without the value. Check where it was copied, including Git history, logs, PRs, chats, build artifacts and backups. Arrange history cleanup with repository collaborators when needed. A later deletion commit leaves earlier copies recoverable. [GitHub sensitive-data removal](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)
