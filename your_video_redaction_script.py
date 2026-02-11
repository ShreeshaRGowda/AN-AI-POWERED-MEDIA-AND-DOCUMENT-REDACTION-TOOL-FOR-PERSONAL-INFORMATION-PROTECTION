frame_count = 0
frame_skip = 1  # Process every frame for better output

while True:
    ret, frame = cap.read()
    if not ret:
        break
    if frame_count % frame_skip == 0:
        # Redaction/blurring logic here
        pass
    frame_count += 1