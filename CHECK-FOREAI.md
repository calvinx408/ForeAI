# ForeAI check (instructions for Claude)

Read this whole file, then do the steps in order. The goal is a report that shows what ForeAI produces on this computer, including what fields Uneekor VIEW saves.

## Ask the user before doing any of these

- Installing software (Git, Python, Go, the Wails CLI, Ollama, Node.js). Say which ones are missing and wait for a yes.
- Pushing to GitHub, creating a release, or uploading any file.
- Deleting or overwriting files, except `check-report.txt`.
- Changing files other than `check-report.txt`.

Do not publish, upload, or share screenshots or shot data.

## Steps

1. **Check the repo.** Run `git status` in the ForeAI folder. If it has uncommitted changes, stop and ask before continuing.
2. **Get the right branch.** Run `git fetch origin`, then `git checkout desktop-app-impact`. If the branch doesn't exist, tell the user and stop.
3. **Check the tools.** Run `python --version`, `node --version`, `go version`, and `ollama --version`. Report which are missing. If any are missing, ask before installing them. Python 3.10 or newer is required. Go is optional, and only needed for the desktop tests.
4. **Check Ollama.** Make sure Ollama is running and `qwen3:8b` is installed. If the model is missing, ask before running `ollama pull qwen3:8b`.
5. **Run the check script.** From the ForeAI folder, run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\check-foreai.ps1
   ```
   It takes a few minutes. It sends a test shot through the coach, so Ollama must be running.
6. **Read the report.** Open `check-report.txt` in the ForeAI folder.
7. **Look at the Uneekor shots.** If the report says the shot folder wasn't found, ask the user to open Uneekor VIEW and take one shot, then run the script again. If the report lists data fields, note whether any of them look like impact location (vertical and horizontal strike offsets), face angle, or lie angle.
8. **Summarize for the user.** Give them:
   - Which tests passed and which failed, with the failure text if any.
   - Whether Ollama answered and whether the test shot got coaching.
   - The coaching result from the test shot: fault, cause, and fix.
   - Whether the impact picture and the estimates appeared in the report.
   - The fields Uneekor saved, and whether any look like impact data.
   - Anything that was missing or didn't work.

## Notes

- The report file is `check-report.txt` and is git-ignored. Don't commit it.
- Don't edit the code during this check. If something fails, report it and ask what to do next.
- If the script stops partway, say which step it reached and include any error text.
