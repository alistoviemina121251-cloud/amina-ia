import type { Metadata } from "next";
import { Suspense } from "react";
import { VoiceStudioView } from "@/features/audio/VoiceStudioView";
import { StudioFallback } from "@/features/studio/StudioView";

export const metadata: Metadata = { title: "Voice Studio" };

export default function Page() {
  return (
    <Suspense fallback={<StudioFallback />}>
      <VoiceStudioView />
    </Suspense>
  );
}
