package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

// shotSummary is one saved VIEW shot, as the session screens show it.
type shotSummary struct {
	Number      string
	Club        string
	ShotTime    string
	SessionID   string
	SessionName string
	Shot        Measurements
}

type cachedSummary struct {
	modTime time.Time
	summary *shotSummary
}

var (
	historyCacheLock sync.Mutex
	historyCache     = map[string]cachedSummary{}
)

// titleCase matches Python's str.title for club names such as "DRIVER" -> "Driver".
func titleCase(value string) string {
	words := strings.Fields(value)
	for i, word := range words {
		runes := []rune(strings.ToLower(word))
		if len(runes) > 0 {
			runes[0] = []rune(strings.ToUpper(string(runes[0])))[0]
		}
		words[i] = string(runes)
	}
	return strings.Join(words, " ")
}

var (
	numberedClub = regexp.MustCompile(`^(WOOD|HYBRID|IRON)_?([0-9]+)$`)
	loftedWedge  = regexp.MustCompile(`^WEDGE_([0-9]{2})$`)
	namedWedges  = map[string]string{
		"WEDGE_PITCHING": "Pitching Wedge", "WEDGE_GAP": "Gap Wedge",
		"WEDGE_SAND": "Sand Wedge", "WEDGE_LOB": "Lob Wedge",
	}
)

// appClubName is ForeAI's name for a VIEW club such as IRON7 or WEDGE_52, or a tidied name if it has none.
func appClubName(name string) string {
	text := strings.ToUpper(strings.TrimSpace(name))
	if match := numberedClub.FindStringSubmatch(text); match != nil {
		if club := match[2] + " " + titleCase(match[1]); clubs[club] {
			return club
		}
		return titleCase(name)
	}
	if club, ok := namedWedges[text]; ok {
		return club
	}
	if match := loftedWedge.FindStringSubmatch(text); match != nil {
		loft, _ := strconv.Atoi(match[1])
		switch {
		case loft < 49:
			return "Pitching Wedge"
		case loft < 54:
			return "Gap Wedge"
		case loft < 58:
			return "Sand Wedge"
		}
		return "Lob Wedge"
	}
	return titleCase(name)
}

func clubName(folder string) string {
	data, err := os.ReadFile(filepath.Join(folder, proShotFileName))
	if err != nil {
		return ""
	}
	var info map[string]any
	if err := json.Unmarshal(data, &info); err != nil {
		return ""
	}
	name, _ := info["ClubName"].(string)
	return appClubName(name)
}

// utcISO formats VIEW's local timestamp as UTC, the way the Python version did.
func utcISO(value any) string {
	text, ok := value.(string)
	if !ok {
		return ""
	}
	parsed, err := time.ParseInLocation(viewTimeFormat, text, time.UTC)
	if err != nil {
		return ""
	}
	return parsed.Format("2006-01-02T15:04:05") + "+00:00"
}

// readShot returns one saved shot as a summary, or nil if it's missing, unfinished, or unusable.
func readShot(folder string) *shotSummary {
	path := filepath.Join(folder, shotFileName)
	stat, err := os.Stat(path)
	if err != nil {
		return nil
	}
	historyCacheLock.Lock()
	cached, hit := historyCache[path]
	historyCacheLock.Unlock()
	if hit && cached.modTime.Equal(stat.ModTime()) {
		return cached.summary
	}

	data, err := os.ReadFile(path)
	if err != nil {
		return nil
	}
	var info map[string]any
	if err := json.Unmarshal(data, &info); err != nil || info == nil {
		return nil
	}
	shot := parseShotInfo(info)
	if shot == nil || !usable(shot) {
		return nil
	}

	meta, _ := info["info"].(map[string]any)
	sessionName, _ := meta["session_name"].(string)
	if sessionName == "" {
		sessionName = "Session"
	}
	sessionID := ""
	if id, ok := meta["session_id"]; ok && id != nil {
		sessionID = toText(id)
	}
	summary := &shotSummary{
		Number:      filepath.Base(folder),
		Club:        clubName(folder),
		ShotTime:    utcISO(meta["shot_date_time"]),
		SessionID:   sessionID,
		SessionName: sessionName,
		Shot:        shot,
	}
	historyCacheLock.Lock()
	historyCache[path] = cachedSummary{modTime: stat.ModTime(), summary: summary}
	historyCacheLock.Unlock()
	return summary
}

func toText(value any) string {
	switch typed := value.(type) {
	case string:
		return typed
	case float64:
		return strconv.FormatFloat(typed, 'f', -1, 64)
	}
	return ""
}

// loadShots returns every usable saved shot, oldest first by number.
func loadShots(dir string) []*shotSummary {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil
	}
	var numbers []int
	var names []string
	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		number, err := strconv.Atoi(entry.Name())
		if err != nil {
			continue
		}
		numbers = append(numbers, number)
		names = append(names, entry.Name())
	}
	order := make([]int, len(numbers))
	for i := range order {
		order[i] = i
	}
	sort.Slice(order, func(a, b int) bool { return numbers[order[a]] < numbers[order[b]] })

	var shots []*shotSummary
	for _, index := range order {
		if summary := readShot(filepath.Join(dir, names[index])); summary != nil {
			shots = append(shots, summary)
		}
	}
	return shots
}

func sessionKey(shot *shotSummary) string {
	if shot.SessionID != "" {
		return shot.SessionID
	}
	return shot.SessionName
}

// listSessions returns sessions newest first, each with its name, first shot time, and shot count.
func listSessions(dir string) []map[string]any {
	type group struct {
		name    string
		started string
		count   int
	}
	groups := map[string]*group{}
	var order []string
	for _, shot := range loadShots(dir) {
		key := sessionKey(shot)
		current, ok := groups[key]
		if !ok {
			current = &group{name: shot.SessionName, started: shot.ShotTime}
			groups[key] = current
			order = append(order, key)
		}
		current.count++
		if shot.ShotTime != "" && (current.started == "" || shot.ShotTime < current.started) {
			current.started = shot.ShotTime
		}
	}
	sessions := make([]map[string]any, 0, len(order))
	for _, key := range order {
		current := groups[key]
		sessions = append(sessions, map[string]any{
			"id":      key,
			"name":    current.name,
			"started": current.started,
			"count":   current.count,
		})
	}
	sort.SliceStable(sessions, func(a, b int) bool {
		return sessions[a]["started"].(string) > sessions[b]["started"].(string)
	})
	return sessions
}

// sessionShots returns one session's shots, oldest first.
func sessionShots(dir, sessionID string) []map[string]any {
	out := []map[string]any{} // JSON must be [], not null, when there are no shots
	for _, shot := range loadShots(dir) {
		if sessionKey(shot) == sessionID {
			out = append(out, map[string]any{
				"number":       shot.Number,
				"club":         shot.Club,
				"shot_time":    shot.ShotTime,
				"session_id":   shot.SessionID,
				"session_name": shot.SessionName,
				"shot":         shot.Shot,
			})
		}
	}
	return out
}
