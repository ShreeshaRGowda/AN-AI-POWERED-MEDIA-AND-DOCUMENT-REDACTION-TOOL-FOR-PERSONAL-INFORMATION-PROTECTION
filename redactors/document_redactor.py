"""
document_redactor.py

Enhanced PII redactor with:
- stronger gaussian blur (target kernel 101x101, adaptively clamped for small ROIs),
- improved detection for age/gender/address,
- label-aware blurring (keeps labels like "Name:" visible, blurs the value tokens),
- conservative fallbacks when label/value mapping is ambiguous.
"""

import re
import io
import os
from typing import Tuple, Dict, List
import fitz
import cv2
import numpy as np
from PIL import Image
import pytesseract

# Optional dependencies flags
try:
    from openpyxl import load_workbook
    _HAS_OPENPYXL = True
except Exception:
    _HAS_OPENPYXL = False

try:
    from docx import Document
    _HAS_PYDOCX = True
except Exception:
    _HAS_PYDOCX = False

# ---------------------------
# PII regex patterns (strict but extended)
# ---------------------------
PII_PATTERNS = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"\+?\s*(?:\d(?:[\s.\-]?)){7,19}\d\b"),
    "aadhaar": re.compile(r"\b\d{4}\s*\d{4}\s*\d{4}\b"),
    "pan": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "credit_card": re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b"),
    "dob": re.compile(r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b"),
    "upi": re.compile(r"\b(?:upi:\/\/pay\?|[A-Za-z0-9._%+-]+@[a-zA-Z0-9_.+-]+)\b"),
    "pin": re.compile(r"\b\d{6}\b"),
    "url": re.compile(r"\b(?:https?:\/\/|www\.)[^\s]+\b|\b[a-zA-Z0-9-]+(?:\.[a-zA-Z]{2,})+(?:\/[^\s]*)?\b"),
    # Age: formats like "Age: 27" or "age 27" or "(Age) 27"
    "age": re.compile(r"\bage\s*[:\-]?\s*\d{1,3}\b", re.IGNORECASE),
    # Gender words
    "gender": re.compile(r"\b(?:male|female|m\b|f\b|other|non[- ]?binary|nonbinary)\b", re.IGNORECASE),
    # Address detection helpers (we still require PIN or keywords)
    "address_pin": re.compile(r"\b\d{6}\b"),
}

# Label tokens we want to keep visible (we will blur tokens after these labels)
FIELD_LABELS = {"name", "email", "phone", "address", "aadhaar", "pan", "card", "credit", "dob", "age", "gender", "upi"}

COMMON_NON_PII_WORDS = {
    "project", "overview", "system", "features", "architecture", "testing", "scenario",
    "report", "analysis", "dashboard", "inventory", "monitoring", "smart", "sims"
}

# ---------------------------
# Helpers
# ---------------------------
def mask_matches(text: str) -> str:
    """
    Replace alphanumeric runs with X while preserving separators.
    """
    def repl(m):
        s = m.group(0)
        return ''.join('X' if c.isalnum() else c for c in s)
    return re.sub(r"[A-Za-z0-9]{2,}", repl, text)

