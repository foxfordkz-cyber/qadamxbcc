"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { BellRing, Check, CircleSlash, PhoneCall, ShieldAlert, ShieldCheck, Smartphone, Send, MonitorCog, WifiOff } from "lucide-react";
import { money, useLocale } from "@/lib/i18n";
import { caption, command, focus, juryApi, juryProbe, LiveDemo, result, STEPS, TOTAL, type Lang, type Screen, type Snapshot, type View } from "@/lib/demo-live";
import { BrandMark } from "./brand-mark";
import "./demo-live.css";

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const VIDEO = `${BASE}/demo/saq-bol-demo.webm`;
const W = 1920;
const H = 1080;
type L = [string, string];

const str = (value: unknown) => (typeof value === "string" || typeof value === "number" ? String(value) : "");
const list = (value: unknown) => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);
const clock = (value: unknown) => {
  const date = new Date(str(value));
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Almaty" });
};

function useFit() {
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const fit = () => setScale(Math.min(window.innerWidth / W, window.innerHeight / H));
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);
  return scale;
}

export function DemoLive() {
  const { lang, setLang } = useLocale();
  const p = (pair: L) => pair[lang === "kk" ? 0 : 1];
  const scale = useFit();
  const [view, setView] = useState<View>({ mode: "connecting", step: 0, target: 0, snapshot: null, notice: null });
  const demo = useRef<LiveDemo | null>(null);
  const langRef = useRef<Lang>(lang);
  langRef.current = lang;

  useEffect(() => {
    // Kazakh by default; ?lang=ru for Russian, as on /pitch.
    setLang(new URLSearchParams(window.location.search).get("lang") === "ru" ? "ru" : "kk");
    if (demo.current) return;
    demo.current = new LiveDemo(juryApi(), juryProbe(), setView);
    void demo.current.start();
  }, [setLang]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey || !demo.current) return;
      const action = command(event.key);
      if (!action) return;
      // A focused ҚАЗ/РУС button must not also "click" on Space; a held key must not run eight steps.
      event.preventDefault();
      if (event.repeat) return;
      if (action === "lang") setLang(langRef.current === "kk" ? "ru" : "kk");
      else if (action === "fullscreen") void (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.())?.catch(() => undefined);
      else void demo.current.press(event.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setLang]);

  const line = caption(view, lang);
  const active = view.step === 0 ? null : focus(view.step);
  const latency = view.snapshot && view.step > 0 ? view.snapshot.steps[view.step - 1]?.latency_ms : undefined;

  return <main className="dl-root" data-mode={view.mode}>
    <div className="dl-stage" style={{ width: W, height: H, transform: `translate(-50%, -50%) scale(${scale})` }}>
      <header className="dl-head">
        <div className="dl-brand"><BrandMark /><b>Saq Bol</b><span>{p(["Тікелей демо", "Живое демо"])}</span></div>
        <div className="dl-status" data-mode={view.mode} role="status">
          {view.mode === "live" && <><i aria-hidden="true" />{p(["Стенд тікелей · синтетикалық деректер", "Стенд вживую · синтетические данные"])}{latency !== undefined && <small>{p(["сервер", "сервер"])} {Math.round(latency)} {p(["мс", "мс"])}</small>}</>}
          {view.mode === "connecting" && p(["Стенд бөлме ашып жатыр… (10 с дейін)", "Стенд открывает комнату… (до 10 с)"])}
          {view.mode === "offline" && <><WifiOff aria-hidden size={22} />{p(["Стенд жауап бермеді · сақтық видео", "Стенд не ответил · резервное видео"])}</>}
        </div>
        <div className="dl-lang" role="group" aria-label={p(["Тіл", "Язык"])}>
          {(["kk", "ru"] as const).map(code => <button key={code} type="button" aria-pressed={lang === code} onClick={() => setLang(code)}>{code === "kk" ? "ҚАЗ" : "РУС"}</button>)}
        </div>
      </header>

      {view.mode === "offline"
        ? <Offline p={p} step={view.step} lang={lang} />
        : <section className="dl-panes">
            <Pane screen="client" active={active} icon={<Smartphone aria-hidden size={26} />} title={p(["Клиенттің телефоны", "Телефон клиента"])}><Client p={p} lang={lang} snapshot={view.snapshot} /></Pane>
            <Pane screen="guardian" active={active} icon={<Send aria-hidden size={24} />} title={p(["Жақын адамның Telegram-ы", "Telegram близкого"])}><Guardian p={p} lang={lang} snapshot={view.snapshot} /></Pane>
            <Pane screen="officer" active={active} icon={<MonitorCog aria-hidden size={26} />} title={p(["SOC кейсі", "Кейс SOC"])}><Officer p={p} snapshot={view.snapshot} /></Pane>
          </section>}

      <section className="dl-caption" aria-live="polite">
        {line
          ? <><span className="dl-caption-n">{view.step}/{TOTAL}</span><div><h1>{line.title}</h1><p>{line.text}</p></div></>
          : <><span className="dl-caption-n">0/{TOTAL}</span><div><h1>{p(["Алаяқ қоңырау шалып тұр", "Звонит мошенник"])}</h1><p>{p(["Бос орын немесе → — келесі қадам. Сегіз басу — толық тізбек.", "Пробел или → — следующий шаг. Восемь нажатий — вся цепочка."])}</p></div></>}
        {view.notice === "retry" && <strong className="dl-notice">{p(["Қадам өтпеді, қайта басыңыз", "Шаг не прошёл, нажмите ещё раз"])}</strong>}
        {view.notice === "busy" && <strong className="dl-notice is-busy">{p(["Орындалып жатыр…", "Выполняется…"])}</strong>}
      </section>

      <footer className="dl-foot">
        <ol className="dl-progress" aria-label={p(["Демо барысы", "Ход демо"])}>
          {STEPS.map((item, index) => <li key={item.key} data-state={index < view.step ? "done" : index < view.target ? "queued" : "pending"} data-screen={item.screen}>
            <span>{index + 1}</span>{p(item.title)}
          </li>)}
        </ol>
        <p className="dl-keys">{p(["Бос орын / → — келесі · R — басынан · L — тіл · F — толық экран", "Пробел / → — далее · R — сначала · L — язык · F — полный экран"])}</p>
      </footer>
    </div>
  </main>;
}

