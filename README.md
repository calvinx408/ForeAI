# ForeAI — local golf swing coach for Uneekor

[![Tests](https://github.com/calvinx408/ForeAI/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/calvinx408/ForeAI/actions/workflows/test.yml)
[![Main build](https://github.com/calvinx408/ForeAI/actions/workflows/main-build.yml/badge.svg?branch=main&event=push)](https://github.com/calvinx408/ForeAI/actions/workflows/main-build.yml)

ForeAI watches the shot folder that Uneekor VIEW writes on your PC. When a shot is saved, ForeAI reads its numbers, uses fixed golf rules to pick the one thing most worth working on, and shows it right away. You can also ask questions about a shot, which a model running on your own PC answers. Nothing is sent to a cloud service.

It works with the Uneekor EYE MINI and EYE MINI LITE through Uneekor VIEW. You don't export anything or type shot numbers.

ForeAI is an independent project. It isn't affiliated with or endorsed by Uneekor.

## Screenshot

![ForeAI desktop app showing coaching, shot numbers, and the strike height panel](docs/desktop-app.png)

## Requirements

- Windows, with **Uneekor VIEW on the same PC** as ForeAI. VIEW saves shots to a folder on that PC, and ForeAI reads that folder.
- [Ollama for Windows](https://ollama.com/download) and a model, for example `qwen3:8b`. This is only for asking questions about a shot. Coaching works without it.
- To build from source: [Go](https://go.dev/dl/), [Node.js](https://nodejs.org/), and the [Wails CLI](https://wails.io/docs/gettingstarted/installation).

## Start

Double-click `ForeAI.exe`. Download it from the Releases page, or build it yourself (see Build below).

Before the first question about a shot:

```powershell
ollama pull qwen3:8b
```

Keep Uneekor VIEW open. Hit a shot, and it appears in the **Recent shots** list within a few seconds.

Choose the club you're using in the **Setup** panel. Each new shot is labeled with that club.

## Build

ForeAI is a native Windows app written in Go with [Wails](https://wails.io/). The React interface in `frontend/` is built into `desktop/frontend/dist`, which the Go program embeds.

```powershell
cd frontend
npm ci
npm run build          # writes desktop/frontend/dist

cd ..\desktop
wails build            # writes build\bin\ForeAI.exe
```

Run `npm run build` again after changing UI code, then `wails build` again. Feedback is saved to `%APPDATA%\ForeAI\feedback.jsonl`.

For scripts and tests, set `FOREAI_HTTP=127.0.0.1:8765` before starting `ForeAI.exe`. It then serves the same screens and routes on that address without opening a window. `scripts\check-foreai.ps1` uses this mode.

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

The choice is remembered in the window and kept by the app while it runs.

## How it works

```mermaid
flowchart LR
  VIEW["Uneekor VIEW saves each shot<br/>to ShotData as shotinfo_ai.json"] --> WATCH["Watcher in uneekor.go<br/>checks the folder every second"]
  TEST["Test a shot panel<br/>JSON with optional impact"] --> API["Go HTTP routes in api.go"]
  WATCH --> EST["Estimate missing spin loft<br/>and face to path in impact.go"]
  EST --> STATE["AppState in state.go<br/>recent shots, status, feedback"]
  API --> STATE
  STATE --> ONOFF{"Coaching on?"}
  ONOFF -- "yes" --> RULES["Golf rules in diagnosis.go<br/>one fault per shot"]
  ONOFF -- "no" --> OFF["Shot shows numbers only<br/>marked Coaching off"]
  RULES --> STATE
  OFF --> STATE
  STATE --> UI["React screens<br/>in the app window"]
  UI -- "Ask about this shot" --> API
  API --> OLLAMA["Ollama on 127.0.0.1:11434<br/>answers questions only"]
  UI -- "Was this useful?" --> FEED[("feedback.jsonl<br/>in AppData")]
  WATCH -.-> LOG[("foreai.log<br/>in AppData")]
```

- Coaching comes only from the golf rules. Ollama never writes the coaching, only the answers to your questions.
- Nothing leaves the PC. The only network call is to the local Ollama server.

## How coaching works

ForeAI checks each shot for direction, contact, attack angle, launch, and spin, using limits for the club you hit. It coaches the one that is furthest outside its limits. If nothing is, it says the shot was good. The same numbers always give the same advice.

- **The limits are hand-chosen**, not fitted to your swing or taken from a study. They're in `desktop/diagnosis.go`.
- **It assumes a right-handed golfer.** Grip and swing path advice is the wrong way round for a left-hander.
- **It needs enough numbers:** launch or spin, plus one more, such as club speed or direction.

## Choosing a model

The model only answers the questions you type under a shot. Set it in the **Setup** panel. The default is `qwen3:8b`.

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

ForeAI turns off the model's "thinking" step and removes any leftover thinking text before showing the answer. Close other GPU-heavy programs, such as games and video editors, while you're asking questions.

## How shots are read

VIEW saves each shot as a folder under:

```
%USERPROFILE%\AppData\LocalLow\UNEEKOR\VIEW\ShotData\<shot number>\
```

ForeAI reads `shotinfo_ai.json` from each new folder. It waits for the file to finish writing, converts the values to mph and yards, and skips any value VIEW didn't measure.

- Shots already in the folder when ForeAI starts are **not** imported. Only new shots are coached.
- If the folder is somewhere else, set the `UNEEKOR_SHOT_DIR` environment variable to the folder.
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

The EYE MINI LITE doesn't measure **dynamic loft** or **face to path**. ForeAI estimates them (see below), and coaching works from the other numbers.

### Estimated spin loft and face to path

For a shot without measured dynamic loft or face to path (the LITE case), ForeAI estimates spin loft and face to path from ball speed, launch, spin, and spin axis. These are shown on the card and labeled "est.". They are never used for coaching.

The estimate uses the standard impact-to-launch relations from Dave Tutelman's [3D launch model](https://www.tutelman.com/golf/ballflight/3dlaunch2.php), implemented in `desktop/impact.go`. The model's loft is what it calls spin loft, so the label says spin loft. The constant 160 in the model has no units stated on the page. Check the estimates against a monitor that measures spin loft before relying on them.

### Strike height for irons and wedges (experimental)

For iron and wedge shots, ForeAI can show where the strike was higher or lower than your other shots with that club, based on VIEW's impact photo.

- **Not validated:** it hasn't been checked against real strike marks. Heel or toe isn't known, so the club-face picture shows a band, not a dot. It's never used for coaching.

### Impact location (club-face picture)

Each shot card can show where the ball struck the face: a club-face picture with a dot. The picture is `frontend/src/assets/club-face.png`, a crop of a Uneekor screenshot. The dot is placed by the vertical and horizontal offsets in millimetres from the sweet spot. Positive vertical is high, and positive horizontal is toward the toe.

- **Why it's missing from Uneekor shots:** the EYE MINI LITE doesn't report impact location, so VIEW's shot folder has nothing to draw. The picture only appears when a shot includes an impact location.
- **How to see it:** the Test a shot panel includes `"impact": {"vertical_mm": 2, "horizontal_mm": -3}` by default. Edit the numbers to move the dot.
- **Scale:** the dot scale (1.75 px per mm) is an estimate. Check it against a shot with a known strike.
- **Future monitors:** a monitor that reports impact location needs the reader to map its field names into `impact` (see `desktop/uneekor.go`). That mapping is not written yet.

## Feedback and questions

Each coached shot has two tools below the coaching:

- **Was this coaching useful?** Yes, or Not really with reasons and an optional note. Feedback is saved to `%APPDATA%\ForeAI\feedback.jsonl`.
- **Ask about this shot.** Ask a question in your own words, or use a quick question. The Ollama model answers using that shot's numbers and the coaching already given. Questions are kept in memory until ForeAI restarts.

## Test a shot without VIEW

The **Test a shot** panel accepts shot data as JSON, using ForeAI field names. It's useful for checking that coaching works when VIEW isn't running, and it records the shot even when Coaching is off. Add an optional `"impact"` object to show the club-face picture. It's the only manual input, and nothing else depends on it.

## Logs and debugging

The release exe has no console window, so the app writes its log to a file:

```
%APPDATA%\ForeAI\foreai.log
```

That's `C:\Users\<you>\AppData\Roaming\ForeAI\foreai.log`. Open it in Notepad. Each launch starts with a `ForeAI starting` line, and errors from the Go side are logged there. Feedback is saved in the same folder, in `feedback.jsonl`.

To see the window's own errors, run the app in browser mode and open the page in Edge or Chrome, where F12 works:

```powershell
$env:FOREAI_HTTP = "127.0.0.1:8765"
.\desktop\build\bin\ForeAI.exe
```

Then open <http://127.0.0.1:8765>.

## Project layout

```
desktop/                Go + Wails desktop app
  main.go               Wails window, asset server, and FOREAI_HTTP mode
  api.go                HTTP routes used by the interface
  state.go              recent shots, coaching on/off, feedback, and questions
  uneekor.go            reads VIEW's shot folder and converts units
  shots.go              shot field names and validation (for the test panel)
  diagnosis.go          golf rules that write the coaching
  impact.go             estimated spin loft and face to path
  strike.go             experimental strike height
  ollama.go             Ollama client and follow-up answers
  history.go            saved shots and session summaries
  feedback.go           feedback validation and feedback.jsonl
  testdata/             diagnosis test cases
frontend/               React + TypeScript interface (built into desktop/frontend/dist)
  src/assets/           club-face.png, used by the impact picture
scripts/
  check-foreai.ps1      checks tools, Ollama, shot folder, and a headless test shot
.github/workflows/      test and release pipelines
```

## Tests

```powershell
cd desktop
go test ./...

cd ..\frontend
npm test
```

GitHub Actions runs both on every pull request. `scripts\check-foreai.ps1` runs them too, then checks the machine.

## Privacy

ForeAI reads only files on this PC and calls only the local Ollama server. Shot data and coaching stay on this computer.

ForeAI can't promise good coaching. The rules are general and only see the numbers, not your swing. Answers to questions come from a small language model and can be wrong.

## License

[Apache License 2.0](LICENSE)
