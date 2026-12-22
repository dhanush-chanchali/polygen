import asyncio, json, sqlite3, statistics, time, traceback, uuid
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from . import media, router
from .base import ROOT, TASK_CAP, ProviderError, Result, scrub
from .summarise import summarise

app = FastAPI(title="PolyGen")
MEDIA = ROOT / "data" / "media"
MEDIA.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD = 50 * 1024 * 1024
EXT = {"audio/mpeg": "mp3", "audio/wav": "wav", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4"}

db = sqlite3.connect(ROOT / "data" / "history.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT, grp TEXT, at REAL, task TEXT, prompt TEXT, ok INT, data TEXT)")

SYSTEM = {"chat": "", "qa": "Answer the question directly and accurately. If you are not sure, say so.",
          "translate": "Translate the user's text into {language}. Reply with the translation only.",
          "code": "You are a coding assistant. Give working code in fenced blocks and a short explanation.", "custom": ""}
SIMULATED = {"rate_limit": "HTTP 429 (simulated for testing)", "timeout": "No answer in time (simulated for testing)",
             "missing_key": "Key missing (simulated for testing)"}


def save_media(r):
    name = f"{uuid.uuid4().hex}.{EXT.get(r.mime, 'bin')}"
    (MEDIA / name).write_bytes(r.media)
    return f"/media/{name}"


def log(run_id, grp, task, prompt, ok, data):
    db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (run_id, grp, time.time(), task, prompt, ok, json.dumps(data)))
    db.commit()


async def read_upload(file):
    if not file:
        return None
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The file is over the 50 MB limit")
    if not data:
        raise HTTPException(400, "The file is empty")
    return data


def image_mime(d):
    for sig, m in ((b"\x89PNG", "image/png"), (b"\xff\xd8", "image/jpeg"), (b"GIF8", "image/gif")):
        if d.startswith(sig):
            return m
    if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
        return "image/webp"
    raise ProviderError("input", "Use a PNG, JPEG, WebP or GIF image")


async def video_context(data):
    """Three sampled frames plus a transcript of the soundtrack."""
    frames, dur, has_audio = await media.frames(data)
    script = ""
    if has_audio:
        try:
            mp3, _ = await media.to_mp3(data)
            r, _ = await router.auto("stt", lambda p, m: p.stt(m, mp3, "audio/mpeg", "clip.mp3"))
            script = r.text
        except ProviderError as e:
            script = f"(no transcript: {e.message})"
    return frames, dur, script


async def execute(p, model, task, prompt, instruction, language, inp):
    """Yields text pieces, then one Result."""
    if task in SYSTEM:
        system = "\n".join(x for x in (SYSTEM[task].format(language=language) if task == "translate" else SYSTEM[task], instruction) if x)
        async for x in p.stream(model, system, prompt):
            yield x
    elif task == "vision":
        async for x in p.stream(model, instruction, prompt or "Describe this image in detail.", [inp["image"]]):
            yield x
    elif task == "videosum":
        frames, dur, script = inp["video"]
        images = frames
        extra = ""
        if p.id == "ollama":   # small local vision models take one image at a time
            notes = []
            for f in frames:
                notes.append((await router.collect("vision", "", "Describe this image.", [f], first=(p.id, model)))[0])
            extra = "\nFrame descriptions:\n" + "\n".join(f"{i + 1}. {n}" for i, n in enumerate(notes))
            images, model = (), await router.pick("ollama", "text")
        ask = (f"These are {len(frames)} frames, in order, from a {dur:.0f}-second video.{extra}\nTranscript of its audio (may be empty):\n{script}\n\n"
               + (prompt or "Summarise what happens in the video, using both the frames and the transcript."))
        async for x in p.stream(model, instruction, ask, images):
            yield x
    elif task == "stt":
        mp3, secs = inp["audio"]
        r = await p.stt(model, mp3, "audio/mpeg", "audio.mp3")
        if secs is not None:
            r.units, r.unit_name = round(secs, 1), "seconds"
        if r.text:
            yield r.text
        r.text = ""
        yield r
    else:
        r = await getattr(p, task)(model, prompt)
        if task == "tts":
            r.units, r.unit_name = len(prompt), "characters"
        elif task == "imagegen":
            r.units, r.unit_name = 1, "image"
        yield r


