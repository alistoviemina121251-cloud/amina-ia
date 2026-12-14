import type { Metadata } from "next";
import { Suspense } from "react";
import { ScenesView } from "@/features/scenes/ScenesView";
import { StudioFallback } from "@/features/studio/StudioView";

export const metadata: Metadata = { title: "Scene Generator" };

export default function Page() {
  return (
    <Suspense fallback={<StudioFallback />}>
      <ScenesView />
    </Suspense>
  );
}
