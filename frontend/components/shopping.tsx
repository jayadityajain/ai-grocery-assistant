"use client";

import { Copy, House, Printer, ShoppingBasket, X } from "lucide-react";
import type { Line } from "@/lib/types";
import { useLarder } from "./store";
import { AddField, Button, cls, IconButton, MealDots } from "./ui";

export function Shopping() {
  const { state, act, tell } = useLarder();
  if (!state) return null;
  const { lines, check } = state.list;
  const aisles = [...new Set(lines.map((l) => l.aisle))].map((a) => ({ aisle: a, lines: lines.filter((l) => l.aisle === a) }));
  const ticked = lines.filter((l) => l.ticked).length;
  const does = (key: string, what: string, say?: string | null) => void act("POST", "/list/do", { key, do: what }, say);

  const copy = async () => {
    const words = aisles.map((a) => [a.aisle, ...a.lines.filter((l) => !l.ticked).map((l) => `- ${[l.amount, l.name].filter(Boolean).join(" ")}`)]).filter((a) => a.length > 1);
    try {
      await navigator.clipboard.writeText(words.map((a) => a.join("\n")).join("\n\n"));
      tell("List copied. Paste it into any message or notes app.");
    } catch {
      tell("The browser did not allow copying.", true);
    }
  };

  const row = (l: Line) => (
    <li key={l.key} className="flex items-center gap-1">
      <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-lg px-1 hover:bg-wash">
        <input type="checkbox" className="size-6 shrink-0 accent-rim" checked={l.ticked} onChange={() => does(l.key, l.ticked ? "untick" : "tick", null)} />
        <span className={cls("min-w-0 flex-1 wrap-anywhere leading-snug", l.ticked && "text-soft line-through")}>
          {l.name} {l.amount && <span className="whitespace-nowrap text-soft">{l.amount}</span>}
          {l.note && <span className="block text-sm text-soft">{l.note}</span>}
        </span>
        <MealDots meals={l.meals} state={state} />
      </label>
      <span data-noprint className="flex">
        {l.meals.length ? (
          <IconButton label={`${l.name}: I have it at home`} onClick={() => does(l.key, "have")}><House /></IconButton>
        ) : (
          <IconButton label={`Take ${l.name} off the list`} onClick={() => does(l.key, "remove")}><X /></IconButton>
        )}
      </span>
    </li>
  );

  return (
    <div className="p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-3xl xl:text-2xl">Shopping list</h2>
        <span data-noprint className={cls("flex", !lines.length && "invisible")}>
          <IconButton label="Copy the list" onClick={() => void copy()}><Copy /></IconButton>
          <IconButton label="Print the list" onClick={() => window.print()}><Printer /></IconButton>
        </span>
      </div>
      <AddField label="Add to the list" placeholder="2 l milk" onAdd={(text) => act("POST", "/list", { text }, null)} />

      {check.length > 0 && (
        <section data-noprint className="mt-4 rounded-lg bg-wash p-3">
          <h3 className="text-lg">Enough at home?</h3>
          <ul>
            {check.map((l) => (
              <li key={l.key} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-1.5">
                <span className="min-w-28 flex-1 wrap-anywhere leading-snug">{l.name} {l.amount && <span className="whitespace-nowrap text-soft">{l.amount} needed</span>}<span className="block text-sm text-soft">{l.note}</span></span>
                <MealDots meals={l.meals} state={state} />
                <span className="flex gap-1.5">
                  <Button small look="line" aria-label={`${l.name}: enough at home`} onClick={() => does(l.key, "have", `${l.name}: enough at home`)}>Yes</Button>
                  <Button small look="line" aria-label={`${l.name}: put it on the list`} onClick={() => does(l.key, "buy", `${l.name} is on the list`)}>Buy</Button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {aisles.map((a) => (
        <section key={a.aisle} className="mt-4 break-inside-avoid">
          <h3 className="border-b border-line pb-1 text-lg">{a.aisle}</h3>
          <ul className="mt-1">{a.lines.map(row)}</ul>
        </section>
      ))}
      {!lines.length && <p className="mt-5 text-soft">Nothing to buy. When you plan dinners, what you don&apos;t have shows up here.</p>}
      {ticked > 0 && (
        <div data-noprint className="sticky bottom-0 -mx-4 -mb-4 mt-4 border-t border-line bg-enamel p-4">
          <Button className="w-full" onClick={() => void act("POST", "/list/put-away", undefined, `${ticked} ${ticked === 1 ? "thing is" : "things are"} in the kitchen now`)}>
            <ShoppingBasket /> Put away {ticked === lines.length ? "everything" : `${ticked} of ${lines.length}`}
          </Button>
        </div>
      )}
    </div>
  );
}
