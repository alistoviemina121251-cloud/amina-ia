import { SUBTITLE_LAYOUT } from "@/features/montage/timeline";
import type { ClipFit, Subtitles, Transition } from "@/lib/types";

/** Dessin d'une image du montage. Mêmes formules que `video_editor/amina_montage.py`, qui écrit la vidéo finale. */

type Context = CanvasRenderingContext2D;
export type Picture = { source: HTMLVideoElement; fit: ClipFit; focus: number };

const BACKDROP_DARKNESS = 0.34;
/** Arial occupe 89,5 % de la taille de ligne utilisée par libass ; 81 % au-dessus de la ligne de base. */
const FONT_EM = 2048 / 2288;
const FONT_ASCENT = 1854 / 2288;

const scratch = new Map<string, Context>();

/** Feuille de travail réutilisée d'une image à l'autre. */
function sheet(name: string, width: number, height: number): Context {
  let context = scratch.get(name);
  if (!context) {
    context = document.createElement("canvas").getContext("2d")!;
    scratch.set(name, context);
  }
  if (context.canvas.width !== width || context.canvas.height !== height) {
    context.canvas.width = width;
    context.canvas.height = height;
  }
  return context;
}

function drawFitted(context: Context, source: CanvasImageSource, width: number, height: number, outWidth: number, outHeight: number, cover: boolean, focus: number) {
  const ratios = [outWidth / width, outHeight / height];
  const scale = cover ? Math.max(...ratios) : Math.min(...ratios);
  const [innerWidth, innerHeight] = [width * scale, height * scale];
  const share = cover ? focus : 0.5;
  context.drawImage(source, (outWidth - innerWidth) * share, (outHeight - innerHeight) * share, innerWidth, innerHeight);
}

export function drawPicture(context: Context, picture: Picture, width: number, height: number) {
  const { source, fit, focus } = picture;
  const [sourceWidth, sourceHeight] = [source.videoWidth, source.videoHeight];
  context.fillStyle = "#000";
  context.fillRect(0, 0, width, height);
  if (!sourceWidth || source.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) return;
  if (fit === "blur") {
    const [smallWidth, smallHeight] = [Math.round(width / 8), Math.round(height / 8)];
    const radius = smallHeight / 30;
    // Feuille plus large que le cadre, remplie jusqu'au bord : le flou ne mélange pas les bords avec du vide.
    const margin = Math.ceil(radius * 3);
    const wide = sheet("fond large", smallWidth + 2 * margin, smallHeight + 2 * margin);
    drawFitted(wide, source, sourceWidth, sourceHeight, wide.canvas.width, wide.canvas.height, true, 0.5);
    wide.save();
    wide.translate(margin, margin);
    drawFitted(wide, source, sourceWidth, sourceHeight, smallWidth, smallHeight, true, 0.5);
    wide.restore();
    const back = sheet("fond", smallWidth, smallHeight);
    back.filter = `blur(${radius.toFixed(2)}px)`;
    back.drawImage(wide.canvas, -margin, -margin);
    back.filter = "none";
    context.drawImage(back.canvas, 0, 0, width, height);
    context.fillStyle = `rgba(0, 0, 0, ${BACKDROP_DARKNESS})`;
    context.fillRect(0, 0, width, height);
  }
  drawFitted(context, source, sourceWidth, sourceHeight, width, height, fit === "cover", focus);
}

const smooth = (value: number) => value * value * (3 - 2 * value);

