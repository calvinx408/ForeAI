package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// API serves the JSON routes the React screens call. The Wails window sends these to it.
type API struct {
	state   *AppState
	watcher *Watcher
	shotDir string
}

var (
	feedbackPath = regexp.MustCompile(`^/api/shots/([0-9a-f-]{36})/feedback$`)
	askPath      = regexp.MustCompile(`^/api/shots/([0-9a-f-]{36})/ask$`)
	historyPath  = regexp.MustCompile(`^/api/history/(\d+)/coach$`)
	strikePath      = regexp.MustCompile(`^/api/strikes/([0-9]{1,9})$`)
	strikePhotoPath = regexp.MustCompile(`^/api/strikes/([0-9]{1,9})/photo$`)
	strikeFramePath = regexp.MustCompile(`^/api/strikes/([0-9]{1,9})/frames/([0-9]{1,2})$`)
	sessionPath  = regexp.MustCompile(`^/api/sessions/([^/]+)/shots$`)
)

func sendStrikePhoto(w http.ResponseWriter, file string) {
	contents, err := os.ReadFile(file)
	if err != nil {
		writeError(w, http.StatusNotFound, "No impact photo for that shot.")
		return
	}
	w.Header().Set("Content-Type", "image/jpeg")
	w.Header().Set("Cache-Control", "private, max-age=600")
	_, _ = w.Write(contents)
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	encoded, err := json.Marshal(body)
	if err != nil {
		status = http.StatusInternalServerError
		encoded = []byte(`{"error":"Could not encode the response."}`)
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_, _ = w.Write(encoded)
}

func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}

// readBody reads a JSON body of at most maxRequestBytes. It writes the error response itself when it fails.
func readBody(w http.ResponseWriter, r *http.Request) (any, bool) {
	// The Wails webview may send no Content-Length, so measure the body as it's read.
	data, err := io.ReadAll(io.LimitReader(r.Body, maxRequestBytes+1))
	if err != nil {
		writeError(w, http.StatusBadRequest, "Request body must contain valid JSON.")
		return nil, false
	}
	if len(data) == 0 || len(data) > maxRequestBytes {
		writeError(w, http.StatusRequestEntityTooLarge, "Request must be between 1 byte and 1 MB.")
		return nil, false
	}
	var payload any
	if err := json.Unmarshal(data, &payload); err != nil {
		writeError(w, http.StatusBadRequest, "Request body must contain valid JSON.")
		return nil, false
	}
	return payload, true
}

func (api *API) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	path := r.URL.Path
	switch {
	case r.Method == http.MethodGet && path == "/api/status":
		api.status(w)
	case r.Method == http.MethodGet && path == "/api/shots":
		body, err := api.state.ShotsJSON()
		if err != nil {
			writeError(w, http.StatusInternalServerError, err.Error())
			return
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		_, _ = w.Write(body)
	case r.Method == http.MethodGet && path == "/api/sessions":
		writeJSON(w, http.StatusOK, map[string]any{"sessions": listSessions(api.shotDir)})
	case r.Method == http.MethodGet && sessionPath.MatchString(path):
		match := sessionPath.FindStringSubmatch(path)
		sessionID, err := url.PathUnescape(match[1])
		if err != nil {
			sessionID = match[1]
		}
		writeJSON(w, http.StatusOK, map[string]any{"shots": sessionShots(api.shotDir, sessionID)})
	case r.Method == http.MethodGet && strikePath.MatchString(path):
		writeJSON(w, http.StatusOK, readStrike(api.shotDir, strikePath.FindStringSubmatch(path)[1]))
	case r.Method == http.MethodGet && strikePhotoPath.MatchString(path):
		sendStrikePhoto(w, filepath.Join(api.shotDir, strikePhotoPath.FindStringSubmatch(path)[1], strikePhotoFile))
	case r.Method == http.MethodGet && strikeFramePath.MatchString(path):
		match := strikeFramePath.FindStringSubmatch(path)
		index, _ := strconv.Atoi(match[2])
		sendStrikePhoto(w, filepath.Join(api.shotDir, match[1], fmt.Sprintf(strikeFramePattern, index)))
	case r.Method == http.MethodPost && historyPath.MatchString(path):
		api.coachSavedShot(w, historyPath.FindStringSubmatch(path)[1])
	case r.Method == http.MethodPost && feedbackPath.MatchString(path):
		api.saveFeedback(w, r, feedbackPath.FindStringSubmatch(path)[1])
	case r.Method == http.MethodPost && askPath.MatchString(path):
		api.askAboutShot(w, r, askPath.FindStringSubmatch(path)[1])
	case r.Method == http.MethodPost && (path == "/api/analyze" || path == "/api/settings"):
		api.postSettingsOrShot(w, r, path)
	default:
		writeError(w, http.StatusNotFound, "Not found")
	}
}

