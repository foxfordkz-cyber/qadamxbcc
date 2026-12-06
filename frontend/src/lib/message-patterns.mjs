// Fragments stay in component memory. Only an explicitly selected code may leave the device.
const rules = {
  bankClaim: /(?:я|мы|это)\s+(?:из\s+)?(?:сотрудник|служб[аы] безопасности|из банка)|(?:банк|полиция) қызметкері(?:мін|міз)/iu,
  safeAccount: /(?:переведите|переведи|перевести|сбросьте).{0,65}безопасн.{1,6}сч[её]т|қауіпсіз шотқа.{0,45}(?:аудар(?:ыңыз|шы)?|жібер(?:іңіз|ші)?)(?!\p{L})/iu,
  secrecy: /(?:никому не говори|держите в ?(?:тайне|секрете)|установите приложение|ешкімге айтпа|қолданба(?:ны)? орнат)/iu,
  codeRequest: /(?<!не )(?:соо?бщи(?:те)?|назови(?:те)?|продиктуй(?:те)?|отправь(?:те)?|пришли(?:те)?)\s+(?:(?:мне|нам|смс|sms)[ -]+){0,2}(?:код|парол\p{L}*)|(?:код(?:ты|ын|ты маған)|құпиясөз(?:ді|іңізді))\s+(?:айтыңыз|айтшы|жіберіңіз|жіберші)/iu,
};

export const signalCodes = ["bankClaim", "safeAccount", "secrecy", "codeRequest"];

// Obfuscation folding mirrors normalize() in backend/app/integrations/scam_check.py, and
// backend/qa/scam_obfuscation_v1.json pins both engines to the same working copy. Every working
// character keeps the span of the original text it came from, so a highlighted fragment is
// exactly what the client typed. Keep the syntax plain: the Android wallet WebView loads this file.
const CYRILLIC = /[\u0400-\u052f]/u, LETTER = /\p{L}/u, WORD = /[\p{L}\p{N}]/u, TOKEN = /[\p{L}\p{N}@]/u;
const DIGIT = /\p{Nd}/u, IGNORED = /[\p{Cf}\p{Mn}\p{Me}]/u, SPACE = /\s/u;
const SYMBOL = /[.\-_*|·•\u2010-\u2015\u2219\u22c5]/u;
const EMAIL_TAIL = /^[\p{L}\p{N}_.-]+\.[\p{L}\p{N}_-]/u;
// Only inside words that already contain Cyrillic. B/H look Cyrillic only as capitals, u/n/r only
// in lowercase. Greek ν υ β μ γ η λ are left alone: none reliably looks like one Cyrillic letter.
const lookalikeFrom = Array.from("aceopxykmtACEOPXYKMT" + "BHunriI" + "αεικοπρτχ" + "ΑΒΕΗΙΚΜΟΠΡΤΥΧ");
const lookalikeTo = Array.from("асеорхукмтасеорхукмт" + "внипгіі" + "аеікопртх" + "авенікмопртух");
const LOOKALIKES = new Map(lookalikeFrom.map((char, i) => [char, lookalikeTo[i]]));
// A digit stands for a letter only when no other digit touches it, so amounts stay numbers.
const DIGIT_LETTERS = new Map([["0", "о"], ["3", "з"], ["4", "ч"], ["6", "б"]]);
// Latin keywords glued to a Cyrillic suffix (SMSке instead of SMS-ке) stay Latin.
const KEEP_LATIN = new Set(["sms", "otp", "cvv", "pin", "anydesk", "teamviewer"]);
// A spaced run made only of ordinary one-letter words ("а я в") is ordinary text.
const ONE_LETTER_WORDS = "абвежикосуя";

function segments(text) {
  if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
    return Array.from(new Intl.Segmenter().segment(text), part => [part.segment, part.index]);
  }
  const parts = [];
  let index = 0;
  for (const char of text) { parts.push([char, index]); index += char.length; }
  return parts;
}

