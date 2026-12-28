# Larder

A kitchen assistant you talk to. Tell it what is at home; it suggests dishes, plans the week and writes the shopping list for any shop.

The loop: **kitchen → week → shopping list → kitchen.** What the planned dinners need, minus what is at home, is the list. Tick things
off and "put away" fills the kitchen. "We cooked it" takes out what was used. Everything can be undone.

## Start it (Windows)

You need Node.js (tested with 24), Python 3.13 and Git. Run these in the project folder.

First time:

```powershell
py -3.13 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm --prefix frontend install
Copy-Item backend\.env.example backend\.env
```

Then put the address and the key of a [LiteLLM](https://docs.litellm.ai) proxy into `backend/.env`. Without them everything except the chat and the cooking steps works.

Every time, in two terminals:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

```powershell
npm --prefix frontend run dev
```

Open <http://localhost:3000>. Voice input needs Chrome or Edge. The data is in one file, `backend/larder.db`, made at the first start;
delete it (with the server stopped) to begin again.

## How it is built

- **Backend** (`backend/app`, FastAPI + SQLite):
  - `food/`: plain functions for amounts, names, aisles and shelf life, allergies. No AI, no database.
  - `services/`: kitchen, shopping list, week, undo. Buttons and chat both use these, so they always agree.
  - `assistant/`: `llm.py` (the only file that talks to a model), `tools.py` (what the AI can do), `agent.py` (one chat turn), `prompt.md`, `guard.py` (limits).
  - `api/`: `state.py` (buttons), `chat.py` (the chat as a stream of JSON lines). `view.py` turns the household into the one JSON the screen shows.
- **Frontend** (`frontend`, Next.js, Tailwind): one screen (`components/shell.tsx`) and a cook page (`app/cook/[id]`). `components/store.tsx` holds the data.
  `lib/timers.ts` keeps the cooking timers going on every page.
  `next.config.ts` forwards `/api` to the backend.

Rules the code keeps to:

- The AI proposes dishes and passes on what you said. **Code** does the sums, dates, aisles and allergy checks.
- Do it and offer undo, instead of asking "are you sure?". One message = one undo.
- Never call a dish "safe": the check reads ingredient names, not the small print on a pack.
- The shopping list is never stored. It is worked out each time, so it cannot be out of date.
- A recipe is never edited; a changed dish is a new one. Steps are written when a dish is first opened.
- Shelf lives are rules of thumb and are shown as such ("about 3 days left").

**Only for your own computer.** There are no logins: one database is one household, and whoever reaches the server can use it. Do not put it
online or start it with `--host 0.0.0.0` as it is.

## Check it

```powershell
cd backend; .venv\Scripts\python.exe -m pytest -q
```

```powershell
cd frontend; npx tsc --noEmit; npm run lint; npm run build
```

The tests use a scripted model and cost nothing. After changing `models.py`, make a migration (in `backend`):
`.venv\Scripts\python.exe -m alembic revision --autogenerate -m "what changed"`. It runs at the next start.

## Costs and limits

The default model is Claude Haiku 5.5 through the proxy, about USD 0.002 for a message; Sonnet 5.5 steps in when Haiku fails. The app stops
at USD 1 a day (`DAILY_USD`). It sends at most 9 requests a minute (`llm_requests_per_minute` in `backend/app/config.py`), and a message takes 2 or 3:
at the limit the chat waits and says so.