/** `progress` va de 0 (première image seule) à 1 (seconde image seule). */
export function drawTransition(context: Context, kind: Transition, first: Picture, second: Picture, progress: number, width: number, height: number) {
  if (kind === "black" || kind === "white") {
    const before = progress < 0.5;
    drawPicture(context, before ? first : second, width, height);
    context.globalAlpha = before ? 2 * progress : 2 - 2 * progress;
    context.fillStyle = kind === "black" ? "#000" : "#fff";
    context.fillRect(0, 0, width, height);
    context.globalAlpha = 1;
    return;
  }
  drawPicture(context, first, width, height);
  const above = sheet("suivant", width, height);
  above.globalCompositeOperation = "source-over";
  drawPicture(above, second, width, height);
  const eased = smooth(progress);
  if (kind === "slide") {
    const shift = Math.round(eased * width);
    const below = sheet("precedent", width, height);
    below.drawImage(context.canvas, 0, 0);
    context.drawImage(below.canvas, -shift, 0);
    context.drawImage(above.canvas, width - shift, 0);
    return;
  }
  if (kind === "fade") {
    context.globalAlpha = progress;
    context.drawImage(above.canvas, 0, 0);
    context.globalAlpha = 1;
    return;
  }
  // Volet et cercle : la nouvelle image n'est gardée que dans la zone découverte, avec un bord adouci.
  const soft = kind === "wipe" ? 0.04 : 0.02;
  const edge = eased * (1 + soft);
  const corner = Math.hypot(width / 2, height / 2);
  const mask =
    kind === "wipe"
      ? above.createLinearGradient((edge - soft) * width, 0, edge * width, 0)
      : above.createRadialGradient(width / 2, height / 2, Math.max(0, edge - soft) * corner, width / 2, height / 2, edge * corner);
  mask.addColorStop(0, "#000");
  mask.addColorStop(1, "rgba(0, 0, 0, 0)");
  above.globalCompositeOperation = "destination-in";
  above.fillStyle = mask;
  above.fillRect(0, 0, width, height);
  context.drawImage(above.canvas, 0, 0);
}

/** Coupe le texte comme libass : lignes pleines, puis un mot descend tant que les lignes deviennent plus égales. */
export function wrapText(text: string, maxWidth: number, measure: (text: string) => number): string[] {
  return text
    .split("\n")
    .filter((line) => line.trim())
    .flatMap((paragraph) => {
      const lines: string[][] = [[]];
      for (const word of paragraph.trim().split(/ +/)) {
        const current = lines[lines.length - 1];
        if (current.length && measure([...current, word].join(" ")) > maxWidth) lines.push([word]);
        else current.push(word);
      }
      const width = (words: string[]) => measure(words.join(" "));
      for (let changed = true; changed; ) {
        changed = false;
        for (let index = 0; index + 1 < lines.length; index++) {
          const [above, below] = [lines[index], lines[index + 1]];
          if (above.length < 2) continue;
          const moved = [above.slice(0, -1), [above[above.length - 1], ...below]];
          if (Math.abs(width(moved[0]) - width(moved[1])) < Math.abs(width(above) - width(below))) {
            [lines[index], lines[index + 1]] = moved;
            changed = true;
          }
        }
      }
      return lines.map((words) => words.join(" "));
    });
}

/** `scale` : taille de l'aperçu par rapport à la vidéo finale (`width`×`height`, en pixels de la vidéo finale). */
export function drawSubtitle(context: Context, text: string, style: Subtitles, width: number, height: number, scale: number) {
  const layout = SUBTITLE_LAYOUT;
  const size = Math.round(layout.sizes[style.size] * Math.min(width, height));
  const side = Math.round(layout.sideMargin * width);
  const padding = style.style === "box" ? layout.boxPadding * size : 0;
  const edge = Math.round((height > width ? layout.edgeMarginVertical : layout.edgeMargin) * height) + Math.round(padding);
  context.save();
  context.scale(scale, scale);
  context.font = `bold ${size * FONT_EM}px Arial, "Liberation Sans", sans-serif`;
  context.textAlign = "center";
  context.textBaseline = "alphabetic";
  const lines = wrapText(text, width - 2 * side, (part) => context.measureText(part).width);
  const block = lines.length * size;
  const top = style.position === "top" ? edge : style.position === "middle" ? (height - block) / 2 : height - edge - block;
  if (style.style === "box") {
    const widest = Math.max(...lines.map((line) => context.measureText(line).width));
    context.fillStyle = `rgba(0, 0, 0, ${layout.boxOpacity})`;
    context.fillRect((width - widest) / 2 - padding, top - padding, widest + 2 * padding, block + 2 * padding);
  }
  lines.forEach((line, index) => {
    const baseline = top + (index + FONT_ASCENT) * size;
    if (style.style !== "box") {
      context.strokeStyle = "#000";
      context.lineJoin = "round";
      context.lineWidth = 2 * layout.outline * size;
      context.strokeText(line, width / 2, baseline);
    }
    context.fillStyle = style.style === "yellow" ? "#ffe100" : "#fff";
    context.fillText(line, width / 2, baseline);
  });
  context.restore();
}
