package main

import (
	"encoding/json"
	"os"
	"reflect"
	"testing"
)

// These cases fix the words the coach gives for known shots.
func TestDiagnosisMatchesTheSharedCases(t *testing.T) {
	data, err := os.ReadFile("testdata/diagnosis_cases.json")
	if err != nil {
		t.Fatal(err)
	}
	var cases []struct {
		Club     string         `json:"club"`
		Shot     Measurements   `json:"shot"`
		Expected map[string]any `json:"expected"`
		Facts    string         `json:"facts"`
	}
	if err := json.Unmarshal(data, &cases); err != nil {
		t.Fatal(err)
	}
	if len(cases) < 50 {
		t.Fatalf("only %d cases", len(cases))
	}
	for i, item := range cases {
		if got := diagnose(item.Shot, item.Club); !reflect.DeepEqual(got, item.Expected) {
			t.Errorf("case %d (%s):\n got %v\nwant %v", i, item.Club, got, item.Expected)
		}
		if got := shotFacts(item.Shot, item.Club); got != item.Facts {
			t.Errorf("case %d facts:\n got %s\nwant %s", i, got, item.Facts)
		}
	}
}

func TestAnalyzeShotExplainsMissingNumbers(t *testing.T) {
	if _, err := analyzeShot(Measurements{"ball_speed": ptr(100)}, "Driver"); err == nil {
		t.Fatal("a shot with one number should not be judged")
	}
}

func TestAppClubName(t *testing.T) {
	for name, want := range map[string]string{
		"IRON7": "7 Iron", "iron7": "7 Iron", "WEDGE_PITCHING": "Pitching Wedge", "WEDGE_52": "Gap Wedge",
		"WEDGE_60": "Lob Wedge", "DRIVER": "Driver",
	} {
		if got := appClubName(name); got != want {
			t.Errorf("appClubName(%q) = %q, want %q", name, got, want)
		}
	}
}
