"""Gemini through the Interactions API, the form Google documents for every modality."""
import base64
from ..base import Provider, Result, ProviderError


class Adapter(Provider):
    def headers(self):
        return {"x-goog-api-key": self.key}

    async def models(self):
        out = {}
        r = await self.request("GET", "/models?pageSize=1000", timeout=20)
        for m in r.json().get("models", []):
            i = m["name"].removeprefix("models/")
            low = i.lower()
            if any(x in low for x in ("embed", "live", "native-audio", "robotics", "computer", "aqa", "veo", "imagen", "lyria", "research", "genie")):
                continue
            if "tts" in low: out[i] = {"tts"}
            elif "image" in low or "banana" in low: out[i] = {"imagegen"}
            elif "transcribe" in low: out[i] = {"stt"}
            elif "omni" in low: out[i] = {"videogen"}
            elif low.startswith("gemini"): out[i] = {"text", "vision", "stt"}
            elif low.startswith("gemma"): out[i] = {"text"}
        return out

    async def call(self, model, content, system="", timeout=120, **extra):
        body = {"model": model, "input": [{"type": "user_input", "content": content}], **extra}
        if system:
            body["system_instruction"] = system
        j = (await self.request("POST", "/interactions", json=body, timeout=timeout)).json()
        parts = [c for s in j.get("steps", []) if s.get("type") == "model_output" for c in s.get("content", [])]
        u = j.get("usage") or {}
        res = Result(tokens_in=u.get("total_input_tokens"), tokens_out=u.get("total_output_tokens"))
        res.text = "".join(c.get("text", "") for c in parts if c.get("type") == "text")
        for c in parts:
            if c.get("type") in ("audio", "image", "video") and c.get("data"):
                res.media, res.mime = base64.b64decode(c["data"]), c.get("mime_type") or {"audio": "audio/wav", "image": "image/png", "video": "video/mp4"}[c["type"]]
        return res

    def need_media(self, r):
        if not r.media:
            raise ProviderError("error", "Gemini returned no media" + (f": {r.text[:150]}" if r.text else ""))
        r.text = ""
        return r

    async def stream(self, model, system, prompt, images=()):
        c = [{"type": "text", "text": prompt}] + [{"type": "image", "data": base64.b64encode(d).decode(), "mime_type": m} for d, m in images]
        r = await self.call(model, c, system)
        yield r.text
        r.text = ""
        yield r

    async def stt(self, model, audio, mime, name):
        return await self.call(model, [{"type": "text", "text": "Transcribe this audio word for word. Reply with the transcript only."},
                                       {"type": "audio", "data": base64.b64encode(audio).decode(), "mime_type": mime}])

    async def tts(self, model, text):
        return self.need_media(await self.call(model, [{"type": "text", "text": text}], response_format={"type": "audio"},
                                               generation_config={"speech_config": [{"voice": "Kore"}]}))

    async def imagegen(self, model, prompt):
        return self.need_media(await self.call(model, [{"type": "text", "text": prompt}], timeout=180))

    async def videogen(self, model, prompt):
        r = self.need_media(await self.call(model, [{"type": "text", "text": prompt}], timeout=420,
                                            response_format={"type": "video", "aspect_ratio": "16:9", "resolution": "720p", "duration": "4s"}))
        r.units, r.unit_name = 4, "seconds"
        return r
