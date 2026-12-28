"use client";

import { ArrowLeft, Check, Pause, Play, Timer, Volume2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Recipe } from "@/lib/types";
import { dropTimers, timers, toggleTimer } from "@/lib/timers";
import { canSpeak, hush, speak } from "@/lib/voice/tts";
import { Warning, CardView } from "./cards";
import { Said } from "./chat";
import { Composer } from "./composer";
import { Ingredients, SaveButton } from "./dish-dialog";
import { useLarder } from "./store";
import { clock, RunningTimers, useTimers } from "./timers";
import { Button, cls, IconButton, Stepper } from "./ui";
import { useRecipe } from "./use-recipe";

function StepTimer({ recipe, step, minutes }: { recipe: Recipe; step: number; minutes: number }) {
  const mine = useTimers().find((t) => t.recipeId === recipe.id && t.step === step);
  const running = mine !== undefined && mine.end !== null;
  const done = mine?.left === 0;
  const left = clock(mine?.left ?? minutes * 60);
  const toggle = () => toggleTimer({ recipeId: recipe.id, step, title: recipe.title, href: window.location.pathname + window.location.search }, minutes * 60);
  return (
    <Button look={running ? "main" : "line"} onClick={toggle} aria-label={`${running ? "Pause" : "Start"} timer, step ${step + 1}, ${left}`}>
      {done ? <Check /> : running ? <Pause /> : mine ? <Play /> : <Timer />}
      <span className="tabular-nums">{done ? "Done, start again" : mine ? left : `${minutes} min`}</span>
    </Button>
  );
}

