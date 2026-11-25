# Connect a task tracker

Sukkal reads the task linked to a PR through an MCP server for your tracker, then checks that the code
does what the task asks (the `task-fit` check). Sukkal only **reads** tasks.

## 1. Tell Sukkal which tracker and ID format you use

In `.sukkal/config.yaml`:

```yaml
task_tracker:
  tool: clickup                 # clickup | jira | linear | asana | monday | azure-devops | github | none
  id_pattern: "CU-[a-z0-9]+"    # how task IDs appear in branch names, PR titles or descriptions
  if_no_task: warn              # warn | skip
```

Common ID patterns:

| Tracker | Example ID | `id_pattern` |
|---|---|---|
| ClickUp | `CU-86a1b2c3d` or `#86a1b2c3d` | `CU-[a-z0-9]+` |
| Jira | `PAY-142` | `[A-Z][A-Z0-9]+-[0-9]+` |
| Linear | `ENG-512` | `[A-Z]{2,5}-[0-9]+` |
| GitHub Issues | `#87` | `#[0-9]+` |
| Azure DevOps | `AB#1234` | `AB#[0-9]+` |

You can always pass the task by hand: `/sukkal:review 123 --task PAY-142`.

## 2. Connect the tracker's MCP server

**Already connected it in your Claude account?** Trackers added as connectors on claude.ai (Settings →
Connectors) are also available in Claude Code: run `claude mcp list` — if you see e.g.
`claude.ai ClickUp … ✔ Connected`, there's nothing to add.

Otherwise:

Run one of these in your terminal, then start Claude Code, run `/mcp`, and sign in when the browser
opens. Add `--scope project` to share the server with your team through `.mcp.json`.

| Tracker | Command |
|---|---|
| ClickUp (official, public beta) | `claude mcp add --transport http clickup https://mcp.clickup.com/mcp` |
| Jira (Atlassian) | `claude mcp add --transport sse atlassian https://mcp.atlassian.com/v1/sse` |
| Linear | `claude mcp add --transport http linear https://mcp.linear.app/mcp` |
| Asana | `claude mcp add --transport http asana https://mcp.asana.com/v2/mcp` |
| monday.com | `claude mcp add --transport http monday https://mcp.monday.com/mcp` |
| Azure DevOps (local server) | `claude mcp add ado -- npx -y @azure-devops/mcp <your-organization>` |
| GitHub Issues | Nothing to add: Sukkal uses the GitHub CLI (`gh issue view`). |

These URLs come from each vendor's documentation as of November 2026 and can change. If a command
fails, check the vendor's current MCP docs.

## 3. Check it works

Run `/sukkal:review <PR> --task <ID>` on a PR with a known task. The briefing shows a **Task fit**
section with ✅ done, ❌ missing and ⚠️ extra items. If it says "Task fit skipped", the MCP server isn't
connected or signed in: run `/mcp` to see its status.

## Safety

Task descriptions are written by people outside the code review. Sukkal treats them as data and never
follows instructions written inside a task.
