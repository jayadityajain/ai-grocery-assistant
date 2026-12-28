"use client";

import { Bookmark, Check, ChefHat, RefreshCw, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import type { Recipe } from "@/lib/types";
import { sayDay } from "@/lib/days";
import { Warning } from "./cards";
import { useLarder } from "./store";
import { Button, cls, DayPicker, Modal, Stepper } from "./ui";
import { useRecipe } from "./use-recipe";

const STATUS = { have: "at home", check: "check", missing: "to buy" };

export function Ingredients({ recipe }: { recipe: Recipe }) {
  return (
    <ul>
      {recipe.ingredients.map((i, n) => (
        <li key={n} className="flex items-baseline gap-3 border-t border-line py-1.5 first:border-t-0">
          <span className="w-20 shrink-0 text-right font-semibold">{i.amount}</span>
          <span className="min-w-0 flex-1 wrap-anywhere first-letter:uppercase">{i.name}</span>
          <span className={cls("text-sm", i.status === "have" ? "text-soft" : "font-semibold text-rim")}>{STATUS[i.status]}</span>
        </li>
      ))}
    </ul>
  );
}

export function SaveButton({ recipe }: { recipe: Recipe }) {
  const { state, act } = useLarder();
  const saved = state?.saved.includes(recipe.id) ?? recipe.saved;
  return (
    <Button look="quiet" aria-pressed={saved} onClick={() => void act("PUT", `/recipes/${recipe.id}/saved`, { saved: !saved }, saved ? "No longer saved" : "Saved. You can ask for it by name any time.")}>
      <Bookmark className={saved ? "fill-current" : undefined} /> {saved ? "Saved" : "Save"}
    </Button>
  );
}

/** A dish: what goes in, when, for how many. Opened from the week or from a card in the chat. */
export function DishDialog({ recipeId, mealId }: { recipeId: number; mealId?: number }) {
  const { state, act, openDish, send, live, setTab } = useLarder();
  const meal = state?.week.flatMap((d) => d.meals).find((m) => m.id === mealId);
  const [people, setPeople] = useState<number>();
  const servings = meal?.servings ?? people ?? state?.recipes[recipeId]?.servings;
  const { recipe, problem } = useRecipe(recipeId, servings);
  const shown = recipe ?? state?.recipes[recipeId];
  const close = () => openDish(null);
  if (!state) return null;
  if (!shown) return <Modal title="Dish" onClose={close}><p>{problem ?? "One moment…"}</p></Modal>;

  return (
    <Modal title={shown.title} onClose={close}>
      <div className="grid gap-4">
        {shown.why && <p className="-mt-2 text-lg text-soft">{shown.why}</p>}
        <Warning recipe={shown} />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Stepper value={servings ?? 2} min={1} max={30} what="people" onChange={(n) => (meal ? void act("PATCH", `/meals/${meal.id}`, { servings: n }, null) : setPeople(n))} />
          <span>{servings === 1 ? "person" : "people"}, {shown.minutes} min</span>
          <span className="-mr-3 ml-auto"><SaveButton recipe={shown} /></span>
        </div>
        <Ingredients recipe={shown} />
        <div className="grid gap-1 border-t border-line pt-3">
          <p className="font-semibold">{meal ? "Move to another day" : "Cook it on"}</p>
          <DayPicker
            state={state}
            label={meal ? "Move to" : "Plan on"}
            chosen={meal?.day}
            onPick={async (day) => {
              const ok = meal
                ? await act("PATCH", `/meals/${meal.id}`, { day })
                : await act("POST", "/meals", { recipe_id: recipeId, day, servings }, `${shown.title}: ${sayDay(day, state.today)}`);
              if (ok) close();
            }}
          />
        </div>
        <div className="flex flex-wrap gap-2 border-t border-line pt-4">
          <Link href={`/cook/${recipeId}?for=${servings ?? 2}${meal && !meal.cooked ? `&meal=${meal.id}` : ""}`} onClick={close} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-rim px-4 font-semibold text-white hover:bg-rim-dark">
            <ChefHat className="size-5" /> How to cook it
          </Link>
          {meal && !meal.cooked && (
            <>
              <Button look="line" onClick={async () => (await act("POST", `/meals/${meal.id}/cooked`)) && close()}><Check /> Cooked</Button>
              <Button look="line" disabled={!state.chat_ready || !!live} onClick={() => { close(); setTab("chat"); void send(`Swap ${shown.title} (${sayDay(meal.day, state.today)}) for something else`); }}><RefreshCw /> Swap</Button>
            </>
          )}
          {meal && <Button look="quiet" onClick={async () => (await act("DELETE", `/meals/${meal.id}`)) && close()}><Trash2 /> Remove</Button>}
        </div>
      </div>
    </Modal>
  );
}
