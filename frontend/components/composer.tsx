"use client";

import { ArrowUp, Mic, Square } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { canListen, dropListening, listen, stopListening } from "@/lib/voice/stt";
import { getVoice } from "@/lib/voice/settings";
import { hush } from "@/lib/voice/tts";
import { useLarder } from "./store";
import { cls } from "./ui";

const never = () => () => {};

/** Where you type or talk. `recipeId` = the dish that is open, so "how long does it simmer?" makes sense. */
export function Composer({ recipeId, placeholder }: { recipeId?: number; placeholder: string }) {
  const { state, live, send, stop, tell } = useLarder();
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const hasMic = useSyncExternalStore(never, canListen, () => false);
  const ready = state?.chat_ready ?? false;

  useEffect(() => dropListening, []);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [text]);

  const submit = (what: string) => {
    if (!what.trim() || live || !ready) return;
    setText("");
    void send(what, recipeId);
  };
  const talk = () => {
    if (listening) return stopListening();
    hush(); // it must not hear itself
    setListening(true);
    listen(getVoice().lang, {
      onWords: setText,
      onEnd: (heard, problem) => {
        setListening(false);
        if (heard) submit(heard);
        else if (problem) tell(problem, true);
      },
    });
  };

  const round = "grid size-11 shrink-0 place-items-center rounded-xl transition-colors [&_svg]:size-5 disabled:opacity-35";
  return (
    <form
      className={cls("enamel flex items-end gap-1 p-1.5 focus-within:ring-4 focus-within:ring-rim/20", listening && "ring-4 ring-rim/30")}
      onSubmit={(e) => {
        e.preventDefault();
        submit(text);
      }}
    >
      <textarea
        ref={box}
        rows={1}
        value={text}
        maxLength={6000}
        disabled={!ready}
        aria-label="Message to Larder"
        placeholder={ready ? (listening ? "Listening…" : placeholder) : "The assistant needs an API key (see README)"}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit(text);
          }
        }}
        className="scroller min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 text-base leading-6 outline-none placeholder:text-soft"
      />
      {hasMic && ready && !live && (
        <button type="button" onClick={talk} aria-pressed={listening} aria-label={listening ? "Done talking" : "Talk"} title={listening ? "Done talking" : "Talk"}
          className={cls(round, listening ? "bg-rim text-white" : "text-rim hover:bg-wash")}>
          <Mic className={listening ? "animate-blink" : undefined} />
        </button>
      )}
      {live ? (
        <button type="button" onClick={stop} aria-label="Stop" title="Stop" className={cls(round, "bg-rim text-white hover:bg-rim-dark")}><Square className="fill-current" /></button>
      ) : (
        <button type="submit" disabled={!text.trim() || !ready} aria-label="Send" title="Send" className={cls(round, "bg-rim text-white hover:bg-rim-dark")}><ArrowUp /></button>
      )}
    </form>
  );
}