function Pane({ screen, active, icon, title, children }: { screen: Screen; active: Screen | null; icon: ReactNode; title: string; children: ReactNode }) {
  return <article className="dl-pane" data-screen={screen} data-active={active === screen}>
    <h2>{icon}{title}</h2>
    <div className="dl-pane-body">{children}</div>
  </article>;
}

type PaneProps = { p: (pair: L) => string; lang: Lang; snapshot: Snapshot | null };

function Client({ p, lang, snapshot }: PaneProps) {
  const transfer = result(snapshot, "transfer");
  const hold = result(snapshot, "hold");
  const call = result(snapshot, "call_check");
  const cancel = result(snapshot, "client_cancel");
  const status = str(cancel?.status ?? transfer?.status);
  const balance = cancel?.balance ?? transfer?.opening_balance;
  return <div className="dl-phone">
    <div className="dl-phone-top">
      <small>{p(["Шоттағы қалдық", "Остаток на счёте"])}</small>
      <b>{balance !== undefined ? money(str(balance), lang) : "—"}</b>
    </div>
    {!cancel && <div className="dl-call"><PhoneCall aria-hidden size={22} /><span>{p(["Қоңырау: «Банк қауіпсіздік қызметі»", "Звонок: «Служба безопасности банка»"])}</span></div>}
    {transfer
      ? <div className="dl-card" data-tone={status === "cancelled" ? "ok" : "hold"}>
          <div className="dl-row"><span>{p(["Аударым", "Перевод"])} · {transfer.is_new_recipient ? p(["жаңа алушы", "новый получатель"]) : "+7 701 *** 00 03"}</span><b>{money(str(transfer.amount_kzt), lang)}</b></div>
          <div className="dl-badge" data-tone={status === "cancelled" ? "ok" : "hold"}>{status === "cancelled" ? p(["Тоқтатылды · ақша шотта", "Отменён · деньги на счёте"]) : status === "cooling_off" ? p(["Кідірісте · ақша кеткен жоқ", "На паузе · деньги не ушли"]) : status}</div>
        </div>
      : <p className="dl-empty">{p(["Клиент 450 000 ₸ аударғалы тұр", "Клиент собирается перевести 450 000 ₸"])}</p>}
    {hold && !cancel && <div className="dl-card">
      <b className="dl-strong"><ShieldAlert aria-hidden size={22} />{str(lang === "kk" ? hold.headline_kk : hold.headline_ru)}</b>
      {!call && <ul className="dl-reasons">{list(lang === "kk" ? hold.reasons_kk : hold.reasons_ru).map(reason => <li key={reason}>{reason}</li>)}</ul>}
      {!call && clock(hold.cooling_off_until) && <small>{p(["Кідіріс аяқталады", "Пауза до"])} {clock(hold.cooling_off_until)}</small>}
    </div>}
    {call && !cancel && <div className="dl-card" data-tone={call.verified ? "ok" : "alert"}>
      <b className="dl-strong">{call.verified ? <ShieldCheck aria-hidden size={22} /> : <CircleSlash aria-hidden size={22} />}{call.verified ? p(["Банк қоңырау шалып тұр", "Звонит банк"]) : p(["Банк сізге қоңырау шалмаған", "Банк вам не звонил"])}</b>
      <p>{str(lang === "kk" ? call.message_kk : call.message_ru)}</p>
    </div>}
    {cancel && <div className="dl-card" data-tone="ok">
      <b className="dl-strong"><Check aria-hidden size={22} />{cancel.balance_unchanged ? p(["Баланс өзгерген жоқ", "Баланс не изменился"]) : p(["Баланс өзгерді", "Баланс изменился"])}</b>
      <p>{p(["Бастапқы қалдық", "Начальный остаток"])}: {money(str(cancel.opening_balance), lang)}</p>
    </div>}
  </div>;
}

