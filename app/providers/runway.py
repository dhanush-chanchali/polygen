import asyncio
from ..base import Provider, Result, ProviderError


class Adapter(Provider):
    def headers(self):
        return {**super().headers(), "X-Runway-Version": "2024-11-06"}

    async def videogen(self, model, prompt):
        secs = 4
        tid = (await self.request("POST", "/text_to_video", json={
            "model": model, "promptText": prompt[:1000], "ratio": "1280:720", "duration": secs})).json()["id"]
        for _ in range(80):
            await asyncio.sleep(5)
            j = (await self.request("GET", f"/tasks/{tid}")).json()
            if j["status"] == "SUCCEEDED":
                data, _m = await self.download(j["output"][0])
                return Result(media=data, mime="video/mp4", units=secs, unit_name="seconds")
            if j["status"] in ("FAILED", "CANCELLED"):
                raise ProviderError("error", str(j.get("failure") or j["status"])[:300])
        raise ProviderError("timeout", "Video was not ready in time")
