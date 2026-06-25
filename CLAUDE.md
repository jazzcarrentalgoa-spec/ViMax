# CLAUDE.md

Guidance for AI assistants (and humans) working in this repository.

## What ViMax Is

ViMax is an **agentic video-generation framework**. It turns a natural-language
*idea*, a *script*, or a *novel* into a finished multi-shot video, end to end.
A central pipeline orchestrates a team of specialized LLM/MLLM "agents"
(screenwriter, storyboard artist, camera planner, reference-image selector,
etc.) plus pluggable image and video generation backends. The core problem the
system solves is **character/scene consistency across many shots** while still
producing long-form, audio-bound, professionally-paced video.

The package is named `autolongvideogeneration` in `pyproject.toml` but the
project/brand is **ViMax**.

## Tech Stack & Environment

- **Python 3.12** (required; see `pyproject.toml` `requires-python = ">=3.12"`).
- **uv** for dependency and environment management.
- **LangChain** (`langchain`, `langchain-openai`, `langchain-community`) for the
  chat-model abstraction (`init_chat_model`).
- **Pydantic v2** for all structured data (`interfaces/` + agent response models).
- **asyncio** throughout — the entire pipeline is async and heavily parallel.
- **moviepy** + **opencv** + **scenedetect** for video assembly/processing.
- **google-genai** / **openai** SDKs for the concrete generation backends.
- **faiss-cpu** + LangChain embeddings for RAG (used by the novel pipeline).
- **tenacity** for retries.

### Setup

```bash
# uv must be installed first: https://docs.astral.sh/uv/getting-started/installation/
uv sync
```

Note: `pyproject.toml` pins the default PyPI index to a Tsinghua mirror and
sources `torch`/`torchaudio` from the PyTorch CUDA 12.8 index. Supported OSes are
Linux and Windows.

## How to Run

There are two main entry points at the repo root. Each one has the input
(`idea`/`script`), `user_requirement`, and `style` hard-coded near the top of the
file — **edit those strings in place** to change what gets generated.

```bash
# Idea -> full multi-scene video
uv run python main_idea2video.py     # uses configs/idea2video.yaml

# Script -> single-scene video
uv run python main_script2video.py   # uses configs/script2video.yaml
```

Each entry point calls `Pipeline.init_from_config(config_path=...)` then
`await pipeline(idea/script=..., user_requirement=..., style=...)`.

## Configuration

Configs live in `configs/*.yaml`. Every config has three backend sections plus a
working directory:

```yaml
chat_model:          # an LLM, resolved via langchain.init_chat_model
  init_args: { model, model_provider, api_key, base_url }
  max_requests_per_minute: 500   # optional rate limits
  max_requests_per_day: 2000
image_generator:     # instantiated by class_path (see tools/)
  class_path: tools.ImageGeneratorNanobananaGoogleAPI
  init_args: { api_key: ... }
  max_requests_per_minute: 10
video_generator:
  class_path: tools.VideoGeneratorVeoGoogleAPI
  init_args: { api_key: ... }
working_dir: .working_dir/idea2video
```

Variants exist per backend: `*_minimax.yaml` (MiniMax chat provider),
`*_omni_yunwu.yaml` (Yunwu Omni/Nanobanana backends). **API keys are left blank
in the committed configs** — fill them in locally; do not commit secrets.

### Backend wiring (`tools/render_backend.py`)

`RenderBackend.from_config(config)` reads the `image_generator`/`video_generator`
sections, dynamically imports the class named in `class_path`, passes
`init_args`, and injects a `RateLimiter` when rate-limit keys are present. To add
a new backend, write a class that satisfies the `tools/protocols.py` protocols
(`generate_single_image` / `generate_single_video`), export it from
`tools/__init__.py`, and reference it by `class_path` in a config.

### Provider presets (`utils/provider_presets.py`)

