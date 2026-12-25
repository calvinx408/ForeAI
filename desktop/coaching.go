package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"regexp"
	"strings"
	"unicode/utf8"
)

var fixTypes = []string{"tee height", "ball position", "dynamic loft", "club path", "grip", "tempo"}

// coachingSchema is sent to Ollama so it returns the coaching answer in this shape.
var coachingSchema = map[string]any{
	"type": "object",
	"properties": map[string]any{
		"fault":     map[string]any{"type": "string"},
		"cause":     map[string]any{"type": "string"},
		"fix_type":  map[string]any{"type": "string", "enum": fixTypes},
		"fix":       map[string]any{"type": "string"},
		"good_range": map[string]any{"type": "boolean"},
		"next_gain": map[string]any{"type": "string"},
	},
	"required": []string{"fault", "cause", "fix_type", "fix", "good_range", "next_gain"},
}

// categoryTerms are the words a fix must use to match its fix_type.
var categoryTerms = map[string][]string{
	"tee height":    {"tee"},
	"ball position": {"ball"},
	"dynamic loft":  {"loft"},
	"club path":     {"path"},
	"grip":          {"grip"},
	"tempo":         {"tempo", "rhythm", "pace"},
}

const (
	violationOneAction = "fix must contain exactly one action and no alternatives"
	violationStagnant  = "a good-range fix must change something, not maintain it"
	violationNoGain    = "next_gain must name one marginal improvement"
	violationGainType  = "next_gain must match the selected fix_type"
	violationFixType   = "fix must match its selected fix_type by using the word"

	goodRangeFix  = "Make your transition from the top of the swing a little smoother and quicker. Start the downswing by moving your hips toward the target while your arms stay relaxed. Try swinging to a balanced finish where you can hold your pose for three seconds."
	goodRangeGain = "A small tempo improvement may add club speed without disturbing your current launch and direction."
)

// goodRangeCoaching is the safe answer for a shot that is already good.
func goodRangeCoaching(club, cause string) map[string]any {
	return map[string]any{
		"fault":      fmt.Sprintf("Already in a good range for your %s.", club),
		"cause":      cause,
		"fix_type":   "tempo",
		"fix":        goodRangeFix,
		"good_range": true,
		"next_gain":  goodRangeGain,
	}
}

// correctionPrompt tells the model what was actually wrong, so retries can fix it.
func correctionPrompt(violations []string) string {
	parts := []string{"Correct your previous answer and keep the same required JSON shape."}
	if contains(violations, violationOneAction) {
		parts = append(parts, "Its fix contains more than one option or action, or is too brief for a new golfer. Replace it with one action named in plain words, followed by two or three short practical cues on the range. Do not use the words 'or', 'either', or 'alternatively'. Do not combine a clubface adjustment with a path, loft, tee, or ball-position change.")
	}
	if contains(violations, violationStagnant) {
		parts = append(parts, "The shot is already in a good range, so do not tell the golfer to keep doing the same thing. In fix and next_gain, name one small change to try next that could gain a little more, and do not use the words 'maintain', 'keep current', 'continue current', or 'no change'.")
	}
	parts = append(parts, "Fix every one of these problems: "+strings.Join(violations, "; ")+".")
	return strings.Join(parts, " ")
}

func offersAlternatives(text string) bool {
	return containsAny(strings.ToLower(text), []string{" or ", "either ", "alternatively"})
}

var sentencePattern = regexp.MustCompile(`[^.!?]+[.!?]*`)

// singleAction drops sentences that offer alternatives and keeps at most four. It returns ""
// when the first sentence, which names the action, is itself a choice.
func singleAction(fix string) string {
	var kept []string
	for i, sentence := range sentencePattern.FindAllString(strings.TrimSpace(fix), -1) {
		if offersAlternatives(sentence) {
			if i == 0 {
				return ""
			}
			continue
		}
		if len(kept) < 4 {
			kept = append(kept, strings.TrimSpace(sentence))
		}
	}
	return strings.Join(kept, " ")
}

