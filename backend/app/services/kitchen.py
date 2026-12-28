"""What is at home: adding, using up, throwing out."""

from datetime import date, timedelta

from sqlmodel import Session, select

from app.food import aisles, names, units
from app.models import KitchenItem
from app.services import clock
from app.services.household import AppError, Log

PLACES = ("fridge", "freezer", "cupboard")
NEARLY_NOTHING = 0.04  # 4 g left of 100 g counts as finished


def items(session: Session) -> list[KitchenItem]:
    rows = session.exec(select(KitchenItem)).all()
    return sorted(rows, key=lambda i: (i.use_by or date.max, i.name.lower()))


def get(session: Session, item_id: int) -> KitchenItem:
    row = session.get(KitchenItem, item_id)
    if row is None:
        raise AppError("That is no longer in your kitchen list.", 404)
    return row


def qty(item: KitchenItem) -> units.Qty | None:
    return units.to_qty(item.amount, item.unit)


def words(item: KitchenItem) -> str:
    """"500 g spinach"."""
    return f"{units.amount_label(item.amount, item.unit)} {item.name}".strip()


def add(session: Session, log: Log, name: str, amount: float | None = None, unit: str | None = None,
        place: str | None = None, use_by: date | None = None) -> KitchenItem:
    key = names.key_of(name)
    if not key:
        raise AppError("What is it called?")
    if amount is not None and not 0 < amount <= 100_000:
        raise AppError(f"That amount of {name} does not look right.")
    place = place if place in PLACES else aisles.place_of(key)
    guess = use_by is None
    if guess:
        days = aisles.days_of(key, place)
        use_by = clock.today() + timedelta(days=days) if days else None
    new = units.to_qty(amount, unit)
    for row in session.exec(select(KitchenItem).where(KitchenItem.key == key, KitchenItem.place == place)).all():
        # a new pack with another date stays its own line, so the older one is used first
        if row.use_by != use_by:
            continue
        have = qty(row)
        if new and have:
            same = units.convert(new, have.dim, key)
            if same is None:
                continue
            total = have.amount + same.amount
            row.amount, row.unit = total, have.dim
        elif new:
            row.amount, row.unit = amount, unit
        session.add(row)
        added = units.amount_label(amount, unit)
        log.note("kitchen", "add", f"{added} {name}".strip() + (f", now {units.amount_label(row.amount, row.unit)}" if new and have else ""))
        return row
    row = KitchenItem(name=names.pretty(name), key=key, amount=amount, unit=unit if amount is not None else None, place=place, use_by=use_by, use_by_guess=guess)
    session.add(row)
    session.flush()
    log.note("kitchen", "add", words(row))
    return row


def change_item(session: Session, log: Log, item_id: int, **fields) -> KitchenItem:
    """fields: amount, unit, place, use_by, name. Only the given ones change."""
    row = get(session, item_id)
    if fields.get("name"):
        row.name, row.key = names.pretty(fields["name"]), names.key_of(fields["name"])
    if "amount" in fields:
        if fields["amount"] is not None and fields["amount"] <= 0:
            return remove(session, log, item_id)
        row.amount = fields["amount"]
        row.unit = (fields.get("unit") or row.unit or "piece") if row.amount is not None else None
    if fields.get("place") in PLACES and fields["place"] != row.place:
        row.place = fields["place"]
        if "use_by" not in fields:  # into the freezer: the fridge date no longer applies, and back again
            days = aisles.days_of(row.key, row.place)
            row.use_by, row.use_by_guess = (clock.today() + timedelta(days=days) if days else None), True
    if "use_by" in fields:
        row.use_by, row.use_by_guess = fields["use_by"], False
    session.add(row)
    log.note("kitchen", "change", words(row) + (f", {row.place}" if "place" in fields else ""))
    return row


def remove(session: Session, log: Log, item_id: int) -> KitchenItem:
    row = get(session, item_id)
    session.delete(row)
    session.flush()
    log.note("kitchen", "remove", row.name)
    return row
