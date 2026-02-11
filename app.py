from flask import Flask, render_template, request, send_file, session, jsonify, redirect, url_for
import os
import cv2
import uuid
import base64
import sqlite3
import hashlib
from werkzeug.utils import secure_filename
from redactors.image_redactor import redact_image
from redactors.video_redactor import redact_video
from redactors.document_redactor import DocumentRedactor
from utils.card_detector import detect_card_region
from functools import wraps
import subprocess  # Add this at the top if not already imported

app = Flask(__name__)
app.secret_key = 'supersecretkey'

# Add these configurations
UPLOAD_FOLDER = 'uploads'
PROCESSED_FOLDER = 'processed'
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'xlsx'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['PROCESSED_FOLDER'] = PROCESSED_FOLDER

# Create required directories
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROCESSED_FOLDER, exist_ok=True)


def init_db():
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


# Initialize database on startup
init_db()


@app.route('/')
@login_required
def index():
    return render_template('index.html')


@app.route('/login')
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('login.html')


@app.route('/signup')
def signup():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('signup.html')


@app.route('/auth/login', methods=['POST'])
def auth_login():
    data = request.json
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"success": False, "message": "Username and password required"})

    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()

    # Check by username or email
    cursor.execute('SELECT id, username, password_hash FROM users WHERE username = ? OR email = ?',
                   (username, username))
    user = cursor.fetchone()
    conn.close()

    if user and user[2] == hash_password(password):
        session['user_id'] = user[0]
        session['username'] = user[1]
        return jsonify({"success": True, "message": "Login successful"})
    else:
        return jsonify({"success": False, "message": "Invalid credentials"})


@app.route('/auth/signup', methods=['POST'])
def auth_signup():
    data = request.json
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({"success": False, "message": "All fields are required"})

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must be at least 6 characters"})

    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()

    try:
        cursor.execute('INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                       (username, email, hash_password(password)))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": "Account created successfully"})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"success": False, "message": "Username or email already exists"})


@app.route('/auth/logout', methods=['POST'])
def auth_logout():
    session.clear()
    return jsonify({"success": True})


@app.route('/auth/check')
def auth_check():
    if 'user_id' in session:
        return jsonify({"authenticated": True, "username": session.get('username')})
    else:
        return jsonify({"authenticated": False})


@app.route('/features')
@login_required
def features():
    return render_template('features.html')


@app.route('/about')
@login_required
def about():
    return render_template('about.html')


@app.route('/help')
@login_required
def help():
    return render_template('help.html')


@app.route('/privacy')
@login_required
def privacy():
    return render_template('privacy.html')


@app.route('/security')
@login_required
def security():
    return render_template('security.html')


@app.route('/support')
@login_required
def support():
    return render_template('support.html')


@app.route('/contact')
@login_required
def contact():
    return render_template('contact.html')


# -------- IMAGE: upload --------
@app.route('/upload', methods=['POST'])
@login_required
def upload_file():
    file = request.files.get('file')
    if not file:
        return "No file uploaded", 400

    filename = secure_filename(file.filename)
    original_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(original_path)
    session['last_image'] = filename

    redacted_filename = os.path.splitext(filename)[0] + "_redacted.png"
    redacted_path = os.path.join(app.config['UPLOAD_FOLDER'], redacted_filename)

    redact_image(original_path, redacted_path)
    return send_file(redacted_path, mimetype='image/png')


# -------- IMAGE: camera capture --------
@app.route('/capture', methods=['POST'])
@login_required
def capture_image():
    data = request.json.get("image")
    if not data:
        return "No image data received", 400

    header, encoded = data.split(",", 1)
    img_data = base64.b64decode(encoded)

    filename = "captured_image.png"
    original_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    with open(original_path, "wb") as f:
        f.write(img_data)

    session['last_image'] = filename
    redacted_filename = "captured_image_redacted.png"
    redacted_path = os.path.join(app.config['UPLOAD_FOLDER'], redacted_filename)

    redact_image(original_path, redacted_path)
    return send_file(redacted_path, mimetype='image/png')


@app.route('/redact_frame', methods=['POST'])
@login_required
def redact_frame():
    data = request.json.get('image')
    if not data:
        return jsonify({'error': 'No image data received'}), 400

    # Accept data URL; split header
    try:
        header, encoded = data.split(',', 1)
    except Exception:
        return jsonify({'error': 'Invalid image data'}), 400

    img_data = base64.b64decode(encoded)
    unique_id = str(uuid.uuid4())
    input_filename = f"frame_{unique_id}.png"
    output_filename = f"frame_{unique_id}_redacted.png"
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], input_filename)
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)

    with open(input_path, 'wb') as f:
        f.write(img_data)

    try:
        redact_image(input_path, output_path)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    # Return the redacted image; caller should cleanup old files if needed
    return send_file(output_path, mimetype='image/png')


# -------- VIDEO: upload file and redact --------
def convert_to_h264(input_path, output_path):
    subprocess.run([
        'ffmpeg', '-y', '-i', input_path,
        '-c:v', 'libx264', '-c:a', 'aac', '-strict', 'experimental',
        output_path
    ])

