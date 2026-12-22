"""Loads the adapters, picks models, and falls back when a provider fails."""
import asyncio, importlib, re, time
import httpx, yaml
from .base import ROOT, ProviderError, Result

CFG = yaml.safe_load((ROOT / "config.yaml").read_text())
client = httpx.AsyncClient(limits=httpx.Limits(max_connections=60))
providers = {pid: importlib.import_module(f"app.providers.{c['adapter']}").Adapter(pid, c, client)
             for pid, c in CFG["providers"].items()}
_models, _prices, _locks = {}, {}, {}


async def models(pid, refresh=False):
    p = providers[pid]
    if not p.configured:
        return {}
    async with _locks.setdefault(pid, asyncio.Lock()):
        hit = _models.get(pid)
        if hit and hit[0] == p.key and time.time() - hit[1] < 600 and not refresh:
            return hit[2]
        m = await p.models()
        _models[pid] = (p.key, time.time(), m)
        return m


async def pick(pid, cap):
    """The provider's preferred model for a capability."""
    ids = [m for m, c in (await models(pid)).items() if cap in c]
    for pat in (providers[pid].cfg.get("prefer") or {}).get(cap, []):
        for m in sorted(ids, key=lambda x: (len(x), x)):
            if re.search(pat, m, re.I):
                return m
    return ids[0] if ids else None


async def candidates(cap, first=None, fallback=True):
    """(provider, model) pairs to try, in order: the user's choice, then the configured fallback list."""
    if first:
        yield first
    if fallback:
        n = 0
        for pid in CFG["fallback"][cap]:
            if (first and pid == first[0]) or not providers[pid].configured:
                continue
            try:
                m = await pick(pid, cap)
            except ProviderError:
                continue
            if m:
                yield pid, m
                n += 1
                if n == 4:
                    return
        if first and not n and providers[first[0]].configured:
            try:
                others = [m for m, c in (await models(first[0])).items() if cap in c and m != first[1]]
            except ProviderError:
                others = []
            if others:
                yield first[0], others[0]


def check(pid):
    p = providers[pid]
    if not p.configured:
        raise ProviderError("missing_key", f"{p.cfg['label']} is not configured. Add {p.cfg.get('env')} to .env.")
    return p


async def auto(cap, call, first=None):
    """Run a non-streaming call on the first provider that works."""
    last = ProviderError("missing_key", f"No configured provider can do this ({cap})")
    async for pid, m in candidates(cap, first):
        try:
            return await call(check(pid), m), f"{providers[pid].cfg['label']} / {m}"
        except ProviderError as e:
            last = e
    raise last


async def collect(cap, system, prompt, images=(), first=None):
    async def call(p, m):
        text, res = "", Result()
        async for x in p.stream(m, system, prompt, images):
            if isinstance(x, str): text += x
            else: res = x
        res.text = text.strip()
        if not res.text:
            raise ProviderError("error", "The model returned an empty answer")
        return res
    r, who = await auto(cap, call, first)
    return r.text, (r, who)


# Prices -------------------------------------------------------------------
def norm(i):
    i = re.sub(r"(-20\d{6}|-20\d\d-\d\d-\d\d|-latest)$", "", i.lower())
    return i.replace(".", "-")


async def load_prices():
    """OpenRouter publishes per-token list prices for most vendors without a key."""
    if _prices.get("at", 0) > time.time() - 3600:
        return
    _prices["at"] = time.time()
    try:
        data = (await client.get("https://openrouter.ai/api/v1/models", timeout=15)).json()["data"]
        _prices["m"] = {norm(m["id"]): (float(m["pricing"]["prompt"]), float(m["pricing"]["completion"])) for m in data}
    except Exception:
        _prices["at"] = time.time() - 3500
        _prices.setdefault("m", {})


async def token_price(pid, model):
    c = providers[pid].cfg
    if c.get("free"):
        return 0.0, 0.0
    if c.get("price_prefix") is None:
        return None
    await load_prices()
    p = _prices["m"].get(norm(f"{c['price_prefix']}/{model}" if c["price_prefix"] else model))
    return p if p and min(p) >= 0 else None


async def cost(pid, model, r):
    """(usd or None, where the price came from)"""
    c = providers[pid].cfg
    if c.get("free"):
        return 0.0, "no charge"
    fixed = (c.get("prices") or {}).get(model)
    if fixed and r.units is not None:
        if "per_hour" in fixed and r.unit_name == "seconds":
            return max(r.units, 10) / 3600 * fixed["per_hour"], "provider price list"
        if "per_mchar" in fixed and r.unit_name == "characters":
            return r.units / 1e6 * fixed["per_mchar"], "provider price list"
    p = await token_price(pid, model)
    if p and r.tokens_in is not None and r.tokens_out is not None and not r.media:
        return r.tokens_in * p[0] + r.tokens_out * p[1], "OpenRouter list price"
    return None, "no price available"