// salvage returns usable coaching from a last answer that only broke minor rules, or nil.
func salvage(result map[string]any, violations []string, club string) map[string]any {
	goodRange, _ := result["good_range"].(bool)
	for _, violation := range violations {
		if strings.HasPrefix(violation, violationFixType) {
			continue
		}
		if violation == violationOneAction {
			if !goodRange {
				fix, _ := result["fix"].(string)
				result["fix"] = singleAction(fix)
				if result["fix"] == "" {
					return nil
				}
			}
			continue
		}
		minor := violation == violationStagnant || violation == violationNoGain || violation == violationGainType
		if !goodRange || !minor {
			return nil
		}
	}
	if goodRange {
		cause, _ := result["cause"].(string)
		return goodRangeCoaching(club, cause)
	}
	// At most the label word is missing now. Keep the advice, and relabel it if it clearly names
	// another category. "ball" is skipped because most fixes mention the ball.
	fix, _ := result["fix"].(string)
	var named []string
	for _, kind := range fixTypes {
		if kind != "ball position" && containsAny(strings.ToLower(fix), categoryTerms[kind]) {
			named = append(named, kind)
		}
	}
	if len(named) == 1 {
		result["fix_type"] = named[0]
	}
	result["next_gain"] = ""
	return result
}

// driverInGoodRange is the built-in check for a driver shot that needs no coaching.
func driverInGoodRange(shot Measurements) bool {
	ballSpeed, clubSpeed, launch := shot["ball_speed"], shot["club_speed"], shot["launch_angle"]
	spin, loft, attack := shot["spin_rate"], shot["dynamic_loft"], shot["angle_of_attack"]
	faceToPath, spinAxis := shot["face_to_path"], shot["spin_axis"]
	if ballSpeed == nil || clubSpeed == nil || launch == nil || spin == nil ||
		loft == nil || attack == nil || faceToPath == nil || spinAxis == nil {
		return false
	}
	smash := 0.0
	if *clubSpeed != 0 {
		smash = *ballSpeed / *clubSpeed
	}
	return smash >= 1.42 && smash <= 1.53 &&
		*launch >= 10 && *launch <= 17 &&
		*spin >= 1800 && *spin <= 3000 &&
		*loft >= 12 && *loft <= 20 &&
		*attack >= 0 && *attack <= 5 &&
		math.Abs(*faceToPath) <= 2 &&
		math.Abs(*spinAxis) <= 6
}

// analyzeShot returns coaching for one shot.
func analyzeShot(shot Measurements, model, club string) (map[string]any, error) {
	if club == "Driver" && driverInGoodRange(shot) {
		return goodRangeCoaching(club, "Your ball speed, launch, spin, and direction numbers are all in broadly useful driver ranges, so no major limiter stands out."), nil
	}
	return analyzeWithOllama(shot, model, club)
}