`resolve_chat_model_config()` lets a config name a provider preset (currently
`minimax`) instead of spelling out `base_url`/`model`. It rewrites the provider
to the OpenAI-compatible interface, fills `base_url`, sources the API key from an
env var (e.g. `MINIMAX_API_KEY`) when absent, applies a default model, and clamps
`temperature`. Unknown providers pass through unchanged.

## Architecture & Directory Map

```
main_idea2video.py / main_script2video.py   # entry points (edit inputs here)
configs/        # YAML backend + working_dir configs (one per backend combo)
pipelines/      # orchestrators that drive the agents end-to-end
agents/         # one file per specialized agent (prompt + class)
tools/          # pluggable image/video/rerank backends + protocols + factory
interfaces/     # Pydantic data models passed between agents
utils/          # rate limiting, retries, image/video IO, provider presets, timer
tests/          # unittest-based tests (offline, mocked)
assets/         # README images
promo_assets/   # committed source photos for specific promo runs (e.g. dinner_cruise/)
readme.md / README_ZH.md / Communication.md   # docs (EN/ZH README + community QR codes)
```

Note: `promo_assets/` holds checked-in *input* photos for a particular
generation job (the current `main_idea2video.py` is wired to a Goa dinner-cruise
promo). These are real committed assets — distinct from the gitignored
`working_dir`/`.working_dir/` *output* artifacts.

### Pipelines (`pipelines/`)

- **`script2video_pipeline.py`** — the core engine. Given one scene's script it:
  extracts characters → generates 3-view character portraits → designs a
  storyboard (shot list) → decomposes each shot into a detailed visual
  description → builds a **camera tree** → generates first/last frames per camera
  (selecting reference images for consistency) → generates per-shot video →
  concatenates into `final_video.mp4`. Frame/shot dependencies are coordinated
  with `asyncio.Event`s (`frame_events`, `shot_desc_events`,
  `character_portrait_events`) so independent work runs in parallel while
  dependent work waits.
- **`idea2video_pipeline.py`** — wraps Script2Video: develops a story from an
  idea, extracts characters once, writes a multi-scene script, then runs
  `Script2VideoPipeline` per scene and concatenates the scene videos.
- **`novel2movie_pipeline.py`** — **NOT IMPLEMENTED YET** (file is marked TODO).
  RAG-based long-form path: compress novel → extract events/scenes → plan global
  info → render. Don't assume it works end-to-end.
- **`idea2video_pipeline_deprecated.py`** — legacy; ignore.

### Agents (`agents/`)

Each agent is a thin class wrapping one or more model handles. The dominant
pattern (see `agents/screenwriter.py` as the canonical example):

- Prompt templates are **module-level string constants** named
  `system_prompt_template_<task>` / `human_prompt_template_<task>`.
- The class takes `chat_model` and/or `image_generator`/`video_generator` in
  `__init__` and stores them directly.
- Each capability is an `async def` that builds `[("system", ...), ("human",
  ...)]` messages and calls `await self.chat_model.ainvoke(messages)`.
- **Structured output** uses `PydanticOutputParser`: define a local/​module
  `BaseModel` response class, inject `parser.get_format_instructions()` into the
  system prompt as `{format_instructions}`, then `parser.parse(response.content)`.
- Some agents use `tenacity` `@retry` and accept a `retry_timeout` argument.

Current agents: `Screenwriter`, `CharacterExtractor`,
`CharacterPortraitsGenerator`, `StoryboardArtist`, `CameraImageGenerator`,
`ReferenceImageSelector` (all exported from `agents/__init__.py`), plus
novel-path agents (`NovelCompressor`, `EventExtractor`, `SceneExtractor`,
`GlobalInformationPlanner`, `ScriptPlanner`, `ScriptEnhancer`,
`BestImageSelector`) that are not yet re-exported.

### Tools (`tools/`)

Concrete generation backends, one class per file, named
`<Kind>Generator<Model><Provider>API`. `protocols.py` defines the
duck-typed `ImageGenerator`/`VideoGenerator` `Protocol`s; backends comply by
having `generate_single_image` / `generate_single_video` (no inheritance
needed). Backends return `ImageOutput`/`VideoOutput` (see interfaces) and accept
an optional `rate_limiter`. Note `VideoGeneratorOminiYunwuAPI` is an intentional
alias of `VideoGeneratorOmniYunwuAPI` kept for backward compatibility.

