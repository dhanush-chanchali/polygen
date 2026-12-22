import io, re, wave
from ..compat import Compat
from ..base import Result


def pieces(text, size=190):
    """Orpheus takes at most 200 characters, so speak long text in parts."""
    out, cur = [], ""
    for w in re.findall(r"\S+", text):
        w = w[:size]
        if cur and (len(cur) + len(w) + 1 > size or (len(cur) > 90 and cur[-1] in ".!?")):
            out.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


class Adapter(Compat):
    voice, audio_format = "hannah", "wav"

    def caps(self, m):
        i = m["id"].lower()
        if "whisper" in i: return {"stt"}
        if "orpheus" in i or "tts" in i: return {"tts"}
        if re.search(r"llama-4|qwen3\.[5-9]|muse-spark", i): return {"text", "vision"}
        return {"text"}

    async def tts(self, model, text):
        if "arabic" in model:
            self_voice = "noura"
        else:
            self_voice = self.voice
        frames, params = b"", None
        for p in pieces(text):
            r = await self.request("POST", "/audio/speech", json={
                "model": model, "input": p, "voice": self_voice, "response_format": "wav"})
            with wave.open(io.BytesIO(r.content)) as w:
                params = params or w.getparams()
                # Streamed WAVs can carry a wrong frame count; read what is there.
                frames += w.readframes(len(r.content))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(params.nchannels); w.setsampwidth(params.sampwidth); w.setframerate(params.framerate)
            w.writeframes(frames)
        return Result(media=buf.getvalue(), mime="audio/wav")
