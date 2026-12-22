"""The one interface every provider implements."""
import asyncio, os, re, json, base64
from dataclasses import dataclass
from pathlib import Path
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent

# UI task -> capability a model must have
TASK_CAP = {"chat": "text", "qa": "text", "translate": "text", "code": "text", "custom": "text",
            "stt": "stt", "tts": "tts", "vision": "vision", "imagegen": "imagegen",
            "videogen": "videogen", "videosum": "vision"}


def key_for(env):
    """Read .env on each call, so a new key works without a restart."""
    if not env:
        return ""
    return (dotenv_values(ROOT / ".env").get(env) or os.environ.get(env) or "").strip()


class ProviderError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind, self.message = kind, message


@dataclass
class Result:
    text: str = ""
    media: bytes | None = None
    mime: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None
    units: float | None = None      # seconds, characters, images...
    unit_name: str = ""
    note: str = ""


def brief_wait(status, body):
    """Seconds to wait before one retry, or None when waiting would not help."""
    if status == 503:
        return 1.5
    m = re.search(r"try again in ([\d.]+)s", body) if status == 429 else None
    return float(m[1]) + .3 if m and float(m[1]) <= 8 else None


def data_url(data, mime):
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def scrub(msg):
    """Never let a key reach the browser through an upstream error message."""
    for v in dotenv_values(ROOT / ".env").values():
        if v and len(v) > 7:
            msg = msg.replace(v, "***")
    msg = re.sub(r"\borg[_-]\w{8,}", "(account)", msg)
    return re.sub(r"\b(sk|gsk|hf|xai|key|AIza)[-_A-Za-z0-9]{12,}", "***", msg)


async def nothing():
    return
    yield


class Provider:
    def __init__(self, pid, cfg, client):
        self.id, self.cfg, self.client = pid, cfg, client
        self.base = os.environ.get(f"{pid.upper()}_BASE_URL") or cfg.get("base_url", "")

    @property
    def key(self):
        return key_for(self.cfg.get("env"))

    @property
    def configured(self):
        return bool(self.cfg.get("free") or self.key)

    def headers(self):
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def static_models(self):
        caps = {}
        for cap, ids in (self.cfg.get("models") or {}).items():
            for i in ids:
                caps.setdefault(i, set()).add(cap)
        return caps

    async def models(self):
        """{model_id: {capabilities}}, from the provider's API where it has one."""
        return self.static_models()

    # Capabilities. Adapters override the ones they support.
    async def stream(self, model, system, prompt, images=()):
        """Yields text pieces, then one Result carrying the token counts."""
        raise ProviderError("unsupported", f"{self.cfg['label']} has no text model here")
        yield

    async def stt(self, model, audio, mime, name):
        raise ProviderError("unsupported", "Speech to text is not supported")

    async def tts(self, model, text):
        raise ProviderError("unsupported", "Text to speech is not supported")

    async def imagegen(self, model, prompt):
        raise ProviderError("unsupported", "Image generation is not supported")

    async def videogen(self, model, prompt):
        raise ProviderError("unsupported", "Video generation is not supported")

    # HTTP helpers with one error vocabulary
    def fail(self, status, body):
        try:
            j = json.loads(body)
            j = j[0] if isinstance(j, list) else j
            e = j.get("error", j)
            msg = e.get("message") or e.get("detail") or str(e) if isinstance(e, dict) else str(e)
        except Exception:
            msg = body
        msg = scrub(str(msg))[:300]
        low = msg.lower()
        kind = ("rate_limit" if re.search(r"retry after|try again in|rate limit", low) and "limit: 0" not in low else "credit" if status == 402 or "quota" in low or "credit" in low or "billing" in low else
                "rate_limit" if status == 429 else "auth" if status in (401, 403) else
                "timeout" if status in (408, 504) else "error")
        short = re.match(r".{40,150}?[.!](?=\s|$)", msg, re.S)   # the first sentence or two is enough
        raise ProviderError(kind, f"HTTP {status}: {short[0] if short else msg[:150]}")

    async def request(self, method, url, timeout=90, headers=None, retry=True, **kw):
        url = url if url.startswith("http") else self.base + url
        try:
            r = await self.client.request(method, url, headers={**self.headers(), **(headers or {})}, timeout=timeout, **kw)
        except httpx.TimeoutException:
            raise ProviderError("timeout", f"No answer within {timeout} s")
        except httpx.HTTPError as e:
            raise ProviderError("error", scrub(f"Connection failed: {type(e).__name__}"))
        if r.status_code >= 400:
            wait = brief_wait(r.status_code, r.text) if retry else None
            if wait is None:
                self.fail(r.status_code, r.text)
            await asyncio.sleep(wait)
            return await self.request(method, url, timeout, headers, retry=False, **kw)
        return r

    async def sse(self, url, body, timeout=90, headers=None, retry=True):
        full, wait = self.base + url, None
        try:
            async with self.client.stream("POST", full, headers={**self.headers(), **(headers or {})}, json=body, timeout=timeout) as r:
                if r.status_code >= 400:
                    text = (await r.aread()).decode(errors="replace")
                    wait = brief_wait(r.status_code, text) if retry else None
                    if wait is None:
                        self.fail(r.status_code, text)
                async for line in (r.aiter_lines() if wait is None else nothing()):
                    if line.startswith("data:"):
                        d = line[5:].strip()
                        if d == "[DONE]":
                            return
                        if d:
                            yield json.loads(d)
        except httpx.TimeoutException:
            raise ProviderError("timeout", f"No answer within {timeout} s")
        except httpx.HTTPError as e:
            raise ProviderError("error", f"Connection failed: {type(e).__name__}")

        if wait is not None:
            await asyncio.sleep(wait)
            async for ev in self.sse(url, body, timeout, headers, retry=False):
                yield ev

    async def download(self, url):
        """Fetch a result file without sending our key to another host."""
        try:
            r = await self.client.get(url, timeout=180, follow_redirects=True)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise ProviderError("error", f"Could not download the result: {type(e).__name__}")
        return r.content, r.headers.get("content-type", "").split(";")[0]
