"use client";

import { useEffect, useState } from "react";
import { Film } from "lucide-react";
import { videoSeconds } from "@/features/montage/timeline";
import { api } from "@/lib/api";
import type { Video } from "@/lib/types";

const WIDTH = 240;
const posters = new Map<string, Promise<string | null>>();
let queue: Promise<unknown> = Promise.resolve();

/** Une image de la vidéo, prise une seule fois. Les vidéos sont ouvertes l'une après l'autre, puis refermées. */
function posterOf(video: Video): Promise<string | null> {
  const known = posters.get(video.id);
  if (known) return known;
  const result = queue.then(() => capture(video));
  queue = result;
  posters.set(video.id, result);
  return result;
}

function capture(video: Video): Promise<string | null> {
  return new Promise((resolve) => {
    const element = document.createElement("video");
    const finish = (image: string | null) => {
      window.clearTimeout(timer);
      element.removeAttribute("src");
      element.load();
      if (image === null) posters.delete(video.id);
      resolve(image);
    };
    const timer = window.setTimeout(() => finish(null), 8000);
    element.crossOrigin = "anonymous";
    element.muted = true;
    element.preload = "auto";
    element.onerror = () => element.hasAttribute("src") && finish(null);
    element.onloadedmetadata = () => (element.currentTime = Math.min(1, videoSeconds(video) / 3));
    element.onseeked = () => {
      const canvas = document.createElement("canvas");
      canvas.width = WIDTH;
      canvas.height = Math.round((WIDTH * video.height) / video.width);
      canvas.getContext("2d")!.drawImage(element, 0, 0, canvas.width, canvas.height);
      finish(canvas.toDataURL("image/webp", 0.8));
    };
    element.src = api.videos.fileUrl(video.id);
  });
}

/** Vignette d'une vidéo. Décorative : le titre est écrit à côté. */
export function Poster({ video, className = "", fit = "cover" }: { video: Video; className?: string; fit?: "cover" | "contain" }) {
  const [image, setImage] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    void posterOf(video).then((result) => !cancelled && setImage(result));
    return () => {
      cancelled = true;
    };
  }, [video]);
  return image ? (
    // Image locale minuscule (data:) : l'optimiseur d'images n'apporterait rien.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={image} alt="" draggable={false} className={`${fit === "cover" ? "object-cover" : "object-contain"} ${className}`} />
  ) : (
    <span className={`grid place-items-center bg-ink-950 ${className}`}>
      <Film className="size-4 text-zinc-600" aria-hidden="true" />
    </span>
  );
}
