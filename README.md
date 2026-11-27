# shotlabel

Screenshots that name themselves. A small daemon watches your screenshot folder and renames
each new capture to what it shows, so `Screenshot 2026-11-27 at 14.09.24.png` turns into
`Lisbon Flight Booking Confirmation.png` about two seconds later.

It runs offline with local OCR or a bundled vision model, and it can also call any
OpenAI-compatible endpoint if you have one and would rather use that. It's a CLI with a curses
settings screen, and it doesn't need an account or send telemetry.

```
~/Pictures/Screenshots/Screenshot from 2026-11-27 12-00-00.png
                    ↓  ~2s after it lands
~/Pictures/Screenshots/Lisbon Flight Booking Confirmation.png
```

It also keeps a local index of what each screenshot contained. Months later you can run
`shotlabel find turnstile` and get back the shot whose filename told you nothing.

## Contents

- [What it does](#what-it-does)
- [Install](#install)
- [Quick start](#quick-start)
- [Backends](#backends)
- [Using an API](#using-an-api)
- [Naming](#naming)
- [Searching](#searching)
- [TUI and first-run wizard](#tui-and-first-run-wizard)
- [Commands](#commands)
- [All options](#all-options)
- [Start at login](#start-at-login)
- [Privacy](#privacy)
- [Footprint](#footprint)
- [Troubleshooting](#troubleshooting)
- [Credits](#credits)

## What it does

1. Watches the folders you give it, polling every 800ms so it needs no inotify setup.
2. Waits for the file to stop growing. Two identical size reads in a row, then it reads the image.
3. Reads the screen: OCR, a local vision model, or a model behind an API you pick.
4. Builds a name from the caption plus your style rules (case, separators, word cap, an
   optional timestamp). The style is applied locally, so the model can't hand you a bad filename.
5. Renames the file. On a collision it appends ` (2)`, ` (3)`, and it records the change so
   `undo` works later.
6. Writes the caption and the text it read into the index, which is what makes the shot
   findable by content afterwards.

When a backend has nothing useful to give (empty screen, a 401, a model that replies with a
whole paragraph), it falls back to the next source instead of inventing a name.

## Install

One line, if you have `git`, `curl` and [`uv`](https://docs.astral.sh/uv/):

```sh
curl -fsSL https://raw.githubusercontent.com/Splayer0/shotlabel/main/install.sh | bash
```

It clones into `~/.local/share/shotlabel`, builds a venv with the OCR engine, links
`shotlabel` into `~/.local/bin` and writes a config to `~/.config/shotlabel/config`. Run it
again to update.

If you'd rather keep the code in your own tree:

```sh
git clone https://github.com/Splayer0/shotlabel ~/Projects/shotlabel
cd ~/Projects/shotlabel
./install.sh                # OCR engine, ~380MB venv
./install.sh --with-vlm     # plus llama.cpp and SmolVLM2-500M, ~580MB more, slow on CPU
```

No root, and nothing goes to system directories. The repo (or the clone it made for you), a
symlink, and one config file.

Three variables change where things land: `SHOTLABEL_HOME` for the clone target,
`SHOTLABEL_REPO` for a different git URL, `LLAMA_TAG` for the llama.cpp release.

## Quick start

```sh
shotlabel setup        # four questions: where shots land, name style, how to read them
shotlabel doctor       # checks backend, model files, key and watch dirs
shotlabel daemon       # start naming
```

Or skip the wizard:

```sh
shotlabel set WATCH_DIRS="$HOME/Pictures/Screenshots"
shotlabel set STYLE=kebab
shotlabel daemon
```

Then take a screenshot and give it a couple of seconds. If you want to see what it would do
before letting it touch anything:

```sh
shotlabel test ~/Pictures/Screenshots/Screenshot*.png
```

## Backends

Pick one with `BACKEND=`. They're interchangeable, and `test` plus `bench` will run them on
your own screenshots so you can decide before committing.

| backend | what it does | speed and RAM | needs |
|---|---|---|---|
| `ocr` (default) | reads the screen text, ranks the lines that look like a title | 3.5 to 5s, about 400MB peak | OCR venv |
| `vlm` | describes the pixels with a local vision model through llama.cpp | 12s for a 500M model, a minute or more for 2B on CPU | `--with-vlm` plus a model |
| `hybrid` | OCR, and only reaches for the VLM when there's no readable text | as above | both |
| `api` | sends the shot, or just its text, to any OpenAI-compatible endpoint | 1 to 4s, about 70MB | endpoint and key |

### Why OCR is the default

I measured these on a Kaby Lake-R laptop with 8 threads, on real 1920x1080 screenshots
of a code editor and a few web pages:

| engine | model | per shot | peak RAM | name it produced |
|---|---|---|---|---|
| VLM | SmolVLM-256M Q8 | 10-13s | 534MB | read the prompt back instead of the screen |
| VLM | SmolVLM2-500M Q8 | 10-17s | 930MB | vague, missed the app entirely |
| VLM | Qwen3-VL-2B IQ4_XS | 27-77s | 4.7-5.9GB | named the terminal, not the editor |
| OCR | PP-OCR with line ranking | 3.5-5s | 400MB | got the window title right |
| API | gemini-2.5-flash, vision mode | 1.7-4s | 70MB | got the window title and the app right |

Encode time is what hurts, not parameter count. A 2B model needed 5GB and most of a minute, a
500M model ran three times lighter and still took 12s to say something vague. Screenshots are
mostly text, and OCR reads text exactly. So the offline path OCRs the image and ranks the lines
by font size, position in the frame and string shape, with penalties for nav bars, code, prose
and stat counters.

If your machine has a real GPU, that trade flips. Point `BACKEND` at `api` or a bigger VLM and
it's a config change, nothing more.

## Using an API

Any OpenAI-compatible endpoint works: OpenAI, OpenRouter, Groq, Together, Mistral, Ollama,
LM Studio, vLLM, llama-server, or a gateway of your own.

```sh
shotlabel set BACKEND=api PROVIDER=openrouter    # fills API_BASE_URL and API_MODEL
shotlabel key --save                             # stores the key in ~/.config/shotlabel/env, 600
shotlabel doctor                                 # live call: URL, model, key, watch dirs
```

Presets: `openai` `openrouter` `groq` `together` `mistral` `deepseek` `ollama` `lmstudio`
`llamaserver`. For anything else set both values yourself:

```sh
shotlabel set API_BASE_URL=https://my-gateway.example.com/v1 API_MODEL=my-model
```

Explicit values beat the preset, which is handy when you want a provider's URL but a model it
doesn't list: `PROVIDER=openai API_MODEL=gpt-4o`.

Keys are looked up in this order, first hit wins:

1. the environment variable named by `API_KEY_ENV` (default `SHOTLABEL_API_KEY`)
2. `~/.config/shotlabel/env`, in `KEY=VALUE` form, mode 600, written by `shotlabel key --save`
3. `API_KEY` in the config file, in plain text

The env file exists because a daemon started at login has no interactive environment. A key
exported in your shell works when you run it by hand and 401s under `spawn-at-startup`.
`shotlabel key` tells you which source is winning, with the value masked, and `shotlabel config`
never prints a key at all. Setting `API_KEY` directly masks the echo and chmods the file to 600.

What leaves your machine depends on `API_MODE`:

- `vision` (default) downscales the shot to `API_MAX_SIDE` (1024) and uploads it.
- `text` OCRs locally and uploads only the words. Cheaper, works with text-only models, and the
  pixels stay put. Slightly slower, because the OCR still runs.

## Naming

`STYLE=` picks the shape. Same caption every time, "Lisbon Flight Booking Confirmation":

```
title       Lisbon Flight Booking Confirmation.png
sentence    Lisbon flight booking confirmation.png
kebab       lisbon-flight-booking-confirmation.png
snake       lisbon_flight_booking_confirmation.png
camel       LisbonFlightBookingConfirmation.png
lower       lisbon flight booking confirmation.png
date-first  2026-11-27 Lisbon Flight Booking Confirmation.png
date-last   Lisbon Flight Booking Confirmation 2026-11-27.png
date-only   2026-11-27.png
```

`MAX_WORDS` caps the length (6 by default). `DATE_PREFIX=1` puts the timestamp in front of any
style. `STAMP_FORMAT` controls what that timestamp looks like:

```
date          2026-11-27
datetime      2026-11-27 14-05
datetime-sec  2026-11-27 14-05-33
time          14-05-33
compact       20261127-140533
iso           2026-11-27T14-05-33
```

Anything else is handed to [`strftime`](https://strftime.org/), so `%d.%m.%Y` works too.

Styles apply after the model answers. Changing them never re-asks the model, and a model that
ignores "title case" can't produce a bad filename. With `PROTECT_EXISTING=1` (the default) your
own filenames are left alone; only files that still look auto-generated get renamed.

## Searching

Every rename appends one line to `~/.local/state/shotlabel/index.jsonl`:

```json
{"ts":1795768767,"path":"…/X Home Feed Video Post.png",
 "old":"…/Screenshot from 2026-11-27 14-19-02.png",
 "title":"X Home Feed Video Post","caption":"X Home Feed Video Post","text":""}
```

`caption` is what the model said. `text` holds the OCR lines when the backend produces them.
Neither fits in a filename, which is the point.

```sh
shotlabel find turnstile              # every word must appear, case-insensitive
shotlabel find lisbon flight --limit=5
shotlabel find webhook --json         # for scripts
shotlabel index ~/Downloads           # cover old files, filenames only, no model calls
```

It's plain JSONL. No database, no server, nothing leaves the machine. `undo` removes the record
and remembers the path so the watcher doesn't rename it straight back.

## TUI and first-run wizard

```sh
shotlabel tui      # edit every setting, run checks, toggle the daemon
shotlabel setup    # the wizard, also what runs on first start
```

```
 shotlabel backend=api  names=title  endpoint=https://…/v1                    daemon: running
  Engine  API  Naming  Watching  Performance  Actions
  Style                         title
  Max words                     6
  Date/time part                date
  Timestamp in front            off
  Leave real names alone        on
  what each style produces
  title       Lisbon Flight Booking Confirmation.png
  kebab       lisbon-flight-booking-confirmation.png
  …
 preview [api (gemini-2.5-flash)]: Screenshot from …  →  Lisbon Flight Booking Confirmation.png
↑↓ move   ←→ section   enter edit/cycle   s save   d revert   r doctor   t test   x daemon   q quit
```

It's plain `curses`, so there's no extra dependency. Enums cycle, numbers get validated, the key
field is masked and typed blind, watch dirs take a space-separated list. The style and timestamp
pickers show a real example next to each option, generated from your current settings, so you
don't have to guess what `camel` does. The Actions section runs the same code as the CLI.

## Commands

| command | does |
|---|---|
| `shotlabel daemon` | watch the configured dirs and rename new screenshots |
| `shotlabel test FILE` | show the caption and resulting name, change nothing |
| `shotlabel once FILE…` | name these files now |
| `shotlabel tidy [DIR]` | go back and name older unnamed screenshots |
| `shotlabel undo [N]` | put the previous name back, and stop the watcher redoing it |
| `shotlabel history` | every rename, oldest first |
| `shotlabel find WORDS…` | search the index (`--limit`, `--json`) |
| `shotlabel index [DIR…]` | add existing files to the index |
| `shotlabel bench FILE…` | time each installed backend on these files |
| `shotlabel config` | effective settings, secrets masked |
| `shotlabel doctor` | check backend, model files, key, endpoint, watch dirs |
| `shotlabel key [--save]` | which API key is in use, and persist it to the env file |
| `shotlabel set KEY=VALUE…` | validated config writing, understands `PROVIDER=…` |
| `shotlabel tui` | settings editor with live previews and actions |
| `shotlabel setup` | guided first-run wizard |
| `shotlabel version` | version |

## All options

Everything lives in `~/.config/shotlabel/config` and every key is optional. `shotlabel set
KEY=VALUE` writes it for you, `shotlabel config` prints what's in effect.

| key | default | meaning |
|---|---|---|
| `WATCH_DIRS` | `~/Pictures/Screenshots` | dirs to watch, space separated, quoted |
| `BACKEND` | `ocr` | `ocr`, `vlm`, `hybrid` or `api` |
| `STYLE` | `title` | naming style, see [Naming](#naming) |
| `MAX_WORDS` | `6` | cap on words taken from the caption |
| `STAMP_FORMAT` | `date` | timestamp shape, or a `strftime` pattern |
| `DATE_PREFIX` | `0` | force the timestamp in front of any style |
| `PROTECT_EXISTING` | `1` | only rename files that still look auto-named |
| `UNNAMED_GLOB` | `^(Screenshot\|Screenshot from\|screen\|IMG_\|image (\|Untitled\|Screenshot_)` | what counts as auto-named, a regex on the stem |
| `EXTS` | `png jpg jpeg webp` | file types considered |
| `POLL_MS` | `800` | watch interval in ms |
| `SKIP_BELOW_BYTES` | `2000` | ignore blank or broken captures |
| `SETTLE_MS` | `400` | extra wait after the size stops changing |
| `OCR_MAX_SIDE` | `1600` | longest edge fed to OCR, below about 1200 it starts misreading |
| `THREADS` | `4` | OCR threads |
| `PROVIDER` | none | preset shortcut for the API backend |
| `API_BASE_URL` | none | e.g. `https://api.openai.com/v1` |
| `API_MODEL` | none | e.g. `gemini-2.5-flash` |
| `API_MODE` | `vision` | `vision` uploads the image, `text` uploads OCR output only |
| `API_KEY` | none | plain-text key, prefer `API_KEY_ENV` or the env file |
| `API_KEY_ENV` | `SHOTLABEL_API_KEY` | variable the key is read from |
| `API_TIMEOUT` | `60` | seconds |
| `API_MAX_SIDE` | `1024` | longest edge uploaded |
| `API_USER_AGENT` | none | override if a WAF doesn't like the default one |
| `IMG_MAX_SIDE` | `768` | longest edge sent to a local VLM |
| `MODEL_PATH` / `MMPROJ_PATH` | repo `models/` | local vision model files for `BACKEND=vlm` |
| `LLAMA_BIN` | repo `engine/` | llama.cpp binary |

A config from a pre-rename install is migrated automatically the first time you run it.

## Start at login

niri, in `~/.config/niri/config.kdl`:

```kdl
spawn-at-startup "/home/you/.local/bin/shotlabel" "daemon"
```

systemd user unit at `~/.config/systemd/user/shotlabel.service`:

```ini
[Unit]
Description=shotlabel, names screenshots as they land

[Service]
ExecStart=%h/.local/bin/shotlabel daemon
Restart=on-failure

[Install]
WantedBy=default.target
```

```sh
systemctl --user enable --now shotlabel
```

For runit there's a ready unit at `conf/runit/shotlabel/run`.

## Privacy

By default the image is read locally and nothing is uploaded. That changes the moment you set
`BACKEND=api`: with `API_MODE=vision` every screenshot goes to the endpoint you configured. If
you only want the words to leave, use `API_MODE=text`. Staying on `ocr` or `vlm` keeps
everything on disk.

Keys come from an environment variable or a 600-mode file. `shotlabel config` never prints one,
and `doctor` complains if the config is group or world readable while holding a key. The index
is a file in your state dir. There's no analytics, no license check, no call home.

## Footprint

Repo, config and index come to a few MB. The OCR venv is about 380MB, and you need it for
`ocr`, `hybrid`, `API_MODE=text` and the fallback path. `engine/` and `models/` only exist if
you ran `--with-vlm`, and they add another 580MB or so. Idle, the daemon sits around 70MB RSS,
scans the directory once every 800ms, and loads no model until a screenshot shows up.

## Troubleshooting

Start with `shotlabel doctor`. It checks the backend, model files, OCR engine, key source, makes
a live call to your endpoint and confirms the watch dirs exist.

- `the offline OCR backend needs the venv` means rapidocr isn't installed. Run `./install.sh`,
  or switch to `BACKEND=api`.
- `HTTP 403 … error code: 1010` is a Cloudflare-fronted gateway rejecting Python's default
  User-Agent. Your key is probably fine. Set `API_USER_AGENT` to something it accepts.
- `HTTP 404` usually means `API_BASE_URL` is missing the `/v1` part, or `API_MODEL` doesn't
  exist at that provider.
- Nothing gets renamed when the file doesn't look auto-generated (`Screenshot…`, `IMG_…`,
  `Untitled…`) or is smaller than `SKIP_BELOW_BYTES`. That's `PROTECT_EXISTING` doing its job.
- `undo` puts a name back and the watcher leaves it alone afterwards. Intended. Use `once` if
  you want it renamed again.
- The first name after a reboot takes a bit longer, because the OCR engine loads on first use.

## Credits

The idea came from [Snaptitle](https://snaptitle.app/), a paid macOS app that names screenshots
with Apple Intelligence on device. This is the Linux CLI version of it, with the model swappable
instead of fixed.

Offline OCR is [RapidOCR](https://github.com/RapidAI/RapidOCR) running PP-OCR through ONNX.
Local vision models run on [llama.cpp](https://github.com/ggml-org/llama.cpp). Those two are the
whole dependency list.

MIT licensed, see [LICENSE](LICENSE).
