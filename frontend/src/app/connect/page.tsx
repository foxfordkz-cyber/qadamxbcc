"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { LanguageSwitch } from "@/components/language-switch";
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
  return <main className="shell"><LanguageSwitch /><section aria-live="polite">
    <h1>{!destination ? (kk ? "Стенд табылмады" : "Стенд не найден") : expired ?
      (kk ? "Стенд әзірге жауап бермеді" : "Стенд пока не ответил") :
      (kk ? "Стендке қосылып жатырмыз" : "Подключаемся к стенду")}</h1>
    {destination && !expired && isJuryStand(stand) && <ol className="connect-steps">
      <li data-state={phase > 0 ? "done" : "current"}>{kk ? "Стенд оянуда" : "Будим стенд"}{phase === 0 && checks > 1 ? ` · ${checks}` : ""}</li>
      <li data-state={phase > 0 ? "current" : "todo"}>{stand === "jury-client" ? (kk ? "Жеке оқу бөлмесі мен клиент ашылуда" : "Открываем личную учебную комнату и клиента")
        : (kk ? "Жеке оқу бөлмесі мен SOC кезегі ашылуда" : "Открываем личную учебную комнату и очередь SOC")}</li>
      <li data-state="todo">{kk ? "Құпиясөзсіз кіру" : "Вход без пароля"}</li>
    </ol>}
    {destination && !expired && <p>{kk ? "Алғашқы қосылу шамамен бір минут алуы мүмкін. Стенд дайын болғанда автоматты түрде ашылады." :
      "Первый запуск может занять около минуты. Когда стенд будет готов, он откроется автоматически."}</p>}
    {destination && expired && <button type="button" onClick={() => { setExpired(false); setAttempt(n => n + 1); }}>
      {kk ? "Қайта тексеру" : "Проверить ещё раз"}</button>}
    {destination && <p><a href={destination}>{stand === "wallet"
      ? (kk ? "Әмиянды тікелей ашу" : "Открыть кошелёк напрямую")
      : (kk ? "Стендті тікелей ашу" : "Открыть стенд напрямую")}</a></p>}
    <p><Link href="/mobile">{kk ? "Аударым симуляторын ашу" : "Открыть симулятор перевода"}</Link></p>
  </section></main>;
}

export default function ConnectPage() {
  return <LocaleProvider><Suspense><WalletEntry /></Suspense></LocaleProvider>;
}
