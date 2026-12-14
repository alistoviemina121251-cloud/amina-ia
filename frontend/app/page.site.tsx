import { SiteHomeView } from "@/features/site/SiteHomeView";
import { SiteShell } from "@/features/site/SiteShell";

export default function Page() {
  return (
    <SiteShell>
      <SiteHomeView />
    </SiteShell>
  );
}
