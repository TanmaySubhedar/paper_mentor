import json
from datetime import datetime
from pathlib import Path
from typing import Any

from papermentor.config import settings

USAGE_LOG_DIR = Path(settings.vault_path) / ".checkpoints"
USAGE_LOG_PATH = USAGE_LOG_DIR / "usage_log.jsonl"


def _ensure_log_dir() -> None:
    USAGE_LOG_DIR.mkdir(parents=True, exist_ok=True)


def check_budget() -> dict[str, Any]:
    _ensure_log_dir()
    today = datetime.utcnow().date().isoformat()
    tokens_used = 0
    if USAGE_LOG_PATH.exists():
        with USAGE_LOG_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("ts", "").startswith(today):
                    tokens_used += int(record.get("total", 0))
    limit = int(settings.budget.get("daily_token_limit", 0))
    percent_used = float(tokens_used) / max(1, limit)
    status = "ok"
    if percent_used >= float(settings.budget.get("hard_stop_threshold", 0.95)):
        status = "hard_stop"
    elif percent_used >= float(settings.budget.get("soft_warning_threshold", 0.75)):
        status = "warning"
    return {
        "tokens_used_today": tokens_used,
        "tokens_remaining": max(0, limit - tokens_used),
        "status": status,
        "percent_used": percent_used,
    }


def record_token_usage(
    task: str, model: str, input_tokens: int, output_tokens: int, arxiv_id: str
) -> None:
    _ensure_log_dir()
    total = int(input_tokens) + int(output_tokens)
    record = {
        "ts": datetime.utcnow().isoformat(),
        "task": task,
        "model": model,
        "input": input_tokens,
        "output": output_tokens,
        "total": total,
        "arxiv_id": arxiv_id,
    }
    with USAGE_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
