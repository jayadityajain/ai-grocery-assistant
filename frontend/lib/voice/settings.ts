/** Voice choices of THIS browser: the language you speak, and whether answers are read aloud. */
export const LANGUAGES = [
  ["en-GB", "English (UK)"], ["en-US", "English (US)"], ["en-IN", "English (India)"], ["de-DE", "Deutsch"], ["hi-IN", "हिन्दी"],
  ["fr-FR", "Français"], ["es-ES", "Español"], ["it-IT", "Italiano"], ["tr-TR", "Türkçe"],
] as const;

export type VoiceSettings = { lang: string; aloud: boolean };
const KEY = "larder-voice";
const DEFAULTS: VoiceSettings = { lang: "en-GB", aloud: false };

let now: VoiceSettings | null = null;
const listeners = new Set<() => void>();

export function getVoice(): VoiceSettings {
  if (now) return now;
  try {
    now = { ...DEFAULTS, ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<VoiceSettings>) };
  } catch {
    now = DEFAULTS;
  }
  return now;
}

export function setVoice(change: Partial<VoiceSettings>) {
  now = { ...getVoice(), ...change };
  try {
    localStorage.setItem(KEY, JSON.stringify(now));
  } catch {
    /* storage is blocked: it holds until the page is closed */
  }
  listeners.forEach((l) => l());
}

export const subscribeVoice = (cb: () => void) => {
  listeners.add(cb);
  return () => void listeners.delete(cb);
};
export const serverVoice = () => DEFAULTS;
