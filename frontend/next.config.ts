import type { NextConfig } from "next";

/**
 * Le même projet produit trois choses :
 *
 *  - `npm run dev` / `npm run build` : l'interface, pour le développement ;
 *  - `npm run build:desktop` : l'interface en fichiers statiques (`out/`), chargée par la fenêtre de l'application ;
 *  - `npm run build:site` : le site public (`out-site/`). Ses pages sont les fichiers `*.site.tsx`, et elles seules : le
 *    studio a besoin du moteur local, il n'est donc pas publié sur Internet.
 *
 * L'export statique de Next.js ne prend pas encore en charge Cache Components ni Partial Prefetching.
 */
const script = process.env.npm_lifecycle_event;
const site = script === "build:site";
const desktop = script === "build:desktop";
const basePath = process.env.NEXT_PUBLIC_AMINA_BASE_PATH || undefined;

const nextConfig: NextConfig = {
  cacheComponents: !desktop && !site,
  partialPrefetching: !desktop && !site,
  ...(desktop || site ? { output: "export" as const, trailingSlash: true } : {}),
  ...(site ? { pageExtensions: ["site.tsx"], distDir: "out-site", basePath } : {}),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
