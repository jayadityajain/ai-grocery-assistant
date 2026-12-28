"""One place for "what time is it", so tests can move time forward."""

from datetime import date, datetime


def now() -> datetime:
    return datetime.now()


def today() -> date:
    return now().date()
