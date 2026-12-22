const $ = s => document.querySelector(s);
const el = (t, props = {}, ...kids) => { const e = Object.assign(document.createElement(t), props); e.append(...kids.filter(k => k !== null && k !== undefined)); return e; };
const TASKS = {
  Text: [["chat", "Chat"], ["qa", "Question answering"], ["translate", "Translation"], ["code", "Code help"], ["custom", "Custom prompt"]],
  Audio: [["stt", "Speech to text"], ["tts", "Text to speech"]],
  Image: [["vision", "Image understanding"], ["imagegen", "Image generation"]],
  Video: [["videogen", "Video generation"], ["videosum", "Summarise a clip"]]};
const NEEDS = { stt: "audio", vision: "image", videosum: "video" };
const PROMPT = { chat: "Message", qa: "Question", translate: "Text to translate", code: "What do you need help with?", custom: "Prompt", tts: "Text to speak", vision: "Question about the image (optional)", imagegen: "Describe the image", videogen: "Describe the video", videosum: "What to focus on (optional)" };
const PATHS = { Text: "M5 6h14M5 12h14M5 18h9", Audio: "M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4", Image: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M15.5 9h.01", Video: "M3 6h12v12H3zM15 10.5l6-3.5v10l-6-3.5",
  x: "M7 7l10 10M17 7L7 17", up: "M12 16V5M7.5 9L12 4.5 16.5 9M5 19h14", go: "M5 12h14M13 6l6 6-6 6", theme: "M12 3a9 9 0 100 18zM12 3a9 9 0 010 18" };
const icon = n => { const t = document.createElement("template"); t.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[n]}"/></svg>`; return t.content.firstChild; };
const HUE = { Groq: "#c2410c", OpenAI: "#0f766e", Anthropic: "#a8502f", "Google Gemini": "#2563eb", xAI: "#52525b", Mistral: "#b45309", Cohere: "#3f6b52", DeepSeek: "#4338ca", OpenRouter: "#6d28d9", "Hugging Face": "#8a5a08", ElevenLabs: "#57534e", Runway: "#be185d", "Ollama (this laptop)": "#475569", "Local tools (this laptop)": "#0369a1", Pollinations: "#15803d" };
const hue = l => HUE[l] || "#2446d8";
const initials = l => ({ OpenAI: "OA", OpenRouter: "OR", "Hugging Face": "HF", ElevenLabs: "11", DeepSeek: "DS", xAI: "xA", "Google Gemini": "Ge" })[l] || l.slice(0, 2);
const mono = l => { const e = el("div", { className: "mono", ariaHidden: "true", textContent: initials(l) }); e.style.background = hue(l); return e; };
const top3 = (label, model) => el("div", { className: "top" }, mono(label), el("div", {}, el("h3", { textContent: label }), el("small", { textContent: model || "" })), el("div", { className: "tags" }));
const EMPTY = {
  chat: ["Ask once. See how every model answers.", ["Explain how rainbows form in about 150 words", "Plan a 3-day study schedule for a data structures exam", "Compare solar and wind power for a small village"]],
  qa: ["Get a direct answer, from one model or eight.", ["Why does ice float on water?", "What is the difference between TCP and UDP?", "How does a heat pump work?"]],
  translate: ["Translate, and compare the wording.", ["Good morning. When does the library open today?", "Please submit your project report before Friday evening.", "The train to Hyderabad is running twenty minutes late."]],
  code: ["Working code, compared side by side.", ["Write a Python function that checks whether a string is a palindrome", "Explain binary search with a JavaScript example", "Write SQL to find the second highest salary"]],
  custom: ["Your prompt, your rules.", ["Turn this into a table: apples 40, bananas 25, mangoes 60", "Write three subject lines for a college tech fest email"]],
  tts: ["Turn text into speech.", ["Welcome to PolyGen, one portal for every model.", "The next train to Hyderabad leaves from platform four."]],
  imagegen: ["Describe a picture and see it made.", ["A lighthouse on a cliff at dawn, soft mist, wide angle", "A paper-cut illustration of a honeybee in a garden", "A cutaway drawing of a small space station"]],
  videogen: ["Turn an idea into a video.", ["A day in the life of a honeybee", "A paper boat travelling down a rainy street"]],
  stt: ["Turn speech into text.", []], vision: ["Ask anything about an image.", []], videosum: ["Get the point of a clip without watching it.", []] };
