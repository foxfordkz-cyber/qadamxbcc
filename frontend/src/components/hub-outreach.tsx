"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { BellRing, MessageCircle, PhoneCall, Send, Smartphone } from "lucide-react";
import { api, ApiError } from "@/lib/contracts";
import { money, useLocale } from "@/lib/i18n";
import { kzDateTime } from "@/lib/kz-datetime";
import { officerHeaders, officerSchema } from "@/lib/recipient-flag";
import type { OutreachOutcome, OutreachPreview, OutreachRun, OutreachTask } from "@/lib/hub-outreach";
import "./hub-outreach.css";

const copy = {
  ru: {
    open: "Предупредить всех, кто платил хабу", title: "Предупредить пострадавших",
    hint: "Найдём всех, кто за 72 часа платил этому хабу или его дропам. Каждый получит предупреждение в приложении, доверенный контакт — сообщение в Telegram, а SOC — задачу на обратный звонок.",
    loading: "Ищем отправителей…", empty: "За 72 часа этому хабу и его дропам никто не платил.",
    found: "Отправителей", contacts: "с доверенным контактом", more: "ещё не помещаются в одно нажатие, следующее заберёт их",
    viaHub: "напрямую хабу", viaDrop: "через дроп", payments: "плат.",
    confirm: "Подтвердить и предупредить", cancel: "Отмена", sending: "Отправляем…",
    sent: "Предупреждения отправлены", inApp: "в приложении", telegram: "в Telegram", already: "уже были в очереди", noContact: "без доверенного контакта",
    queue: "Очередь обратных звонков", queueEmpty: "Задач по этому хабу нет.", officer: "Ваш логин сотрудника",
    officerHint: "Нужен, чтобы записать итог звонка в аудит.", reload: "Обновить очередь",
    open_state: "Позвонить", reached: "Дозвонились", no_answer: "Не ответил", money_returned: "Деньги вернули", not_victim: "Не пострадал", declined: "Отказался",
    markReached: "Дозвонились", markNoAnswer: "Нет ответа", markReturned: "Деньги вернули",
    failed: "Не удалось выполнить запрос. Повторите.", notFlagged: "Сначала подтвердите, что это счёт мошенника.", officerRequired: "Введите корректный логин сотрудника.",
    graph: "Предупреждения уходят отправителям", priority: "Приоритет",
  },
  kk: {
    open: "Хабқа төлегендердің бәрін ескерту", title: "Зардап шеккендерді ескерту",
    hint: "Соңғы 72 сағатта осы хабқа немесе оның дроптарына төлегендердің бәрін табамыз. Әрқайсысы қосымшада ескерту алады, сенімді контактісі — Telegram-да хабарлама, ал SOC — кері қоңырау тапсырмасын.",
    loading: "Жіберушілерді іздеп жатырмыз…", empty: "72 сағатта бұл хабқа және оның дроптарына ешкім төлемеген.",
    found: "Жіберушілер", contacts: "сенімді контактісі бар", more: "бір басуға сыймайды, келесі басу оларды алады",
    viaHub: "тікелей хабқа", viaDrop: "дроп арқылы", payments: "төлем",
    confirm: "Растау және ескерту", cancel: "Бас тарту", sending: "Жіберілуде…",
    sent: "Ескертулер жіберілді", inApp: "қосымшада", telegram: "Telegram-да", already: "кезекте бұрыннан бар", noContact: "сенімді контактісіз",
    queue: "Кері қоңыраулар кезегі", queueEmpty: "Бұл хаб бойынша тапсырма жоқ.", officer: "Сіздің қызметкер логиніңіз",
    officerHint: "Қоңырау нәтижесін аудитке жазу үшін қажет.", reload: "Кезекті жаңарту",
    open_state: "Қоңырау шалу", reached: "Байланыс болды", no_answer: "Жауап бермеді", money_returned: "Ақша қайтарылды", not_victim: "Зардап шекпеген", declined: "Бас тартты",
    markReached: "Байланыс болды", markNoAnswer: "Жауап жоқ", markReturned: "Ақша қайтарылды",
    failed: "Сұрау орындалмады. Қайталаңыз.", notFlagged: "Алдымен бұл алаяқтың шоты екенін растаңыз.", officerRequired: "Қызметкер логинін дұрыс енгізіңіз.",
    graph: "Ескертулер жіберушілерге кетіп жатыр", priority: "Басымдық",
  },
};
type Copy = typeof copy.ru;
// The backend may send a naive UTC timestamp; read it as UTC, not as browser local time.
const utc = (value: string) => /(?:Z|[+-]\d\d:?\d\d)$/.test(value) ? value : value + "Z";
const when = (value: string) => kzDateTime(utc(value), { timeZone: "Asia/Qyzylorda", time: "minutes", date: "day-month" });
const status = (task: OutreachTask): keyof Copy => task.state === "open" ? "open_state" : task.outcome ?? "reached";

