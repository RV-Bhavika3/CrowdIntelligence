
"""Rule-based camera congestion analysis for CrowdIntelligence."""

from statistics import mean


# Occupancy thresholds are proportions of configured camera capacity.
BUSY_THRESHOLD = 0.60
CROWDED_THRESHOLD = 0.75
CRITICAL_THRESHOLD = 0.90

# Supporting movement indicators.
HIGH_STATIONARY_RATIO = 0.50
MIN_TREND_OBSERVATIONS = 3


def classify_congestion(occupancy):
    """Classify congestion using configured occupancy thresholds."""

    if occupancy >= CRITICAL_THRESHOLD:
        return "CRITICAL"

    if occupancy >= CROWDED_THRESHOLD:
        return "CROWDED"

    if occupancy >= BUSY_THRESHOLD:
        return "BUSY"

    return "NORMAL"


def _calculate_trend(counts):
    """Estimate whether detected people are increasing or decreasing."""

    if len(counts) < MIN_TREND_OBSERVATIONS:
        return "INSUFFICIENT DATA"

    recent = counts[-5:]

    if len(recent) < MIN_TREND_OBSERVATIONS:
        return "INSUFFICIENT DATA"

    first = mean(recent[:max(1, len(recent) // 2)])
    second = mean(recent[len(recent) // 2:])

    difference = second - first

    if difference >= 1:
        return "RISING"

    if difference <= -1:
        return "FALLING"

    return "STABLE"


def analyse_congestion(
    frame_counts,
    camera_capacity,
):
    """
    Analyse frame-level person counts and estimate congestion.

    Expected frame data:
        {
            "timestamp_seconds": 1.0,
            "person_count": 5,
            "moving_count": 3,
            "stationary_count": 2
        }

    camera_capacity must be configured for the monitored camera area.
    """

    if not isinstance(camera_capacity, (int, float)):
        raise TypeError("Camera capacity must be a number.")

    if camera_capacity <= 0:
        raise ValueError("Camera capacity must be greater than zero.")

    if not frame_counts:
        raise ValueError("No frame data was provided.")

    analysed_frames = []

    for index, frame in enumerate(frame_counts):

        if "person_count" not in frame:
            raise ValueError(
                f"Frame {index} is missing person_count."
            )

        people = int(frame["person_count"])
        moving = int(frame.get("moving_count", 0))
        stationary = int(frame.get("stationary_count", 0))

        if people < 0 or moving < 0 or stationary < 0:
            raise ValueError("People counts cannot be negative.")

        if moving + stationary > people:
            raise ValueError(
                f"Frame {index}: moving and stationary counts "
                "cannot exceed the total detected people."
            )

        occupancy = people / camera_capacity

        if people > camera_capacity:
            occupancy_status = "OVER CAPACITY"
        else:
            occupancy_status = "WITHIN CAPACITY"

        status = classify_congestion(occupancy)

        stationary_ratio = (
            stationary / people if people > 0 else 0.0
        )

        analysed_frames.append({
            "timestamp_seconds": float(
                frame.get("timestamp_seconds", index)
            ),
            "person_count": people,
            "moving_count": moving,
            "stationary_count": stationary,
            "occupancy": round(occupancy, 4),
            "occupancy_percent": round(occupancy * 100, 2),
            "status": status,
            "capacity_status": occupancy_status,
            "stationary_ratio": round(stationary_ratio, 4),
        })

    person_counts = [
        frame["person_count"] for frame in analysed_frames
    ]

    latest = analysed_frames[-1]
    peak_people = max(person_counts)
    average_people = mean(person_counts)

    peak_occupancy = peak_people / camera_capacity
    latest_occupancy = latest["occupancy"]

    trend = _calculate_trend(person_counts)

    warning_indicators = []

    if latest_occupancy >= BUSY_THRESHOLD:
        warning_indicators.append(
            "Camera occupancy has reached the busy threshold."
        )

    if (
        latest_occupancy >= BUSY_THRESHOLD
        and latest["stationary_ratio"] >= HIGH_STATIONARY_RATIO
    ):
        warning_indicators.append(
            "A high proportion of detected people are stationary."
        )

    if trend == "RISING":
        warning_indicators.append(
            "The detected crowd count is increasing."
        )

    if peak_occupancy >= CRITICAL_THRESHOLD:
        warning_indicators.append(
            "Peak detected occupancy reached the critical threshold."
        )

    if not warning_indicators:
        warning_indicators.append(
            "No additional congestion indicators detected."
        )

    return {
        "camera_capacity": int(camera_capacity),
        "latest_people": latest["person_count"],
        "peak_people": peak_people,
        "average_people": round(average_people, 2),
        "latest_occupancy": round(latest_occupancy, 4),
        "latest_occupancy_percent": latest["occupancy_percent"],
        "peak_occupancy": round(peak_occupancy, 4),
        "peak_occupancy_percent": round(peak_occupancy * 100, 2),
        "latest_status": latest["status"],
        "peak_status": classify_congestion(peak_occupancy),
        "capacity_status": latest["capacity_status"],
        "crowd_trend": trend,
        "warning_indicators": warning_indicators,
        "frame_results": analysed_frames,
    }