let provs = [], cap = {}, modality = "Text", task = "chat", slots = [], file = null;

const limit = () => Math.min(500, Math.max(25, +$("#limitN").value || 100));
const usd = n => n == null ? "n/a" : n === 0 ? "$0" : n < 0.01 ? "$" + n.toFixed(6) : "$" + n.toFixed(4);
const fmt = n => n == null ? "n/a" : n.toLocaleString();
function rich(t) {
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return t.trim().split(/```(?:[\w+#-]*\n)?/).map((p, i) => i % 2 ? `<pre><code>${esc(p)}</code></pre>` :
    esc(p).replace(/`([^`\n]+)`/g, "<code>$1</code>").replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>").replace(/^#{1,4} (.+)$/gm, "<b>$1</b>").replace(/^(\s*)[*-] /gm, "$1• ")).join("");
}
function player(url, mime) {
  if (!url) return null;
  if (mime.startsWith("image")) return el("img", { src: url, alt: "Generated image" });
  return el(mime.startsWith("video") ? "video" : "audio", { src: url, controls: true });
}
const kindOf = m => m.startsWith("image") ? "image" : m.startsWith("video") ? "video" : "audio";
async function api(url, opt) {
  const r = await fetch(url, opt), j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof j.detail === "string" ? j.detail : j.detail?.[0]?.msg || "Request failed");
  return j;
}
const formData = o => { const f = new FormData(); for (const [k, v] of Object.entries(o)) if (v !== null && v !== undefined && v !== "") f.append(k, v); return f; };

// Model slots
const models = pid => provs.find(p => p.id === pid)?.models[cap[task]] || [];
const usable = () => provs.filter(p => p.configured && models(p.id).length);
const slotFor = pid => ({ p: pid, m: provs.find(x => x.id === pid)?.default?.[cap[task]] || models(pid)[0] || "" });
function resetSlots() { const u = usable(); slots = u.length ? [slotFor(u[0].id)] : [{ p: provs[0]?.id, m: "" }]; }
function drawSlots() {
  $("#slots").replaceChildren(...slots.map((s, i) => {
    const ps = el("select", { ariaLabel: `Provider ${i + 1}` }), ms = el("select", { ariaLabel: `Model ${i + 1}` });
    for (const g of [...new Set(provs.map(p => p.group))]) {
      const og = el("optgroup", { label: g });
      for (const p of provs.filter(p => p.group === g)) {
        const has = models(p.id).length;
        if (!has && (p.configured && !p.error || !p.caps.includes(cap[task]))) continue;   // offers only providers that do this task
        og.append(el("option", { value: p.id, textContent: p.label + (!p.configured ? " (Not configured)" : p.error ? " (unavailable)" : ""), selected: p.id === s.p }));
      }
      if (og.children.length) ps.append(og);
    }
    const list = models(s.p);
    ms.append(...(list.length ? list : [""]).map(m => el("option", { value: m, textContent: m || "No models to show", selected: m === s.m })));
    ps.onchange = () => { slots[i] = slotFor(ps.value); drawSlots(); };
    ms.onchange = () => { s.m = ms.value; };
    const x = el("button", { type: "button", className: "icon", ariaLabel: "Remove model", hidden: slots.length < 2, onclick: () => { slots.splice(i, 1); drawSlots(); } }, icon("x"));
    return el("div", { className: "slot" }, mono(provs.find(p => p.id === s.p)?.label || "?"), el("div", {}, ps, ms), x);
  }));
  $("#runLabel").textContent = slots.length > 1 ? `Compare ${slots.length} models` : "Run";
}
function addSlot() {
  const taken = new Set(slots.map(s => s.p + "|" + s.m)), fresh = usable().find(p => !slots.some(s => s.p === p.id));
  if (fresh) { slots.push(slotFor(fresh.id)); return true; }
  for (const p of usable()) for (const m of models(p.id)) if (!taken.has(p.id + "|" + m)) { slots.push({ p: p.id, m }); return true; }
  return false;
}
$("#add").onclick = () => { if (slots.length < 8 && !addSlot()) $("#why").textContent = "No other configured model supports this task."; drawSlots(); };
$("#three").onclick = () => { while (slots.length < 3 && addSlot()); $("#why").textContent = slots.length < 3 ? `Only ${slots.length} configured model(s) support this task.` : ""; drawSlots(); };
for (const [b, by] of [["#cheap", "cheapest"], ["#fast", "fastest"]]) $(b).onclick = async () => {
  try { const r = await api(`/api/route?task=${task}&by=${by}`); slots = [{ p: r.provider, m: r.model }]; drawSlots(); $("#why").textContent = `Picked automatically: ${r.why}.`; }
  catch (e) { $("#why").textContent = e.message; }
};

// Task form
function setTask(t) {
  task = t; file = null; $("#file").value = ""; $("#preview").replaceChildren(); $("#why").textContent = "";
  const need = NEEDS[t];
  $("#fileBox").hidden = !need; $("#rec").hidden = need !== "audio"; $("#file").accept = need ? need + "/*" + (need === "audio" ? ",video/*" : "") : "";
  $("#fileLabel").textContent = need ? `Drop ${need === "audio" ? "an audio" : need === "image" ? "an image" : "a video"} file or click to choose` : ""; $("#fileHint").textContent = "Up to 50 MB";
  $("#langBox").hidden = t !== "translate"; $("#insBox").hidden = ["stt", "tts", "imagegen", "videogen"].includes(t); $("#insBox").open = t === "custom";
  $("#prompt").parentElement.hidden = t === "stt"; $("#promptLabel").textContent = PROMPT[t] || "";
  resetSlots(); drawSlots(); counts(); if (!$("#results .card")) drawEmpty();
}
function setModality(m) {
  if (m !== modality) { $("#prompt").value = ""; for (const x of ["#results", "#versus", "#inputSummary"]) $(x).replaceChildren(); }   // past runs stay in History
  modality = m;
  $("#modality").replaceChildren(...Object.keys(TASKS).map(k => el("button", { type: "button", className: k === m ? "on" : "", ariaPressed: k === m, onclick: () => setModality(k) }, icon(k), k)));
  $("#task").replaceChildren(...TASKS[m].map(([v, l]) => el("option", { value: v, textContent: l })));
  setTask(TASKS[m][0][0]);
}
$("#task").onchange = e => setTask(e.target.value);
function drawEmpty() {
  const [title, ideas] = EMPTY[task];
  $("#results").replaceChildren(el("div", { className: "empty" }, comb(), el("div", {}, el("h2", { textContent: title }), el("p", { textContent: ideas.length ? "Write your own prompt, or start with one of these." : "Add a file, choose a model and press Run." })),
    el("div", { className: "ideas" }, ...ideas.map(t => el("button", { type: "button", onclick: () => { $("#prompt").value = t; counts(); $("#prompt").focus(); } }, t, icon("go"))))));
}
function comb() {   // every provider as a cell: coloured when it can do this task now
  const can = p => p.configured && models(p.id).length, n = provs.filter(can).length;
  const rest = `${n} of ${provs.length} providers can do this now. Choose one to start.`, cap2 = el("p", { className: "hint", textContent: rest, ariaLive: "polite" });
  const say = p => can(p) ? `${p.label}: ${models(p.id).length} model${models(p.id).length > 1 ? "s" : ""}` : !p.caps.includes(cap[task]) ? `${p.label} does not support this task` : !p.configured ? `${p.label} is not configured. Add ${p.env} to .env` : p.error ? `${p.label} is unavailable` : `${p.label} does not support this task`;
  const cells = provs.map((p, i) => { const b = el("button", { type: "button", className: "hex" + (can(p) ? " live" : ""), ariaLabel: say(p), textContent: initials(p.label) });
    b.style.setProperty("--h", hue(p.label)); b.style.animationDelay = i * 22 + "ms";
    b.onmouseenter = b.onfocus = () => cap2.textContent = say(p); b.onmouseleave = b.onblur = () => cap2.textContent = rest;
    b.onclick = () => { cap2.textContent = say(p); if (can(p)) { slots = [slotFor(p.id)]; drawSlots(); $("#prompt").focus(); } };
    return b; });
  const size = 5, rows = []; for (let i = 0; i < cells.length; i += size) rows.push(el("div", {}, ...cells.slice(i, i + size)));
  return el("div", { className: "comb" }, el("div", { className: "cells", role: "group", ariaLabel: "Providers" }, ...rows), cap2);
}
function counts() { const n = $("#prompt").value.trim().split(/\s+/).filter(Boolean).length; $("#count").textContent = n ? `${n} word${n === 1 ? "" : "s"}` : ""; }
$("#prompt").oninput = counts;
document.querySelectorAll(".dropicon").forEach(d => d.append(icon("up")));
document.querySelectorAll(".drop").forEach(d => { for (const t of ["dragenter", "dragover"]) d.addEventListener(t, () => d.classList.add("over")); for (const t of ["dragleave", "drop"]) d.addEventListener(t, () => d.classList.remove("over")); });
document.addEventListener("keydown", e => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !$("#studio").hidden && !$("#run").disabled) { e.preventDefault(); $("#form").requestSubmit(); } });
$("#theme").append(icon("theme"));
$("#theme").onclick = () => { const h = document.documentElement, dark = (h.dataset.theme || (matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light")) === "dark"; localStorage.theme = h.dataset.theme = dark ? "light" : "dark"; };
$("#ready").onclick = () => $("[data-v=providers]").click();
function setFile(f) { file = f; if (f) { $("#fileLabel").textContent = f.name; $("#fileHint").textContent = `${(f.size / 1048576).toFixed(1)} MB. Click to replace it`; } $("#preview").replaceChildren(f ? player(URL.createObjectURL(f), f.type || NEEDS[task] + "/") : ""); }
$("#file").onchange = e => setFile(e.target.files[0] || null);
function recorder(btn, done) {
  let r = null; const label = btn.textContent;
  btn.onclick = async () => {
    if (r) return r.stop();
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: true }), parts = [];
      r = new MediaRecorder(s); r.ondataavailable = e => parts.push(e.data);
      r.onstop = () => { s.getTracks().forEach(t => t.stop()); btn.textContent = label; btn.classList.remove("recording"); const type = r.mimeType.split(";")[0]; r = null; done(new File(parts, "recording." + (type.includes("mp4") ? "m4a" : "webm"), { type })); };
      r.start(); btn.textContent = "Stop recording"; btn.classList.add("recording");
    } catch { btn.textContent = "Microphone blocked. Allow it in the browser."; setTimeout(() => btn.textContent = label, 4000); }
  };
}
recorder($("#rec"), setFile);
const paint = () => $("#limit").style.setProperty("--p", ($("#limit").value - 25) / 4.75 + "%"); paint();
$("#limit").oninput = e => { $("#limitN").value = e.target.value; paint(); };
$("#limitN").onchange = () => { $("#limitN").value = $("#limit").value = limit(); paint(); };

