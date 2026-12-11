# Automatic mode (optional)

By design, Sukkal waits for the lead. Some teams also want a quick first pass on every PR before any
person looks. Automatic mode does that **without taking the decision away**:

- one summary comment per PR, updated on each push
- no inline comments, no approvals, no "request changes"
- the same checks and settings as your manual reviews

## Set it up

1. Copy [`plugins/sukkal/templates/github-workflow.yml`](../plugins/sukkal/templates/github-workflow.yml)
   to `.github/workflows/sukkal.yml` in your repository.
2. Add one repository secret (Settings → Secrets and variables → Actions):
   - `CLAUDE_CODE_OAUTH_TOKEN`: run `claude setup-token` and paste the token; reviews use your Claude plan.
   - or `ANTHROPIC_API_KEY`: reviews are billed to your API account.

   The workflow uses [anthropics/claude-code-action](https://github.com/anthropics/claude-code-action),
   which also supports Amazon Bedrock and Google Vertex AI.
3. Open a PR. The "Sukkal review" check runs and posts its summary comment.

## Things to know

- **Cost**: every push to every PR runs a review on your Claude plan or API account. The template uses
  `--quick` and cancels a running review when a new commit arrives. Use `paths:` or labels in the
  workflow to limit it further.
- **Set it up before 0.3.0?** Copy the template again, or add two things to your workflow:
  `actions: read`, `checks: read` and `statuses: read` under `permissions:`, and
  `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1"` under the Claude step's `env:`. Without them the review
  stops early.
- **Forks**: the template skips PRs from forks, so your secrets are never exposed to outside code.
- **Tested**: Sukkal's own CI runs this same step on a real pull request before each release.
- **Learning** state is not kept between CI runs; feedback from manual reviews on your machine stays there.
- **It's still a first pass.** The lead's review with `/sukkal:review` adds the reading order, the
  questions, and the decision.
