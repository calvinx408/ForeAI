package main

import (
	"errors"
	"fmt"
	"math"
	"strings"
)

// Coaching from fixed golf rules. foreai/diagnosis.py is the same code in Python and explains the
// choices; tests/diagnosis_cases.json checks that both give the same answers. Directions assume a
// right-handed golfer, and positive values are to the right.

type clubRange struct{ launchLow, launchHigh, spinLow, spinHigh, smashLow float64 }

var clubRanges = map[string]clubRange{
	"Driver":         {10, 17, 1800, 3200, 1.4},
	"3 Wood":         {9, 17, 2500, 4800, 1.37},
	"5 Wood":         {10, 19, 2800, 5500, 1.35},
	"3 Hybrid":       {10, 19, 2800, 5500, 1.34},
	"4 Hybrid":       {11, 20, 3000, 6000, 1.33},
	"5 Hybrid":       {12, 21, 3200, 6300, 1.32},
	"4 Iron":         {10, 19, 3000, 6000, 1.31},
	"5 Iron":         {11, 20, 3300, 6500, 1.29},
	"6 Iron":         {12, 22, 3600, 7000, 1.27},
	"7 Iron":         {14, 24, 4000, 8000, 1.24},
	"8 Iron":         {16, 27, 4700, 9000, 1.2},
	"9 Iron":         {18, 30, 5300, 9800, 1.15},
	"Pitching Wedge": {20, 34, 5600, 10500, 1.07},
	"Gap Wedge":      {22, 37, 5600, 11000, 1},
	"Sand Wedge":     {23, 40, 5500, 11500, 0.9},
	"Lob Wedge":      {25, 45, 5000, 12000, 0.8},
}

const (
	missDegrees = 4.0
	axisDegrees = 10.0
	pathDegrees = 4.0
	maxSmash    = 1.55
)

const (
	fixWeakerGrip         = "Turn both hands slightly toward the target on the grip. Look down and check that you see about two knuckles on your left hand. The ball should curve less to the left."
	fixStrongerGrip       = "Turn both hands slightly away from the target on the grip. Look down and check that you see two to three knuckles on your left hand. The ball should curve less to the right."
	fixPathLessRight      = "Swing the club toward the target after the ball, not out to the right. Set a headcover just outside and ahead of the ball, and miss it as you swing through. Feel your chest keep turning until it faces the target."
	fixPathLessLeft       = "Swing the club down from closer to your body. Set a headcover just outside and behind the ball, and miss it on the way down. Feel your arms drop before your chest turns."
	fixHandsAhead         = "Lower the loft at impact by having your hands slightly ahead of the ball when you hit it. Make slow half swings and stop just after impact. The grip should be closer to the target than the clubhead."
	fixBallForward        = "Move the ball about one ball-width closer to the target in your stance. Keep the rest of your setup the same. The ball should come off a little higher."
	fixBallForwardShallow = "Move the ball about one ball-width closer to the target in your stance. Keep the rest of your setup the same. The club should brush the ground after the ball and take a thinner divot."
	fixBallMiddle         = "Play the ball near the middle of your stance. Put slightly more weight on your front foot. Brush the ground just after the ball, not before it."
	fixDriverBallForward  = "Move the ball forward so it lines up with the inside of your front heel. Tilt your shoulders so the front one is slightly higher. Feel the club sweep up through the ball."
	fixTeeHigher          = "Tee the ball a little higher, so about half of it sits above the driver. Keep your normal swing. Try to sweep the ball off the tee without touching the ground."
	fixCenterTempo        = "Slow your tempo to about three-quarter speed until you find the middle of the face. Count one-two going back and three coming down. Hold your finish until the ball lands."
	fixGoodTempo          = "Keep the same smooth tempo on every swing. Count one-two going back and three coming down. Hit five balls that way and compare how far each one carries."
)

type finding struct {
	severity                   float64
	fault, cause, fixType, fix string
}

func withArticle(club string) string {
	return pick(strings.HasPrefix(club, "8"), "an ", "a ") + club
}

func sideOf(value float64) string {
	if value > 0 {
		return "right"
	}
	return "left"
}

func pick(condition bool, yes, no string) string {
	if condition {
		return yes
	}
	return no
}

