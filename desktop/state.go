package main

import (
	"encoding/json"
	"sync"
	"time"

	"github.com/google/uuid"
)

// Record is one shot shown in the app. Its JSON matches what the React screens expect.
type Record struct {
	ID        string                 `json:"id"`
	Device    string                 `json:"device"`
	Club      string                 `json:"club"`
	Shot      Measurements           `json:"shot"`
	Estimates *Estimates             `json:"estimates"`
	Impact    *ImpactLocation        `json:"impact"`
	SavedShot *string                `json:"saved_shot"` // VIEW's shot folder name, for the strike photo.
	Received  string                 `json:"received_at"`
	Status    string                 `json:"status"`
	Analysis  map[string]any         `json:"analysis"`
	Error     *string                `json:"error"`
	Feedback  map[string]any         `json:"feedback"`
	Followups []map[string]any       `json:"followups"`
	Model     string                 `json:"-"`
}

// AppState holds the recent shots and the user's settings.
type AppState struct {
	mu            sync.Mutex
	shots         []*Record
	selectedClub  string
	selectedModel string
	aiEnabled     bool
}

func NewAppState() *AppState {
	return &AppState{selectedClub: "Driver", selectedModel: defaultModel, aiEnabled: true}
}

// AddShot records a shot and, when coaching is on, starts coaching it in the background.
func (s *AppState) AddShot(shot Measurements, device, model, club string, estimates *Estimates, impact *ImpactLocation, savedShot *string) *Record {
	s.mu.Lock()
	record := &Record{
		ID:        uuid.NewString(),
		Device:    device,
		Club:      club,
		Shot:      shot,
		Estimates: estimates,
		Impact:    impact,
		SavedShot: savedShot,
		Received:  time.Now().Format(time.RFC3339),
		Status:    "analyzing",
		Followups: []map[string]any{},
		Model:     model,
	}
	if !s.aiEnabled {
		record.Status = "off"
	}
	s.shots = append([]*Record{record}, s.shots...)
	if len(s.shots) > maxRecentShots {
		s.shots = s.shots[:maxRecentShots]
	}
	coach := s.aiEnabled
	s.mu.Unlock()

	if coach {
		go s.analyze(record, club)
	}
	return record
}

func (s *AppState) analyze(record *Record, club string) {
	result, err := analyzeShot(record.Shot, club)
	s.mu.Lock()
	defer s.mu.Unlock()
	if err != nil {
		message := err.Error()
		record.Status = "error"
		record.Error = &message
		return
	}
	record.Status = "complete"
	record.Analysis = result
}

// ShotsJSON returns the recent shots as JSON, read under the lock so coaching updates can't race it.
func (s *AppState) ShotsJSON() ([]byte, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	shots := s.shots
	if shots == nil {
		shots = []*Record{} // JSON must be [], not null, when there are no shots
	}
	return json.Marshal(map[string]any{"shots": shots})
}

// SetFeedback saves feedback on a shot. It returns false if the shot is no longer in the list.
func (s *AppState) SetFeedback(id string, feedback map[string]any) (*Record, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, record := range s.shots {
		if record.ID == id {
			record.Feedback = feedback
			return record, true
		}
	}
	return nil, false
}

// FollowupContext copies what a follow-up question needs. It returns false if the shot is gone.
type followupContext struct {
	Shot      Measurements
	Club      string
	Status    string
	Analysis  map[string]any
	Model     string
	Followups []map[string]any
}

func (s *AppState) FollowupContext(id string) (followupContext, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, record := range s.shots {
		if record.ID == id {
			followups := append([]map[string]any(nil), record.Followups...)
			return followupContext{
				Shot:      record.Shot,
				Club:      record.Club,
				Status:    record.Status,
				Analysis:  record.Analysis,
				Model:     record.Model,
				Followups: followups,
			}, true
		}
	}
	return followupContext{}, false
}

// AddFollowup saves a question and its answer. It returns false if the shot is gone.
func (s *AppState) AddFollowup(id string, turn map[string]any) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, record := range s.shots {
		if record.ID == id {
			record.Followups = append(record.Followups, turn)
			return true
		}
	}
	return false
}

// Settings returns the club, model, and coaching switch.
func (s *AppState) Settings() (string, string, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.selectedClub, s.selectedModel, s.aiEnabled
}
