import time

import numpy as np

from ai.detector import detect_vehicles


def test_yolo_detection_performance():

    # Create a sample 640x640 image
    frame = np.zeros(
        (640, 640, 3),
        dtype=np.uint8
    )

    # Warm-up YOLO once.
    # The first inference can take longer because
    # the model needs to initialize.
    detect_vehicles(frame)

    start_time = time.perf_counter()

    detections = detect_vehicles(frame)

    elapsed_time = (
        time.perf_counter() - start_time
    )

    assert isinstance(detections, list)

    # YOLO detection should complete within 3 seconds
    assert elapsed_time < 3.0, (
        f"YOLO detection took "
        f"{elapsed_time:.2f} seconds"
    )