// Letters split by separators ("к о д", "п-а-р-о-л-ь") become one word; separators are dropped.
function joinSpaced(w) {
  const is = (pattern, i) => i >= 0 && i < w.length && pattern.test(w[i].c);
  const single = i => is(LETTER, i) && !is(WORD, i - 1) && !is(WORD, i + 1);
  // A separator is whitespace, or one or two symbols with optional whitespace around them.
  const next = i => {
    let k = i + 1;
    if (is(SPACE, k)) k++;
    const symbols = k;
    while (k - symbols < 2 && is(SYMBOL, k)) k++;
    if (k > symbols && is(SPACE, k)) k++;
    return k > i + 1 && single(k) ? k : -1;
  };
  const drop = new Set();
  for (let i = 0; i < w.length; i++) {
    if (!single(i)) continue;
    const run = [i];
    for (let k = next(i); k !== -1; k = next(k)) run.push(k);
    const last = run[run.length - 1];
    if (run.length >= 3 && !run.every(k => ONE_LETTER_WORDS.includes(w[k].c.toLowerCase()))) {
      for (let k = i; k < last; k++) if (!LETTER.test(w[k].c)) drop.add(k);
    }
    i = last;
  }
  return w.filter((_, i) => !drop.has(i));
}

function eachCyrillicToken(w, apply) {
  for (let i = 0; i < w.length;) {
    let j = i;
    while (j < w.length && TOKEN.test(w[j].c)) j++;
    if (j === i) { i++; continue; }
    if (w.slice(i, j).some(item => CYRILLIC.test(item.c))) apply(w, i, j);
    i = j;
  }
}

// A precomposed accented shape (ó, ά) counts as its base letter.
const lookalike = c => LOOKALIKES.get(c) || LOOKALIKES.get(c.normalize("NFD")[0]) || c;

function foldLookalikes(w, i, j) {
  const foreign = k => LETTER.test(w[k].c) && !CYRILLIC.test(w[k].c);
  for (let a = i; a < j;) {
    if (!foreign(a)) { a++; continue; }
    let b = a;
    while (b < j && foreign(b)) b++;
    const run = w.slice(a, b);
    if (!KEEP_LATIN.has(run.map(item => item.c).join("").toLowerCase())) {
      for (const item of run) item.c = lookalike(item.c);
    }
    a = b;
  }
}

function foldSymbols(w, i, j) {
  const token = w.slice(i, j).map(item => item.c);
  token.forEach((c, k) => {
    const before = token[k - 1] || "", after = token[k + 1] || "";
    if (DIGIT_LETTERS.has(c)) {
      if (!DIGIT.test(before) && !DIGIT.test(after) && (LETTER.test(before) || LETTER.test(after))) {
        w[i + k].c = DIGIT_LETTERS.get(c);
      }
    // An address keeps its @ so it is still recognised as an address.
    } else if (c === "@" && LETTER.test(before) && LETTER.test(after)) {
      if (!EMAIL_TAIL.test(w.slice(i + k + 1).map(item => item.c).join(""))) w[i + k].c = "а";
    }
  });
}

function collapseRepeats(w) {
  const out = [];
  for (let i = 0; i < w.length;) {
    let j = i;
    while (j < w.length && w[j].c === w[i].c) j++;
    if (j - i >= 3 && CYRILLIC.test(w[i].c)) out.push({c: w[i].c, s: w[i].s, e: w[j - 1].e});
    else for (let k = i; k < j; k++) out.push(w[k]);
    i = j;
  }
  return out;
}

function fold(input) {
  let w = [];
  for (const [segment, index] of segments(input)) {
    const end = index + segment.length;
    // NFKC may expand one character, and several spaces collapse into one.
    for (const raw of segment.normalize("NFKC")) {
      if (IGNORED.test(raw)) continue;
      const c = SPACE.test(raw) ? " " : raw, previous = w[w.length - 1];
      if (c === " " && previous && previous.c === " ") { previous.e = end; continue; }
      w.push({c, s: index, e: end});
    }
  }
  w = joinSpaced(w);
  eachCyrillicToken(w, foldLookalikes);
  w = w.flatMap(item => Array.from(item.c.toLowerCase().replace("ё", "е"), c => ({c, s: item.s, e: item.e})));
  eachCyrillicToken(w, foldSymbols);
  return collapseRepeats(w);
}

export function foldMessage(text) {
  return fold(text.slice(0, 2000)).map(item => item.c).join("");
}

export function messageMatches(text) {
  const input = text.slice(0, 2000);
  const starts = [], ends = [];
  let normalized = "";
  for (const item of fold(input)) {
    normalized += item.c;
    for (let unit = 0; unit < item.c.length; unit++) { starts.push(item.s); ends.push(item.e); }
  }
  return signalCodes.flatMap(code => {
    const result = rules[code].exec(normalized);
    return result ? [{code, phrase: input.slice(starts[result.index], ends[result.index + result[0].length - 1])}] : [];
  });
}
export function messageSignals(text) {
  return messageMatches(text).map(match => match.code);
}
