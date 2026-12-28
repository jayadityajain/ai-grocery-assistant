"""Limits for the whole app (there are no logins), so a stuck page or microphone cannot run up the AI bill.

- at most `chat_turns_per_minute` requests in any 60 seconds (kept in memory: one server process),
- one chat message at a time,
- at most `daily_usd` USD of AI calls in 24 hours (read from the cost log, so it survives a restart).
"""

import threading
import time
from collections import deque
from datetime import timedelta

from sqlmodel import Session, func, select

from app.config import settings
from app.models import LlmCallLog
from app.services import clock
from app.services.household import AppError

_lock = threading.Lock()
_recent: deque[float] = deque()
_running = False


def spent_today(session: Session) -> float:
    since = clock.now() - timedelta(hours=24)
    return float(session.exec(select(func.coalesce(func.sum(LlmCallLog.cost_usd), 0.0)).where(LlmCallLog.created_at >= since)).one())


def check(session: Session) -> None:
    """Call before any AI work; raises AppError (429) in plain words."""
    if spent_today(session) >= settings.daily_usd:
        raise AppError("Today's limit for the assistant is used up. The buttons still work, and it is back tomorrow.", 429)
    with _lock:
        now = time.monotonic()
        while _recent and now - _recent[0] > 60:
            _recent.popleft()
        if len(_recent) >= settings.chat_turns_per_minute:
            raise AppError("That was a lot at once. Please wait a minute.", 429)
        _recent.append(now)


def begin(session: Session) -> None:
    """Before a chat turn. Pair every successful begin() with end()."""
    global _running
    with _lock:
        if _running:
            raise AppError("I'm still working on your last message.", 429)
        _running = True
    try:
        check(session)
    except BaseException:
        end()
        raise


def end() -> None:
    global _running
    with _lock:
        _running = False


def reset() -> None:
    """Tests only."""
    with _lock:
        _recent.clear()
    end()