func directionFinding(shot Measurements) *finding {
	side, carry := shot["carry_side"], shot["carry_distance"]
	start, axis, path := shot["start_direction"], shot["spin_axis"], shot["club_path"]
	var miss, severity float64
	var finished string
	startsIt := false
	switch {
	case side != nil && carry != nil && *carry > 0:
		miss = math.Atan2(*side, *carry) * 180 / math.Pi
		severity = math.Abs(miss) / missDegrees
		finished = fmt.Sprintf("The ball finished %.0f yards %s of target.", math.Abs(*side), sideOf(*side))
		startsIt = start != nil && *start*miss > 0 && math.Abs(*start) >= math.Abs(miss-*start)
	case axis != nil:
		miss, severity = *axis, math.Abs(*axis)/axisDegrees
		finished = fmt.Sprintf("The ball's spin was tilted %.0f degrees to the %s.", math.Abs(*axis), sideOf(*axis))
	default:
		return nil
	}
	if severity < 1 {
		return nil
	}

	way, right := sideOf(miss), miss > 0
	grip := pick(right, fixStrongerGrip, fixWeakerGrip)
	if startsIt {
		fault := fmt.Sprintf("The ball is starting too far %s.", way)
		cause := fmt.Sprintf("%s It started %.1f degrees %s. A ball starts mostly where the clubface points, so the face was probably aimed %s of target at impact.", finished, math.Abs(*start), way, way)
		if path != nil && *path*miss > 0 && math.Abs(*path) > pathDegrees {
			cause += fmt.Sprintf(" The club was also swinging %.1f degrees to the %s.", math.Abs(*path), way)
			return &finding{severity, fault, cause, "club path", pick(right, fixPathLessRight, fixPathLessLeft)}
		}
		return &finding{severity, fault, cause, "grip", grip}
	}

	fault := fmt.Sprintf("The ball is curving too far %s.", way)
	relation := pick(right, "open to the swing path, meaning it pointed right of it", "closed to the swing path, meaning it pointed left of it")
	cause := fmt.Sprintf("%s A curve to the %s usually means the clubface was %s.", finished, way, relation)
	// A path the opposite way from the curve is what widens the gap between face and path.
	if path != nil && *path*miss < 0 && math.Abs(*path) > pathDegrees {
		cause += fmt.Sprintf(" The club was swinging %.1f degrees to the %s, which adds to that curve.", math.Abs(*path), sideOf(*path))
		return &finding{severity, fault, cause, "club path", pick(right, fixPathLessLeft, fixPathLessRight)}
	}
	return &finding{severity, fault, cause, "grip", grip}
}

// smashFactor returns nil for missing or impossible readings.
func smashFactor(shot Measurements) *float64 {
	ball, club := shot["ball_speed"], shot["club_speed"]
	if ball == nil || club == nil || *club <= 0 || *ball / *club > maxSmash {
		return nil
	}
	smash := *ball / *club
	return &smash
}

func contactFinding(shot Measurements, club string, limits clubRange) *finding {
	smash := smashFactor(shot)
	if smash == nil || *smash >= limits.smashLow {
		return nil
	}
	return &finding{
		1 + (limits.smashLow-*smash)/0.08,
		"You're losing ball speed at impact.",
		fmt.Sprintf("The ball left at %.2f times your club speed, and at least %.2f is normal for %s. That usually means the ball missed the middle of the clubface.", *smash, limits.smashLow, withArticle(club)),
		"tempo", fixCenterTempo,
	}
}

func attackFinding(shot Measurements, club string) *finding {
	if shot["angle_of_attack"] == nil {
		return nil
	}
	attack := *shot["angle_of_attack"]
	if club == "Driver" {
		if attack >= -3 {
			return nil
		}
		return &finding{
			1 + (-3-attack)/3,
			"You're hitting down on your driver.",
			fmt.Sprintf("The club was moving down %.1f degrees at impact. With a driver, that adds spin and costs distance.", -attack),
			"ball position", fixDriverBallForward,
		}
	}
	if attack < -9 {
		return &finding{
			1 + (-9-attack)/3,
			"Your swing is coming down too steeply.",
			fmt.Sprintf("The club was moving down %.1f degrees at impact. That steep a hit makes clean contact harder and adds spin.", -attack),
			"ball position", fixBallForwardShallow,
		}
	}
	if attack > 2 && !strings.Contains(club, "Wood") && !strings.Contains(club, "Hybrid") {
		return &finding{
			1 + (attack-2)/2,
			fmt.Sprintf("You're hitting up on your %s.", club),
			fmt.Sprintf("The club was moving up %.1f degrees at impact. Hitting up with this club often leads to thin or heavy shots.", attack),
			"ball position", fixBallMiddle,
		}
	}
	return nil
}

