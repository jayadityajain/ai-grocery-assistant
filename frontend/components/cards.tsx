"use client";

import { AlertTriangle, Clock, Minus, Pencil, Plus, Undo2 } from "lucide-react";
import { usePathname } from "next/navigation";
import type { Card, Recipe } from "@/lib/types";
import { sayDay } from "@/lib/days";
import { useLarder } from "./store";
import { Button, cls, DayPicker } from "./ui";

const list = (names: string[]) => names.map((n) => n.toLowerCase()).join(", ");

export function Warning({ recipe }: { recipe: Recipe }) {
  if (!recipe.warnings.length) return null;
  return (
    <p className="flex gap-2 rounded-lg bg-ink px-3 py-2 text-sm font-semibold text-white">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> Not for your household: {recipe.warnings.join(", ")}
    </p>
  );
}

function DishCard({ recipe }: { recipe: Recipe }) {
  const { state, act, openDish } = useLarder();
  if (!state) return null;
  const { missing, check } = recipe;
  return (
    <li className="enamel in-data-live:animate-rise flex flex-col gap-2.5 p-4">
      <div>
        <button type="button" onClick={() => openDish({ recipeId: recipe.id })} className="text-left hover:underline">
          <h3 className="text-2xl">{recipe.title}</h3>
        </button>
        {recipe.why && <p className="mt-0.5 text-soft">{recipe.why}</p>}
      </div>
      <Warning recipe={recipe} />
      <p className="text-sm">
        <span className="mr-3 inline-flex items-center gap-1 font-semibold"><Clock className="size-4" aria-hidden />{recipe.minutes} min</span>
        {missing.length ? <>To buy: {list(missing)}</> : "You have everything"}
        {check.length > 0 && <>. Check: {list(check)}</>}
      </p>
      <div className="border-t border-line pt-2">
        <p className="mb-1 text-sm font-semibold text-soft">Cook it on</p>
        <DayPicker state={state} label={`Plan ${recipe.title}`} onPick={(day) => act("POST", "/meals", { recipe_id: recipe.id, day }, `${recipe.title}: ${sayDay(day, state.today)}`)} />
      </div>
    </li>
  );
}

const ICON = { add: Plus, remove: Minus, change: Pencil };
const AREAS = { kitchen: "Kitchen", week: "Week", list: "List", home: "Household" };

export function CardView({ card }: { card: Card }) {
  const { state, undo, live, setTab } = useLarder();
  const board = usePathname() === "/"; // the cook page has no week, list or kitchen to show
  if (!state) return null;
  if (card.kind === "dishes") {
    const recipes = card.recipe_ids.map((id) => state.recipes[id]).filter(Boolean);
    return recipes.length ? <ul className="grid gap-3">{recipes.map((r) => <DishCard key={r.id} recipe={r} />)}</ul> : null;
  }
  const areas = (["home", "kitchen", "week", "list"] as const).filter((a) => card.lines.some((l) => l.area === a));
  const canUndo = !live && !card.undone && state.undo === card.change_id;
  return (
    <div className={cls("in-data-live:animate-rise rounded-xl border border-line bg-enamel px-4 py-3", card.undone && "text-soft")}>
      {areas.map((area) => {
        const lines = card.lines.filter((l) => l.area === area);
        const rows = lines.map((l, i) => {
          const Icon = ICON[l.op];
          return (
            <li key={i} className={cls("flex min-w-0 items-start gap-1.5", card.undone && "line-through")}>
              <Icon className="mt-1 size-3.5 shrink-0 text-rim" aria-label={{ add: "added", remove: "removed", change: "changed" }[l.op]} />
              <span className="min-w-0 wrap-anywhere">{l.text}</span>
            </li>
          );
        });
        return (
          <section key={area} className="mb-2 last:mb-0">
            {/* on a very wide screen everything is in view, so there is nothing to open */}
            <h4 className={cls("sign text-soft", area !== "home" && board && "hidden xl:block")}>{AREAS[area]}</h4>
            {area !== "home" && board && (
              <button type="button" className="sign -mx-2 inline-flex items-center px-2 text-rim hover:underline pointer-coarse:min-h-11 xl:hidden" onClick={() => setTab(area)}>{AREAS[area]}</button>
            )}
            {lines.length > 8 ? (
              <details><summary>{lines.length} changes</summary><ul className="mt-1 grid gap-x-4 sm:grid-cols-2">{rows}</ul></details>
            ) : (
              <ul className={cls("grid gap-x-4", lines.length > 3 && "sm:grid-cols-2")}>{rows}</ul>
            )}
          </section>
        );
      })}
      {card.undone && <p className="mt-1 text-sm font-semibold">Undone</p>}
      {canUndo && <Button look="quiet" small className="-ml-3 mt-1" onClick={() => void undo()}><Undo2 /> Undo</Button>}
    </div>
  );
}
