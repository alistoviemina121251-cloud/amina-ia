"use client";

import { useLayoutEffect } from "react";

/**
 * Titre de l'onglet dans la langue choisie. Les métadonnées des pages sont en français, et Next.js les réécrit
 * après le premier affichage : le titre est donc remis à chaque changement, tant que la page est ouverte.
 */
export function useDocumentTitle(title: string) {
  useLayoutEffect(() => {
    const wanted = `${title} · AMINA IA`;
    const apply = () => {
      if (document.title !== wanted) document.title = wanted;
    };
    apply();
    const observer = new MutationObserver(apply);
    observer.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, [title]);
}
