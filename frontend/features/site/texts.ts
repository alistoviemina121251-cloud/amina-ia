import type { Locale } from "@/lib/i18n";

const fr = {
  nav: { home: "Accueil", download: "Télécharger", guide: "Guide", source: "Code source" },
  home: {
    badge: "Première version publique (bêta) · Windows",
    download: "Télécharger AMINA IA",
    guide: "Lire le guide",
    honesty:
      "Tout est calculé par votre ordinateur. La vidéo par IA demande une carte graphique NVIDIA et du temps : environ 13 minutes pour 3 secondes de vidéo sur une petite carte RTX 2050. Le studio 3D, les voix et le montage fonctionnent sans carte NVIDIA.",
    featuresTitle: "Ce que vous pouvez faire",
    features: [
      ["Vidéo à partir d'un texte", "Décrivez une scène. L'IA la calcule sur votre carte NVIDIA, jusqu'à quelques secondes par clip."],
      ["Studio 3D", "Personnages animés, décors, objets, lumière et caméra : tout reste modifiable, puis Blender calcule la vidéo."],
      ["Voix et bruitages", "Lisez vos textes en français ou en anglais, créez des bruitages et ajoutez-les à vos vidéos."],
      ["Montage", "Assemblez vos clips, ajoutez transitions, sons et sous-titres, puis exportez en MP4."],
    ],
    galleryTitle: "Décors du studio 3D",
    galleryHint: "Images réelles, calculées par AMINA IA avec Blender.",
    gallery: { forest: "Forêt", city: "Ville", snow: "Neige", planet: "Planète" },
    limitsTitle: "Pas encore disponible",
  },
  download: {
    title: "Télécharger AMINA IA",
    subtitle: "Gratuit, open source, sans compte.",
    button: "Télécharger pour Windows · {size}",
    version: "Version {version} du {date} · Windows 11 et Windows 10 à jour, 64 bits",
    none: "Aucun installateur n'est encore proposé sur cette page.",
    warningTitle: "Windows affichera un avertissement",
    warning:
      "L'installateur n'a pas encore de signature numérique payante. Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur « Informations complémentaires », puis sur « Exécuter quand même ». Faites-le seulement si le fichier vient de cette page.",
    checkTitle: "Vérifier le fichier (facultatif)",
    check: "Dans PowerShell, cette commande affiche l'empreinte du fichier reçu. Elle doit être identique à celle-ci :",
    needsTitle: "Ce qu'il faut",
    needsHeaders: ["Pour…", "Carte graphique", "Place sur le disque"],
    needs: [
      ["Montage et voix", "Aucune en particulier", "environ 1,5 Go"],
      ["Studio 3D", "Conseillée", "environ 1 Go"],
      ["Vidéos et bruitages par IA", "NVIDIA GTX 16xx, RTX 20xx ou plus récente, 4 Go de mémoire au minimum", "environ 16 Go"],
    ],
    memory: "Mémoire vive : AMINA a été essayée avec 12 Go. Pour la vidéo par IA, 16 Go ou plus sont conseillés.",
    tested: "Testée sur un seul ordinateur pour l'instant : Windows 11, RTX 2050 (4 Go), 12 Go de mémoire. Elle n'a pas encore été essayée sous Windows 10.",
    report: "Dites comment elle fonctionne chez vous",
    contentsTitle: "Ce qui est installé",
    contents: [
      "AMINA IA et son moteur local, pour votre compte Windows seulement.",
      "Les gros programmes (Blender, PyTorch, ComfyUI…) et les modèles ne sont pas inclus. Vous les installez depuis l'application, après avoir vu leur taille et leur licence.",
      "Vos créations restent dans le dossier « AMINA IA » de votre dossier personnel. La désinstallation n'y touche pas.",
    ],
    next: "Suite : lire le guide",
  },
  footer: { license: "Code sous licence Apache-2.0. Scripts Blender sous GPL-3.0.", privacy: "Ce site n'utilise ni cookies, ni mesure d'audience." },
};

type SiteTexts = typeof fr;

const en: SiteTexts = {
  nav: { home: "Home", download: "Download", guide: "Guide", source: "Source code" },
  home: {
    badge: "First public version (beta) · Windows",
    download: "Download AMINA IA",
    guide: "Read the guide",
    honesty:
      "Everything is computed by your computer. AI video requires an NVIDIA graphics card and time: about 13 minutes for 3 seconds of video on a small RTX 2050 card. The 3D studio, voices and editing work without an NVIDIA card.",
    featuresTitle: "What you can do",
    features: [
      ["Video from text", "Describe a scene. AI computes it on your NVIDIA card, up to a few seconds per clip."],
      ["3D studio", "Animated characters, settings, props, light and camera: everything stays editable, then Blender renders the video."],
      ["Voices and sound effects", "Read your texts aloud in French or English, create sound effects and add them to your videos."],
      ["Editing", "Assemble your clips, add transitions, sounds and subtitles, then export to MP4."],
    ],
    galleryTitle: "3D studio settings",
    galleryHint: "Real images, rendered by AMINA IA with Blender.",
    gallery: { forest: "Forest", city: "City", snow: "Snow", planet: "Planet" },
    limitsTitle: "Not available yet",
  },
  download: {
    title: "Download AMINA IA",
    subtitle: "Free, open source, no account.",
    button: "Download for Windows · {size}",
    version: "Version {version} of {date} · Windows 11 and up-to-date Windows 10, 64-bit",
    none: "No installer is offered on this page yet.",
    warningTitle: "Windows will show a warning",
    warning:
      "The installer does not have a paid digital signature yet. If Windows shows “Windows protected your PC”, click “More info”, then “Run anyway”. Do this only if the file comes from this page.",
    checkTitle: "Check the file (optional)",
    check: "In PowerShell, this command shows the fingerprint of the file you received. It must be identical to this one:",
    needsTitle: "What you need",
    needsHeaders: ["For…", "Graphics card", "Disk space"],
    needs: [
      ["Editing and voices", "None in particular", "about 1.5 GB"],
      ["3D studio", "Recommended", "about 1 GB"],
      ["AI videos and sound effects", "NVIDIA GTX 16xx, RTX 20xx or newer, at least 4 GB of memory", "about 16 GB"],
    ],
    memory: "Memory: AMINA was tried with 12 GB. For AI video, 16 GB or more is recommended.",
    tested: "Tested on a single computer so far: Windows 11, RTX 2050 (4 GB), 12 GB of memory. It has not been tried on Windows 10 yet.",
    report: "Tell us how it works for you",
    contentsTitle: "What gets installed",
    contents: [
      "AMINA IA and its local engine, for your Windows account only.",
      "Large programs (Blender, PyTorch, ComfyUI…) and models are not included. You install them from the application, after seeing their size and license.",
      "Your creations stay in the “AMINA IA” folder of your personal folder. Uninstalling does not touch it.",
    ],
    next: "Next: read the guide",
  },
  footer: { license: "Code under the Apache-2.0 license. Blender scripts under GPL-3.0.", privacy: "This site uses no cookies and no analytics." },
};

export const SITE: Record<Locale, SiteTexts> = { fr, en };
