import type { Metadata } from "next";
import { DownloadView } from "@/features/site/DownloadView";
import { SiteShell } from "@/features/site/SiteShell";

export const metadata: Metadata = { title: "Télécharger" };

export default function Page() {
  return (
    <SiteShell>
      <DownloadView />
    </SiteShell>
  );
}
