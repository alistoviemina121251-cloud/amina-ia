/**
 * Installateur proposé par le site public. `scripts/build-release.py` transmet ces informations, mesurées sur le fichier
 * réellement construit. Sans elles, le site indique qu'aucune version n'est encore disponible.
 */
type Release = { version: string; file: string; size_bytes: number; sha256: string; date: string };

/** Sous-dossier où le site est publié, par exemple « /amina-ia ». Vide à la racine d'un domaine. */
export const BASE_PATH = process.env.NEXT_PUBLIC_AMINA_BASE_PATH ?? "";

/** Adresse du code source, une fois publié. */
export const SOURCE_URL = process.env.NEXT_PUBLIC_AMINA_SOURCE_URL || null;

/** Formulaire d'essai sur GitHub (`.github/ISSUE_TEMPLATE/retour.yml`). */
export const REPORT_URL = SOURCE_URL ? `${SOURCE_URL}/issues/new?template=retour.yml` : null;

export const RELEASE: Release | null = process.env.NEXT_PUBLIC_AMINA_RELEASE ? (JSON.parse(process.env.NEXT_PUBLIC_AMINA_RELEASE) as Release) : null;

export const INSTALLER_URL = RELEASE ? `${BASE_PATH}/files/${RELEASE.file}` : null;
