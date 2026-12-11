
"""YOLO-based person detection for CrowdIntelligence."""

from functools import lru_cache

import cv2
import numpy as np
from PIL import Image


MODEL_NAME = "yolo11n.pt"
PERSON_CLASS_ID = 0
DEFAULT_CONFIDENCE = 0.25


@lru_cache(maxsize=1)
def load_model():
    """Load and cache YOLO only when detection is requested."""
    from ultralytics import YOLO

    return YOLO(MODEL_NAME)


def detect_people(image, confidence=DEFAULT_CONFIDENCE):
    """
    Detect people in an image.

    Args:
        image: A PIL Image or an RGB NumPy array.
        confidence: Minimum detection confidence.

    Returns:
        Dictionary containing the annotated image, person count,
        and individual detection details.
    """
    if isinstance(image, Image.Image):
        rgb_image = np.array(image.convert("RGB"))
    elif isinstance(image, np.ndarray):
        rgb_image = image.copy()
    else:
        raise TypeError("Image must be a PIL Image or NumPy array.")

    if rgb_image.ndim != 3 or rgb_image.shape[2] != 3:
        raise ValueError("Image must have three RGB channels.")

    if rgb_image.size == 0:
        raise ValueError("The uploaded image is empty.")

    model = load_model()

    results = model.predict(
        source=rgb_image,
        classes=[PERSON_CLASS_ID],
        conf=confidence,
        device="cpu",
        verbose=False,
    )

    result = results[0]
    boxes = result.boxes

    detections = []

    if boxes is not None:
        coordinates = boxes.xyxy.cpu().numpy()
        confidences = boxes.conf.cpu().numpy()

        for coordinates_item, score in zip(coordinates, confidences):
            x1, y1, x2, y2 = coordinates_item.tolist()

            detections.append({
                "x1": round(x1, 2),
                "y1": round(y1, 2),
                "x2": round(x2, 2),
                "y2": round(y2, 2),
                "confidence": round(float(score), 4),
            })

    annotated_bgr = result.plot()
    annotated_rgb = cv2.cvtColor(
        annotated_bgr,
        cv2.COLOR_BGR2RGB,
    )

    return {
        "annotated_image": annotated_rgb,
        "person_count": len(detections),
        "detections": detections,
    }