def line_contains_pii(line_text: str) -> Tuple[bool, List[str]]:
    """
    Conservative detection of PII in a line. Returns (has_pii, matched_keys)
    """
    matches = []
    lt = (line_text or "").strip()
    if not lt:
        return False, matches
    lower = lt.lower()

    # If contains clear non-PII words and no digits/special tokens - allow but still test patterns
    if any(w in lower for w in COMMON_NON_PII_WORDS) and not re.search(r"\d|@|www\.|http", lt, flags=re.IGNORECASE):
        pass

    # Check known patterns
    for key, pat in PII_PATTERNS.items():
        if pat.search(lt):
            matches.append(key)

    # Name: only if labeled "Name:"
    if "name" in lower and re.search(r"name\s*[:\-]\s*\S+", lower):
        matches.append("name")

    # Address heuristic: require either the word "address" or a PIN or street keywords
    if "address" in lower:
        # mark address if anything that looks like an address is present (PIN or street words)
        if PII_PATTERNS["address_pin"].search(lt) or re.search(r"\b(?:Road|Street|Avenue|Lane|Residency|Apartment|Flat|Phase|Block|Sector|Bengaluru|Pune|Mumbai|Delhi)\b", lt, re.IGNORECASE):
            matches.append("address")
    else:
        # If PIN present on the line, treat as address line (common in India)
        if PII_PATTERNS["address_pin"].search(lt):
            matches.append("address")

    # Gender: also accept lines like "Gender: Male" or single token male/female
    if re.search(r"\bgender\b\s*[:\-]?\s*\w+", lower, re.IGNORECASE) or PII_PATTERNS["gender"].search(lt):
        matches.append("gender")

    # Age: if explicit Age label or pattern
    if PII_PATTERNS["age"].search(lt) or re.search(r"\bage\b\s*[:\-]?\s*\d{1,3}\b", lower):
        matches.append("age")

    # Deduplicate
    matches = list(dict.fromkeys(matches))
    return (len(matches) > 0), matches

def expand_box(x0, y0, x1, y1, img_w, img_h, pad_x=8, pad_y=4):
    """Expand bounding box but keep within image bounds."""
    nx0 = max(0, int(x0 - pad_x))
    ny0 = max(0, int(y0 - pad_y))
    nx1 = min(img_w, int(x1 + pad_x))
    ny1 = min(img_h, int(y1 + pad_y))
    return nx0, ny0, nx1, ny1

def clamp_odd(k):
    """Clamp k to an odd integer >=3."""
    k = int(k)
    if k < 3:
        return 3
    if k % 2 == 0:
        k -= 1
    if k < 3:
        return 3
    return k

