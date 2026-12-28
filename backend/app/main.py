"""The server: `uvicorn app.main:app`. No logins, so it must only listen on this computer (127.0.0.1, uvicorn's default)."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import db
from app.api import chat, state
from app.assistant import llm
from app.services.household import AppError


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.migrate()
    yield


app = FastAPI(title="Larder", lifespan=lifespan)
app.include_router(state.router)
app.include_router(chat.router)


@app.exception_handler(AppError)
def app_error(_: Request, e: AppError):
    return JSONResponse({"message": e.message}, status_code=e.status)


@app.exception_handler(RequestValidationError)
def bad_request(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    return JSONResponse({"message": f"That does not look right ({first['loc'][-1]}: {first['msg']})."}, status_code=422)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "chat_ready": llm.ready()}
