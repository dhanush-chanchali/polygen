import base64
from ..base import Provider, Result, ProviderError


class Adapter(Provider):
    def headers(self):
        return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}

    async def models(self):
        r = await self.request("GET", "/models?limit=100", timeout=20)
        return {m["id"]: {"text", "vision"} for m in r.json()["data"]}

    async def stream(self, model, system, prompt, images=()):
        content = [{"type": "image", "source": {"type": "base64", "media_type": m, "data": base64.b64encode(d).decode()}}
                   for d, m in images] + [{"type": "text", "text": prompt}]
        body = {"model": model, "max_tokens": 4096, "stream": True, "messages": [{"role": "user", "content": content}]}
        if system:
            body["system"] = system
        res = Result()
        async for ev in self.sse("/messages", body):
            t = ev.get("type")
            if t == "message_start":
                res.tokens_in = ev["message"]["usage"].get("input_tokens")
            elif t == "content_block_delta" and ev["delta"].get("type") == "text_delta":
                yield ev["delta"]["text"]
            elif t == "message_delta":
                res.tokens_out = ev.get("usage", {}).get("output_tokens")
            elif t == "error":
                raise ProviderError("error", str(ev["error"].get("message"))[:300])
        yield res
