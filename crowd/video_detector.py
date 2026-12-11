
"""YOLO + ByteTrack movement intelligence for CrowdIntelligence."""

from pathlib import Path
import math
import os
import subprocess

import cv2
import imageio_ffmpeg

from crowd.detector import load_model


PERSON_CLASS_ID = 0
TRACKER_CONFIG = "bytetrack.yaml"

# Camera-pixel movement below this value is treated as stationary.
MOVEMENT_THRESHOLD_PX_S = 8.0


def classify_direction(dx, dy, speed):
    """Classify movement direction in image coordinates."""

    if speed < MOVEMENT_THRESHOLD_PX_S:
        return "STATIONARY"

    if abs(dx) >= abs(dy) * 1.2:
        return "RIGHT" if dx > 0 else "LEFT"

    return "DOWN" if dy > 0 else "UP"


def process_video(
    video_path,
    output_path,
    confidence=0.25,
    frame_stride=2,
    max_width=960,
):
    """
    Detect, track and estimate movement of people in a video.

    Movement speed is measured in pixels per second, not metres per second.
    Tracking IDs are temporary and do not identify real-world identities.
    """

    if not 0 < confidence <= 1:
        raise ValueError("Confidence must be greater than 0 and at most 1.")

    if frame_stride < 1:
        raise ValueError("Frame stride must be at least 1.")

    if max_width < 2:
        raise ValueError("Maximum width must be at least 2.")

    video_path = str(video_path)
    output_path = str(output_path)

    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    temporary_output = str(
        output_file.with_name(output_file.stem + "_opencv_temp.mp4")
    )

    capture = cv2.VideoCapture(video_path)

    if not capture.isOpened():
        raise ValueError("Could not open the uploaded video.")

    fps = capture.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 25.0

    original_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    original_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if original_width <= 0 or original_height <= 0:
        capture.release()
        raise ValueError("Could not read the video's dimensions.")

    scale = min(1.0, max_width / original_width)

    output_width = max(2, int(original_width * scale))
    output_height = max(2, int(original_height * scale))

    output_width -= output_width % 2
    output_height -= output_height % 2

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")

    writer = cv2.VideoWriter(
        temporary_output,
        fourcc,
        fps,
        (output_width, output_height),
    )

    if not writer.isOpened():
        capture.release()
        raise ValueError("Could not create the temporary output video.")

    frame_counts = []
    processed_frames = 0
    frame_index = 0
    last_annotated_frame = None

    all_track_ids = set()
    tracked_detections = 0

    # Previous centre position for each temporary tracking ID.
    previous_positions = {}

    # Movement history for each temporary tracking ID.
    track_movement = {}

    total_movement_speed = 0.0
    movement_observations = 0

    direction_totals = {
        "LEFT": 0,
        "RIGHT": 0,
        "UP": 0,
        "DOWN": 0,
        "STATIONARY": 0,
    }

    try:
        model = load_model()

        # Clear tracking state left by a previously processed video.
        predictor = getattr(model, "predictor", None)

        if predictor is not None:
            trackers = getattr(predictor, "trackers", None)

            if trackers:
                for tracker in trackers:
                    tracker.reset()

        while True:
            success, frame = capture.read()

            if not success:
                break

            if frame_index % frame_stride == 0:

                if (
                    frame.shape[1] != output_width
                    or frame.shape[0] != output_height
                ):
                    frame = cv2.resize(
                        frame,
                        (output_width, output_height),
                    )

                results = model.track(
                    source=frame,
                    classes=[PERSON_CLASS_ID],
                    conf=confidence,
                    tracker=TRACKER_CONFIG,
                    persist=True,
                    device="cpu",
                    verbose=False,
                )

                result = results[0]
                boxes = result.boxes

                person_count = 0
                track_ids = []
                moving_count = 0
                stationary_count = 0
                frame_speed_total = 0.0
                frame_speed_count = 0

                frame_directions = {
                    "LEFT": 0,
                    "RIGHT": 0,
                    "UP": 0,
                    "DOWN": 0,
                    "STATIONARY": 0,
                }

                if boxes is not None:
                    person_count = len(boxes)

                    if boxes.id is not None:
                        coordinates = boxes.xyxy.cpu().tolist()
                        track_ids = [
                            int(track_id)
                            for track_id in boxes.id.cpu().tolist()
                        ]

                        timestamp = frame_index / fps

                        for track_id, box in zip(track_ids, coordinates):
                            x1, y1, x2, y2 = box

                            center_x = (x1 + x2) / 2
                            center_y = (y1 + y2) / 2

                            previous = previous_positions.get(track_id)

                            speed = 0.0
                            dx = 0.0
                            dy = 0.0
                            direction = "STATIONARY"

                            if previous is not None:
                                old_x, old_y, old_time = previous
                                elapsed = timestamp - old_time

                                if elapsed > 0:
                                    dx = center_x - old_x
                                    dy = center_y - old_y

                                    distance = math.sqrt(
                                        dx ** 2 + dy ** 2
                                    )

                                    speed = distance / elapsed

                                    direction = classify_direction(
                                        dx,
                                        dy,
                                        speed,
                                    )

                                    frame_speed_total += speed
                                    frame_speed_count += 1
                                    total_movement_speed += speed
                                    movement_observations += 1

                            previous_positions[track_id] = (
                                center_x,
                                center_y,
                                timestamp,
                            )

                            frame_directions[direction] += 1
                            direction_totals[direction] += 1

                            if direction == "STATIONARY":
                                stationary_count += 1
                            else:
                                moving_count += 1

                            all_track_ids.add(track_id)
                            tracked_detections += 1

                            if track_id not in track_movement:
                                track_movement[track_id] = {
                                    "observations": 0,
                                    "speed_total": 0.0,
                                    "maximum_speed": 0.0,
                                    "directions": {
                                        "LEFT": 0,
                                        "RIGHT": 0,
                                        "UP": 0,
                                        "DOWN": 0,
                                        "STATIONARY": 0,
                                    },
                                }

                            movement = track_movement[track_id]
                            movement["observations"] += 1
                            movement["directions"][direction] += 1

                            if previous is not None:
                                movement["speed_total"] += speed
                                movement["maximum_speed"] = max(
                                    movement["maximum_speed"],
                                    speed,
                                )

                average_frame_speed = (
                    frame_speed_total / frame_speed_count
                    if frame_speed_count > 0
                    else 0.0
                )

                last_annotated_frame = result.plot()

                frame_counts.append({
                    "frame": frame_index,
                    "timestamp_seconds": round(frame_index / fps, 2),
                    "person_count": person_count,
                    "tracked_count": len(track_ids),
                    "track_ids": track_ids,
                    "moving_count": moving_count,
                    "stationary_count": stationary_count,
                    "average_speed_px_s": round(
                        average_frame_speed, 2
                    ),
                    "directions": frame_directions,
                })

                processed_frames += 1

            if last_annotated_frame is not None:
                writer.write(last_annotated_frame)

            frame_index += 1

    finally:
        capture.release()
        writer.release()

    if processed_frames == 0:
        if os.path.exists(temporary_output):
            os.remove(temporary_output)

        raise ValueError("No video frames could be processed.")

    try:
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

        command = [
            ffmpeg_exe,
            "-y",
            "-i", temporary_output,
            "-an",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path,
        ]

        conversion = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=600,
        )

        if conversion.returncode != 0:
            raise RuntimeError(
                "FFmpeg video conversion failed:\n"
                + conversion.stderr[-3000:]
            )

        if (
            not os.path.isfile(output_path)
            or os.path.getsize(output_path) == 0
        ):
            raise RuntimeError(
                "FFmpeg did not create a valid output video."
            )

    finally:
        if os.path.exists(temporary_output):
            os.remove(temporary_output)

    counts = [
        item["person_count"]
        for item in frame_counts
    ]

    tracked_counts = [
        item["tracked_count"]
        for item in frame_counts
    ]

    moving_counts = [
        item["moving_count"]
        for item in frame_counts
    ]

    stationary_counts = [
        item["stationary_count"]
        for item in frame_counts
    ]

    movement_summary = []

    for track_id, movement in track_movement.items():
        directions = movement["directions"]

        dominant_direction = max(
            directions,
            key=directions.get,
        )

        movement_summary.append({
            "track_id": track_id,
            "observations": movement["observations"],
            "average_speed_px_s": round(
                movement["speed_total"]
                / max(1, movement["observations"] - 1),
                2,
            ),
            "maximum_speed_px_s": round(
                movement["maximum_speed"], 2
            ),
            "dominant_direction": dominant_direction,
        })

    return {
        "output_path": output_path,
        "total_frames": frame_index,
        "processed_frames": processed_frames,
        "duration_seconds": round(frame_index / fps, 2),
        "fps": round(fps, 2),
        "peak_people": max(counts),
        "average_people": round(sum(counts) / len(counts), 2),
        "peak_tracked_people": max(tracked_counts),
        "average_tracked_people": round(
            sum(tracked_counts) / len(tracked_counts), 2
        ),
        "unique_track_ids": len(all_track_ids),
        "tracked_detections": tracked_detections,
        "peak_moving_people": max(moving_counts),
        "average_moving_people": round(
            sum(moving_counts) / len(moving_counts), 2
        ),
        "peak_stationary_people": max(stationary_counts),
        "average_stationary_people": round(
            sum(stationary_counts) / len(stationary_counts), 2
        ),
        "average_movement_speed_px_s": round(
            total_movement_speed / movement_observations, 2
        ) if movement_observations else 0.0,
        "direction_totals": direction_totals,
        "movement_summary": movement_summary,
        "frame_counts": frame_counts,
    }