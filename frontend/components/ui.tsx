"use client";

import { useCallback, useEffect, useRef } from "react";
import { X } from "lucide-react";
import { dayKey, longDay, sayDay, shortDate } from "@/lib/days";
import type { State } from "@/lib/types";

export const cls = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

/** For buttons where a double tap would do the thing twice: ignores the same `key` while it runs and a moment after. */
export function useOnce() {
  const until = useRef(new Map<string, number>());
  return useCallback(async (key: string, job: () => Promise<unknown>) => {
    if (Date.now() < (until.current.get(key) ?? 0)) return;
    until.current.set(key, Infinity);
    try {
      await job();
    } finally {
      until.current.set(key, Date.now() + 600);
    }
  }, []);
}

const LOOK = {
  main: "bg-rim text-white hover:bg-rim-dark",
  line: "border-2 border-rim bg-enamel text-rim hover:bg-wash",
  quiet: "text-rim hover:bg-wash",
};

export function Button({ look = "main", small, className, ...props }: React.ComponentProps<"button"> & { look?: keyof typeof LOOK; small?: boolean }) {
  return (
    <button
      type="button"
      className={cls(
        "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-semibold transition-colors disabled:opacity-45 [&_svg]:size-[1.15em]",
        small ? "min-h-9 px-3 text-sm pointer-coarse:min-h-11" : "min-h-11 px-4",
        LOOK[look],
        className,
      )}
      {...props}
    />
  );
}

export function IconButton({ label, className, ...props }: React.ComponentProps<"button"> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cls("inline-grid size-10 shrink-0 place-items-center rounded-lg text-rim transition-colors hover:bg-wash disabled:opacity-35 pointer-coarse:size-11 [&_svg]:size-5", className)}
      {...props}
    />
  );
}

const DOT = {
  mon: "bg-mon text-white", tue: "bg-tue text-ink", wed: "bg-wed text-white", thu: "bg-thu text-white",
  fri: "bg-fri text-white", sat: "bg-sat text-ink", sun: "bg-sun text-white",
};

/** The kitchen day label: every day has its colour, as on the stickers professional kitchens use. */
export function Dot({ day, big, className }: { day: string; big?: boolean; className?: string }) {
  return (
    <span
      title={longDay(day)}
      className={cls("sign inline-grid shrink-0 place-items-center rounded-full", big ? "size-9 text-sm" : "size-[22px] text-[11px]", DOT[dayKey(day)], className)}
    >
      <span aria-hidden>{longDay(day).slice(0, 2)}</span>
      <span className="sr-only">{longDay(day)}</span>
    </span>
  );
}

/** The dots of the dinners something is for. */
export function MealDots({ meals, state }: { meals: number[]; state: State }) {
  const days = [...new Set(state.week.filter((d) => d.meals.some((m) => meals.includes(m.id))).map((d) => d.day))];
  if (!days.length) return null;
  return <span className="flex shrink-0 -space-x-1">{days.map((d) => <Dot key={d} day={d} className="ring-2 ring-enamel" />)}</span>;
}

/** Seven dots, one per day. A small mark under a dot = there is a dinner on that day already. */
export function DayPicker({ state, chosen, onPick, label }: { state: State; chosen?: string; onPick: (day: string) => Promise<unknown>; label: string }) {
  const once = useOnce();
  return (
    <div role="group" aria-label={label} className="flex justify-between gap-0.5">
      {state.week.slice(0, 7).map(({ day, meals }) => {
        const taken = meals.some((m) => !m.cooked);
        return (
          <button
            key={day}
            type="button"
            onClick={() => void once(day, () => onPick(day))}
            aria-pressed={chosen === undefined ? undefined : chosen === day}
            title={`${sayDay(day, state.today)}${taken ? ", has a dinner" : ""}`}
            aria-label={`${sayDay(day, state.today)}, ${shortDate(day)}${taken ? ", has a dinner already" : ""}`}
            className={cls("grid h-12 min-w-10 flex-1 place-items-center rounded-lg pb-1 transition-colors hover:bg-wash", chosen === day && "bg-wash ring-2 ring-rim")}
          >
            <Dot day={day} big className="col-start-1 row-start-1" />
            <span aria-hidden className={cls("col-start-1 row-start-1 h-1 w-5 self-end rounded-full", taken ? "bg-ink" : "bg-transparent")} />
          </button>
        );
      })}
    </div>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const box = ref.current;
    const opener = document.activeElement;
    box?.showModal();
    return () => {
      box?.close();
      // back to where the keyboard was; when that is gone or hidden now, to the page
      if (opener instanceof HTMLElement) opener.focus();
      if (opener === document.body || document.activeElement !== opener) document.querySelector("main")?.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.target === ref.current && onClose()}
      className="enamel scroller animate-rise max-h-[92dvh] w-[min(34rem,calc(100vw-1.25rem))] text-ink"
    >
      <div className="p-5">
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="min-w-0 wrap-anywhere text-3xl">{title}</h2>
          <IconButton label="Close" onClick={onClose} className="-mr-2 -mt-1"><X /></IconButton>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Stepper({ value, min, max, onChange, what }: { value: number; min: number; max: number; onChange: (n: number) => void; what: string }) {
  const button = "grid size-11 place-items-center rounded-lg text-2xl font-semibold text-rim hover:bg-wash disabled:opacity-30";
  return (
    <div className="inline-flex items-center rounded-lg border-2 border-rim" role="group" aria-label={what}>
      <button type="button" className={button} aria-label={`Fewer ${what}`} disabled={value <= min} onClick={() => onChange(value - 1)}>−</button>
      <span className="sign min-w-9 text-center text-2xl" aria-live="polite">{value}</span>
      <button type="button" className={button} aria-label={`More ${what}`} disabled={value >= max} onClick={() => onChange(value + 1)}>+</button>
    </div>
  );
}

/** One line to type something in and add it. */
export function AddField({ label, placeholder, onAdd }: { label: string; placeholder: string; onAdd: (text: string) => Promise<boolean> }) {
  return (
    <form
      data-noprint
      className="flex gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        const input = e.currentTarget.elements.namedItem("text") as HTMLInputElement;
        const text = input.value.trim();
        if (!text) return input.focus();
        input.value = "";
        if (!(await onAdd(text))) input.value ||= text;
      }}
    >
      <input name="text" className="field" aria-label={label} placeholder={placeholder} maxLength={120} autoComplete="off" />
      <Button type="submit" look="line">Add</Button>
    </form>
  );
}
