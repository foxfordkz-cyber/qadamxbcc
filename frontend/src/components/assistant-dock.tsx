"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, MessageCircle, PhoneOff, ShieldAlert, X } from "lucide-react";
import { useLocale } from "@/lib/i18n";
import { containsSecret, conversation, type AssistantTurn } from "@/lib/assistant-contract";
import { BrandMark } from "./brand-mark";
import "./assistant-dock.css";

const COPY = {
  kk: {
    open: "Сұрақ қою", title: "Saq Bol көмекшісі", sub: "Claude негізінде · жауаптар қате болуы мүмкін", close: "Жабу",
    alert: "Қазір «банктен» қоңырау шалып, ақша аударуды сұрап тұр ма? Тұтқаны қойып, 505-ке өзіңіз қоңырау шалыңыз.",
    hello: "Сәлеметсіз бе! Saq Bol туралы немесе күдікті қоңырау туралы сұраңыз. Карта нөмірін, SMS-кодты және құпиясөзді жазбаңыз.",
    chips: ["Банктен қоңырау шалып, қауіпсіз шотқа аудар дейді", "Saq Bol қалай жұмыс істейді?", "15 минуттық кідіріс не үшін керек?", "BCC-мен пилот қалай өтеді?"],
    placeholder: "Сұрағыңызды жазыңыз", send: "Жіберу", typing: "Жауап жазып жатыр…",
    secret: "Карта нөмірін немесе кодты жібермеңіз. Оны мәтіннен алып тастаңыз — бұл деректерді ешкімге айтпаңыз.",
    rateLimited: "Сұрақ тым көп. Бірнеше минуттан кейін қайталаңыз.",
    unavailable: "Көмекші қазір жауап бере алмайды. Демоны ашып көріңіз немесе кейінірек қайталаңыз.",
  },
  ru: {
    open: "Задать вопрос", title: "Помощник Saq Bol", sub: "На основе Claude · ответы могут быть неточными", close: "Закрыть",
    alert: "Сейчас «банк» звонит и просит перевести деньги? Положите трубку и сами позвоните на 505.",
    hello: "Здравствуйте! Спросите о Saq Bol или о подозрительном звонке. Не пишите номер карты, SMS-код и пароли.",
    chips: ["Звонят из банка и просят перевести на безопасный счёт", "Как работает Saq Bol?", "Зачем пауза 15 минут?", "Как пройдёт пилот с BCC?"],
    placeholder: "Напишите вопрос", send: "Отправить", typing: "Пишет ответ…",
    secret: "Не отправляйте номер карты или код. Уберите их из текста и никому не сообщайте.",
    rateLimited: "Слишком много вопросов. Повторите через несколько минут.",
    unavailable: "Помощник сейчас не может ответить. Откройте демо или повторите позже.",
  },
} as const;

type Notice = "secret" | "rateLimited" | "unavailable" | null;

export function AssistantDock() {
  const { lang } = useLocale();
  const c = COPY[lang];
  const [enabled, setEnabled] = useState(false);
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState<AssistantTurn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (process.env.NEXT_PUBLIC_BCC_STATIC === "1") return;
    const controller = new AbortController();
    fetch("/api/assistant", { cache: "no-store", credentials: "omit", signal: controller.signal })
      .then(response => response.ok ? response.json() : null)
      .then(body => setEnabled(body?.enabled === true))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" }); }, [history, busy, notice]);
  useEffect(() => {
    if (!open) return;
    input.current?.focus();
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  async function ask(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    if (containsSecret(question)) { setNotice("secret"); return; }
    const messages = conversation(history, question);
    setHistory(previous => [...previous, { role: "user", content: question }]);
    setDraft("");
    setNotice(null);
    setBusy(true);
    try {
      const response = await fetch("/api/assistant", {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
        body: JSON.stringify({ lang, messages }),
      });
      const body = await response.json().catch(() => null);
      if (response.ok && typeof body?.reply === "string") {
        setHistory(previous => [...previous, { role: "assistant", content: body.reply }]);
        return;
      }
      throw new Error(response.status === 429 ? "rateLimited" : "unavailable");
    } catch (error) {
      setHistory(previous => previous.slice(0, -1));
      setDraft(question);
      setNotice(error instanceof Error && error.message === "rateLimited" ? "rateLimited" : "unavailable");
    } finally {
      setBusy(false);
    }
  }

  if (!enabled) return null;
  return <div className="ad" data-open={open || undefined}>
    {open && <section className="ad-panel" role="dialog" aria-modal="false" aria-labelledby="ad-title">
      <header className="ad-head">
        <span className="ad-mark"><BrandMark size={28} /></span>
        <div><h2 id="ad-title">{c.title}</h2><p>{c.sub}</p></div>
        <button type="button" className="ad-close" onClick={() => setOpen(false)} aria-label={c.close}><X size={20} /></button>
      </header>
      <p className="ad-alert"><PhoneOff size={18} aria-hidden />{c.alert}</p>
      <div className="ad-log" ref={log} aria-live="polite">
        <p className="ad-msg" data-role="assistant">{c.hello}</p>
        {history.map((turn, index) => <p key={index} className="ad-msg" data-role={turn.role}>{turn.content}</p>)}
        {busy && <p className="ad-msg ad-typing" data-role="assistant"><span /><span /><span /><span className="sr-only">{c.typing}</span></p>}
        {notice && <p className="ad-notice" role="status"><ShieldAlert size={17} aria-hidden />{c[notice]}</p>}
        {!history.length && <div className="ad-chips">{c.chips.map(chip =>
          <button key={chip} type="button" onClick={() => void ask(chip)} disabled={busy}>{chip}</button>)}</div>}
      </div>
      <form className="ad-form" onSubmit={event => { event.preventDefault(); void ask(draft); }}>
        <textarea ref={input} value={draft} rows={1} maxLength={1200} placeholder={c.placeholder} aria-label={c.placeholder}
          onChange={event => { setDraft(event.target.value); if (notice === "secret") setNotice(null); }}
          onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(draft); } }} />
        <button type="submit" disabled={busy || !draft.trim()} aria-label={c.send}><ArrowUp size={20} /></button>
      </form>
    </section>}
    <button type="button" className="ad-launch" onClick={() => setOpen(value => !value)} aria-expanded={open}>
      {open ? <X size={22} aria-hidden /> : <MessageCircle size={22} aria-hidden />}<span>{open ? c.close : c.open}</span>
    </button>
  </div>;
}
