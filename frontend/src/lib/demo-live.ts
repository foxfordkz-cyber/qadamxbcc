/**
 * /demo/live — the stage autopilot. One key press moves the jury stand's demo room one step
 * (backend/app/mobile_gateway/jury_autopilot.py, docs/AUTOPILOT.md). The browser calls the
 * stand directly: its CORS list already admits the public site (BCC_JURY_SITE_ORIGINS).
 * If the stand's /health does not answer within 3 s the page switches to the recorded backup
 * video and keeps stepping through the same captions locally.
 *
 * Measured on the public stand (2026-12-09): /health 0.7 s, opening a room 9.5 s, step 1 3.3–7 s
 * (the room's first transfer), steps 2–8 0.5–1.8 s, reset 1.7 s. So the 3 s limit applies to the
 * liveness probe; room setup and steps get longer limits, and any failure still falls back.
 */
import { z } from "zod";
import wallets from "./connected-wallet.json";

export const TOTAL = 8;
export const PROBE_MS = 3_000;
export const SETUP_MS = 30_000;
export const STEP_MS = 12_000;
export const JURY_ORIGIN = new URL(wallets.juryUrl).origin;
export type Screen = "client" | "guardian" | "officer";
export type Lang = "kk" | "ru";

type Copy = { key: string; screen: Screen; title: [string, string]; caption: [string, string] };

/** Mirrors STEPS in jury_autopilot.py; shown when the stand is offline. */
export const STEPS: readonly Copy[] = [
  { key: "transfer", screen: "client", title: ["Қоңырау кезіндегі аударым", "Перевод во время звонка"], caption: ["Клиент телефонмен сөйлесіп отырып, жаңа алушыға 450 000 ₸ жібереді.", "Клиент говорит по телефону и отправляет 450 000 ₸ новому получателю."] },
  { key: "hold", screen: "client", title: ["Сервер аударымды кідіртті", "Сервер поставил перевод на паузу"], caption: ["Ақша кеткен жоқ. Сервер аударымды кідіртіп, себептерін екі тілде түсіндірді.", "Деньги не ушли. Сервер поставил перевод на паузу и объяснил причины на двух языках."] },
  { key: "call_check", screen: "client", title: ["«Маған банк қоңырау шалып тұр ма?»", "«Мне звонит банк?»"], caption: ["Клиент қоңырауды тексереді. Банк журналында оның нөміріне шығыс қоңырау жоқ.", "Клиент проверяет звонок. В журнале банка нет исходящего звонка на его номер."] },
  { key: "guardian_notice", screen: "guardian", title: ["Жақын адамға хабарлама", "Уведомление близкому"], caption: ["Сенімді байланыс сұрау алды: сома, алушы және растау мерзімі.", "Доверенный контакт получил запрос: сумма, получатель и срок подтверждения."] },
  { key: "guardian_scam", screen: "guardian", title: ["Жақын адам: «Бұл алаяқтар»", "Близкий: «Это мошенники»"], caption: ["Сенімді байланыс «Күдік бар» деп жауап береді. Аударым кідірісте қалады.", "Доверенный контакт отвечает «Есть подозрение». Перевод остаётся на паузе."] },
  { key: "soc_case", screen: "officer", title: ["SOC-та бір кейс", "Один кейс в SOC"], caption: ["Жақын адамның белгісі SOC қызметкеріне бір кейс ашады.", "Сигнал близкого открывает один кейс для сотрудника SOC."] },
  { key: "officer_decision", screen: "officer", title: ["Қызметкердің шешімі", "Решение сотрудника"], caption: ["SOC қызметкері кейсті жабады: алаяқтық расталды.", "Сотрудник SOC закрывает кейс: мошенничество подтверждено."] },
  { key: "client_cancel", screen: "client", title: ["Клиент аударымды тоқтатады", "Клиент отменяет перевод"], caption: ["Клиент аударымнан бас тартады. Баланс өзгерген жоқ, ақша есептен шығарылмады.", "Клиент отменяет перевод. Баланс не изменился, деньги не списаны."] },
];

