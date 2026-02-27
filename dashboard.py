from io import BytesIO
from flask import Flask, request, render_template, send_file
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle, Paragraph, SimpleDocTemplate, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
import os
from report_utils import generate_report, diseases, disease_descriptions
from PIL import Image as PILImage, ImageEnhance
import numpy as np

app = Flask(__name__)
pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

# ===== دالة تحسين الصور =====
def preprocess_image(image_path, target_size=(224, 224)):
    img = PILImage.open(image_path).convert('RGB')
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.2)
    enhancer = ImageEnhance.Brightness(img)
    img = enhancer.enhance(1.1)
    img = img.resize(target_size)
    img_array = np.array(img) / 255.0
    img_array = np.expand_dims(img_array, axis=0)
    return img_array

# ===== بيانات الأمراض بالعربي =====
diseases_info = {
    "Atelectasis": {"ar_name": "انخماص الرئة", "description": "حالة يحدث فيها انهيار جزئي للرئة..."},
    "Cardiomegaly": {"ar_name": "تضخم القلب", "description": "زيادة حجم القلب..."},
    "Effusion": {"ar_name": "انصباب", "description": "تجمع السوائل حول الرئة..."},
    # أضف باقي الأمراض هنا
}

# ===== تحليل النتائج =====
def get_color_and_status(prob):
    if prob < 0.1:
        return "green", "سليم"
    elif prob < 0.3:
        return "yellow", "تحذير"
    else:
        return "red", "محتمل"

def analyze_results(probabilities: dict) -> list:
    results = []
    for disease, prob in probabilities.items():
        if disease in diseases_info:
            color, status = get_color_and_status(prob)
            results.append({
                "disease": disease,
                "ar_name": diseases_info[disease]["ar_name"],
                "probability": round(prob * 100, 2),
                "color": color,
                "status": status,
                "description": diseases_info[disease]["description"]
            })
    results.sort(key=lambda x: x["probability"], reverse=True)
    return results

# ===== توليد PDF =====
def generate_pdf_report(results):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=60, bottomMargin=40)
    styles = getSampleStyleSheet()
    elements = []

    # اللوجو (مسار مضبوط)
    logo_path = os.path.join("static", "logo.png")
    if os.path.exists(logo_path):
        try:
            logo = Image(logo_path, width=80, height=80)
            elements.append(logo)
        except Exception:
            pass

    title = Paragraph("تقرير تحليل صور الأشعة", styles['Title'])
    elements.append(title)
    elements.append(Spacer(1, 12))

    data_table = [["المرض", "النسبة %", "الحالة", "الوصف"]]
    for res in results:
        data_table.append([res["ar_name"], f"{res['probability']}%", res["status"], res["description"]])

    table = Table(data_table, colWidths=[100, 60, 60, 250])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('FONTNAME', (0, 0), (-1, -1), 'STSong-Light'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('ALIGN', (1, 1), (2, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return buffer

# ===== Routes للـ Flask =====
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        file = request.files.get("xray_image")
        if file:
            # حفظ الصورة مؤقتًا
            img_path = os.path.join("static", file.filename)
            file.save(img_path)

            # تحسين الصورة
            processed_img = preprocess_image(img_path)

            # تحليل الصورة (هنا بيانات افتراضية، بدلها النموذج الفعلي)
            predictions = {"Atelectasis": 0.25, "Cardiomegaly": 0.12, "Effusion": 0.04}
            analyzed = analyze_results(predictions)

            # توليد PDF
            pdf_buffer = generate_pdf_report(analyzed)
            return send_file(pdf_buffer, as_attachment=True, download_name="report.pdf", mimetype="application/pdf")

    return render_template("index.html")

if __name__ == "__main__":
    app.run(debug=True)