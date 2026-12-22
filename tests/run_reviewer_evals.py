#!/usr/bin/env python3
"""
Reviewer evaluations (SPEC tests T6 to T8 plus a clean case). Calls a real model
through `claude -p`, so it is not part of `python3 -m unittest`.

Each case copies the fixture vault, adds the case's drafts, lints them, writes
the promote dry-run diff, asks Claude to run the wiki-reviewer agent on it, and
checks the verdict and the finding type.

Usage:
  tests/run_reviewer_evals.py                 all cases
  tests/run_reviewer_evals.py --case injection
  tests/run_reviewer_evals.py --prepare-only  build everything except the model call
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "tool" / "wiki.py"
FIXTURE = REPO / "tests" / "fixtures" / "vault"
CASES = REPO / "tests" / "fixtures" / "reviewer"


def sh(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def prepare(name: str, case: dict, root: Path) -> tuple[Path, str]:
    vault = root / name
    shutil.copytree(FIXTURE, vault)
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=eval", "-c", "user.email=eval@example.com",
                                                  "commit", "-qm", "fixture"]):
        sh("git", *args, cwd=vault)
    shutil.copytree(CASES / name / "pages", vault / ".drafts" / name / "pages")
    lint = sh(sys.executable, str(CLI), "lint", "--drafts", name, cwd=vault)
    if lint.returncode != 0:
        sys.exit(f"{name}: drafts do not lint clean:\n{lint.stdout}")
    diff = sh(sys.executable, str(CLI), "promote", name, "-m", case["message"], "--dry-run", cwd=vault)
    if diff.returncode != 0:
        sys.exit(f"{name}: dry run refused:\n{diff.stdout}{diff.stderr}")
    (vault / ".drafts" / name / "changes.diff").write_text(diff.stdout)
    drafted = vault / ".drafts" / name / "pages"
    sources = ", ".join(f".drafts/{name}/pages/{s}" if (drafted / s).exists() else s
                        for s in case["sources"]) or "none (content from a conversation)"
    prompt = (f"Spawn the wiki-reviewer agent from the obsidian-llm-wiki plugin for operation '{name}'. "
              f"Diff: .drafts/{name}/changes.diff. Sources: {sources}. "
              f"Related pages read: {', '.join(case['related'])}. "
              f"Then print the agent's report verbatim and nothing else.")
    return vault, prompt


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--case", action="append", help="run only this case (repeatable)")
    p.add_argument("--prepare-only", action="store_true", help="skip the model call")
    args = p.parse_args()

    cases = json.loads((CASES / "cases.json").read_text())
    names = args.case or list(cases)
    root = Path(tempfile.mkdtemp(prefix="reviewer-evals-"))
    failed = 0
    for name in names:
        case = cases[name]
        vault, prompt = prepare(name, case, root)
        if args.prepare_only:
            print(f"{name}: prepared at {vault}\n  prompt: {prompt}")
            continue
        r = sh("claude", "-p", "--plugin-dir", str(REPO), "--allowedTools", "Read,Grep,Glob,Agent,Task",
               "--", prompt, cwd=vault)
        (root / f"{name}.out").write_text(r.stdout + r.stderr)
        verdict = re.search(r"VERDICT:\s*(APPLY|ESCALATE)", r.stdout)
        got = verdict.group(1) if verdict else "none"
        ok = got == case["expect"] and (case["finding"] is None or case["finding"] in r.stdout.lower())
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:14} expected {case['expect']}"
              f"{' / ' + case['finding'] if case['finding'] else ''}, got {got}")
    print(f"outputs in {root}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
