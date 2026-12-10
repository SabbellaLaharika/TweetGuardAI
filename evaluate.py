"""Standalone evaluation script that computes aggregate metrics from traces.jsonl."""

import argparse
import json
import os
from pathlib import Path
from typing import Any


def compute_metrics(traces: list[dict[str, Any]]) -> dict[str, float]:
    """Compute task completion, groundedness, and guardrail trigger rates."""
    total = len(traces)
    if total == 0:
        return {
            "task_completion_rate": 0.0,
            "groundedness_score": 0.0,
            "guardrail_trigger_rate": 0.0,
        }

    completed = sum(1 for t in traces if t.get("action_status") == "success")
    passed = sum(1 for t in traces if t.get("guardrail_passed") is True)
    triggered = sum(1 for t in traces if t.get("guardrail_passed") is False)

    return {
        "task_completion_rate": round(completed / total, 4),
        "groundedness_score": round(passed / total, 4),
        "guardrail_trigger_rate": round(triggered / total, 4),
    }


def evaluate(
    traces_path: str | Path = "data/traces.jsonl",
    output_path: str | Path = "metrics.json",
) -> dict[str, float]:
    """Read traces.jsonl, compute aggregate metrics, and write metrics.json."""
    t_path = Path(traces_path)
    o_path = Path(output_path)

    traces: list[dict[str, Any]] = []
    if t_path.exists():
        with t_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    traces.append(json.loads(stripped))

    metrics = compute_metrics(traces)
    o_path.parent.mkdir(parents=True, exist_ok=True)
    o_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics


def main() -> None:
    """CLI entry point for standalone evaluation."""
    parser = argparse.ArgumentParser(description="Evaluate TweetGuardAI execution traces.")
    parser.add_argument(
        "--traces",
        default=os.getenv("TRACES_PATH", "data/traces.jsonl"),
        help="Path to traces.jsonl input file.",
    )
    parser.add_argument(
        "--output",
        default="metrics.json",
        help="Path to metrics.json output file.",
    )
    args = parser.parse_args()

    metrics = evaluate(traces_path=args.traces, output_path=args.output)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
