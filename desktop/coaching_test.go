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
