package main

import "testing"

func TestNormalizesGSProNames(t *testing.T) {
	payload := map[string]any{
		"BallData": map[string]any{"Speed": 150.0, "SpinAxis": 3.0, "TotalSpin": 2500.0, "VLA": 12.0, "CarryDistance": 230.0},
		"ClubData": map[string]any{"Speed": 104.0, "Loft": 16.8, "AngleOfAttack": 1.5, "FaceToTarget": 2.0, "Path": -1.0},
	}
	shot, err := normalizeShot(payload)
	if err != nil {
		t.Fatal(err)
	}
	if *shot["ball_speed"] != 150 || *shot["dynamic_loft"] != 16.8 {
		t.Fatalf("unexpected fields: %+v", shot)
	}
	if shot["face_to_path"] == nil || *shot["face_to_path"] != 3 {
		t.Fatalf("expected face to path 3 from face-to-target minus path, got %v", shot["face_to_path"])
	}
}

func TestRejectsTooFewFields(t *testing.T) {
	if _, err := normalizeShot(map[string]any{"ball_speed": 100.0}); err == nil {
		t.Fatal("expected an error with one field")
	}
	if _, err := normalizeShot(map[string]any{"launch_angle": 12.0, "spin_rate": 2000.0}); err == nil {
		t.Fatal("expected an error without ball speed or carry")
	}
}
