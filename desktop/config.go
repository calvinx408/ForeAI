package main

import (
	"os"
	"path/filepath"
)

const (
	maxRequestBytes  = 1_000_000
	maxQuestion      = 500
	maxHistoryTurns  = 6
	maxFeedbackNote  = 500
	maxRecentShots   = 25
	shotFileName     = "shotinfo_ai.json"
	proShotFileName  = "ProShotInfo.json"
	viewTimeFormat   = "2006-01-02 15:04:05"
	shotWaitSeconds  = 30
)

func envOr(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

// defaultShotDir is where Uneekor VIEW saves each shot as a numbered folder.
func defaultShotDir() string {
	home, err := os.UserHomeDir()
	if err != nil {
		home = "."
	}
	return filepath.Join(home, "AppData", "LocalLow", "UNEEKOR", "VIEW", "ShotData")
}

var (
	defaultModel = envOr("OLLAMA_MODEL", "qwen3:8b")
	ollamaURL    = envOr("OLLAMA_URL", "http://127.0.0.1:11434")
	shotDir      = envOr("UNEEKOR_SHOT_DIR", defaultShotDir())
)

// clubs lists the club names the app accepts.
var clubs = map[string]bool{
	"Driver": true, "3 Wood": true, "5 Wood": true,
	"3 Hybrid": true, "4 Hybrid": true, "5 Hybrid": true,
	"4 Iron": true, "5 Iron": true, "6 Iron": true, "7 Iron": true, "8 Iron": true, "9 Iron": true,
	"Pitching Wedge": true, "Gap Wedge": true, "Sand Wedge": true, "Lob Wedge": true,
}

// appDataDir is %APPDATA%\ForeAI on Windows. Feedback and the log live here.
func appDataDir() string {
	base, err := os.UserConfigDir()
	if err != nil {
		base = "."
	}
	dir := filepath.Join(base, "ForeAI")
	_ = os.MkdirAll(dir, 0o755)
	return dir
}

// feedbackLogPath keeps feedback.jsonl in the user's config folder, so it works for an installed app.
func feedbackLogPath() string {
	return filepath.Join(appDataDir(), "feedback.jsonl")
}

// appLogPath is where the Go side writes its log. The release exe has no console, so this is the only place its messages go.
func appLogPath() string {
	return filepath.Join(appDataDir(), "foreai.log")
}
