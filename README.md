# ForeAI — local golf swing coach for Uneekor

ForeAI watches the shot folder that Uneekor VIEW writes on your PC. When a shot is saved, ForeAI reads its numbers, asks a locally running Ollama model for one high-impact coaching priority, and shows the result in a local web page. Nothing is sent to a cloud service.

It works with the Uneekor EYE MINI and EYE MINI LITE through Uneekor VIEW. You don't export anything or type shot numbers.

## Requirements

- Windows, with **Uneekor VIEW on the same PC** as ForeAI. VIEW saves shots to a folder on that PC, and ForeAI reads that folder.
- Python 3.10 or newer
- [Ollama for Windows](https://ollama.com/download) and a model, for example `qwen3:8b`

## Start

Double-click `start-foreai.bat`. It starts ForeAI and opens <http://127.0.0.1:8765>.

Or, in PowerShell from this folder:

```powershell
ollama pull qwen3:8b
python app.py
```

Keep Uneekor VIEW open. Hit a shot, and it appears in the **Recent shots** list within a few seconds.

Choose the club you're using in the **Setup** panel. Each new shot is labeled with that club.

## Choosing a model

ForeAI sends each shot to an Ollama model and asks for one coaching priority. The model is set in the **Setup** panel, or with the `OLLAMA_MODEL` environment variable. The default is `qwen3:8b`.

The model has to fit in the graphics card's memory (VRAM). If it doesn't fit, Ollama splits it between the card and system memory, which is much slower.

| Model | Download | Use it when |
|---|---|---|
| `qwen3:8b` | about 5 GB | Default. Fits in an 8 GB GPU. |
| `qwen3:4b` | about 2.5 GB | Use this if `ollama ps` shows a CPU/GPU split on `qwen3:8b`. |
| `qwen3-coder:30b` | about 18 GB | Needs much more VRAM and RAM than most PCs have. Slow on an 8 GB GPU. |

To check how a model is running, start a coaching request, then run:

```powershell
ollama ps
```

- **`100% GPU`** means the whole model is on the card, which is what you want.
- **`CPU/GPU` split** means part of it is in system memory. Try a smaller model.

On an 8 GB card, a large context window can push the model out of the GPU. If `ollama ps` shows a split, set a smaller context before starting Ollama. Coaching needs only a short prompt:

```powershell
setx OLLAMA_CONTEXT_LENGTH 4096
```

Then quit Ollama from the system tray and start it again.

ForeAI turns off the model's "thinking" step for coaching and removes any leftover thinking text before reading the answer. Close other GPU-heavy programs, such as games and video editors, while you're coaching.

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
| Launch | `launch_angle` |
| Spin, spin axis | `total` (or back and side spin), and the angle of back and side spin |
| Attack angle, club path | `club_attack_angle`, `club_path` |

The EYE MINI LITE doesn't measure **dynamic loft** or **face to path**. ForeAI leaves them out, and the coach works from the other numbers.

## Feedback and questions

Each coached shot has two tools below the coaching:

- **Was this coaching useful?** Yes, or Not really with reasons and an optional note. Feedback is saved in `feedback.jsonl` in this folder, which is listed in `.gitignore`.
- **Ask about this shot.** Ask a question in your own words, or use a quick question. The coach answers using that shot's numbers and the coaching already given. Questions are kept in memory until ForeAI restarts.

## Test a shot without VIEW

The **Test a shot** panel accepts shot data as JSON, using ForeAI field names. It's useful for checking that coaching works when VIEW isn't running. It's the only manual input, and nothing else depends on it.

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
  prompts.py        instructions for the coaching model
  shots.py          shot field names and validation (for the test panel)
  uneekor.py        reads VIEW's shot folder and converts units
  coaching.py       coaching rules, the Ollama request, and answer checks
  ollama.py         Ollama client and follow-up answers
  state.py          recent shots, coaching, feedback, and questions
  feedback.py       feedback validation and feedback.jsonl
  web.py            HTTP routes
frontend/           React + TypeScript interface
tests/              backend tests (unittest) and Uneekor reader tests
```

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Privacy

ForeAI reads only files on this PC and calls only the local Ollama server. Shot data and coaching stay on this computer.
