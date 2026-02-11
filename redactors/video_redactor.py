import os
import cv2
import subprocess
from utils.ocr_utils import get_text_boxes
from utils.detection_utils import detect_sensitive_data, blur_faces


def resize_video(input_path, output_path, width=400, height=300):
    subprocess.run([
        'ffmpeg', '-y', '-i', input_path,
        '-vf', f'scale={width}:{height}',
        '-c:v', 'libx264', '-c:a', 'aac', '-strict', 'experimental',
        output_path
    ])


def redact_video(input_path, output_path="processed/video.mp4"):
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise Exception("Could not open video file!")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Validate FPS: some container/codecs (especially browser-recorded webm) may report
    # incorrect FPS values (0 or extremely large), which leads to incorrect output duration.
    if not fps or fps <= 0 or fps > 120:
        print(f"Warning: detected FPS seems invalid ({fps}). Falling back to 30 FPS for processing.")
        fps = 30.0

    # Example for OpenCV VideoWriter
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')  # or 'X264' if available
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    duration_seconds = frame_count / fps if fps > 0 else 0
    print(f"\n--- Video Redaction Started ---")
    print(f"Total frames: {frame_count}, Resolution: {width}x{height}, FPS: {fps}, Estimated duration: {duration_seconds:.2f}s\n")

    frame_index = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_index += 1

        # --- Faces ---
        face_blurred_frame = blur_faces(frame)
        if (face_blurred_frame is not None) and (face_blurred_frame is not frame):
            print(f"[Frame {frame_index}] Faces detected and blurred")
        frame = face_blurred_frame

        # --- OCR Text Detection ---
        text_boxes = get_text_boxes(frame)
        if text_boxes:
            print(f"[Frame {frame_index}] {len(text_boxes)} text regions detected")
        else:
            print(f"[Frame {frame_index}] No text detected")

        # --- Process sensitive data ---
        sensitive_found = False
        for tb in text_boxes:
            text, x, y, w, h = tb[0], tb[1], tb[2], tb[3], tb[4]

            is_sensitive, boxes_to_blur = detect_sensitive_data(text, (x, y, w, h))

            if is_sensitive:
                sensitive_found = True
                for b in boxes_to_blur:
                    bx, by, bw, bh = b
                    roi = frame[by:by+bh, bx:bx+bw]
                    frame[by:by+bh, bx:bx+bw] = cv2.GaussianBlur(roi, (101, 101), 0)
                print(f"    → Blurred sensitive text: '{text}' at {x},{y},{w},{h}")

        if not sensitive_found:
            print(f"    → No sensitive text found in this frame")

        out.write(frame)

    cap.release()
    out.release()
    print("\n--- Video Redaction Completed (raw) ---")
    print(f"Raw processed video saved at: {output_path}")

    # Re-encode/remux with ffmpeg to ensure container-level timestamps and audio/video sync
    final_path = output_path
    tmp_converted = output_path + ".tmp.mp4"
    try:
        subprocess.run([
            'ffmpeg', '-y', '-i', output_path,
            '-r', str(fps),
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
            '-c:a', 'aac', '-b:a', '128k',
            tmp_converted
        ], check=True)

        # Replace the original with the converted file in a cross-platform way
        try:
            os.replace(tmp_converted, final_path)
            print(f"Final video saved at: {final_path}\n")
        except Exception as e:
            print(f"Failed to replace original with converted file: {e}")
    except Exception as e:
        print(f"FFmpeg remux/encode failed: {e}. Leaving raw output at {output_path}\n")
