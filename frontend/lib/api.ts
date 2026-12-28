import type { ChatEvent } from "./types";

const OFFLINE = "I can't reach the Larder server. Is the backend running?";

async function failed(r: Response): Promise<Error> {
  const body = (await r.json().catch(() => null)) as { message?: string } | null;
  return new Error(body?.message ?? OFFLINE); // no message = the forwarder answered, not our backend
}

function call(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  return fetch(`/api${path}`, {
    method, signal, cache: "no-store",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch((e: unknown) => {
    throw e instanceof DOMException && e.name === "AbortError" ? e : new Error(OFFLINE);
  });
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await call(method, path, body);
  if (!r.ok) throw await failed(r);
  return (await r.json()) as T;
}

/** Sends a chat message and hands over the events as they arrive (one JSON object per line). */
export async function chat(body: { text: string; recipe_id?: number }, onEvent: (e: ChatEvent) => void, signal: AbortSignal): Promise<void> {
  const r = await call("POST", "/chat", body, signal);
  if (!r.ok || !r.body) throw await failed(r);
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    const lines = (rest + (value ?? "")).split("\n");
    rest = done ? "" : (lines.pop() ?? "");
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as ChatEvent);
    if (done) return;
  }
}
