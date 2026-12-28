"use client";

import { Check, ChefHat, Plus } from "lucide-react";
import type { Meal, State } from "@/lib/types";
import { longDay, sayDay, shortDate } from "@/lib/days";
import { useLarder } from "./store";
import { Button, cls, Dot, useOnce } from "./ui";

function MealButton({ meal, state }: { meal: Meal; state: State }) {
  const { openDish } = useLarder();
  const recipe = state.recipes[meal.recipe_id];
  if (!recipe) return null;
  const buy = state.list.lines.filter((l) => l.meals.includes(meal.id) && !l.ticked).length;
  return (
    <button type="button" onClick={() => openDish({ recipeId: recipe.id, mealId: meal.id })} className="group block w-full rounded-lg px-2 py-1.5 text-left hover:bg-wash">
      <span className={cls("sign block text-xl leading-tight group-hover:underline xl:text-lg", meal.cooked && "text-soft")}>{recipe.title}</span>
      <span className="mt-0.5 flex flex-wrap gap-x-2 text-sm text-soft">
        {meal.cooked ? <span className="inline-flex items-center gap-1"><Check className="size-4" aria-hidden />Cooked</span> : (
          <>
            <span>{recipe.minutes} min</span>
            <span>{buy ? `${buy} to buy` : "all there"}</span>
          </>
        )}
        {recipe.warnings.length > 0 && !meal.cooked && <span className="font-semibold text-ink">Contains {recipe.warnings.join(", ")}</span>}
      </span>
    </button>
  );
}

/** Dinners from the last days that nobody ticked off: cooking is what empties the kitchen, so it is worth asking. */
function DidYouCook({ state }: { state: State }) {
  const { act } = useLarder();
  const once = useOnce(); // the next question takes the place of this one: a double tap must not answer both
  const meal = state.unanswered[0];
  const recipe = meal && state.recipes[meal.recipe_id];
  if (!recipe) return null;
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-wash px-3 py-2">
      <p className="flex min-w-40 flex-1 items-center gap-2"><ChefHat className="size-5 shrink-0 text-rim" aria-hidden /><span>Did you cook <b>{recipe.title}</b> {sayDay(meal.day, state.today)}?</span></p>
      <span className="flex gap-2">
        <Button small onClick={() => void once("answer", () => act("POST", `/meals/${meal.id}/cooked`))}>Yes</Button>
        <Button small look="line" onClick={() => void once("answer", () => act("DELETE", `/meals/${meal.id}`))}>No</Button>
      </span>
    </div>
  );
}

export function Week() {
  const { state, send, live, setTab } = useLarder();
  if (!state) return null;
  return (
    <div className="p-4 xl:p-3">
      <h2 className="mb-3 text-3xl xl:sr-only">Week</h2>
      <DidYouCook state={state} />
      <ol className="grid xl:grid-cols-7 xl:divide-x xl:divide-line">
        {state.week.map(({ day, meals }) => (
          <li key={day} className="flex gap-2 border-t border-line py-2 first:border-t-0 xl:min-h-32 xl:flex-col xl:gap-1 xl:border-t-0 xl:px-1.5 xl:py-1">
            <div className="flex w-24 shrink-0 items-start gap-2 pt-1.5 xl:w-auto xl:items-center xl:px-1 xl:pt-0">
              <Dot day={day} />
              <span className="leading-tight xl:flex xl:items-baseline xl:gap-1.5">
                <span className="sign block text-base">{day === state.today ? "Today" : longDay(day).slice(0, 3)}</span>
                <span className="block text-xs text-soft">{shortDate(day).split(" ")[0]}<span className="xl:hidden"> {shortDate(day).split(" ")[1]}</span></span>
              </span>
            </div>
            <div className="min-w-0 flex-1">
              {meals.map((m) => <MealButton key={m.id} meal={m} state={state} />)}
              {!meals.length && (
                <button
                  type="button"
                  disabled={!state.chat_ready || !!live}
                  onClick={() => {
                    setTab("chat");
                    void send(`Give me ideas for ${sayDay(day, state.today) === "today" ? "tonight" : sayDay(day, state.today)}`);
                  }}
                  className="flex min-h-10 w-full items-center gap-1.5 rounded-lg px-2 text-left text-soft hover:bg-wash hover:text-rim disabled:hover:bg-transparent pointer-coarse:min-h-11"
                >
                  <Plus className="size-4" aria-hidden /> Ideas
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
