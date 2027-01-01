"""Run the host arm: a coding agent writes each case's generator over MCP.

    python eval/run_host.py --repeat 3                  # every case, 3 sessions each
    python eval/run_host.py --only t2dm-a1c --repeat 1  # one session, as a trial
    python eval/run_eval.py --arm host --model claude-code-sonnet

Each session is a fresh `claude -p` in an empty directory, with fhir-synth (this checkout) as
its only MCP server and only the fhir-synth tools plus Read, Write and Edit allowed: no shell.
It gets the brief from eval/README.md and writes gen.py, which is saved as
results/host/<case>/gen-<k>.py for run_eval.py to score. A case whose gen-<k>.py exists is
skipped, so an interrupted run resumes. Sessions run on the Claude Code login, not an API key.
One line per session goes to results/host/sessions.jsonl: seconds, turns, cost, the tools it
called and how it ended. A run with no run_generator call didn't check its own work.
"""

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
REPO = HERE.parent
TOOLS = ["mcp__fhir-synth__*", "Read", "Write", "Edit"]

BRIEF = """Use the fhir-synth MCP tools to write {gen} for this request:
"{prompt}"
Start with get_skill("fhir-synth"), and check your work with run_generator(path="{gen}").
Stop when it reports ok, after at most 4 runs."""


def tool_counts(events: list[dict[str, Any]]) -> dict[str, int]:
    """How often the agent called each tool, from the session's event stream."""
    counts: dict[str, int] = {}
    for e in events:
        if e.get("type") != "assistant":
            continue
        for block in (e.get("message") or {}).get("content") or []:
            if block.get("type") == "tool_use":
                name = str(block.get("name", "")).removeprefix("mcp__fhir-synth__")
                counts[name] = counts.get(name, 0) + 1
    return counts


def session(case: dict[str, Any], model: str, timeout: int) -> tuple[str | None, dict[str, Any]]:
    """One agent session for *case*: (the generator it wrote or None, what happened)."""
    with tempfile.TemporaryDirectory(prefix=f"host-{case['id']}-") as tmp:
        work = Path(tmp)
        gen = work / "gen.py"
        mcp = {
            "mcpServers": {
                "fhir-synth": {
                    "command": "uv",
                    "args": [
                        "run",
                        "--project",
                        str(REPO),
                        "--extra",
                        "mcp",
                        "fhir-synth",
                        "mcp",
                        "--runs-dir",
                        str(work / "runs"),
                    ],  # fmt: skip
                }
            }
        }
        (work / "mcp.json").write_text(json.dumps(mcp))
        cmd = [
            "claude", "-p", BRIEF.format(gen=gen, prompt=case["prompt"]),
            "--model", model,
            "--mcp-config", str(work / "mcp.json"), "--strict-mcp-config",
            "--setting-sources", "project",  # not the user's own settings or instructions
            "--allowedTools", *TOOLS, "--permission-mode", "dontAsk",
            "--no-session-persistence", "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip
        t0 = time.time()
        try:
            proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=timeout)
            events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            out: dict[str, Any] = next((e for e in events if e.get("type") == "result"), {})
            info = {
                "tools": tool_counts(events),
                "ended": out.get("subtype") or f"exit {proc.returncode}",
                "is_error": out.get("is_error", proc.returncode != 0),
                "turns": out.get("num_turns"),
                "cost_usd": out.get("total_cost_usd"),
                "result": str(out.get("result", proc.stderr))[-300:],
            }
        except subprocess.TimeoutExpired:
            info = {"ended": "timeout", "is_error": True}
        except json.JSONDecodeError:  # a line that isn't an event
            info = {"ended": "unreadable output", "is_error": True}
        info["seconds"] = round(time.time() - t0, 1)
        return (gen.read_text() if gen.exists() else None), info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--only", nargs="*", help="case ids")
    ap.add_argument("--repeat", type=int, default=3, help="sessions per case")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per session")
    args = ap.parse_args()
    if not shutil.which("claude"):
        raise SystemExit("claude (Claude Code) isn't on PATH")
    cases = yaml.safe_load((HERE / "cases.yaml").read_text())["cases"]
    log = HERE / "results" / "host" / "sessions.jsonl"
    log.parent.mkdir(exist_ok=True)
    for case in cases:
        if args.only and case["id"] not in args.only:
            continue
        out_dir = HERE / "results" / "host" / case["id"]
        for k in range(1, args.repeat + 1):
            dest = out_dir / f"gen-{k}.py"
            if dest.exists():
                continue
            code, info = session(case, args.model, args.timeout)
            if code is not None:
                out_dir.mkdir(parents=True, exist_ok=True)
                dest.write_text(code)
            row = {
                "case": case["id"],
                "run": k,
                "model": args.model,
                "wrote_gen": code is not None,
                **info,
            }
            with log.open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{case['id']} [{k}/{args.repeat}]: {info['ended']}, "
                  f"{info['seconds']}s, gen.py {'saved' if code else 'missing'}", flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
