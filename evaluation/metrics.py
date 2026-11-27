"""Annotation-backed detection and count metrics. No scores are inferred."""

from collections import defaultdict


def intersection_over_union(first, second):
    ax1, ay1, ax2, ay2 = first
    bx1, by1, bx2, by2 = second
    width = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    height = max(0.0, min(ay2, by2) - max(ay1, by1))
    intersection = width * height
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - intersection
    return intersection / union if union else 0.0


def detection_metrics(samples, iou_threshold=0.5, confidence_threshold=0.4):
    """Compute class precision/recall/F1 and AP@IoU for image-level boxes.

    Each sample is {image, ground_truth:[{class,box}], predictions:[...]};
    boxes are pixel xyxy coordinates. Images with missing annotations must not
    be passed as empty labels: the caller reports them as unavailable instead.
    """
    if not samples:
        return {"status": "unavailable", "reason": "No annotated images were evaluated."}
    classes = sorted({item["class"] for sample in samples for item in sample["ground_truth"]}
                     | {item["class"] for sample in samples for item in sample["predictions"]})
    per_class = {}
    total_tp = total_fp = total_fn = 0
    average_precisions = []
    for class_name in classes:
        ground_truth = {
            sample["image"]: [item for item in sample["ground_truth"] if item["class"] == class_name]
            for sample in samples
        }
        n_gt = sum(map(len, ground_truth.values()))
        ranked = []
        for sample in samples:
            for pred in sample["predictions"]:
                if pred["class"] == class_name and pred.get("confidence", 1) >= confidence_threshold:
                    ranked.append((float(pred.get("confidence", 1)), sample["image"], pred["box"]))
        ranked.sort(key=lambda row: row[0], reverse=True)
        matched = defaultdict(set)
        tp_flags, fp_flags = [], []
        for _, image, box in ranked:
            candidates = [
                (intersection_over_union(box, truth["box"]), index)
                for index, truth in enumerate(ground_truth[image])
                if index not in matched[image]
            ]
            best_iou, best_index = max(candidates, default=(0.0, None))
            if best_index is not None and best_iou >= iou_threshold:
                matched[image].add(best_index)
                tp_flags.append(1)
                fp_flags.append(0)
            else:
                tp_flags.append(0)
                fp_flags.append(1)
        tp = sum(tp_flags)
        fp = sum(fp_flags)
        fn = n_gt - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / n_gt if n_gt else None
        f1 = 2 * precision * recall / (precision + recall) if recall is not None and precision + recall else 0.0
        ap = None
        if n_gt:
            cumulative_tp = cumulative_fp = 0
            points = []
            for flag_tp, flag_fp in zip(tp_flags, fp_flags):
                cumulative_tp += flag_tp
                cumulative_fp += flag_fp
                points.append((cumulative_tp / n_gt, cumulative_tp / (cumulative_tp + cumulative_fp)))
            # VOC all-points interpolation.
            ap = sum((recall_step - previous_recall) * max(
                (p for r, p in points if r >= recall_step), default=0.0
            ) for previous_recall, recall_step in zip([0.0] + [r for r, _ in points], [r for r, _ in points] + [1.0]))
            average_precisions.append(ap)
        per_class[class_name] = {
            "ground_truth": n_gt, "true_positives": tp, "false_positives": fp,
            "false_negatives": fn, "precision": precision, "recall": recall,
            "f1": f1, "ap50": ap,
        }
        total_tp += tp
        total_fp += fp
        total_fn += fn
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    return {
        "status": "measured", "images": len(samples), "iou_threshold": iou_threshold,
        "confidence_threshold": confidence_threshold,
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "map50": sum(average_precisions) / len(average_precisions) if average_precisions else None,
        "map50_classes": len(average_precisions),
        "per_class": per_class,
    }


def count_metrics(manual_counts, system_counts):
    """Compare approach count maps with manually verified counts."""
    if manual_counts is None or system_counts is None:
        return {"status": "unavailable", "reason": "Manual verified counts are required."}
    approaches = sorted(set(manual_counts) | set(system_counts))
    expected = sum(max(0, int(manual_counts.get(key, 0))) for key in approaches)
    observed = sum(max(0, int(system_counts.get(key, 0))) for key in approaches)
    absolute_error = sum(abs(int(manual_counts.get(key, 0)) - int(system_counts.get(key, 0))) for key in approaches)
    return {
        "status": "measured", "manual_total": expected, "system_total": observed,
        "absolute_error": absolute_error,
        "accuracy": max(0.0, 1.0 - absolute_error / expected) if expected else (1.0 if observed == 0 else 0.0),
        "by_approach": {
            key: {"manual": int(manual_counts.get(key, 0)), "system": int(system_counts.get(key, 0)),
                  "absolute_error": abs(int(manual_counts.get(key, 0)) - int(system_counts.get(key, 0)))}
            for key in approaches
        },
    }
