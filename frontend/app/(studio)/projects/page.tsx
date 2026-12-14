import type { Metadata } from "next";
import { ProjectsView } from "@/features/projects/ProjectsView";

export const metadata: Metadata = { title: "Mes projets" };

export default function Page() {
  return <ProjectsView />;
}
