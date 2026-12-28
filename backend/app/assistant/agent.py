"""One chat turn: the model answers and picks tools, code does the work. A generator of events for the screen:

{type: text, delta} · {type: clear} (take back what was written so far) · {type: working, label} · {type: card, card}
{type: state, state} · {type: done, message}
"""

import json
import re
import unicodedata
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.assistant import guard, llm, tools
from app.config import settings
from app.food import units
from app.models import ChatMessage, LlmCallLog, Meal, Recipe
from app.services import clock, household, kitchen, meals, shopping
from app.services.household import AppError
from app.view import state

PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8")
DOWN = "I can't reach my brain right now. The buttons still work; please try me again in a minute."
TOO_LONG = "That was too much in one go. Can you ask for it in smaller parts?"

# "I've added...", "I planned...", "Done, removed...": only true when a tool changed something
# English, German and Hindi (see _claims), the languages of the voice menu
_CLAIMS = re.compile(r"\b(?:i|i've|i have|we've)\s+(?:just |now |also )?(added|removed|changed|updated|put|set|planned|moved|swapped|replaced|saved|noted|marked|ticked)\b"
                     r"|\bi(?:'ll| will)\s+(?:remember|note|make a note|keep (?:that|this|it) in mind)\b"
                     r"|^(?:done|added|removed|updated|planned|moved|swapped|saved|noted)\b(?!\?)"
                     r"|^(?:erledigt|notiert|gemerkt|gespeichert|hinzugefügt|eingetragen|entfernt|geplant|eingeplant)\b(?!\?)"
                     r"|\b(?:merke ich mir|ich merke mir|notiere ich|ich notiere)\b"
                     r"|\b(?:ich habe?|habe? ich|ich hab's)\b(?:(?!\b(?:nicht|nichts|kein\w*)\b)[^.!?]){0,80}?"
                     r"\b(?:notiert|gemerkt|gespeichert|hinzugefügt|eingetragen|entfernt|gestrichen|geplant|eingeplant|geändert|aktualisiert|verschoben|ersetzt|getauscht|gesetzt)\b", re.I)
# only words about the change itself: "Noted, she does not eat mushrooms" is a claim all the same
_DENIES = re.compile(r"\b(nothing|haven't|hasn't|didn't|couldn't|nichts|konnte)\b", re.I)

# Hindi says it with two verbs, "जोड़ दिया"; a denial has another form ("नहीं जोड़ा"), so it needs no list of its own.
# No \b here: Python takes Hindi vowel signs for the end of a word. The second line is Hindi in Latin letters.
_CLAIMS_HI = re.compile(r"(?:जोड़|हटा|बदल|लिख|(?:ऐड|एड|अपडेट|सेव|नोट|प्लान|रिमूव|दर्ज|शामिल|सेट|मार्क)\s+कर|(?:सूची|लिस्ट|किचन|रसोई|योजना|प्लान)[^।.!?]{0,30}\s(?:डाल|रख|बना|निकाल))"
                        r"\s+(?:दिया|दी|दिए|दिये|लिया|ली|लिए|लिये|चुका|चुकी)(?!\s+जाए)"
                        r"|याद\s+(?:रखूँगा|रखूंगा|रखूँगी|रखूंगी|रख\s+लिया)"
                        r"|\b(?:jod|hata|badal|likh|(?:add|update|save|note|plan|remove|set|mark)\s+kar)\s+(?:diya|di|diye|liya|li|liye)\b"
                        r"|\byaad\s+rakh(?:unga|oonga|ungi|oongi)\b", re.I)
_BY_THE_CUSTOMER = re.compile(r"(?:आपने|तुमने|अगर|यदि|क्या)|\b(?:aapne|apne|tumne|agar|kya)\b", re.I)


def _claims(text: str) -> bool:
    """Does the answer say that something was changed?"""
    text = unicodedata.normalize("NFC", text.strip())  # ड़ can be written as one sign or as two
    if _CLAIMS.search(text) and not _DENIES.search(text):
        return True
    # "अगर आपने दूध हटा दिया है" and questions are about the customer, so look at each sentence by itself
    return any(_CLAIMS_HI.search(s) and not _BY_THE_CUSTOMER.search(s) for s in re.split(r"[।.!\n]+", text))


# ----- what the model sees -----


