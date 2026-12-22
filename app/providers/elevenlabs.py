from ..base import Provider, Result, ProviderError


class Adapter(Provider):
    def headers(self):
        return {"xi-api-key": self.key}

    async def models(self):
        out = self.static_models()
        for m in (await self.request("GET", "/models", timeout=20)).json():
            if m.get("can_do_text_to_speech"):
                out[m["model_id"]] = {"tts"}
        return out

    async def tts(self, model, text):
        voices = (await self.request("GET", "/voices", timeout=20)).json().get("voices") or []
        if not voices:
            raise ProviderError("error", "This ElevenLabs account has no voices")
        voice = next((v for v in voices if v.get("category") == "premade"), voices[0])
        r = await self.request("POST", f"/text-to-speech/{voice['voice_id']}", json={"text": text, "model_id": model})
        return Result(media=r.content, mime="audio/mpeg")

    async def stt(self, model, audio, mime, name):
        r = await self.request("POST", "/speech-to-text", files={"file": (name, audio, mime)}, data={"model_id": model})
        return Result(text=r.json()["text"].strip())
