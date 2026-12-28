/**
 * Pure text helpers for speech output (no browser APIs, so they can be tested with plain node).
 * `cleanForSpeech` makes text pleasant for the ear; `splitSpeech` cuts it into short pieces with pauses.
 */

export type Segment = { text: string; pause: number };

// pictographs, variation selectors, zero-width joiners, keycap marks
const EMOJI = /[\p{Extended_Pictographic}\p{Emoji_Presentation}\uFE0F\u200D\u20E3]/gu;

/** Removes markdown, bullets, emojis and links; says units the way a person would. Keeps line breaks. */
export function cleanForSpeech(input: string): string {
  let t = input.replace(/\r/g, "");
  t = t.replace(/```[\s\S]*?```/g, " ");
  t = t.replace(/`([^`]*)`/g, "$1");
  t = t.replace(/!\[[^\]]*\]\([^)]*\)/g, "");
  t = t.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  t = t.replace(/https?:\/\/\S+/g, "");
  t = t.replace(EMOJI, "");
  t = t.replace(/^[ \t]{0,3}#{1,6}[ \t]+/gm, "");
  t = t.replace(/^[ \t]*>[ \t]?/gm, "");
  t = t.replace(/^[ \t]*[-*•–·][ \t]+/gm, "");
  t = t.replace(/\*+|~~|__+/g, "");
  // units and symbols
  t = t.replace(/(?<![\d.,])1\s?kg\b/gi, "1 kilo");
  t = t.replace(/(\d)\s?kg\b/gi, "$1 kilos");
  t = t.replace(/(\d)\s?g\b/gi, "$1 grams");
  t = t.replace(/(\d)\s?ml\b/gi, "$1 millilitres");
  t = t.replace(/(?<![\d.,])1\s?l\b/gi, "1 litre");
  t = t.replace(/(\d)\s?l\b/gi, "$1 litres");
  t = t.replace(/×/g, " times ");
  t = t.replace(/&/g, " and ");
  t = t.replace(/%/g, " percent");
  t = t.replace(/[ \t]+/g, " ");
  t = t
    .split("\n")
    .map((l) => l.trim())
    .join("\n");
  t = t.replace(/\n{3,}/g, "\n\n");
  return t.trim();
}

const MAX_CHARS = 180; // some voices stop after ~15 s, so keep every piece short

/** Cuts a long sentence at commas / semicolons so no piece is longer than MAX_CHARS. */
function chunk(sentence: string): string[] {
  if (sentence.length <= MAX_CHARS) return [sentence];
  const parts = sentence.split(/(?<=[,;:])\s+/);
  const out: string[] = [];
  let cur = "";
  for (const p of parts) {
    if (cur && (cur + " " + p).length > MAX_CHARS) {
      out.push(cur);
      cur = p;
    } else cur = cur ? `${cur} ${p}` : p;
  }
  if (cur) out.push(cur);
  // a piece with no commas at all: cut on spaces
  return out.flatMap((s) => {
    if (s.length <= MAX_CHARS * 1.5) return [s];
    const words = s.split(" ");
    const res: string[] = [];
    let c = "";
    for (const w of words) {
      if (c && (c + " " + w).length > MAX_CHARS) {
        res.push(c);
        c = w;
      } else c = c ? `${c} ${w}` : w;
    }
    if (c) res.push(c);
    return res;
  });
}

const PAUSE_SENTENCE = 150;
const PAUSE_LINE = 300;
const PAUSE_LIST_ITEM = 500;
const PAUSE_PARAGRAPH = 550;

/** Text -> short pieces to speak one after the other, each with the pause (ms) to leave after it. */
export function splitSpeech(input: string): Segment[] {
  const cleaned = cleanForSpeech(input);
  if (!cleaned) return [];
  const segs: Segment[] = [];
  let afterBlank = false;
  for (const rawLine of cleaned.split("\n")) {
    let line = rawLine.trim();
    if (!line) {
      afterBlank = true;
      continue;
    }
    if (afterBlank && segs.length) segs[segs.length - 1].pause = PAUSE_PARAGRAPH;
    afterBlank = false;
    // numbered list item: "1. Rice" / "2) Rice" -> "Number 1. Rice" (its own short phrase, then a pause)
    const num = /^(\d{1,2})[.)]\s+(.*)$/.exec(line);
    const isItem = !!num;
    if (num) line = `Number ${num[1]}. ${num[2]}`;
    const sentences = line.split(/(?<=[.!?…])\s+/).flatMap(chunk);
    sentences.forEach((s, i) => {
      if (!/[\p{L}\p{N}]/u.test(s)) return;
      const last = i === sentences.length - 1;
      segs.push({ text: s, pause: last ? (isItem ? PAUSE_LIST_ITEM : PAUSE_LINE) : PAUSE_SENTENCE });
    });
  }
  if (segs.length) segs[segs.length - 1].pause = 0;
  return segs;
}
