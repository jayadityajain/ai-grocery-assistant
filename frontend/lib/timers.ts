import { stored } from "./stored";

/** Cooking timers. They live outside the cook page, so they go on when you look at the list, and after a reload. */
export type Timer = {
  recipeId: number;
  step: number; // counted from 0
  title: string;
  href: string; // the cook page it belongs to
  left: number; // seconds
  end: number | null; // the clock time it ends, so a sleeping tab stays right. null = not running
  rang: boolean; // time is up and nobody has said OK yet
};

export const timers = stored<Timer[]>("larder-timers", [], () => sessionStorage);

const same = (a: Timer, b: { recipeId: number; step: number }) => a.recipeId === b.recipeId && a.step === b.step;

/** Start, pause, go on, or start again when it was done. */
export function toggleTimer(which: Pick<Timer, "recipeId" | "step" | "title" | "href">, seconds: number) {
  wakeSound();
  const old = timers.get().find((t) => same(t, which));
  const left = old?.left || seconds;
  const next: Timer = { ...which, left, end: old?.end ? null : Date.now() + left * 1000, rang: false };
  timers.set([...timers.get().filter((t) => !same(t, which)), next]);
}

export const hearTimer = (which: Timer) => timers.set(timers.get().map((t) => (same(t, which) ? { ...t, rang: false } : t)));
export const dropTimers = (recipeId: number) => timers.set(timers.get().filter((t) => t.recipeId !== recipeId));

/** Called a few times a second while a timer runs (components/timers.tsx). */
export function tick() {
  let up = false;
  let moved = false;
  const next = timers.get().map((t) => {
    if (t.end === null) return t;
    const left = Math.max(0, Math.round((t.end - Date.now()) / 1000));
    if (left === t.left) return t;
    moved = true;
    if (left > 0) return { ...t, left };
    up = true;
    return { ...t, left, end: null, rang: true };
  });
  if (moved) timers.set(next);
  if (up) ring();
}

let sound: AudioContext | null = null;
/** Must be called from a tap once, or the browser stays silent. */
export function wakeSound() {
  sound ??= new AudioContext();
  void sound.resume();
}
function ring() {
  if (!sound) return;
  for (let i = 0; i < 6; i++) {
    const tone = sound.createOscillator();
    const volume = sound.createGain();
    const at = sound.currentTime + i * 0.45;
    tone.frequency.value = i % 2 ? 660 : 880;
    volume.gain.setValueAtTime(0.25, at);
    volume.gain.exponentialRampToValueAtTime(0.001, at + 0.4);
    tone.connect(volume).connect(sound.destination);
    tone.start(at);
    tone.stop(at + 0.42);
  }
}