const stepSchema = z.object({
  step: z.number().int().min(1).max(TOTAL),
  key: z.string(),
  screen: z.enum(["client", "guardian", "officer"]),
  title_kk: z.string(), title_ru: z.string(), caption_kk: z.string(), caption_ru: z.string(),
  status: z.enum(["done", "pending"]),
  latency_ms: z.number().optional(),
  result: z.record(z.string(), z.unknown()).optional(),
});
export const snapshotSchema = z.object({
  room: z.string().min(1),
  step: z.number().int().min(0).max(TOTAL),
  total: z.literal(TOTAL),
  done: z.boolean(),
  steps: z.array(stepSchema).length(TOTAL),
});
export type Snapshot = z.infer<typeof snapshotSchema>;
export type LiveStep = Snapshot["steps"][number];

/** POSTs to the autopilot and resolves with the status and parsed JSON; rejects on timeout or network failure. */
export type Api = (path: string) => Promise<{ status: number; body: unknown }>;
/** Resolves true when the stand is up. */
export type Probe = () => Promise<boolean>;

export function juryApi(origin = JURY_ORIGIN, limits = { setup: SETUP_MS, step: STEP_MS }): Api {
  return async path => {
    const timeout = path.includes("/next") ? limits.step : limits.setup;
    const response = await fetch(`${origin}/api/v1/demo/autopilot${path}`, { method: "POST", cache: "no-store", signal: AbortSignal.timeout(timeout) });
    return { status: response.status, body: await response.json().catch(() => null) };
  };
}

export function juryProbe(origin = JURY_ORIGIN, timeout = PROBE_MS): Probe {
  return async () => {
    try {
      const response = await fetch(`${origin}/health`, { cache: "no-store", signal: AbortSignal.timeout(timeout) });
      return response.ok;
    } catch { return false; }
  };
}

export type Mode = "connecting" | "live" | "offline";
export type Notice = null | "retry" | "busy";
export type View = {
  mode: Mode;
  /** Steps finished: from the stand when live, counted locally when offline. */
  step: number;
  /** Steps the presenter asked for; key presses during a slow call are queued, not lost. */
  target: number;
  snapshot: Snapshot | null;
  notice: Notice;
};

export type Command = "next" | "reset" | "lang" | "fullscreen" | "offline" | null;

/** Space / → / PageDown (presenter clicker) — next; R — reset; L — language; F — fullscreen; O — force the video. */
export function command(key: string): Command {
  if ([" ", "Spacebar", "ArrowRight", "PageDown", "Enter"].includes(key)) return "next";
  const lower = key.toLowerCase();
  if (lower === "r" || lower === "к") return "reset";
  if (lower === "l" || lower === "д") return "lang";
  if (lower === "f" || lower === "а") return "fullscreen";
  if (lower === "o" || lower === "щ") return "offline";
  return null;
}

/** Which pane the audience should look at. */
export function focus(step: number): Screen {
  return STEPS[Math.max(0, Math.min(TOTAL, step) - 1)].screen;
}

export function caption(view: Pick<View, "step" | "snapshot">, lang: Lang): { title: string; text: string } | null {
  if (view.step === 0) return null;
  const live = view.snapshot?.steps[view.step - 1];
  if (live?.status === "done") return { title: lang === "kk" ? live.title_kk : live.title_ru, text: lang === "kk" ? live.caption_kk : live.caption_ru };
  const copy = STEPS[view.step - 1];
  return { title: copy.title[lang === "kk" ? 0 : 1], text: copy.caption[lang === "kk" ? 0 : 1] };
}

export function result(snapshot: Snapshot | null, key: string): Record<string, unknown> | null {
  const item = snapshot?.steps.find(step => step.key === key);
  return item?.status === "done" ? item.result ?? null : null;
}

