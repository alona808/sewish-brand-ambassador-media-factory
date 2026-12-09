"""
    SEWish mascot images as a batch pipeline: one GPU, N prompt records.

Every step is a plain function, so the notebook (nb-initial-image-prompts-endpoint.ipynb) can run it for one kid.
run() works step by step, not kid by kid: it loads one model, makes that step's file for every
kid, saves it to <out>/cards/<id>/, frees the GPU and moves on. Steps hand over through these
files only, and each file is written once, so <out> can be a mounted bucket.

In a Job, /data is your bucket: the kids' profiles come from it and the cards go to it.

The clip step runs Wan2.2 image-to-video, the largest model here: the full pipeline needs an H100.
The pipeline is deterministic: nothing judges or retries. Resuming after a preempted GPU is

"""

from __future__ import annotations

import json
import gc
import shutil
import statistics
import subprocess
import tempfile
import time
import wave
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

import typer
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pydantic import BaseModel, Field, computed_field
from rich.console import Console

from ..generation.common import load_pipeline
from ..generation.models import KOKORO, SANA, WAN_I2V

if TYPE_CHECKING:
    from diffusers import SanaPipeline, WanImageToVideoPipeline
    from kokoro import KPipeline

ASSETS = Path(__file__).resolve().parent.parent / "assets"  # data and media of this module
PROMPTS_JSON = Path(__file__).resolve().parents[3] / "data" / "prompts_batch_of_10.json"
PROMPTS = Path(__file__).resolve().parents[3] / "prompts"


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8").strip()


CHARACTER_ANCHOR = _prompt("character_anchor.md")
NEGATIVE_PROMPT = _prompt("negative_prompt.md")
SCENE_TEMPLATE = _prompt("scene_action.md")
VIDEO_TEMPLATE = _prompt("video_motion.md")

FONTS = ASSETS / "fonts"
DEFAULT_TRACK = ASSETS / "4_jingle.mp3"

CARD_SIZE = (1024, 1224)
# Where the illustration sits on the card: x, y, width, height. The clip's 832x480 shape,
# so the mix step can play the clip in the same place without cropping it.
SLOT = (40, 40, 944, 544)
MUSIC_VOLUME = 0.2  # the music sits under the voice
MOTION = (
    "Gentle flat-vector motion: a slow camera drift across the sewing scene. "
    "No text, no watermarks."
)

# Job logs aren't a terminal: soft_wrap keeps each log line on one line.
console = Console(soft_wrap=True, markup=False)


def log(message: str) -> None:
    """Print one timestamped line; in a Job it shows up in `nebius ai job logs`."""
    console.print(f"{time.strftime('%H:%M:%S')} {message}")


# --- records ------------------------------------------------------------------------------------


class Step(StrEnum):
    """The pipeline's steps, in the order run() does them."""

    TEXT = "text"
    ILLUSTRATION = "illustration"
    CARD = "card"
    CLIP = "clip"
    GREETING = "greeting"
    MIX = "mix"


Mood = Literal["warm", "playful", "dreamy", "adventurous", "cozy", "magical", "joyful", "calm"]


class KidProfile(BaseModel):
    """One record of prompts_batch_of_10.json."""

    record_id: str
    image_name: str
    prompt: str = Field(min_length=1)
    negative_prompt: str = Field(min_length=1)
    scene_description: str = Field(min_length=1)
    mascot_action: str = Field(min_length=1)


class CardText(BaseModel):
    """Everything the later steps need for one kid; saved as cards/<id>/card.json."""

    record_id: str
    image_name: str  
    prompt: str = Field(min_length=1)
    negative_prompt: str = ""
    scene_description: str
    mascot_action: str
    image_prompt: str


class StepMetrics(BaseModel):
    """Timings for one pipeline step across the batch."""

    load_s: float | None = None
    latency_s: dict[str, float] = Field(default_factory=dict)

    @computed_field
    @property
    def median_s(self) -> float | None:
        return round(statistics.median(self.latency_s.values()), 3) if self.latency_s else None

    @computed_field
    @property
    def total_s(self) -> float:
        return round((self.load_s or 0.0) + sum(self.latency_s.values()), 3)


class Billing(StrEnum):
    """How the Job is billed. The worker cannot see this; the Job command passes it."""

    REGULAR = "regular"
    PREEMPTIBLE = "preemptible"


