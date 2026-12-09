"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { BrandMark } from "@/components/brand-mark";
import { LanguageSwitch } from "@/components/language-switch";
import { ShieldArt } from "@/components/shield-art";
import "@/components/status-page.css";
import { LocaleProvider, useLocale } from "@/lib/i18n";
import { entryUrl, isJuryStand, shouldOpenWallet } from "@/lib/wallet-warmup";

function WalletEntry() {
  const params = useSearchParams();
  const stand = params.get("stand") ?? "wallet";
  const { lang } = useLocale();
  const destination = entryUrl(stand, lang);
  const kk = lang === "kk";
  const [expired, setExpired] = useState(false);
  const [attempt, setAttempt] = useState(0);
  // Real progress: 0 asking the stand, 1 stand answered and the room is opening.
  const [phase, setPhase] = useState(0);
  const [checks, setChecks] = useState(0);
  useEffect(() => {
    if (!destination) return;
    if (process.env.NEXT_PUBLIC_BCC_STATIC === "1") {
      window.location.replace(destination);
      return;
    }
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const timeout = setTimeout(() => { controller.abort(); setExpired(true); }, 90_000);
    async function check() {
      try {
        setChecks(n => n + 1);
        const response = await fetch("/api/wallet-readiness?stand=" + encodeURIComponent(stand), {
          cache: "no-store", credentials: "omit", signal: controller.signal,
        });
        if (await shouldOpenWallet(response) && !controller.signal.aborted) {
          clearTimeout(timeout);
          setPhase(1);
          window.location.replace(destination!);
          return;
        }
      } catch { /* The finite deadline also covers the first request. */ }
      if (!controller.signal.aborted) timer = setTimeout(check, 4000);
    }
    void check();
    return () => { controller.abort(); clearTimeout(timer); clearTimeout(timeout); };
  }, [stand, destination, attempt]);
  const title = !destination ? (kk ? "Стенд табылмады" : "Стенд не найден") : expired ?
    (kk ? "Стенд әзірге жауап бермеді" : "Стенд пока не ответил") :
    (kk ? "Стендке қосылып жатырмыз" : "Подключаемся к стенду");
  return <main className="status-page">
    <header className="status-top">
      <Link href="/" className="status-brand"><BrandMark size={32} />Saq Bol</Link>
      <LanguageSwitch />
    </header>
    <section className="status-card" aria-live="polite">
      <ShieldArt size="md" className="status-art" on={Boolean(destination) && !expired} />
      <h1>{title}</h1>
      {destination && !expired && isJuryStand(stand) && <ol className="connect-steps">
        <li data-state={phase > 0 ? "done" : "current"}>{kk ? "Стенд оянуда" : "Будим стенд"}{phase === 0 && checks > 1 ? ` · ${checks}` : ""}</li>
        <li data-state={phase > 0 ? "current" : "todo"}>{stand === "jury-client" ? (kk ? "Жеке оқу бөлмесі мен клиент ашылуда" : "Открываем личную учебную комнату и клиента")
          : (kk ? "Жеке оқу бөлмесі мен SOC кезегі ашылуда" : "Открываем личную учебную комнату и очередь SOC")}</li>
        <li data-state="todo">{kk ? "Құпиясөзсіз кіру" : "Вход без пароля"}</li>
      </ol>}
      {destination && !expired && <>
        <p>{kk ? "Алғашқы қосылу шамамен бір минут алуы мүмкін. Стенд дайын болғанда автоматты түрде ашылады." :
          "Первый запуск может занять около минуты. Когда стенд будет готов, он откроется автоматически."}</p>
        <div className="status-progress" role="progressbar" aria-label={kk ? "Қосылу" : "Подключение"}><i /></div>
      </>}
      {destination && expired && <p>{kk ? "Тағы бір рет тексеріп көріңіз немесе стендті тікелей ашыңыз." : "Проверьте ещё раз или откройте стенд напрямую."}</p>}
      {!destination && <p>{kk ? "Сілтемеде белгісіз стенд көрсетілген. Аударым симуляторын ашыңыз." : "В ссылке указан неизвестный стенд. Откройте симулятор перевода."}</p>}
      <div className="status-actions">
        {destination && expired && <button type="button" className="status-btn" onClick={() => { setExpired(false); setAttempt(n => n + 1); }}>
          {kk ? "Қайта тексеру" : "Проверить ещё раз"}</button>}
        {destination && <a className={expired ? "status-btn status-btn-ghost" : "status-btn"} href={destination}>{stand === "wallet"
          ? (kk ? "Әмиянды тікелей ашу" : "Открыть кошелёк напрямую")
          : (kk ? "Стендті тікелей ашу" : "Открыть стенд напрямую")}</a>}
        <Link className={destination ? "status-btn status-btn-ghost" : "status-btn"} href="/mobile">{kk ? "Аударым симуляторын ашу" : "Открыть симулятор перевода"}</Link>
      </div>
    </section>
    <p className="status-foot">{kk ? "Оқу прототипі · синтетикалық деректер" : "Учебный прототип · синтетические данные"}</p>
  </main>;
}

export default function ConnectPage() {
  return <LocaleProvider><Suspense><WalletEntry /></Suspense></LocaleProvider>;
}
