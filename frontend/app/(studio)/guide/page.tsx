import type { Metadata } from "next";
import { GuideView } from "@/features/guide/GuideView";

export const metadata: Metadata = { title: "Guide d'utilisation" };

export default function Page() {
  return <GuideView />;
}
