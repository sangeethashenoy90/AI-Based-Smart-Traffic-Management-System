from ultralytics import YOLO
from threading import Lock
from pathlib import Path

# Load the pretrained YOLOv11 nano model
# The selected YOLO11 weights are stored locally in the project root.
MODEL_PATH = Path(__file__).resolve().parents[1] / "yolo11n.pt"
model = YOLO(str(MODEL_PATH))
_model_lock = Lock()

# Vehicle classes available in the COCO dataset
VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle"}

# Minimum confidence required for a detection
CONFIDENCE_THRESHOLD = 0.4


def detect_vehicles(frame, imgsz=640):
    """
    Detect vehicles in a single video frame.

    Returns:
        A list of detections containing:
        - class
        - confidence
        - bounding box
    """

    # The same YOLO object is shared by the four approach workers. Ultralytics
    # prediction mutates internal predictor state, so serialize calls to keep
    # each result associated with the frame that was submitted.
    with _model_lock:
        results = model(
            frame,
            imgsz=imgsz,
            conf=CONFIDENCE_THRESHOLD,
            iou=0.7,
            verbose=False
        )[0]

    detections = []

    for box in results.boxes:
        class_id = int(box.cls[0])
        class_name = model.names[class_id]
        confidence = float(box.conf[0])

        # Keep only vehicle detections above the confidence threshold
        if class_name in VEHICLE_CLASSES and confidence >= CONFIDENCE_THRESHOLD:

            x1, y1, x2, y2 = map(int, box.xyxy[0])

            detections.append({
                "class": class_name,
                "confidence": confidence,
                "box": (x1, y1, x2, y2)
            })

    return detections
