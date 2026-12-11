# Sukkal on Windows

Sukkal runs on Windows inside Claude Code, the same as on macOS and Linux. In WSL, follow the Linux
steps in [Getting started](getting-started.md) instead.

## What you need

| | How to install it | Check it works |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) | The install command, from PowerShell | `claude --version` |
| [Git for Windows](https://git-scm.com/downloads/win) | `winget install --id Git.Git -e` | `git --version` |
| [GitHub CLI](https://cli.github.com), logged in | `winget install --id GitHub.cli -e`, then `gh auth login` | `gh auth status` |
| Python 3.9 or newer | `winget install --id Python.Python.3.13 -e`, or the installer from [python.org](https://www.python.org/downloads/windows/) with "Add python.exe to PATH" ticked | `py -3 --version` or `python --version` |

Open a new terminal after installing, so Windows finds the new commands.

Claude Code itself doesn't need Git for Windows, but Sukkal reads your repository's history with git.
With Git for Windows installed, Claude Code runs commands in Git Bash, which is what Sukkal is tested
with on Windows. It also works in PowerShell and CMD.

## Install Sukkal

```powershell
claude plugin marketplace add 1Zain/sukkal
claude plugin install sukkal@sukkal
```

Then open Claude Code in your repository and run `/sukkal:config`, as in
[Getting started](getting-started.md).

## How Sukkal finds Python

- In Git Bash, `bin/sukkal` tries `python3`, then `python`, then `py -3`.
- In PowerShell and CMD, `bin/sukkal.cmd` tries `py -3`, then `python`, then `python3`.

It uses the first one that is Python 3.9 or newer. If none is, it stops with
`sukkal: needs Python 3.9 or newer`.

## If something goes wrong

- **"Python was not found; run without arguments to install from the Microsoft Store"**: that's a
  Windows shortcut, not Python. Install Python as above, or turn off the `python.exe` and `python3.exe`
  shortcuts under **App execution aliases** in Windows Settings.
- **`sukkal: needs Python 3.9 or newer`**: install Python, then open a new terminal.
- **Claude Code can't find Git Bash**: set `CLAUDE_CODE_GIT_BASH_PATH` in Claude Code's settings, as
  its [setup page](https://code.claude.com/docs/en/setup) explains.
- **Where Sukkal keeps its data**: `%USERPROFILE%\.sukkal`, or the folder in `SUKKAL_HOME`.