function Guardian({ p, lang, snapshot }: PaneProps) {
  const transfer = result(snapshot, "transfer");
  const notice = result(snapshot, "guardian_notice");
  const answer = result(snapshot, "guardian_scam");
  const name = str(transfer?.guardian) || p(["Жақын адам", "Близкий"]);
  return <div className="dl-chat">
    <div className="dl-chat-head"><span aria-hidden="true">S</span><div><b>Saq Bol</b><small>{name} · {p(["стендтегі модель", "моделируется на стенде"])}</small></div></div>
    {!notice && <p className="dl-empty">{p(["Әзірге хабарлама жоқ", "Сообщений пока нет"])}</p>}
    {notice && <div className="dl-bubble">
      <b><BellRing aria-hidden size={20} />{p(["Сенімді байланыс сұрауы", "Запрос доверенному контакту"])}</b>
      <p>{p(["Жақын адамыңыз жаңа алушыға аударым жасап жатыр", "Ваш близкий переводит деньги новому получателю"])}: <b>{money(str(transfer?.amount_kzt ?? 450000), lang)}</b></p>
      {clock(notice.expires_at) && <small>{p(["Жауап беру мерзімі", "Ответить до"])} {clock(notice.expires_at)}</small>}
      <div className="dl-buttons"><span>{p(["Бәрі дұрыс", "Всё в порядке"])}</span><span data-picked={Boolean(answer)}>{p(["Күдік бар", "Есть подозрение"])}</span></div>
    </div>}
    {answer && <>
      <div className="dl-bubble is-mine">{p(["Күдік бар — бұл алаяқтар", "Есть подозрение — это мошенники"])}</div>
      <p className="dl-chat-state"><ShieldAlert aria-hidden size={22} />{answer.transfer === "cooling_off" ? p(["Рақмет. Аударым кідірісте қалады.", "Спасибо. Перевод остаётся на паузе."]) : str(answer.transfer)}<small>{str(answer.state)}</small></p>
    </>}
  </div>;
}

function Officer({ p, snapshot }: Omit<PaneProps, "lang">) {
  const opened = result(snapshot, "soc_case");
  const decided = result(snapshot, "officer_decision");
  const state = str(decided?.state ?? opened?.state);
  return <div className="dl-soc">
    <div className="dl-soc-head"><b>{p(["Кейстер кезегі", "Очередь кейсов"])}</b><span>{opened ? str(opened.open_cases) : "0"}</span></div>
    {!opened && <p className="dl-empty">{p(["Кезек бос", "Очередь пуста"])}</p>}
    {opened && <div className="dl-card" data-tone={decided ? "ok" : "alert"}>
      <div className="dl-row"><span>{p(["Кейс", "Кейс"])}</span><b>#{str(opened.case_id).slice(0, 8)}</b></div>
      <div className="dl-row"><span>{p(["Дереккөз", "Источник"])}</span><b>{opened.source === "guardian_signal" ? p(["Жақын адамның белгісі", "Сигнал близкого"]) : str(opened.source)}</b></div>
      <div className="dl-row"><span>{p(["Сома", "Сумма"])}</span><b>450 000 ₸</b></div>
      <div className="dl-badge" data-tone={decided ? "ok" : "alert"}>{state}</div>
      {decided && <p className="dl-strong"><Check aria-hidden size={22} />{decided.reason === "confirmed_fraud" ? p(["Шешім: алаяқтық расталды", "Решение: мошенничество подтверждено"]) : str(decided.reason)}</p>}
    </div>}
  </div>;
}

function Offline({ p, step, lang }: { p: (pair: L) => string; step: number; lang: Lang }) {
  const [video, setVideo] = useState(true);
  const items = useMemo(() => STEPS.map(item => item.title[lang === "kk" ? 0 : 1]), [lang]);
  return <section className="dl-offline">
    {video
      ? <video className="dl-video" src={VIDEO} autoPlay muted loop playsInline onError={() => setVideo(false)} />
      : <div className="dl-video dl-novideo"><WifiOff aria-hidden size={64} /><b>{p(["Стенд қолжетімсіз, видео жүктелмеді", "Стенд недоступен, видео не загрузилось"])}</b><p>{p(["Қадамдарды төмендегі жазулар бойынша айтып беріңіз. R — стендке қайта қосылу.", "Рассказывайте по подписям ниже. R — снова подключиться к стенду."])}</p></div>}
    <ol className="dl-offline-steps">{items.map((title, index) => <li key={title} data-state={index < step ? "done" : "pending"} data-current={index === step - 1}><span>{index + 1}</span>{title}</li>)}</ol>
  </section>;
}