class RunMetrics(BaseModel):
    """Whole-run timings written to <out>/metrics_batch.json.

    gpu is the CUDA device name. region, platform, preset and billing are the Job's
    choices, passed in on the command line: a Job does not return them to the container,
    and it does not return the hourly price.
    """

    n: int
    kids_csv: str
    gpu: str | None = None
    region: str | None = None
    platform: str | None = None
    preset: str | None = None
    billing: Billing | None = None
    started_at: str
    finished_at: str
    runtime_s: float
    steps: dict[Step, StepMetrics]

# Added ImageModel enum for different image generation models
class ImageModel(StrEnum):
    SANA = "sana"
    FLUX = "flux"
    QWEN = "qwen"
    ERNIE = "ernie"
    ZIMAGE = "zimage"

def load_kids(n: int, path: Path = PROMPTS_JSON) -> list[KidProfile]:
    """The first n records from the prompts JSON."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [
        KidProfile(
            record_id=row["record_id"],
            image_name=row.get("image_name", row["record_id"]),
            prompt=row["prompt"],
            negative_prompt=row["negative_prompt"],
            scene_description=row["scene_description"],
            mascot_action=row["mascot_action"],
        )
        for row in rows[:n]
    ]



def read_card(folder: Path) -> CardText:
    """The card text that step 1 saved in a kid's folder."""
    return CardText.model_validate_json((folder / "card.json").read_text())


# --- 1. text: gifts, wish, mood and the spoken greeting -----------------------------------------
def write_text(kid: KidProfile) -> CardText:
    image_prompt = SCENE_TEMPLATE.format(
        scene_description=kid.scene_description.strip(),
        mascot_action=kid.mascot_action.strip(),
        character_anchor=CHARACTER_ANCHOR,
    )
    return CardText(
        record_id=kid.record_id,
        image_name=kid.image_name,
        prompt=CHARACTER_ANCHOR,
        negative_prompt=NEGATIVE_PROMPT,
        scene_description=kid.scene_description,
        mascot_action=kid.mascot_action,
        image_prompt=image_prompt,
    )

# --- 2. illustration: Sana ----------------------------------------------------------------------


def load_image_model(model: ImageModel = ImageModel.SANA):
    import torch

    if model == ImageModel.SANA:
        return load_pipeline(SANA)

    if model == ImageModel.FLUX:
        from diffusers import Flux2KleinPipeline

        return Flux2KleinPipeline.from_pretrained(
            "black-forest-labs/FLUX.2-klein-4B",
            torch_dtype=torch.bfloat16,
        ).to("cuda")

    if model == ImageModel.QWEN:
        from diffusers import QwenImagePipeline

        pipe = QwenImagePipeline.from_pretrained(
            "Qwen/Qwen-Image-2512",
            torch_dtype=torch.bfloat16,
        )
        pipe.enable_model_cpu_offload()
        return pipe
    if model == ImageModel.ERNIE:
        from diffusers import ErnieImagePipeline

        return ErnieImagePipeline.from_pretrained(
            "baidu/ERNIE-Image",
            torch_dtype=torch.bfloat16,
        ).to("cuda")

    if model == ImageModel.ZIMAGE:
        from diffusers import ZImagePipeline

        return ZImagePipeline.from_pretrained(
            "Tongyi-MAI/Z-Image",
            torch_dtype=torch.bfloat16,
            low_cpu_mem_usage=False,
        ).to("cuda")

    raise ValueError(f"Unsupported model: {model}")


def draw_illustration(
    pipe,
    prompt: str,
    negative_prompt: str = "",
    model: ImageModel = ImageModel.SANA,
) -> Image.Image:

    import torch

    generator = torch.Generator(
        device="cuda"
    ).manual_seed(SANA.seed)

    if model == ImageModel.SANA:
        params = SANA.params | {
            "negative_prompt": negative_prompt
        }

    elif model == ImageModel.FLUX:
        params = {
            "width": SANA.width,
            "height": SANA.height,
            "num_inference_steps": 4,
            "guidance_scale": 1.0,
        }

    elif model == ImageModel.QWEN:
        params = {
            "width": SANA.width,
            "height": SANA.height,
            "num_inference_steps": 50,
            "true_cfg_scale": 4.0,
            "negative_prompt": negative_prompt,
        }
    
    elif model == ImageModel.ERNIE:
        params = {
            "width": SANA.width,
            "height": SANA.height,
            "num_inference_steps": 50,
            "guidance_scale": 4.0,
            "use_pe": False,
        }

    elif model == ImageModel.ZIMAGE:
        params = {
            "width": SANA.width,
            "height": SANA.height,
            "num_inference_steps": 50,
            "guidance_scale": 4.0,
            "cfg_normalization": False,
            "negative_prompt": negative_prompt,
        }


    else:
        raise ValueError(f"Unsupported model: {model}")

    return pipe(
        prompt=prompt,
        generator=generator,
        **params,
    ).images[0]



