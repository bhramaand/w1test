import asyncio
import json
import os
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from huggingface_hub import InferenceClient
from moviepy import ImageClip, concatenate_videoclips, CompositeVideoClip
from PIL import Image
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="AI Video Generator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HF_TOKEN = os.getenv("HF_API_TOKEN")
VIDEO_DIR = os.path.join(tempfile.gettempdir(), "ai_videos")
os.makedirs(VIDEO_DIR, exist_ok=True)

IMAGE_MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
NUM_SCENES = 6  # 6 scenes x 5 seconds each = 30 seconds
SCENE_DURATION = 5
FPS = 24
VIDEO_SIZE = (1024, 576)  # 16:9

executor = ThreadPoolExecutor(max_workers=3)


# ---------------------------------------------------------------------------
# Quick Video (original Ken Burns pipeline)
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    prompt: str


def generate_scene_prompts(base_prompt: str) -> list[str]:
    styles = [
        f"{base_prompt}, wide establishing shot, cinematic lighting",
        f"{base_prompt}, close-up detail shot, dramatic shadows",
        f"{base_prompt}, aerial drone view, golden hour",
        f"{base_prompt}, side angle, soft ambient light, ethereal atmosphere",
        f"{base_prompt}, low angle perspective, vibrant colors, epic composition",
        f"{base_prompt}, panoramic view, sunset glow, atmospheric haze",
    ]
    return styles[:NUM_SCENES]


def generate_image(client: InferenceClient, prompt: str) -> Image.Image:
    image = client.text_to_image(prompt, model=IMAGE_MODEL)
    return image.resize(VIDEO_SIZE, Image.LANCZOS)


def create_ken_burns_clip(image: Image.Image, duration: float, effect: str) -> ImageClip:
    img_array = np.array(image)
    w, h = VIDEO_SIZE

    clip = ImageClip(img_array, duration=duration)

    if effect == "zoom_in":
        clip = clip.resized(lambda t: 1 + 0.15 * (t / duration))
    elif effect == "zoom_out":
        clip = clip.resized(lambda t: 1.15 - 0.15 * (t / duration))
    elif effect == "pan_right":
        wider = image.resize((int(w * 1.3), h), Image.LANCZOS)
        wider_array = np.array(wider)
        wider_clip = ImageClip(wider_array, duration=duration)

        def pan_right_pos(t):
            x = int((wider_array.shape[1] - w) * (t / duration))
            return (-x, 0)

        wider_clip = wider_clip.with_position(pan_right_pos)
        bg = ImageClip(np.zeros((h, w, 3), dtype=np.uint8), duration=duration)
        clip = CompositeVideoClip([bg, wider_clip], size=(w, h))
    elif effect == "pan_left":
        wider = image.resize((int(w * 1.3), h), Image.LANCZOS)
        wider_array = np.array(wider)
        wider_clip = ImageClip(wider_array, duration=duration)

        def pan_left_pos(t):
            x = int((wider_array.shape[1] - w) * (1 - t / duration))
            return (-x, 0)

        wider_clip = wider_clip.with_position(pan_left_pos)
        bg = ImageClip(np.zeros((h, w, 3), dtype=np.uint8), duration=duration)
        clip = CompositeVideoClip([bg, wider_clip], size=(w, h))
    else:
        clip = clip.resized(lambda t: 1 + 0.08 * (t / duration))

    return clip


def crossfade_clips(clips: list, fade_duration: float = 0.5):
    return concatenate_videoclips(clips, method="compose", padding=-fade_duration)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/generate")
