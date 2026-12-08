// Remote-control apps and screen mirroring, read natively on Android. A browser reports nothing.
import { Capacitor, registerPlugin } from "./vendor/capacitor.js";

const KNOWN = ["anydesk", "rustdesk", "teamviewer", "quicksupport"];
const plugin = registerPlugin("DeviceSignals");

// Only positive findings are sent, so an older server sees the same request as before.
export function signalContext(found) {
  const apps = KNOWN.filter(name => found?.remote_access_apps?.includes(name));
  return {
    ...(apps.length ? {remote_access_apps: apps} : {}),
    ...(found?.screen_share_active === true ? {screen_share_active: true} : {}),
  };
}

export async function deviceSignals(source = Capacitor.isNativePlatform() ? plugin : null) {
  if (!source) return {};
  try { return signalContext(await source.read()); } catch { return {}; }
}
