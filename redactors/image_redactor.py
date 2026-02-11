import cv2
import os
import re
import numpy as np
from pyzbar.pyzbar import decode as decode_barcode
from utils.ocr_utils import get_text_boxes
from utils.detection_utils import detect_sensitive_data
from PIL import Image

DEBUG = False  # Set True to save debug output

# --- Load DNN Face Detector ---
MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
prototxt = os.path.join(MODEL_DIR, "deploy.prototxt.txt")
weights = os.path.join(MODEL_DIR, "res10_300x300_ssd_iter_140000.caffemodel")

if not os.path.exists(prototxt) or not os.path.exists(weights):
    raise FileNotFoundError(
        f"❌ Missing face detector model files!\nExpected:\n {prototxt}\n {weights}"
    )

face_net = cv2.dnn.readNetFromCaffe(prototxt, weights)

# --- Keywords ---
LABEL_KEYWORDS = [
    "name", "dob", "date of birth", "mobile", "phone", "contact", "date", "birth",
    "issue", "issued", "valid", "upto", "from", "no", "government", "of",
    "address", "id", "roll", "reg", "usn", "branch", "blood", "code", "group"
]

WHITELIST_KEYWORDS = [
    "student id card", "branch", "blood group", "valid upto", "government of india",
    "india", "principal", "institute", "technology", "engineering"
]

ADDRESS_KEYWORDS = [
    "address", "street", "road", "colony", "nagar", "layout", "block",
    "district", "taluk", "city", "town", "village"
]

LOCATION_KEYWORDS = [
    "andhra", "arunachal", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana",
    "himachal", "jharkhand", "karnataka", "kerala", "madhya", "maharashtra", "manipur",
    "meghalaya", "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim", "tamil",
    "telangana", "tripura", "uttar", "uttarakhand", "west", "patna", "delhi", "kolkata",
    "mumbai", "chennai", "bengaluru", "india"
]

# --- Utilities ---
def blur_region(img, x, y, w, h, ksize=(101, 101)):
    if w <= 0 or h <= 0:
        return img
    roi = img[y:y + h, x:x + w]
    if roi.size == 0:
        return img
    img[y:y + h, x:x + w] = cv2.GaussianBlur(roi, ksize, 0)
    return img

def is_label(text):
    return any(text.lower().strip(" :").startswith(kw) for kw in LABEL_KEYWORDS)

def is_whitelisted(text):
    return any(kw in text.lower() for kw in WHITELIST_KEYWORDS)

def contains_address(text):
    return any(kw in text.lower() for kw in ADDRESS_KEYWORDS)

def contains_location(text):
    return any(kw.lower() in text.lower() for kw in LOCATION_KEYWORDS)

def contains_date(text):
    patterns = [
        r'\b\d{2}[\/\-\.]\d{2}[\/\-\.]\d{4}\b',  # DD/MM/YYYY
        r'\b\d{8}\b',                            # DDMMYYYY
        r'\b\d{2}[a-zA-Z]{3}\d{4}\b'             # 12Jan2020
    ]
    return any(re.search(p, text) for p in patterns)

# --- Face Detection ---
def detect_faces_dnn(image):
    (h, w) = image.shape[:2]
    blob = cv2.dnn.blobFromImage(cv2.resize(image, (300, 300)), 1.0,
                                 (300, 300), (104.0, 177.0, 123.0))
    face_net.setInput(blob)
    detections = face_net.forward()

    boxes = []
    for i in range(0, detections.shape[2]):
        confidence = detections[0, 0, i, 2]
        if confidence > 0.4:  # threshold
            box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
            (x1, y1, x2, y2) = box.astype("int")
            boxes.append((x1, y1, x2 - x1, y2 - y1))
    return boxes

