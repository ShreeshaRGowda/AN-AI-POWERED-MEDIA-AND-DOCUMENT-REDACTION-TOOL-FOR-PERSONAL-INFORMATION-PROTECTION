import cv2

def detect_card_region(img):
    h_img, w_img = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (9, 9), 0)
    edged = cv2.Canny(blurred, 30, 150)

    contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_box = None
    max_area = 0

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        area = w * h
        aspect_ratio = w / float(h)

        # Adjust tolerance for cropped cards
        if 1.2 < aspect_ratio < 2.0 and area > 20000 and area < 0.95 * w_img * h_img:
            if area > max_area:
                max_area = area
                best_box = (x, y, w, h)

    if best_box:
        x, y, w, h = best_box
        x = max(0, x)
        y = max(0, y)
        w = min(w, w_img - x)
        h = min(h, h_img - y)
        return x, y, w, h
    else:
        # Fallback center area (safe)
        fw, fh = int(w_img * 0.8), int(h_img * 0.6)
        fx, fy = int((w_img - fw) / 2), int((h_img - fh) / 2)
        return fx, fy, fw, fh
