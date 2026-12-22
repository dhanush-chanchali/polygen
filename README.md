# PolyGen: one portal, every model

One web portal for text, audio, image and video models from 12 AI providers. Pick any provider and model, compare up to eight side by side, and summarise any input or output to a chosen word count.

## Run it

Needs Python 3.11 or newer (3.14 or older for offline speech to text).

```sh
./start.sh              # first run installs everything
open http://localhost:8100
```

Put your keys in `.env` (created from `.env.example` on first run). The server re-reads it, so after adding a key just press **Check again** on the Providers page. Providers without a key show as "Not configured" and the portal keeps working.

Optional, for text and image understanding without any key: install [Ollama](https://ollama.com), then `ollama pull llama3.2:3b` and `ollama pull moondream`.

## Provider and modality support

| Provider | Text | Speech to text | Text to speech | Image understanding | Image generation | Video generation | Model list |
|---|---|---|---|---|---|---|---|
| Groq | Yes | Yes | Yes | Yes | | | API |
| OpenAI | Yes | Yes | Yes | Yes | Yes | | API |
| Anthropic | Yes | | | Yes | | | API |
| Google Gemini | Yes | Yes | Yes | Yes | Yes (paid) | Yes (paid) | API |
| xAI | Yes | | | Yes | Yes | Yes | API |
| Mistral | Yes | Yes | | Yes | | | API |
| Cohere | Yes | | | Yes | | | API |
| DeepSeek | Yes | | | | | | API |
| OpenRouter | Yes | | | Yes | Yes | | API |
| Hugging Face | Yes | Yes | | Yes | Yes | | API for chat, config for media |
| ElevenLabs | | Yes | Yes | | | | API for speech, config for transcription |
| Runway | | | | | | Yes | Config |
| *Extras without a key* | | | | | | | |
| Ollama (this laptop) | Yes | | | Yes | | | API |
| Local tools (this laptop) | | Yes | Yes (macOS) | | | Slideshow only | Config |
| Pollinations | | | | | Yes, 1 image per 45 s | | Config |

**Summarise a clip** works with every image-understanding model: ffmpeg samples three frames, the soundtrack is transcribed, and the model gets both.

The local "storyboard-slideshow" is not a video model. It animates generated images and adds narration, and says so in its result. If no image service answers, it uses narrated text cards.

## How it works

```
browser -> FastAPI (app/main.py) -> router (app/router.py) -> one adapter per provider (app/providers/)
```

- **Adapters.** Each provider is one class with the same methods: `models`, `stream`, `stt`, `tts`, `imagegen`, `videogen`. Providers that follow the OpenAI format share `app/compat.py`.
- **Adding a provider.** Add one file in `app/providers/` and one entry in `config.yaml`. The interface needs no change.
- **Model choice.** Model lists come from each provider's API, are cached for 10 minutes, and are sorted by what each model can do. The portal offers only models that support the selected task.
- **Failure handling.** Rate limits, timeouts, missing keys, rejected keys and empty credit are recognised. A limit that clears within 8 seconds is retried once. Otherwise the router tries the next configured provider in the `fallback` list in `config.yaml`. The result shows what failed, why, and which model answered. "Test a failure" in the portal simulates one.
- **Automatic routing.** "Cheapest" uses list prices. "Fastest" uses the median latency measured in this portal's own history.
- **Word limit.** The model is asked for the target, the words are counted, and it is asked to correct a draft that misses, up to four drafts. If a draft is slightly long, whole sentences are removed. If the source is shorter than the limit, the target is lowered and the result says so, rather than padding with invented facts.
- **Metrics.** Latency, time to first words, tokens or units, and estimated cost. Token prices are OpenRouter's published list prices, so they are estimates. "n/a" means no price was available.
- **Key security.** Keys stay in `.env`, which git ignores. They are never sent to the browser, and are removed from error messages.
- **History.** Stored in `data/history.db`; generated files are in `data/media/`.

## Limits

- There is no login. The server listens on this computer only.
- Uploads are limited to 50 MB.
- Image and video generation costs credit at most providers.

## Tests

```sh
.venv/bin/python -m pytest -q tests
```

They check adapters against recorded reply shapes, so they need no keys. They do not replace a real call to each provider.
