import cv2

from ai.detector import detect_vehicles
from ai.classifier_counter import count_by_approach_and_type


def open_video_source(source):
    """
    Opens a video file or webcam.

    source:
        Video file path OR 0 for webcam.
    """
    cap = cv2.VideoCapture(source)

    if not cap.isOpened():
        raise IOError(f"Cannot open video source: {source}")

    return cap


def fit_frame(frame, width=1280, height=720):
    """Fit a source frame into the dashboard canvas without distorting it."""
    source_height, source_width = frame.shape[:2]
    if source_width <= 0 or source_height <= 0:
        raise ValueError("Cannot fit an empty video frame")
    scale = min(width / source_width, height / source_height)
    fitted_width = max(1, min(width, round(source_width * scale)))
    fitted_height = max(1, min(height, round(source_height * scale)))
    resized = cv2.resize(frame, (fitted_width, fitted_height))
    left = (width - fitted_width) // 2
    right = width - fitted_width - left
    top = (height - fitted_height) // 2
    bottom = height - fitted_height - top
    return cv2.copyMakeBorder(
        resized, top, bottom, left, right,
        cv2.BORDER_CONSTANT, value=(0, 0, 0)
    )


def detection_size_for_frame(frame, base_size=640, detailed_size=640, portrait_threshold=0.75):
    """Use 640-pixel inference for vehicle visibility across all feed aspects."""
    height, width = frame.shape[:2]
    if height > 0 and width / height < portrait_threshold:
        return detailed_size
    return base_size


def draw_detections(frame, detections):
    """
    Draw bounding boxes, vehicle labels,
    and confidence values on the frame.
    """

    for det in detections:
        x1, y1, x2, y2 = det["box"]

        label = f'{det["class"]} {det["confidence"]:.2f}'

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            label,
            (x1, y1 - 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )


def read_frames(source, process_every_n=1, display=True):
    """
    Read video frames and perform vehicle detection.
    """

    cap = open_video_source(source)
    frame_count = 0

    # Create a resizable window so the full video is visible
    if display:
        cv2.namedWindow(
            "Traffic Video - Phase 4",
            cv2.WINDOW_NORMAL
        )

        cv2.resizeWindow(
            "Traffic Video - Phase 4",
            1000,
            600
        )

    while True:

        ret, frame = cap.read()

        if not ret:
            print("End of video or cannot read frame.")
            break

        frame_count += 1

        # Process only every Nth frame
        if frame_count % process_every_n != 0:
            continue

        # Detect vehicles using YOLO
        detections = detect_vehicles(frame)

        # Get frame width
        frame_width = frame.shape[1]

        # Count vehicles by approach and type
        counts = count_by_approach_and_type(
            detections,
            frame_width
        )

        # Draw bounding boxes and labels
        draw_detections(frame, detections)

        # Display counts on the video
        y_offset = 30

        for approach, type_counts in counts.items():

            text = f"{approach}: {type_counts}"

            cv2.putText(
            frame,
            text,
            (10, y_offset),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 0),
            2
        )

            y_offset += 25

        # Display the processed video
        if display:
            cv2.imshow(
                "Traffic Video - Phase 4",
                frame
            )

            # Press Q to quit
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":

    read_frames(
        "data/traffic_videos/traffic1.mp4",
        process_every_n=1
    )

    # For webcam testing later:
    # read_frames(0, process_every_n=1)
