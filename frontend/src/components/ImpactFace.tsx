// Club face picture with a dot where the ball struck it.
// The picture is a crop of a VIEW screenshot (src/assets/club-face.png), 320 x 185 px.
// Offsets are in millimetres from the sweet spot: positive vertical is high,
// positive horizontal is toward the toe. In this picture the toe is on the left.

import clubFaceUrl from "../assets/club-face.png";

export interface ImpactLocation {
  vertical_mm: number;
  horizontal_mm: number;
}

interface ImpactFaceProps {
  impact: ImpactLocation;
}

// Sweet-spot crosshair in the picture, in its own pixels.
const ORIGIN_X = 163;
const ORIGIN_Y = 127;
// Approximate pixels per millimetre, estimated from the screenshot's own "2 mm" marker.
// Check this against a shot with a known strike before trusting the dot position.
const PX_PER_MM = 1.75;
const IMAGE_WIDTH = 320;
const IMAGE_HEIGHT = 185;

export default function ImpactFace({ impact }: ImpactFaceProps) {
  const dotX = ORIGIN_X - impact.horizontal_mm * PX_PER_MM;
  const dotY = ORIGIN_Y - impact.vertical_mm * PX_PER_MM;
  const side = impact.horizontal_mm >= 0 ? "toe" : "heel";
  const height = impact.vertical_mm >= 0 ? "high" : "low";

  return (
    <figure className="impact-face">
      <div className="impact-face-frame" style={{ aspectRatio: `${IMAGE_WIDTH} / ${IMAGE_HEIGHT}` }}>
        <img
          src={clubFaceUrl}
          alt={`Club face. Impact ${height} ${Math.abs(impact.vertical_mm).toFixed(0)} mm, ${side} ${Math.abs(impact.horizontal_mm).toFixed(0)} mm`}
        />
        <span
          className="impact-face-dot"
          style={{
            left: `${(dotX / IMAGE_WIDTH) * 100}%`,
            top: `${(dotY / IMAGE_HEIGHT) * 100}%`,
          }}
          aria-hidden="true"
        />
      </div>
      <figcaption className="muted small">
        {Math.abs(impact.vertical_mm).toFixed(0)} mm {height}, {Math.abs(impact.horizontal_mm).toFixed(0)} mm {side}
      </figcaption>
    </figure>
  );
}
