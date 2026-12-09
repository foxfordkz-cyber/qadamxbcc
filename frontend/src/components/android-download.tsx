import { Download } from "lucide-react";
import release from "../../public/downloads/current.json";

export function AndroidDownload({ kk, compact = false }: { kk: boolean; compact?: boolean }) {
  return <a className={compact ? "demo-strip-link" : "pitch-link"} href={(process.env.NEXT_PUBLIC_BASE_PATH ?? "") + "/download/android/"}
    aria-label={compact ? `${kk ? "Android жүктеу" : "Скачать для Android"} · ${release.version}` : undefined}>
    <Download aria-hidden size={compact ? 14 : 17} />
    {compact ? "Android" : kk ? "Android жүктеу" : "Скачать для Android"} · {release.version}
  </a>;
}
