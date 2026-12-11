"""Unit tests for evaluate.py metric computation."""

import json
from pathlib import Path

from evaluate import evaluate


def test_evaluate_computes_exact_ratios(tmp_path: Path) -> None:
    traces_path = tmp_path / "traces.jsonl"
    metrics_path = tmp_path / "metrics.json"

    # 10 runs: 2 guardrail failures, 1 action failure (9/10 success, 8/10 grounded, 2/10 triggered)
    entries = []
    for i in range(10):
        entries.append(
            {
                "timestamp": "2026-10-15T00:00:00+00:00",
                "row_id": f"r-{i}",
                "raw_text": "raw",
                "llm_text": "llm",
                "guardrail_passed": i >= 2,
                "guardrail_failure_reason": None if i >= 2 else "Length failed",
                "final_posted_text": "llm" if i >= 2 else "raw",
                "action_status": "error" if i == 9 else "success",
            }
        )

    traces_path.write_text(
        "\n".join(json.dumps(e) for e in entries) + "\n",
        encoding="utf-8",
    )

    result = evaluate(traces_path=traces_path, output_path=metrics_path)
    assert result == {
        "task_completion_rate": 0.9,
        "groundedness_score": 0.8,
        "guardrail_trigger_rate": 0.2,
    }
    assert json.loads(metrics_path.read_text(encoding="utf-8")) == result
