from ultralytics import YOLO
import os

MODEL_PATH = "models/emergency_model.pt"

# Lower threshold temporarily to test detection
CONFIDENCE_THRESHOLD = 0.50

EMERGENCY_CLASSES = {
    "ambulance",
    "fire_truck",
    "firetruck",
    "police"
}

if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(f"Emergency model not found: {MODEL_PATH}")

model = YOLO(MODEL_PATH)

print("[EMERGENCY MODEL LOADED]")
print("[MODEL CLASSES]", model.names)


def detect_emergency_vehicle(frame=None, approach=None):

    if frame is None:
        return None

    results = model(
        frame,
        imgsz=640,
        conf=CONFIDENCE_THRESHOLD,
        verbose=False
    )[0]

    best_detection = None

    for box in results.boxes:

        class_id = int(box.cls[0])
        class_name = str(model.names[class_id]).strip().lower()
        class_name = class_name.replace(" ", "_")

        confidence = float(box.conf[0])

        print(
            f"[EMERGENCY TEST] Class: {class_name}, "
            f"Confidence: {confidence:.2f}, "
            f"Approach: {approach}"
        )

        if class_name in EMERGENCY_CLASSES:

            if (
                best_detection is None
                or confidence > best_detection["confidence"]
            ):

                x1, y1, x2, y2 = map(
                    int,
                    box.xyxy[0].tolist()
                )

                best_detection = {
                    "vehicle_type": class_name,
                    "approach": approach,
                    "confidence": confidence,
                    "box": [x1, y1, x2, y2]
                }

    return best_detection