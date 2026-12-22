from ..compat import Compat


class Adapter(Compat):
    usage_option = False   # usage always arrives in the last chunk

    def caps(self, m):
        if "voxtral" in m["id"] and "tts" not in m["id"]: return {"stt"}
        c = m.get("capabilities") or {}
        if not c.get("completion_chat"): return set()
        return {"text", "vision"} if c.get("vision") else {"text"}
