from ultralytics import YOLO

# Load the pretrained YOLOv8 nano model
# It will download yolov8n.pt automatically the first time.
model = YOLO("yolov8n.pt")

# Vehicle classes available in the COCO dataset
VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle"}

# Minimum confidence required for a detection
CONFIDENCE_THRESHOLD = 0.4


def detect_vehicles(frame):
    """
    Detect vehicles in a single video frame.

    Returns:
        A list of detections containing:
        - class
        - confidence
        - bounding box
    """

    results = model(
    frame,
    imgsz=320,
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