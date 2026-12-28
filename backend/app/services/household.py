"""The household itself, and undo.

Every change (from the chat or from a button) runs inside `with change(session) as log:`. That takes a picture of the
household before, and saves it when something really changed. Undo puts the picture back. Nothing in this app costs
money, so "do it and offer undo" is kinder than "are you sure?".
"""

from contextlib import contextmanager
from datetime import date, datetime

from sqlmodel import Session, col, delete, select

from app.models import Change, Household, KitchenItem, ListItem, ListMark, Meal

_TABLES = {"kitchen": KitchenItem, "meals": Meal, "list": ListItem, "marks": ListMark}
_PROFILE = ("people", "diet", "avoid", "notes", "set_up")
KEEP_CHANGES = 40


class AppError(Exception):
    """Something the customer asked for that cannot be done; `message` is plain English."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def get(session: Session) -> Household:
    row = session.exec(select(Household)).first()
    if row is None:
        row = Household()
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def _plain(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def snapshot(session: Session) -> dict:
    home = get(session)
    out = {"home": {k: getattr(home, k) for k in _PROFILE}}
    for name, table in _TABLES.items():
        out[name] = [{k: _plain(v) for k, v in row.model_dump().items()} for row in session.exec(select(table)).all()]
    return out


def _restore(session: Session, snap: dict) -> None:
    home = get(session)
    for k, v in snap["home"].items():
        setattr(home, k, v)
    session.add(home)
    for name, table in _TABLES.items():
        session.exec(delete(table))
        for row in snap[name]:
            session.add(table.model_validate(row))  # turns the date texts back into dates


class Log(list):
    """The lines of one change: [{area: "kitchen", op: "add", text: "3 onions"}]. `change` is set when it was saved."""

    change: Change | None = None

    def note(self, area: str, op: str, text: str) -> None:
        self.append({"area": area, "op": op, "text": text})


@contextmanager
def change(session: Session, join: Change | None = None):
    """`join`: the change made a moment ago in the same chat turn. When nothing else happened since, this one becomes part
    of it, so one message is one undo."""
    before = snapshot(session)
    log = Log()
    try:
        yield log
    except Exception:
        session.rollback()
        raise
    session.flush()
    if snapshot(session) == before:
        session.commit()
        return
    home = get(session)
    # Always a number never used before, so an undone change can never look like the newest one again.
    top = session.exec(select(Change.version_after).order_by(col(Change.version_after).desc())).first() or 0
    version = max(top, home.version) + 1
    if join is not None and not join.undone and join.version_after == home.version:
        row = join
        row.lines, row.version_after = [*join.lines, *log], version
    else:
        row = Change(lines=list(log), before=before, version_before=home.version, version_after=version)
    home.version = version
    session.add(row)
    session.add(home)
    session.flush()
    old = session.exec(select(Change.id).order_by(col(Change.id).desc()).offset(KEEP_CHANGES)).all()
    if old:
        session.exec(delete(Change).where(col(Change.id).in_(old)))
    session.commit()
    session.refresh(row)
    log.change = row


def undoable(session: Session) -> int | None:
    """The one change that can be undone now: the newest. After an undo, the one before it is next."""
    home = get(session)
    row = session.exec(select(Change).where(Change.version_after == home.version, Change.undone == False)).first()  # noqa: E712
    return row.id if row else None


def undo(session: Session, change_id: int | None = None) -> Change:
    newest = undoable(session)
    if newest is None or (change_id is not None and change_id != newest):
        raise AppError("Something else changed after that, so it can no longer be undone by itself. Undo the newer change first.", 409)
    row = session.get(Change, newest)
    _restore(session, row.before)
    home = get(session)
    home.version = row.version_before
    row.undone = True
    session.add(home)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row
