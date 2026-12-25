package main

import (
	"math"
	"testing"
)

func TestZeroSpinAxisGivesNoFaceToPath(t *testing.T) {
	shot := Measurements{"ball_speed": ptr(150), "spin_rate": ptr(2500), "spin_axis": ptr(0)}
	estimate := estimateImpact(shot, "Driver")
	if estimate == nil {
		t.Fatal("expected an estimate")
	}
	massRatio := ballMassG / driverClubMassG
	expected := math.Atan(2500*(1+driverCOR)/(spinConstant*150*(1+massRatio))) * 180 / math.Pi
	if math.Abs(estimate.SpinLoft-expected) > 1e-6 {
		t.Fatalf("spin loft %v, want %v", estimate.SpinLoft, expected)
	}
	if math.Abs(estimate.FaceToPath) > 1e-9 {
		t.Fatalf("face to path %v, want 0", estimate.FaceToPath)
	}
}

func TestEstimateSatisfiesLoftEquation(t *testing.T) {
	shot := Measurements{"ball_speed": ptr(140), "spin_rate": ptr(3000), "spin_axis": ptr(6)}
	estimate := estimateImpact(shot, "Driver")
	if estimate == nil {
		t.Fatal("expected an estimate")
	}
	loft := estimate.SpinLoft * math.Pi / 180
	ratio := (estimate.FaceToPath * math.Pi / 180) / loft
	massRatio := ballMassG / driverClubMassG
	obliqueness := math.Atan(3000 * (1 + driverCOR) / (spinConstant * 140 * (1 + massRatio)))
	left := math.Cos(loft) * math.Cos(ratio*loft)
	if math.Abs(left-math.Cos(obliqueness)) > 1e-8 {
		t.Fatalf("equation residual %v", left-math.Cos(obliqueness))
	}
}

func TestPositiveSpinAxisGivesPositiveFaceToPath(t *testing.T) {
	shot := Measurements{"ball_speed": ptr(150), "spin_rate": ptr(2500), "spin_axis": ptr(5)}
	estimate := estimateImpact(shot, "Driver")
	if estimate == nil || estimate.FaceToPath <= 0 {
		t.Fatalf("expected positive face to path, got %+v", estimate)
	}
}

func TestMissingOrDegenerateInputsGiveNoEstimate(t *testing.T) {
	cases := []Measurements{
		{"ball_speed": nil, "spin_rate": ptr(2500), "spin_axis": ptr(0)},
		{"ball_speed": ptr(150), "spin_rate": nil, "spin_axis": ptr(0)},
		{"ball_speed": ptr(150), "spin_rate": ptr(2500), "spin_axis": nil},
		{"ball_speed": ptr(150), "spin_rate": ptr(2500), "spin_axis": ptr(90)}, // pure sidespin
		{"ball_speed": ptr(0), "spin_rate": ptr(2500), "spin_axis": ptr(0)},
		{"ball_speed": ptr(150), "spin_rate": ptr(0), "spin_axis": ptr(0)},
	}
	for i, shot := range cases {
		if estimate := estimateImpact(shot, "Driver"); estimate != nil {
			t.Fatalf("case %d: expected no estimate, got %+v", i, estimate)
		}
	}
}

func TestParseImpactRejectsBadValues(t *testing.T) {
	if _, err := parseImpact(map[string]any{"vertical_mm": "high"}); err == nil {
		t.Fatal("expected an error for a non-numeric impact")
	}
	impact, err := parseImpact(map[string]any{"vertical_mm": 2.0, "horizontal_mm": -3.0})
	if err != nil || impact == nil || impact.VerticalMM != 2 || impact.HorizontalMM != -3 {
		t.Fatalf("unexpected impact %+v, %v", impact, err)
	}
}

func ptr(value float64) *float64 { return &value }
