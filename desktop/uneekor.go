package main

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"sync"
	"time"
)

const (
	notMeasured     = 99999.0
	mpsToMph        = 2.23694
	metersToYards   = 1.09361
	metersToFeet    = 3.28084
	deviceName      = "Uneekor VIEW"
)

var digitsOnly = regexp.MustCompile(`^[0-9]{1,9}$`)

func measuredValue(data map[string]any, key string, convert func(float64) float64) *float64 {
	value, ok := data[key].(float64)
	if !ok || math.IsNaN(value) || math.IsInf(value, 0) || value == notMeasured {
		return nil
	}
	if convert != nil {
		value = convert(value)
	}
	return &value
}

// parseShotInfo turns one shotinfo_ai.json document into shot fields in imperial units.
// It returns nil when the file has no usable data section.
func parseShotInfo(info map[string]any) Measurements {
	data, ok := info["data"].(map[string]any)
	if !ok {
		return nil
	}
	backSpin := measuredValue(data, "back_spin", nil)
	sideSpin := measuredValue(data, "side_spin", nil)
	// VIEW's "total" field is total distance in meters, not total spin.
	var totalSpin *float64
	if backSpin != nil && sideSpin != nil {
		total := math.Hypot(*backSpin, *sideSpin)
		totalSpin = &total
	}
	var spinAxis *float64
	if backSpin != nil && sideSpin != nil && (*backSpin != 0 || *sideSpin != 0) {
		axis := math.Atan2(*sideSpin, *backSpin) * 180 / math.Pi
		spinAxis = &axis
	}
	return Measurements{
		"ball_speed":      measuredValue(data, "ball_speed", func(v float64) float64 { return v * mpsToMph }),
		"launch_angle":    measuredValue(data, "launch_angle", nil),
		"spin_rate":       totalSpin,
		"spin_axis":       spinAxis,
		// The EYE MINI LITE doesn't measure these, so they stay empty.
		"dynamic_loft":    nil,
		"face_to_path":    nil,
		"angle_of_attack": measuredValue(data, "club_attack_angle", nil),
		"club_path":       measuredValue(data, "club_path", nil),
		"club_speed":      measuredValue(data, "club_speed", func(v float64) float64 { return v * mpsToMph }),
		"carry_distance":  measuredValue(data, "carry", func(v float64) float64 { return v * metersToYards }),
		// Positive start direction and carry side are right of the target line.
		"start_direction": measuredValue(data, "side_angle", nil),
		"carry_side":      measuredValue(data, "carry_side", func(v float64) float64 { return v * metersToYards }),
		"total_distance":  measuredValue(data, "total", func(v float64) float64 { return v * metersToYards }),
		"apex":            measuredValue(data, "apex", func(v float64) float64 { return v * metersToFeet }),
		"descent_angle":   measuredValue(data, "decent_angle", nil),
	}
}

// usable reports whether a shot has enough numbers to coach.
func usable(shot Measurements) bool {
	count := 0
	for _, value := range shot {
		if value != nil {
			count++
		}
	}
	return count >= 2 && (shot["ball_speed"] != nil || shot["carry_distance"] != nil)
}

// Watcher reads new shots from Uneekor VIEW's shot folder and hands them to the app state.
type Watcher struct {
	state  *AppState
	folder string

	mu         sync.Mutex
	shotsFound int
	lastShot   string
	stop       chan struct{}
}

func NewWatcher(state *AppState, folder string) *Watcher {
	return &Watcher{state: state, folder: folder, stop: make(chan struct{})}
}

// Status returns how many shots have been read and the most recent one.
func (w *Watcher) Status() (int, string) {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.shotsFound, w.lastShot
}

func (w *Watcher) Stop() { close(w.stop) }

func (w *Watcher) folderNames() map[string]bool {
	names := map[string]bool{}
	entries, err := os.ReadDir(w.folder)
	if err != nil {
		return names
	}
	for _, entry := range entries {
		if entry.IsDir() {
			names[entry.Name()] = true
		}
	}
	return names
}

// readShot returns a shot from one folder, or nil if it isn't ready or usable yet.
func (w *Watcher) readShot(name string) Measurements {
	data, err := os.ReadFile(filepath.Join(w.folder, name, shotFileName))
	if err != nil {
		return nil
	}
	var info map[string]any
	if err := json.Unmarshal(data, &info); err != nil || info == nil {
		return nil // Still being written; try again on the next poll.
	}
	shot := parseShotInfo(info)
	if shot == nil || !usable(shot) {
		return nil
	}
	return shot
}

// Run watches the folder until Stop is called. Shots already there at start are not imported.
func (w *Watcher) Run() {
	seen := w.folderNames()
	pending := map[string]time.Time{}
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-w.stop:
			return
		case <-ticker.C:
		}
		for name := range w.folderNames() {
			if !seen[name] {
				if _, ok := pending[name]; !ok {
					pending[name] = time.Now()
				}
			}
		}
		for name, since := range pending {
			shot := w.readShot(name)
			timedOut := time.Since(since) > shotWaitSeconds*time.Second
			if shot == nil && !timedOut {
				continue
			}
			delete(pending, name)
			seen[name] = true
			if shot == nil {
				continue
			}
			club, model, _ := w.state.Settings()
			estimates := (*Estimates)(nil)
			if shot["dynamic_loft"] == nil || shot["face_to_path"] == nil {
				estimates = estimateImpact(shot, club)
			}
			var savedShot *string
			if digitsOnly.MatchString(name) {
				number := name
				savedShot = &number
			}
			w.state.AddShot(shot, deviceName, model, club, estimates, nil, savedShot)
			w.mu.Lock()
			w.shotsFound++
			w.lastShot = name
			w.mu.Unlock()
		}
	}
}
