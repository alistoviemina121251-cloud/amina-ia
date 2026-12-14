import type { Metadata } from "next";
import { Suspense } from "react";
import { StudioFallback, StudioView } from "@/features/studio/StudioView";

export const metadata: Metadata = { title: "Realistic Studio" };

export default function Page() {
  return (
    <Suspense fallback={<StudioFallback />}>
      <StudioView universe="realistic" />
    </Suspense>
  );
}
