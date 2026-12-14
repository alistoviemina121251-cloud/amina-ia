/**
 * `npm run build` : construit l'installateur Windows.
 *
 *  1. scripts/build-runtime.py : le Python et le moteur embarqués, avec les licences ;
 *  2. `tauri build` : l'interface, le programme, puis l'installateur NSIS ;
 *  3. contrôle : le programme publié ne contient aucun chemin de l'ordinateur de construction.
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const desktop = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const root = path.dirname(desktop);
const cargoHome = process.env.CARGO_HOME ?? path.join(homedir(), ".cargo");
const python = path.join(root, "backend", ".venv", "Scripts", "python.exe");

function run(command, args, env = {}) {
  const { status, error } = spawnSync(command, args, { cwd: desktop, stdio: "inherit", env: { ...process.env, ...env } });
  if (error) throw error;
  if (status !== 0) process.exit(status ?? 1);
}

if (!existsSync(python)) throw new Error(`Python du projet introuvable : ${python}. Créez d'abord backend/.venv (voir le README).`);
const cargoPath = [path.join(cargoHome, "bin"), process.env.PATH].join(path.delimiter);
run(python, [path.join(root, "scripts", "build-runtime.py")], { PATH: cargoPath });

// Rust inscrit dans le programme le chemin des fichiers compilés, qui contient le nom de l'utilisateur : il est remplacé.
const flags = [
  [root, "amina"],
  [cargoHome, "cargo"],
].map(([from, to]) => `--remap-path-prefix=${from}=${to}`);
const tauri = path.join(desktop, "node_modules", "@tauri-apps", "cli", "tauri.js");
run(process.execPath, [tauri, "build", "--config", "src-tauri/tauri.release.conf.json", ...process.argv.slice(2)], {
  PATH: cargoPath,
  CARGO_ENCODED_RUSTFLAGS: flags.join("\x1f"),
});

const program = readFileSync(path.join(desktop, "src-tauri", "target", "release", "amina-ia.exe"));
for (const encoding of ["utf8", "utf16le"]) {
  if (program.includes(Buffer.from(homedir(), encoding))) throw new Error("Le programme contient encore le chemin du dossier personnel.");
}
