from unittest.mock import MagicMock, patch

import httpx
import pytest
from litellm.exceptions import RateLimitError

from papermentor.tools.llm_utils import call_llm_with_backoff


def _rate_limit_error(headers: dict | None = None) -> RateLimitError:
    response = httpx.Response(
        status_code=429,
        headers=headers or {},
        request=httpx.Request("POST", "https://example.com"),
    )
    return RateLimitError(
        message="rate limited", llm_provider="anthropic", model="claude", response=response
    )


class TestRetryAfterHeaderIsHonored:
    def test_retry_after_seconds_header_is_used_verbatim(self):
        fn = MagicMock(side_effect=[_rate_limit_error({"retry-after": "12"}), "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once_with(12.0)

    def test_retry_after_ms_header_is_converted_to_seconds(self):
        fn = MagicMock(side_effect=[_rate_limit_error({"retry-after-ms": "2500"}), "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once_with(2.5)

    def test_retry_after_http_date_header_is_parsed(self):
        fn = MagicMock(
            side_effect=[_rate_limit_error({"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"}), "ok"]
        )

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once()
        # A date far in the past clamps to 0, never negative.
        assert mock_sleep.call_args.args[0] >= 0.0

    def test_missing_header_falls_back_to_exponential_backoff(self):
        fn = MagicMock(side_effect=[_rate_limit_error(), "ok"])

        with (
            patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep,
            patch("papermentor.tools.llm_utils.random.random", return_value=0.0),
        ):
            result = call_llm_with_backoff(fn, initial_delay=1.0)

        assert result == "ok"
        # attempt 1 -> min(30, 1 * 2**0) + 0 jitter = 1.0
        mock_sleep.assert_called_once_with(1.0)

    def test_rate_limit_like_generic_exception_honors_header(self):
        error = Exception("Error: rate limit exceeded, slow down")
        error.response = httpx.Response(
            status_code=429,
            headers={"retry-after": "5"},
            request=httpx.Request("POST", "https://example.com"),
        )
        fn = MagicMock(side_effect=[error, "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once_with(5.0)

    def test_exhausting_retries_raises(self):
        fn = MagicMock(side_effect=_rate_limit_error({"retry-after": "0.01"}))

        with pytest.raises(RateLimitError):
            call_llm_with_backoff(fn, max_retries=2)

        assert fn.call_count == 3


class TestRetryAfterFromMessageBodyIsHonored:
    """Groq (and other OpenAI-compatible providers) embed the wait time in
    the error message body rather than sending a Retry-After header."""

    GROQ_MESSAGE = (
        'litellm.RateLimitError: RateLimitError: GroqException - '
        '{"error":{"message":"Rate limit reached for model '
        '`llama-3.3-70b-versatile` in organization `org_01hrp3ckxqf12bcb15xt7hvwws` '
        'service tier `on_demand` on tokens per day (TPD): Limit 100000, Used 92622, '
        'Requested 8519. Please try again in 16m25.824s. Need more tokens? Upgrade '
        'to Dev Tier today at https://console.groq.com/settings/billing",'
        '"type":"tokens","code":"rate_limit_exceeded"}}'
    )

    def test_groq_style_message_with_no_headers_is_parsed(self):
        error = _rate_limit_error(headers={})
        error.message = self.GROQ_MESSAGE
        fn = MagicMock(side_effect=[error, "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once()
        # 16m25.824s = 985.824s
        assert mock_sleep.call_args.args[0] == pytest.approx(985.824)

    def test_seconds_only_duration_is_parsed(self):
        error = _rate_limit_error(headers={})
        error.message = "Please try again in 20.5s later."
        fn = MagicMock(side_effect=[error, "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once_with(pytest.approx(20.5))

    def test_hours_minutes_seconds_duration_is_parsed(self):
        error = _rate_limit_error(headers={})
        error.message = "Please try again in 1h2m3s."
        fn = MagicMock(side_effect=[error, "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        assert mock_sleep.call_args.args[0] == pytest.approx(3723.0)

    def test_header_takes_priority_over_message_body(self):
        error = _rate_limit_error(headers={"retry-after": "3"})
        error.message = "Please try again in 16m25.824s."
        fn = MagicMock(side_effect=[error, "ok"])

        with patch("papermentor.tools.llm_utils.time.sleep") as mock_sleep:
            result = call_llm_with_backoff(fn)

        assert result == "ok"
        mock_sleep.assert_called_once_with(3.0)
