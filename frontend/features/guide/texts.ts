import type { Locale } from "@/lib/i18n";

type Section = {
  id: string;
  title: string;
  text?: string[];
  /** Étapes à suivre dans l'ordre. */
  steps?: string[];
  /** Questions fréquentes : problème, puis quoi faire. */
  answers?: [question: string, answer: string][];
};

type Guide = { title: string; subtitle: string; contents: string; sections: Section[] };

const fr: Guide = {
  title: "Guide d'utilisation",
  subtitle: "L'essentiel pour installer AMINA IA et créer votre première vidéo.",
  contents: "Sommaire",
  sections: [
    {
      id: "installer",
      title: "1. Installer AMINA IA",
      text: [
        "Il faut un ordinateur sous Windows 11 ou Windows 10 à jour, en 64 bits. AMINA s'installe pour votre compte seulement : aucun mot de passe d'administrateur n'est demandé.",
        "AMINA n'a pas encore de signature numérique payante. Windows affiche donc un avertissement pour un « éditeur inconnu ». Vérifiez que le fichier vient bien du site d'AMINA, puis suivez les étapes.",
      ],
      steps: [
        "Téléchargez l'installateur. Si le navigateur hésite, choisissez « Conserver ».",
        "Ouvrez le fichier. Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur « Informations complémentaires », puis sur « Exécuter quand même ».",
        "Suivez l'installateur, puis ouvrez AMINA IA depuis le menu Démarrer.",
      ],
    },
    {
      id: "programmes",
      title: "2. Choisir les programmes",
      text: [
        "AMINA reste légère : les gros programmes s'installent ensuite, seulement si vous en avez besoin. Ouvrez Paramètres → Programmes d'AMINA. La taille et la licence sont affichées avant chaque installation.",
      ],
      answers: [
        ["Montage et son (41 Mo)", "Exporter les montages, ajouter du son à une vidéo. Fonctionne sans carte graphique particulière."],
        ["Voix (8 Mo)", "Lire un texte à voix haute. Fonctionne sans carte graphique particulière."],
        ["Studio 3D (environ 390 Mo)", "Blender calcule les images et les vidéos de vos scènes 3D. Une carte graphique accélère le calcul."],
        ["Moteur vidéo (environ 2,1 Go)", "Vidéos et bruitages créés par IA. Demande une carte NVIDIA GTX 16xx, RTX 20xx ou plus récente, avec un pilote à jour."],
      ],
    },
    {
      id: "premiere-video",
      title: "3. Créer une première vidéo avec l'IA",
      steps: [
        "Ouvrez le tableau de bord : il indique si votre ordinateur peut générer des vidéos, et avec quel modèle.",
        "Installez le moteur vidéo, puis téléchargez le modèle conseillé dans Modèles IA. Wan 2.1 1.3B occupe 8,2 Go.",
        "Ouvrez Text to Video, Realistic Studio ou 3D Animation Studio, et décrivez la scène : le sujet, l'action, le lieu, la lumière.",
        "Pour un premier essai, choisissez une durée courte. Cliquez sur « Générer », puis laissez l'ordinateur travailler.",
      ],
      text: [
        "Le calcul est long sur une petite carte. Exemple mesuré sur une RTX 2050 de 4 Go : environ 13 minutes pour 3 secondes de vidéo en 832 × 480. Fermez les logiciels lourds pendant ce temps.",
      ],
    },
    {
      id: "studio-3d",
      title: "4. Utiliser le studio 3D",
      steps: [
        "Dans Character Studio, créez un personnage ou copiez un modèle de départ, puis enregistrez-le.",
        "Dans Scene Generator, choisissez un décor, ajoutez vos personnages et vos objets, puis réglez la caméra et la lumière.",
        "Calculez une image pour vérifier, puis la vidéo.",
      ],
      text: [
        "Ces scènes sont de vrais objets 3D : vous pouvez tout modifier, et les exporter pour Blender (.blend) ou d'autres logiciels (.glb). Le 3D Animation Studio est différent : l'IA y invente une vidéo d'apparence 3D, sans objets à modifier.",
      ],
    },
    {
      id: "son-montage",
      title: "5. Ajouter du son et monter",
      steps: [
        "Dans Modèles IA, téléchargez une voix (français : 0,8 Go, anglais : 0,3 Go).",
        "Dans Voice Studio, écrivez un texte et choisissez une voix. Avec le moteur vidéo, vous pouvez aussi créer des bruitages.",
        "L'onglet « Sonoriser une vidéo » ajoute vos sons à une vidéo, sans modifier l'originale.",
        "Dans Video Editor, assemblez vos vidéos, ajoutez transitions, sons et sous-titres, puis exportez un fichier MP4.",
      ],
    },
    {
      id: "fichiers",
      title: "6. Retrouver ses fichiers, mettre à jour, désinstaller",
      text: [
        "Tout est rangé dans le dossier « AMINA IA » de votre dossier personnel (C:\\Utilisateurs\\votre nom). Vos vidéos sont dans data\\outputs, vos sons dans data\\outputs\\audio. Les modèles peuvent aller sur un autre disque : Paramètres → Dossier des modèles IA.",
        "Mettre à jour : téléchargez le nouvel installateur et lancez-le. Il remplace le programme et garde vos projets, vos vidéos, vos modèles et les programmes installés. AMINA ne cherche pas les mises à jour toute seule.",
        "Désinstaller : Paramètres de Windows → Applications. Le dossier « AMINA IA » est gardé, avec vos créations et les programmes téléchargés. Supprimez-le vous-même pour libérer toute la place.",
      ],
    },
    {
      id: "vie-privee",
      title: "7. Vie privée",
      text: [
        "Vos textes, vos vidéos et vos voix restent sur votre ordinateur. Il n'y a ni compte, ni publicité, ni mesure d'audience.",
        "AMINA se connecte à Internet seulement quand vous cliquez sur « Installer » ou « Télécharger » : download.blender.org, download.pytorch.org, pypi.org, github.com et huggingface.co. Ensuite, elle fonctionne sans connexion.",
      ],
    },
    {
      id: "problemes",
      title: "8. En cas de problème",
      answers: [
        ["Windows refuse d'ouvrir l'installateur, sans bouton « Exécuter quand même »", "Le « Contrôle intelligent des applications » de Windows 11 bloque les programmes sans signature. Il n'y a pas d'exception possible pour un seul programme. Nous ne conseillons pas de désactiver cette protection : attendez une version signée."],
        ["Le moteur local ne répond pas", "Fermez AMINA, puis ouvrez-la de nouveau. Si rien ne change, redémarrez l'ordinateur. Un antivirus peut aussi bloquer le programme : regardez ses alertes."],
        ["Ma carte graphique n'est pas reconnue", "Installez le dernier pilote depuis le site de NVIDIA, puis redémarrez. Les cartes AMD et Intel ne sont pas prises en charge pour la vidéo par IA."],
        ["La génération s'arrête par manque de mémoire", "Fermez le navigateur et les logiciels lourds, puis réduisez la durée ou la résolution."],
        ["Un téléchargement s'est interrompu", "Cliquez sur « Reprendre » : la partie déjà reçue est gardée."],
        ["Je n'ai plus de place", "Supprimez un modèle dans Modèles IA ou un programme dans Paramètres, ou placez les modèles sur un autre disque."],
      ],
    },
  ],
};

