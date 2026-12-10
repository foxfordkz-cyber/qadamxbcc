"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BrandMark } from "@/components/brand-mark";
import "@/components/trainer.css";
import { trainerScenarios, trainerUi, trainerText, type TrainerLang, type TrainerOptionId } from "@/content/trainer";

// Anonymous, device-only results: per situation, how many times the visitor answered
// correctly / incorrectly. Kept in localStorage only; nothing is sent to the backend.
const TALLY_KEY = "bcc-shield.trainer.v1";
type Tally = Record<string, { correct: number; incorrect: number }>;

function readTally(): Tally {
  try {
    const raw = window.localStorage.getItem(TALLY_KEY);
    return raw ? (JSON.parse(raw) as Tally) : {};
  } catch {
    return {};
  }
}

function recordAnswer(id: string, correct: boolean) {
  try {
    const tally = readTally();
    const entry = tally[id] ?? { correct: 0, incorrect: 0 };
    if (correct) entry.correct += 1;
    else entry.incorrect += 1;
    tally[id] = entry;
    window.localStorage.setItem(TALLY_KEY, JSON.stringify(tally));
  } catch {
    /* Storage can be disabled; the trainer still works in memory. */
  }
}

export default function TrainerPage() {
  // Kazakh by default; ?lang=ru opens Russian. Kept local to the page so the
  // global locale provider's saved choice does not override the URL.
  const [lang, setLang] = useState<TrainerLang>("kk");
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState<TrainerOptionId | null>(null);
  const [results, setResults] = useState<boolean[]>([]);
  const [finished, setFinished] = useState(false);

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("lang");
    if (requested === "ru" || requested === "kk") setLang(requested);
  }, []);

  const total = trainerScenarios.length;
  const done = finished;
  const scenario = trainerScenarios[index];
  const score = results.filter(Boolean).length;
  const ui = (key: keyof typeof trainerUi) => trainerText(trainerUi[key], lang);
  const toggleLabel = (value: TrainerLang) => (value === "kk" ? "ҚАЗ" : "РУС");

  const choose = (option: TrainerOptionId) => {
    if (answer || !scenario) return;
    const correct = option === scenario.correct;
    setAnswer(option);
    setResults(prev => [...prev, correct]);
    recordAnswer(scenario.id, correct);
  };

  const restart = () => {
    setIndex(0);
    setAnswer(null);
    setResults([]);
    setFinished(false);
  };

  return <main className="status-page trainer-page">
    <header className="status-top">
      <Link href="/" className="status-brand"><BrandMark size={32} />Saq Bol</Link>
      <div className="trainer-lang" role="group" aria-label={lang === "kk" ? "Тіл" : "Язык"}>
        {(["kk", "ru"] as const).map(value => <button key={value} type="button"
          aria-pressed={lang === value} onClick={() => setLang(value)}>{toggleLabel(value)}</button>)}
      </div>
    </header>

    {done ? <section className="status-card trainer-card" aria-live="polite">
      <h1>{ui("resultTitle")}</h1>
      <p className="trainer-score" aria-label={`${score}/${total}`}><span>{score}</span>/{total}</p>
      <p>{ui("resultText").replace("{n}", String(score))}</p>
      <div className="status-actions">
        <button className="status-btn" type="button" onClick={restart}>{ui("restart")}</button>
        <Link className="status-btn status-btn-ghost" href="/">{ui("home")}</Link>
      </div>
    </section> : <section className="status-card trainer-card">
      <header className="trainer-head">
        <h1>{ui("title")}</h1>
        <p>{ui("subtitle")}</p>
        <div className="trainer-progress" role="progressbar" aria-valuemin={1} aria-valuemax={total} aria-valuenow={index + 1}
          aria-label={ui("progress").replace("{n}", String(index + 1))}>
          <i style={{ width: `${((index + (answer ? 1 : 0)) / total) * 100}%` }} />
        </div>
        <span className="trainer-counter">{ui("progress").replace("{n}", String(index + 1))}</span>
      </header>

      <article className="trainer-message">
        <span className="trainer-source">{trainerText(scenario.source, lang)}</span>
        <p>{trainerText(scenario.text, lang)}</p>
      </article>

      <div className="trainer-answers">
        {scenario.options.map(option => {
          const picked = answer === option.id;
          const state = answer === null ? "" : option.id === scenario.correct ? " is-correct" : picked ? " is-wrong" : " is-dim";
          return <button key={option.id} type="button" className={`trainer-answer${state}`}
            disabled={answer !== null} onClick={() => choose(option.id)}>
            {trainerText(option.label, lang)}
          </button>;
        })}
      </div>

      {answer && <div className="trainer-feedback" role="status">
        <strong className={answer === scenario.correct ? "is-ok" : "is-bad"}>
          {answer === scenario.correct ? ui("correct") : ui("incorrect")}
        </strong>
        <p>{trainerText(scenario.explanation, lang)}</p>
        <button className="status-btn" type="button" onClick={() => {
          if (index + 1 < total) {
            setIndex(index + 1);
            setAnswer(null);
          } else {
            setFinished(true);
          }
        }}>
          {index + 1 < total ? ui("next") : ui("finish")}
        </button>
      </div>}
    </section>}

    <p className="status-foot">{ui("disclaimer")}</p>
  </main>;
}
