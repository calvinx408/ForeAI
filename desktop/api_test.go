package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func newTestAPI(t *testing.T) (*API, *AppState) {
	state := NewAppState()
	return &API{state: state, shotDir: t.TempDir()}, state
}

func postJSON(api *API, path, body string) *httptest.ResponseRecorder {
	request := httptest.NewRequest(http.MethodPost, path, bytes.NewBufferString(body))
	request.Header.Set("Content-Type", "application/json")
	recorder := httptest.NewRecorder()
	api.ServeHTTP(recorder, request)
	return recorder
}

func TestSettingsSwitchesCoachingOff(t *testing.T) {
	api, state := newTestAPI(t)
	response := postJSON(api, "/api/settings", `{"ai_enabled": false}`)
	if response.Code != http.StatusOK {
		t.Fatalf("status %d: %s", response.Code, response.Body.String())
	}
	if _, _, enabled := state.Settings(); enabled {
		t.Fatal("coaching should be off")
	}
	// A test shot still records while coaching is off; it just isn't coached.
	test := postJSON(api, "/api/analyze", `{"shot":{"ball_speed":100,"launch_angle":12}}`)
	if test.Code != http.StatusAccepted {
		t.Fatalf("expected 202 while off, got %d: %s", test.Code, test.Body.String())
	}
	if !strings.Contains(test.Body.String(), `"status":"off"`) {
		t.Fatalf("expected status off in %s", test.Body.String())
	}
}

func TestRecordedShotHasOffStatusWhenCoachingIsOff(t *testing.T) {
	_, state := newTestAPI(t)
	state.aiEnabled = false
	record := state.AddShot(Measurements{"ball_speed": ptr(100)}, "Test", "m", "Driver", nil, nil, nil)
	if record.Status != "off" {
		t.Fatalf("status %q, want off", record.Status)
	}
}

func TestShotsEndpointReturnsJSON(t *testing.T) {
	api, _ := newTestAPI(t)
	request := httptest.NewRequest(http.MethodGet, "/api/shots", nil)
	recorder := httptest.NewRecorder()
	api.ServeHTTP(recorder, request)
	var body map[string]any
	if err := json.Unmarshal(recorder.Body.Bytes(), &body); err != nil {
		t.Fatalf("invalid JSON: %v", err)
	}
	if _, ok := body["shots"]; !ok || !strings.Contains(recorder.Body.String(), "\"shots\"") {
		t.Fatalf("missing shots key: %s", recorder.Body.String())
	}
}

func TestBadImpactIsRejected(t *testing.T) {
	api, _ := newTestAPI(t)
	response := postJSON(api, "/api/analyze", `{"shot":{"ball_speed":100,"launch_angle":12},"impact":{"vertical_mm":"high"}}`)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("expected 400, got %d", response.Code)
	}
}
