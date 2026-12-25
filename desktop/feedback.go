package main

import (
	"encoding/json"
	"os"
	"slices"
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

var feedbackReasons = map[string]bool{
	"fault_wrong":    true,
	"cause_unclear":  true,
	"fix_unclear":    true,
	"other":          true,
}

var feedbackLogLock sync.Mutex

// validateFeedback checks feedback from the browser and returns the saved form.
func validateFeedback(payload any) (map[string]any, error) {
	object, ok := payload.(map[string]any)
	if !ok {
		return nil, shotDataError("Feedback must be a JSON object.")
	}
	helpful, ok := object["helpful"].(bool)
	if !ok {
		return nil, shotDataError("Say whether the coaching was helpful.")
	}
	reasons := []string{}
	if raw, present := object["reasons"]; present {
		list, isList := raw.([]any)
		if !isList {
			return nil, shotDataError("Choose supported feedback reasons.")
		}
		for _, item := range list {
			reason, isString := item.(string)
			if !isString || !feedbackReasons[reason] {
				return nil, shotDataError("Choose supported feedback reasons.")
			}
			if !slices.Contains(reasons, reason) {
				reasons = append(reasons, reason)
			}
		}
	}
	note := ""
	if raw, present := object["note"]; present {
		text, isString := raw.(string)
		if !isString || utf8.RuneCountInString(text) > maxFeedbackNote {
			return nil, shotDataError("Note must be text up to 500 characters.")
		}
		note = text
	}
	return map[string]any{
		"helpful":      helpful,
		"reasons":      reasons,
		"note":         strings.TrimSpace(note),
		"submitted_at": time.Now().Format(time.RFC3339),
	}, nil
}

// appendFeedbackLog writes one shot and its feedback to feedback.jsonl.
func appendFeedbackLog(record *Record) error {
	feedbackLogLock.Lock()
	defer feedbackLogLock.Unlock()
	entry := map[string]any{
		"shot_id":     record.ID,
		"received_at": record.Received,
		"device":      record.Device,
		"club":        record.Club,
		"shot":        record.Shot,
		"analysis":    record.Analysis,
		"feedback":    record.Feedback,
	}
	line, err := json.Marshal(entry)
	if err != nil {
		return err
	}
	file, err := os.OpenFile(feedbackLogPath(), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer file.Close()
	_, err = file.Write(append(line, '\n'))
	return err
}
