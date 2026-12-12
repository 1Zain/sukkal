# Releasing Sukkal

## Versions

Sukkal follows [Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`.

| Change | Bump | Example |
|---|---|---|
| Breaking change to commands, config or check format | MAJOR (MINOR while below 1.0) | 0.2.0 → 0.3.0 |
| New feature, compatible | MINOR | 0.2.0 → 0.3.0 |
| Bug fix only | PATCH | 0.2.0 → 0.2.1 |
| Beta (public testing) | `-beta.N` suffix | 0.4.0-beta.1 |
| Release candidate | `-rc.N` suffix | 0.2.0-rc.1 |

The version lives in `plugins/sukkal/.claude-plugin/plugin.json` (and `__version__` in
`plugins/sukkal/scripts/sukkal_cli/__init__.py`, written PEP 440 style, e.g. `0.2.0rc1`).

## Branches

- `main` holds only released versions: every merge into it is a release, and every release is tagged.
  People who install Sukkal get `main`.
- `develop` is where work comes together. Every change reaches it through a pull request with green CI.
- Work happens on short-lived branches from `develop`: `feat/…`, `fix/…`, `docs/…`, `test/…`,
  `release/vX.Y.Z…`.
- An urgent fix for a released version: a `hotfix/…` branch from `main`, a pull request into `main`, a
  patch release, then a pull request from `main` into `develop`.
- CI fails a pull request into `main` that doesn't come from `develop` or `hotfix/…`.

## Cutting a release

1. **Release branch.** `git switch -c release/vX.Y.Z-rc.N develop`
2. **Bump the version** in both places above, and in the README's version badge and status line.
3. **Changelog.** Move the `Unreleased` entries in `CHANGELOG.md` under the new version with today's date.
4. **Release notes.** Write `docs/releases/vX.Y.Z-rc.N.md` (what's new, fixes, upgrade notes, known issues).
5. **Check.**
   ```bash
   python3 -m unittest discover -s tests
   claude plugin validate .
   claude plugin validate ./plugins/sukkal
   ```
   For a final release (not an RC), also run the end-to-end suite in `tests/e2e/` and update
   `tests/e2e/RESULTS.md`, and run the **Automatic mode** workflow on the release pull request (add
   the label `test-automatic-mode`).
6. **Pull request** into `develop`; merge when CI is green.
7. **Release pull request** from `develop` into `main`, titled "Release vX.Y.Z-rc.N"; merge it with a
   merge commit (not squash) when CI is green. Afterwards `main` is one merge commit ahead of `develop`;
   that's expected.
8. **Tag** the merge commit and push the tag:
   ```bash
   git switch main && git pull
   git tag -a vX.Y.Z-rc.N -m "Sukkal vX.Y.Z-rc.N"
   git push origin vX.Y.Z-rc.N
   ```
   The `Release` workflow re-runs the checks, confirms the tag matches the plugin version, and publishes
   the GitHub release with the notes file. Tags with a `-` (like `-rc.1`) become **pre-releases**.

## From release candidate to final

Use the RC on real repositories. Fix what comes up in `-rc.2`, `-rc.3`… When an RC has had no new
blocking issues for a week, release the same code as `vX.Y.Z` with its own notes file.

Users pinned to a version get updates when they run `claude plugin update sukkal@sukkal`.
