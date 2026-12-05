---
name: channel-review
description: Review a connected creator’s YouTube channel using period-specific Analytics reports. Use for questions about channel performance, traffic sources, individual videos and audience retention.
---

Identify the signed-in channel with `get_channel()` before attributing private reports to it. If a user supplied a handle, check that it matches. If owner access is unavailable, offer a public channel snapshot and identify which questions still require Analytics access.

Use the creator’s requested dates. For “how are we doing?” start with the last complete calendar month and its predecessor, naming both inclusive date ranges. For each range, request `get_channel_analytics` with `granularity="total"`. Use the rows and metric units YouTube returned. If recent data appears incomplete, disclose the coverage. Compare periods on the same basis. An all-time public view counter answers a different question from views during either month.

Follow the observation that matters to the creator:

- For a change in discovery, use `get_traffic_sources` in both periods. If YouTube Search is relevant, inspect `get_search_terms` for the same dates. Missing terms can be withheld, and a detail report may omit traffic that is present in its total. [YouTube on limited Analytics data](https://support.google.com/youtube/answer/9101241)
- For a question about which lesson viewers spent time with, use `get_top_videos` ordered by `estimatedMinutesWatched`. Fetch titles for those IDs together with `get_videos`. Name the metric used for the ordering. When comparing individual uploads, note differences in release dates, duration and format when known.
- For a specific teaching moment, use `get_video_retention` for the selected video. Report the returned position as a fraction or percentage of the duration. Link to the video and ask the creator to inspect that passage before attributing a dip to a script or edit. Audience replays can lift retention above 100 percent.

Deliver the few findings that affect a decision. For each, identify the channel or video, report tool, dates and metric. Link public examples to their YouTube pages. Label a possible explanation as a hypothesis and suggest one thing the creator can check or test. Keep private channel figures in the creator’s report.
