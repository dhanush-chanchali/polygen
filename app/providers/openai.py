import re
from ..compat import Compat


class Adapter(Compat):
    skip = r"embed|moderation|realtime|instruct|babbage|davinci|codex|search|deep-research|computer-use|-audio|live|sora"

    def caps(self, m):
        i = m["id"].lower()
        if "tts" in i: return {"tts"}
        if "transcribe" in i or "whisper" in i: return {"stt"}
        if "image" in i or "dall-e" in i: return {"imagegen"}
        if re.match(r"gpt-3", i): return {"text"}
        if re.match(r"gpt-|o\d|chatgpt", i): return {"text", "vision"}
        return set()
