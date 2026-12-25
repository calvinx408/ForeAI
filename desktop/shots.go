package main

import (
	"math"
	"strings"
	"unicode"
)

// Measurements is one shot's numbers. A nil value means the monitor didn't report it.
type Measurements map[string]*float64

// fieldAliases lists the names accepted for each field in manual shot JSON.
var fieldAliases = map[string][]string{
	"ball_speed":      {"ballspeed", "ball_speed"},
	"launch_angle":    {"launchangle", "vla", "vertical_launch_angle"},
	"spin_rate":       {"spinrate", "totalspin", "total_spin"},
	"spin_axis":       {"spinaxis", "spin_axis"},
	"dynamic_loft":    {"dynamicloft", "dynamic_loft", "loft"},
	"angle_of_attack": {"angleofattack", "angle_of_attack", "aoa"},
	"face_to_path":    {"facetopath", "face_to_path"},
	"club_speed":      {"clubspeed", "club_speed"},
	"carry_distance":  {"carrydistance", "carry_distance", "carry"},
}

// gsProFields lists the GSPro OpenConnect v1 names for each field, and whether they sit under BallData or ClubData.
type gsProField struct {
	group string
	keys  []string
}

var gsProFields = map[string]gsProField{
	"ball_speed":      {"ball", []string{"Speed"}},
	"launch_angle":    {"ball", []string{"VLA", "LaunchAngle"}},
	"spin_rate":       {"ball", []string{"TotalSpin", "SpinRate"}},
	"spin_axis":       {"ball", []string{"SpinAxis"}},
	"dynamic_loft":    {"club", []string{"Loft", "DynamicLoft"}},
	"angle_of_attack": {"club", []string{"AngleOfAttack"}},
	"club_speed":      {"club", []string{"Speed"}},
	"carry_distance":  {"ball", []string{"CarryDistance"}},
}

// shotFields is the order fields are read in; it matches the Python version's field list.
var shotFields = []string{
	"ball_speed", "launch_angle", "spin_rate", "spin_axis", "dynamic_loft",
	"angle_of_attack", "face_to_path", "club_speed", "carry_distance",
}

// ShotDataError is a problem with the shot data the user sent; its message is shown to them.
type ShotDataError struct{ Message string }

func (e *ShotDataError) Error() string { return e.Message }

func shotDataError(message string) error { return &ShotDataError{Message: message} }

// keyOf lowercases a name and drops everything that isn't a letter or digit.
func keyOf(value string) string {
	var builder strings.Builder
	for _, char := range value {
		if unicode.IsLetter(char) || unicode.IsDigit(char) {
			builder.WriteRune(unicode.ToLower(char))
		}
	}
	return builder.String()
}

func numberOf(value any) *float64 {
	number, ok := value.(float64)
	if !ok || math.IsNaN(number) || math.IsInf(number, 0) {
		return nil
	}
	return &number
}

// findValue returns the first number whose normalized key is one of the aliases.
func findValue(source map[string]any, aliases map[string]bool) *float64 {
	for key, value := range source {
		if aliases[keyOf(key)] {
			if number := numberOf(value); number != nil {
				return number
			}
		}
	}
	return nil
}

func aliasSet(names ...[]string) map[string]bool {
	set := map[string]bool{}
	for _, group := range names {
		for _, name := range group {
			set[name] = true
		}
	}
	return set
}

func keysToSet(keys []string) map[string]bool {
	set := map[string]bool{}
	for _, key := range keys {
		set[keyOf(key)] = true
	}
	return set
}

// normalizeShot turns GSPro-style or manual JSON into the app's shot fields.
func normalizeShot(payload any) (Measurements, error) {
	object, ok := payload.(map[string]any)
	if !ok {
		return nil, shotDataError("Shot data must be a JSON object.")
	}
	ball, ok1 := objectOr(object, "BallData", "ballData")
	club, ok2 := objectOr(object, "ClubData", "clubData")
	if !ok1 || !ok2 {
		return nil, shotDataError("BallData and ClubData must be JSON objects.")
	}

	normalized := Measurements{}
	for _, field := range shotFields {
		aliases := fieldAliases[field]
		if field == "face_to_path" {
			normalized[field] = findValue(object, aliasSet(aliases))
			if normalized[field] == nil {
				normalized[field] = findValue(club, aliasSet(aliases))
			}
			continue
		}
		value := findValue(object, aliasSet(aliases))
		if value == nil {
			gs := gsProFields[field]
			nested := ball
			if gs.group == "club" {
				nested = club
			}
			value = findValue(nested, mergeSets(keysToSet(gs.keys), aliasSet(aliases)))
		}
		normalized[field] = value
	}

	if normalized["spin_rate"] == nil {
		backSpin := findValue(ball, map[string]bool{"backspin": true})
		sideSpin := findValue(ball, map[string]bool{"sidespin": true})
		if backSpin != nil && sideSpin != nil {
			total := math.Hypot(*backSpin, *sideSpin)
			normalized["spin_rate"] = &total
		}
	}

	if normalized["face_to_path"] == nil {
		faceToTarget := findValue(club, map[string]bool{"facetotarget": true})
		clubPath := findValue(club, map[string]bool{"path": true})
		if faceToTarget != nil && clubPath != nil {
			difference := *faceToTarget - *clubPath
			normalized["face_to_path"] = &difference
		}
	}

	if normalized["ball_speed"] == nil && normalized["carry_distance"] == nil {
		return nil, shotDataError("Include at least ball_speed or carry_distance.")
	}
	count := 0
	for _, value := range normalized {
		if value != nil {
			count++
		}
	}
	if count < 2 {
		return nil, shotDataError("Include at least two measured shot fields.")
	}
	return normalized, nil
}

func objectOr(object map[string]any, names ...string) (map[string]any, bool) {
	for _, name := range names {
		if value, ok := object[name]; ok {
			nested, isObject := value.(map[string]any)
			return nested, isObject
		}
	}
	return map[string]any{}, true
}

func mergeSets(a, b map[string]bool) map[string]bool {
	merged := map[string]bool{}
	for key := range a {
		merged[key] = true
	}
	for key := range b {
		merged[key] = true
	}
	return merged
}