@app.post("/api/run")
async def run(task: str = Form(), provider: str = Form(), model: str = Form(""), prompt: str = Form(""), instruction: str = Form(""),
              language: str = Form("Hindi"), group: str = Form(""), simulate: str = Form(""), fallback: bool = Form(True),
              media_url: str = Form(""), file: UploadFile | None = File(None)):
    if task not in TASK_CAP or provider not in router.providers:
        raise HTTPException(400, "Unknown task or provider")
    cap = TASK_CAP[task]
    data = await read_upload(file) or (stored(media_url).read_bytes() if media_url else None)
    if task in ("stt", "vision", "videosum") and not data:
        raise HTTPException(400, "Add a file first")
    if task not in ("stt", "vision", "videosum") and not prompt.strip():
        raise HTTPException(400, "Write a prompt first")

    async def events():
        send = lambda **k: json.dumps(k) + "\n"
        run_id, started, attempts, inp = uuid.uuid4().hex, time.time(), [], {}
        label = prompt or (file.filename if file else "")
        try:
            if task == "vision": inp["image"] = (data, image_mime(data))
            if task == "stt": inp["audio"] = await media.to_mp3(data)
            if task == "videosum":
                yield send(type="status", text="Reading frames and audio")
                inp["video"] = await video_context(data)
        except ProviderError as e:
            yield send(type="error", kind=e.kind, message=e.message, attempts=[])
            return
        async for pid, m in router.candidates(cap, (provider, model), fallback):
            p, t0, text, res = router.providers[pid], time.time(), "", Result()
            yield send(type="start", provider=pid, label=p.cfg["label"], model=m)
            try:
                if simulate and not attempts:
                    raise ProviderError(simulate, SIMULATED.get(simulate, "Simulated failure"))
                router.check(pid)
                m = m or await router.pick(pid, cap)
                if not m:
                    raise ProviderError("unsupported", f"{p.cfg['label']} has no model for this task")
                first = None
                async for x in execute(p, m, task, prompt, instruction, language, inp):
                    if isinstance(x, str):
                        first = first or time.time() - t0
                        text += x
                        yield send(type="delta", text=x)
                    else:
                        res = x
                if not text.strip() and not res.media:
                    raise ProviderError("error", "No speech was found" if task == "stt" else "The model returned an empty answer")
                usd, src = await router.cost(pid, m, res)
                out = dict(id=run_id, provider=pid, label=p.cfg["label"], model=m, text=text, note=res.note,
                           media=save_media(res) if res.media else "", mime=res.mime, latency=round(time.time() - t0, 2),
                           first_token=round(first, 2) if first and cap in ("text", "vision") else None,
                           tokens_in=res.tokens_in, tokens_out=res.tokens_out, units=res.units, unit_name=res.unit_name,
                           cost=usd, cost_source=src, attempts=attempts)
                log(run_id, group or run_id, task, label, 1, out)
                yield send(type="done", **out)
                return
            except ProviderError as e:
                err = e
            except Exception as e:   # one bad upstream reply must not break the portal
                traceback.print_exc()
                err = ProviderError("error", scrub(f"Unexpected reply ({type(e).__name__})"))
            attempts.append(dict(label=p.cfg["label"], model=m, kind=err.kind, message=err.message))
            yield send(type="failed", **attempts[-1])
        a = attempts[-1]
        log(run_id, group or run_id, task, label, 0, dict(id=run_id, label=attempts[0]["label"], model=model, error=a["message"], attempts=attempts,
                                                        latency=round(time.time() - started, 2)))
        yield send(type="error", kind=a["kind"], message=a["message"], attempts=attempts)
    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


def stored(url):
    f = MEDIA / Path(url).name
    if not f.is_file():
        raise HTTPException(404, "File not found")
    return f


