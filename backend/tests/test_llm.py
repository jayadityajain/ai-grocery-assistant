"""The model client itself, against a pretend OpenAI client: streaming, tool calls in pieces, retries."""

from types import SimpleNamespace as NS

import httpx
import pytest
from openai import APIConnectionError, BadRequestError, RateLimitError

from app.assistant import llm

REAL_STREAM = llm.stream  # conftest puts a script in its place


def chunk(text=None, call=None, stop=None, usage=None):
    calls = [NS(index=call[0], id=call[1], function=NS(name=call[2], arguments=call[3]))] if call else None
    return NS(usage=usage, choices=[NS(finish_reason=stop, delta=NS(content=text, tool_calls=calls))] if usage is None else [])


class Client:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.asked.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Chunks(answer)


class Chunks(list):
    def __enter__(self):
        return iter(self.run())

    def run(self):
        for c in self:
            if isinstance(c, Exception):
                raise c
            yield c

    def __exit__(self, *_):
        return False


REQUEST = httpx.Request("POST", "http://x")
DOWN = APIConnectionError(request=REQUEST)


@pytest.fixture()
def ask(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm, "_limiter", llm._Limiter())

    def run(client, **more):
        monkeypatch.setattr(llm, "_client", client)
        shown, source = [], REAL_STREAM([], [], "m", **more)
        try:
            while True:
                shown.append(next(source))
        except StopIteration as end:
            return shown, end.value

    return run


def test_text_and_tool_calls_come_in_pieces(ask):
    client = Client([chunk("Hel"), chunk("lo"), chunk(call=(0, "a", "plan", '{"x"')), chunk(call=(0, None, None, ": 1}")), chunk(call=(1, "b", "cut", '{"y')),
                     chunk(stop="length"), chunk(usage=NS(prompt_tokens=7, completion_tokens=3))])
    shown, reply = ask(client, force="plan")
    assert shown == ["Hel", "lo", llm.ToolStarted("plan"), llm.ToolStarted("cut")]
    assert (reply.text, reply.stop, reply.input_tokens, reply.output_tokens) == ("Hello", "length", 7, 3)
    assert [(c.id, c.name, c.arguments) for c in reply.tool_calls] == [("a", "plan", {"x": 1}), ("b", "cut", None)]
    assert client.asked[0]["tool_choice"]["function"]["name"] == "plan"


def test_tries_again_while_nothing_was_shown(ask):
    shown, reply = ask(Client(DOWN, [DOWN], [chunk("Hi")]))
    assert reply.text == "Hi" and any(isinstance(s, llm.Waiting) for s in shown)


def test_does_not_start_over_after_half_an_answer(ask):
    client = Client([chunk("Half"), DOWN], [chunk("Never")])
    with pytest.raises(llm.LLMError):
        ask(client)
    assert len(client.asked) == 1


def test_a_wrong_request_is_not_repeated(ask):
    client = Client(BadRequestError("no", response=httpx.Response(400, request=REQUEST), body=None))
    with pytest.raises(llm.LLMError):
        ask(client)
    assert len(client.asked) == 1


def test_every_place_is_given_back(ask):
    for _ in range(3):  # more often than there are parallel places
        ask(Client([chunk("ok")]))
    with pytest.raises(llm.LLMError):
        ask(Client(DOWN, DOWN, DOWN))
    assert ask(Client([chunk("ok")]))[1].text == "ok"


def test_waits_when_the_minute_is_full(ask, monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_requests_per_minute", 1)
    assert ask(Client([chunk("ok")]))[0] == ["ok"]
    clock = {"t": llm.time.monotonic()}
    monkeypatch.setattr(llm.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(llm.time, "sleep", lambda s: clock.update(t=clock["t"] + s))
    shown, _ = ask(Client([chunk("later")]))
    assert 58 <= sum(isinstance(s, llm.Waiting) for s in shown) <= 62 and shown[-1] == "later"


def test_at_the_limit_it_waits_as_long_as_it_is_told_and_asks_once_more(ask):
    def full():
        return RateLimitError("full", response=httpx.Response(429, request=REQUEST, headers={"retry-after": "30"}), body=None)

    shown, reply = ask(Client(full(), [chunk("ok")]))
    assert reply.text == "ok" and sum(isinstance(s, llm.Waiting) for s in shown) == 31
    client = Client(full(), full(), [chunk("never")])
    with pytest.raises(llm.LLMError, match="limit"):
        ask(client)
    assert len(client.asked) == 2
