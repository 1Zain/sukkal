# Task trackers

Sukkal can read the task linked to a PR (ClickUp, Jira, Linear, Asana, monday.com, Azure DevOps or
GitHub Issues) and check that the code does what the task asks: what's done, what's missing, and what
was added without being asked.

The setup guide — settings, ID patterns and the MCP command for each tracker — is in
[`plugins/sukkal/reference/task-trackers.md`](../plugins/sukkal/reference/task-trackers.md). It lives
inside the plugin so `/sukkal:config` can show it to you.

Short version:

1. In `.sukkal/config.yaml`, set `task_tracker.tool` and `task_tracker.id_pattern`.
2. Connect your tracker's MCP server, e.g. ClickUp:
   `claude mcp add --transport http clickup https://mcp.clickup.com/mcp`, then `/mcp` to sign in.
3. Review a PR whose branch or title contains the task ID, or pass `--task <ID>`.
