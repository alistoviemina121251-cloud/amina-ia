# frontend/ : interface et site public

Next.js 16, React 19, TypeScript, Tailwind CSS 4. Textes en français et en anglais.

| Commande | Résultat |
|---|---|
| `npm run dev` | Interface de développement sur http://localhost:3100 (le moteur local doit tourner) |
| `npm run build:desktop` | Interface de l'application, en fichiers statiques : `out/` |
| `npm run build:site` | Site public, en fichiers statiques : `out-site/`. Utilisé par `scripts/build-release.py` |
| `npm run typecheck`, `npm run lint` | Contrôles |

- `app/` : les routes. Les fichiers `*.site.tsx` sont les pages du site public, et elles seules.
- `features/` : une page ou un thème par dossier. `features/guide` sert à l'application et au site.
- `locales/` : textes de l'application. Le dictionnaire anglais doit avoir la même forme que le français.
- `lib/desktop.ts` : ce que l'application installée transmet à la page.
