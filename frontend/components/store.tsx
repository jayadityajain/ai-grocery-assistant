"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { api, chat } from "@/lib/api";
import type { Card, Change, Message, State } from "@/lib/types";
import { stored } from "@/lib/stored";
import { getVoice, serverVoice, subscribeVoice } from "@/lib/voice/settings";
import { hush, speak } from "@/lib/voice/tts";

export type Tab = "chat" | "week" | "list" | "kitchen";
type Live = { text: string; working: string | null; cards: Card[] };
type Toast = { id: number; text: string; undo: "change" | "chat" | null; bad: boolean };
type Method = "POST" | "PUT" | "PATCH" | "DELETE";

type Store = {
  state: State | null;
  /** the server could not be reached at the start */
  offline: string | null;
  reload: () => void;
  /** a button: does it, shows the new state, and offers undo. true = it worked */
  act: (method: Method, path: string, body?: unknown, say?: string | null) => Promise<boolean>;
  undo: () => Promise<void>;

  messages: Message[];
  live: Live | null;
  send: (text: string, recipeId?: number) => Promise<void>;
  stop: () => void;
  clearChat: () => Promise<void>;
  restoreChat: () => Promise<void>;

  tab: Tab;
  setTab: (t: Tab) => void;
  dish: { recipeId: number; mealId?: number } | null;
  openDish: (d: { recipeId: number; mealId?: number } | null) => void;
  toast: Toast | null;
  tell: (text: string, bad?: boolean) => void;
};

const lastTab = stored<Tab>("larder-tab", "chat", () => sessionStorage); // a reload opens the same page again
const Context = createContext<Store | null>(null);

export function useLarder(): Store {
  const store = useContext(Context);
  if (!store) throw new Error("useLarder outside of LarderProvider");
  return store;
}

export const useVoiceSettings = () => useSyncExternalStore(subscribeVoice, getVoice, serverVoice);

const messageOf = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
const lineText = (c: Change) => (c.lines.length > 2 ? `${c.lines[0].text} and ${c.lines.length - 1} more` : c.lines.map((l) => l.text).join(", "));

export function LarderProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<State | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [live, setLive] = useState<Live | null>(null);
  const tab = useSyncExternalStore(lastTab.subscribe, lastTab.get, lastTab.server);
  const [dish, openDish] = useState<Store["dish"]>(null);
  const [toast, setToast] = useState<Toast | null>(null);
  const abort = useRef<AbortController | null>(null);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const counter = useRef(0);

  const show = useCallback((text: string, undo: Toast["undo"] = null, bad = false) => setToast({ id: ++counter.current, text, undo, bad }), []);
  const tell = useCallback((text: string, bad = false) => show(text, null, bad), [show]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), toast.undo || toast.bad ? 7000 : 3500);
    return () => clearTimeout(t);
  }, [toast]);

  const reload = useCallback(() => {
    Promise.all([api<State>("GET", "/state"), api<{ messages: Message[] }>("GET", "/chat")])
      .then(([s, c]) => {
        setState(s);
        setOffline(null);
        if (!abort.current) setMessages(c.messages);
      })
      .catch((e) => setOffline(messageOf(e)));
  }, []);

  useEffect(() => {
    reload();
    // back after a while (another day, another device): show what is true now
    const back = () => {
      if (document.visibilityState === "visible" && !abort.current) reload();
    };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [reload]);

  const act = useCallback<Store["act"]>((method, path, body, say) => {
    // one after the other, so an older answer never overwrites a newer one
    const run = queue.current.then(async () => {
      try {
        const r = await api<{ state: State; change: Change | null }>(method, path, body);
        setState(r.state);
        if (say !== null && (r.change || say)) show(say ?? lineText(r.change!), r.change ? "change" : null);
        return true;
      } catch (e) {
        show(messageOf(e), null, true);
        return false;
      }
    });
    queue.current = run;
    return run;
  }, [show]);

  const undo = useCallback(async () => {
    try {
      const r = await api<{ state: State; undone: number }>("POST", "/undo");
      setState(r.state);
      setMessages((all) => all.map((m) => ({ ...m, cards: m.cards.map((c) => (c.kind === "changes" && c.change_id === r.undone ? { ...c, undone: true } : c)) })));
      show("Undone");
    } catch (e) {
      show(messageOf(e), null, true);
    }
  }, [show]);

  const send = useCallback(async (text: string, recipeId?: number) => {
    if (abort.current || !text.trim()) return;
    hush();
    const control = new AbortController();
    abort.current = control;
    const mine = -++counter.current; // until the server gives the real number
    setMessages((all) => [...all, { id: mine, role: "user", text: text.trim(), cards: [] }]);
    let now: Live = { text: "", working: "Thinking", cards: [] };
    const update = (change: Partial<Live>) => setLive((now = { ...now, ...change }));
    update({});
    const keep = (m?: Message) => {
      const kept = m ?? { id: -++counter.current, role: "assistant" as const, text: now.text, cards: now.cards };
      if (kept.text || kept.cards.length) setMessages((all) => [...all, kept]);
    };
    let finished = false;
    try {
      await chat({ text: text.trim(), recipe_id: recipeId }, (e) => {
        if (e.type === "text") update({ text: now.text + e.delta, working: null });
        else if (e.type === "clear") update({ text: "" });
        else if (e.type === "working") update({ working: e.label });
        else if (e.type === "card") update({ cards: [...now.cards.filter((c) => c.kind !== e.card.kind), e.card] });
        else if (e.type === "state") setState(e.state);
        else if (e.type === "error") throw new Error(e.message);
        else {
          finished = true;
          keep(e.message);
          if (getVoice().aloud) speak(e.message.text, getVoice().lang);
        }
      }, control.signal);
      if (!finished) throw new Error("The answer broke off. Please try again.");
    } catch (e) {
      if (!finished) keep();
      if (!control.signal.aborted) show(messageOf(e), null, true);
    } finally {
      abort.current = null;
      setLive(null);
    }
  }, [show]);

  const stop = useCallback(() => abort.current?.abort(), []);

  const clearChat = useCallback(async () => {
    try {
      await api("DELETE", "/chat");
      setMessages([]);
      show("New chat. Your kitchen, week and list stay as they are.", "chat");
    } catch (e) {
      show(messageOf(e), null, true);
    }
  }, [show]);

  const restoreChat = useCallback(async () => {
    try {
      setMessages((await api<{ messages: Message[] }>("POST", "/chat/restore")).messages);
      show("Your chat is back");
    } catch (e) {
      show(messageOf(e), null, true);
    }
  }, [show]);

  const value = useMemo<Store>(
    () => ({ state, offline, reload, act, undo, messages, live, send, stop, clearChat, restoreChat, tab, setTab: lastTab.set, dish, openDish, toast, tell }),
    [state, offline, reload, act, undo, messages, live, send, stop, clearChat, restoreChat, tab, dish, toast, tell],
  );
  return <Context value={value}>{children}</Context>;
}
