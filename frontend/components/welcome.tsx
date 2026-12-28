"use client";

import { useLarder } from "./store";
import { Button } from "./ui";
import { HouseholdForm } from "./household";

export function Welcome() {
  const { state, act } = useLarder();
  if (!state) return null;
  if (!state.home.set_up)
    return (
      <div className="mx-auto grid max-w-[34rem] gap-6 py-6 lg:py-10">
        <div>
          <h1 className="text-5xl text-rim">Dinner, from what you have.</h1>
          <p className="mt-3 text-lg text-soft">Tell Larder what is at home. It suggests dishes, plans the week and writes the shopping list for any shop. First, who is eating?</p>
        </div>
        <div className="enamel p-5"><HouseholdForm button="Start" /></div>
        <p>
          Just looking? <button type="button" className="font-semibold text-rim underline underline-offset-4" onClick={() => void act("POST", "/example", undefined, "This is an example kitchen")}>Fill in an example kitchen</button>. One tap on Undo empties it again.
        </p>
      </div>
    );
  const bare = !state.kitchen.length;
  return (
    <div className="mx-auto grid max-w-[34rem] gap-4 py-8 lg:py-14">
      <h1 className="text-5xl text-rim">{bare ? "What's in your kitchen?" : "What's for dinner?"}</h1>
      <p className="text-lg text-soft">
        {bare
          ? "Open the fridge and say or type what you see. Amounts help, but “some rice” is fine too."
          : "Ask for ideas, plan a few days, paste a recipe of your own, or say what you used up."}
      </p>
      {!state.chat_ready && <p className="rounded-lg border border-line bg-enamel p-3">The assistant has no API key yet, so chat is off. The week, list and kitchen work without it.</p>}
      {bare && !state.week.some((d) => d.meals.length) && (
        <Button look="line" className="justify-self-start" onClick={() => void act("POST", "/example", undefined, "This is an example kitchen")}>Try an example kitchen</Button>
      )}
    </div>
  );
}
