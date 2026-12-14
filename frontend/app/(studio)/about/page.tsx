import type { Metadata } from "next";
import { AboutView } from "@/features/about/AboutView";

export const metadata: Metadata = { title: "À propos" };

export default function Page() {
  return <AboutView />;
}