# ---------------------------
# Main Class
# ---------------------------
class DocumentRedactor:
    def __init__(self, ocr_lang="eng"):
        self.ocr_lang = ocr_lang

    def _compute_kernel_for_roi(self, w, h, target=101):
        """
        Choose Gaussian kernel size based on ROI size, aiming for target (101) but clamped
        to be no larger than min(w,h) and odd. For very small ROIs return a small odd kernel.
        """
        min_dim = min(w, h)
        if min_dim <= 3:
            return 3
        # prefer target but ensure <= min_dim (or <= nearest odd <= min_dim)
        k = min(target, min_dim if min_dim % 2 == 1 else min_dim - 1)
        # If k too small (<3), set 3
        k = clamp_odd(k)
        return k

    def redact_pdf(self, input_path: str, output_path: str, dpi: int = 300, debug: bool = False):
        """
        Redact PII from PDF pages using OCR. Supports label-aware blurring.
        """
        doc = fitz.open(input_path)
        out_doc = fitz.open()

        for page_num in range(len(doc)):
            page = doc[page_num]
            pix = page.get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72))
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

            # OCR with bounding boxes
            ocr_data = pytesseract.image_to_data(img_cv, output_type=pytesseract.Output.DICT, lang=self.ocr_lang)

            # Group words into lines and keep per-word boxes
            lines: Dict[Tuple[int,int,int], Dict] = {}
            n_boxes = len(ocr_data['text'])
            for i in range(n_boxes):
                text = (ocr_data['text'][i] or "").strip()
                if text == "":
                    continue

                block = int(ocr_data.get('block_num', [0]*n_boxes)[i])
                par = int(ocr_data.get('par_num', [0]*n_boxes)[i])
                line = int(ocr_data.get('line_num', [0]*n_boxes)[i])
                key = (block, par, line)

                left = int(ocr_data.get('left', [0]*n_boxes)[i])
                top = int(ocr_data.get('top', [0]*n_boxes)[i])
                width = int(ocr_data.get('width', [0]*n_boxes)[i])
                height = int(ocr_data.get('height', [0]*n_boxes)[i])
                right = left + width
                bottom = top + height

                conf_raw = ocr_data.get('conf', ['-1'] * n_boxes)[i]
                try:
                    conf = float(conf_raw)
                except Exception:
                    conf = -1.0

                if key not in lines:
                    lines[key] = {
                        "words": [],
                        "boxes": [],  # list of (left, top, right, bottom)
                        "confs": []
                    }
                lines[key]["words"].append(text)
                lines[key]["boxes"].append((left, top, right, bottom))
                lines[key]["confs"].append(conf)

            img_h, img_w = img_cv.shape[:2]

            # debug overlay list
            debug_rects = []

            # Evaluate lines
            for key, entry in lines.items():
                words = entry["words"]
                boxes = entry["boxes"]
                line_text = " ".join(words).strip()
                has_pii, matched_keys = line_contains_pii(line_text)

                if not has_pii:
                    continue

                # We attempt label-aware blurring: if we detect a label token (e.g., 'Name:', 'Age:')
                # we will blur only tokens after the label. Otherwise, blur whole line.
                lower_words = [w.lower().strip(":") for w in words]
                label_index = None
                for idx, w in enumerate(lower_words):
                    # treat token as label if equals any field label or token endswith ':' and matches label
                    token_norm = w.strip().rstrip(':')
                    if token_norm in FIELD_LABELS:
                        label_index = idx
                        break
                    # also check original token ended with colon like "Name:" or "Phone:"
                    if words[idx].endswith(":") and token_norm in FIELD_LABELS:
                        label_index = idx
                        break

                # Determine ROI to blur
                if label_index is not None and label_index < len(words) - 0:
                    # Blur tokens after the label. If label is last token, fallback to full-line blur
                    if label_index == len(words) - 1:
                        blur_boxes = boxes  # no value present -> full line
                    else:
                        blur_boxes = boxes[label_index + 1 :]
                else:
                    # No label detected — blur the whole line
                    blur_boxes = boxes

                # Compute bounding rectangle for blur_boxes
                if not blur_boxes:
                    continue
                x0 = min(b[0] for b in blur_boxes)
                y0 = min(b[1] for b in blur_boxes)
                x1 = max(b[2] for b in blur_boxes)
                y1 = max(b[3] for b in blur_boxes)

                # Expand bounding box depending on PII type (address/age/gender more padding)
                pad_x = 12
                pad_y = 6
                if "address" in matched_keys:
                    pad_x = 30
                    pad_y = 12
                if "age" in matched_keys or "gender" in matched_keys:
                    pad_x = 20
                    pad_y = 10

                ex0, ey0, ex1, ey1 = expand_box(x0, y0, x1, y1, img_w, img_h, pad_x=pad_x, pad_y=pad_y)

                # Clip to image
                ex0, ey0 = max(0, ex0), max(0, ey0)
                ex1, ey1 = min(img_w, ex1), min(img_h, ey1)

                roi = img_cv[ey0:ey1, ex0:ex1]
                if roi.size == 0:
                    continue

                h, w = roi.shape[:2]

                # Pixelate a bit first (optional) then apply a strong gaussian blur
                try:
                    # pixelation factor: use stronger pixelation for larger ROIs
                    factor = max(1, int(max(1, min(w, h) / 20)))
                    small_w = max(1, w // factor)
                    small_h = max(1, h // factor)
                    temp = cv2.resize(roi, (small_w, small_h), interpolation=cv2.INTER_LINEAR)
                    pixelated = cv2.resize(temp, (w, h), interpolation=cv2.INTER_NEAREST)

                    # determine gaussian kernel size (aim for 101 but clamp to ROI)
                    k = self._compute_kernel_for_roi(w, h, target=101)

                    blurred = cv2.GaussianBlur(pixelated, (k, k), 0)

                    # extra pass for very strong blur (apply again with smaller kernel)
                    if k < 101:
                        k2 = clamp_odd(min(101, max(3, k * 2 + 1)))
                        k2 = clamp_odd(k2 if k2 <= min(w, h) else min(w, h) if min(w,h)%2==1 else min(w,h)-1)
                        if k2 >= 3:
                            blurred = cv2.GaussianBlur(blurred, (k2, k2), 0)

                    img_cv[ey0:ey1, ex0:ex1] = blurred
                except Exception:
                    # fallback: use a large gaussian if possible
                    kf = clamp_odd(min(101, min(w, h) if min(w,h)%2==1 else min(w,h)-1))
                    if kf < 3:
                        kf = 3
                    img_cv[ey0:ey1, ex0:ex1] = cv2.GaussianBlur(roi, (kf, kf), 0)

                if debug:
                    # store rectangle and label for debug overlay
                    debug_rects.append(((ex0, ey0, ex1, ey1), matched_keys, line_text))

            # If debug: draw boxes and add text (non-destructive) - append small overlay
            if debug and debug_rects:
                overlay = img_cv.copy()
                for rect, mkeys, ltext in debug_rects:
                    (ex0, ey0, ex1, ey1) = rect
                    cv2.rectangle(overlay, (ex0, ey0), (ex1, ey1), (0, 0, 255), 2)
                    # put small label
                    try:
                        cv2.putText(overlay, ",".join(mkeys), (ex0, max(ey0-6,0)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0,0,255), 1, cv2.LINE_AA)
                    except Exception:
                        pass
                # Blend overlay
                img_cv = cv2.addWeighted(overlay, 0.6, img_cv, 0.4, 0)

            # Convert back to PIL and insert into out_doc
            img_rgb = cv2.cvtColor(img_cv, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(img_rgb)

            imgByteArr = io.BytesIO()
            pil_image.save(imgByteArr, format='PNG')
            imgByteArr.seek(0)

            new_page = out_doc.new_page(width=pil_image.width, height=pil_image.height)
            new_page.insert_image(new_page.rect, stream=imgByteArr.getvalue())

        out_doc.save(output_path, garbage=4, deflate=True)
        out_doc.close()
        doc.close()

    def redact_xlsx(self, input_path: str, output_path: str):
        """
        Mask textual PII in XLSX cells.
        """
        if not _HAS_OPENPYXL:
            raise RuntimeError("openpyxl is not installed. Install with: pip install openpyxl")
        wb = load_workbook(input_path)
        for sheet in wb.worksheets:
            for row in sheet.iter_rows(values_only=False):
                for cell in row:
                    val = cell.value
                    if isinstance(val, str):
                        has_pii, _ = line_contains_pii(val)
                        if has_pii:
                            cell.value = mask_matches(val)
        wb.save(output_path)

    def redact_docx(self, input_path: str, output_path: str):
        """
        Mask textual PII in DOCX runs and tables.
        """
        if not _HAS_PYDOCX:
            raise RuntimeError("python-docx is not installed. Install with: pip install python-docx")
        doc = Document(input_path)
        for para in doc.paragraphs:
            for run in para.runs:
                text = run.text
                if not text:
                    continue
                has_pii, _ = line_contains_pii(text)
                if has_pii:
                    run.text = mask_matches(text)
        for table in doc.tables:
            for r in table.rows:
                for c in r.cells:
                    for para in c.paragraphs:
                        for run in para.runs:
                            if run.text:
                                has_pii, _ = line_contains_pii(run.text)
                                if has_pii:
                                    run.text = mask_matches(run.text)
        doc.save(output_path)

    def redact_file(self, input_path: str, output_path: str, **kwargs):
        _, ext = os.path.splitext(input_path.lower())
        if ext == ".pdf":
            self.redact_pdf(input_path, output_path, **kwargs)
        elif ext in [".xlsx", ".xlsm", ".xltx", ".xltm"]:
            self.redact_xlsx(input_path, output_path)
        elif ext == ".docx":
            self.redact_docx(input_path, output_path)
        else:
            raise ValueError(f"Unsupported document type: {ext}")

