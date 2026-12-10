"use client";

import { useEffect, useState } from "react";

const KEY = "saqbol.a11y.large";
const EVENT = "saqbol:large-text";

/**
 * "Aa" for large text. mobile-client.css scales the phone while any .phone-text-size is pressed.
 * Every copy (page header, pause sheet) shares one state, so pressing one updates the others.
 */
export function PhoneTextSize({ label, showLabel = false }: { label: string; showLabel?: boolean }) {
  const [largeText, setLargeText] = useState(false);
  useEffect(() => {
    try { setLargeText(localStorage.getItem(KEY) === "true"); } catch { /* Storage is optional. */ }
    const sync = (event: Event) => setLargeText((event as CustomEvent<boolean>).detail);
    window.addEventListener(EVENT, sync);
    return () => window.removeEventListener(EVENT, sync);
  }, []);
  function toggleText() {
    const value = !largeText;
    setLargeText(value);
    try { localStorage.setItem(KEY, String(value)); } catch { /* Keep the preference for this visit. */ }
    window.dispatchEvent(new CustomEvent(EVENT, { detail: value }));
  }
  return <button type="button" className={showLabel ? "phone-text-size phone-text-size-labelled" : "phone-text-size"} aria-label={label} title={label} aria-pressed={largeText} onClick={toggleText}>
    <span aria-hidden="true">Аа</span>{showLabel && <small aria-hidden="true">{label}</small>}
  </button>;
}
