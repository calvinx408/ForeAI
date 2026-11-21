# ForeAI — local golf swing coach

ForeAI receives shot data from a launch monitor, asks a locally running Ollama model for one high-impact coaching priority, and displays the result in a local web page. Shot data is not sent to a cloud service.

## Requirements

- Python 3.10 or newer
- [Ollama for Windows](https://ollama.com/download)
- An Ollama model, for example `qwen3-coder:30b`
- A launch-monitor companion app that supports GSPro OpenConnect v1 and lets you choose the OpenConnect server

## Start

In PowerShell, from this folder:

```powershell
ollama pull qwen3-coder:30b
python app.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The app listens for GSPro OpenConnect v1 clients on TCP port 921 and for the web UI on localhost port 8765. Set the monitor's GSPro/OpenConnect target to this PC's LAN IP on port 921; the app prints the LAN address when it starts.

Choose the club in the web UI before hitting. The selected club is included in the Ollama coaching input and sent in the GSPro-style player-information response.

If needed, choose a different port with `python app.py --openconnect-port 1921`. The monitor must use the same port. To use a different local Ollama URL or default model, set `OLLAMA_URL` or `OLLAMA_MODEL` before starting the app. You can also enter an installed model name in the UI.

## MLM2PRO and Uneekor EYE MINI

There is no direct Bluetooth, USB, or camera connection in this app. Use each monitor's own compatible companion software to send GSPro OpenConnect v1 data to the app computer. Support depends on that software exposing a configurable OpenConnect server address. The app accepts OpenConnect JSON over TCP, handles readiness and heartbeat messages, acknowledges shots, and returns GSPro-style player information.

The app is an OpenConnect endpoint on port 921; it does not forward shots to a simultaneously running GSPro Connect listener. Close any other program using that port before starting ForeAI. Windows Firewall may ask permission for the listener; allow it only on the private network used by the launch monitor. Do not expose the unauthenticated OpenConnect listener to public networks.

## Shot fields

The manual form accepts either the coaching field names (`ball_speed`, `launch_angle`, `spin_rate`, `spin_axis`, `dynamic_loft`, `angle_of_attack`, `face_to_path`, `club_speed`, `carry_distance`) or GSPro OpenConnect v1 `BallData` and `ClubData` fields. Missing values are kept as `null`; the model is instructed not to invent them. At least two measured fields, including ball speed or carry distance, are required.

For GSPro v1, face-to-path is calculated as `FaceToTarget - Path` when both values are present. If total spin is absent, spin rate is calculated from backspin and sidespin.

For fully measured driver shots, broad ball-speed ratio, launch, spin, loft, attack-angle, and direction ranges provide a guardrail against the model calling normal values faults. Shots outside those ranges and shots with other clubs are assessed by the selected Ollama model.

## Feedback on each shot

Every coached shot has a "Was this coaching useful?" control. Choosing "Not really" opens quick reasons and an optional note. Feedback is stored with the shot in the open session and appended to `feedback.jsonl` in this folder, one JSON line per shot, so you can review what the coach got wrong later. That file is listed in `.gitignore`.

## Web interface (React)

The interface is a React app in `frontend/`. The built files are committed in `static/`, so `python app.py` runs without Node. To change the interface:

```powershell
cd frontend
npm install
npm run dev      # hot-reloading UI at http://localhost:5173, forwards /api to the Python app
npm run build    # writes the production build into static/
```

Run `npm run build` again after editing UI code, then reload the page.

## Tests

```powershell
python -m unittest discover -s tests -v
```