# --- Core Redaction ---
def redact_image_from_array(image: np.ndarray, aggressive: bool = False) -> np.ndarray:
    if image is None:
        print("No image data provided")
        return None

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    boxes = get_text_boxes(image)  # OCR: (text, x, y, w, h, conf)
    sensitive_detected = False
    table_log = []

    # --- Group OCR by line ---
    lines = {}
    for text, x, y, w, h, conf in boxes:
        key = min(lines.keys(), key=lambda k: abs(k - y), default=None)
        if key is not None and abs(key - y) < 15:
            lines[key].append((text, x, y, w, h))
        else:
            lines[y] = [(text, x, y, w, h)]

    # --- Process each line ---
    for _, words in lines.items():
        words = sorted(words, key=lambda b: b[1])
        full_line = " ".join([t for (t, _, _, _, _) in words])

        # Address / Location / Date
        if contains_address(full_line) or contains_location(full_line) or contains_date(full_line):
            x_min = min(x for _, x, _, w, _ in words)
            y_min = min(y for _, _, y, _, _ in words)
            x_max = max(x + w for _, x, _, w, _ in words)
            y_max = max(y + h for _, _, y, _, h in words)
            image = blur_region(image, x_min, y_min, x_max - x_min, y_max - y_min)
            table_log.append([full_line, "Address/Location/Date", "Yes", "Detected as address/location/date"])
            sensitive_detected = True
            continue

        # Word-level checks
        for i, (text, x, y, w, h) in enumerate(words):
            blurred, reason = False, ""

            if is_whitelisted(text):
                table_log.append([text, "Whitelisted", "No", "Whitelisted keyword"])
                continue

            if is_label(text):
                table_log.append([text, "Label", "No", "Label kept visible"])
                for j in range(i + 1, len(words)):
                    t, tx, ty, tw, th = words[j]
                    if not is_label(t) and not is_whitelisted(t):
                        image = blur_region(image, tx, ty, tw, th)
                        table_log.append([t, "Value/ID", "Yes", f"Value next to label '{text}'"])
                        sensitive_detected = True
                continue

            is_sensitive, sens_boxes = detect_sensitive_data(text, (x, y, w, h))
            if is_sensitive:
                for bx, by, bw, bh in sens_boxes:
                    image = blur_region(image, bx, by, bw, bh)
                blurred, reason = True, "Sensitive pattern detected"

            table_log.append([text, "SensitiveDetection", "Yes" if blurred else "No", reason or "Not sensitive"])

        # Mobile number detection
        if re.search(r'\b\d{10}\b', full_line.replace(" ", "")):
            nums = [(x, y, w, h) for t, x, y, w, h in words if re.search(r'\d', t)]
            if nums:
                x_min, y_min = min(x for x, _, _, _ in nums), min(y for _, y, _, _ in nums)
                x_max, y_max = max(x + w for x, _, w, _ in nums), max(y + h for _, y, _, h in nums)
                image = blur_region(image, x_min, y_min, x_max - x_min, y_max - y_min)
                table_log.append([full_line, "Mobile", "Yes", "10-digit mobile detected"])
                sensitive_detected = True

        # Aadhaar detection
        digits = re.sub(r"\D", "", full_line)
        if re.fullmatch(r"\d{12}", digits) or re.search(r'\d{4}\s\d{4}\s\d{4}', full_line):
            nums = [(x, y, w, h) for t, x, y, w, h in words if re.search(r'\d', t)]
            if nums:
                x_min, y_min = min(x for x, _, _, _ in nums), min(y for _, y, _, _ in nums)
                x_max, y_max = max(x + w for x, _, w, _ in nums), max(y + h for _, y, _, h in nums)
                image = blur_region(image, x_min, y_min, x_max - x_min, y_max - y_min)
                table_log.append([full_line, "Aadhaar", "Yes", "12-digit Aadhaar detected"])
                sensitive_detected = True

    # QR / Barcode detection
    for bc in decode_barcode(image):
        x, y, w, h = bc.rect
        image = blur_region(image, x, y, w, h)
        table_log.append(["Barcode", "QR/Barcode", "Yes", "Detected with pyzbar"])
        sensitive_detected = True

    qr_detector = cv2.QRCodeDetector()
    qr_data, points, _ = qr_detector.detectAndDecode(gray)
    if points is not None and qr_data:
        x, y, w, h = cv2.boundingRect(points.astype(int))
        image = blur_region(image, x, y, w, h)
        table_log.append(["QR Code", "QR", "Yes", "Detected with QRCodeDetector"])
        sensitive_detected = True

    # Face blurring
    for (x, y, w, h) in detect_faces_dnn(image):
        image = blur_region(image, x, y, w, h, ksize=(151, 151))
        table_log.append(["Face", "Face", "Yes", "Detected with DNN"])
        sensitive_detected = True

    # Fallback blur if nothing found
    if not sensitive_detected and boxes:
        x_min, y_min = min(x for _, x, y, w, h, _ in boxes), min(y for _, _, y, _, h, _ in boxes)
        x_max, y_max = max(x + w for _, x, y, w, h, _ in boxes), max(y + h for _, _, y, _, h, _ in boxes)
        image = blur_region(image, x_min, y_min, x_max - x_min, y_max - y_min, ksize=(151, 151))
        table_log.append(["Fallback", "All text", "Yes", "No sensitive info detected"])

    # Aggressive mode: blur all OCR-detected boxes regardless of sensitive detection
    if aggressive and boxes:
        for (text, x, y, w, h, conf) in boxes:
            image = blur_region(image, x, y, w, h, ksize=(101, 101))
            table_log.append([text, "AggressiveBlur", "Yes", "Aggressive blurring of OCR box"])

    # Debug save
    if DEBUG:
        cv2.imwrite("debug_output.png", image)

    # Print table
    print("\n===== REDACTION REPORT TABLE =====")
    print(f"{'Text':40} | {'Type':20} | {'Blurred':7} | {'Reason'}")
    print("-"*100)
    for t, ty, b, r in table_log:
        print(f"{t[:40]:40} | {ty:20} | {b:7} | {r}")

    return image

# --- Public API ---
def redact_image(image_path, output_path):
    img = cv2.imread(image_path)
    if img is None:
        print(f"❌ Failed to load image: {image_path}")
        return None
    red = redact_image_from_array(img)
    if red is not None:
        cv2.imwrite(output_path, red)
        print(f"✅ Redacted image saved at: {output_path}")
        return output_path
    return None

def redact_image_frame(frame):
    return redact_image_from_array(frame)

def resize_image(input_path, output_path, size=(400, 300)):
    img = Image.open(input_path)
    img = img.resize(size, Image.ANTIALIAS)
    img.save(output_path)
