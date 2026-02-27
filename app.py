import os
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from PIL import Image, ImageEnhance
import torch
import torchvision.transforms as transforms

from model import CheXNet
import dashboard  # فيه analyze_results و generate_pdf_report
from report_utils import generate_report, diseases, disease_descriptions

# إعداد Flask
app = Flask(__name__)
app.secret_key = 'your_super_secret_key_here'

# مكان حفظ الصور المرفوعة
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# تحميل النموذج
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
model = CheXNet().to(device)
model.load_chexnet_weights("CheXNet-master/model.pth.tar")
model.eval()

# الأمراض اللي بيتنبأ بيها CheXNet
diseases = ['Atelectasis', 'Cardiomegaly', 'Effusion', 'Infiltration',
            'Mass', 'Nodule', 'Pneumonia', 'Pneumothorax',
            'Consolidation', 'Edema', 'Emphysema', 'Fibrosis',
            'Pleural_Thickening', 'Hernia']

users = {}

# -------- Preprocessing للصورة -------- #
def preprocess_image(image_path):
    img = Image.open(image_path).convert("L")  # Grayscale
    img = ImageEnhance.Contrast(img).enhance(1.5)
    img = ImageEnhance.Brightness(img).enhance(1.2)
    return img.convert("RGB")
# ------------------------------------- #

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            flash('Please login first')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

# تحليل صورة الأشعة
def analyze_xray(image_path):
    pil_img = preprocess_image(image_path)

    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406],
                             [0.229, 0.224, 0.225])
    ])
    input_tensor = transform(pil_img).unsqueeze(0).to(device)

    with torch.no_grad():
        outputs = model(input_tensor)
        probs = torch.sigmoid(outputs).cpu().numpy()[0]

    # تحويل النتائج إلى dict
    prob_dict = dict(zip(diseases, [float(p) for p in probs]))

    analyzed_results = dashboard.analyze_results(prob_dict)

    diagnosis = "✅ No major findings detected" if all(r['probability'] < 50 for r in analyzed_results) else "⚠️ Possible abnormalities detected. Medical follow-up is recommended."

    return diagnosis, analyzed_results

# -------- Routes -------- #
@app.route('/')
def index():
    return redirect(url_for('upload_xray'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        if u in users:
            flash('User already exists!')
            return redirect(url_for('register'))
        users[u] = p
        flash('Registration successful!')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        if users.get(u) == p:
            session['user'] = u
            return redirect(url_for('upload_xray'))
        flash('Invalid credentials!')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user', None)
    flash('Logged out successfully')
    return redirect(url_for('login'))

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_xray():
    if request.method == 'POST':
        if 'xray' not in request.files:
            flash("No file selected")
            return redirect(request.url)
        file = request.files['xray']
        if file.filename == '':
            flash("Choose a valid file")
            return redirect(request.url)

        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)

        diagnosis, results = analyze_xray(filepath)

        # حفظ النتائج في session عشان نستخدمها في PDF
        session['latest_result'] = [{**r, "probability": float(r["probability"])} for r in results]
        session['latest_diagnosis'] = diagnosis
        session['image_name'] = file.filename

        return render_template('dashboard.html',
                               filename=file.filename,
                               results=results,
                               diagnosis=diagnosis)

    return render_template('upload_xray.html')

@app.route('/download_report')
@login_required
def download_report():
    results = session.get('latest_result')
    diagnosis = session.get('latest_diagnosis')

    if not results:
        flash('No results available to download')
        return redirect(url_for('upload_xray'))

    # توليد تقرير PDF من النتائج
    pdf_buffer = dashboard.generate_pdf_report(results)

    return send_file(pdf_buffer,
                     as_attachment=True,
                     download_name=f"xray_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                     mimetype='application/pdf')
# ------------------------- #

if __name__ == '__main__':
    app.run(debug=True)