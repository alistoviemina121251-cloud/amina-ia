"""L'aperçu (TypeScript) et l'export (Python) doivent placer les clips exactement de la même façon."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
from datetime import datetime, timezone

import pytest

from app.core.config import PROJECT_ROOT
from app.montage import subtitles, timeline
from app.schemas.generation import Video
from app.schemas.montage import MontageClip, MontageSpec, SubtitleCue

TIMELINE_TS = PROJECT_ROOT / "frontend" / "features" / "montage" / "timeline.ts"
NODE = shutil.which("node")

SCRIPT = """
const { place, visibleCues, SUBTITLE_LAYOUT } = await import(process.argv[1]);
let text = "";
for await (const chunk of process.stdin) text += chunk;
const { cases, videos } = JSON.parse(text);
const known = new Map(videos.map((video) => [video.id, video]));
const placed = cases.map(({ spec, size }) => ({
  clips: place(spec.clips, known, spec.fps, ...size).map(({ first, frames, shared, fit, sourceStart }) => [first, frames, shared, fit, sourceStart]),
  cues: visibleCues(spec.subtitles.cues).map(({ start_s, end_s, text }) => [start_s, end_s, text]),
}));
console.log(JSON.stringify({ placed, layout: SUBTITLE_LAYOUT }));
"""


def _video(video_id: str, width: int, height: int, fps: int, frames: int) -> Video:
    now = datetime.now(timezone.utc)
    return Video(id=video_id, model_id="m", model_name="m", width=width, height=height, fps=fps, frames=frames, steps=0, size_bytes=1, generation_s=1, created_at=now)


def _random_spec(dice: random.Random, videos: list[Video]) -> MontageSpec:
    clips = []
    for _ in range(dice.randint(1, 7)):
        video = dice.choice(videos)
        total = video.frames / video.fps
        start = round(dice.uniform(0, total * 1.1), 2)
        end = dice.choice([None, round(start + dice.uniform(0.01, total), 2)])
        clips.append(
            MontageClip(
                video_id=dice.choice([video.id] * 9 + ["perdue"]),
                start_s=start,
                end_s=end,
                fit=dice.choice(["blur", "cover", "contain"]),
                transition=dice.choice(["cut", "fade", "wipe", "black"]),
                transition_s=round(dice.uniform(0.2, 2), 1),
            )
        )
    cues = []
    for number in range(dice.randint(0, 5)):
        start = round(dice.uniform(0, 9), 2)
        cues.append(SubtitleCue(start_s=start, end_s=round(start + dice.uniform(0.05, 4), 2), text=dice.choice([f" texte {number} ", "  "])))
    spec = MontageSpec(clips=clips, fps=dice.choice([24, 30]), aspect_ratio=dice.choice(["16:9", "9:16", "1:1"]), resolution=dice.choice(["480p", "720p", "1080p"]))
    return spec.model_copy(update={"subtitles": spec.subtitles.model_copy(update={"cues": cues})})


@pytest.mark.skipif(NODE is None, reason="Node.js n'est pas installé")
def test_preview_and_export_agree() -> None:
    dice = random.Random(2046)
    videos = [_video("wan", 832, 480, 16, 33), _video("scene", 1280, 720, 24, 96), _video("vertical", 480, 854, 24, 61), _video("courte", 1080, 1080, 30, 7)]
    known = {video.id: video for video in videos}
    specs = [_random_spec(dice, videos) for _ in range(300)]
    plans = [timeline.plan(spec, known, {}, media_ready=True) for spec in specs]
    cases = [{"spec": spec.model_dump(), "size": [plan.width, plan.height]} for spec, plan in zip(specs, plans)]
    done = subprocess.run(
        [str(NODE), "--input-type=module", "--eval", SCRIPT, TIMELINE_TS.as_uri()],
        input=json.dumps({"cases": cases, "videos": [video.model_dump(mode="json") for video in videos]}),
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    if "ERR_UNKNOWN_FILE_EXTENSION" in done.stderr:
        pytest.skip("cette version de Node.js ne lit pas le TypeScript")
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    for spec, plan, shown in zip(specs, plans, result["placed"], strict=True):
        found = [(clip, known[clip.video_id]) for clip in spec.clips if clip.video_id in known]
        expected = [
            [where.first_frame, where.frames, where.transition_frames, timeline.effective_fit(clip, video, plan.width, plan.height), timeline.extract(clip, video)[0]]
            for (clip, video), where in zip(found, plan.clips, strict=True)
        ]
        assert shown["clips"] == expected
        assert shown["cues"] == [[cue.start_s, cue.end_s, cue.text] for cue in subtitles.visible(spec.subtitles.cues)]
    assert result["layout"] == {
        "sizes": subtitles.SIZES,
        "sideMargin": subtitles.SIDE_MARGIN,
        "edgeMargin": subtitles.EDGE_MARGIN,
        "edgeMarginVertical": subtitles.EDGE_MARGIN_VERTICAL,
        "outline": subtitles.OUTLINE,
        "boxPadding": subtitles.BOX_PADDING,
        "boxOpacity": subtitles.BOX_OPACITY,
    }