# --- 3. card: Pillow, no GPU --------------------------------------------------------------------


def render_card(illustration: Image.Image, card: CardText) -> Image.Image:
    """A 1024x1224 card: the illustration on top, then the kid's name and the wish."""
    x, y, width, height = SLOT
    image = Image.new("RGB", CARD_SIZE, "#fffaf2")
    image.paste(ImageOps.fit(illustration.convert("RGB"), (width, height)), (x, y))
    draw = ImageDraw.Draw(image)
    title = ImageFont.truetype(str(FONTS / "Inter-Bold.ttf"), 64)
    body = ImageFont.truetype(str(FONTS / "Inter-Regular.ttf"), 38)
    headline = f"Merry Christmas, {card.kid.name}!"
    draw.text((512, 674), headline, font=title, fill="#b30000", anchor="mm")

    lines, line = [], ""  # wrap the wish to 880 px
    for word in card.wish.split():
        if draw.textlength(f"{line} {word}", font=body) > 880:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    lines.append(line)
    draw.multiline_text(
        (512, 764), "\n".join(lines), font=body, fill="#2c3e50",
        anchor="ma", align="center", spacing=14,
    )
    return image


@contextmanager
def staged(out: Path) -> Iterator[Path]:
    """Write to local disk first, then copy once to `out` (bucket mounts reject random-write seeks)."""
    with tempfile.NamedTemporaryFile(suffix=out.suffix) as tmp:
        path = Path(tmp.name)
        yield path
        shutil.copyfile(path, out)


# --- 4. clip: Wan2.2 image-to-video -------------------------------------------------------------


def load_video_model() -> WanImageToVideoPipeline:
    """Wan2.2 image-to-video (models.WAN_I2V) on the GPU. The first call downloads the weights."""
    import torch  # GPU-only packages: imported where they're needed
    from diffusers import WanImageToVideoPipeline

    pipe = WanImageToVideoPipeline.from_pretrained(WAN_I2V.model, torch_dtype=torch.bfloat16)
    return pipe.to("cuda")


def animate(pipe: WanImageToVideoPipeline, illustration: Path, out: Path) -> None:
    """Animate the illustration and save a silent MP4."""
    import torch  # GPU-only packages: imported where they're needed
    from diffusers.utils import export_to_video

    with Image.open(illustration) as still:
        first_frame = ImageOps.fit(still.convert("RGB"), WAN_I2V.size)
    generator = torch.Generator(device="cuda").manual_seed(WAN_I2V.seed)
    frames = pipe(image=first_frame, prompt=MOTION, **WAN_I2V.params, generator=generator).frames[0]
    with staged(out) as tmp:
        export_to_video(frames, str(tmp), fps=WAN_I2V.fps)  # fps must be explicit: the default is 10


# --- 5. greeting: Kokoro text-to-speech ---------------------------------------------------------


def load_voice() -> KPipeline:
    """Kokoro text-to-speech for American English (models.KOKORO)."""
    from kokoro import KPipeline  # installed in the worker image and the DevLab, not on a laptop

    return KPipeline(lang_code=KOKORO.lang_code, repo_id=KOKORO.model)


