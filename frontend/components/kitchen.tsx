"use client";

import { useEffect, useRef, useState } from "react";
import type { KitchenItem, Place } from "@/lib/types";
import { keeps } from "@/lib/days";
import { useLarder } from "./store";
import { AddField, Button, cls, MealDots } from "./ui";

const PLACES: [Place, string][] = [["fridge", "Fridge"], ["freezer", "Freezer"], ["cupboard", "Cupboard"]];

function Edit({ item, onDone }: { item: KitchenItem; onDone: () => void }) {
  const { act } = useLarder();
  const before = `${item.label} ${item.name}`.trim();
  return (
    <form
      className="grid gap-3 rounded-lg bg-wash p-3"
      onKeyDown={(e) => e.key === "Escape" && onDone()}
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const text = String(form.get("text")).trim();
        const place = String(form.get("place"));
        const date = String(form.get("date"));
        const change = {
          ...(text && text !== before ? { text } : {}),
          ...(place !== item.place ? { place } : {}),
          ...(date !== (item.use_by ?? "") ? { use_by: date || null } : {}),
        };
        if (!Object.keys(change).length || (await act("PATCH", `/kitchen/${item.id}`, change))) onDone();
      }}
    >
      <label className="grid gap-1 text-sm font-semibold">What and how much<input name="text" autoFocus defaultValue={before} className="field font-normal" maxLength={120} autoComplete="off" /></label>
      <div className="grid grid-cols-[2fr_3fr] gap-3 [&>label]:min-w-0">
        <label className="grid gap-1 text-sm font-semibold">Where
          <select name="place" defaultValue={item.place} className="field font-normal">{PLACES.map(([p, label]) => <option key={p} value={p}>{label}</option>)}</select>
        </label>
        <label className="grid gap-1 text-sm font-semibold">Use by<input name="date" type="date" defaultValue={item.use_by ?? ""} className="field min-w-0 px-2 font-normal" /></label>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" small>Save</Button>
        <Button small look="line" onClick={async () => (await act("DELETE", `/kitchen/${item.id}`, undefined, `${item.name} is gone`)) && onDone()}>It&apos;s gone</Button>
        <Button small look="quiet" onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}

export function Kitchen() {
  const { state, act } = useLarder();
  const [open, setOpen] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const last = useRef<number | null>(null);
  useEffect(() => {
    // the edit row closed: the keyboard goes on at that row, or at the heading when the row is gone
    if (open === null && last.current !== null) (box.current?.querySelector<HTMLElement>(`[data-item="${last.current}"]`) ?? box.current?.querySelector("h2"))?.focus();
    last.current = open;
  }, [open]);
  if (!state) return null;
  const soon = state.kitchen.filter((k) => k.soon);
  const groups: [string, KitchenItem[]][] = [["Use first", soon], ...PLACES.map(([p, label]): [string, KitchenItem[]] => [label, state.kitchen.filter((k) => k.place === p && !k.soon)])];

  const row = (k: KitchenItem) =>
    open === k.id ? (
      <li key={k.id} className="py-1"><Edit item={k} onDone={() => setOpen(null)} /></li>
    ) : (
      <li key={k.id}>
        <button type="button" data-item={k.id} onClick={() => setOpen(k.id)} aria-label={`Change ${k.label} ${k.name}`} className="flex min-h-11 w-full items-center gap-2 rounded-lg px-1 text-left hover:bg-wash">
          <span className="min-w-0 flex-1 wrap-anywhere leading-snug">{k.name} <span className="whitespace-nowrap text-soft">{k.label}</span></span>
          {k.days_left !== null && k.days_left < 60 && <span className={cls("shrink-0 text-sm", k.soon ? "font-semibold" : "text-soft")}>{keeps(k.days_left, k.guess)}</span>}
          <MealDots meals={k.meals} state={state} />
        </button>
      </li>
    );

  return (
    <div ref={box} className="p-4">
      <h2 tabIndex={-1} className="mb-3 outline-none text-3xl xl:text-2xl">Kitchen</h2>
      <AddField label="Add to the kitchen" placeholder="500 g spinach" onAdd={(text) => act("POST", "/kitchen", { text }, null)} />
      {groups.map(([label, items]) =>
        items.length ? (
          <section key={label} className="mt-4">
            <h3 className="border-b border-line pb-1 text-lg">{label}</h3>
            <ul className="mt-1">{items.map(row)}</ul>
          </section>
        ) : null,
      )}
      {!state.kitchen.length && <p className="mt-5 text-soft">Empty so far. Tell the chat what you have, all in one sentence, or add things here.</p>}
    </div>
  );
}