/**
 * The page's state machine. It owns the room key and talks to the stand; React only renders
 * `view` and forwards keys. Any timeout, network error or unusable answer switches to offline.
 */
export class LiveDemo {
  view: View = { mode: "connecting", step: 0, target: 0, snapshot: null, notice: null };
  private room: string | null = null;
  private running = false;
  private epoch = 0;

  constructor(private readonly api: Api, private readonly probe: Probe, private readonly changed: (view: View) => void = () => undefined) {}

  private set(patch: Partial<View>) {
    this.view = { ...this.view, ...patch };
    this.changed(this.view);
  }

  private goOffline() {
    this.epoch++;
    this.running = false;
    this.set({ mode: "offline", notice: null, target: Math.max(this.view.target, this.view.step) });
  }

  private async call(path: string): Promise<Snapshot | number> {
    const reply = await this.api(path);
    if (reply.status !== 200 && reply.status !== 201) return reply.status;
    const parsed = snapshotSchema.safeParse(reply.body);
    if (!parsed.success) throw new Error("invalidResponse");
    return parsed.data;
  }

  /** Opens a fresh room. Resolves once the page is live or offline. */
  async start(): Promise<void> {
    const epoch = ++this.epoch;
    this.running = false;
    this.set({ mode: "connecting", step: 0, target: 0, snapshot: null, notice: null });
    try {
      const up = await this.probe();
      if (epoch !== this.epoch) return;
      if (!up) return this.goOffline();
      const reply = await this.call("");
      if (epoch !== this.epoch) return;
      if (typeof reply === "number") return this.goOffline();
      this.room = reply.room;
      this.set({ mode: "live", step: reply.step, snapshot: reply });
    } catch {
      if (epoch === this.epoch) this.goOffline();
    }
  }

  async reset(): Promise<void> {
    if (this.view.mode !== "live" || !this.room) return this.start();
    const epoch = ++this.epoch;
    this.running = false;
    this.set({ step: 0, target: 0, notice: "busy" });
    try {
      const reply = await this.call(`/${encodeURIComponent(this.room)}/reset`);
      if (epoch !== this.epoch) return;
      if (reply === 404) return this.start();
      if (typeof reply === "number") return this.goOffline();
      this.set({ step: reply.step, snapshot: reply, notice: null });
    } catch {
      if (epoch === this.epoch) this.goOffline();
    }
  }

  async next(): Promise<void> {
    if (this.view.mode === "connecting") return;
    if (this.view.mode === "offline") {
      const step = Math.min(TOTAL, this.view.step + 1);
      return this.set({ step, target: step });
    }
    this.set({ target: Math.min(TOTAL, Math.max(this.view.target, this.view.step) + 1) });
    await this.drain();
  }

  /** Runs queued steps one at a time; `?step=` makes a repeated press harmless on the stand. */
  private async drain(): Promise<void> {
    if (this.running) return;
    this.running = true;
    const epoch = this.epoch;
    try {
      while (epoch === this.epoch && this.view.mode === "live" && this.view.step < this.view.target && this.room) {
        this.set({ notice: "busy" });
        let reply: Snapshot | number;
        try { reply = await this.call(`/${encodeURIComponent(this.room)}/next?step=${this.view.step + 1}`); }
        catch { if (epoch === this.epoch) this.goOffline(); return; }
        if (epoch !== this.epoch) return;
        if (reply === 409) { this.set({ notice: "retry", target: this.view.step }); return; }
        if (typeof reply === "number") { this.goOffline(); return; }
        this.set({ step: reply.step, snapshot: reply, notice: null });
      }
    } finally {
      if (epoch === this.epoch) this.running = false;
    }
  }

  async press(key: string): Promise<Command> {
    const action = command(key);
    if (action === "next") await this.next();
    else if (action === "reset") await this.reset();
    else if (action === "offline" && this.view.mode !== "offline") this.goOffline();
    return action;
  }
}
