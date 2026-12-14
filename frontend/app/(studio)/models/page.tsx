import type { Metadata } from "next";
import { ModelManagerView } from "@/features/models/ModelManagerView";

export const metadata: Metadata = { title: "Modèles IA" };

export default function Page() {
  return <ModelManagerView />;
}
