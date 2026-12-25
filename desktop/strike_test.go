package main

import (
	"encoding/json"
	"image"
	"image/color"
	"image/jpeg"
	"math"
	"os"
	"path/filepath"
	"testing"
)

// writeStrikePhoto draws a ball and a slanted bright line, upside down as VIEW saves them.
func writeStrikePhoto(t *testing.T, folder string, shift float64) {
	t.Helper()
	picture := image.NewGray(image.Rect(0, 0, 240, 180))
	for y := 0; y < 180; y++ {
		for x := 0; x < 240; x++ {
			level := uint8(30)
			if math.Hypot(float64(x)-150, float64(y)-90) < 32 {
				level = 200
			}
			// A 24 pixel line leaning 30 degrees, centered left of the ball.
			dx, dy := float64(x)-95, float64(y)-(95+shift)
			along, across := -dx*0.5-dy*0.866, dx*0.866-dy*0.5
			if math.Abs(along) < 12 && math.Abs(across) < 1.6 {
				level = 220
			}
			picture.SetGray(239-x, 179-y, color.Gray{Y: level})
		}
	}
	file, err := os.Create(filepath.Join(folder, strikePhotoFile))
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	if err := jpeg.Encode(file, picture, &jpeg.Options{Quality: 95}); err != nil {
		t.Fatal(err)
	}
}

func writeClub(t *testing.T, dir, number, club string) string {
	t.Helper()
	folder := filepath.Join(dir, number)
	if err := os.MkdirAll(folder, 0o755); err != nil {
		t.Fatal(err)
	}
	data, _ := json.Marshal(map[string]any{"user_info": map[string]any{"club_name": club}})
	if err := os.WriteFile(filepath.Join(folder, shotFileName), data, 0o600); err != nil {
		t.Fatal(err)
	}
	return folder
}

func TestMeasureStrikeFindsBallAndLine(t *testing.T) {
	folder := t.TempDir()
	writeStrikePhoto(t, folder, 0)
	reading, err := measureStrike(filepath.Join(folder, strikePhotoFile))
	if err != nil || reading == nil {
		t.Fatalf("reading %v, error %v", reading, err)
	}
	if math.Hypot(reading.BallX-150, reading.BallY-90) > 1 || math.Abs(reading.BallR-32) > 1 {
		t.Errorf("ball at %.1f, %.1f radius %.1f", reading.BallX, reading.BallY, reading.BallR)
	}
	if math.Abs(reading.Angle-30) > 4 || math.Abs(reading.StreakX-95) > 1.5 {
		t.Errorf("line at %.1f, angle %.1f", reading.StreakX, reading.Angle)
	}
}

func TestReadStrikeStatuses(t *testing.T) {
	dir := t.TempDir()
	writeClub(t, dir, "1", "driver")
	folder := writeClub(t, dir, "2", "iron7")
	if got := readStrike(dir, "1")["status"]; got != "unsupported" {
		t.Errorf("driver status %v", got)
	}
	if got := readStrike(dir, "2")["status"]; got != "no_photo" {
		t.Errorf("status without a photo %v", got)
	}
	writeStrikePhoto(t, folder, 0)
	if got := readStrike(dir, "2")["status"]; got != "few_shots" {
		t.Errorf("status with no other shots %v", got)
	}
}

func TestCompareStrike(t *testing.T) {
	var others []*strikeReading
	for i := 0; i < 12; i++ {
		others = append(others, &strikeReading{Angle: 30, OffsetMM: float64(i % 3)})
	}
	for offset, want := range map[float64]string{1: "usual", 10: "higher", -10: "lower"} {
		if got := compareStrike(&strikeReading{Angle: 30, OffsetMM: offset}, others)["label"]; got != want {
			t.Errorf("offset %.0f is %v, want %s", offset, got, want)
		}
	}
	if got := compareStrike(&strikeReading{Angle: 60}, others)["status"]; got != "unclear" {
		t.Errorf("odd angle status %v", got)
	}
}