@app.route('/process_video', methods=['POST'])
@login_required
def process_video():
    if 'video' not in request.files:
        return jsonify({"error": "No video uploaded"}), 400

    video_file = request.files['video']
    if video_file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    input_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(video_file.filename))
    video_file.save(input_path)

    os.makedirs("processed", exist_ok=True)
    temp_output_path = os.path.join("processed", "output_temp.mp4")
    final_output_path = os.path.join("processed", "output.mp4")

    try:
        redact_video(input_path, temp_output_path)   # Your video redaction logic
        convert_to_h264(temp_output_path, final_output_path)  # Convert to browser-compatible format
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return send_file(final_output_path, mimetype="video/mp4", as_attachment=False)

@app.route('/upload_video', methods=['POST'])
@login_required
def upload_video():
    if 'video' not in request.files:
        return jsonify({"error": "No video uploaded"}), 400

    video_file = request.files['video']
    if video_file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    input_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(video_file.filename))
    video_file.save(input_path)

    os.makedirs("processed", exist_ok=True)
    temp_output_path = os.path.join("processed", "output_temp.mp4")
    final_output_path = os.path.join("processed", "output.mp4")

    try:
        redact_video(input_path, temp_output_path)
        convert_to_h264(temp_output_path, final_output_path)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return send_file(final_output_path, mimetype="video/mp4", as_attachment=False)

@app.route('/capture_video', methods=['POST'])
@login_required
def capture_video():
    file = request.files.get('video')
    if not file:
        return "No video blob", 400

    unique_id = str(uuid.uuid4())
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], f"capture_{unique_id}.webm")
    file.save(input_path)
    session['last_video'] = input_path

    output_path = os.path.join(app.config['UPLOAD_FOLDER'], f"capture_{unique_id}_redacted.mp4")
    redact_video(input_path, output_path)

    return send_file(output_path, mimetype="video/mp4", as_attachment=False, download_name=os.path.basename(output_path))


# -------- Extra: blur full detected card area on last image --------
@app.route('/blur_full_card', methods=['POST'])
@login_required
def blur_full_card():
    filename = session.get('last_image')
    if not filename:
        return "No file found", 400

    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    img = cv2.imread(path)
    if img is None:
        return "Image not found", 404

    x, y, w, h = detect_card_region(img)
    if w > 0 and h > 0:
        card_region = img[y:y + h, x:x + w]
        blurred = cv2.GaussianBlur(card_region, (251, 251), 0)
        img[y:y + h, x:x + w] = blurred

    out_path = os.path.join(app.config['UPLOAD_FOLDER'], 'full_card_blurred.png')
    cv2.imwrite(out_path, img)
    return send_file(out_path, mimetype='image/png')


# -------- Reset to last original image --------
@app.route('/reset', methods=['POST'])
@login_required
def reset_image():
    filename = session.get('last_image')
    if not filename:
        return "No file found", 400
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(path):
        return "Original image missing", 404
    return send_file(path, mimetype='image/png')


@app.route('/send_contact', methods=['POST'])
@login_required
def send_contact():
    try:
        data = request.json
        name = data.get('name')
        email = data.get('email')
        subject = data.get('subject')
        message = data.get('message')

        # In production, you would configure proper SMTP settings
        print(f"Contact Form Submission:")
        print(f"Name: {name}")
        print(f"Email: {email}")
        print(f"Subject: {subject}")
        print(f"Message: {message}")
        print("-" * 50)

        # For now, return success - you can configure SMTP later
        return jsonify({"success": True, "message": "Message received successfully! We'll get back to you soon."})

    except Exception as e:
        print(f"Contact form error: {str(e)}")
        return jsonify({"success": False, "message": "Failed to send message. Please try again."})


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/process_document', methods=['POST'])
def process_document():
    try:
        # Check if file was uploaded
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No selected file'}), 400
            
        if not allowed_file(file.filename):
            return jsonify({'error': 'File type not supported'}), 400

        # Secure the filename and save
        filename = secure_filename(file.filename)
        input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(input_path)

        # Create output filename
        base, ext = os.path.splitext(filename)
        output_filename = f"{base}_redacted{ext}"
        output_path = os.path.join(app.config['PROCESSED_FOLDER'], output_filename)

        # Process the document
        try:
            redactor = DocumentRedactor()
            redactor.redact_file(input_path, output_path)

            # Set correct mimetype
            mime_types = {
                '.pdf': 'application/pdf',
                '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            }
            
            return send_file(
                output_path,
                mimetype=mime_types.get(ext.lower(), 'application/octet-stream'),
                as_attachment=True,
                download_name=output_filename
            )

        except Exception as e:
            return jsonify({'error': f'Processing error: {str(e)}'}), 500

        finally:
            # Clean up input file
            try:
                if os.path.exists(input_path):
                    os.remove(input_path)
            except Exception as e:
                app.logger.error(f"Error cleaning up: {str(e)}")

    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


if __name__ == '__main__':
    app.run(host="localhost", port=5000, debug=True)
