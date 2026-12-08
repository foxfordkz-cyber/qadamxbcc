import { Capacitor, registerPlugin } from "./vendor/capacitor.js";
import { Gateway, GatewayError, isWalletRole } from "./gateway.mjs";
import { checkProtocol } from "./compatibility.mjs";
import { installedBuild } from "./native.mjs";
const vault = registerPlugin("DeviceVault");
const native = Capacitor.isNativePlatform();
export const hasNativeDialer = native;
export const openBankDialer = () => vault.openBankDialer();
const utf8 = new TextEncoder();
const web = !native && typeof document !== "undefined" && document.documentElement.hasAttribute("data-web-wallet");
const fallback = new Map(); // Browser preview has no durable secret storage.
// One-tap jury entry: the server already set the HttpOnly session cookie. The fragment
// carries only the synthetic subject id and the language, never a secret.
if (web && typeof location !== "undefined") {
  const entry = /^#saq-enter=([0-9a-f-]{36})(?:&lang=(kk|ru))?$/i.exec(location.hash);
  if (entry) {
    try {
      localStorage.removeItem("qadam.session");
      sessionStorage.setItem("qadam.session", JSON.stringify({ origin: location.origin, subject: entry[1].toLowerCase(), remember: false }));
      if (entry[2]) localStorage.setItem("qadam.language", entry[2]);
    } catch { /* Storage can be disabled; the password form stays available. */ }
    history.replaceState(null, "", location.pathname + location.search);
  }
}
export const read = async slot => {
  if (slot === "session" && web) {
    const stored = sessionStorage.getItem("qadam.session") || localStorage.getItem("qadam.session");
    return stored ? JSON.parse(stored) : null;
  }
  const value = native ? (await vault.read({slot})).value : web ? sessionStorage.getItem("qadam."+slot) : fallback.get(slot);
  return value ? JSON.parse(value) : null;
};
export const write = async (slot, value) => {
  const record = value == null ? null : JSON.stringify(value);
  if (slot === "session" && web && value == null) localStorage.removeItem("qadam.session");
  if (native) await vault.put({slot, value:record});
  else if (web) {
    if (record === null) sessionStorage.removeItem("qadam."+slot);
    else sessionStorage.setItem("qadam."+slot,record);
  } else if (record == null) fallback.delete(slot);
  else fallback.set(slot, record);
};
export const scopeKey = async (origin, owner) => Array.from(new Uint8Array(
  await crypto.subtle.digest("SHA-256", utf8.encode(origin+"|"+owner))), b=>b.toString(16).padStart(2,"0")).join("");
export const printPacket = lines => native ? registerPlugin("PacketPrinter").print({lines}) : window.print();
export const openGuardian = username => {
  if (!/^[A-Za-z][A-Za-z0-9_]{3,28}bot$/i.test(username)) throw Error("guardian_unavailable");
  const url="https://t.me/"+username;
  if (native) return vault.openGuardian({username});
  window.open(url, "_blank", "noopener,noreferrer");
};
export const shareInvite = url => native ? vault.shareInvite({url}) : navigator.share({url});
let origin;
async function getGateway() {
  if (native) origin = (await vault.config()).origin;
  else if (location.protocol === "https:" || (web && ["127.0.0.1","localhost"].includes(location.hostname))) origin = location.origin;
  else if (["127.0.0.1","localhost"].includes(location.hostname)) origin = "http://127.0.0.1:18001";
  else origin = "";
  if (!origin) throw new GatewayError(503);
  const gateway=new Gateway(origin, undefined, origin);
  gateway.webSession=web;
  const info = await installedBuild();
  const support = await checkProtocol(gateway, info ? Number(info.build) : null);
  if (support === "update_required") throw new GatewayError(426);
  if (support === "invalid") throw new GatewayError(502);
  return gateway;
}
export async function signIn(login, password, remember = true) {
  const gateway = await getGateway();
  gateway.remember = remember;
  // One retry for an explicit gateway failure; an unanswered login already waits up to two minutes.
  let result;
  for (let attempt = 0; ; attempt++) {
    try { result = await gateway.request("/auth/login","POST",{login,password}); break; }
    catch (e) {
      if (attempt >= 1 || !(e instanceof GatewayError) || ![502, 503, 504].includes(e.status)) throw e;
      await new Promise(resolve => setTimeout(resolve, 5000));
    }
  }
  if (!isWalletRole(result.role) || (!web && typeof result.token !== "string") ||
      typeof result.subject !== "string") throw new GatewayError(502);
  gateway.role = result.role; gateway.token = web ? "cookie" : result.token; gateway.subject=result.subject;
  await write("session", null);
  if (web) {
    const storage = remember ? localStorage : sessionStorage;
    storage.setItem("qadam.session", JSON.stringify({origin, subject: result.subject, remember}));
  } else if (remember) {
    await write("session", {origin, token: result.token, remember: true});
  }
  gateway.ephemeralStore = result.ephemeral_store === true;
  return {gateway,subject:result.subject};
}
// One tap, no typing. The device is remembered: reopening the app goes straight to home, and
// an expired demo session is renewed silently instead of showing the password form.
export async function demoSignIn(lang) {
  const gateway = await getGateway();
  gateway.remember = true;
  const result = await gateway.demo(lang);
  if (web && typeof result.url === "string") {
    const link = new URL(result.url, location.origin);
    if (link.origin !== location.origin || !/^\/jury\/enter\/[\w.-]+$/.test(link.pathname)) throw new GatewayError(502);
    location.assign(link.href);
    return null;
  }
  if (result.role !== "client" || typeof result.subject !== "string" || (!web && typeof result.token !== "string")) throw new GatewayError(502);
  gateway.role = "client"; gateway.token = web ? "cookie" : result.token; gateway.subject = result.subject;
  gateway.ephemeralStore = result.ephemeral_store === true;
  await write("session", null);
  if (web) localStorage.setItem("qadam.session", JSON.stringify({origin, subject: result.subject, remember: true, demo: true}));
  else await write("session", {origin, token: result.token, remember: true, demo: true});
  return {gateway, subject: result.subject};
}
export async function initialize(onLogin,onFailure) {
  const saved = await read("session");
  if (!saved) return;
  try {
    const gateway = await getGateway();
    if (saved.origin !== origin) { await write("session",null); return; }
    gateway.token = web ? "cookie" : saved.token; gateway.subject=saved.subject;
    const user = await gateway.request("/session");
    if (!isWalletRole(user.role) || typeof user.subject !== "string") throw new GatewayError(502);
    if (web && saved.subject !== user.subject) throw new GatewayError(401);
    gateway.remember = saved.remember ?? true;
    gateway.role = user.role;
    gateway.ephemeralStore = user.ephemeral_store === true;
    await onLogin(gateway,user.subject);
  } catch(e) {
    if ((e.status === 401 || e.status === 403) && saved.demo) {
      try {
        const renewed = await demoSignIn(saved.lang || (typeof localStorage !== "undefined" && localStorage.getItem("qadam.language")) || "kk");
        if (renewed) { await onLogin(renewed.gateway, renewed.subject); return; }
        if (web) return;
      } catch (again) { e = again; }
    }
    if (e.status === 401 || e.status === 403) await write("session",null);
    onFailure(e);
  }
}
