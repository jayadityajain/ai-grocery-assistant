/**
 * Reads text aloud with the browser's speechSynthesis, in short pieces (some voices stop after ~15 s of one text).
 */
import { splitSpeech } from "./speech-text";

export const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

const NICE = /natural|neural|online|google/i;

function pickVoice(lang: string): SpeechSynthesisVoice | null {
  const base = lang.slice(0, 2).toLowerCase();
  const score = (v: SpeechSynthesisVoice) => (NICE.test(v.name) ? 2 : 0) + (v.lang.replace("_", "-") === lang ? 1 : 0);
  const fits = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(base));
  return fits.sort((a, b) => score(b) - score(a))[0] ?? null;
}

let turn = 0; // goes up with every speak() and hush(): older callbacks then do nothing
const keep = new Set<SpeechSynthesisUtterance>(); // Chrome drops an utterance that nobody holds on to

export function hush() {
  turn++;
  keep.clear();
  if (canSpeak()) speechSynthesis.cancel();
}

/** `onEnd` is called when everything was said, not after hush(). */
export function speak(text: string, lang: string, onEnd?: () => void) {
  hush();
  const parts = splitSpeech(text);
  if (!canSpeak() || !parts.length) return onEnd?.();
  const mine = turn;
  const voice = pickVoice(lang);
  const say = (i: number) => {
    if (mine !== turn) return;
    if (i >= parts.length) return onEnd?.();
    const u = new SpeechSynthesisUtterance(parts[i].text);
    if (voice) u.voice = voice;
    u.lang = voice?.lang ?? lang;
    u.onend = u.onerror = () => setTimeout(() => say(i + 1), parts[i].pause);
    keep.clear();
    keep.add(u);
    speechSynthesis.speak(u);
  };
  say(0);
}