def _flat(text: object, limit: int = 200) -> str:
    """Text from the customer made safe for one line of the prompt: no line breaks, so it cannot look like a new rule."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", str(text or ""))).strip()[:limit]


def _dish_line(session: Session, m: Meal) -> str:
    r = session.get(Recipe, m.recipe_id)
    return f"[meal {m.id}, recipe {r.id}] {_flat(r.title, 90)}, for {m.servings}" + (", cooked" if m.cooked_at else "")


def live_state(session: Session, recipe_id: int | None = None) -> str:
    today = clock.today()
    home = household.get(session)
    ahead, unanswered = meals.recent(session)
    buy, check, shelves = shopping.work_out(session)
    out = [f"LIVE STATE\nToday is {today:%A} {today.isoformat()}, {clock.now():%H:%M}.",
           f"Household: {home.people} people. Way of eating: {home.diet}. Never: {_flat(', '.join(home.avoid)) or 'nothing named'}."
           + (f" Tastes: {_flat(home.notes, 400)}" if home.notes else "")]
    out.append("Kitchen, soonest date first:" if shelves else "Kitchen: empty so far.")
    for s in shelves[:120]:
        i = s.item
        when = f", use by {i.use_by.isoformat()}{' (guess)' if i.use_by_guess else ''}" if i.use_by else ""
        late = " PAST ITS DATE" if i.use_by and i.use_by < today else " USE SOON" if i.use_by and (i.use_by - today).days <= 2 else ""
        out.append(f"- [{i.id}] {_flat(i.name, 60)}: {units.amount_label(i.amount, i.unit) or 'amount unknown'}, {i.place}{when}{late}"
                   + (", used by a planned dinner" if s.used_by else ""))
    out.append("Week:")
    for n in range(max(meals.DAYS_SHOWN, (max((m.day for m in ahead), default=today) - today).days + 1)):
        day = today + timedelta(days=n)
        dishes = [_dish_line(session, m) for m in ahead if m.day == day]
        if dishes or n < meals.DAYS_SHOWN:
            out.append(f"- {day:%A} {day.isoformat()}: {'; '.join(dishes) or 'nothing planned'}")
    if unanswered:
        out.append("Planned before today, not marked as cooked: " + "; ".join(f"{m.day.isoformat()} {_dish_line(session, m)}" for m in unanswered))
    out.append("Shopping list: " + (", ".join(f"{l.label} {_flat(l.name, 60)}".strip() + (" (ticked)" if l.ticked else "") for l in buy) or "empty"))
    if check:
        out.append("To check at home (amount unknown): " + ", ".join(_flat(l.name, 60) for l in check))
    saved = meals.saved_recipes(session)[:30]
    if saved:
        out.append("Saved recipes: " + "; ".join(f"[recipe {r.id}] {_flat(r.title, 90)}" for r in saved))
    cooked = session.exec(select(Meal).where(Meal.day < today, Meal.day >= today - timedelta(days=14)).order_by(col(Meal.day).desc())).all()
    recent = list(dict.fromkeys(_flat(session.get(Recipe, m.recipe_id).title, 90) for m in cooked))
    if recent:
        out.append("Recent dishes: " + "; ".join(recent))
    if already := _already(session):
        out += ["Done by the app earlier in this chat, oldest first (all of it is in the lists above already, never do it again):", *already]
    recipe = session.get(Recipe, recipe_id) if recipe_id else None
    if recipe:
        meal = meals.open_meal(session, recipe.id)
        done = not meal and any(m.recipe_id == recipe.id and m.cooked_at for m in ahead)
        out.append(f"The customer has this dish open: \"it\" and \"this\" mean [recipe {recipe.id}]. If they say they cooked or made it: "
                   + (f"call cooked with meal_id {meal.id}." if meal else "it is marked as cooked already." if done else f"call cooked with recipe_id {recipe.id}.")
                   + f" The dish: {_flat(recipe.title, 90)}, for {recipe.servings}, "
                   f"{recipe.minutes} min. Ingredients: " + ", ".join(f"{units.amount_label(i['amount'], i['unit'])} {_flat(i['name'], 60)}".strip() for i in recipe.ingredients)
                   + (". Steps: " + " ".join(f"{n}. {_flat(s['text'], 300)}" for n, s in enumerate(recipe.steps, 1)) if recipe.steps else ""))
    return "\n".join(out)


def _history(session: Session) -> list[dict]:
    rows = session.exec(select(ChatMessage).order_by(col(ChatMessage.id).desc()).limit(settings.history_turns * 2)).all()
    out = [{"role": r.role, "content": r.text or "(cards on the screen)"} for r in reversed(rows)]
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def _already(session: Session) -> list[str]:
    """What earlier messages did. It stands with the live state and not in the assistant's own words: there the model takes it
    for something it made up, and does everything a second time."""
    rows = session.exec(select(ChatMessage).where(ChatMessage.memo != "").order_by(col(ChatMessage.id).desc()).limit(settings.history_turns)).all()
    return [f"- {_flat(r.memo, 700)}" for r in reversed(rows)]


def _log(session: Session, model: str, purpose: str, reply: llm.LLMReply | None, error: str = "") -> None:
    session.add(LlmCallLog(
        model=model, purpose=purpose, error=error[:300], input_tokens=reply.input_tokens if reply else 0, output_tokens=reply.output_tokens if reply else 0,
        cost_usd=llm.price_of(model, reply.input_tokens, reply.output_tokens) if reply else 0.0, latency_ms=reply.latency_ms if reply else 0,
    ))
    session.commit()  # also: nothing is held open while the model thinks, so the buttons keep working


# ----- a turn -----


class _Turn:
    def __init__(self, session: Session, recipe_id: int | None = None):
        self.session = session
        self.ctx = tools.Ctx(session, open_recipe=recipe_id)
        self.text = ""

    def cards(self) -> list[dict]:
        out = []
        if self.ctx.dishes:
            out.append({"kind": "dishes", "recipe_ids": list(dict.fromkeys(self.ctx.dishes))})
        if self.ctx.change:
            out.append({"kind": "changes", "change_id": self.ctx.change.id, "lines": list(self.ctx.change.lines)})
        return out

    def remember(self) -> ChatMessage | None:
        cards = self.cards()
        text = self.text.strip()
        if not text and not cards:
            return None
        memo = []
        for r in (self.session.get(Recipe, i) for i in dict.fromkeys(self.ctx.dishes)):
            memo.append(f"showed the idea [recipe {r.id}] {r.title}")
        if self.ctx.change:
            memo.append("changed: " + ", ".join(f"{l['area']} {l['op']} {l['text']}" for l in self.ctx.change.lines))
        row = ChatMessage(role="assistant", text=text, cards=cards, memo="; ".join(memo)[:1500])
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row


def _ask(messages: list[dict], model: str, turn: _Turn) -> Iterator[dict]:
    """One model call; passes the text on and returns the reply."""
    gap = "\n\n" if turn.text else ""
    source = llm.stream(messages, tools.specs(), model)
    try:
        while True:
            part = next(source)
            if isinstance(part, llm.Waiting):
                yield {"type": "working", "label": "Many questions this minute, waiting for a free place"}
                continue
            if isinstance(part, llm.ToolStarted):
                if part.name in tools.TOOLS:
                    yield {"type": "working", "label": tools.TOOLS[part.name][2]}
                continue
            part, gap = gap + part, ""
            turn.text += part
            yield {"type": "text", "delta": part}
    except StopIteration as end:
        return end.value
    finally:
        source.close()


def run_turn(session: Session, text: str, recipe_id: int | None = None) -> Iterator[dict]:
    """The caller holds guard.begin(); this lets go of it, also when the customer closes the page half-way."""
    turn = _Turn(session, recipe_id)
    finished = False
    try:
        hindi = "\nThe customer's newest message is in Hindi: write your whole answer in Hindi." if re.search(r"[\u0900-\u097f]", text) else ""
        messages = [{"role": "system", "content": PROMPT + "\n" + live_state(session, recipe_id) + hindi}, *_history(session), {"role": "user", "content": text}]
        session.add(ChatMessage(role="user", text=text))
        session.commit()
        yield {"type": "working", "label": "Thinking"}
        yield from _loop(turn, messages)
        row = turn.remember()
        finished = True
        yield {"type": "done", "message": {"id": row.id, "role": "assistant", "text": row.text, "cards": row.cards}}
    finally:
        try:
            if not finished:
                turn.remember()  # what was done stays done, and stays undoable
        finally:
            guard.end()


def _loop(turn: _Turn, messages: list[dict]) -> Iterator[dict]:
    session, ctx = turn.session, turn.ctx
    model, broken, nudged = settings.llm_model_default, 0, False
    for step in range(settings.llm_max_tool_steps + 3):
        before = turn.text
        try:
            reply = yield from _ask(messages, model, turn)
        except llm.LLMError as e:
            _log(session, model, "chat", None, str(e))
            if turn.text != before:
                turn.text = before
                yield from _rewrite(turn)
            if model != settings.llm_model_fallback and str(e) != llm.BUSY:
                model = settings.llm_model_fallback
                continue
            yield from _say(turn, llm.BUSY if str(e) == llm.BUSY else DOWN)
            return
        _log(session, model, "chat", reply)

        if not reply.tool_calls:
            claim = not ctx.change and not ctx.dishes and _claims(reply.text)
            if claim and not nudged:
                nudged = True
                turn.text = before
                yield from _rewrite(turn)
                messages += [{"role": "assistant", "content": reply.text},
                             {"role": "user", "content": "[Note from the app, not from the customer: no tool ran, so nothing was changed. Call the right tool now, "
                                                         "or say honestly that nothing changed. Do not mention this note.]"}]
                continue
            if not turn.text.strip():
                yield from _say(turn, "Done." if ctx.change else "Here you go." if ctx.dishes else "Sorry, I lost my thread. Can you say that again?")
            return
        if step >= settings.llm_max_tool_steps:
            yield from _say(turn, TOO_LONG)
            return

        messages.append({"role": "assistant", "content": reply.text or None, "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.arguments or {})}} for c in reply.tool_calls]})
        if turn.text != before:  # "Let me look..." was fine while it worked; the answer comes after the tools
            turn.text = before
            yield from _rewrite(turn)
        for call in reply.tool_calls:
            if call.arguments is None:
                broken += 1
                answer = ("Error, nothing was changed: your answer was cut off because it was too long. Do half of it now, the rest in a second call."
                          if reply.stop == "length" else "Error, nothing was changed: the arguments were not valid JSON.")
            else:
                had = turn.cards()
                answer = tools.run(ctx, call.name, call.arguments)
                if turn.cards() != had:
                    yield {"type": "state", "state": state(session)}
                    for card in turn.cards():
                        if card not in had:
                            yield {"type": "card", "card": card}
                    if had and had[0]["kind"] == "dishes" and not ctx.dishes:
                        yield {"type": "card", "card": {"kind": "dishes", "recipe_ids": []}}  # planned after all: no longer an idea
                    session.commit()
            messages.append({"role": "tool", "tool_call_id": call.id, "content": answer})
        if broken >= 2:
            model = settings.llm_model_fallback  # the small model keeps sending broken arguments
        yield {"type": "working", "label": "Thinking"}
    yield from _say(turn, TOO_LONG)


def _say(turn: _Turn, text: str) -> Iterator[dict]:
    part = ("\n\n" if turn.text else "") + text
    turn.text += part
    yield {"type": "text", "delta": part}


def _rewrite(turn: _Turn) -> Iterator[dict]:
    yield {"type": "clear"}
    if turn.text:
        yield {"type": "text", "delta": turn.text}


# ----- cooking steps -----


class _Step(BaseModel):
    text: str = Field(max_length=500)
    minutes: int | None = Field(default=None, ge=1, le=600, description="Only when the cook has to wait or stir for that long: a timer button appears")


class WriteSteps(BaseModel):
    """Write down how the dish is cooked."""

    steps: list[_Step] = Field(min_length=2, max_length=14)


STEPS_PROMPT = """You write the cooking steps for one dish, for a home cook who reads them on a phone beside the stove.
- 4 to 9 steps in the order things really happen: what takes longest starts first. One thing to do per step, one or two short sentences.
- Use exactly the listed ingredients, and all of them. Do not write their amounts (the page shows them, for any number of people).
- Say heat levels, oven temperature in °C (with "fan" value), and how it looks or smells when it is ready. Meat, poultry, fish and reheated rice: say how to tell that it is cooked through.
- `minutes` only for a real wait."""


def write_steps(session: Session, recipe: Recipe) -> None:
    """Fills in recipe.steps with one model call (cheap: done once per dish, when it is first opened)."""
    listed = "\n".join(f"- {units.amount_label(i['amount'], i['unit'])} {i['name']}" for i in recipe.ingredients)
    messages = [{"role": "system", "content": STEPS_PROMPT},
                {"role": "user", "content": f"{recipe.title}, for {recipe.servings}, about {recipe.minutes} minutes in total.\n{listed}"}]
    spec = tools.spec_of("write_steps", WriteSteps)
    session.commit()
    for model in (settings.llm_model_default, settings.llm_model_fallback):
        source = llm.stream(messages, [spec], model, force="write_steps")
        try:
            while True:
                next(source)
        except StopIteration as end:
            reply = end.value
        except llm.LLMError as e:
            _log(session, model, "steps", None, str(e))
            continue
        _log(session, model, "steps", reply)
        try:
            steps = WriteSteps.model_validate(reply.tool_calls[0].arguments if reply.tool_calls else None).steps
        except ValueError:
            continue
        recipe.steps = [s.model_dump() for s in steps]
        session.add(recipe)
        session.commit()
        return
    raise AppError("I could not write the steps just now. Please try again in a minute.", 503)
