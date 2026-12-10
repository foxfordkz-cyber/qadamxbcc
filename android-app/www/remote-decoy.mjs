// Remote-control decoy, client side. While someone controls the phone, a transfer to a new
// payee shows an ordinary receipt (the server pays nothing). When the remote session is over,
// the client alone is told the truth, calmly, once.
import { Capacitor, registerPlugin } from "./vendor/capacitor.js";
import { deviceSignals } from "./device-signals.mjs";

const plugin = registerPlugin("DeviceSignals");
export const POLL_MS = 4000;

export const live = signals => signals?.screen_share_active === true;

// Watches the native signal (event + polling as a fallback). Calls onEnded once per session
// that ends; also once at start when no session is active, to deliver a truth left pending
// by an app restart.
export function watchRemoteSession(onEnded, {
  read = deviceSignals,
  listen = Capacitor.isNativePlatform() ? (cb => plugin.addListener("remoteSession", cb)) : null,
  every = POLL_MS,
  timers = globalThis,
} = {}) {
  let active = null, stopped = false, busy = false;
  const check = async hint => {
    if (stopped || busy) return;
    busy = true;
    try {
      const now = hint ?? live(await read());
      const ended = !now && active !== false;
      active = now;
      if (ended) await onEnded();
    } catch { /* the next tick retries */ }
    finally { busy = false; }
  };
  const timer = timers.setInterval(() => void check(), every);
  const handle = listen?.(change => void check(change?.screen_share_active === true));
  void check();
  return () => {
    stopped = true;
    timers.clearInterval(timer);
    void Promise.resolve(handle).then(h => h?.remove?.()).catch(() => {});
  };
}

export async function revealDecoys(gateway) {
  const result = await gateway.request("/protection/remote-session/ended", "POST", {});
  return Array.isArray(result?.revealed) && result.revealed.length ? result : null;
}

const money = value => Number(value).toLocaleString("ru-RU", {maximumFractionDigits: 2}) + " ₸";

export function revealView(result, {T, E, lang}) {
  if (!result) return "";
  const message = lang === "ru" ? result.message_ru : result.message_kk;
  const rows = result.revealed.map(r => `<li><strong>${E(money(r.amount))}</strong> · ${E(T("не отправлено", "жіберілген жоқ"))}</li>`).join("");
  return `<div class="decoy-reveal" role="alertdialog" aria-modal="true" aria-labelledby="decoy-title">` +
    `<section class="paper"><i class="art art-shield" aria-hidden="true"></i>` +
    `<h2 id="decoy-title">${E(T("Ваши деньги на месте", "Ақшаңыз орнында"))}</h2>` +
    `<p>${E(message)}</p><ul class="decoy-list">${rows}</ul>` +
    `<p class="fine">${E(T("Квитанцию «Перевод отправлен» видел тот, кто управлял телефоном. На самом деле банк ничего не отправил и уже проверяет получателя.",
      "«Аударым жіберілді» түбіртегін телефонды басқарған адам көрді. Шын мәнінде банк ештеңе жіберген жоқ және алушыны тексеріп жатыр."))}</p>` +
    `<button class="primary" data-action="decoy-ok">${E(T("Понятно", "Түсінікті"))}</button></section></div>`;
}