// analyzeWithOllama asks the model for coaching and retries up to three times if its answer breaks a rule.
func analyzeWithOllama(shot Measurements, model, club string) (map[string]any, error) {
	trimmed := strings.TrimSpace(model)
	if trimmed == "" || utf8.RuneCountInString(model) > 120 {
		return nil, errors.New("Enter a valid Ollama model name.")
	}
	shotJSON, _ := json.Marshal(withClub(club, shot))
	baseMessages := []map[string]string{
		{"role": "system", "content": systemPrompt},
		{"role": "user", "content": string(shotJSON)},
	}

	var previousViolations []string
	var previousResponse string
	for attempt := 0; attempt < 3; attempt++ {
		messages := append([]map[string]string(nil), baseMessages...)
		if len(previousViolations) > 0 {
			messages = append(messages,
				map[string]string{"role": "assistant", "content": previousResponse},
				map[string]string{"role": "user", "content": correctionPrompt(previousViolations)},
			)
		}
		temperature := 0.0
		if attempt > 0 {
			temperature = 0.5
		}
		response, err := ollamaJSON("/api/chat", map[string]any{
			"model":    trimmed,
			"stream":   false,
			"think":    false,
			"format":   coachingSchema,
			"options":  map[string]any{"temperature": temperature, "num_predict": 256},
			"messages": messages,
		})
		if err != nil {
			return nil, err
		}
		message, _ := response["message"].(map[string]any)
		content, ok := message["content"].(string)
		if !ok {
			return nil, errors.New("Ollama did not return a coaching response.")
		}
		var result map[string]any
		if err := json.Unmarshal([]byte(stripThinking(content)), &result); err != nil {
			return nil, errors.New("Ollama returned malformed coaching JSON.")
		}
		if result == nil || !hasRequired(result) {
			return nil, errors.New("Ollama returned an incomplete coaching response.")
		}
		fixType, _ := result["fix_type"].(string)
		if !contains(fixTypes, fixType) {
			return nil, errors.New("Ollama returned an unsupported type of swing fix.")
		}
		fault, okFault := result["fault"].(string)
		cause, okCause := result["cause"].(string)
		fix, okFix := result["fix"].(string)
		nextGain, okNext := result["next_gain"].(string)
		goodRange, okGood := result["good_range"].(bool)
		if !okFault || !okCause || !okFix || !okNext || !okGood {
			return nil, errors.New("Ollama returned a coaching response in the wrong format.")
		}

		violations := coachingViolations(fault, cause, fix, nextGain, fixType, goodRange)
		if len(violations) == 0 {
			if goodRange {
				result["fault"] = fmt.Sprintf("Already in a good range for your %s.", club)
			} else {
				result["next_gain"] = ""
			}
			return result, nil
		}
		if attempt == 2 {
			if salvaged := salvage(result, violations, club); salvaged != nil {
				return salvaged, nil
			}
			return nil, errors.New("Ollama could not produce an actionable coaching response: " + strings.Join(violations, "; "))
		}
		previousViolations = violations
		previousResponse = content
	}
	return nil, errors.New("Ollama did not return a coaching response.")
}

func hasRequired(result map[string]any) bool {
	for _, key := range []string{"fault", "cause", "fix_type", "fix", "good_range", "next_gain"} {
		if _, ok := result[key]; !ok {
			return false
		}
	}
	return true
}

// coachingViolations lists every rule the answer breaks. An empty list means it passes.
func coachingViolations(fault, cause, fix, nextGain, fixType string, goodRange bool) []string {
	var violations []string
	if strings.TrimSpace(fault) == "" || strings.TrimSpace(cause) == "" || strings.TrimSpace(fix) == "" {
		violations = append(violations, "fault, cause, and fix must not be empty")
	}
	lowerFix := strings.ToLower(fix)
	if offersAlternatives(fix) || strings.Count(lowerFix, ".") > 4 {
		violations = append(violations, violationOneAction)
	}
	terms := categoryTerms[fixType]
	if !containsAny(lowerFix, terms) {
		violations = append(violations, fmt.Sprintf("%s '%s'", violationFixType, terms[0]))
	}
	if goodRange {
		lowerNext := strings.ToLower(nextGain)
		stagnant := []string{"maintain", "keep current", "continue current", "no change"}
		if lowerNext == "" {
			violations = append(violations, violationNoGain)
		}
		if containsAny(lowerFix, stagnant) || containsAny(lowerNext, stagnant) {
			violations = append(violations, violationStagnant)
		}
		if !containsAny(lowerNext, terms) {
			violations = append(violations, violationGainType)
		}
	} else if strings.Contains(strings.ToLower(fault), "good range") {
		violations = append(violations, "fault must not say good range when good_range is false")
	}
	return violations
}

func containsAny(text string, phrases []string) bool {
	for _, phrase := range phrases {
		if strings.Contains(text, phrase) {
			return true
		}
	}
	return false
}

func contains(values []string, target string) bool {
	for _, value := range values {
		if value == target {
			return true
		}
	}
	return false
}
