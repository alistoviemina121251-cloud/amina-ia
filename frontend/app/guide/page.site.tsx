import type { Metadata } from "next";
import { GuideView } from "@/features/guide/GuideView";
import { SiteShell } from "@/features/site/SiteShell";

export const metadata: Metadata = { title: "Guide d'utilisation" };

export default function Page() {
  return (
    <SiteShell>
      <div className="py-8">
        <GuideView />
      </div>
    </SiteShell>
  );
}