func (api *API) status(w http.ResponseWriter) {
	ollama := map[string]any{"connected": true, "models": []string{}}
	models, err := ollamaJSON("/api/tags", nil)
	if err != nil {
		ollama = map[string]any{"connected": false, "models": []string{}, "error": err.Error()}
	} else {
		names := []string{}
		if list, ok := models["models"].([]any); ok {
			for _, item := range list {
				if entry, ok := item.(map[string]any); ok {
					if name, ok := entry["name"].(string); ok {
						names = append(names, name)
					}
				}
			}
		}
		ollama["models"] = names
	}
	club, _, aiEnabled := api.state.Settings()
	found := false
	folder := ""
	shotsFound, lastShot := 0, ""
	if api.watcher != nil {
		folder = api.watcher.folder
		found = isDir(folder)
		shotsFound, lastShot = api.watcher.Status()
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"ollama":     ollama,
		"ai_enabled": aiEnabled,
		"uneekor": map[string]any{
			"folder":      folder,
			"found":       found,
			"shots_found": shotsFound,
			"last_shot":   lastShot,
			"club":        club,
		},
	})
}

func (api *API) postSettingsOrShot(w http.ResponseWriter, r *http.Request, path string) {
	payload, ok := readBody(w, r)
	if !ok {
		return
	}
	object, isObject := payload.(map[string]any)
	if !isObject {
		writeError(w, http.StatusBadRequest, "Request body must be a JSON object.")
		return
	}
	if path == "/api/settings" {
		api.changeSettings(w, object)
		return
	}
	shotPayload, present := object["shot"]
	if !present {
		shotPayload = object
	}
	shot, err := normalizeShot(shotPayload)
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}
	impact, err := parseImpact(object["impact"])
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}
	model := defaultModel
	if raw, present := object["model"]; present {
		text, isString := raw.(string)
		if !isString || len([]rune(text)) > 120 || trimSpace(text) == "" {
			writeError(w, http.StatusBadRequest, "Enter a valid Ollama model name.")
			return
		}
		model = text
	}
	club, _, _ := api.state.Settings()
	if raw, present := object["club"]; present {
		text, isString := raw.(string)
		if !isString || !clubs[text] {
			writeError(w, http.StatusBadRequest, "Choose a supported golf club.")
			return
		}
		club = text
	}
	record := api.state.AddShot(shot, "Manual input", model, club, nil, impact, nil)
	writeJSON(w, http.StatusAccepted, map[string]any{"id": record.ID, "status": record.Status})
}

