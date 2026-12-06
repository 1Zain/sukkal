# Fix it for me

Used when the lead asks for a ready fix with the findings they post ("fix 2 for me", "post 1,3 and fix
3"). The author gets the fix to accept; Sukkal never changes the local checkout and never pushes to the
author's branch.

Two ways:
- **A committable suggestion** (preferred): the fix replaces a few lines that are all in the diff and
  needs nothing else (no new import, no change in another place). The author clicks "Commit suggestion".
- **A fix PR**: the fix touches several places or files. Sukkal pushes a new branch `sukkal/fix-<pr>`
  with the fix and opens a PR into the author's branch; the author merges it or closes it.

## 1. Write each fix

For each picked finding (from `sukkal show <pr> --repo <repo>` if you need its fields again):
- **It has a `suggestion` already**: nothing to do; it is posted with the finding.
- **Otherwise** read the code at the PR's head with `sukkal file <pr> <path> --lines <a-b> --repo <repo>`
  (never run it) and write the fix:
  - **Small**: write the exact replacement for lines `line`..`end_line`, same indentation, with Write
    to `<bundle>/suggestion-<N>.txt`. Run `sukkal suggest <pr> <N> --file <bundle>/suggestion-<N>.txt
    --repo <repo>` (add `--lines a-b` when it replaces other lines than the finding's). Check that
    `replaces` in the output is the code you meant to replace. "isn't all in one part of the diff" →
    use a fix PR for it.
  - **Larger**: keep it for the fix PR.
  - **Depends on another fix** (a test that only passes once the code is fixed): put both in the same
    fix PR, so the author never takes one without the other.
  - **Needs a decision** (a new table, a design choice): don't write it; say why in one line and post
    the finding as it is.

## 2. The fix PR (only if a finding needs one)

1. Run `sukkal fix-stage <pr> <file> [<file> …] --repo <repo>`. It copies those files at the PR's head
   into `~/.sukkal`. Edit the copies listed in `edit` with the Edit tool; never edit the checkout.
   **Every fix in a file the fix PR changes goes in the fix PR**, including findings that already
   carry a suggestion: if the author commits a suggestion and merges the PR, they get a merge conflict.
   Remove those suggestions with `sukkal suggest <pr> <N> --clear --repo <repo>`.
2. Run `sukkal fix-pr <pr> --findings <ids> --dry-run --repo <repo>` and show the diff. A `Warning:`
   line names findings whose suggestion is in a file this PR changes: move their fixes into the PR as
   above, and run the dry run again.
3. Ask: "Open a PR with this fix into `<head>`? The author decides whether to merge it; nothing is
   pushed to their branch." Only after a yes, run `sukkal fix-pr <pr> --findings <ids> --repo <repo>`
   and report the link.
   - "comes from a fork" or "couldn't create the branch": the lead can't push branches there. Offer a
     suggestion instead, or post the finding without a fix.
   - "new commits since the fix was staged": stage and write it again.

## 3. Post

Post the findings the lead picked as usual (`sukkal post <pr> <selection> --repo <repo>`); findings
with a suggestion now carry it. When a fix PR was opened, add `--intro "A fix for <N> is ready in
<fix PR link>."`. If those findings are already in the lead's pending review, ask before posting again
with `--replace-pending`.