// Summaries
const skeleton = () => el("div", { className: "sk" }, el("i"), el("i"), el("i"));
async function summarise(box, src) {
  box.replaceChildren(el("div", { className: "sum" }, el("b", { textContent: "Summarising" }), skeleton()));
  try {
    const s = await api("/api/summarise", { method: "POST", body: formData({ ...src, limit: limit() }) });
    box.replaceChildren(el("div", { className: "sum" }, el("b", { textContent: "Summary" }), s.text,
      el("small", { textContent: `${s.words} words, target ${s.target}${s.within ? " (within 10%)" : ""}. ${s.model ? "By " + s.model + ", " : ""}${s.latency} s${s.attempts > 1 ? `, ${s.attempts} drafts` : ""}.${s.basis ? " From " + s.basis + "." : ""} ${s.note || ""}` })));
    return s;
  } catch (e) { box.replaceChildren(el("div", { className: "bad", textContent: e.message })); }
}
$("#sumInput").onclick = () => summarise($("#inputSummary"), file ? { file, kind: NEEDS[task] } : { text: $("#prompt").value });

// Running
async function stream(params, on) {
  const r = await fetch("/api/run", { method: "POST", body: formData(params) });
  if (!r.ok) { const j = await r.json().catch(() => ({})); return on({ type: "error", message: j.detail || "Request failed", attempts: [] }); }
  const rd = r.body.getReader(), dec = new TextDecoder(); let buf = "", last;
  for (;;) {
    const { done, value } = await rd.read(); if (done) break;
    buf += dec.decode(value, { stream: true });
    const lines = buf.split("\n"); buf = lines.pop();
    for (const l of lines) if (l) on(last = JSON.parse(l));
  }
  return last;
}
const KIND = { rate_limit: "rate limit", timeout: "timeout", missing_key: "missing key", auth: "key rejected", credit: "no credit", unsupported: "not supported", error: "error", input: "problem with the file" };
const units = d => d.tokens_in != null || d.tokens_out != null ? `${fmt((d.tokens_in || 0) + (d.tokens_out || 0))} tokens` : d.units != null ? `${fmt(d.units)} ${d.unit_name}` : "n/a";
function metrics(d) {
  const item = (t, v, s) => el("div", {}, el("dt", { textContent: t }), el("dd", {}, v, s ? el("small", { textContent: s }) : null));
  const m = el("dl", { className: "metrics" }, item("Latency", d.latency + " s", d.first_token != null ? `first words ${d.first_token} s` : ""),
    item("Used", units(d), d.tokens_in != null ? `${fmt(d.tokens_in)} in, ${fmt(d.tokens_out)} out` : ""), item("Est. cost", usd(d.cost), d.cost_source));
  return m;
}
function fallbackNote(d) { return d.attempts?.length ? el("div", { className: "warn", textContent: d.attempts.map(a => `${a.label}${a.model ? " " + a.model : ""} failed (${KIND[a.kind] || a.kind}): ${a.message.replace(/\.$/, "")}.`).join(" ") + ` Answered by ${d.label} ${d.model} instead.` }) : null; }
function finish(card, d) {
  const sum = el("div"), src = d.text ? { text: d.text, provider: d.provider, model: d.model } : { media_url: d.media, kind: kindOf(d.mime) };
  const out = el("div", { className: "out" }); if (d.text) out.innerHTML = rich(d.text);
  card.replaceChildren(...[top3(d.label, d.model), fallbackNote(d), d.text ? out : null, player(d.media, d.mime || ""), d.note ? el("p", { className: "hint", textContent: d.note }) : null, metrics(d),
    el("div", { className: "row" }, el("button", { textContent: "Summarise", onclick: () => summarise(sum, src) }), d.text ? el("button", { textContent: "Copy", onclick: e => { navigator.clipboard.writeText(d.text); e.target.textContent = "Copied"; } }) : el("a", { className: "btn", href: d.media, download: "", textContent: "Download" })), sum].filter(Boolean));
}
async function runCard(card, params) {
  const head = el("div", {}, top3(provs.find(p => p.id === params.provider)?.label || "Starting", params.model)), wait = el("p", { className: "hint" }), out = el("div", { className: "out" }), warn = el("div");
  out.append(skeleton()); card.replaceChildren(head, warn, out, wait); let text = "", t0 = Date.now();
  const tick = setInterval(() => { wait.textContent = `${((Date.now() - t0) / 1000).toFixed(0)} s`; }, 500);
  let final = null;
  try {
    await stream(params, e => {
      if (e.type === "start") { head.replaceChildren(top3(e.label, e.model)); text = ""; out.replaceChildren(skeleton()); }
      else if (e.type === "delta") { text += e.text; out.textContent = text; out.classList.add("typing"); }
      else if (e.type === "failed") warn.append(el("div", { className: "warn", textContent: `${e.label} failed (${KIND[e.kind] || e.kind}): ${e.message}` }));
      else if (e.type === "done") { final = e; finish(card, e); }
      else if (e.type === "error") { wait.remove(); out.replaceChildren(el("div", { className: "bad", textContent: e.message })); }
    });
  } catch { wait.remove(); out.replaceChildren(el("div", { className: "bad", textContent: "The connection to the portal was lost. Check that the server is running." })); }
  clearInterval(tick); return final;
}
$("#form").onsubmit = async e => {
  e.preventDefault(); $("#run").disabled = true;
  const group = crypto.randomUUID?.() || String(Date.now()), cards = slots.map(() => el("article", { className: "card" }));
  $("#results").replaceChildren(...cards); $("#versus").replaceChildren();
  const done = await Promise.all(slots.map((s, i) => runCard(cards[i], { task, provider: s.p, model: s.m, prompt: $("#prompt").value, instruction: $("#insBox").hidden ? "" : $("#instruction").value, language: $("#language").value, group, simulate: $("#simulate").value, fallback: $("#fallback").checked, file })));
  const ok = done.map((d, i) => [d, cards[i]]).filter(x => x[0]);
  if (ok.length > 1) {
    const tag = (key, label) => { const v = ok.filter(x => x[0][key] != null); if (v.length < 2) return; const lo = Math.min(...v.map(x => x[0][key])); const w = v.filter(x => x[0][key] === lo); if (w.length < v.length) w.forEach(x => x[1].querySelector(".tags").append(el("span", { className: "tag", textContent: label }))); };
    tag("latency", "Fastest"); tag("cost", "Cheapest");
  }
  if (ok.length > 1) versus(ok.map(x => x[0]));
  $("#run").disabled = false;
};
function versus(rows) {
  rows = [...rows].sort((a, b) => a.latency - b.latency); const max = Math.max(...rows.map(r => r.latency));
  $("#versus").replaceChildren(el("div", { className: "wrap" }, el("table", {}, el("thead", {}, el("tr", {}, ...["Model", "Latency", "Used", "Est. cost"].map(t => el("th", { textContent: t })))),
    el("tbody", {}, ...rows.map((r, i) => { const bar = el("i"); bar.style.background = hue(r.label); bar.style.width = `${Math.max(1, r.latency / max * 100) * .72}%`;
      return el("tr", { className: i ? "" : "best" }, el("td", {}, el("div", { className: "name" }, mono(r.label), el("div", {}, r.label, el("small", { textContent: r.model })), i ? null : el("span", { className: "tag", textContent: "Fastest" }))), el("td", { className: "barcell" }, el("div", {}, bar, `${r.latency} s`)), el("td", { textContent: units(r) }), el("td", { textContent: usd(r.cost) })); })))));
}

