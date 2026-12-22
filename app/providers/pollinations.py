import asyncio, re
from urllib.parse import quote
from ..base import Provider, Result, ProviderError


class Adapter(Provider):
    patient = True

    async def imagegen(self, model, prompt):
        url = f"/prompt/{quote(prompt[:900], safe='')}?model={model}&width=1024&height=576&nologo=true"
        try:
            r = await self.request("GET", url, timeout=120)
        except ProviderError as e:
            wait = re.search(r"Retry after (\d+)s", e.message)
            if not wait or not self.patient or int(wait[1]) > 60:
                raise
            await asyncio.sleep(int(wait[1]) + 1)   # the keyless limit is one image every 45 seconds
            r = await self.request("GET", url, timeout=120)
        mime = r.headers.get("content-type", "").split(";")[0]
        if not mime.startswith("image/"):
            raise ProviderError("error", "No image was returned")
        return Result(media=r.content, mime=mime)
