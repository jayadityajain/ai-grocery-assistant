"use client";

import { Fragment, useEffect, useRef } from "react";
import type { Card, State } from "@/lib/types";
import { longDay } from "@/lib/days";
import { CardView } from "./cards";
import { Composer } from "./composer";
import { useLarder } from "./store";
import { Welcome } from "./welcome";

const bold = (text: string) => text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));

/** The little formatting the assistant uses: paragraphs, "- " lists and **bold**. Never HTML. */
export function Said({ text }: { text: string }) {
  const blocks = text.trim().split(/\n{2,}/);
  return blocks.map((block, b) => {
    const lines = block.split("\n");
    if (lines.every((l) => /^\s*([-*•]|\d+[.)])\s/.test(l)))
      return <ul key={b} className="list-disc space-y-1 pl-5">{lines.map((l, i) => <li key={i}>{bold(l.replace(/^\s*([-*•]|\d+[.)])\s+/, ""))}</li>)}</ul>;
    return <p key={b}>{lines.map((l, i) => <Fragment key={i}>{i > 0 && <br />}{bold(l)}</Fragment>)}</p>;
  });
}

function Answer({ text, cards, working }: { text: string; cards: Card[]; working?: string | null }) {
  return (
    <div data-live={working !== undefined || undefined} className="grid max-w-[38rem] grid-cols-[minmax(0,1fr)] gap-3 wrap-anywhere leading-relaxed">
      {text.trim() && <div className="grid gap-2"><Said text={text} /></div>}
      {cards.map((c) => <CardView key={c.kind} card={c} />)}
      {working && <p className="flex items-center gap-2 text-soft"><span className="animate-blink size-2.5 rounded-full bg-rim" aria-hidden />{working}…</p>}
    </div>
  );
}

/** What makes sense to say now, from what the app knows. Tapping one sends it. */
function ideas(s: State): string[] {
  const out: string[] = [];
  const free = s.week.slice(0, 7).filter((d) => !d.meals.length);
  const soon = s.kitchen.filter((k) => k.soon && !k.meals.length);
  if (!s.kitchen.length) return ["Give me three easy dinners for this week", "What should every kitchen have in stock?"];
  if (soon.length) out.push(`What can I make with the ${soon[0].name.toLowerCase()}?`);
  if (free.length && free[0].day === s.today) out.push("What can I cook tonight?");
  if (free.length > 2) out.push("Plan three dinners from what I have");
  else if (free.length) out.push(`Something quick for ${longDay(free[0].day)}`);
  if (s.list.lines.length && s.list.lines.every((l) => l.ticked)) out.push("I did the shopping, put it all away");
  return out.slice(0, 3);
}

export function Chat() {
  const { state, messages, live, send } = useLarder();
  const log = useRef<HTMLDivElement>(null);
  const stick = useRef(true); // follow the newest text, unless the reader scrolled up
  const asked = messages.reduce((n, m) => (m.role === "user" ? m.id : n), 0);
  useEffect(() => {
    stick.current = true; // a new question is always brought into view
  }, [asked]);
  useEffect(() => {
    const el = log.current;
    if (!el || !stick.current || !(messages.length || live)) return;
    // to the end, but never past the last question: a long answer is read from its first line
    const questions = el.querySelectorAll<HTMLElement>("[data-question]");
    el.scrollTop = Math.min(el.scrollHeight - el.clientHeight, (questions[questions.length - 1]?.offsetTop ?? Infinity) - 16);
  }, [messages, live]);

  if (!state) return null;
  const empty = !messages.length && !live;
  const chips = state.chat_ready && !live && state.home.set_up ? ideas(state) : [];
  return (
    <section aria-label="Chat" className="flex h-full min-h-0 flex-col">
      <div
        ref={log}
        onWheel={(e) => e.deltaY < 0 && (stick.current = false)}
        onTouchMove={() => (stick.current = false)}
        className="scroller min-h-0 flex-1 px-4 lg:px-2"
      >
        {!state.home.set_up || empty ? <Welcome /> : null}
        <div role="log" aria-label="Conversation" className="mx-auto grid max-w-[44rem] grid-cols-[minmax(0,1fr)] gap-5 py-5 empty:hidden">
          {messages.map((m) =>
            m.role === "user" ? (
              <p key={m.id} data-question className="max-w-[85%] justify-self-end whitespace-pre-wrap wrap-anywhere rounded-2xl rounded-br-sm bg-rim px-4 py-2.5 text-white">{m.text}</p>
            ) : (
              <Answer key={m.id} text={m.text} cards={m.cards} />
            ),
          )}
          {live && <Answer text={live.text} cards={live.cards} working={live.working} />}
        </div>
      </div>
      <div className="mx-auto w-full max-w-[44rem] px-3 pb-3 pt-2 lg:px-2 lg:pb-0">
        {chips.length > 0 && (
          <div className="-mx-3 mb-2 flex gap-2 overflow-x-auto px-3 py-0.5 [scrollbar-width:none] lg:mx-0 lg:flex-wrap lg:px-0">
            {chips.map((c) => (
              <button key={c} type="button" onClick={() => void send(c)} className="min-h-9 rounded-full max-lg:shrink-0 border border-rim/40 bg-enamel px-3.5 py-1 text-left text-sm font-medium text-rim hover:border-rim hover:bg-wash pointer-coarse:min-h-11">{c}</button>
            ))}
          </div>
        )}
        <Composer placeholder={state.kitchen.length ? "What's for dinner?" : "I have eggs, half a cabbage, rice…"} />
      </div>
    </section>
  );
}
