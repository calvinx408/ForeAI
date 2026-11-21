async function request(url, options = {}) {
  const response = await fetch(url, options);
  let data = {};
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

export const getJson = (url) => request(url);

export const postJson = (url, body) =>
  request(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

// Display order and labels for the measured values on each shot.
export const METRICS = [
  { key: "carry_distance", label: "Carry", unit: "yd" },
  { key: "ball_speed", label: "Ball speed", unit: "mph" },
  { key: "club_speed", label: "Club speed", unit: "mph" },
  { key: "launch_angle", label: "Launch", unit: "°" },
  { key: "spin_rate", label: "Spin", unit: "rpm" },
  { key: "spin_axis", label: "Spin axis", unit: "°" },
  { key: "dynamic_loft", label: "Dynamic loft", unit: "°" },
  { key: "angle_of_attack", label: "Attack angle", unit: "°" },
  { key: "face_to_path", label: "Face to path", unit: "°" },
];
