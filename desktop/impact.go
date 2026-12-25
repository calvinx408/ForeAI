package main

import "math"

// This estimates spin loft and face-to-path from launch data, for monitors that don't measure them.
// It is an estimate, not a measurement. See foreai/impact_estimate.py for the same method in Python.

const (
	spinConstant      = 160.0
	driverCOR         = 0.83
	driverClubMassG   = 200.0
	ironCOR           = 0.77
	ironClubMassG     = 256.0
	ballMassG         = 46.0
	maxNewtonSteps    = 60
	newtonTolerance   = 1e-10
)

// Estimates is an estimated spin loft and face-to-path, in degrees.
type Estimates struct {
	SpinLoft   float64 `json:"spin_loft"`
	FaceToPath float64 `json:"face_to_path"`
}

// ImpactLocation is where the ball struck the face, in millimetres from the sweet spot.
// Positive vertical is high, positive horizontal is toward the toe.
type ImpactLocation struct {
	VerticalMM   float64 `json:"vertical_mm"`
	HorizontalMM float64 `json:"horizontal_mm"`
}

func clubConstants(club string) (float64, float64) {
	if club == "Driver" {
		return driverCOR, driverClubMassG
	}
	return ironCOR, ironClubMassG
}

// solveSpinLoft solves cos(Phi) = cos(L) * cos(r * L) for L in radians, by Newton's method.
func solveSpinLoft(obliqueness, ratio float64) (float64, bool) {
	target := math.Cos(obliqueness)
	loft := obliqueness
	for step := 0; step < maxNewtonSteps; step++ {
		residual := math.Cos(loft)*math.Cos(ratio*loft) - target
		slope := -ratio*math.Cos(loft)*math.Sin(ratio*loft) - math.Cos(ratio*loft)*math.Sin(loft)
		if slope == 0 {
			return 0, false
		}
		delta := residual / slope
		loft -= delta
		if math.IsNaN(loft) || math.IsInf(loft, 0) || loft <= 0 || loft >= math.Pi/2 {
			return 0, false
		}
		if math.Abs(delta) < newtonTolerance {
			return loft, true
		}
	}
	return 0, false
}

// estimateImpact returns estimated spin loft and face-to-path, or nil when the inputs don't allow it.
func estimateImpact(shot Measurements, club string) *Estimates {
	ballSpeed, spin, spinAxis := shot["ball_speed"], shot["spin_rate"], shot["spin_axis"]
	if ballSpeed == nil || spin == nil || spinAxis == nil {
		return nil
	}
	if *ballSpeed <= 0 || *spin <= 0 {
		return nil
	}

	cor, clubMass := clubConstants(club)
	massRatio := ballMassG / clubMass
	tanObliqueness := *spin * (1 + cor) / (spinConstant * *ballSpeed * (1 + massRatio))
	obliqueness := math.Atan(tanObliqueness)
	if obliqueness <= 0 {
		return nil
	}

	axis := *spinAxis * math.Pi / 180
	if math.Abs(math.Cos(axis)) < 1e-6 {
		return nil // Pure sidespin: the ratio is undefined.
	}
	ratio := math.Tan(axis) * (tanObliqueness / obliqueness)

	spinLoft, ok := solveSpinLoft(obliqueness, ratio)
	if !ok {
		return nil
	}
	return &Estimates{
		SpinLoft:   spinLoft * 180 / math.Pi,
		FaceToPath: ratio * spinLoft * 180 / math.Pi,
	}
}

// parseImpact reads the optional impact object from manual shot JSON.
func parseImpact(value any) (*ImpactLocation, error) {
	if value == nil {
		return nil, nil
	}
	object, ok := value.(map[string]any)
	if !ok {
		return nil, shotDataError("Impact needs numeric vertical_mm and horizontal_mm values.")
	}
	vertical, okVertical := object["vertical_mm"].(float64)
	horizontal, okHorizontal := object["horizontal_mm"].(float64)
	if !okVertical || !okHorizontal || math.IsNaN(vertical) || math.IsNaN(horizontal) {
		return nil, shotDataError("Impact needs numeric vertical_mm and horizontal_mm values.")
	}
	return &ImpactLocation{VerticalMM: vertical, HorizontalMM: horizontal}, nil
}
