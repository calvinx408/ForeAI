import type { MetricKey } from "./types";

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, options);
  let data: { error?: string } & T = {} as { error?: string } & T;
  try {
    data = await response.json();
  } catch {
    // Non-JSON responses fall through to the generic error below.
  }
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status}).`);
  }
  return data;
}

export const getJson = <T>(url: string): Promise<T> => request<T>(url);

export const postJson = <T = unknown>(url: string, body: unknown): Promise<T> =>
  request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export interface MetricDef {
  key: MetricKey;
  label: string;
  unit: string;
}

// Display order and labels for the measured values on each shot.
export const METRICS: readonly MetricDef[] = [
  { key: "carry_distance", label: "Carry", unit: "yd" },
  { key: "total_distance", label: "Total", unit: "yd" },
  { key: "carry_side", label: "Offline (+R)", unit: "yd" },
  { key: "start_direction", label: "Start dir (+R)", unit: "°" },
  { key: "ball_speed", label: "Ball speed", unit: "mph" },
  { key: "club_speed", label: "Club speed", unit: "mph" },
  { key: "launch_angle", label: "Launch", unit: "°" },
  { key: "spin_rate", label: "Spin", unit: "rpm" },
  { key: "spin_axis", label: "Spin axis", unit: "°" },
  { key: "dynamic_loft", label: "Dynamic loft", unit: "°" },
  { key: "angle_of_attack", label: "Attack angle", unit: "°" },
  { key: "club_path", label: "Club path", unit: "°" },
  { key: "face_to_path", label: "Face to path", unit: "°" },
  { key: "apex", label: "Apex", unit: "ft" },
  { key: "descent_angle", label: "Descent", unit: "°" },
];
