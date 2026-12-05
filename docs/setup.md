# Connect a YouTube channel

You’ll create a Google Cloud project you control, authorize the channel owner in a browser, and connect your AI client to a local MCP process. The server requests read access to YouTube and its Analytics reports. The client you choose can see the results it requests, including private Analytics.

For channel performance and topic research on your own channel, follow steps 1–4. OAuth covers public video research too. For public videos, titles and tags alone, use the [API key setup](#public-research-with-an-api-key) and step 4.

## 1. Prepare the command and Cloud project

Open a terminal on macOS or Linux and choose a directory where the connector can stay installed. If you already cloned the repository, start with `uv sync --frozen` inside that checkout. Use the same terminal for the remaining commands. If you reopen Terminal, set `yt_mcp` from the repository directory again. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```sh
git clone --branch v0.1.0 https://github.com/moeinxyz/youtube-studio-mcp.git
cd youtube-studio-mcp
uv sync --frozen
yt_mcp="$PWD/.venv/bin/youtube-studio-mcp"
"$yt_mcp" status
```

A fresh configuration should show that credentials are missing. You’ll come back to this command after signing in.

1. Open the Google Cloud Console. Use the project picker at the top, choose **New project**, name it something recognizable such as **YouTube research**, and select it after creation. Check that the same project name stays selected throughout setup. [Google Cloud Console](https://console.cloud.google.com/)
2. In **APIs & Services → Library**, enable **YouTube Data API v3** for channel and video data. Also enable **YouTube Analytics API** for channel-owner reports. Each link opens the API page for your selected project. [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com) · [YouTube Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com)

## 2. Create a desktop OAuth client

1. Open **Google Auth Platform → Branding**. If prompted, click **Get started**. Enter an app name you’ll recognize on the consent screen, your support email and your developer contact email. For your personal Google account, choose an **External** audience. Finish the setup. [Google Auth Platform](https://console.cloud.google.com/auth/overview)
2. Under **Audience**, leave a personal trial in **Testing** and add the Google email that owns the YouTube channel under **Test users**. Use the Google account address for a Brand Account channel. [Audience settings](https://console.cloud.google.com/auth/audience)
3. Under **Data Access → Add or remove scopes**, select or manually enter the following two scopes, update the selection and save. These are the permissions the application requests at sign-in. [Data access settings](https://console.cloud.google.com/auth/scopes)
   - `https://www.googleapis.com/auth/youtube.readonly`
   - `https://www.googleapis.com/auth/yt-analytics.readonly`
4. Go to **Clients → Create client**, choose **Desktop app**, name it, and click **Create**. Download the client JSON when Google offers it and keep it in a private local folder. A desktop client supports the local browser callback used in the next step. [OAuth clients](https://console.cloud.google.com/auth/clients) · [Google’s desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)

External apps in **Testing** receive refresh tokens that expire after seven days with these scopes. Repeat the login when Google asks for consent again. Moving an app into production for other users involves separate Google publishing and verification requirements. [Google’s token expiry rules](https://developers.google.com/identity/protocols/oauth2#expiration)

## 3. Sign in and confirm the channel

Run this on the same computer as the browser. Replace the sample path with your downloaded JSON file. Quote paths that contain spaces. The credential SOP explains how to protect the downloaded file and check for accidental Git additions. [Credential handling](credential-handling.md)

```sh
"$yt_mcp" login --client-secrets "/path/to/downloaded-client.json"
"$yt_mcp" status
```

In Google’s browser window, select the channel owner’s account. If Google offers several channel identities, choose the intended channel or Brand Account. Review the app name and both read permissions, grant access, then return to the terminal. Later sessions reuse the local authorization while it remains valid. Keep the downloaded client file and saved credentials out of prompts, Git and shared screenshots.

The first tool call in step 4 checks the actual channel identity. A person invited through YouTube Studio’s **Permissions** can see the channel in Studio while lacking API access through that delegation. Use the channel owner’s authorization in that case. [YouTube’s channel permissions guide](https://support.google.com/youtube/answer/9481328)

## 4. Add the server to your AI client

**Codex.** Replace the example path with the project that should have access to the channel. The command merges the launcher into that project’s `.codex/config.toml` and its existing `.agents/mcp_config.json`, if present. Keep machine-specific launcher paths in your local project configuration. Open the project in Codex, review its trust prompt if one appears, and start a new chat.

```sh
project="/path/to/your/project"
"$yt_mcp" connect-workspace "$project"
(cd "$project" && codex mcp get youtube-studio)
```

**Other stdio clients.** Add this entry alongside any existing servers. Replace the example command path with the one printed by `printf '%s\n' "$yt_mcp"`, then restart or reconnect the client.

```json
{
  "mcpServers": {
    "youtube-studio": {
      "command": "/absolute/path/to/youtube-studio-mcp/.venv/bin/youtube-studio-mcp",
      "args": ["serve"]
    }
  }
}
```

The MCP client launches the server and speaks to it over standard input and output. The browser is needed for Google sign-in only.

**First request with OAuth**

> Use the youtube-studio MCP to call get_channel with no arguments. Show the channel title and ID so I can verify them against YouTube Studio.

If the ID matches, try a small private report:

> Use get_channel_analytics for the last complete calendar month and give me views and estimated minutes watched, with the exact dates. Then use get_search_terms for those dates and show up to five phrases that brought viewers to my channel.

**First request with only a public key**

> Use get_channel with the handle @GoogleDevelopers. List five recent public uploads using its uploads playlist. Look up those videos together and show their YouTube links and any creator-supplied tags.

Clients that support MCP prompts can discover `channel_review`, `topic_research` and `video_packaging` from the running server. The same instructions are available as Markdown resources, for example `youtube-studio://skills/topic-research`. In a client that only shows tools, ask the example question directly. For a full example request and resulting editorial brief, see the [worked example](example.md).

## Public research with an API key

1. Enable **YouTube Data API v3** in your project as in step 1.
2. Open **APIs & Services → Credentials → Create credentials → API key**. Under **API restrictions**, choose **Restrict key** and select **YouTube Data API v3**. For a machine with a fixed outgoing IP, you can also apply an IP restriction. [Cloud credentials](https://console.cloud.google.com/apis/credentials) · [Google’s key restriction guide](https://cloud.google.com/docs/authentication/api-keys)
3. Store the key as `YOUTUBE_API_KEY` in the server process’s environment or in a private `.env` file in the server’s configuration folder. A file is convenient for desktop clients that start independently of your terminal.

On macOS/Linux, prepare and open the file in a terminal:

```sh
config_dir="${YOUTUBE_STUDIO_MCP_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/youtube-studio-mcp}"
umask 077
mkdir -p "$config_dir"
chmod 700 "$config_dir"
touch "$config_dir/.env"
chmod 600 "$config_dir/.env"
nano "$config_dir/.env"
```

In the editor, add `YOUTUBE_API_KEY=` and enter the key after the equals sign. Save the file. In nano, press **Control-O**, **Return**, then **Control-X**. Run `status` from step 1 and connect the MCP client as in step 4. Public credentials support lookup by handle or ID, public video search and public comments. A channel’s private performance and search referrals require the owner login.

Configuration location precedence is `YOUTUBE_STUDIO_MCP_CONFIG_DIR`, then `$XDG_CONFIG_HOME/youtube-studio-mcp`, then `~/.config/youtube-studio-mcp`. If you override this path, give the MCP client and the login command the same value.

## Keep queries small

For a known channel, call `get_channel` once, use the returned uploads playlist with `list_channel_videos`, and pass up to 50 video IDs together to `get_videos`. Reserve `search_videos` for discovery. Each additional page is a new request. The current default YouTube Data API quota provides a separate allowance of 100 search calls per day and 10,000 units per day for other methods used here. Daily quotas reset at midnight Pacific time. The local `connection_status` tool shows this process’s request counts and cache hits. Your project’s Console shows the project-wide allowances and usage. [Google’s quota table](https://developers.google.com/youtube/v3/determine_quota_cost) · [Project quotas](https://console.cloud.google.com/iam-admin/quotas)

## Troubleshooting and disconnecting

| Symptom | What to check |
| --- | --- |
| `access_denied` during Google sign-in | Check the selected Cloud project, the test-user email and any Google Workspace administrator restrictions. |
| `invalid_grant` or a login that stops working after a week | Repeat step 3 using the same config folder. Testing-mode expiry and a revoked grant can both require fresh consent. |
| API disabled, forbidden or insufficient permissions | Enable the relevant API in the project that issued the credentials. For owner reports, grant both read scopes using the account that owns the channel. |
| Unexpected channel title or ID | Disconnect with the command below, sign in again and select the intended YouTube channel. Verify with `get_channel()` before reading private reports. |
| No search terms or incomplete recent dates | Check that the date range contains playback activity. Low-traffic terms may be withheld and recent Analytics data can lag. [YouTube’s guidance on limited data](https://support.google.com/youtube/answer/9101241) |
| Server works in a terminal but fails in the desktop app | Use the absolute path to the local `youtube-studio-mcp` executable, confirm both processes use the same configuration directory and reload the client. |
| Quota exhausted | Check the quota bucket and reset time in the project. Reuse IDs, batch details and stop paging once you have the evidence you need. |

To revoke the OAuth grant and remove the locally saved authorization, run:

```sh
"$yt_mcp" logout
```

You can also revoke the app in [Google Account connections](https://myaccount.google.com/connections). If you created a public API key, remove its entry from your local `.env` or environment and delete or rotate the key in Cloud Console when you no longer use it. Remove the server entry from your MCP client to stop launching it. Reports you chose to save in your AI client follow that client’s retention and deletion controls.
