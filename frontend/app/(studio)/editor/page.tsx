import type { Metadata } from "next";
import { Suspense } from "react";
import { MontagesView } from "@/features/montage/MontagesView";
import { StudioFallback } from "@/features/studio/StudioView";

export const metadata: Metadata = { title: "Video Editor" };

export default function Page() {
  return (
    <Suspense fallback={<StudioFallback />}>
      <MontagesView />
    </Suspense>
  );
}
