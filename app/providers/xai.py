import asyncio
from ..compat import Compat
from ..base import Result, ProviderError


class Adapter(Compat):
    def caps(self, m):
        i = m["id"].lower()
        if "video" in i: return {"videogen"}
        if "image" in i: return {"imagegen"}
        return {"text"} if "code" in i else {"text", "vision"}

    async def videogen(self, model, prompt):
        rid = (await self.request("POST", "/videos/generations", json={"model": model, "prompt": prompt, "duration": 5})).json()["request_id"]
        for _ in range(80):
            await asyncio.sleep(5)
            j = (await self.request("GET", f"/videos/{rid}")).json()
            if j.get("status") in ("failed", "expired"):
                raise ProviderError("error", f"Video {j['status']}")
            if (j.get("video") or {}).get("url"):
                data, _m = await self.download(j["video"]["url"])
                return Result(media=data, mime="video/mp4", units=5, unit_name="seconds")
        raise ProviderError("timeout", "Video was not ready in time")
