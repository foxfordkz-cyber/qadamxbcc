import type { Metadata } from "next";
import { DemoLive } from "@/components/demo-live";
import { LocaleProvider } from "@/lib/i18n";

export const metadata: Metadata = {
  title: "Saq Bol — тікелей демо / живое демо",
  description: "Сахнаға арналған автопилот: клиент, жақын адам және SOC бір экранда. Автопилот для сцены: клиент, близкий и SOC на одном экране.",
  robots: { index: false, follow: false },
};
export default function DemoLivePage() {
  return <LocaleProvider><DemoLive /></LocaleProvider>;
}
