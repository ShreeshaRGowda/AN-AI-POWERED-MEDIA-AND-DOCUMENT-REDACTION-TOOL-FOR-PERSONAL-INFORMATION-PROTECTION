import cv2
import pytesseract
import numpy as np


def _iou(boxA, boxB):
    # boxes are (x, y, w, h)
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[0] + boxA[2], boxB[0] + boxB[2])
    yB = min(boxA[1] + boxA[3], boxB[1] + boxB[3])
    interW = max(0, xB - xA)
    interH = max(0, yB - yA)
    interArea = interW * interH
    boxAArea = boxA[2] * boxA[3]
    boxBArea = boxB[2] * boxB[3]
    union = boxAArea + boxBArea - interArea
    return interArea / union if union > 0 else 0


def _extract_from_pytess(img, config="--oem 3 --psm 6"):
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, config=config)
    boxes = []
    for i in range(len(data['text'])):
        text = (data['text'][i] or '').strip()
        if text:
            try:
                x, y, w, h = int(data['left'][i]), int(data['top'][i]), int(data['width'][i]), int(data['height'][i])
            except Exception:
                continue
            conf_raw = str(data['conf'][i])
            try:
                conf = int(conf_raw) if conf_raw.replace('-', '').isdigit() else -1
            except Exception:
                conf = -1
            boxes.append((text, x, y, w, h, conf))
    return boxes


def get_text_boxes(image):
    """
    Extract text and bounding boxes from the given image using Tesseract OCR.
    Runs OCR at multiple scales and with multiple thresholding methods to improve
    detection on small or low-contrast text. Returns list of (text, x, y, w, h, conf)
    """
    if image is None:
        return []

    h0, w0 = image.shape[:2]
    candidates = []

    # Prepare variants: original, Otsu threshold, adaptive, and scaled versions
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    variants = []
    # raw grayscale
    variants.append(gray)
    # Otsu
    try:
        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        variants.append(otsu)
    except Exception:
        pass
    # Adaptive mean
    try:
        adapt = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, 8)
        variants.append(adapt)
    except Exception:
        pass

    scales = [1.0, 1.5, 2.0]
    for scale in scales:
        if scale == 1.0:
            imgs = variants
        else:
            imgs = [cv2.resize(v, (int(w0 * scale), int(h0 * scale)), interpolation=cv2.INTER_LINEAR) for v in variants]

        for v in imgs:
            try:
                boxes = _extract_from_pytess(v)
            except Exception:
                boxes = []
            # map boxes back to original size if scaled
            if scale != 1.0:
                mapped = []
                for (text, x, y, w, h, conf) in boxes:
                    rx = int(x / scale)
                    ry = int(y / scale)
                    rw = int(w / scale)
                    rh = int(h / scale)
                    mapped.append((text, rx, ry, rw, rh, conf))
                boxes = mapped

            # collect candidates
            for b in boxes:
                candidates.append(b)

    # Deduplicate candidates using IoU and keep highest confidence
    final = []
    for cand in candidates:
        text, x, y, w, h, conf = cand
        keep = True
        for idx, (otext, ox, oy, ow, oh, oconf) in enumerate(final):
            if _iou((x, y, w, h), (ox, oy, ow, oh)) > 0.5:
                # choose the one with higher confidence
                if conf > oconf:
                    final[idx] = cand
                keep = False
                break
        if keep:
            final.append(cand)

    return final
