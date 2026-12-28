"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Recipe } from "@/lib/types";
import { useLarder } from "./store";

/** A dish with the amounts for this many people, set against the kitchen as it is now. */
export function useRecipe(id: number, servings: number | undefined): { recipe: Recipe | null; problem: string | null } {
  const { state } = useLarder();
  const [got, setGot] = useState<{ recipe: Recipe | null; problem: string | null }>({ recipe: null, problem: null });
  useEffect(() => {
    let old = false;
    api<Recipe>("GET", `/recipes/${id}${servings ? `?servings=${servings}` : ""}`)
      .then((recipe) => !old && setGot({ recipe, problem: null }))
      .catch((e: Error) => !old && setGot((g) => ({ ...g, problem: e.message })));
    return () => {
      old = true;
    };
  }, [id, servings, state]); // `state`: a change in the kitchen changes what is missing
  return got.recipe && got.recipe.id !== id ? { recipe: null, problem: got.problem } : got;
}
