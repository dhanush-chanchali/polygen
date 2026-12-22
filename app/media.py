import asyncio, re, tempfile
from pathlib import Path
import imageio_ffmpeg
from .base import ProviderError

FF = imageio_ffmpeg.get_ffmpeg_exe()


async def run(*cmd):
    p = await asyncio.create_subprocess_exec(*map(str, cmd), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        _, err = await asyncio.wait_for(p.communicate(), 180)
    except asyncio.TimeoutError:
        p.kill()
        raise ProviderError("timeout", "Media processing took too long")
    err = err.decode(errors="replace")
    if p.returncode:
        print("media tool failed:", err[-600:], flush=True)
        raise ProviderError("error", "This media file could not be processed")
    return err


async def ffmpeg(*args):
    return await run(FF, "-y", "-hide_banner", *args)


def seconds(log):
    t = re.findall(r"time=(\d+):(\d+):([\d.]+)", log)
    return int(t[-1][0]) * 3600 + int(t[-1][1]) * 60 + float(t[-1][2]) if t else None


async def to_mp3(data):
    """Any audio or video -> small mono mp3 every provider accepts, plus its length."""
    with tempfile.TemporaryDirectory() as d:
        Path(d, "in").write_bytes(data)
        log = await ffmpeg("-i", f"{d}/in", "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", f"{d}/o.mp3")
        return Path(d, "o.mp3").read_bytes(), seconds(log)


async def samples(data):
    """16 kHz float samples for the offline speech model."""
    import numpy as np
    with tempfile.TemporaryDirectory() as d:
        Path(d, "in").write_bytes(data)
        await ffmpeg("-i", f"{d}/in", "-ac", "1", "-ar", "16000", "-f", "f32le", f"{d}/o.raw")
        return np.fromfile(f"{d}/o.raw", dtype=np.float32)


async def frames(data, count=3):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "in").write_bytes(data)
        log = await ffmpeg("-i", f"{d}/in", "-an", "-f", "null", "-")
        dur = seconds(log) or 1
        out = []
        for i in range(count):
            await ffmpeg("-ss", f"{dur * (i + .5) / count:.2f}", "-i", f"{d}/in", "-frames:v", "1", "-vf", "scale='min(480,iw)':-2", f"{d}/{i}.jpg")
            f = Path(d, f"{i}.jpg")
            if f.exists():
                out.append((f.read_bytes(), "image/jpeg"))
        has_audio = "Audio:" in log
        return out, dur, has_audio


def card(text, n):
    """A plain text slide, for when no picture could be generated."""
    import io, textwrap
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1920, 1080), ("#12205e", "#1a2f8a", "#2446d8")[n % 3])
    ImageDraw.Draw(im).multiline_text((960, 540), "\n".join(textwrap.wrap(text, 34)[:7]), font=ImageFont.load_default(84), fill="white", anchor="mm", align="center", spacing=26)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


async def scene(d, n, voice, still=False):
    """One slow-zoom clip, as long as its narration."""
    dur = 4.0
    if voice:
        Path(d, f"{n}.mp3").write_bytes(voice)
        dur = max(3.0, (seconds(await ffmpeg("-i", f"{d}/{n}.mp3", "-f", "null", "-")) or 3) + .6)
    zoom = "1" if still else f"{(1, 1.5, 1.25)[n % 3]}+0.0008*on"
    audio = ["-i", f"{d}/{n}.mp3"] if voice else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    await ffmpeg("-loop", "1", "-i", f"{d}/{n}.img", *audio, "-filter_complex",
                 f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='{zoom}':d=1:x='(iw-iw/zoom)*{(.5, .1, .9)[n % 3]}':y='(ih-ih/zoom)*{(.5, .2, .8)[n % 3]}':s=1280x720:fps=25,format=yuv420p[v];[1:a]apad,aresample=44100[a]",
                 "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ac", "2", f"{d}/{n}.mp4")
