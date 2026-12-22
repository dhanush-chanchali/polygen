from ..compat import Compat
from ..base import Result

ROUTER = "https://router.huggingface.co/hf-inference/models/"


class Adapter(Compat):
    def caps(self, m):
        inp = (m.get("architecture") or {}).get("input_modalities") or []
        return {"text", "vision"} if "image" in inp else {"text"}

    async def imagegen(self, model, prompt):
        r = await self.request("POST", ROUTER + model, timeout=180, json={"inputs": prompt})
        return Result(media=r.content, mime=r.headers.get("content-type", "image/jpeg").split(";")[0])

    async def stt(self, model, audio, mime, name):
        r = await self.request("POST", ROUTER + model, timeout=120, content=audio, headers={"Content-Type": mime})
        return Result(text=r.json()["text"].strip())
