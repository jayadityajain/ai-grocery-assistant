/**
 * Speech to text with the browser's SpeechRecognition (Chrome, Edge, Safari).
 *
 * The browser's own one-phrase mode ends at the first short pause, too quick for someone reading out a fridge. So it
 * runs in continuous mode and WE decide when the person is done: after `SILENCE_MS` without new words, or on a tap.
 */
type Result = { isFinal: boolean; [i: number]: { transcript: string } };
interface Rec {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { results: { length: number; [i: number]: Result } }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

export type SttHandlers = {
  /** live text while the person is talking (everything heard so far) */
  onWords: (text: string) => void;
  /** once, at the very end: the whole text ("" = nothing heard), and what went wrong, in plain words */
  onEnd: (text: string, problem: string | null) => void;
};

const SILENCE_MS = 2500;
const FIRST_WORD_MS = 9000;
const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it in the address bar of your browser.",
  "service-not-allowed": "The microphone is blocked. Allow it in the address bar of your browser.",
  "audio-capture": "I can't find a microphone.",
  network: "Speech needs an internet connection.",
  "no-speech": "I didn't hear anything.",
};

function ctor(): (new () => Rec) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: new () => Rec; webkitSpeechRecognition?: new () => Rec };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}
export const canListen = () => ctor() !== null;

let current: { rec: Rec; finish: () => void; drop: () => void } | null = null;

/** Done talking (a tap): what was heard so far is used. */
export const stopListening = () => current?.finish();
/** Stop and forget; no handler is called any more. */
export const dropListening = () => current?.drop();

export function listen(lang: string, h: SttHandlers) {
  dropListening(); // never two at once
  const C = ctor();
  if (!C) return h.onEnd("", "This browser can't listen. Chrome and Edge can.");
  const rec = new C();
  let heard = "";
  let problem: string | null = null;
  let over = false;
  let timer: ReturnType<typeof setTimeout>;

  const end = () => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    current = null;
    h.onEnd(heard, heard ? null : (problem ?? PROBLEMS["no-speech"]));
  };
  const finish = () => {
    clearTimeout(timer);
    rec.stop();
    timer = setTimeout(end, 1500); // in case the browser never says that it stopped
  };
  const drop = () => {
    over = true;
    clearTimeout(timer);
    current = null;
    rec.abort();
  };

  rec.lang = lang;
  rec.continuous = true;
  rec.interimResults = true;
  rec.onresult = (e) => {
    if (over) return;
    heard = Array.from({ length: e.results.length }, (_, i) => e.results[i][0].transcript).join(" ").replace(/\s+/g, " ").trim();
    h.onWords(heard);
    clearTimeout(timer);
    timer = setTimeout(finish, SILENCE_MS);
  };
  rec.onerror = (e) => {
    if (e.error !== "aborted") problem = PROBLEMS[e.error] ?? "Listening did not work. Please try again.";
  };
  rec.onend = end;
  current = { rec, finish, drop };
  timer = setTimeout(finish, FIRST_WORD_MS);
  try {
    rec.start();
  } catch {
    problem = PROBLEMS["audio-capture"];
    end();
  }
}