def speak(voice: KPipeline, text: str, out: Path) -> float:
    """Say the text, save a 16-bit mono WAV, return its length in seconds."""
    import numpy as np  # comes with the GPU stack

    audio = np.concatenate([np.asarray(chunk) for _, _, chunk in voice(text, voice=KOKORO.voice)])
    with staged(out) as tmp, wave.open(str(tmp), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(KOKORO.sample_rate)
        f.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
    return len(audio) / KOKORO.sample_rate


# --- 6. mix: ffmpeg, no GPU ---------------------------------------------------------------------


def pick_music(mood: str) -> Path:
    """assets/<mood>.mp3 if you add one; otherwise the bundled jingle."""
    track = ASSETS / f"{mood}.mp3"
    return track if track.is_file() else DEFAULT_TRACK


def card_seconds(greeting: Path) -> float:
    """How long the card plays: the clip's length, or the greeting plus half a second if longer."""
    with wave.open(str(greeting)) as f:
        greeting_s = f.getnframes() / f.getframerate()
    return max(WAN_I2V.duration_s, greeting_s + 0.5)


def mix(card: Path, clip: Path, greeting: Path, music: Path, out: Path, seconds: float) -> None:
    """The card with the clip playing in its illustration slot, the spoken greeting and quiet
    background music -> one MP4 that lasts `seconds`.

    The clip and the music loop, so the card can last longer than the clip.
    """
    import imageio_ffmpeg  # its own ffmpeg binary, the one export_to_video uses

    x, y, width, height = SLOT
    graph = (
        f"[1:v]scale={width}:{height}[c];[0:v][c]overlay={x}:{y}[v];"
        f"[3:a]volume={MUSIC_VOLUME}[m];[2:a][m]amix=inputs=2:duration=longest:normalize=0[a]"
    )
    with staged(out) as tmp:
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-loop", "1", "-framerate", str(WAN_I2V.fps), "-i", str(card),  # the still card
            "-stream_loop", "-1", "-i", str(clip),
            "-i", str(greeting),
            "-stream_loop", "-1", "-i", str(music),
            "-filter_complex", graph,
            "-map", "[v]", "-map", "[a]", "-t", f"{seconds:.2f}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(tmp),
        ]
        subprocess.run(command, check=True)


# --- the batch run ------------------------------------------------------------------------------


def free_gpu() -> None:
    """Release the memory of a model you've deleted, before the next model loads."""
    import torch  # GPU-only package: imported where it's needed

    gc.collect()
    torch.cuda.empty_cache()


def gpu_name() -> str | None:
    """The CUDA device name when a GPU is present, otherwise None."""
    try:
        import torch

        return torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except ImportError:
        return None


def load_model(step: Step, loader: Callable[[], Any], stats: StepMetrics) -> Any:
    """Load a step's model once, record load_s, and log how long it took."""
    start = time.perf_counter()
    model = loader()
    elapsed = time.perf_counter() - start
    stats.load_s = round(elapsed, 3)
    log(f"{step} model loaded in {elapsed:.1f} s")
    return model


@contextmanager
def progress(step: Step, i: int, total: int, kid_id: str, stats: StepMetrics) -> Iterator[None]:
    """Record the step's latency for this kid and log one line for `nebius ai job logs`."""
    start = time.perf_counter()
    yield
    elapsed = time.perf_counter() - start
    stats.latency_s[kid_id] = round(elapsed, 3)
    log(f"{step} {i}/{total} {kid_id} {elapsed:.1f} s")


