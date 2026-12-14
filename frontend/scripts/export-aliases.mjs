// Après un export statique de Next.js (application de bureau et site public) : `node scripts/export-aliases.mjs <dossier>`.
//
// Next.js 16 écrit les fichiers de préchargement des segments dans des dossiers imbriqués
//   out/studio/realistic/__next.<groupe>/studio/realistic/__PAGE__.txt
// mais le navigateur les demande sous un nom « à plat » :
//   /studio/realistic/__next.<groupe>.studio.realistic.__PAGE__.txt
// Sans serveur Next.js pour faire la correspondance (fenêtre Tauri, serveur statique), ces demandes
// échouent en 404 : la navigation se rabat sur la page complète, mais le préchargement est perdu.
// Ce script ajoute une copie de chaque fichier sous le nom attendu. Il ne modifie aucun fichier existant.

import { copyFileSync, existsSync, readdirSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const outDir = fileURLToPath(new URL(`../${process.argv[2]}/`, import.meta.url));
let created = 0;

function filesUnder(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory() ? filesUnder(path) : [path];
  });
}

function visit(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name === "_next") continue;
    const path = join(dir, entry.name);
    if (!entry.name.startsWith("__next.")) {
      visit(path);
      continue;
    }
    for (const file of filesUnder(path)) {
      const flat = join(dir, `${entry.name}.${relative(path, file).split(sep).join(".")}`);
      if (!existsSync(flat)) {
        copyFileSync(file, flat);
        created += 1;
      }
    }
  }
}

if (!existsSync(outDir)) {
  console.error("export-aliases : dossier introuvable (lancez d'abord npm run build:desktop ou build:site).");
  process.exit(1);
}
visit(outDir);
console.log(`export-aliases : ${created} fichier(s) de préchargement ajoutés.`);
