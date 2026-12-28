"""The ONLY file that talks to an AI model. The proxy speaks the OpenAI API (chat completions + function calling)."""

import json
import threading
import time
from collections import deque
from collections.abc import Generator
from dataclasses import dataclass, field

from app.config import settings

BUSY = "The AI service has reached its limit for this minute. Please try again in a moment."


class LLMError(Exception):
    """The model could not answer (network, proxy limits, bad reply)."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict | None  # None = the model sent arguments that are not valid JSON
    raw_arguments: str = ""


@dataclass
class ToolStarted:
    """Yielded by `stream` when the model begins to write a tool call, so the screen can say what is going on."""

    name: str


class Waiting:
    """Yielded by `stream` when the proxy's limit (requests per minute) is reached and we wait for a free place."""


@dataclass
class LLMReply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    latency_ms: int = 0
    stop: str = "stop"  # "length" = cut off, the answer was too long


def ready() -> bool:
    return bool(settings.litellm_api_key and settings.litellm_base_url)


def price_of(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = settings.llm_price_fallback if model == settings.llm_model_fallback else settings.llm_price_default
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class _Limiter:
    """Proxy limits: N requests per minute and 2 at the same time. Waits (up to max_wait s) instead of failing."""

    def __init__(self):
        self.times: deque[float] = deque()
        self.lock = threading.Lock()
        self.parallel = threading.BoundedSemaphore(settings.llm_max_parallel)

    def full(self) -> bool:
        now = time.monotonic()
        with self.lock:
            return sum(now - t < 60 for t in self.times) >= settings.llm_requests_per_minute

    def acquire(self, max_wait: float = 62.0) -> None:
        deadline = time.monotonic() + max_wait
        while True:
            with self.lock:
                now = time.monotonic()
                while self.times and now - self.times[0] >= 60:
                    self.times.popleft()
                if len(self.times) < settings.llm_requests_per_minute:
                    self.times.append(now)
                    break
                wait = 60 - (now - self.times[0])
            if time.monotonic() + wait > deadline:
                raise LLMError(BUSY)
            time.sleep(min(wait, 2))
        if not self.parallel.acquire(timeout=max(1, deadline - time.monotonic())):
            raise LLMError(BUSY)


_limiter = _Limiter()
_client = None


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        _client = OpenAI(
            api_key=settings.litellm_api_key, base_url=settings.litellm_base_url.rstrip("/") + "/v1",
            timeout=60, max_retries=0,  # we do our own retries so the rate limiter sees every request
        )
    return _client


def _arguments(raw: str) -> dict | None:
    try:
        args = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return None
    return args if isinstance(args, dict) else None


def _seconds(retry_after: str | None) -> int:
    try:
        return max(1, min(60, int(float(retry_after or 20))))
    except ValueError:
        return 20


def stream(messages: list[dict], tools: list[dict], model: str, force: str | None = None) -> Generator[str | ToolStarted | Waiting, None, LLMReply]:
    """One model call. Yields the text as it is written (and a ToolStarted per tool call); RETURNS the whole reply.

    `force` = the name of the tool the model has to use. Tries again after a pause, but only while nothing was shown yet."""
    from openai import APIConnectionError, APIError, APIStatusError, RateLimitError

    last_error = ""
    for attempt in range(3):
        if attempt:
            yield Waiting()
        deadline = time.monotonic() + 62
        while _limiter.full() and time.monotonic() < deadline:
            yield Waiting()  # again and again, so that Stop works while we wait
            time.sleep(1)
        _limiter.acquire(max_wait=5)
        started = time.monotonic()
        text, calls, usage, stop, shown, limited = "", {}, None, "stop", False, 0
        try:
            with _get_client().chat.completions.create(
                model=model, messages=messages, tools=tools, max_tokens=settings.llm_max_output_tokens, temperature=0.4,
                stream=True, stream_options={"include_usage": True},
                tool_choice={"type": "function", "function": {"name": force}} if force else "auto",
                extra_body={"thinking": {"type": "disabled"}},  # on by default through the proxy: costs tokens
            ) as chunks:
                for chunk in chunks:
                    usage = chunk.usage or usage
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    stop = choice.finish_reason or stop
                    if choice.delta.content:
                        text, shown = text + choice.delta.content, True
                        yield choice.delta.content
                    for part in choice.delta.tool_calls or []:
                        call = calls.setdefault(part.index, {"id": "", "name": "", "raw": ""})
                        call["id"] = part.id or call["id"]
                        if part.function and part.function.name and not call["name"]:
                            call["name"], shown = part.function.name, True
                            yield ToolStarted(call["name"])
                        if part.function and part.function.arguments:
                            call["raw"] += part.function.arguments
            return LLMReply(
                text=text, model=model, stop=stop,
                tool_calls=[ToolCall(c["id"] or f"call_{i}", c["name"], _arguments(c["raw"]), c["raw"]) for i, c in sorted(calls.items())],
                input_tokens=getattr(usage, "prompt_tokens", 0) or 0, output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except RateLimitError as e:
            # The limit belongs to the key, and other programs may use the same key. Asking again early only uses up more of it.
            if attempt:
                raise LLMError(BUSY) from e
            limited = _seconds(e.response.headers.get("retry-after"))
        except APIConnectionError as e:  # a timeout too
            last_error = type(e).__name__
        except APIStatusError as e:
            last_error = f"HTTP {e.status_code}"
            if e.status_code < 500:  # 4xx other than 429: retrying will not help
                raise LLMError(f"{last_error}: {str(e)[:200]}") from e
        except APIError as e:  # an error in the middle of the stream
            last_error = type(e).__name__
        finally:
            _limiter.parallel.release()
        if shown:
            break
        for _ in range(limited or 2 ** (attempt + 1)):
            yield Waiting()
            time.sleep(1)
    raise LLMError(f"The assistant could not be reached ({last_error}).")
