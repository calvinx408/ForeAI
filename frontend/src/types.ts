// Shapes returned by the Go API (desktop/). Keep these in sync with it:
// ShotRecord  <- desktop/state.go Record
// Analysis    <- coaching built in desktop/diagnosis.go
// Feedback    <- desktop/feedback.go validateFeedback
// Turn        <- desktop/state.go AddFollowup

export type Club = string;

export type CoreMetricKey =
  | "ball_speed"
  | "launch_angle"
  | "spin_rate"
  | "spin_axis"
  | "dynamic_loft"
  | "angle_of_attack"
  | "club_path"
  | "face_to_path"
  | "club_speed"
  | "carry_distance";

// Only Uneekor VIEW reports these, so manual and older shots may leave them out.
export type ExtraMetricKey =
  | "start_direction"
  | "carry_side"
  | "total_distance"
  | "apex"
  | "descent_angle";

export type MetricKey = CoreMetricKey | ExtraMetricKey;

// A measured value, or null (or absent, for extra metrics) when the monitor did not report it.
export type ShotData = Record<CoreMetricKey, number | null> &
  Partial<Record<ExtraMetricKey, number | null>>;

export type FixType =
  | "tee height"
  | "ball position"
  | "dynamic loft"
  | "club path"
  | "grip"
  | "tempo";

export interface Analysis {
  fault: string;
  cause: string;
  fix_type: FixType;
  fix: string;
  good_range: boolean;
  next_gain: string;
}

export type ShotStatus = "analyzing" | "complete" | "error" | "off";

export type FeedbackReason = "fault_wrong" | "cause_unclear" | "fix_unclear" | "other";

export interface FeedbackInput {
  helpful: boolean;
  reasons: FeedbackReason[];
  note: string;
}

export interface Feedback extends FeedbackInput {
  submitted_at: string;
}

export interface Turn {
  question: string;
  answer: string;
  asked_at: string;
}

// Estimated from launch data, not measured. Never sent to the coach.
export interface ShotEstimates {
  spin_loft: number;
  face_to_path: number;
}

export interface ShotRecord {
  id: string;
  device: string;
  club: Club;
  shot: ShotData;
  estimates: ShotEstimates | null;
  impact: { vertical_mm: number; horizontal_mm: number } | null;
  // VIEW's shot number. Absent for test shots and in the desktop app.
  saved_shot?: string | null;
  received_at: string;
  status: ShotStatus;
  analysis: Analysis | null;
  error: string | null;
  feedback: Feedback | null;
  followups: Turn[];
}

// desktop/strike.go readStrike(). Photo positions are in upright photo pixels.
export interface StrikeResponse {
  status: "ok" | "few_shots" | "unclear" | "no_photo" | "unavailable" | "unsupported";
  club?: string;
  wedge?: boolean;
  frames?: number;
  label?: "higher" | "lower" | "usual";
  position?: number;
  compared?: number;
  photo?: {
    width: number;
    height: number;
    ball_x: number;
    ball_y: number;
    ball_r: number;
    streak_x: number;
    streak_y: number;
    angle: number;
  };
}

export interface ShotsResponse {
  shots: ShotRecord[];
}

export interface StatusResponse {
  ai_enabled: boolean;
  ollama: {
    connected: boolean;
    models: string[];
    error?: string;
  };
  uneekor: {
    folder: string;
    found: boolean;
    shots_found: number;
    last_shot: string;
    club: Club;
  };
}

export interface SavedShot {
  number: string;
  club: string;
  shot_time: string;
  session_id: string;
  session_name: string;
  shot: ShotData;
}

export interface SessionSummary {
  id: string;
  name: string;
  started: string;
  count: number;
}

export interface SessionsResponse {
  sessions: SessionSummary[];
}

export interface SessionShotsResponse {
  shots: SavedShot[];
}