function Steps({ recipe, steps, lang }: { recipe: Recipe; steps: Recipe["steps"]; lang: string }) {
  // back to a dish with a running timer: go on at that step
  const [at, setAt] = useState(() => Math.max(0, ...timers.get().filter((t) => t.recipeId === recipe.id && t.end !== null && t.step < steps.length).map((t) => t.step)));
  const [reading, setReading] = useState<number | null>(null);
  const items = useRef<(HTMLLIElement | null)[]>([]);
  useEffect(() => hush, []);
  const go = (n: number) => {
    setAt(n);
    items.current[n]?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const read = (n: number) => {
    if (reading === n) {
      hush();
      return setReading(null);
    }
    setReading(n);
    speak(steps[n].text, lang, () => setReading(null));
  };
  return (
    <ol className="grid gap-3">
      {steps.map((s, n) => (
        <li key={n} ref={(el) => void (items.current[n] = el)} aria-current={n === at ? "step" : undefined}
          className={cls("flex gap-4 rounded-2xl p-4 transition-colors", n === at ? "enamel" : "border-[3px] border-transparent", n < at && "text-soft")}>
          <button type="button" onClick={() => go(n)} aria-label={`Go to step ${n + 1}`} className={cls("sign grid size-11 shrink-0 place-items-center rounded-full text-2xl", n === at ? "bg-rim text-white" : "border-2 border-line text-soft hover:border-rim")}>
            {n < at ? <Check className="size-5" /> : n + 1}
          </button>
          <div className="min-w-0 flex-1">
            <p className={cls("leading-snug", n === at ? "text-2xl" : "text-lg")}>{s.text}</p>
            <div className={cls("mt-3 flex flex-wrap items-center gap-2 empty:hidden", n !== at && !s.minutes && "hidden")}>
              {s.minutes && <StepTimer recipe={recipe} step={n} minutes={s.minutes} />}
              {n === at && canSpeak() && <IconButton label={reading === n ? "Stop reading" : "Read this step aloud"} aria-pressed={reading === n} onClick={() => read(n)} className={reading === n ? "bg-wash" : undefined}><Volume2 /></IconButton>}
              {n === at && n < steps.length - 1 && <Button className="ml-auto" onClick={() => go(n + 1)}>Next step</Button>}
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Keeps the phone from going dark while you cook, where the browser can do that. */
function useAwake() {
  useEffect(() => {
    let lock: WakeLockSentinel | null = null;
    let gone = false;
    const ask = async () => {
      if (document.visibilityState !== "visible") return;
      const got = await navigator.wakeLock?.request("screen").catch(() => null);
      if (gone) void got?.release();
      else lock = got ?? null;
    };
    void ask();
    document.addEventListener("visibilitychange", ask);
    return () => {
      gone = true;
      document.removeEventListener("visibilitychange", ask);
      void lock?.release();
    };
  }, []);
}

export function Cook() {
  const id = Number(useParams<{ id: string }>().id);
  const query = useSearchParams();
  const router = useRouter();
  const { state, act, offline, messages, live } = useLarder();
  const open = state?.week.flatMap((d) => d.meals).filter((m) => m.recipe_id === id && !m.cooked) ?? [];
  // opened from a card in the chat, but planned for today: that is this dinner, or its food would be taken out twice
  const meal = open.find((m) => m.id === Number(query.get("meal"))) ?? open.find((m) => m.day === state?.today);
  const [people, setPeople] = useState(Math.min(30, Math.max(1, Number(query.get("for")) || 2)));
  const { recipe, problem } = useRecipe(id, people);
  const [written, setWritten] = useState<Recipe["steps"]>([]);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [firstMessage, setFirstMessage] = useState<number | null>(null); // what was in the chat before does not belong here
  if (firstMessage === null && state && !live) setFirstMessage(messages.length);
  const [cooked, setCooked] = useState(false);
  useAwake();

  const title = recipe?.title;
  useEffect(() => {
    if (!title) return;
    const before = document.title;
    document.title = `${title} - Larder`;
    return () => void (document.title = before);
  }, [title]);

  const steps = recipe?.steps.length ? recipe.steps : written;
  const write = useCallback(() => {
    api<Recipe>("POST", `/recipes/${id}/steps`).then((r) => setWritten(r.steps)).catch((e: Error) => setTrouble(e.message));
  }, [id]);
  const needed = recipe !== null && !recipe.steps.length;
  useEffect(() => {
    if (needed) write();
  }, [needed, write]);

  const finished = async () => {
    setCooked(true); // at once: a second tap would take the food out again
    const ok = meal && meal.servings !== people ? await act("PATCH", `/meals/${meal.id}`, { servings: people }, null) : true;
    if (ok && (await act("POST", meal ? `/meals/${meal.id}/cooked` : `/recipes/${id}/cooked`, meal ? undefined : { servings: people }, "What you used is out of the kitchen"))) {
      dropTimers(id);
      router.push("/");
    } else setCooked(false);
  };

  if (!recipe)
    return (
      <main className="grid min-h-dvh place-content-center justify-items-center gap-4 p-6 text-center">
        <p>{problem ?? offline ?? "One moment…"}</p>
        <Link href="/" className="font-semibold text-rim underline underline-offset-4">Back to the kitchen</Link>
      </main>
    );

  const talk = messages.slice(firstMessage ?? messages.length);
  return (
    <main className="mx-auto max-w-6xl p-4 pb-12 lg:p-8">
      <Link href="/" className="-ml-2 inline-flex min-h-11 items-center gap-2 rounded-lg px-2 font-semibold text-rim hover:bg-wash"><ArrowLeft className="size-5" /> Back</Link>
      <RunningTimers except={id} className="mt-2" />
      <h1 className="mt-2 max-w-4xl text-5xl text-rim lg:text-6xl">{recipe.title}</h1>
      <div className="my-5 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Stepper value={people} min={1} max={30} what="people" onChange={setPeople} />
        <span>{people === 1 ? "person" : "people"}, {recipe.minutes} min</span>
        <SaveButton recipe={recipe} />
      </div>
      <Warning recipe={recipe} />
      <div className="mt-5 grid items-start gap-6 lg:grid-cols-[21rem_minmax(0,1fr)] lg:gap-10">
        <section aria-label="Ingredients" className="enamel p-4 lg:sticky lg:top-6">
          <h2 className="mb-2 text-2xl">Ingredients</h2>
          <Ingredients recipe={recipe} />
        </section>
        <section aria-label="Steps" className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-6">
          {steps.length ? <Steps recipe={recipe} steps={steps} lang="en-GB" /> : trouble ? (
            <div className="grid justify-items-start gap-3"><p>{trouble}</p><Button look="line" onClick={() => { setTrouble(null); write(); }}>Try again</Button></div>
          ) : (
            <p className="flex items-center gap-2 text-lg text-soft" role="status"><span className="animate-blink size-2.5 rounded-full bg-rim" aria-hidden />Writing down the steps, about ten seconds…</p>
          )}
          <Button className="justify-self-start text-lg" disabled={!!live || cooked} onClick={() => void finished()}><Check /> We cooked it</Button>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 border-t border-line pt-6">
            <h2 className="text-2xl">Ask while you cook</h2>
            {talk.map((m) => m.role === "user" ? <p key={m.id} className="wrap-anywhere font-semibold text-rim">{m.text}</p> : (
              <div key={m.id} className="grid grid-cols-[minmax(0,1fr)] gap-3 wrap-anywhere text-lg"><Said text={m.text} />{m.cards.map((c) => <CardView key={c.kind} card={c} />)}</div>
            ))}
            {live && <div className="grid grid-cols-[minmax(0,1fr)] gap-3 wrap-anywhere text-lg" role="status">{live.text && <Said text={live.text} />}{live.working && <p className="text-soft">{live.working}…</p>}</div>}
            <Composer recipeId={id} placeholder="No lemon, what else works?" />
          </div>
        </section>
      </div>
    </main>
  );
}
