package main

import (
	"encoding/json"
	"fmt"
	"image"
	"image/color"
	_ "image/jpeg"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Experimental: how high on the face an iron or wedge met the ball, from VIEW's impact photo.
// foreai/strike.py is the same method in Python and explains it. Not checked against real strike
// marks, so it only reports higher, lower, or about usual, and never reaches the coaching.

const (
	strikePhotoFile    = "ballimpact.jpg"
	strikeFramePattern = "image1_%04d.jpg"
	strikeMaxFrames    = 60
	ballRadiusMM       = 42.67 / 2
	ballLevel          = 105
	strikeCompareShots = 40
	strikeMinCompare   = 10
)

var strikeClub = regexp.MustCompile(`^(iron[0-9]|wedge_)`)

// strikeReading holds positions in upright photo pixels.
type strikeReading struct {
	Width    int     `json:"width"`
	Height   int     `json:"height"`
	BallX    float64 `json:"ball_x"`
	BallY    float64 `json:"ball_y"`
	BallR    float64 `json:"ball_r"`
	StreakX  float64 `json:"streak_x"`
	StreakY  float64 `json:"streak_y"`
	Angle    float64 `json:"angle"`
	OffsetMM float64 `json:"offset_mm"`
}

type cachedReading struct {
	modTime time.Time
	reading *strikeReading
}

var (
	strikeLock  sync.Mutex
	strikeCache = map[string]cachedReading{}
)

// grid is a grayscale picture stored row by row.
type grid struct {
	w, h int
	v    []float64
}

func newGrid(w, h int) grid             { return grid{w, h, make([]float64, w*h)} }
func (g grid) at(x, y int) float64      { return g.v[y*g.w+x] }
func clampInt(value, low, high int) int { return max(low, min(high, value)) }
func (g grid) clamped(x, y int) float64 { return g.at(clampInt(x, 0, g.w-1), clampInt(y, 0, g.h-1)) }

// loadUpright reads a photo as grayscale and turns it the right way up; VIEW saves it upside down.
func loadUpright(path string) (grid, error) {
	file, err := os.Open(path)
	if err != nil {
		return grid{}, err
	}
	defer file.Close()
	decoded, _, err := image.Decode(file)
	if err != nil {
		return grid{}, err
	}
	bounds := decoded.Bounds()
	out := newGrid(bounds.Dx(), bounds.Dy())
	for y := 0; y < out.h; y++ {
		for x := 0; x < out.w; x++ {
			var level uint8
			if photo, ok := decoded.(*image.YCbCr); ok {
				level = photo.Y[photo.YOffset(bounds.Min.X+x, bounds.Min.Y+y)]
			} else {
				level = color.GrayModel.Convert(decoded.At(bounds.Min.X+x, bounds.Min.Y+y)).(color.Gray).Y
			}
			out.v[len(out.v)-1-y*out.w-x] = float64(level)
		}
	}
	return out, nil
}

// blur smooths by a sigma of 1.2 the way Pillow does, with three small passes each way that round
// to whole levels, so this gives the same readings as the Python version.
func blur(g grid) grid {
	const variance = 1.2 * 1.2 / 3
	const reach = variance / (2 * (1 - variance)) // Share of each neighbour that a pass takes in.
	out := g
	for pass := 0; pass < 6; pass++ {
		dx, dy := 1, 0
		if pass >= 3 {
			dx, dy = 0, 1
		}
		next := newGrid(g.w, g.h)
		for y := 0; y < g.h; y++ {
			for x := 0; x < g.w; x++ {
				sides := out.clamped(x-dx, y-dy) + out.clamped(x+dx, y+dy)
				next.v[y*g.w+x] = math.Floor((out.at(x, y)+reach*sides)/(1+2*reach) + 0.5)
			}
		}
		out = next
	}
	return out
}

// medianFilter uses a sliding histogram, so its cost doesn't grow with the square of the size.
func medianFilter(g grid, size int) grid {
	out, half := newGrid(g.w, g.h), size/2
	middle := size*size/2 + 1
	for y := 0; y < g.h; y++ {
		var counts [256]int
		column := func(x, change int) {
			for dy := -half; dy <= half; dy++ {
				counts[clampInt(int(g.clamped(x, y+dy)), 0, 255)] += change
			}
		}
		for x := -half; x <= half; x++ {
			column(x, 1)
		}
		for x := 0; x < g.w; x++ {
			seen := 0
			for level, count := range counts {
				if seen += count; seen >= middle {
					out.v[y*g.w+x] = float64(level)
					break
				}
			}
			column(x-half, -1)
			column(x+half+1, 1)
		}
	}
	return out
}

// largestComponent returns the pixel indexes of the biggest 4-connected region.
func largestComponent(mask []bool, w int) []int {
	seen := make([]bool, len(mask))
	var best []int
	for start := range mask {
		if !mask[start] || seen[start] {
			continue
		}
		seen[start] = true
		stack, found := []int{start}, []int(nil)
		for len(stack) > 0 {
			p := stack[len(stack)-1]
			stack = stack[:len(stack)-1]
			found = append(found, p)
			for _, next := range [4]int{p - w, p + w, p - 1, p + 1} {
				sameRow := next/w == p/w || next == p-w || next == p+w
				if next < 0 || next >= len(mask) || !sameRow || !mask[next] || seen[next] {
					continue
				}
				seen[next] = true
				stack = append(stack, next)
			}
		}
		if len(found) > len(best) {
			best = found
		}
	}
	return best
}

// sample is a bilinear lookup; points outside the picture come back as NaN.
func (g grid) sample(x, y float64) float64 {
	x0, y0 := int(math.Floor(x)), int(math.Floor(y))
	if x0 < 0 || y0 < 0 || x0 >= g.w-1 || y0 >= g.h-1 {
		return math.NaN()
	}
	fx, fy := x-float64(x0), y-float64(y0)
	return (g.at(x0, y0)*(1-fx)+g.at(x0+1, y0)*fx)*(1-fy) + (g.at(x0, y0+1)*(1-fx)+g.at(x0+1, y0+1)*fx)*fy
}

func median(values []float64) float64 {
	sorted := append([]float64(nil), values...)
	sort.Float64s(sorted)
	n := len(sorted)
	if n%2 == 1 {
		return sorted[n/2]
	}
	return (sorted[n/2-1] + sorted[n/2]) / 2
}

// fitCircle is a least-squares circle through the kept points.
func fitCircle(xs, ys []float64, keep []bool) (float64, float64, float64, bool) {
	var n, mx, my float64
	for i := range xs {
		if keep[i] {
			n, mx, my = n+1, mx+xs[i], my+ys[i]
		}
	}
	if n < 3 {
		return 0, 0, 0, false
	}
	mx, my = mx/n, my/n
	var suu, svv, suv, suz, svz, sz float64
	for i := range xs {
		if keep[i] {
			u, v := xs[i]-mx, ys[i]-my
			z := u*u + v*v
			suu, svv, suv = suu+u*u, svv+v*v, suv+u*v
			suz, svz, sz = suz+u*z, svz+v*z, sz+z
		}
	}
	det := suu*svv - suv*suv
	if math.Abs(det) < 1e-9 {
		return 0, 0, 0, false
	}
	a, b := (suz*svv-svz*suv)/(2*det), (svz*suu-suz*suv)/(2*det)
	return mx + a, my + b, math.Sqrt(math.Max(sz/n+a*a+b*b, 1)), true
}

// fitBall fits a circle through the steepest brightness drop along rays from the ball's center.
func fitBall(pixels grid) (float64, float64, float64, bool) {
	mask := make([]bool, len(pixels.v))
	for i, value := range pixels.v {
		mask[i] = value > ballLevel
	}
	ball := largestComponent(mask, pixels.w)
	if len(ball) < 800 {
		return 0, 0, 0, false
	}
	var cx, cy float64
	for _, p := range ball {
		cx, cy = cx+float64(p%pixels.w), cy+float64(p/pixels.w)
	}
	count := float64(len(ball))
	cx, cy = cx/count, cy/count
	r := math.Sqrt(count / math.Pi)
	const rays = 120
	kept := 0.0
	for round := 0; round < 4; round++ {
		peaks, px, py := make([]float64, rays), make([]float64, rays), make([]float64, rays)
		steps := int(math.Ceil(0.6 * r / 0.25))
		for ray := 0; ray < rays; ray++ {
			sin, cos := math.Sincos(float64(ray) * 3 * math.Pi / 180)
			line := make([]float64, steps)
			for i := range line {
				radius := 0.75*r + 0.25*float64(i)
				line[i] = pixels.sample(cx+cos*radius, cy+sin*radius)
			}
			best, bestDrop := 0, math.Inf(-1)
			for i := range line {
				before, after := max(i-1, 0), min(i+1, steps-1)
				drop := (line[before] - line[after]) / float64(after-before)
				if math.IsNaN(drop) {
					drop = -1
				}
				if drop > bestDrop {
					best, bestDrop = i, drop
				}
			}
			radius := 0.75*r + 0.25*float64(best)
			peaks[ray], px[ray], py[ray] = bestDrop, cx+cos*radius, cy+sin*radius
		}
		limit := 0.3 * median(peaks)
		var xs, ys []float64
		for ray := range peaks {
			if peaks[ray] > limit {
				xs, ys = append(xs, px[ray]), append(ys, py[ray])
			}
		}
		keep := make([]bool, len(xs))
		for i := range keep {
			keep[i] = true
		}
		for pass := 0; pass < 8; pass++ {
			a, b, radius, ok := fitCircle(xs, ys, keep)
			if !ok {
				return 0, 0, 0, false
			}
			errs := make([]float64, len(xs))
			for i := range xs {
				errs[i] = math.Abs(math.Hypot(xs[i]-a, ys[i]-b) - radius)
			}
			limit := math.Max(0.8, 2*median(errs))
			kept = 0
			for i := range errs {
				if keep[i] = errs[i] < limit; keep[i] {
					kept++
				}
			}
			kept /= float64(len(errs))
			cx, cy, r = a, b, radius
		}
	}
	return cx, cy, r, r > 20 && r < 50 && kept > 0.6
}

// measureStrike finds the ball, and the streak the lamp leaves on the club's toe edge. Nil if unclear.
func measureStrike(photo string) (*strikeReading, error) {
	upright, err := loadUpright(photo)
	if err != nil {
		return nil, err
	}
	pixels := blur(upright)
	cx, cy, r, ok := fitBall(pixels)
	if !ok {
		return nil, nil
	}
	background := medianFilter(upright, 21)
	lift, peak := make([]float64, len(pixels.v)), 0.0
	for y := 0; y < pixels.h; y++ {
		for x := 0; x < pixels.w; x++ {
			fx, fy := float64(x), float64(y)
			distance := math.Hypot(fx-cx, fy-cy)
			if distance > r+4 && distance < 2.6*r && fx < cx-0.2*r && fy > cy-0.9*r && fy < cy+r {
				i := y*pixels.w + x
				lift[i] = pixels.v[i] - background.v[i]
				peak = math.Max(peak, lift[i])
			}
		}
	}
	if peak < 8 {
		return nil, nil
	}
	mask := make([]bool, len(lift))
	for i, value := range lift {
		mask[i] = value > 0.45*peak
	}
	streak := largestComponent(mask, pixels.w)
	if len(streak) < 12 {
		return nil, nil
	}
	var total, squares, sx, sy float64
	for _, p := range streak {
		if p%pixels.w < 3 {
			return nil, nil // Cut off by the edge of the photo.
		}
		weight := lift[p]
		total, squares = total+weight, squares+weight*weight
		sx, sy = sx+weight*float64(p%pixels.w), sy+weight*float64(p/pixels.w)
	}
	sx, sy = sx/total, sy/total
	var xx, yy, xy float64
	for _, p := range streak {
		dx, dy := float64(p%pixels.w)-sx, float64(p/pixels.w)-sy
		xx, yy, xy = xx+lift[p]*dx*dx, yy+lift[p]*dy*dy, xy+lift[p]*dx*dy
	}
	scale := total - squares/total // Unbiased weighted covariance, as numpy.cov uses.
	xx, yy, xy = xx/scale, yy/scale, xy/scale
	middle, half := (xx+yy)/2, math.Hypot((xx-yy)/2, xy)
	if math.Sqrt((middle+half)/math.Max(middle-half, 0.05)) < 1.8 {
		return nil, nil // Not a line.
	}
	direction := 0.5 * math.Atan2(2*xy, xx-yy)
	upX, upY := math.Cos(direction), math.Sin(direction)
	if upY > 0 {
		upX, upY = -upX, -upY
	}
	angle := math.Atan2(-upX, -upY) * 180 / math.Pi
	if angle <= 5 || angle >= 75 {
		return nil, nil
	}
	return &strikeReading{
		Width: pixels.w, Height: pixels.h, BallX: cx, BallY: cy, BallR: r, StreakX: sx, StreakY: sy,
		Angle: angle, OffsetMM: ((cx-sx)*upX + (cy-sy)*upY) * ballRadiusMM / r,
	}, nil
}

func measureCached(folder string) *strikeReading {
	photo := filepath.Join(folder, strikePhotoFile)
	stat, err := os.Stat(photo)
	if err != nil {
		return nil
	}
	if cached, ok := strikeCache[photo]; ok && cached.modTime.Equal(stat.ModTime()) {
		return cached.reading
	}
	reading, err := measureStrike(photo)
	if err != nil {
		return nil // Possibly still being written, so don't remember it.
	}
	strikeCache[photo] = cachedReading{stat.ModTime(), reading}
	return reading
}

// viewClub is VIEW's own club name, such as iron7 or wedge_sand.
func viewClub(folder string) string {
	data, err := os.ReadFile(filepath.Join(folder, shotFileName))
	if err != nil {
		return ""
	}
	var info struct {
		User struct {
			Club string `json:"club_name"`
		} `json:"user_info"`
	}
	if json.Unmarshal(data, &info) != nil {
		return ""
	}
	return strings.ToLower(info.User.Club)
}

func strikeFrameCount(folder string) int {
	count := 0
	for count < strikeMaxFrames {
		if _, err := os.Stat(filepath.Join(folder, fmt.Sprintf(strikeFramePattern, count))); err != nil {
			break
		}
		count++
	}
	return count
}

func spread(values []float64) float64 {
	middle := median(values)
	away := make([]float64, len(values))
	for i, value := range values {
		away[i] = math.Abs(value - middle)
	}
	return 1.4826 * median(away)
}

// compareStrike places one shot among others with the same club.
func compareStrike(shot *strikeReading, others []*strikeReading) map[string]any {
	if len(others) < strikeMinCompare {
		return map[string]any{"status": "few_shots", "compared": len(others)}
	}
	angles, offsets := make([]float64, len(others)), make([]float64, len(others))
	for i, other := range others {
		angles[i], offsets[i] = other.Angle, other.OffsetMM
	}
	if math.Abs(shot.Angle-median(angles)) > math.Max(8, 3*spread(angles)) {
		return map[string]any{"status": "unclear", "compared": len(others)} // Probably followed the wrong line.
	}
	position := (shot.OffsetMM - median(offsets)) / math.Max(spread(offsets), 2)
	label := "usual"
	if position > 0.75 {
		label = "higher"
	} else if position < -0.75 {
		label = "lower"
	}
	return map[string]any{
		"status": "ok", "label": label, "compared": len(others),
		"position": math.Max(-1, math.Min(1, position/3)),
	}
}

// readStrike is the strike reading for one saved shot, compared with recent shots of the same club.
func readStrike(dir, number string) map[string]any {
	folder := filepath.Join(dir, number)
	club := viewClub(folder)
	if !strikeClub.MatchString(club) {
		return map[string]any{"status": "unsupported"}
	}
	result := map[string]any{
		"club": club, "wedge": strings.HasPrefix(club, "wedge"), "frames": strikeFrameCount(folder),
	}
	if _, err := os.Stat(filepath.Join(folder, strikePhotoFile)); err != nil {
		result["status"] = "no_photo"
		return result
	}

	strikeLock.Lock() // Measuring is heavy enough that two requests shouldn't repeat it.
	defer strikeLock.Unlock()
	shot := measureCached(folder)
	if shot == nil {
		result["status"] = "unclear"
		return result
	}
	entries, _ := os.ReadDir(dir)
	var numbers []int
	for _, entry := range entries {
		if value, err := strconv.Atoi(entry.Name()); err == nil && digitsOnly.MatchString(entry.Name()) && entry.Name() != number {
			numbers = append(numbers, value)
		}
	}
	sort.Sort(sort.Reverse(sort.IntSlice(numbers)))
	var others []*strikeReading
	for _, value := range numbers {
		other := filepath.Join(dir, strconv.Itoa(value))
		if viewClub(other) != club {
			continue
		}
		if reading := measureCached(other); reading != nil {
			others = append(others, reading)
		}
		if len(others) == strikeCompareShots {
			break
		}
	}
	result["photo"] = shot
	for key, value := range compareStrike(shot, others) {
		result[key] = value
	}
	return result
}
