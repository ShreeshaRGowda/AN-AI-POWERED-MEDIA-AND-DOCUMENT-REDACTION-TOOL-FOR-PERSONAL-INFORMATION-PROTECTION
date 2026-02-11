import re
import cv2

# --- Sensitive Keywords ---
SENSITIVE_KEYWORDS = [
    # Aadhaar / UID
    "aadhaar", "uidai",
    # PAN
    "Permanent Account Number", "Income Tax Department", "PAN", "Govt. of India",
    # Driving License
    "DL No", "Driving Licence", "Driving License", "Transport", "RTO",
    # Passport
    "Passport", "Place of Issue", "Date of Issue", "Date of Expiry",
    # Bank / Card
    "Valid", "Thru", "Expiry", "Expires",
    "visa", "mastercard", "rupay", "debit", "credit", "card", "atm",
]

# Buffers for multi-line detection
aadhaar_buffer = []
card_buffer = []

# --- Face Detector (DNN) ---
face_net = cv2.dnn.readNetFromCaffe(
    "utils/deploy.prototxt.txt",
    "utils/res10_300x300_ssd_iter_140000.caffemodel"
)

def blur_faces(frame, ksize=(101, 101), conf_threshold=0.5):
    """Detect and blur all faces in a frame."""
    h, w = frame.shape[:2]
    blob = cv2.dnn.blobFromImage(frame, 1.0, (300, 300), [104, 117, 123], False, False)
    face_net.setInput(blob)
    detections = face_net.forward()

    for i in range(detections.shape[2]):
        confidence = detections[0, 0, i, 2]
        if confidence > conf_threshold:
            box = detections[0, 0, i, 3:7] * [w, h, w, h]
            (x1, y1, x2, y2) = box.astype(int)
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w - 1, x2), min(h - 1, y2)
            roi = frame[y1:y2, x1:x2]
            frame[y1:y2, x1:x2] = cv2.GaussianBlur(roi, ksize, 0)
    return frame

# --- Sensitive Data Detection ---
def detect_sensitive_data(text, box):
    """
    Detect Aadhaar, PAN, DL, Passport, Card, DOB, etc.
    Returns (True, [boxes]) if sensitive info found.
    """
    global aadhaar_buffer, card_buffer

    text_clean = text.strip().replace(" ", "").replace("-", "").replace(":", "")
    text_lower = text.lower()

    # --- Aadhaar (4-4-4 or 12 continuous digits) ---
    if re.fullmatch(r"\d{4}", text_clean):
        aadhaar_buffer.append((text_clean, box))
        if len(aadhaar_buffer) >= 3:
            full_number = "".join(chunk for chunk, _ in aadhaar_buffer[-3:])
            if re.fullmatch(r"\d{12}", full_number):
                boxes_to_blur = [b for _, b in aadhaar_buffer[-3:]]
                aadhaar_buffer = []
                return True, boxes_to_blur
    else:
        aadhaar_buffer = []

    if re.fullmatch(r"\d{12}", text_clean):
        return True, [box]

    # --- Card Numbers (16 digits, 4-4-4-4, or 13–19 digits) ---
    if re.fullmatch(r"\d{4}", text_clean):
        card_buffer.append((text_clean, box))
        if len(card_buffer) >= 4:
            full_card = "".join(chunk for chunk, _ in card_buffer[-4:])
            if re.fullmatch(r"\d{16}", full_card):
                boxes_to_blur = [b for _, b in card_buffer[-4:]]
                card_buffer = []
                return True, boxes_to_blur
    else:
        card_buffer = []

    if re.fullmatch(r"\d{13,19}", text_clean):
        return True, [box]

    # --- PAN ---
    if re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", text_clean):
        return True, [box]

    # --- Driving License ---
    if re.fullmatch(r"[A-Z]{2}\d{2}\d{11}", text_clean):
        return True, [box]

    # --- Passport ---
    if re.fullmatch(r"[A-PR-WYa-pr-wy][1-9]\d\s?\d{4}[1-9]", text_clean):
        return True, [box]

    # --- Dates (DOB / Issue / Expiry) ---
    dob_patterns = [
        r"\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}",  # 01/01/1999 or 01-01-99
        r"\d{1,2}\s?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s?\d{2,4}",  # 01 Jan 1999
    ]
    for pattern in dob_patterns:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return True, [box]

    if re.search(r"(0[1-9]|1[0-2])[/\-.](\d{2}|\d{4})", text):  # MM/YY or MM/YYYY
        return True, [box]

    # --- Keywords (values, not labels) ---
    for keyword in SENSITIVE_KEYWORDS:
        if keyword.lower() in text_lower:
            return True, [box]

    # --- Possible Person Name (heuristic) ---
    if (
        text.istitle()
        and len(text) > 3
        and text.isalpha()
        and not any(char.isdigit() for char in text)
        and text not in ["Name", "Father", "Mother", "DOB", "Gender"]
    ):
        return True, [box]

    return False, []