const en: Guide = {
  title: "User guide",
  subtitle: "The essentials to install AMINA IA and create your first video.",
  contents: "Contents",
  sections: [
    {
      id: "installer",
      title: "1. Install AMINA IA",
      text: [
        "You need a computer with Windows 11 or an up-to-date Windows 10, 64-bit. AMINA is installed for your account only: no administrator password is required.",
        "AMINA does not have a paid digital signature yet. Windows therefore shows an “unknown publisher” warning. Check that the file really comes from the AMINA site, then follow these steps.",
      ],
      steps: [
        "Download the installer. If the browser hesitates, choose “Keep”.",
        "Open the file. If Windows shows “Windows protected your PC”, click “More info”, then “Run anyway”.",
        "Follow the installer, then open AMINA IA from the Start menu.",
      ],
    },
    {
      id: "programmes",
      title: "2. Choose the programs",
      text: [
        "AMINA stays light: large programs are installed afterwards, only if you need them. Open Settings → AMINA programs. The size and license are shown before each installation.",
      ],
      answers: [
        ["Editing and sound (41 MB)", "Export your edits, add sound to a video. No special graphics card needed."],
        ["Voices (8 MB)", "Read a text aloud. No special graphics card needed."],
        ["3D studio (about 390 MB)", "Blender renders the images and videos of your 3D scenes. A graphics card makes it faster."],
        ["Video engine (about 2.1 GB)", "Videos and sound effects created by AI. Requires an NVIDIA GTX 16xx, RTX 20xx or newer card, with an up-to-date driver."],
      ],
    },
    {
      id: "premiere-video",
      title: "3. Create a first AI video",
      steps: [
        "Open the dashboard: it tells you whether your computer can generate videos, and with which model.",
        "Install the video engine, then download the recommended model in AI models. Wan 2.1 1.3B takes 8.2 GB.",
        "Open Text to Video, Realistic Studio or 3D Animation Studio, and describe the scene: subject, action, place, light.",
        "For a first try, choose a short duration. Click “Generate”, then let the computer work.",
      ],
      text: [
        "The computation is long on a small card. Example measured on a 4 GB RTX 2050: about 13 minutes for 3 seconds of video at 832 × 480. Close heavy software in the meantime.",
      ],
    },
    {
      id: "studio-3d",
      title: "4. Use the 3D studio",
      steps: [
        "In Character Studio, create a character or copy a starter model, then save it.",
        "In Scene Generator, choose a setting, add your characters and props, then adjust the camera and light.",
        "Render one image to check, then the video.",
      ],
      text: [
        "These scenes are real 3D objects: you can edit everything, and export them for Blender (.blend) or other software (.glb). The 3D Animation Studio is different: there, AI invents a video with a 3D look, with no objects to edit.",
      ],
    },
    {
      id: "son-montage",
      title: "5. Add sound and edit",
      steps: [
        "In AI models, download a voice (French: 0.8 GB, English: 0.3 GB).",
        "In Voice Studio, write a text and choose a voice. With the video engine, you can also create sound effects.",
        "The “Add sound to a video” tab adds your sounds to a video without changing the original.",
        "In Video Editor, assemble your videos, add transitions, sounds and subtitles, then export an MP4 file.",
      ],
    },
    {
      id: "fichiers",
      title: "6. Find your files, update, uninstall",
      text: [
        "Everything is stored in the “AMINA IA” folder of your personal folder (C:\\Users\\your name). Your videos are in data\\outputs, your sounds in data\\outputs\\audio. Models can go on another disk: Settings → AI models folder.",
        "Updating: download the new installer and run it. It replaces the program and keeps your projects, videos, models and installed programs. AMINA does not look for updates on its own.",
        "Uninstalling: Windows Settings → Apps. The “AMINA IA” folder is kept, with your creations and the downloaded programs. Delete it yourself to free all the space.",
      ],
    },
    {
      id: "vie-privee",
      title: "7. Privacy",
      text: [
        "Your texts, videos and voices stay on your computer. There is no account, no advertising and no analytics.",
        "AMINA connects to the Internet only when you click “Install” or “Download”: download.blender.org, download.pytorch.org, pypi.org, github.com and huggingface.co. After that, it works offline.",
      ],
    },
    {
      id: "problemes",
      title: "8. Troubleshooting",
      answers: [
        ["Windows refuses to open the installer, with no “Run anyway” button", "“Smart App Control” in Windows 11 blocks unsigned programs. No exception can be made for a single program. We do not recommend turning this protection off: wait for a signed version."],
        ["The local engine does not answer", "Close AMINA, then open it again. If nothing changes, restart the computer. An antivirus may also block the program: check its alerts."],
        ["My graphics card is not recognized", "Install the latest driver from the NVIDIA website, then restart. AMD and Intel cards are not supported for AI video."],
        ["Generation stops because of a lack of memory", "Close the browser and heavy software, then reduce the duration or resolution."],
        ["A download was interrupted", "Click “Resume”: the part already received is kept."],
        ["I have no space left", "Delete a model in AI models or a program in Settings, or move the models to another disk."],
      ],
    },
  ],
};

export const GUIDE: Record<Locale, Guide> = { fr, en };
