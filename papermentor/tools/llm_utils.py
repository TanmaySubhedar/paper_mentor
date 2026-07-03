import email.utils
import logging
import random
import re
import time
from datetime import datetime
from typing import Any, Callable, Optional

import litellm
from litellm.exceptions import RateLimitError

logger = logging.getLogger(__name__)

RATE_LIMIT_KEYWORDS = (
    "rate limit",
    "tpm",
    "tokens per minute",
    "quota",
    "rate_limit",
    "slow down",
)

# Matches Go-duration-style waits providers (e.g. Groq) embed in the error
# message body instead of a Retry-After header, e.g. "try again in 16m25.824s".
_MESSAGE_DURATION_RE = re.compile(
    r"try again in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?",
    re.IGNORECASE,
)


def _parse_retry_after(raw_value: str) -> Optional[float]:
    """Parse a Retry-After header value: either delta-seconds or an HTTP-date."""
    raw_value = raw_value.strip()
    try:
        return max(0.0, float(raw_value))
    except ValueError:
        pass
    try:
        parsed = email.utils.parsedate_to_datetime(raw_value)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    now = datetime.now(parsed.tzinfo) if parsed.tzinfo else datetime.utcnow()
    return max(0.0, (parsed - now).total_seconds())


def _retry_after_from_message(message: str) -> Optional[float]:
    """Parse a wait time embedded in the error message body, e.g. Groq's
    'Please try again in 16m25.824s' (no Retry-After header is sent)."""
    match = _MESSAGE_DURATION_RE.search(message)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    if hours is None and minutes is None and seconds is None:
        return None
    total = (
        (float(hours) * 3600 if hours else 0.0)
        + (float(minutes) * 60 if minutes else 0.0)
        + (float(seconds) if seconds else 0.0)
    )
    return total if total > 0 else None


def _retry_after_from_exception(exc: Exception) -> Optional[float]:
    """Determine the server-provided wait time for a rate-limit error.

    Checks the `Retry-After` (delta-seconds or HTTP-date, per RFC 9110) and
    `Retry-After-Ms` response headers first, then falls back to parsing a
    wait time out of the error message body for providers (e.g. Groq) that
    report it there instead of via headers.
    """
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        raw = headers.get("retry-after-ms")
        if raw:
            delay = _parse_retry_after(raw)
            if delay is not None:
                return delay / 1000.0

        raw = headers.get("retry-after")
        if raw:
            delay = _parse_retry_after(raw)
            if delay is not None:
                return delay

    return _retry_after_from_message(str(exc))


def call_llm_with_backoff(
    fn: Callable[..., Any],
    *args: Any,
    max_retries: int = 5,
    initial_delay: float = 1.0,
    **kwargs: Any,
) -> Any:
    """Call an LLM function, retrying on rate limits.

    Honors the wait time the provider reports — via the `Retry-After` /
    `Retry-After-Ms` response headers, or embedded in the error message body
    for providers (e.g. Groq) that don't send a header. Falls back to
    exponential backoff with jitter only when neither source gives us a wait
    time to respect.
    """
    attempt = 0
    while True:
        try:
            return fn(*args, **kwargs)
        except RateLimitError as exc:
            attempt += 1
            if attempt > max_retries:
                logger.error("LLM rate limit exceeded after %s retries", max_retries)
                raise
            delay = _retry_after_from_exception(exc)
            if delay is not None:
                logger.warning(
                    "LLM rate limit hit, honoring provider-reported wait=%.1fs (%s/%s): %s",
                    delay,
                    attempt,
                    max_retries,
                    exc,
                )
            else:
                delay = min(30.0, initial_delay * (2 ** (attempt - 1))) + random.random()
                logger.warning(
                    "LLM rate limit hit (no provider-reported wait time), backing off %.1fs (%s/%s): %s",
                    delay,
                    attempt,
                    max_retries,
                    exc,
                )
            time.sleep(delay)
        except Exception as exc:
            text = str(exc).lower()
            if any(keyword in text for keyword in RATE_LIMIT_KEYWORDS):
                attempt += 1
                if attempt > max_retries:
                    logger.error(
                        "LLM rate-limit-like error after %s retries", max_retries
                    )
                    raise
                delay = _retry_after_from_exception(exc)
                if delay is not None:
                    logger.warning(
                        "LLM retry %s/%s honoring provider-reported wait=%.1fs for rate-limit-like error: %s",
                        attempt,
                        max_retries,
                        delay,
                        exc,
                    )
                else:
                    delay = (
                        min(30.0, initial_delay * (2 ** (attempt - 1))) + random.random()
                    )
                    logger.warning(
                        "LLM backoff retry %s/%s after %.1fs (no provider-reported wait time) for rate-limit-like error: %s",
                        attempt,
                        max_retries,
                        delay,
                        exc,
                    )
                time.sleep(delay)
                continue
            raise
