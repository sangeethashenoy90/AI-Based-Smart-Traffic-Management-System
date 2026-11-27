"""Evaluate the existing YOLO11 detector against YOLO-format labels.

Example: python -m evaluation.vision_evaluate --images data/traffic_videos/frames \
  --labels data/traffic_videos/labels --model yolo11n.pt --task vehicles
"""

import argparse
import json
from pathlib import Path

import cv2
from ultralytics import YOLO

from evaluation.metrics import detection_metrics

VEHICLES = {"car", "bus", "truck", "motorcycle"}
EMERGENCY = {"ambulance", "fire_truck", "firetruck", "police"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _normal_name(value):
    return str(value).strip().lower().replace(" ", "_").replace("-", "_")


def _read_yolo_labels(label_path, width, height, names):
    result = []
    for line_number, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), 1):
        fields = line.split()
        if len(fields) != 5:
            raise ValueError(f"{label_path}:{line_number}: expected class x_center y_center width height")
        class_id = int(fields[0])
        if class_id not in names:
            raise ValueError(f"{label_path}:{line_number}: class id {class_id} is not in model names")
        xc, yc, box_w, box_h = map(float, fields[1:])
        if not all(0 <= value <= 1 for value in (xc, yc, box_w, box_h)):
            raise ValueError(f"{label_path}:{line_number}: normalized box values must be in [0, 1]")
        result.append({"class": _normal_name(names[class_id]), "box": (
            (xc - box_w / 2) * width, (yc - box_h / 2) * height,
            (xc + box_w / 2) * width, (yc + box_h / 2) * height,
        )})
    return result


def evaluate_dataset(image_dir, label_dir, model_path, task="vehicles", confidence=0.4, iou=0.5):
    model = YOLO(str(model_path))
    names = model.names if isinstance(model.names, dict) else dict(enumerate(model.names))
    wanted = VEHICLES if task == "vehicles" else EMERGENCY
    image_dir, label_dir = Path(image_dir), Path(label_dir)
    images = sorted(path for path in image_dir.rglob("*") if path.suffix.lower() in IMAGE_SUFFIXES)
    annotated = []
    missing_labels = []
    for path in images:
        label_path = label_dir / path.relative_to(image_dir).with_suffix(".txt")
        if not label_path.is_file():
            flat_fallback = label_dir / f"{path.stem}.txt"
            if flat_fallback.is_file():
                label_path = flat_fallback
        if not label_path.is_file():
            missing_labels.append(str(path))
            continue
        frame = cv2.imread(str(path))
        if frame is None:
            continue
        height, width = frame.shape[:2]
        ground_truth = [item for item in _read_yolo_labels(label_path, width, height, names)
                        if item["class"] in wanted]
        results = model(frame, imgsz=640, conf=0.001, verbose=False)[0]
        predictions = []
        for box in results.boxes:
            class_id = int(box.cls[0])
            class_name = _normal_name(names[class_id])
            if class_name not in wanted:
                continue
            predictions.append({"class": class_name, "confidence": float(box.conf[0]),
                                "box": tuple(map(float, box.xyxy[0].tolist()))})
        annotated.append({"image": str(path), "ground_truth": ground_truth, "predictions": predictions})
    metrics = detection_metrics(annotated, iou_threshold=iou, confidence_threshold=confidence)
    return {
        "task": task, "model": str(model_path), "image_directory": str(image_dir),
        "label_directory": str(label_dir), "images_found": len(images),
        "annotated_images_evaluated": len(annotated), "images_without_labels": len(missing_labels),
        "unlabeled_examples": missing_labels[:20], "metrics": metrics,
        "note": "Only labeled images are scored. Missing annotations are excluded, not treated as negatives.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--task", choices=("vehicles", "emergency"), default="vehicles")
    parser.add_argument("--confidence", type=float, default=0.4)
    parser.add_argument("--iou", type=float, default=0.5)
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    if not 0 <= args.confidence <= 1 or not 0 < args.iou <= 1:
        parser.error("confidence must be in [0,1], IoU must be in (0,1]")
    report = evaluate_dataset(args.images, args.labels, args.model, args.task, args.confidence, args.iou)
    encoded = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