func (api *API) changeSettings(w http.ResponseWriter, object map[string]any) {
	club, hasClub := object["club"]
	model, hasModel := object["model"]
	aiValue, hasAI := object["ai_enabled"]
	if !hasClub && !hasModel && !hasAI {
		writeError(w, http.StatusBadRequest, "Send a club, a model, or ai_enabled to change.")
		return
	}
	var newClub, newModel *string
	var newAI *bool
	if hasAI {
		flag, isBool := aiValue.(bool)
		if !isBool {
			writeError(w, http.StatusBadRequest, "ai_enabled must be true or false.")
			return
		}
		newAI = &flag
	}
	if hasClub {
		text, isString := club.(string)
		if !isString || !clubs[text] {
			writeError(w, http.StatusBadRequest, "Choose a supported golf club.")
			return
		}
		newClub = &text
	}
	if hasModel {
		text, isString := model.(string)
		if !isString || trimSpace(text) == "" || len([]rune(text)) > 120 {
			writeError(w, http.StatusBadRequest, "Enter a valid Ollama model name.")
			return
		}
		trimmed := trimSpace(text)
		newModel = &trimmed
	}
	api.state.mu.Lock()
	if newClub != nil {
		api.state.selectedClub = *newClub
	}
	if newModel != nil {
		api.state.selectedModel = *newModel
	}
	if newAI != nil {
		api.state.aiEnabled = *newAI
	}
	current := map[string]any{
		"club":       api.state.selectedClub,
		"model":      api.state.selectedModel,
		"ai_enabled": api.state.aiEnabled,
	}
	api.state.mu.Unlock()
	writeJSON(w, http.StatusOK, current)
}

func (api *API) saveFeedback(w http.ResponseWriter, r *http.Request, id string) {
	payload, ok := readBody(w, r)
	if !ok {
		return
	}
	feedback, err := validateFeedback(payload)
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}
	record, found := api.state.SetFeedback(id, feedback)
	if !found {
		writeError(w, http.StatusNotFound, "That shot is no longer in the recent list.")
		return
	}
	if err := appendFeedbackLog(record); err != nil {
		writeError(w, http.StatusInternalServerError, fmt.Sprintf("Could not save feedback: %v", err))
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"id": id, "feedback": feedback})
}

func (api *API) askAboutShot(w http.ResponseWriter, r *http.Request, id string) {
	payload, ok := readBody(w, r)
	if !ok {
		return
	}
	object, _ := payload.(map[string]any)
	question, _ := object["question"].(string)
	if trimSpace(question) == "" {
		writeError(w, http.StatusBadRequest, "Type a question first.")
		return
	}
	question = trimSpace(question)
	if len([]rune(question)) > maxQuestion {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("Keep questions under %d characters.", maxQuestion))
		return
	}
	context, found := api.state.FollowupContext(id)
	if !found {
		writeError(w, http.StatusNotFound, "That shot is no longer in the recent list.")
		return
	}
	if context.Status == "off" {
		writeError(w, http.StatusConflict, "Coaching was off for this shot, so it can't answer questions.")
		return
	}
	if context.Status != "complete" && context.Status != "error" {
		writeError(w, http.StatusConflict, "Wait for the coaching on this shot to finish first.")
		return
	}
	answer, err := answerFollowup(context, question)
	if err != nil {
		writeError(w, http.StatusBadGateway, err.Error())
		return
	}
	turn := map[string]any{
		"question": question,
		"answer":   answer,
		"asked_at": time.Now().Format(time.RFC3339),
	}
	if !api.state.AddFollowup(id, turn) {
		writeError(w, http.StatusNotFound, "That shot is no longer in the recent list.")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"id": id, "turn": turn})
}

func (api *API) coachSavedShot(w http.ResponseWriter, number string) {
	summary := readShot(filepathJoin(api.shotDir, number))
	if summary == nil {
		writeError(w, http.StatusNotFound, "That saved shot couldn't be read from VIEW's folder.")
		return
	}
	club, _, _ := api.state.Settings()
	if summary.Club != "" && clubs[summary.Club] {
		club = summary.Club
	}
	record := api.state.AddShot(summary.Shot, fmt.Sprintf("Uneekor VIEW (saved shot %s)", number), defaultModel, club, nil, nil, &number)
	writeJSON(w, http.StatusAccepted, map[string]any{"id": record.ID, "status": record.Status})
}

func trimSpace(value string) string { return strings.TrimSpace(value) }

func filepathJoin(parts ...string) string { return filepath.Join(parts...) }

func isDir(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.IsDir()
}
