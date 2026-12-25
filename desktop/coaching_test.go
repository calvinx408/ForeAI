package main

import "testing"

func TestGoodRangeFixMustNotMaintain(t *testing.T) {
	violations := coachingViolations(
		"Already in a good range for your Driver.",
		"Your numbers look fine.",
		"Keep your current setup and swing as you are.",
		"Keep current tempo.",
		"tempo", true,
	)
	joined := ""
	for _, v := range violations {
		joined += v + "|"
	}
	if joined == "" || !contains(violations, "a good-range fix must change something, not maintain it") {
		t.Fatalf("expected a maintenance violation, got %v", violations)
	}
}

func TestOneActionFixPasses(t *testing.T) {
	violations := coachingViolations(
		"Tempo is quick.",
		"The swing starts fast.",
		"Set a slow tempo: count two beats before you turn back.",
		"",
		"tempo", false,
	)
	if len(violations) != 0 {
		t.Fatalf("expected no violations, got %v", violations)
	}
}

func TestFixMustUseCategoryWord(t *testing.T) {
	violations := coachingViolations("Fault.", "Cause.", "Move your hands forward.", "", "grip", false)
	if !contains(violations, "fix must match its selected fix_type by using the word 'grip'") {
		t.Fatalf("expected a category violation, got %v", violations)
	}
}

func TestSalvageKeepsAdviceMissingItsLabelWord(t *testing.T) {
	violations := []string{violationFixType + " 'tempo'"}
	got := salvage(map[string]any{"fix": "Hold the grip lightly.", "fix_type": "tempo", "good_range": false, "next_gain": "x"}, violations, "7 Iron")
	if got == nil || got["fix"] != "Hold the grip lightly." || got["fix_type"] != "grip" {
		t.Fatalf("expected the advice relabeled as grip, got %v", got)
	}
}

func TestSalvageGoodShotGetsSafeTip(t *testing.T) {
	violations := []string{violationFixType + " 'tempo'", violationGainType, violationStagnant}
	got := salvage(map[string]any{"cause": "Solid.", "fix": "Swing.", "fix_type": "tempo", "good_range": true}, violations, "Sand Wedge")
	if got == nil || got["fix"] != goodRangeFix || got["cause"] != "Solid." {
		t.Fatalf("expected the safe tip, got %v", got)
	}
}

func TestSalvageDropsExtraAlternatives(t *testing.T) {
	got := salvage(map[string]any{"fix": "Slow your tempo. Hum a tune or count to two. Hold your finish.", "fix_type": "tempo", "good_range": false}, []string{violationOneAction}, "7 Iron")
	if got == nil || got["fix"] != "Slow your tempo. Hold your finish." {
		t.Fatalf("expected the alternative dropped, got %v", got)
	}
}

func TestSalvageRejectsSeriousProblems(t *testing.T) {
	if salvage(map[string]any{"fix": "Do this or that.", "fix_type": "tempo", "good_range": false}, []string{violationOneAction}, "7 Iron") != nil {
		t.Fatal("two alternatives must still fail")
	}
}
