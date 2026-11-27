import pytest

from evaluation.vision_evaluate import _read_yolo_labels


def test_yolo_labels_convert_normalized_xywh_to_pixels(tmp_path):
    labels = tmp_path / "sample.txt"
    labels.write_text("0 0.5 0.5 0.25 0.5\n", encoding="utf-8")
    result = _read_yolo_labels(labels, 200, 100, {0: "car"})
    assert result == [{"class": "car", "box": (75.0, 25.0, 125.0, 75.0)}]


def test_yolo_labels_reject_invalid_ids_and_coordinates(tmp_path):
    labels = tmp_path / "sample.txt"
    labels.write_text("2 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="class id"):
        _read_yolo_labels(labels, 200, 100, {0: "car"})
    labels.write_text("0 1.5 0.5 0.2 0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="normalized"):
        _read_yolo_labels(labels, 200, 100, {0: "car"})