def run(
    n: int = 10,
    out: Path = Path("runs/sewish"),
    steps: Sequence[Step] = (Step.TEXT, Step.ILLUSTRATION),
    kids_csv: Path = PROMPTS_JSON,
    region: str | None = None,
    platform: str | None = None,
    preset: str | None = None,
    billing: Billing | None = None,
    model: ImageModel = ImageModel.SANA,
) -> Path:
    """Make cards for the first n kids in kids_csv, one step at a time.

    Writes <out>/metrics_batch.json and returns the folder that holds cards/<id>/.
    """
    started_at = datetime.now(timezone.utc).isoformat()
    run_start = time.perf_counter()
    out = Path(out)
    kids = load_kids(n, kids_csv)
    cards = out / "cards"
    folders = [cards / kid.record_id for kid in kids]
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    steps_metrics: dict[Step, StepMetrics] = {Step(s): StepMetrics() for s in steps}
    log(f"{len(kids)} kids from {kids_csv}, steps: {', '.join(steps)}, out: {cards}")

    if Step.TEXT in steps:
        stats = steps_metrics[Step.TEXT]
        for i, (kid, folder) in enumerate(zip(kids, folders), 1):
            with progress(Step.TEXT, i, len(kids), kid.record_id, stats):
                card = write_text(kid)
                (folder / "card.json").write_text(card.model_dump_json(indent=2))

    if Step.ILLUSTRATION in steps:
        stats = steps_metrics[Step.ILLUSTRATION]
        pipe = load_model(Step.ILLUSTRATION, lambda: load_image_model(model), stats)
        for i, folder in enumerate(folders, 1):
            with progress(Step.ILLUSTRATION, i, len(folders), folder.name, stats):
                #illustration = draw_illustration(pipe, read_card(folder).image_prompt)
                card = read_card(folder)
                illustration = draw_illustration(
                    pipe, 
                    card.image_prompt, 
                    card.negative_prompt,
                    model=model,
                    )
                illustration.save(folder / "illustration.png")
        del pipe
        free_gpu()

    if Step.CARD in steps:
        stats = steps_metrics[Step.CARD]
        for i, folder in enumerate(folders, 1):
            with progress(Step.CARD, i, len(folders), folder.name, stats):
                with Image.open(folder / "illustration.png") as illustration:
                    render_card(illustration, read_card(folder)).save(folder / "card.png")

    if Step.CLIP in steps:
        stats = steps_metrics[Step.CLIP]
        pipe = load_model(Step.CLIP, load_video_model, stats)
        for i, folder in enumerate(folders, 1):
            with progress(Step.CLIP, i, len(folders), folder.name, stats):
                animate(pipe, folder / "illustration.png", folder / "clip.mp4")
        del pipe
        free_gpu()

    if Step.GREETING in steps:
        stats = steps_metrics[Step.GREETING]
        voice = load_model(Step.GREETING, load_voice, stats)
        for i, folder in enumerate(folders, 1):
            with progress(Step.GREETING, i, len(folders), folder.name, stats):
                speak(voice, read_card(folder).greeting, folder / "greeting.wav")
        del voice
        free_gpu()

    if Step.MIX in steps:
        stats = steps_metrics[Step.MIX]
        for i, folder in enumerate(folders, 1):
            with progress(Step.MIX, i, len(folders), folder.name, stats):
                greeting = folder / "greeting.wav"
                music = pick_music(read_card(folder).mood)
                seconds = card_seconds(greeting)
                mix(folder / "card.png", folder / "clip.mp4", greeting, music,
                    folder / "card.mp4", seconds)

    metrics = RunMetrics(
        n=len(kids),
        kids_csv=str(kids_csv),
        gpu=gpu_name(),
        region=region,
        platform=platform,
        preset=preset,
        billing=billing,
        started_at=started_at,
        finished_at=datetime.now(timezone.utc).isoformat(),
        runtime_s=round(time.perf_counter() - run_start, 3),
        steps=steps_metrics,
    )
    metrics_path = out / "metrics_batch.json"
    metrics_path.write_text(metrics.model_dump_json(indent=2) + "\n")
    log(f"finished: {cards} (metrics: {metrics_path})")
    return cards


# --- command line -------------------------------------------------------------------------------

app = typer.Typer(add_completion=False)


@app.command()
def main(
    kids: Annotated[
        Path,
        typer.Option(
            exists=True, dir_okay=False,
            help="The SEWish mascot prompts (JSON). In a Job, a path on the bucket mount.",
        ),
    ] = PROMPTS_JSON,
    n: Annotated[int, typer.Option(min=1, max=200, help="How many records from the JSON.")] = 10,
    out: Annotated[
        Path, typer.Option(help="Output folder. In a Job, a path on the bucket mount.")
    ] = Path("runs/sewish"),
    step: Annotated[
        list[Step] | None,
        typer.Option(help="Run only these steps (repeat the option). Default: all six."),
    ] = None,
    region: Annotated[
        str | None,
        typer.Option(help="Region of the project, e.g. eu-north1. The Job does not tell the worker."),
    ] = None,
    platform: Annotated[
        str | None,
        typer.Option(help="GPU type, the Job's --platform, e.g. gpu-h100-sxm."),
    ] = None,
    preset: Annotated[
        str | None,
        typer.Option(help="The Job's --preset, e.g. 1gpu-16vcpu-200gb."),
    ] = None,
    billing: Annotated[
        Billing | None,
        typer.Option(help="regular or preemptible, matching the Job."),
    ] = None,
    model: Annotated[
        ImageModel,
        typer.Option(help="Image generation model"),
    ] = ImageModel.SANA,
) -> None:
    """Make SEWish mascot images for the first N records, one step at a time."""
    run(n, out, step or (Step.TEXT, Step.ILLUSTRATION), kids, region, platform, preset, billing, model)


if __name__ == "__main__":
    app()
