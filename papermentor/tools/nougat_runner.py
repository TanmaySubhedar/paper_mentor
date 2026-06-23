import logging
import subprocess
from pathlib import Path
from typing import Dict

from langchain_core.tools import tool

from papermentor.config import settings


@tool
def extract_text_nougat(pdf_path: str) -> dict[str, object]:
    """Run Nougat on a PDF path and return parsed text if enabled."""
    logger = logging.getLogger(__name__)
    if not settings.nougat_enabled:
        logger.info("Nougat extraction disabled via settings")
        return {"error": "nougat_disabled", "text": None}
    output_dir = Path(pdf_path).resolve().parent / "nougat_output"
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            ["nougat", str(pdf_path), "--out", str(output_dir), "--no-skipping"],
            check=True,
            capture_output=True,
            text=True,
        )
        mmd_files = list(output_dir.glob("*.mmd"))
        if not mmd_files:
            logger.warning("Nougat produced no .mmd output for %s", pdf_path)
            return {"error": "no_mmd_output", "text": None}
        text = mmd_files[0].read_text(encoding="utf-8")
        return {"text": text, "source": "nougat"}
    except subprocess.CalledProcessError as exc:
        logger.exception("Nougat subprocess failed: %s", exc)
        return {"error": str(exc), "text": None}
    except FileNotFoundError as exc:
        logger.exception("Nougat executable not found: %s", exc)
        return {"error": str(exc), "text": None}
