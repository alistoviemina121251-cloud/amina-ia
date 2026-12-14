/** Ce que l'application installée transmet à la page avant son chargement (`page_settings` dans desktop/src-tauri/src/lib.rs). */
type DesktopInfo = {
  /** Adresse du moteur : le port 8100, ou un autre s'il était déjà pris sur cet ordinateur. */
  api: string;
  /** Journal du moteur, utile si celui-ci ne démarre pas. */
  log: string;
};

declare global {
  interface Window {
    __AMINA_DESKTOP__?: DesktopInfo;
  }
}

/** `null` dans un navigateur. */
export const desktop: DesktopInfo | null = typeof window === "undefined" ? null : (window.__AMINA_DESKTOP__ ?? null);