// Workflow
const STAGES = [["Audio", "Speech to text", "Your recording becomes a transcript."], ["Text", "Summary", "The transcript is cut to your chosen length."], ["Image", "Image", "The summary becomes an illustration."], ["Video", "Video", "The summary becomes a short video."]];
$("#steps").replaceChildren(...STAGES.map(([ic, t, d]) => el("li", { className: "ghost" }, el("div", { className: "mark" }, icon(ic)), el("div", {}, el("h2", { textContent: t }), el("p", { textContent: d })))));
let flowFile = null;
$("#flowFile").onchange = e => { flowFile = e.target.files[0] || null; $("#flowName").textContent = flowFile?.name || "Choose an audio file"; };
recorder($("#flowRec"), f => { flowFile = f; $("#flowName").textContent = "Your recording is ready"; });
$("#flowRun").onclick = async () => {
  const list = $("#steps"); list.replaceChildren(); $("#flowRun").disabled = true;
  const step = t => { const c = el("article", { className: "card" }); list.append(el("li", {}, el("h2", {}, el("span", { className: "tag", textContent: list.children.length + 1 }), t), c)); return c; };
  const best = async (t, c, extra) => {
    task = t; const u = usable(); const s = u.length ? slotFor(u[0].id) : { p: provs[0].id, m: "" };
    return runCard(c, { task: t, provider: s.p, model: s.m, ...extra });
  };
  const keep = task;
  try {
    let text = $("#flowText").value.trim();
    if (flowFile) { const r = await best("stt", step("Speech to text"), { file: flowFile }); if (!r) return; text = r.text; }
    if (!text) { step("Speech to text").textContent = "Record speech, choose a file or type some text first."; return; }
    const s = await summarise(step("Summary"), { text }); if (!s) return;
    if (!await best("imagegen", step("Image"), { prompt: "An illustration of: " + s.text })) return;
    await best("videogen", step("Video"), { prompt: s.text });
  } finally { task = keep; $("#flowRun").disabled = false; }
};

