import { AppShell } from "@/components/AppShell";
import { AudioJobProvider } from "@/features/audio/AudioJobContext";
import { ComponentJobProvider } from "@/features/components/ComponentJobContext";
import { GenerationProvider } from "@/features/generation/GenerationContext";
import { MontageJobProvider } from "@/features/montage/MontageJobContext";
import { RenderProvider } from "@/features/three-d/RenderContext";

export default function StudioLayout({ children }: { children: React.ReactNode }) {
  return (
    <GenerationProvider>
      <RenderProvider>
        <AudioJobProvider>
          <MontageJobProvider>
            <ComponentJobProvider>
              <AppShell>{children}</AppShell>
            </ComponentJobProvider>
          </MontageJobProvider>
        </AudioJobProvider>
      </RenderProvider>
    </GenerationProvider>
  );
}
