import type { Metadata } from "next";
import { Suspense } from "react";
import { CharactersView } from "@/features/characters/CharactersView";
import { StudioFallback } from "@/features/studio/StudioView";

export const metadata: Metadata = { title: "Character Studio" };

export default function Page() {
  return (
    <Suspense fallback={<StudioFallback />}>
      <CharactersView />
    </Suspense>
  );
}
