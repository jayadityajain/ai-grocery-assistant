/** What the backend sends (backend/app/view.py). */

export type Place = "fridge" | "freezer" | "cupboard";

export type Home = { people: number; diet: string; avoid: string[]; notes: string; set_up: boolean };

export type KitchenItem = {
  id: number; name: string; label: string; place: Place;
  use_by: string | null; guess: boolean; days_left: number | null; soon: boolean; meals: number[];
};

export type Meal = { id: number; day: string; recipe_id: number; servings: number; cooked: boolean };

export type Recipe = {
  id: number; title: string; why: string; servings: number; minutes: number; saved: boolean;
  steps: { text: string; minutes: number | null }[];
  ingredients: { name: string; amount: string; status: "have" | "check" | "missing"; note: string }[];
  missing: string[]; check: string[]; warnings: string[];
};

export type Line = { key: string; name: string; amount: string; aisle: string; meals: number[]; by_hand: boolean; note: string; ticked: boolean };

export type State = {
  today: string; home: Home; diets: string[]; kitchen: KitchenItem[];
  week: { day: string; meals: Meal[] }[]; unanswered: Meal[];
  list: { lines: Line[]; check: Line[] };
  recipes: Record<string, Recipe>; saved: number[]; undo: number | null; chat_ready: boolean;
};

export type ChangeLine = { area: "kitchen" | "week" | "list" | "home"; op: "add" | "remove" | "change"; text: string };
export type Change = { id: number; lines: ChangeLine[] };
export type Card =
  | { kind: "dishes"; recipe_ids: number[] }
  | { kind: "changes"; change_id: number; lines: ChangeLine[]; undone?: boolean };
export type Message = { id: number; role: "user" | "assistant"; text: string; cards: Card[] };

export type ChatEvent =
  | { type: "text"; delta: string } | { type: "clear" } | { type: "working"; label: string }
  | { type: "card"; card: Card } | { type: "state"; state: State }
  | { type: "done"; message: Message } | { type: "error"; message: string };