export function HubOutreach({ accountId }: { accountId: string }) {
  const { lang } = useLocale();
  const c = copy[lang];
  const [preview, setPreview] = useState<OutreachPreview | null>(null);
  const [result, setResult] = useState<OutreachRun | null>(null);
  const [tasks, setTasks] = useState<OutreachTask[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<keyof Copy | null>(null);
  const [officer, setOfficer] = useState("");
  const [flying, setFlying] = useState(false);
  const mounted = useRef(true);
  const fail = (e: unknown) => setError(e instanceof ApiError && e.code === "hub_not_flagged" ? "notFlagged" : e instanceof ApiError && e.code === "officer_identity_required" ? "officerRequired" : "failed");

  const loadQueue = useCallback(async () => {
    try {
      const [open, done] = await Promise.all(["open", "done"].map(state => api<{ items: OutreachTask[] }>(`soc/outreach/tasks?state=${state}&hub_id=${accountId}&limit=200`)));
      // One stable list by priority: a row keeps its place when its call is recorded.
      if (mounted.current) setTasks([...open.items, ...done.items].sort((a, b) => b.priority - a.priority));
    } catch (e) { if (mounted.current) fail(e); }
  }, [accountId]);
  useEffect(() => { mounted.current = true; void loadQueue(); return () => { mounted.current = false; }; }, [loadQueue]);

  async function openPreview() {
    setBusy("preview"); setError(null); setResult(null);
    try { const value = await api<OutreachPreview>(`soc/hubs/${accountId}/outreach/preview`); if (mounted.current) setPreview(value); }
    catch (e) { if (mounted.current) fail(e); }
    finally { if (mounted.current) setBusy(null); }
  }
  async function confirm() {
    setBusy("run"); setError(null);
    try {
      const value = await api<OutreachRun>(`soc/hubs/${accountId}/outreach`, { method: "POST", body: "{}" });
      if (!mounted.current) return;
      setResult(value); setFlying(true); setTimeout(() => { if (mounted.current) setFlying(false); }, 2_400);
      await loadQueue();
      if (mounted.current) setPreview(null);
    } catch (e) { if (mounted.current) fail(e); }
    finally { if (mounted.current) setBusy(null); }
  }
  async function close(task: OutreachTask, outcome: OutreachOutcome) {
    if (!officerSchema.safeParse(officer).success) { setError("officerRequired"); return; }
    setBusy(task.id); setError(null);
    try {
      const value = await api<OutreachTask>(`soc/outreach/tasks/${task.id}/close`, { method: "POST", body: JSON.stringify({ outcome }), headers: officerHeaders(officer) });
      if (mounted.current) setTasks(current => current?.map(row => row.id === value.id ? value : row) ?? null);
    } catch (e) { if (mounted.current) fail(e); }
    finally { if (mounted.current) setBusy(null); }
  }

  const senders = preview?.items ?? tasks ?? [];
  return <section className={`hub-outreach${flying ? " is-sending" : ""}`} aria-label={c.title} data-account-id={accountId}>
    <h4><BellRing size={16} aria-hidden="true" />{c.title}</h4>
    <p className="hub-outreach-hint">{c.hint}</p>
    {(preview || result || (tasks && tasks.length > 0)) && senders.length > 0 && <HubBurst count={Math.min(senders.length, 8)} flying={flying} label={c.graph} />}
    {!preview && <button type="button" className="secondary hub-outreach-open" disabled={busy !== null} onClick={() => void openPreview()}><Send size={14} aria-hidden="true" />{busy === "preview" ? c.loading : c.open}</button>}
    {preview && <div className="hub-outreach-preview">
      <p className="hub-outreach-summary"><strong>{c.found}: {preview.found}</strong> · {preview.with_trusted_contact} {c.contacts}{preview.not_processed > 0 && <> · +{preview.not_processed} {c.more}</>}</p>
      {preview.items.length === 0 ? <p>{c.empty}</p> : <ul className="hub-outreach-list">{preview.items.map(row => <li key={row.client_id}>
        <span className="hub-outreach-who"><strong>{row.client}</strong><small>{row.via === "hub" ? c.viaHub : `${c.viaDrop} ${row.drop ?? ""}`}{row.trusted_contact && " · Telegram"}</small></span>
        <span className="hub-outreach-amount"><strong>{money(row.amount_kzt, lang)}</strong><small><time dateTime={utc(row.last_paid_at)}>{when(row.last_paid_at)}</time> · {row.payments} {c.payments}</small></span>
      </li>)}</ul>}
      <div className="hub-outreach-actions">
        <button type="button" className="primary hub-outreach-confirm" disabled={busy !== null || preview.items.length === 0} onClick={() => void confirm()}>{busy === "run" ? c.sending : c.confirm}</button>
        <button type="button" className="secondary" disabled={busy !== null} onClick={() => setPreview(null)}>{c.cancel}</button>
      </div>
    </div>}
    {result && <div className="hub-outreach-result" role="status">
      <strong>{c.sent}</strong>
      <span><Smartphone size={14} aria-hidden="true" /><b data-count="in-app">{result.created}</b> {c.inApp}</span>
      <span><MessageCircle size={14} aria-hidden="true" /><b data-count="telegram">{result.telegram_queued}</b> {c.telegram}</span>
      {result.existing > 0 && <span>{result.existing} {c.already}</span>}
      <span>{result.without_trusted_contact} {c.noContact}</span>
    </div>}
    {error && <p className="hub-outreach-error" role="alert">{c[error]}</p>}
    {tasks && (tasks.length > 0 || result) && <div className="hub-outreach-queue">
      <div className="hub-outreach-queue-head"><h5><PhoneCall size={14} aria-hidden="true" />{c.queue}</h5><button type="button" className="secondary" onClick={() => void loadQueue()}>{c.reload}</button></div>
      <label htmlFor={`hub-outreach-officer-${accountId}`}>{c.officer}<input id={`hub-outreach-officer-${accountId}`} className="hub-outreach-officer" autoComplete="username" maxLength={56} value={officer} onChange={event => setOfficer(event.target.value)} /></label>
      <small>{c.officerHint}</small>
      {tasks.length === 0 ? <p>{c.queueEmpty}</p> : <ul className="hub-outreach-list">{tasks.map(task => <li key={task.id} data-task-id={task.id} data-status={task.state === "open" ? "open" : task.outcome}>
        <span className="hub-outreach-who"><strong>{task.client}</strong><small>{money(task.amount_kzt, lang)} · {task.via === "hub" ? c.viaHub : `${c.viaDrop} ${task.drop ?? ""}`} · {c.priority} {task.priority}</small></span>
        <span className={`hub-outreach-status is-${task.state === "open" ? "open" : task.outcome}`}>{c[status(task)]}</span>
        {(task.state === "open" || task.outcome === "no_answer") && <span className="hub-outreach-row-actions">
          <button type="button" className="secondary" data-outcome="reached" disabled={busy !== null} onClick={() => void close(task, "reached")}>{c.markReached}</button>
          {task.state === "open" && <button type="button" className="secondary" data-outcome="no_answer" disabled={busy !== null} onClick={() => void close(task, "no_answer")}>{c.markNoAnswer}</button>}
          <button type="button" className="secondary" data-outcome="money_returned" disabled={busy !== null} onClick={() => void close(task, "money_returned")}>{c.markReturned}</button>
        </span>}
      </li>)}</ul>}
    </div>}
  </section>;
}

/** The hub turns red and warnings fly out to the people who paid it. Static when motion is reduced. */
function HubBurst({ count, flying, label }: { count: number; flying: boolean; label: string }) {
  const points = Array.from({ length: count }, (_, i) => {
    const angle = (i / count) * Math.PI * 2 - Math.PI / 2;
    return { x: 120 + Math.cos(angle) * 92, y: 60 + Math.sin(angle) * 44 };
  });
  return <svg className="hub-outreach-burst" viewBox="0 0 240 120" role="img" aria-label={label}>
    {points.map((p, i) => <line key={`l${i}`} x1={120} y1={60} x2={p.x} y2={p.y} className="hub-burst-edge" />)}
    {points.map((p, i) => <circle key={`s${i}`} cx={p.x} cy={p.y} r={7} className="hub-burst-sender" style={{ animationDelay: `${0.9 + i * 0.08}s` }} />)}
    {flying && points.map((p, i) => <circle key={`m${i}`} r={4} className="hub-burst-message" style={{ "--dx": `${p.x - 120}px`, "--dy": `${p.y - 60}px`, animationDelay: `${i * 0.08}s` } as CSSProperties} cx={120} cy={60} />)}
    <circle cx={120} cy={60} r={13} className="hub-burst-hub" />
  </svg>;
}
