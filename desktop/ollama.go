package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"net/http"
	"regexp"
	"strings"
	"time"
)

var ollamaClient = &http.Client{Timeout: 180 * time.Second}

// ollamaJSON calls the local Ollama server. A nil body makes it a GET.
func ollamaJSON(path string, body any) (map[string]any, error) {
	url := strings.TrimRight(ollamaURL, "/") + path
	var request *http.Request
	var err error
	if body == nil {
		request, err = http.NewRequest(http.MethodGet, url, nil)
	} else {
		encoded, marshalErr := json.Marshal(body)
		if marshalErr != nil {
			return nil, marshalErr
		}
		request, err = http.NewRequest(http.MethodPost, url, bytes.NewReader(encoded))
		if err == nil {
			request.Header.Set("Content-Type", "application/json")
		}
	}
	if err != nil {
		return nil, err
	}

	response, err := ollamaClient.Do(request)
	if err != nil {
		return nil, fmt.Errorf("Could not reach Ollama at %s. Start Ollama and make sure a model is installed.", ollamaURL)
	}
	defer response.Body.Close()
	data, err := io.ReadAll(response.Body)
	if err != nil {
		return nil, fmt.Errorf("Ollama returned an invalid response: %v", err)
	}
	if response.StatusCode >= 400 {
		detail := strings.TrimSpace(string(data))
		if detail == "" {
			detail = response.Status
		}
		return nil, fmt.Errorf("Ollama returned HTTP %d: %s", response.StatusCode, detail)
	}
	var result map[string]any
	if err := json.Unmarshal(data, &result); err != nil || result == nil {
		return nil, errors.New("Ollama returned an unexpected response.")
	}
	return result, nil
}

var thinkingBlock = regexp.MustCompile(`(?s)<think>.*?</think>`)

// stripThinking removes a model's <think>...</think> reasoning, leaving only the answer.
func stripThinking(text string) string {
	return strings.TrimSpace(thinkingBlock.ReplaceAllString(text, ""))
}

// answerFollowup asks the coach a question about one shot, using the conversation so far.
func answerFollowup(context followupContext, question string) (string, error) {
	history := context.Followups
	if len(history) > maxHistoryTurns {
		history = history[len(history)-maxHistoryTurns:]
	}
	shotText, _ := json.Marshal(withClub(context.Club, context.Shot))
	coaching := "No coaching was given for this shot. Answer from the shot data alone."
	if context.Analysis != nil {
		coachingText, _ := json.Marshal(context.Analysis)
		coaching = fmt.Sprintf("Coaching already given: %s", coachingText)
	}

	messages := []map[string]string{
		{"role": "system", "content": followupSystemPrompt},
		{"role": "user", "content": fmt.Sprintf("Shot data: %s\nFacts about this shot:\n%s\n%s", shotText, shotFacts(context.Shot, context.Club), coaching)},
		{"role": "assistant", "content": "Understood. What would you like to know about this shot?"},
	}
	for _, turn := range history {
		messages = append(messages,
			map[string]string{"role": "user", "content": fmt.Sprint(turn["question"])},
			map[string]string{"role": "assistant", "content": fmt.Sprint(turn["answer"])},
		)
	}
	messages = append(messages, map[string]string{"role": "user", "content": question})

	response, err := ollamaJSON("/api/chat", map[string]any{
		"model":    context.Model,
		"stream":   false,
		"think":    false,
		"options":  map[string]any{"temperature": 0.2, "num_predict": 400},
		"messages": messages,
	})
	if err != nil {
		return "", err
	}
	message, _ := response["message"].(map[string]any)
	content, ok := message["content"].(string)
	if !ok {
		return "", errors.New("Ollama did not return an answer.")
	}
	text := stripThinking(content)
	if text == "" {
		return "", errors.New("Ollama returned an empty answer.")
	}
	return text, nil
}

// withClub returns the shot's numbers, rounded for reading, with the club added.
func withClub(club string, shot Measurements) map[string]any {
	out := map[string]any{"club": club}
	for key, value := range shot {
		if value == nil {
			out[key] = nil
		} else {
			out[key] = math.Round(*value*10) / 10
		}
	}
	return out
}
