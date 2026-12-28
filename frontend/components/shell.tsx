"use client";

import { CalendarDays, ListChecks, MessageCircle, Refrigerator, Undo2, Users } from "lucide-react";
import { useState } from "react";
import { Chat } from "./chat";
import { DishDialog } from "./dish-dialog";
import { HouseholdDialog } from "./household";
import { Kitchen } from "./kitchen";
import { Shopping } from "./shopping";
import { type Tab, useLarder } from "./store";
import { RunningTimers } from "./timers";
import { Button, cls } from "./ui";
import { Week } from "./week";

export function Mark() {
  return (
    <span className="flex items-center gap-2 text-rim">
      <svg viewBox="0 0 32 32" className="size-9" aria-hidden>
        <rect x="1.5" y="1.5" width="29" height="29" rx="8" fill="white" stroke="currentColor" strokeWidth="3" />
        <circle cx="10.5" cy="11.5" r="3.4" className="fill-wed" /><circle cx="21.5" cy="11.5" r="3.4" className="fill-fri" />
        <circle cx="10.5" cy="21" r="3.4" className="fill-tue" /><circle cx="21.5" cy="21" r="3.4" className="fill-mon" />
      </svg>
      <span className="sign text-3xl">Larder</span>
    </span>
  );
}

/** One screen: the chat, and beside it the board with the week, the list and the kitchen. Phones show one at a time. */
export function Shell() {
  const { state, offline, reload, undo, live, tab, setTab, dish } = useLarder();
  const [settings, setSettings] = useState(false);

  if (!state)
    return (
      <main className="grid h-dvh place-content-center justify-items-center gap-4 p-6 text-center">
        <Mark />
        {offline ? <><p className="max-w-sm">{offline}</p><Button onClick={reload}>Try again</Button></> : <p className="text-soft">Opening the kitchen…</p>}
      </main>
    );

  const toBuy = state.list.lines.filter((l) => !l.ticked).length;
  const tabs: [Tab, string, typeof MessageCircle, number][] = [
    ["chat", "Chat", MessageCircle, 0], ["week", "Week", CalendarDays, 0], ["list", "List", ListChecks, toBuy], ["kitchen", "Kitchen", Refrigerator, 0],
  ];
  const board = tab === "chat" ? "week" : tab; // on a wide screen the chat is always there
  const panel = (t: Tab) => cls("enamel scroller min-h-0", tab === t ? "block" : "hidden", board === t ? "lg:block" : "lg:hidden", "xl:block");
  const { home } = state;

  return (
    <div className="print-flow flex h-dvh flex-col lg:gap-3 lg:p-4">
      <header data-noprint className="flex items-center justify-between gap-2 px-3 py-2 lg:p-0">
        <h1><Mark /></h1>
        <div className="flex items-center gap-1">
          <Button look="quiet" small disabled={!state.undo || !!live} onClick={() => void undo()} title="Undo the last change"><Undo2 /> Undo</Button>
          <Button look="quiet" small onClick={() => setSettings(true)}>
            <Users /> <span className="max-sm:sr-only">{home.set_up ? `${home.people} ${home.people === 1 ? "person" : "people"}${home.diet === "everything" ? "" : `, ${home.diet}`}` : "Household"}</span>
          </Button>
        </div>
      </header>

      <RunningTimers className="px-3 pb-2 lg:p-0" />

      <main tabIndex={-1} className="print-flow grid min-h-0 flex-1 outline-none lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-4 xl:grid-cols-[minmax(24rem,1fr)_minmax(0,1.45fr)]">
        <div data-noprint className={cls("min-h-0 lg:block", tab === "chat" ? "block" : "hidden")}><Chat /></div>

        <div className={cls("print-flow min-h-0 flex-col gap-3 max-lg:px-3 lg:flex", tab === "chat" ? "hidden print:flex" : "flex")}>
          <nav data-noprint aria-label="Board" className="hidden gap-1 lg:flex xl:hidden">
            {tabs.slice(1).map(([t, label, Icon, n]) => (
              <button key={t} type="button" aria-current={board === t ? "true" : undefined} onClick={() => setTab(t)}
                className={cls("sign flex min-h-11 flex-1 items-center justify-center gap-2 rounded-lg text-lg", board === t ? "bg-rim text-white" : "text-rim hover:bg-wash")}>
                <Icon className="size-5" aria-hidden /> {label}{n > 0 && ` ${n}`}
              </button>
            ))}
          </nav>
          <div className="print-flow grid min-h-0 flex-1 gap-3 xl:grid-cols-2 xl:grid-rows-[auto_minmax(0,1fr)]">
            <section data-noprint aria-label="Week" className={cls(panel("week"), "xl:col-span-2 xl:max-h-[45dvh]")}><Week /></section>
            <section data-print aria-label="Shopping list" className={panel("list")}><Shopping /></section>
            <section data-noprint aria-label="Kitchen" className={panel("kitchen")}><Kitchen /></section>
          </div>
        </div>
      </main>

      <nav data-noprint aria-label="Main" className="mt-2 grid grid-cols-4 border-t-[3px] border-rim bg-enamel pb-[env(safe-area-inset-bottom)] lg:hidden">
        {tabs.map(([t, label, Icon, n]) => (
          <button key={t} type="button" aria-current={tab === t ? "page" : undefined} onClick={() => setTab(t)}
            className={cls("relative grid min-h-14 place-content-center justify-items-center gap-0.5 text-sm font-semibold", tab === t ? "bg-rim text-white" : "text-rim")}>
            <Icon className="size-5" aria-hidden /> {label}
            {n > 0 && <span className={cls("absolute left-1/2 top-1 ml-2 min-w-5 rounded-full px-1 text-xs leading-5", tab === t ? "bg-white text-rim" : "bg-rim text-white")}>{n}<span className="sr-only"> to buy</span></span>}
          </button>
        ))}
      </nav>

      {dish && <DishDialog key={`${dish.recipeId}-${dish.mealId}`} {...dish} />}
      {settings && <HouseholdDialog onClose={() => setSettings(false)} />}
    </div>
  );
}
