# ForeAI — local golf swing coach for Uneekor

ForeAI watches the shot folder that Uneekor VIEW writes on your PC. When a shot is saved, ForeAI reads its numbers, uses fixed golf rules to pick the one thing most worth working on, and shows it right away. You can also ask questions about a shot, which a model running on your own PC answers. Nothing is sent to a cloud service.

It works with the Uneekor EYE MINI and EYE MINI LITE through Uneekor VIEW. You don't export anything or type shot numbers.

ForeAI is an independent project. It isn't affiliated with or endorsed by Uneekor.

## Screenshots

**Web version** (`python app.py`), with a 7 iron shot and the experimental strike height panel:

![ForeAI web version showing coaching, shot numbers, and the strike height panel for a 7 iron](docs/web-version.png)

**Desktop app** (`ForeAI.exe`), which has the same screens:

![ForeAI desktop app showing coaching, shot numbers, and the strike height panel](docs/desktop-app.png)

## Requirements

- Windows, with **Uneekor VIEW on the same PC** as ForeAI. VIEW saves shots to a folder on that PC, and ForeAI reads that folder.
- Python 3.10 or newer, for the browser version
- [Ollama for Windows](https://ollama.com/download) and a model, for example `qwen3:8b`. This is only for asking questions about a shot. Coaching works without it.

## Start

Double-click `start-foreai.bat`. It starts ForeAI and opens <http://127.0.0.1:8765>.

Or, in PowerShell from this folder:

```powershell
ollama pull qwen3:8b
python app.py
```

Keep Uneekor VIEW open. Hit a shot, and it appears in the **Recent shots** list within a few seconds.

Choose the club you're using in the **Setup** panel. Each new shot is labeled with that club.

## Desktop app (Go and Wails)

`desktop/` is the same app as a native Windows window, written in Go with [Wails](https://wails.io/). It uses the same React screens and JSON routes. It doesn't need Python, but it does need Uneekor VIEW, and Ollama if you want to ask questions.

To build it, install [Go](https://go.dev/dl/), then:

```powershell
cd desktop
powershell -ExecutionPolicy Bypass -File sync-frontend.ps1   # copies the React build from static/
go build -tags desktop,production -ldflags "-w -s -H windowsgui" -o build/bin/ForeAI.exe .
```

If you changed the interface, run `npm run build` in `frontend/` first. Feedback is saved to `%APPDATA%\ForeAI\feedback.jsonl`.

### Publishing a release

Push a version tag:

```powershell
git tag v0.3.0
git push origin v0.3.0
```

GitHub Actions tests and builds `ForeAI.exe`, then attaches it and its SHA-256 checksum to a **draft** release. Check the draft on the Releases page and press **Publish**. The exe isn't code-signed, so Windows SmartScreen may warn people the first time they run it.

## Coaching on or off

The **Coaching** choice in the Setup panel turns coaching on or off:

- **On:** each shot gets one thing to work on.
- **Off:** shots still show their numbers, marked "Coaching off". Test shots still record, without coaching.

The choice is remembered in the browser and kept by the server while it runs.

## How coaching works

ForeAI checks each shot for direction, contact, attack angle, launch, and spin, using limits for the club you hit. It coaches the one that is furthest outside its limits. If nothing is, it says the shot was good. The same numbers always give the same advice.

- **The limits are hand-chosen**, not fitted to your swing or taken from a study. They're in `foreai/diagnosis.py`, and `desktop/diagnosis.go` has the same ones.
- **It assumes a right-handed golfer.** Grip and swing path advice is the wrong way round for a left-hander.
- **It needs enough numbers:** launch or spin, plus one more, such as club speed or direction.

## Choosing a model

The model only answers the questions you type under a shot. Set it in the **Setup** panel, or with the `OLLAMA_MODEL` environment variable. The default is `qwen3:8b`.

The model has to fit in the graphics card's memory (VRAM). If it doesn't fit, Ollama splits it between the card and system memory, which is much slower.

| Model | Download | Use it when |
|---|---|---|
| `qwen3:8b` | about 5 GB | Default. Fits in an 8 GB GPU. |
| `qwen3:4b` | about 2.5 GB | Use this if `ollama ps` shows a CPU/GPU split on `qwen3:8b`. |
| `qwen3-coder:30b` | about 18 GB | Needs much more VRAM and RAM than most PCs have. Slow on an 8 GB GPU. |

To check how a model is running, ask a question about a shot, then run:

```powershell
ollama ps
```

- **`100% GPU`** means the whole model is on the card, which is what you want.
- **`CPU/GPU` split** means part of it is in system memory. Try a smaller model.

On an 8 GB card, a large context window can push the model out of the GPU. If `ollama ps` shows a split, set a smaller context before starting Ollama. Questions need only a short prompt:

```powershell
setx OLLAMA_CONTEXT_LENGTH 4096
```

Then quit Ollama from the system tray and start it again.

ForeAI turns off the model's "thinking" step and removes any leftover thinking text before reading the answer. Close other GPU-heavy programs, such as games and video editors, while you're asking questions.

## How shots are read

VIEW saves each shot as a folder under:

```
%USERPROFILE%\AppData\LocalLow\UNEEKOR\VIEW\ShotData\<shot number>\
```

ForeAI reads `shotinfo_ai.json` from each new folder. It waits for the file to finish writing, converts the values to mph and yards, and skips any value VIEW didn't measure.

- Shots already in the folder when ForeAI starts are **not** imported. Only new shots are coached.
- If the folder is somewhere else, set `UNEEKOR_SHOT_DIR` or start with `python app.py --shot-dir "<folder>"`.
- The status pill at the top shows whether the folder was found and how many shots ForeAI has read.

### Fields

| Shown on each shot | From VIEW |
|---|---|
| Carry, ball speed, club speed | `carry`, `ball_speed`, `club_speed` |
| Total, offline | `total`, `carry_side` |
| Launch, start direction | `launch_angle`, `side_angle` |
| Apex, descent | `apex`, `decent_angle` |
| Spin, spin axis | `back_spin` and `side_spin` combined, and the angle between them |
| Attack angle, club path | `club_attack_angle`, `club_path` |

The EYE MINI LITE doesn't measure **dynamic loft** or **face to path**. ForeAI leaves them out, and coaching works from the other numbers.

### Estimated spin loft and face to path

For a shot without measured dynamic loft or face to path (the LITE case), ForeAI estimates spin loft and face to path from ball speed, launch, spin, and spin axis. These are shown on the card and labeled "est.". They are never used for coaching.

The estimate uses the standard impact-to-launch relations from Dave Tutelman's [3D launch model](https://www.tutelman.com/golf/ballflight/3dlaunch2.php), reimplemented in `foreai/impact_estimate.py` and `desktop/impact.go`. The model's loft is what it calls spin loft, so the label says spin loft. The constant 160 in the model has no units stated on the page. Check the estimates against a monitor that measures spin loft before relying on them.

### Strike height for irons and wedges (experimental)

![Strike height panel with the impact photo](docs/strike-height.png)

For iron and wedge shots, ForeAI reads VIEW's impact photo and says whether the strike was higher, lower, or about usual compared with your other shots with that club. It can also replay VIEW's high-speed frames in slow motion.

- **Not validated:** it hasn't been checked against real strike marks. Heel or toe isn't known, so the club-face picture shows a band, not a dot. It's never used for coaching.
- **The browser version needs numpy and Pillow for this:** `pip install -r requirements.txt`. Without them the rest of ForeAI still works. The desktop app needs nothing extra.

### Impact location (club-face picture)

Each shot card can show where the ball struck the face: a club-face picture with a dot. The picture is `frontend/src/assets/club-face.svg`. The dot is placed by the vertical and horizontal offsets in millimetres from the sweet spot. Positive vertical is high, and positive horizontal is toward the toe.

- **Why it's missing from Uneekor shots:** the EYE MINI LITE doesn't report impact location, so VIEW's shot folder has nothing to draw. The picture only appears when a shot includes an impact location.
- **How to see it:** the Test a shot panel includes `"impact": {"vertical_mm": 2, "horizontal_mm": -3}` by default. Edit the numbers to move the dot.
- **Scale:** the dot scale (1.75 px per mm) is an estimate. Check it against a shot with a known strike.
- **Future monitors:** a monitor that reports impact location needs the reader to map its field names into `impact` (see `foreai/uneekor.py`). That mapping is not written yet.

## Feedback and questions

Each coached shot has two tools below the coaching:

- **Was this coaching useful?** Yes, or Not really with reasons and an optional note. Feedback is saved in `feedback.jsonl` in this folder, which is listed in `.gitignore`.
- **Ask about this shot.** Ask a question in your own words, or use a quick question. The Ollama model answers using that shot's numbers and the coaching already given. Questions are kept in memory until ForeAI restarts.

## Test a shot without VIEW

The **Test a shot** panel accepts shot data as JSON, using ForeAI field names. It's useful for checking that coaching works when VIEW isn't running, and it records the shot even when Coaching is off. Add an optional `"impact"` object to show the club-face picture. It's the only manual input, and nothing else depends on it.

## Web interface (React and TypeScript)

The interface is in `frontend/`. The built files are committed in `static/`, so `python app.py` runs without Node.

```powershell
cd frontend
npm install
npm run dev      # hot-reloading UI at http://localhost:5173, forwards /api to the Python app
npm run build    # type-checks, then writes the production build into static/
npm test         # frontend tests
```

Run `npm run build` again after changing UI code, then reload the page.

## Project layout

```
app.py              entry point: starts the shot watcher and the web app
foreai/
  config.py         paths, limits, and defaults
  prompts.py        instructions for the model that answers questions
  shots.py          shot field names and validation (for the test panel)
  uneekor.py        reads VIEW's shot folder and converts units
  diagnosis.py      golf rules that write the coaching
  coaching.py       applies the rules to a shot
  ollama.py         Ollama client and follow-up answers
  state.py          recent shots, coaching, feedback, and questions
  impact_estimate.py  estimated spin loft and face to path
  strike.py         experimental strike height from impact photos
  feedback.py       feedback validation and feedback.jsonl
  web.py            HTTP routes
desktop/            Go + Wails desktop app (same screens and routes)
  main.go           Wails window and asset server
  api.go            HTTP routes; state.go, diagnosis.go, strike.go, uneekor.go, history.go ...
  sync-frontend.ps1 copies the React build into the Go project
frontend/           React + TypeScript interface
  src/assets/       club-face.svg, used by the impact picture
scripts/            measure_strikes.py, for checking strike height against real marks
tests/              backend tests (unittest) and Uneekor reader tests
```

## Tests

```powershell
python -m unittest discover -s tests -v
cd frontend; npm test
cd ../desktop; go test ./...   # after sync-frontend.ps1
```

GitHub Actions runs all three on every pull request.

## Privacy

ForeAI reads only files on this PC and calls only the local Ollama server. Shot data and coaching stay on this computer.

ForeAI can't promise good coaching. The rules are general and only see the numbers, not your swing. Answers to questions come from a small language model and can be wrong.

## License

[Apache License 2.0](LICENSE)
