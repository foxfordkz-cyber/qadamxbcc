"use client";

import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";
import { LanguageSwitch } from "@/components/language-switch";
import { LocaleProvider, useLocale } from "@/lib/i18n";
import "@/components/status-page.css";

function NotFoundView() {
  const { lang } = useLocale();
  const kk = lang === "kk";
  return <main className="status-page">
    <header className="status-top">
      <Link href="/" className="status-brand"><BrandMark size={32} />Saq Bol</Link>
      <LanguageSwitch />
    </header>
    <section className="status-card">
      <span className="status-code" aria-hidden="true">404</span>
      <h1>{kk ? "Бұл бет табылмады" : "Такой страницы нет"}</h1>
      <p>{kk ? "Сілтеме ескірген немесе қате терілген. Басты беттен немесе аударым симуляторынан бастаңыз." : "Ссылка устарела или набрана с ошибкой. Начните с главной страницы или с симулятора перевода."}</p>
      <div className="status-actions">
        <Link className="status-btn" href="/">{kk ? "Басты бет" : "На главную"}</Link>
        <Link className="status-btn status-btn-ghost" href="/mobile?screen=transfer">{kk ? "Сценарийді байқау" : "Попробовать сценарий"}</Link>
      </div>
    </section>
    <p className="status-foot">{kk ? "Оқу прототипі · синтетикалық деректер" : "Учебный прототип · синтетические данные"}</p>
  </main>;
}

export default function NotFound() {
  return <LocaleProvider><NotFoundView /></LocaleProvider>;
}