### Interfaces (`interfaces/`)

Pydantic models exchanged between stages: `CharacterInScene` /
`CharacterInEvent` / `CharacterInNovel`, `EnvironmentInScene` (slugline +
setting description, in `environment.py`), `Scene`, `Event`, `Camera`, `Frame`,
`ShotBriefDescription` / `ShotDescription`, and the IO wrappers `ImageOutput`
(formats: `b64`/`url`/`pil`/`np`) and `VideoOutput` (formats: `url`/`bytes`).
`ImageOutput.save(path)` / `VideoOutput.save(path)` dispatch to a
`save_<fmt>` method. Field `description`/`examples` metadata in these models is
significant — it feeds LLM format instructions, so keep it accurate. Note
`EnvironmentInScene` is defined but **not yet re-exported** from
`interfaces/__init__.py` — import it from `interfaces.environment` directly.

### Utils (`utils/`)

`rate_limiter.py` (async per-minute/per-day limiter), `retry.py` (`after_func`
logging hook for tenacity), `image.py`/`video.py` (download + base64 helpers),
`provider_presets.py`, `timer.py`.

## Key Conventions

- **Resumability via the working directory.** Almost every pipeline step follows
  *"if the output file already exists, load and skip; otherwise compute and
  save."* Outputs are cached as JSON / PNG / MP4 under `working_dir`
  (`characters.json`, `storyboard.json`, `shots/<idx>/...`, `final_video.mp4`,
  etc.). To force regeneration, delete the relevant file/dir under `working_dir`.
  Preserve this pattern when adding steps.
- **Everything is async.** New model-calling code should be `async` and use
  `asyncio.gather` / `as_completed` for parallelism, coordinating cross-task
  dependencies with `asyncio.Event` like the existing pipeline does.
- **Pydantic for all structured data**, including LLM outputs via
  `PydanticOutputParser`. Match the existing field-description style.
- **Character identifiers** appear in visual descriptions wrapped in angle
  brackets (e.g. `<Alice>`) and must match the extracted character list.
- **Progress is reported with emoji print statements** (🚀 loaded-from-cache,
  🔍 working, ✅/☑️ done, 🎬/🖼️ media). Follow the convention for visible steps.
- **`working_dir`, `.working_dir/`, `.test/`, `.venv`, `__pycache__`** are
  gitignored. Never commit generated artifacts or API keys.
- Some comments/log strings are in Chinese; both English and Chinese READMEs
  exist (`readme.md`, `README_ZH.md`). Keep both relevant when changing docs.

## Testing

Tests use the stdlib **`unittest`** framework and are designed to run **offline**
(model/network calls are mocked or guarded). Run them with:

```bash
uv run python -m unittest discover -s tests -v
# or a single module:
uv run python -m unittest tests.test_provider_presets -v
```

Existing coverage: provider presets, MiniMax config resolution / pipeline init,
Omni-Yunwu video generator, Novel2Movie init. When adding a feature that touches
config resolution or a backend, add a mocked unittest in the same style rather
than a test that hits a live API.

## Working in This Repo (for AI assistants)

- Prefer editing the input strings in `main_*.py` and the `configs/*.yaml` over
  changing pipeline internals when the user just wants different output.
- When adding a generation backend, implement the protocol, export it from
  `tools/__init__.py`, add a config that references it by `class_path`, and add a
  mocked test.
- When adding a pipeline stage, keep it async, cache its output under
  `working_dir` with the load-if-exists guard, and wire any cross-stage
  dependency through an `asyncio.Event`.
- Don't rely on `novel2movie_pipeline.py` being functional — it's a TODO.
- Keep secrets out of commits; the committed configs intentionally have empty
  `api_key` fields.
</content>
</invoke>
