import cv2
from pyzbar.pyzbar import decode

# ✅ Make sure the path is correct
image = cv2.imread("sample_qr.png")

if image is None:
    print("❌ Failed to load image. Check file path!")
    exit()

barcodes = decode(image)

if not barcodes:
    print("❌ pyzbar did NOT detect any QR/barcode.")
else:
    for barcode in barcodes:
        print("✅ pyzbar Detected:", barcode.data.decode(), barcode.rect)

    cv2.imshow("QR Test", image)
    cv2.waitKey(0)
    cv2.destroyAllWindows()