func launchFinding(shot Measurements, club string, limits clubRange) *finding {
	if shot["launch_angle"] == nil {
		return nil
	}
	launch := *shot["launch_angle"]
	normal := fmt.Sprintf("%.0f to %.0f is normal for %s", limits.launchLow, limits.launchHigh, withArticle(club))
	if launch < limits.launchLow {
		driver := club == "Driver"
		return &finding{
			1 + (limits.launchLow-launch)/3,
			"The ball is coming off too low.",
			fmt.Sprintf("It launched at %.1f degrees, and %s. That usually means too little loft on the clubface at impact, or a strike low on the face.", launch, normal),
			pick(driver, "tee height", "ball position"), pick(driver, fixTeeHigher, fixBallForward),
		}
	}
	if launch > limits.launchHigh {
		return &finding{
			1 + (launch-limits.launchHigh)/4,
			"The ball is coming off too high.",
			fmt.Sprintf("It launched at %.1f degrees, and %s. That usually means extra loft on the clubface at impact, which costs distance.", launch, normal),
			"dynamic loft", fixHandsAhead,
		}
	}
	return nil
}

func spinFinding(shot Measurements, club string, limits clubRange) *finding {
	if shot["spin_rate"] == nil {
		return nil
	}
	spin, attack := *shot["spin_rate"], shot["angle_of_attack"]
	normal := fmt.Sprintf("%.0f to %.0f is normal for %s", limits.spinLow, limits.spinHigh, withArticle(club))
	if spin > limits.spinHigh {
		severity := 1 + (spin-limits.spinHigh)/(0.15*limits.spinHigh)
		fault := "The ball is spinning too much."
		cause := fmt.Sprintf("It spun at %.0f rpm, and %s. Extra spin makes the ball climb and costs distance.", spin, normal)
		if club == "Driver" {
			if attack != nil && *attack < 0 {
				return &finding{severity, fault, cause + " Hitting down on the ball adds spin.", "ball position", fixDriverBallForward}
			}
			return &finding{severity, fault, cause + " A strike low on the face often adds spin.", "tee height", fixTeeHigher}
		}
		if attack != nil && *attack < -6 {
			cause += fmt.Sprintf(" The club was moving down %.1f degrees, which adds spin.", -*attack)
			return &finding{severity, fault, cause, "ball position", fixBallForwardShallow}
		}
		return &finding{severity, fault, cause + " Too much loft on the clubface at impact is a common reason.", "dynamic loft", fixHandsAhead}
	}
	if spin < limits.spinLow {
		severity := 1 + (limits.spinLow-spin)/(0.2*limits.spinLow)
		if club == "Driver" {
			return &finding{
				severity, "The ball isn't spinning enough to stay in the air.",
				fmt.Sprintf("It spun at %.0f rpm, and %s. A strike high on the face often lowers spin.", spin, normal),
				"tempo", fixCenterTempo,
			}
		}
		return &finding{
			severity, "The ball isn't spinning enough to stop well.",
			fmt.Sprintf("It spun at %.0f rpm, and %s. That often means the club hit the ground or caught grass before the ball.", spin, normal),
			"ball position", fixBallMiddle,
		}
	}
	return nil
}

func goodShot(shot Measurements, club string) map[string]any {
	var parts []string
	if side := shot["carry_side"]; side != nil {
		if math.Abs(*side) >= 0.5 {
			parts = append(parts, fmt.Sprintf("it finished %.0f yards %s", math.Abs(*side), sideOf(*side)))
		} else {
			parts = append(parts, "it finished on line")
		}
	}
	if launch := shot["launch_angle"]; launch != nil {
		parts = append(parts, fmt.Sprintf("launched at %.1f degrees", *launch))
	}
	if spin := shot["spin_rate"]; spin != nil {
		parts = append(parts, fmt.Sprintf("spun at %.0f rpm", *spin))
	}
	return map[string]any{
		"fault":      fmt.Sprintf("Already in a good range for your %s.", club),
		"cause":      fmt.Sprintf("Nothing stands out as a problem: %s.", strings.Join(parts, ", ")),
		"fix_type":   "tempo",
		"fix":        fixGoodTempo,
		"good_range": true,
		"next_gain":  "A repeatable tempo makes your distances more consistent.",
	}
}

// diagnose returns the one thing to work on for this shot, or nil if there are too few numbers.
func diagnose(shot Measurements, club string) map[string]any {
	limits, known := clubRanges[club]
	if !known {
		return nil
	}
	carry := shot["carry_distance"]
	hasDirection := (shot["carry_side"] != nil && carry != nil && *carry != 0) || shot["spin_axis"] != nil
	checks := 0
	for _, present := range []bool{
		hasDirection, smashFactor(shot) != nil, shot["angle_of_attack"] != nil,
		shot["launch_angle"] != nil, shot["spin_rate"] != nil,
	} {
		if present {
			checks++
		}
	}
	if checks < 2 || (shot["launch_angle"] == nil && shot["spin_rate"] == nil) {
		return nil
	}
	var worst *finding
	for _, found := range []*finding{
		directionFinding(shot), contactFinding(shot, club, limits), attackFinding(shot, club),
		launchFinding(shot, club, limits), spinFinding(shot, club, limits),
	} {
		if found != nil && (worst == nil || found.severity > worst.severity) {
			worst = found
		}
	}
	if worst == nil {
		return goodShot(shot, club)
	}
	return map[string]any{
		"fault": worst.fault, "cause": worst.cause, "fix_type": worst.fixType, "fix": worst.fix,
		"good_range": false, "next_gain": "",
	}
}

