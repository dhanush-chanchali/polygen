"""Keyless tools on this laptop, so a demo survives without internet credit.
storyboard-slideshow is NOT a video model: it animates generated images and adds narration."""
import asyncio, json, re, sys, tempfile
from pathlib import Path
from ..base import Provider, Result, ProviderError
from .. import media

_whisper = None


def transcribe(audio):
    global _whisper
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise ProviderError("unsupported", "Offline speech to text is not installed (pip install faster-whisper)")
    _whisper = _whisper or WhisperModel("base.en", compute_type="int8")
    return " ".join(s.text.strip() for s in _whisper.transcribe(audio)[0])


class Adapter(Provider):
    async def stt(self, model, audio, mime, name):
        return Result(text=await asyncio.to_thread(transcribe, await media.samples(audio)))

    async def tts(self, model, text):
        if sys.platform != "darwin":
            raise ProviderError("unsupported", "The local voice needs macOS")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.txt").write_text(text)
            await media.run("say", "-f", f"{d}/t.txt", "-o", f"{d}/a.aiff")
            await media.ffmpeg("-i", f"{d}/a.aiff", f"{d}/a.mp3")
            return Result(media=(Path(d) / "a.mp3").read_bytes(), mime="audio/mpeg")

    async def videogen(self, model, prompt):
        from .. import router
        plan, _ = await router.collect("text", "Reply with JSON only.",
            "Plan a 3-scene short video. Return a JSON array of 3 objects, each with \"image\" (a detailed visual description) "
            f"and \"line\" (one narration sentence, at most 14 words). Video idea: {prompt}")
        try:
            scenes = [(str(s["image"]), str(s["line"])) for s in json.loads(re.search(r"\[.*\]", plan, re.S)[0])][:3]
        except Exception:
            w = prompt.split()
            scenes = [(f"{shot} of {prompt}", " ".join(w[n * len(w) // 3:(n + 1) * len(w) // 3]))
                      for n, shot in enumerate(("Wide shot", "Close-up", "Dramatic final shot"))]
        used, made, pic = set(), 0, b""
        with tempfile.TemporaryDirectory() as d:
            for n, (img, line) in enumerate(scenes):
                try:
                    # Wait for a rate-limited free service only for the first picture.
                    router.providers["pollinations"].patient = n == 0
                    r, who = await router.auto("imagegen", lambda p, m: p.imagegen(m, img))
                    used.add(who)
                    pic, made = r.media, made + 1
                except ProviderError:
                    pass   # keep the previous picture, or use a text card
                finally:
                    router.providers["pollinations"].patient = True
                (Path(d) / f"{n}.img").write_bytes(pic or media.card(line or prompt, n))
                try:
                    voice = (await self.tts("macos-say", line)).media if re.search(r"\w", line) else None
                except ProviderError:
                    voice = None
                await media.scene(d, n, voice, still=not pic)
            Path(d, "l.txt").write_text("".join(f"file '{n}.mp4'\n" for n in range(len(scenes))))
            await media.ffmpeg("-f", "concat", "-safe", "0", "-i", f"{d}/l.txt", "-c", "copy", "-movflags", "+faststart", f"{d}/o.mp4")
            data = Path(d, "o.mp4").read_bytes()
        return Result(media=data, mime="video/mp4", units=len(scenes), unit_name="scenes",
                      note=(f"Slideshow made from {made} generated image(s) ({', '.join(sorted(used))}) with narration. Not a video model." if made else
                            "Narrated text cards, because no image service was available. Not a video model."))
