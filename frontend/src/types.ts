// Shapes returned by app.py. Keep these in sync with the Python side:
// ShotRecord  <- AppState._public()
// Analysis    <- COACHING_SCHEMA
// Feedback    <- validate_feedback()
// Turn        <- _handle_followup()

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

export type ShotStatus = "analyzing" | "complete" | "error";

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

export interface ShotRecord {
  id: string;
  device: string;
  club: Club;
  shot: ShotData;
  received_at: string;
  status: ShotStatus;
  analysis: Analysis | null;
  error: string | null;
  feedback: Feedback | null;
  followups: Turn[];
}

export interface ShotsResponse {
  shots: ShotRecord[];
}

export interface StatusResponse {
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
