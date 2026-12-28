"use client";

import { X } from "lucide-react";
import { useRef, useState } from "react";
import { LANGUAGES, setVoice } from "@/lib/voice/settings";
import { canSpeak } from "@/lib/voice/tts";
import { useLarder, useVoiceSettings } from "./store";
import { Button, cls, Modal, Stepper } from "./ui";

const COMMON = ["nuts", "dairy", "gluten", "egg", "fish", "shellfish", "soy", "sesame"];

/** People, way of eating, allergies. The same form for the first visit and for later. */
export function HouseholdForm({ onDone, button, form }: { onDone?: (pressed: boolean) => void; button: string; form?: React.Ref<HTMLFormElement> }) {
  const { state, act } = useLarder();
  const home = state!.home;
  const [people, setPeople] = useState(home.people);
  const [diet, setDiet] = useState(home.diet);
  const [avoid, setAvoid] = useState(home.avoid);
  const [notes, setNotes] = useState(home.notes);
  const [other, setOther] = useState("");
  const chip = (on: boolean) => cls("inline-flex min-h-10 items-center gap-1 rounded-full border-2 px-3.5 font-medium first-letter:uppercase pointer-coarse:min-h-11", on ? "border-rim bg-rim text-white" : "border-line bg-enamel hover:border-rim");
  const withOther = () => [...new Set([...avoid, ...other.split(",").map((o) => o.trim().toLowerCase()).filter(Boolean)])];
  return (
    <form
      ref={form}
      className="grid gap-5"
      onSubmit={async (e) => {
        e.preventDefault();
        const next = { people, diet, avoid: withOther(), notes };
        const same = JSON.stringify(next) === JSON.stringify({ people: home.people, diet: home.diet, avoid: home.avoid, notes: home.notes });
        const pressed = (e.nativeEvent as SubmitEvent).submitter !== null; // not pressed = the dialog is being closed
        if ((same && (home.set_up || !pressed)) || (await act("PUT", "/home", next, onDone ? "Household saved" : null))) onDone?.(pressed);
      }}
    >
      <div className="flex items-center justify-between gap-4">
        <span className="font-semibold">People at the table</span>
        <Stepper value={people} min={1} max={20} onChange={setPeople} what="people" />
      </div>
      <fieldset>
        <legend className="mb-2 font-semibold">You eat</legend>
        <div className="flex flex-wrap gap-2">
          {state!.diets.map((d) => <button key={d} type="button" aria-pressed={diet === d} className={chip(diet === d)} onClick={() => setDiet(d)}>{d}</button>)}
        </div>
      </fieldset>
      <fieldset>
        <legend className="font-semibold">Never in a dish</legend>
        <p className="mb-2 text-sm text-soft">Allergies and food you don&apos;t eat. Every dish is checked by its ingredient names; still read the pack.</p>
        <div className="flex flex-wrap gap-2">
          {[...new Set([...COMMON, ...avoid])].map((a) => {
            const on = avoid.includes(a);
            return <button key={a} type="button" aria-pressed={on} className={chip(on)} onClick={() => setAvoid(on ? avoid.filter((x) => x !== a) : [...avoid, a])}>{a}{on && <X className="size-4" aria-hidden />}</button>;
          })}
        </div>
        <input className="field mt-2" value={other} onChange={(e) => setOther(e.target.value)} onBlur={() => { setAvoid(withOther()); setOther(""); }}
          aria-label="Something else you never eat" placeholder="Something else, e.g. coriander" maxLength={80} />
      </fieldset>
      <label className="grid gap-2">
        <span className="font-semibold">Good to know</span>
        <textarea className="field min-h-20 py-2" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={400} placeholder="Quick dinners on Tuesdays, not too spicy, we love lentils" />
      </label>
      <Button type="submit">{button}</Button>
    </form>
  );
}

export function HouseholdDialog({ onClose }: { onClose: () => void }) {
  const voice = useVoiceSettings();
  const { clearChat, messages, live } = useLarder();
  const form = useRef<HTMLFormElement>(null);
  const tried = useRef(false);
  const clear = useRef(false);
  // Closing saves (with undo): an allergy must never get lost because of a tap next to the box.
  const close = () => {
    if (tried.current) return onClose(); // it could not be saved, and said so: the second time really closes
    tried.current = true;
    clear.current = false;
    form.current?.requestSubmit();
  };
  const done = (pressed: boolean) => {
    onClose();
    if (clear.current && !pressed) void clearChat();
  };
  return (
    <Modal title="Your household" onClose={close}>
      <HouseholdForm form={form} onDone={done} button="Save" />
      <div className="mt-6 grid gap-3 border-t border-line pt-5">
        <h3 className="text-xl">Talking</h3>
        <label className="flex items-center justify-between gap-3">
          I speak
          <select className="field w-52" value={voice.lang} onChange={(e) => setVoice({ lang: e.target.value })}>
            {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
        </label>
        {canSpeak() && (
          <label className="flex min-h-11 items-center justify-between gap-3">
            Read answers aloud
            <input type="checkbox" className="size-6 accent-rim" checked={voice.aloud} onChange={(e) => setVoice({ aloud: e.target.checked })} />
          </label>
        )}
        <Button look="line" disabled={!messages.length || !!live} onClick={() => { clear.current = true; form.current?.requestSubmit(); }}>Clear the chat</Button>
      </div>
    </Modal>
  );
}
