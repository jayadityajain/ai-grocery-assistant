"use client";

import { Timer as Clock } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useSyncExternalStore } from "react";
import { hearTimer, tick, timers, wakeSound } from "@/lib/timers";
import { Button, cls } from "./ui";

export const useTimers = () => useSyncExternalStore(timers.subscribe, timers.get, timers.server);
export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

/** The way back to dishes that are on the stove. `except` = the dish whose page this is. */
export function RunningTimers({ except, className }: { except?: number; className?: string }) {
  const running = useTimers().filter((t) => t.end !== null && t.recipeId !== except);
  if (!running.length) return null;
  return (
    <ul data-noprint aria-label="Running timers" className={cls("flex flex-wrap gap-2", className)}>
      {running.map((t) => (
        <li key={`${t.recipeId}-${t.step}`} className="min-w-0">
          <Link href={t.href} className="flex min-h-11 items-center gap-2 rounded-lg bg-rim px-3 font-semibold text-white hover:bg-rim-dark">
            <Clock className="size-5 shrink-0" aria-hidden />
            <span className="tabular-nums">{clock(t.left)}</span>
            <span className="truncate">{t.title}, step {t.step + 1}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** On every page: keeps the timers going, and says "Time's up" until somebody has seen it. */
export function TimerAlarm() {
  const all = useTimers();
  const running = all.some((t) => t.end !== null);
  const up = all.filter((t) => t.rang);
  const count = up.length;
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(tick, 250);
    document.addEventListener("pointerdown", wakeSound, { once: true }); // after a reload the sound needs a tap again
    return () => {
      clearInterval(t);
      document.removeEventListener("pointerdown", wakeSound);
    };
  }, [running]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    if (el.matches(":popover-open")) el.hidePopover();
    if (count) el.showPopover(); // again for each one, so it is above a dialog that was opened meanwhile
  }, [count]);
  return (
    <div ref={box} popover="manual" role="alert" data-noprint className="fixed inset-x-0 bottom-auto top-3 m-auto w-max max-w-[calc(100vw-1.5rem)] rounded-xl bg-rim-dark p-3 text-white shadow-lg">
      <ul className="grid gap-2">
        {up.map((t) => (
          <li key={`${t.recipeId}-${t.step}`} className="flex items-center justify-between gap-4">
            <span className="min-w-0 wrap-anywhere text-lg font-semibold">Time&apos;s up: {t.title}, step {t.step + 1}</span>
            <Button look="line" onClick={() => hearTimer(t)}>OK</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
