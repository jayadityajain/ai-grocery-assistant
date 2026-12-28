"""The chat: one POST per message, answered as a stream with one JSON object per line."""

import json
import logging
import threading

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, delete, select
from starlette.concurrency import iterate_in_threadpool

from app.assistant import agent, guard, llm
from app.db import get_session
from app.models import Change, ChatMessage
from app.services import meals
from app.services.household import AppError
from app.view import recipe_view

router = APIRouter(prefix="/api", tags=["chat"])
Db = Depends(get_session)
log = logging.getLogger("uvicorn.error")
NO_KEY = "The assistant needs an API key in backend/.env. The buttons work without it."


@router.get("/chat")
def get_chat(session: Session = Db):
    rows = session.exec(select(ChatMessage).order_by(col(ChatMessage.id).desc()).limit(40)).all()
    undone = set(session.exec(select(Change.id).where(Change.undone == True)).all())  # noqa: E712
    return {"messages": [{"id": r.id, "role": r.role, "text": r.text, "cards": [{**c, "undone": c.get("change_id") in undone} for c in r.cards]} for r in reversed(rows)]}


_cleared: list[dict] = []  # the conversation cleared last, for undo. Only in memory: gone when the server stops


@router.delete("/chat")
def clear_chat(session: Session = Db):
    """Forgets the conversation. The kitchen, the week and the list stay."""
    rows = session.exec(select(ChatMessage)).all()
    if rows:
        _cleared[:] = [r.model_dump() for r in rows]
        session.exec(delete(ChatMessage))
        session.commit()
    return {"ok": True}


@router.post("/chat/restore")
def restore_chat(session: Session = Db):
    """Undo for "Clear the chat", as long as no new conversation has begun."""
    if not _cleared or session.exec(select(ChatMessage)).first():
        raise AppError("The old chat can no longer be brought back.", 409)
    session.add_all([ChatMessage(**r) for r in _cleared])
    session.commit()
    _cleared.clear()
    return get_chat(session)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=6000)  # long enough for a pasted recipe
    recipe_id: int | None = None  # the dish that is open on the screen


@router.post("/chat")
def post_chat(body: ChatIn, session: Session = Db):
    if not llm.ready():
        raise AppError(NO_KEY, 503)
    text = body.text.strip()
    if not text:
        raise AppError("Say or type something first.")
    guard.begin(session)
    turn = agent.run_turn(session, text, body.recipe_id)

    async def lines():
        try:
            async for event in iterate_in_threadpool(turn):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception:
            log.exception("chat turn failed")
            yield json.dumps({"type": "error", "message": "Something went wrong on my side. Please try again."}) + "\n"
        finally:
            turn.close()  # the page was closed or Stop was pressed: finish tidily
            guard.end()  # if it never started, its own clean-up did not run

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


_one_at_a_time = threading.Lock()


@router.post("/recipes/{recipe_id}/steps")
def recipe_steps(recipe_id: int, session: Session = Db):
    """How to cook it. Written by the AI when a dish is opened for the first time, then kept."""
    recipe = meals.get_recipe(session, recipe_id)
    if not recipe.steps:
        if not llm.ready():
            raise AppError(NO_KEY, 503)
        with _one_at_a_time:
            session.refresh(recipe)
            if not recipe.steps:  # a second click waited here and finds them written
                guard.check(session)
                agent.write_steps(session, recipe)
    return recipe_view(session, recipe)