async def generate_video(req: GenerateRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    if not HF_TOKEN or HF_TOKEN == "your_huggingface_token_here":
        raise HTTPException(
            status_code=500,
            detail="HF_API_TOKEN not configured. Get a free token at https://huggingface.co/settings/tokens",
        )

    client = InferenceClient(token=HF_TOKEN)
    prompts = generate_scene_prompts(req.prompt.strip())
    effects = ["zoom_in", "pan_right", "zoom_out", "pan_left", "zoom_in", "zoom_out"]

    loop = asyncio.get_event_loop()
    try:
        image_futures = [
            loop.run_in_executor(executor, generate_image, client, p)
            for p in prompts
        ]
        images = await asyncio.gather(*image_futures)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Image generation failed: {str(e)}")

    try:
        clips = []
        for img, effect in zip(images, effects):
            clip = create_ken_burns_clip(img, SCENE_DURATION, effect)
            clip = clip.with_effects([
                __import__('moviepy').video.fx.FadeIn(0.5),
                __import__('moviepy').video.fx.FadeOut(0.5),
            ])
            clips.append(clip)

        final = crossfade_clips(clips, fade_duration=0.5)
        filename = f"{uuid.uuid4().hex}.mp4"
        filepath = os.path.join(VIDEO_DIR, filename)
        final.write_videofile(filepath, fps=FPS, codec="libx264", audio=False, logger=None)

        for clip in clips:
            clip.close()
        final.close()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Video creation failed: {str(e)}")

    return FileResponse(filepath, media_type="video/mp4", filename=filename)


# ---------------------------------------------------------------------------
# Animation Studio (Playwright pipeline)
# ---------------------------------------------------------------------------

class AutomateRequest(BaseModel):
    prompt: str
    num_scenes: int = 5
    style: str = "3D animated Pixar style, vibrant colors, cinematic lighting"


@app.post("/api/automate")
async def start_automation(req: AutomateRequest):
    """Start the browser automation pipeline. Returns task_id immediately."""
    try:
        from automation.task_manager import TaskManager
        from automation import pipeline
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="Playwright not installed. Run: pip install playwright && playwright install chromium",
        )

    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    task = TaskManager.create(req.prompt.strip())

    # Run pipeline in background — do not await
    asyncio.create_task(
        pipeline.run(task, num_scenes=req.num_scenes, style=req.style)
    )

    return {"task_id": task.id}


@app.get("/api/automate/{task_id}/stream")
async def stream_task(task_id: str):
    """Server-Sent Events stream of task progress."""
    from automation.task_manager import TaskManager

    task = TaskManager.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    async def event_generator():
        # Send current state immediately
        yield f"data: {json.dumps(task.to_dict())}\n\n"

        while task.status == "running":
            try:
                update = await asyncio.wait_for(task.queue.get(), timeout=30.0)
                yield f"data: {json.dumps(update)}\n\n"
                if update.get("status") in ("done", "error"):
                    break
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

        # Drain any remaining queued updates
        while not task.queue.empty():
            update = task.queue.get_nowait()
            yield f"data: {json.dumps(update)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/automate/{task_id}")
async def get_task(task_id: str):
    """Snapshot of current task state (non-streaming)."""
    from automation.task_manager import TaskManager

    task = TaskManager.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task.to_dict()


@app.get("/api/automate/{task_id}/result")
async def get_task_result(task_id: str):
    """Download the final assembled video."""
    from automation.browser import DOWNLOADS_DIR

    output = DOWNLOADS_DIR / task_id / "final.mp4"
    if not output.exists():
        raise HTTPException(status_code=404, detail="Result not ready yet")
    return FileResponse(str(output), media_type="video/mp4", filename="animation.mp4")


@app.get("/api/automate/{task_id}/artifact/{filename}")
async def get_artifact(task_id: str, filename: str):
    """Serve intermediate artifacts (scene images, clip previews)."""
    from automation.browser import DOWNLOADS_DIR

    # Prevent path traversal
    safe_name = Path(filename).name
    artifact = DOWNLOADS_DIR / task_id / safe_name
    if not artifact.exists():
        raise HTTPException(status_code=404, detail="Artifact not found")

    media_type = "image/png" if artifact.suffix == ".png" else "video/mp4"
    return FileResponse(str(artifact), media_type=media_type)