// analyzeShot returns coaching for one shot.
func analyzeShot(shot Measurements, club string) (map[string]any, error) {
	if result := diagnose(shot, club); result != nil {
		return result, nil
	}
	return nil, errors.New("This shot has too few measurements to judge. It needs launch or spin, plus one more, such as club speed or direction.")
}

func within(name, text string, value, low, high float64, normal string) string {
	if value < low {
		return fmt.Sprintf("%s was %s, which is low: %s.", name, text, normal)
	}
	if value > high {
		return fmt.Sprintf("%s was %s, which is high: %s.", name, text, normal)
	}
	return fmt.Sprintf("%s was %s, which is normal: %s. It is not a problem.", name, text, normal)
}

// shotFacts puts the shot in plain words for the question model, which gets the golf wrong from
// raw numbers.
func shotFacts(shot Measurements, club string) string {
	var facts []string
	add := func(format string, values ...any) { facts = append(facts, "- "+fmt.Sprintf(format, values...)) }
	if start := shot["start_direction"]; start != nil {
		if math.Abs(*start) < 1 {
			add("The ball started almost straight at the target.")
		} else {
			add("The ball started %.1f degrees %s of target, so the clubface pointed roughly that way at impact.", math.Abs(*start), sideOf(*start))
		}
	}
	if axis := shot["spin_axis"]; axis != nil {
		if math.Abs(*axis) < 2 {
			add("The ball flew almost straight, with very little curve, so the clubface and swing path nearly matched.")
		} else if *axis > 0 {
			add("The ball curved right, so the clubface was open to the swing path, meaning it pointed right of the path. To curve it less, the face should be a little more closed, for example with a slightly stronger grip.")
		} else {
			add("The ball curved left, so the clubface was closed to the swing path, meaning it pointed left of the path. To curve it less, the face should be a little less closed, for example with a slightly weaker grip.")
		}
	}
	if side := shot["carry_side"]; side != nil {
		if math.Abs(*side) >= 0.5 {
			add("The ball landed %.0f yards %s of the target line.", math.Abs(*side), sideOf(*side))
		} else {
			add("The ball landed on the target line.")
		}
	}
	if path := shot["club_path"]; path != nil {
		if math.Abs(*path) >= 1 {
			add("The club was swinging %.1f degrees to the %s.", math.Abs(*path), sideOf(*path))
		} else {
			add("The club was swinging almost straight at the target.")
		}
	}
	limits, known := clubRanges[club]
	if !known {
		return strings.Join(facts, "\n")
	}
	if launch := shot["launch_angle"]; launch != nil {
		add("%s", within("Launch angle", fmt.Sprintf("%.1f degrees", *launch), *launch, limits.launchLow, limits.launchHigh,
			fmt.Sprintf("%.0f to %.0f is normal for %s", limits.launchLow, limits.launchHigh, withArticle(club))))
	}
	if spin := shot["spin_rate"]; spin != nil {
		add("%s", within("Spin", fmt.Sprintf("%.0f rpm", *spin), *spin, limits.spinLow, limits.spinHigh,
			fmt.Sprintf("%.0f to %.0f is normal for %s", limits.spinLow, limits.spinHigh, withArticle(club))))
	}
	if smash := smashFactor(shot); smash != nil {
		if *smash < limits.smashLow {
			add("Ball speed was %.2f times club speed, which is low: at least %.2f is normal for %s. The ball probably missed the middle of the face.", *smash, limits.smashLow, withArticle(club))
		} else {
			add("Ball speed was %.2f times club speed, which is normal for %s. It is not a problem.", *smash, withArticle(club))
		}
	}
	if attack := shot["angle_of_attack"]; attack != nil {
		moving := fmt.Sprintf("The club was moving %s %.1f degrees at impact", pick(*attack < 0, "down", "up"), math.Abs(*attack))
		if attackFinding(shot, club) == nil {
			add("%s, which is fine for %s.", moving, withArticle(club))
		} else {
			add("%s, which is too %s for %s.", moving, pick(*attack < 0, "steep", "much upward"), withArticle(club))
		}
	}
	return strings.Join(facts, "\n")
}
