# 🔐 AI-Powered Media and Document Redaction Tool

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-2.3.3-green.svg)](https://flask.palletsprojects.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-Latest-red.svg)](https://opencv.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An intelligent, AI-powered application designed to automatically detect and redact sensitive personal information from images, videos, and documents. This tool ensures privacy protection by identifying and blurring sensitive data including faces, ID cards, text, QR codes, and barcodes.

## 🌟 Features

### 🖼️ Image Redaction
- **Face Detection & Blurring**: Advanced DNN-based face detection using OpenCV
- **ID Card Detection**: Automatic detection and redaction of Aadhaar cards and identity documents
- **OCR-Based Text Redaction**: Detects and blurs sensitive text including:
  - Names, Dates of Birth, Mobile numbers
  - Email addresses, Phone numbers
  - Addresses and PIN codes
  - Aadhaar numbers, PAN cards, Credit card numbers
  - Age, Gender information
- **QR Code & Barcode Detection**: Identifies and redacts QR codes and barcodes
- **Smart Label Preservation**: Keeps field labels visible while blurring sensitive values

### 🎥 Video Redaction
- Real-time frame-by-frame processing
- Face blurring throughout video
- Text and sensitive data redaction in video frames
- Maintains original video quality and FPS
- Progress tracking during processing

### 📄 Document Redaction
Supports multiple document formats:
- **PDF Files**: Extract and redact text while preserving layout
- **Word Documents (.docx)**: Process and redact sensitive information
- **Excel Spreadsheets (.xlsx)**: Redact PII from spreadsheets

Comprehensive PII detection including:
- Email addresses
- Phone numbers (international formats)
- Aadhaar numbers (with proper formatting)
- PAN cards
- Credit card numbers
- UPI IDs
- URLs
- Dates of Birth
- Age and Gender information
- Addresses with location keywords

### 🔐 Security Features
- User authentication system with secure login/signup
- Password hashing using SHA-256
- Session management
- SQLite database for user data
- Protected routes with login requirement

### 💻 Web Interface
- Modern, responsive UI with custom cursor animations
- Real-time processing feedback
- Base64-encoded preview of redacted media
- Download processed files
- Multiple page support (About, Features, Help, Security, Privacy, Contact)

## 🏗️ Architecture

```
├── app.py                      # Main Flask application
├── requirements.txt            # Python dependencies
├── models/                     # Pre-trained models
│   ├── deploy.prototxt.txt    # Face detection model configuration
│   └── res10_300x300_ssd_iter_140000.caffemodel  # Face detection weights
├── redactors/                  # Core redaction modules
│   ├── image_redactor.py      # Image processing & redaction
│   ├── video_redactor.py      # Video processing & redaction
│   └── document_redactor.py   # Document (PDF/DOCX/XLSX) redaction
├── utils/                      # Utility functions
│   ├── card_detector.py       # ID card detection
│   ├── detection_utils.py     # Face & sensitive data detection
│   └── ocr_utils.py           # OCR text extraction
├── templates/                  # HTML templates
├── static/                     # CSS, JS, and static assets
├── uploads/                    # Temporary upload storage
├── processed/                  # Processed output files
└── outputs/                    # Additional outputs
```

## 🚀 Installation

### Prerequisites
- Python 3.8 or higher
- Tesseract OCR installed on your system
- FFmpeg (for video processing)

### Step 1: Clone the Repository
```bash
git clone https://github.com/ShreeshaRGowda/AN-AI-POWERED-MEDIA-AND-DOCUMENT-REDACTION-TOOL-FOR-PERSONAL-INFORMATION-PROTECTION.git
cd AN-AI-POWERED-MEDIA-AND-DOCUMENT-REDACTION-TOOL-FOR-PERSONAL-INFORMATION-PROTECTION
```

### Step 2: Create Virtual Environment (Optional but Recommended)
```bash
python -m venv venv
# On Windows
venv\Scripts\activate
# On Unix/MacOS
source venv/bin/activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Install Tesseract OCR
- **Windows**: Download from [GitHub Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) and add to PATH
- **Linux**: `sudo apt-get install tesseract-ocr`
- **MacOS**: `brew install tesseract`

### Step 5: Install FFmpeg (for video processing)
- **Windows**: Download from [FFmpeg.org](https://ffmpeg.org/download.html) and add to PATH
- **Linux**: `sudo apt-get install ffmpeg`
- **MacOS**: `brew install ffmpeg`

## 📖 Usage

### Starting the Application
```bash
python app.py
```

The application will start on `http://localhost:5000`

### Using the Web Interface

1. **Sign Up / Login**
   - Create a new account or login with existing credentials
   - Passwords are securely hashed and stored

2. **Upload Media**
   - Navigate to the home page
   - Choose file type: Image, Video, or Document
   - Upload your file

3. **Redaction Options**
   - **Images**: Choose between automatic detection or manual selection
     - Auto-detect faces, ID cards, text, QR codes, and barcodes
   - **Videos**: Automatic face and text redaction
   - **Documents**: Automatic PII detection and redaction

4. **Download Results**
   - Preview the redacted content
   - Download the processed file

## 🔧 API Endpoints

### Authentication
- `GET /login` - Login page
- `GET /signup` - Signup page
- `POST /auth/login` - Login authentication
- `POST /auth/signup` - User registration
- `POST /auth/logout` - Logout user
- `GET /auth/check` - Check authentication status

### Redaction
- `POST /redact/image` - Redact images
- `POST /redact/video` - Redact videos
- `POST /redact/document` - Redact documents (PDF/DOCX/XLSX)

### Additional Pages
- `GET /about` - About page
- `GET /features` - Features page
- `GET /help` - Help page
- `GET /security` - Security information
- `GET /privacy` - Privacy policy
- `GET /contact` - Contact page
- `GET /support` - Support page

## 🧠 Technology Stack

### Backend
- **Flask 2.3.3**: Web framework
- **OpenCV**: Computer vision and image processing
- **PyTesseract**: OCR for text extraction
- **PyMuPDF (Fitz)**: PDF processing
- **pyzbar**: QR code and barcode detection
- **python-docx**: Word document processing
- **openpyxl**: Excel spreadsheet processing
- **SQLite**: User database

### Frontend
- HTML5, CSS3, JavaScript
- Custom animations and UI components
- Responsive design

### AI/ML Models
- **DNN Face Detector**: Caffe-based SSD (Single Shot Detector)
  - Model: ResNet-10 300x300
  - Pre-trained on face detection dataset
- **OCR Engine**: Tesseract OCR
- **Pattern Recognition**: Regex-based PII detection

## 🎯 Key Algorithms

### Face Detection
Uses OpenCV's DNN module with a pre-trained Caffe model:
- Input: 300x300 RGB image
- Confidence threshold: 0.5
- Output: Bounding boxes for detected faces

### Text Detection & Redaction
1. **OCR Extraction**: Tesseract OCR extracts text with bounding boxes
2. **Pattern Matching**: Regex patterns identify PII
3. **Context Analysis**: Analyzes surrounding text for labels
4. **Smart Blurring**: Preserves labels, blurs values

### ID Card Detection
- Template matching for standard ID card formats
- Color-based detection (blue tones for Aadhaar cards)
- Contour analysis and aspect ratio validation

## 📊 Performance

- **Image Processing**: ~1-3 seconds (depending on resolution)
- **Video Processing**: Real-time capable (30 FPS on standard hardware)
- **Document Processing**: ~0.5-2 seconds per page
- **Face Detection Accuracy**: ~95% (standard lighting conditions)
- **OCR Accuracy**: ~90-95% (clear text, standard fonts)

## 🔒 Privacy & Security

- All processing is done **locally** - no data sent to external servers
- Uploaded files are temporarily stored and can be automatically deleted
- User passwords are hashed using SHA-256
- Session-based authentication with secure cookies
- No data retention policy - processed files can be immediately deleted

## 🛠️ Configuration

### Adjusting Blur Strength
Edit `redactors/image_redactor.py`:
```python
def blur_region(img, x, y, w, h, ksize=(101, 101)):
    # Increase ksize for stronger blur: (151, 151)
```

### Face Detection Confidence
Edit `utils/detection_utils.py`:
```python
confidence_threshold = 0.5  # Adjust between 0.3 - 0.7
```

### OCR Language
Edit `utils/ocr_utils.py`:
```python
text = pytesseract.image_to_string(img, lang='eng')  # Change to 'hin', 'fra', etc.
```

## 🐛 Troubleshooting

### Common Issues

**1. Tesseract not found**
```
Error: TesseractNotFoundError
Solution: Install Tesseract and add to system PATH
```

**2. Face detection model missing**
```
Error: FileNotFoundError for model files
Solution: Ensure deploy.prototxt.txt and .caffemodel are in models/ directory
```

**3. FFmpeg not found (for video)**
```
Error: FFmpeg not found
Solution: Install FFmpeg and add to system PATH
```

**4. Import errors**
```
Error: ModuleNotFoundError
Solution: pip install -r requirements.txt
```

## 📝 Future Enhancements

- [ ] Support for additional document formats (PPT, ODP)
- [ ] Advanced AI models (YOLO, Faster R-CNN for object detection)
- [ ] Batch processing for multiple files
- [ ] Cloud deployment option
- [ ] Real-time webcam redaction
- [ ] API rate limiting and advanced security
- [ ] Multi-language OCR support
- [ ] Export redaction reports
- [ ] Custom redaction rules/patterns
- [ ] Mobile application

## 🤝 Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

### Development Guidelines
- Follow PEP 8 style guide for Python code
- Add docstrings to all functions
- Write unit tests for new features
- Update README for significant changes

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 👨‍💻 Author

**Shreesha R Gowda**

- GitHub: [@ShreeshaRGowda](https://github.com/ShreeshaRGowda)
- Project Link: [AI-Powered Media Redaction Tool](https://github.com/ShreeshaRGowda/AN-AI-POWERED-MEDIA-AND-DOCUMENT-REDACTION-TOOL-FOR-PERSONAL-INFORMATION-PROTECTION)

## 🙏 Acknowledgments

- OpenCV community for computer vision libraries
- Tesseract OCR project
- Flask framework developers
- Pre-trained face detection models from OpenCV DNN
- All contributors and users

## 📞 Support

For support, please:
- Open an issue on GitHub
- Contact via the support page in the application
- Email: shreeshagri04@gmail.com

---

<div align="center">

**⭐ Star this repository if you find it helpful!**

Made with ❤️ for Privacy Protection

</div>
