import cv2


def open_video_source(source):
    """
    source: path to a video file (string) OR 0 for webcam
    Returns an OpenCV VideoCapture object.
    """
    cap = cv2.VideoCapture(source)

    if not cap.isOpened():
        raise IOError(f"Cannot open video source: {source}")

    return cap


def read_frames(source, process_every_n=1, display=True):
    """
    Reads frames from the video source one at a time.

    process_every_n:
        Only process every Nth frame.

    display:
        If True, displays the video in a window.
    """
    cap = open_video_source(source)
    frame_count = 0

    if display:
        cv2.namedWindow("Traffic Video - Phase 3", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("Traffic Video - Phase 3", 1000, 600)

    while True:
        ret, frame = cap.read()

        if not ret:
            print("End of video or cannot read frame.")
            break

        frame_count += 1

        if frame_count % process_every_n != 0:
            continue

        if display:
            cv2.imshow("Traffic Video - Phase 3", frame)

            # Press 'q' to quit
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    read_frames(
        "data/sample_videos/traffic1.mp4",
        process_every_n=1
    )

    # For webcam testing, use:
    # read_frames(0, process_every_n=1)