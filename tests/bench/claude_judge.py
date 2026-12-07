"""Run a step of Martian's Code Review Bench with its LLM calls sent through `claude -p`.

Martian's pipeline (https://github.com/withmartian/code-review-benchmark, offline/) calls an
OpenAI-compatible endpoint. This replaces only that client: the prompts, the steps and the scoring
are Martian's, unchanged. Each call runs `claude -p` with Martian's system message as the whole
system prompt, no tools, no settings, no saved session, on the model named in MARTIAN_MODEL
(`anthropic/claude-opus-4-5-20251101` → `claude-opus-4-5-20251101`). `claude -p` has no
temperature setting; Martian uses 0.

Usage (from Martian's offline/ folder, with its uv environment):
    MARTIAN_API_KEY=unused MARTIAN_MODEL=anthropic/claude-opus-4-5-20251101 \\
      uv run python /path/to/claude_judge.py code_review_benchmark.step3_judge_comments --tool sukkal ...
"""

import asyncio
import json
import os
import runpy
import sys
import tempfile

import openai

CONCURRENCY = int(os.environ.get("CLAUDE_JUDGE_CONCURRENCY", "8"))
TIMEOUT = int(os.environ.get("CLAUDE_JUDGE_TIMEOUT", "170"))
CWD = tempfile.mkdtemp(prefix="claude-judge-")  # an empty folder: no CLAUDE.md, no project settings
STATS = {"calls": 0, "cost_usd": 0.0, "errors": 0}


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _Completions:
    def __init__(self):
        self._sem = None

    async def create(self, model, messages, **_kwargs):
        if self._sem is None:
            self._sem = asyncio.Semaphore(CONCURRENCY)
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system") or \
            "Follow the user's instructions exactly."
        user = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
        args = ["claude", "-p", "--model", model.split("/", 1)[-1], "--output-format", "json",
                "--tools", "", "--setting-sources", "", "--no-session-persistence",
                "--exclude-dynamic-system-prompt-sections", "--system-prompt", system]
        async with self._sem:
            proc = await asyncio.create_subprocess_exec(
                *args, cwd=CWD, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            out, err = await asyncio.wait_for(proc.communicate(user.encode()), TIMEOUT)
        STATS["calls"] += 1
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            STATS["errors"] += 1
            raise RuntimeError(f"claude -p failed: {err.decode()[-300:]}")
        STATS["cost_usd"] += data.get("total_cost_usd") or 0
        if data.get("is_error"):
            STATS["errors"] += 1
            raise RuntimeError(f"claude -p error: {str(data.get('result'))[:300]}")
        return _Obj(choices=[_Obj(message=_Obj(content=data.get("result") or ""))])


class ClaudeAsyncOpenAI:
    def __init__(self, *args, **kwargs):
        self.chat = _Obj(completions=_Completions())


openai.AsyncOpenAI = ClaudeAsyncOpenAI

if __name__ == "__main__":
    module, sys.argv = sys.argv[1], [sys.argv[1]] + sys.argv[2:]
    sys.path.insert(0, os.getcwd())  # Martian's offline/ folder
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    finally:
        print(f"[claude_judge] calls={STATS['calls']} errors={STATS['errors']} "
              f"cost=${STATS['cost_usd']:.2f}", file=sys.stderr)
