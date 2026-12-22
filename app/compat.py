"""Shared base for providers that speak the OpenAI wire format."""
import re, base64
from .base import Provider, Result, ProviderError, data_url


class Compat(Provider):
    voice = "alloy"
    audio_format = "mp3"
    extra = {}
    usage_option = True
    skip = r"embed|moderation|guard|rerank|ocr|realtime"

    def caps(self, m):
        return {"text"}

    async def raw_models(self):
        return (await self.request("GET", "/models", timeout=20)).json()["data"]

    async def models(self):
        out = self.static_models()
        for m in await self.raw_models():
            if not re.search(self.skip, m["id"], re.I):
                c = self.caps(m)
                if c:
                    out.setdefault(m["id"], set()).update(c)
        return out

    async def stream(self, model, system, prompt, images=()):
        content = prompt
        if images:
            content = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": data_url(d, m)}} for d, m in images]
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
        body = {"model": model, "messages": msgs, "stream": True, **self.extra}
        if self.usage_option:
            body["stream_options"] = {"include_usage": True}
        res = Result()
        async for ev in self.sse("/chat/completions", body):
            if ev.get("error"):
                raise ProviderError("error", str(ev["error"])[:300])
            u = ev.get("usage") or (ev.get("x_groq") or {}).get("usage")
            if u:
                res.tokens_in, res.tokens_out = u.get("prompt_tokens"), u.get("completion_tokens")
            for ch in ev.get("choices") or []:
                t = (ch.get("delta") or {}).get("content")
                if isinstance(t, list):
                    t = "".join(p.get("text", "") for p in t if isinstance(p, dict))
                if t:
                    yield t
        yield res

    async def stt(self, model, audio, mime, name):
        r = await self.request("POST", "/audio/transcriptions", files={"file": (name, audio, mime)}, data={"model": model})
        return Result(text=r.json()["text"].strip())

    async def tts(self, model, text):
        r = await self.request("POST", "/audio/speech", json={
            "model": model, "input": text, "voice": self.voice, "response_format": self.audio_format})
        return Result(media=r.content, mime="audio/wav" if self.audio_format == "wav" else "audio/mpeg")

    async def imagegen(self, model, prompt):
        r = await self.request("POST", "/images/generations", timeout=180, json={"model": model, "prompt": prompt, "n": 1})
        d = r.json()["data"][0]
        if d.get("b64_json"):
            return Result(media=base64.b64decode(d["b64_json"]), mime="image/png")
        data, mime = await self.download(d["url"])
        return Result(media=data, mime=mime if mime.startswith("image/") else "image/jpeg")
