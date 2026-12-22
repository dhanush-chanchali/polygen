import base64
from ..compat import Compat
from ..base import Result, ProviderError


class Adapter(Compat):
    def caps(self, m):
        a = m.get("architecture") or {}
        inp, out = a.get("input_modalities") or [], a.get("output_modalities") or []
        if "image" in out: return {"imagegen"}
        if "text" not in out: return set()
        return {"text", "vision"} if "image" in inp else {"text"}

    async def imagegen(self, model, prompt):
        j = (await self.request("POST", "/chat/completions", timeout=180, json={
            "model": model, "modalities": ["image", "text"], "messages": [{"role": "user", "content": prompt}]})).json()
        imgs = j["choices"][0]["message"].get("images") or []
        if not imgs:
            raise ProviderError("error", "The model returned no image")
        head, b64 = imgs[0]["image_url"]["url"].split(",", 1)
        u = j.get("usage") or {}
        return Result(media=base64.b64decode(b64), mime=head[5:].split(";")[0], tokens_in=u.get("prompt_tokens"), tokens_out=u.get("completion_tokens"))