@app.post("/api/summarise")
async def api_summarise(text: str = Form(""), limit: int = Form(100, ge=25, le=500), provider: str = Form(""), model: str = Form(""),
                        media_url: str = Form(""), kind: str = Form(""), file: UploadFile | None = File(None)):
    t0 = time.time()
    data = await read_upload(file) or (stored(media_url).read_bytes() if media_url else None)
    basis = ""
    try:
        if data and kind == "audio":
            mp3, _ = await media.to_mp3(data)
            r, who = await router.auto("stt", lambda p, m: p.stt(m, mp3, "audio/mpeg", "a.mp3"))
            text, basis = r.text, f"transcript by {who}"
        elif data and kind == "image":
            text, (_, who) = await router.collect("vision", "", "Describe this image in as much detail as you can.", [(data, image_mime(data))])
            basis = f"description by {who}"
        elif data and kind == "video":
            frames, dur, script = await video_context(data)
            notes = [(await router.collect("vision", "", "Describe this video frame in detail.", [f]))[0] for f in frames]
            text = f"A {dur:.0f}-second video.\n" + "\n".join(f"Frame {i + 1}: {n}" for i, n in enumerate(notes)) + f"\nSpoken words: {script}"
            basis = "sampled frames and transcript"
        if not text.strip():
            raise HTTPException(400, "There is nothing to summarise yet")
        first = None
        if provider and router.providers.get(provider) and router.providers[provider].configured and "text" in (await router.models(provider)).get(model, ()):
            first = (provider, model)
        out, _ = await summarise(text, limit, first)
    except ProviderError as e:
        raise HTTPException(502, e.message)
    out.update(basis=basis, latency=round(time.time() - t0, 2))
    rid = uuid.uuid4().hex
    log(rid, rid, "summarise", text[:300], 1, dict(out, id=rid, label="Summary"))
    return out


@app.get("/api/providers")
async def api_providers():
    async def one(pid, p):
        d = dict(id=pid, label=p.cfg["label"], group=p.cfg["group"], env=p.cfg.get("env"), configured=p.configured, models={}, error="",
                 caps=sorted(set(p.cfg.get("prefer") or {}) | set(p.cfg.get("models") or {})))   # known before a key is added
        try:
            for m, caps in sorted((await router.models(pid)).items()):
                for c in caps:
                    d["models"].setdefault(c, []).append(m)
            d["default"] = {c: await router.pick(pid, c) for c in d["models"]}
        except ProviderError as e:
            d["error"] = e.message
        except Exception as e:
            d["error"] = f"Could not read the model list ({type(e).__name__})"
        return d
    return {"providers": await asyncio.gather(*(one(i, p) for i, p in router.providers.items())), "task_cap": TASK_CAP}


@app.get("/api/route")
async def route(task: str, by: str):
    """Automatic routing: cheapest by list price, fastest by measured latency (else the configured order)."""
    cap, opts = TASK_CAP.get(task), []
    if not cap:
        raise HTTPException(400, "Unknown task")
    async def add(pid):
        try:
            for m, caps in (await router.models(pid)).items():
                if cap in caps: opts.append((pid, m))
        except Exception: pass
    await asyncio.gather(*(add(p) for p in router.CFG["fallback"][cap]))
    if not opts:
        raise HTTPException(404, "No configured provider supports this task")
    if by == "cheapest":
        priced = []
        for pid, m in opts:
            pr = await router.token_price(pid, m)
            if pr: priced.append((sum(pr), m != await router.pick(pid, cap), pid, m))
        if priced:
            s, _, pid, m = min(priced)
            return dict(provider=pid, model=m, why="no charge" if not s else f"lowest list price, ${s / 2 * 1e6:.2f} per 1M tokens on average")
    else:
        seen = {}
        for (d,) in db.execute("SELECT data FROM runs WHERE ok=1 AND task=? ORDER BY at DESC LIMIT 200", (task,)):
            d = json.loads(d)
            if (d.get("provider"), d.get("model")) in opts: seen.setdefault((d["provider"], d["model"]), []).append(d["latency"])
        if seen:
            k = min(seen, key=lambda x: statistics.median(seen[x]))
            return dict(provider=k[0], model=k[1], why=f"fastest so far, median {statistics.median(seen[k]):.1f} s over {len(seen[k])} run(s)")
    async for pid, m in router.candidates(cap):
        return dict(provider=pid, model=m, why="first in the configured order; no measurements yet")


@app.get("/api/history")
def history():
    rows = db.execute("SELECT grp,at,task,prompt,ok,data FROM runs ORDER BY at DESC LIMIT 150").fetchall()
    return [dict(group=g, at=a, task=t, prompt=p, ok=bool(o), **{"data": json.loads(d)}) for g, a, t, p, o, d in rows]


@app.delete("/api/history")
def clear():
    db.execute("DELETE FROM runs"); db.commit()
    for f in MEDIA.iterdir(): f.unlink()
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True, "configured": [i for i, p in router.providers.items() if p.configured]}


app.mount("/media", StaticFiles(directory=MEDIA), name="media")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-store"})
