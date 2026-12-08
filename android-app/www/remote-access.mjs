// Bridge to the native RemoteAccess plugin (Kotlin). The browser wallet has no way to see
// installed apps, so it reports nothing and shows no banner.
import { Capacitor, registerPlugin } from "./vendor/capacitor.js";

export const CODES = ["anydesk", "rustdesk", "teamviewer", "quicksupport"];
const plugin = registerPlugin("RemoteAccess");

export function normalizeRemote(raw) {
  const apps = Array.isArray(raw?.apps) ? [...new Set(raw.apps.filter((a) => CODES.includes(a)))] : [];
  return { apps, screenCapture: raw?.screenCapture === true, captureKnown: raw?.captureKnown === true };
}

export async function checkRemoteAccess(native = Capacitor.isNativePlatform(), bridge = plugin) {
  if (!native) return normalizeRemote(null);
  try {
    return normalizeRemote(await bridge.check());
  } catch {
    return normalizeRemote(null);
  }
}

// Fields for TransferContextIn: the server adds REMOTE_ACCESS_APP to the scoring reasons.
export function remoteContext(state) {
  const found = normalizeRemote(state);
  return { remote_access_apps: found.apps, screen_share_active: found.screenCapture };
}

const NAMES = { anydesk: "AnyDesk", rustdesk: "RustDesk", teamviewer: "TeamViewer", quicksupport: "TeamViewer QuickSupport" };

export function remoteBanner(state, T, E) {
  const found = normalizeRemote(state);
  if (!found.apps.length && !found.screenCapture) return "";
  const names = found.apps.map((a) => NAMES[a]).join(", ");
  const what = found.screenCapture && !found.apps.length
    ? T("Экран телефона сейчас показывают или записывают.", "Телефон экраны қазір көрсетіліп не жазылып жатыр.")
    : T("Найдено приложение для удалённого управления", "Қашықтан басқару қолданбасы табылды") + (names ? " (" + E(names) + ")" : "") + ".";
  return '<section class="remote-banner" role="status"><i class="art art-warning" aria-hidden="true"></i><div><strong>' + what + '</strong><p>' +
    T("Банк никогда не просит его устанавливать. Закройте его, прежде чем продолжить.", "Банк оны орнатуды ешқашан сұрамайды. Жалғастырмас бұрын оны жабыңыз.") + '</p></div></section>';
}
