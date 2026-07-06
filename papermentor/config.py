import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "models.yaml"


@dataclass
class Settings:
    anthropic_api_key: str
    openai_api_key: str
    vault_path: Path
    nougat_enabled: bool
    models: dict[str, Any]
    budget: dict[str, Any]
    extraction: dict[str, Any]


def _load_models_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError("models.yaml must contain a mapping at top level")
    return data


def _resolve_models(data: dict[str, Any]) -> dict[str, Any]:
    providers = data.get("providers")
    if providers:
        provider_name = os.environ.get("LLM_PROVIDER") or data.get("default_provider")
        if provider_name and provider_name in providers:
            provider_models = providers[provider_name]
            if not isinstance(provider_models, dict):
                raise ValueError(
                    "Provider section must map task names to model configs"
                )
            return provider_models
        if "models" in data:
            return data["models"]
        raise ValueError(
            "models.yaml contains providers but no valid provider was selected. "
            "Set LLM_PROVIDER or provide default_provider."
        )
    if "models" in data:
        return data["models"]
    raise ValueError("models.yaml must contain either 'models' or 'providers' mapping")


def _parse_bool(value: str | None) -> bool:
    if value is None:
        return False
    return value.lower().strip() in {"1", "true", "yes", "on"}


def _expand_vault_path(raw_path: str | None) -> Path:
    if not raw_path:
        raise ValueError("VAULT_PATH must be set in environment")
    path = Path(raw_path).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


_models = _load_models_yaml(_CONFIG_PATH)

settings = Settings(
    anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
    openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
    vault_path=_expand_vault_path(os.environ.get("VAULT_PATH")),
    nougat_enabled=_parse_bool(os.environ.get("NOUGAT_ENABLED")),
    models=_resolve_models(_models),
    budget=_models.get("budget", {}),
    extraction=_models.get("extraction", {}),
)


def get_model_config(task_name: str) -> dict[str, Any]:
    if task_name not in settings.models:
        raise ValueError(f"Unknown model task: {task_name}")
    return settings.models[task_name]


_DEFAULT_LIMITS: dict[str, Any] = {
    # No truncation by default: long inputs are chunk-and-stitched instead.
    # Free-tier providers (groq) opt back into truncation via models.yaml.
    "truncate_chars": None,
    "chunk_chars": 12000,
}


def get_provider_limits() -> dict[str, Any]:
    """Per-provider input-size limits (an optional `limits` key in models.yaml)."""
    configured = settings.models.get("limits") or {}
    return {**_DEFAULT_LIMITS, **configured}
