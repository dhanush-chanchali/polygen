from ..compat import Compat


class Adapter(Compat):
    async def raw_models(self):
        r = await self.request("GET", "https://api.cohere.com/v1/models?endpoint=chat&page_size=200", timeout=20)
        return [{**m, "id": m["name"]} for m in r.json()["models"]]

    def caps(self, m):
        return {"text", "vision"} if "vision" in m["id"] or "vision" in (m.get("features") or []) else {"text"}
