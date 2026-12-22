"""Adapters are checked against recorded reply shapes, so these tests need no keys or internet."""
import asyncio, base64, json
import httpx, pytest
from fastapi.testclient import TestClient
from app import base, main, router
from app.summarise import count, fit

run = asyncio.run
B64 = base64.b64encode(b"MEDIA").decode()


def adapter(pid, handler, monkeypatch):
    monkeypatch.setattr(base, "key_for", lambda env: "secret-key-123456" if env else "")
    p = router.providers[pid]
    monkeypatch.setattr(p, "client", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return p


async def collect(p, *a):
    text, res = "", None
    async for x in p.stream(*a):
        if isinstance(x, str): text += x
        else: res = x
    return text, res.tokens_in, res.tokens_out


def sse(*events):
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n")


@pytest.mark.parametrize("pid", ["groq", "openai", "xai", "mistral", "cohere", "deepseek", "openrouter", "huggingface", "ollama"])
def test_openai_style_text(pid, monkeypatch):
    p = adapter(pid, lambda r: sse({"choices": [{"delta": {"content": "Hel"}}]}, {"choices": [{"delta": {"content": "lo"}}]},
                                   {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}), monkeypatch)
    assert run(collect(p, "m", "sys", "hi", [(b"x", "image/png")])) == ("Hello", 3, 2)


def test_anthropic_text(monkeypatch):
    p = adapter("anthropic", lambda r: sse({"type": "message_start", "message": {"usage": {"input_tokens": 4}}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi"}}, {"type": "message_delta", "usage": {"output_tokens": 1}}), monkeypatch)
    assert run(collect(p, "m", "", "hi")) == ("Hi", 4, 1)


def test_gemini_text_and_media(monkeypatch):
    def h(r):
        kind = (json.loads(r.content).get("response_format") or {}).get("type")
        c = {"type": kind, "data": B64} if kind else {"type": "text", "text": "Hi"}
        return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [c]}], "usage": {"total_input_tokens": 5, "total_output_tokens": 6}})
    p = adapter("gemini", h, monkeypatch)
    assert run(collect(p, "m", "", "hi")) == ("Hi", 5, 6)
    assert run(p.tts("m", "hi")).media == b"MEDIA"
    assert run(p.videogen("m", "hi")).mime == "video/mp4"


def test_runway_polls_and_keeps_key_private(monkeypatch):
    async def nap(_): pass
    monkeypatch.setattr("app.providers.runway.asyncio.sleep", nap)
    def h(r):
        if r.url.host == "cdn.example":
            assert "authorization" not in r.headers
            return httpx.Response(200, content=b"MP4")
        return httpx.Response(200, json={"id": "t"} if r.method == "POST" else {"status": "SUCCEEDED", "output": ["https://cdn.example/v.mp4"]})
    assert run(adapter("runway", h, monkeypatch).videogen("gen4.5", "hi")).media == b"MP4"


@pytest.mark.parametrize("status,kind", [(429, "rate_limit"), (401, "auth"), (402, "credit"), (504, "timeout"), (500, "error")])
def test_errors_are_classified(status, kind, monkeypatch):
    p = adapter("groq", lambda r: httpx.Response(status, json={"error": {"message": "bad"}}), monkeypatch)
    with pytest.raises(base.ProviderError) as e:
        run(collect(p, "m", "", "hi"))
    assert e.value.kind == kind


def test_keys_are_scrubbed():
    fake = "x1" * 12   # not a real key
    assert fake not in base.scrub(f"bad key sk-{fake} and gsk_{fake}")


@pytest.mark.parametrize("limit", [25, 100, 500])
def test_fit_stays_within_ten_percent(limit):
    out = fit(" ".join(f"Sentence number {i} has exactly seven words." for i in range(200)), -(-limit * 9 // 10), limit * 11 // 10)
    assert limit * .9 <= count(out) <= limit * 1.1


def test_every_required_provider_is_listed_and_bad_input_is_refused():
    c = TestClient(main.app)
    ids = set(router.providers)
    assert {"groq", "openai", "anthropic", "gemini", "xai", "mistral", "cohere", "deepseek", "openrouter", "huggingface", "elevenlabs", "runway"} <= ids
    assert c.post("/api/run", data={"task": "chat", "provider": "groq"}).status_code == 400
    assert c.post("/api/summarise", data={"text": "x", "limit": 600}).status_code == 422


@pytest.mark.parametrize("plan", ['[{"image": "a bee", "line": ""}]', "not json"])
def test_slideshow_survives_a_bad_scene_plan(plan, monkeypatch):
    from app import media
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    async def fake_plan(*a, **k): return plan, None
    async def fake_auto(*a, **k): return base.Result(media=png, mime="image/png"), "test"
    async def no_voice(self, m, t): raise base.ProviderError("unsupported", "no voice in tests")
    monkeypatch.setattr(router, "collect", fake_plan)
    monkeypatch.setattr(router, "auto", fake_auto)
    monkeypatch.setattr(type(router.providers["local"]), "tts", no_voice)
    assert run(router.providers["local"].videogen("m", "bees make honey")).media[4:8] == b"ftyp"


def test_video_still_works_when_no_image_service_answers(monkeypatch):
    async def fake_plan(*a, **k): return "not json", None
    async def down(*a, **k): raise base.ProviderError("rate_limit", "busy")
    async def no_voice(self, m, t): raise base.ProviderError("unsupported", "no voice in tests")
    monkeypatch.setattr(router, "collect", fake_plan)
    monkeypatch.setattr(router, "auto", down)
    monkeypatch.setattr(type(router.providers["local"]), "tts", no_voice)
    r = run(router.providers["local"].videogen("m", "bees make honey"))
    assert r.media[4:8] == b"ftyp" and "text cards" in r.note


def test_providers_without_a_key_still_declare_their_tasks():
    got = {p["id"]: set(p["caps"]) for p in TestClient(main.app).get("/api/providers").json()["providers"]}
    assert got["runway"] == {"videogen"} and got["deepseek"] == {"text"} and got["elevenlabs"] == {"stt", "tts"}


def test_brief_limit_is_retried_once_then_reported(monkeypatch):
    async def nap(_): pass
    monkeypatch.setattr(base.asyncio, "sleep", nap)
    busy = httpx.Response(429, json={"error": {"message": "Rate limit reached. Please try again in 2.4s. Visit billing."}})
    replies = [busy, sse({"choices": [{"delta": {"content": "ok"}}]})]
    assert run(collect(adapter("groq", lambda r: replies.pop(0), monkeypatch), "m", "", "hi"))[0] == "ok"
    with pytest.raises(base.ProviderError) as e:
        run(collect(adapter("groq", lambda r: busy, monkeypatch), "m", "", "hi"))
    assert e.value.kind == "rate_limit"
