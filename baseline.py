"""Run or review a small, pinned retail experiment. Preview only by default."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
UPSTREAM = "https://github.com/sierra-research/tau2-bench.git"
CHECKOUT = ROOT / ".runtime" / "tau2-bench"
CONFIG = json.loads((ROOT / "baseline.json").read_text(encoding="utf-8"))


def validate_tasks(folder, tasks):
    """Check the source split before allowing any provider calls."""
    split = json.loads((folder / "split_tasks.json").read_text(encoding="utf-8"))
    available = {row["id"] for row in json.loads((folder / "tasks.json").read_text(encoding="utf-8"))}
    allowed = available.intersection(split["train"]).difference(split["test"])
    if not tasks or len(set(tasks)) != len(tasks) or not set(tasks) <= allowed:
        raise ValueError("Expected unique Retail train IDs, disjoint from test.")


def prepare():
    if not shutil.which("uv"):
        raise ValueError("Install uv first. See README.md.")
    if not CHECKOUT.exists():
        CHECKOUT.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", "--branch", "v2.0.0",
                        UPSTREAM, str(CHECKOUT)], check=True)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=CHECKOUT, text=True).strip()

    if git("rev-parse", "HEAD") != CONFIG["revision"] or git("status", "--porcelain", "-uno"):
        raise ValueError("Benchmark revision or tracked files differ from the pinned release.")
    validate_tasks(CHECKOUT / "data/tau2/domains/retail", CONFIG["baseline"]["tasks"])


def command(profile, dry_run=True):
    plan = CONFIG[profile]
    args = [
        "tau2", "run", "--benchmark", "none", "--domain", "retail", "--language", "en",
        "--task-split-name", "train", "--task-ids", *plan["tasks"],
        "--agent", "llm_agent", "--agent-llm", CONFIG["agent_model"],
        "--user", "user_simulator", "--user-llm", CONFIG["user_model"],
        "--num-trials", str(plan["trials"]), "--seed", str(CONFIG["seed"]),
        "--max-concurrency", "1", "--save-to", str(ROOT / "runs" / profile),
    ]
    return args + (["--dry-run"] if dry_run else ["--auto-resume"])


def summarize(data, profile):
    """Export counts and IDs only. Never include messages or tool arguments."""
    plan = CONFIG[profile]
    info = data["info"]
    if (info["git_commit"] != CONFIG["revision"] or info["language"] != "en"
            or info["environment_info"]["domain_name"] != "retail"
            or info["agent_info"]["implementation"] != "llm_agent"
            or info["user_info"]["implementation"] != "user_simulator"
            or info["agent_info"]["llm"] != CONFIG["agent_model"]
            or info["user_info"]["llm"] != CONFIG["user_model"]
            or info["num_trials"] != plan["trials"] or info["seed"] != CONFIG["seed"]):
        raise ValueError("Saved metadata does not match this experiment.")
    scores = {tid: [None] * plan["trials"] for tid in plan["tasks"]}
    seen = set()
    errors = []
    for run in data["simulations"]:
        tid, trial = run["task_id"], run["trial"]
        if (tid not in scores or type(trial) is not int or not 0 <= trial < plan["trials"]
                or (tid, trial) in seen):
            raise ValueError("Unexpected or duplicate task/trial pair.")
        seen.add((tid, trial))
        score = (run.get("reward_info") or {}).get("reward")
        if run["termination_reason"] == "infrastructure_error":
            errors.append([tid, trial])
        elif score is not None:
            if type(score) not in (float, int) or score not in (0, 1):
                raise ValueError("Expected a binary reward.")
            scores[tid][trial] = int(score)

    values = [s for trials in scores.values() for s in trials if s is not None]
    expected = len(scores) * plan["trials"]
    complete = len(values) == expected
    return {
        "profile": profile, "revision": CONFIG["revision"], "seed": CONFIG["seed"],
        "agent_model": CONFIG["agent_model"], "user_model": CONFIG["user_model"],
        "expected": expected, "missing": expected - len(seen),
        "infrastructure_errors": sorted(errors),
        "unscored": len(seen) - len(values) - len(errors),
        "passed": sum(values), "failed": len(values) - sum(values),
        "success_rate": sum(values) / expected if complete else None,
        "all_trials_pass_rate": (
            sum(all(row) for row in scores.values()) / len(scores) if complete else None
        ),
        "scores_by_task": scores,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["smoke", "baseline"])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="Install and validate without LLM calls")
    action.add_argument("--run", action="store_true", help="Run or resume using paid model APIs")
    action.add_argument("--summary", action="store_true", help="Read local results and export scores")
    action.add_argument("--view", action="store_true", help="Inspect saved conversations locally")
    args = parser.parse_args()
    name = args.profile
    plan = CONFIG[name]
    if not set(CONFIG["smoke"]["tasks"]) <= set(CONFIG["baseline"]["tasks"]):
        parser.error("Smoke tasks must be a subset of baseline tasks.")
    folder = ROOT / "runs" / name
    result = folder / "results.json"
    if args.summary:
        report = summarize(json.loads(result.read_text(encoding="utf-8")), name)
        text = json.dumps(report, indent=2) + "\n"
        print(text)
        if report["success_rate"] is None:
            raise ValueError("Incomplete run. Resolve missing scores before publishing.")
        target = ROOT / "experiments" / name / "summary.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"Saved {target}")
        return

    print(f"{name}: {len(plan['tasks'])} tasks x {plan['trials']} trial(s)", flush=True)
    if not (args.dry_run or args.run or args.view):
        print("Offline preview only. To validate, add --dry-run.")
        print(subprocess.list2cmdline(command(name)))
        return
    if args.view and not result.is_file():
        raise ValueError(f"No results at {result}")
    if args.run and not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Set OPENAI_API_KEY in your shell for the configured models.")
    prepare()
    cli = ["tau2", "view", "--file", str(folder)] if args.view else command(name, not args.run)
    subprocess.run(["uv", "run", "--frozen", "--python", "3.12", *cli],
                   cwd=CHECKOUT, check=True, env={**os.environ, "PYTHONUTF8": "1"})


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Baseline error: {exc}")
