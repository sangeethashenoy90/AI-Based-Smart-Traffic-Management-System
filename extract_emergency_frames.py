import cv2
import os

# Input and output folders
INPUT_FOLDER = "data/emergency_videos"
OUTPUT_FOLDER = "data/emergency_frames"

# Create output folder
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

videos = [
    "ambulance1.mp4",
    "ambulance2.mp4",
    "fire1.mp4",
    "fire2.mp4",
    "police1.mp4",
    "police2.mp4"
]

# Extract 1 frame every 10 frames
FRAME_INTERVAL = 10

for video_name in videos:

    video_path = os.path.join(INPUT_FOLDER, video_name)

    # Create separate folder for each video
    name = os.path.splitext(video_name)[0]
    output_path = os.path.join(OUTPUT_FOLDER, name)

    os.makedirs(output_path, exist_ok=True)

    print(f"\nProcessing: {video_name}")

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        print(f"ERROR: Could not open {video_name}")
        continue

    frame_number = 0
    saved_count = 0

    while True:

        ret, frame = cap.read()

        if not ret:
            break

        if frame_number % FRAME_INTERVAL == 0:

            filename = os.path.join(
                output_path,
                f"{name}_{saved_count:05d}.jpg"
            )

            cv2.imwrite(filename, frame)
            saved_count += 1

        frame_number += 1

    cap.release()

    print(f"Frames saved: {saved_count}")

print("\nAll videos processed successfully!")