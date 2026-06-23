import logging
import random
import time
from typing import Any, Callable

import litellm
from litellm.exceptions import RateLimitError

logger = logging.getLogger(__name__)


def call_llm_with_backoff(
    fn: Callable[..., Any],
    *args: Any,
    max_retries: int = 5,
    initial_delay: float = 1.0,
    **kwargs: Any,
) -> Any:
    """Call an LLM function with exponential backoff on rate limit errors."""
    attempt = 0
    while True:
        try:
            return fn(*args, **kwargs)
        except RateLimitError as exc:
            attempt += 1
            if attempt > max_retries:
                logger.error("LLM rate limit exceeded after %s retries", max_retries)
                raise
            delay = min(30.0, initial_delay * (2 ** (attempt - 1))) + random.random()
            logger.warning(
                "LLM rate limit hit, retrying %s/%s after %.1fs: %s",
                attempt,
                max_retries,
                delay,
                exc,
            )
            time.sleep(delay)
        except Exception as exc:
            text = str(exc).lower()
            if any(
                keyword in text
                for keyword in [
                    "rate limit",
                    "tpm",
                    "tokens per minute",
                    "quota",
                    "rate_limit",
                    "slow down",
                ]
            ):
                attempt += 1
                if attempt > max_retries:
                    logger.error(
                        "LLM rate-limit-like error after %s retries", max_retries
                    )
                    raise
                delay = (
                    min(30.0, initial_delay * (2 ** (attempt - 1))) + random.random()
                )
                logger.warning(
                    "LLM backoff retry %s/%s after %.1fs for rate-limit-like error: %s",
                    attempt,
                    max_retries,
                    delay,
                    exc,
                )
                time.sleep(delay)
                continue
            raise
