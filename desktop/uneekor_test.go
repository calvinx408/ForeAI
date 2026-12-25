package main

import "testing"

func TestParseShotInfoConvertsUnits(t *testing.T) {
	info := map[string]any{"data": map[string]any{
		"ball_speed": 50.0, "launch_angle": 14.2, "back_spin": 2800.0, "side_spin": 0.0,
		"club_speed": 40.0, "carry": 200.0, "total": 210.0,
		"face_angle": 99999.0, "loft": 99999.0,
	}}
	shot := parseShotInfo(info)
	if shot == nil {
		t.Fatal("expected a shot")
	}
	if *shot["ball_speed"] < 111.8 || *shot["ball_speed"] > 111.9 {
		t.Fatalf("ball speed %v not converted to mph", *shot["ball_speed"])
	}
	if shot["spin_rate"] == nil || *shot["spin_rate"] != 2800 {
		t.Fatal("spin must come from back and side spin, not total distance")
	}
	if shot["dynamic_loft"] != nil || shot["face_to_path"] != nil {
		t.Fatal("LITE fields must stay empty")
	}
}

func TestNotMeasuredIsTreatedAsMissing(t *testing.T) {
	shot := parseShotInfo(map[string]any{"data": map[string]any{"ball_speed": 99999.0, "carry": 100.0, "launch_angle": 12.0}})
	if shot["ball_speed"] != nil {
		t.Fatal("99999 must count as missing")
	}
	if !usable(shot) {
		t.Fatal("carry plus one more value should be usable")
	}
}