// History and providers
async function drawHistory() {
  const rows = await api("/api/history"), groups = new Map(), names = Object.fromEntries([...Object.values(TASKS).flat(), ["summarise", "Summary"]]);
  rows.forEach(r => groups.set(r.group, [...(groups.get(r.group) || []), r]));
  $("#hist").replaceChildren(...(groups.size ? [...groups.values()].map(g => {
    const d = el("details", {}, el("summary", {}, el("span", { className: "tag", textContent: names[g[0].task] || g[0].task }), el("span", { className: "p", textContent: g[0].prompt || "(no prompt)" }), el("span", { className: "n", textContent: g.length > 1 ? `${g.length} models` : g[0].data.label || "" }), el("time", { textContent: new Date(g[0].at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) })));
    const box = el("div", { className: "grid" }); d.append(box);
    d.ontoggle = () => { if (d.open && !box.children.length) g.forEach(r => { const c = el("article", { className: "card" }); box.append(c);
      if (r.task === "summarise") c.append(el("div", { className: "sum", textContent: r.data.text }), el("p", { className: "hint", textContent: `${r.data.words} words, by ${r.data.model || "no model"}` }));
      else if (r.ok) finish(c, r.data); else c.append(el("h3", { textContent: r.data.label }), el("div", { className: "bad", textContent: r.data.error })); }); };
    return d;
  }) : [el("div", { className: "empty" }, el("div", {}, el("h2", { textContent: "No runs yet" }), el("p", { textContent: "Every run is saved here with its output and metrics." })))]));
}
$("#clear").onclick = async () => { if (confirm("Delete all history and generated files?")) { await api("/api/history", { method: "DELETE" }); drawHistory(); } };
function drawProviders() {
  const caps = [["text", "Text"], ["stt", "Speech to text"], ["tts", "Text to speech"], ["vision", "Image understanding"], ["imagegen", "Image generation"], ["videogen", "Video generation"]];
  const body = [];
  for (const g of [...new Set(provs.map(p => p.group))]) {
    body.push(el("tr", {}, el("th", { colSpan: 8, scope: "rowgroup", textContent: g })));
    for (const p of provs.filter(p => p.group === g)) body.push(el("tr", {}, el("td", {}, el("div", { className: "name" }, mono(p.label), p.label)),
      el("td", {}, el("div", { className: "status " + (p.error ? "err" : p.configured ? "ok" : ""), textContent: !p.configured ? "Not configured" : p.error ? "Unavailable" : "Ready" }), el("div", { className: "hint", textContent: p.error || (!p.configured ? p.env : "") })),
      ...caps.map(c => el("td", { className: "c", textContent: p.models[c[0]]?.length || (p.caps.includes(c[0]) && !p.configured ? "–" : ""), title: p.caps.includes(c[0]) && !p.configured ? "Supported once a key is added" : "" }))));
  }
  $("#prov").replaceChildren(el("div", { className: "wrap" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", { textContent: "Provider" }), el("th", { textContent: "Status" }), ...caps.map(c => el("th", { className: "c", textContent: c[1] })))), el("tbody", {}, ...body))),
    el("p", { className: "hint", textContent: "Numbers show how many models each provider offers for that task. A dash means it is supported once a key is added." }));
}
async function load() {
  const j = await api("/api/providers"); provs = j.providers; cap = j.task_cap;
  const n = provs.filter(p => p.configured && !p.error).length; $("#ready").textContent = `${n} of ${provs.length} providers ready`; $("#ready").classList.toggle("none", !n);
  drawProviders();
}
$("#refresh").onclick = async e => { e.target.disabled = true; await load(); resetSlots(); drawSlots(); e.target.disabled = false; };
$("#nav").onclick = e => { const v = e.target.dataset.v; if (!v) return; document.querySelectorAll(".view").forEach(x => x.hidden = x.id !== v); document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b === e.target)); if (v === "history") drawHistory(); };
load().then(() => setModality("Text")).catch(() => { $("#ready").textContent = "The server did not answer. Reload the page."; });
