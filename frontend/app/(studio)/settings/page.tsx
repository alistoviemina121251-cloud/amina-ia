import type { Metadata } from "next";
import { SettingsView } from "@/features/settings/SettingsView";

export const metadata: Metadata = { title: "Paramètres" };

export default function Page() {
  return <SettingsView />;
}
