"""
Relleno de formularios bancarios (כתב הרשאה / הסכמה למסירת נתוני אשראי)
para Spritzer Mashkanta. Escribe texto por encima de los PDF oficiales.

Coordenadas en puntos PDF (página A4 595x842), medidas desde arriba
(top) como las entrega pdfplumber; se convierten a baseline PDF al dibujar.

Operaciones del SPEC:
  ("r",  page, x_right, top, key, size)   texto alineado a la derecha (hebreo)
  ("l",  page, x_left,  top, key, size)   texto alineado a la izquierda (números, mail)
  ("c",  page, x_center,top, key, size)   texto centrado
  ("x",  page, x, top)                    marca ✓ en una casilla
  ("t",  page, x_right, top, "texto", size)  texto fijo
key puede ser c1_name, c1_id, c1_phone, c1_email, c1_address,
c2_* (segundo prestatario), adv_name, adv_id, adv_phone, adv_email.
Si el valor está vacío no se escribe nada.
"""
import io, os, logging
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, NameObject
from bidi.algorithm import get_display

logging.getLogger("pypdf").setLevel(logging.ERROR)

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")
_FONT_CANDIDATES = [
    os.path.join(HERE, "fonts", "FreeSans.ttf"),
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]
FONT = next((p for p in _FONT_CANDIDATES if os.path.exists(p)), _FONT_CANDIDATES[0])
pdfmetrics.registerFont(TTFont("HE", FONT))

H = 842.0  # alto A4

# Datos del asesor: vienen de variables de entorno (Render) para no publicarlos en el repositorio.
ADVISOR = {
    "adv_name": os.environ.get("ADVISOR_NAME", "יהושע שפריצר ששון"),
    "adv_id": os.environ.get("ADVISOR_ID", ""),
    "adv_phone": os.environ.get("ADVISOR_PHONE", "055-2848060"),
    "adv_email": os.environ.get("ADVISOR_EMAIL", "yeoshua@spritzer-mashkanta.com"),
}

# ---------------------------------------------------------------- SPEC
SPEC = {
    # ---- Leumi: ייפוי כוח לטובת יועץ משכנתאות (3 pág.)
    "leumi_hasmaja": [
        ("r", 1, 468, 132, "c1_name", 9), ("c", 1, 83, 132, "c1_id", 9),
        ("r", 1, 468, 143, "c2_name", 9), ("c", 1, 83, 143, "c2_id", 9),
        ("r", 1, 468, 281, "adv_name", 9), ("c", 1, 80, 281, "adv_id", 9),
        # pág. 2 – אימות חתימה בפני היועץ
        ("c", 2, 467, 494, "adv_name", 8),
        ("r", 2, 403, 510, "c1_name", 8), ("c", 2, 222, 510, "c1_id", 8),
        ("r", 2, 403, 525, "c2_name", 8), ("c", 2, 222, 525, "c2_id", 8),
    ],
    # ---- Discount: כתב הרשאה ליועץ משכנתאות חיצוני (2 pág.)
    "discount_hasmaja": [
        ("r", 1, 563, 144, "c1_name", 9), ("c", 1, 340, 144, "c1_id", 9), ("c", 1, 229, 144, "c1_phone", 9),
        ("r", 1, 563, 161, "c2_name", 9), ("c", 1, 340, 161, "c2_id", 9), ("c", 1, 229, 161, "c2_phone", 9),
        # tabla del asesor (fila 1)
        ("r", 1, 563, 241, "adv_name", 8), ("c", 1, 404, 241, "adv_id", 8), ("c", 1, 315, 241, "adv_phone", 8),
        # pie pág. 1: nombres junto a las firmas
        ("c", 1, 446, 742, "c1_name", 8), ("c", 1, 234, 742, "c2_name", 8),
        # pág. 2: nombre + celular junto a la firma
        ("c", 2, 446, 627, "c1_name", 8), ("c", 2, 340, 627, "c1_phone", 8),
        ("c", 2, 446, 661, "c2_name", 8), ("c", 2, 340, 661, "c2_phone", 8),
    ],
    # ---- Discount: הסכמה למסירת נתוני אשראי (1 pág.)
    "discount_netunei": [
        ("r", 1, 435, 197, "c1_name", 9), ("c", 1, 115, 197, "c1_id", 9),
        ("x", 1, 533, 329),                      # מבקש/ת ההלוואה (הלווה)
        ("r", 1, 383, 298, "adv_name", 9), ("c", 1, 153, 298, "adv_id", 9),
        ("x", 1, 533, 348),                      # יועץ משכנתאות חיצוני
    ],
    # ---- Mercantil (mismo formato que Discount)
    "mercantil_hasmaja": [
        ("r", 1, 552, 142, "c1_name", 9), ("c", 1, 340, 142, "c1_id", 9), ("c", 1, 226, 142, "c1_phone", 9),
        ("r", 1, 552, 159, "c2_name", 9), ("c", 1, 340, 159, "c2_id", 9), ("c", 1, 226, 159, "c2_phone", 9),
        ("r", 1, 559, 226, "adv_name", 8), ("c", 1, 405, 226, "adv_id", 8), ("c", 1, 316, 226, "adv_phone", 8),
        ("c", 1, 460, 747, "c1_name", 8), ("c", 1, 266, 747, "c2_name", 8),
        ("c", 2, 446, 303, "c1_name", 8), ("c", 2, 340, 303, "c1_phone", 8),
        ("c", 2, 446, 355, "c2_name", 8), ("c", 2, 340, 355, "c2_phone", 8),
    ],
    # ---- Hapoalim: כתב הרשאה (5 pág.)
    "hapoalim_hasmaja": [
        ("r", 1, 563, 124, "c1_name", 9), ("c", 1, 361, 124, "c1_id", 9), ("c", 1, 251, 124, "c1_phone", 9), ("l", 1, 45, 124, "c1_email", 7),
        ("r", 1, 563, 141, "c2_name", 9), ("c", 1, 361, 141, "c2_id", 9), ("c", 1, 251, 141, "c2_phone", 9), ("l", 1, 45, 141, "c2_email", 7),
        ("r", 1, 560, 262, "adv_name", 9), ("c", 1, 367, 262, "adv_id", 9),
        # pág. 3: nombres junto a las firmas
        ("c", 3, 504, 513, "c1_name", 8), ("c", 3, 231, 513, "c2_name", 8),
        # pág. 4: אימות חתימה ע"י היועץ
        ("c", 4, 296, 320, "adv_name", 8),
    ],
    # ---- Hapoalim: הסכמה למסירת נתוני אשראי
    "hapoalim_netunei": [
        ("r", 1, 480, 155, "c1_name", 9), ("c", 1, 262, 155, "c1_id", 9),
        ("r", 1, 288, 181, "c1_address", 8),
        ("x", 1, 499, 358),                      # משכנתא
    ],
    # ---- Mizrahi-Tefahot: כתב הסמכה (3 pág.)
    "mizrahi_hasmaja": [
        ("r", 1, 530, 188, "c1_name", 9), ("c", 1, 280, 188, "c1_id", 9), ("c", 1, 116, 188, "c1_phone", 8),
        ("r", 1, 530, 203, "c2_name", 9), ("c", 1, 280, 203, "c2_id", 9), ("c", 1, 116, 203, "c2_phone", 8),
        ("r", 1, 542, 256, "adv_name", 9), ("c", 1, 164, 256, "adv_id", 9),
        # pág. 3: tabla de firmas
        ("r", 3, 517, 160, "c1_name", 8), ("c", 3, 367, 160, "c1_id", 8),
        ("r", 3, 517, 173, "c2_name", 8), ("c", 3, 367, 173, "c2_id", 8),
        ("c", 3, 297, 316, "adv_name", 8),
    ],
    # ---- Mizrahi: הסכמה למסירת נתוני אשראי
    "mizrahi_netunei": [
        ("r", 1, 484, 184, "c1_name", 9), ("c", 1, 310, 184, "c1_id", 9),
        ("r", 1, 279, 202, "c1_address", 8),
    ],
    # ---- Benleumi (FIBI): ייפוי כוח (4 pág.)
    "benleumi_hasmaja": [
        ("r", 1, 554, 294, "c1_name", 9), ("c", 1, 199, 294, "c1_id", 9),
        ("r", 1, 554, 312, "c2_name", 9), ("c", 1, 199, 312, "c2_id", 9),
        ("r", 1, 554, 365, "adv_name", 9), ("c", 1, 199, 365, "adv_id", 9),
        # pág. 2: אימות ע"י היועץ
        ("c", 2, 445, 658, "adv_name", 8),
        ("r", 2, 535, 675, "c1_name", 8), ("c", 2, 355, 675, "c1_id", 8),
        ("r", 2, 299, 675, "c2_name", 8), ("c", 2, 140, 675, "c2_id", 8),
        ("c", 2, 340, 757, "adv_name", 8),
    ],
    # ---- Benleumi: הסכמה למסירת נתוני אשראי
    "benleumi_netunei": [
        ("r", 1, 549, 225, "c1_name", 9), ("c", 1, 254, 216, "c1_id", 9), ("x", 1, 344, 212),
        ("r", 1, 520, 260, "c1_address", 8),
        ("x", 1, 546, 430),                      # משכנתא
    ],
    # ---- Bank Yerushalaim: כתב הסמכה (4 pág.)
    "yerushalaim_hasmaja": [
        ("r", 1, 502, 145, "c1_name", 8), ("c", 1, 375, 145, "c1_id", 8), ("r", 1, 341, 145, "c1_address", 6.5), ("c", 1, 199, 145, "c1_phone", 7), ("l", 1, 92, 145, "c1_email", 6),
        ("r", 1, 502, 157, "c2_name", 8), ("c", 1, 375, 157, "c2_id", 8), ("r", 1, 341, 157, "c2_address", 6.5), ("c", 1, 199, 157, "c2_phone", 7), ("l", 1, 92, 157, "c2_email", 6),
        ("r", 1, 502, 244, "adv_name", 9), ("c", 1, 194, 244, "adv_id", 9),
        # pág. 3: אימות חתימה וזיהוי (por el asesor)
        ("c", 3, 380, 582, "c1_name", 8), ("c", 3, 280, 582, "c1_id", 8),
        ("c", 3, 172, 582, "c2_name", 8), ("c", 3, 444, 594, "c2_id", 8),
        ("c", 3, 458, 641, "adv_name", 8), ("c", 3, 357, 641, "adv_id", 8),
    ],
    # ---- Mercantil no tiene נתוני אשראי propio (usa el de Discount)
    # ---- Yahav: הסכמה למסירת נתוני אשראי
    "yahav_netunei": [
        ("c", 1, 464, 122, "c1_name", 8), ("c", 1, 322, 122, "c1_id", 8),
        ("r", 1, 292, 138, "c1_address", 8),
        ("x", 1, 517, 300), ("t", 1, 476, 301, "משכנתא", 8),
        ("c", 1, 390, 679, "adv_name", 8),      # שם הגורם המזהה
    ],
    # ---- Harel 60+: הודעה בנוגע לקבלת חיווי אשראי
    "harel_netunei": [
        ("r", 1, 486, 369, "c1_name", 9), ("r", 1, 548, 405, "c1_id", 9),
        ("r", 1, 192, 369, "c2_name", 9), ("r", 1, 253, 405, "c2_id", 9),
    ],
}

# qué formularios tiene cada banco
BANKS = {
    "leumi":       ["leumi_hasmaja"],
    "discount":    ["discount_hasmaja", "discount_netunei"],
    "mercantil":   ["mercantil_hasmaja", "discount_netunei"],
    "benleumi":    ["benleumi_hasmaja", "benleumi_netunei"],
    "hapoalim":    ["hapoalim_hasmaja", "hapoalim_netunei"],
    "mizrahi":     ["mizrahi_hasmaja", "mizrahi_netunei"],
    "yerushalaim": ["yerushalaim_hasmaja"],
    "yahav":       ["yahav_netunei"],
    "harel":       ["harel_netunei"],
}


def _vis(s: str) -> str:
    return get_display(s)


def fill(form: str, data: dict) -> bytes:
    """Devuelve el PDF del formulario `form` con los datos escritos encima."""
    if form not in SPEC:
        raise KeyError(f"formulario desconocido: {form}")
    values = {**ADVISOR, **{k: (v or "").strip() for k, v in data.items()}}
    reader = PdfReader(os.path.join(TEMPLATES, f"{form}.pdf"))
    writer = PdfWriter(clone_from=reader)
    ops_by_page = {}
    for op in SPEC[form]:
        ops_by_page.setdefault(op[1], []).append(op)
    for pi, page in enumerate(writer.pages, start=1):
        ops = ops_by_page.get(pi)
        if ops:
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=(float(page.mediabox.width), float(page.mediabox.height)))
            for op in ops:
                kind = op[0]
                if kind == "x":
                    _, _, x, top = op
                    c.setFont("HE", 10)
                    c.drawCentredString(x, H - top, "✓")
                    continue
                if kind == "t":
                    _, _, x, top, text, size = op
                else:
                    _, _, x, top, key, size = op
                    text = values.get(key, "")
                if not text:
                    continue
                c.setFont("HE", size)
                shown = _vis(text)
                y = H - top
                if kind in ("r", "t"):
                    c.drawRightString(x, y, shown)
                elif kind == "l":
                    c.drawString(x, y, shown)
                else:
                    c.drawCentredString(x, y, shown)
            c.save()
            buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
    # aplanar campos de formulario (Discount/Mercantil) para que no tapen el texto
    if "/AcroForm" in writer._root_object:
        del writer._root_object["/AcroForm"]
    for page in writer.pages:
        if "/Annots" in page:
            keep = ArrayObject([a for a in page["/Annots"] if a.get_object().get("/Subtype") != "/Widget"])
            if keep:
                page[NameObject("/Annots")] = keep
            else:
                del page["/Annots"]
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def fill_bank(bank: str, data: dict) -> list[tuple[str, bytes]]:
    """Todos los formularios de un banco: [(nombre_archivo, pdf_bytes), ...]"""
    return [(f"{form}.pdf", fill(form, data)) for form in BANKS[bank]]

# ---------------------------------------------------------------- PACK
DEFAULT_BANKS = ["leumi", "discount", "mercantil", "benleumi", "hapoalim", "mizrahi", "yerushalaim"]

BANK_NAMES = {
    "leumi": ("לאומי", "Leumi"), "discount": ("דיסקונט", "Discount"), "mercantil": ("מרכנתיל", "Mercantil"),
    "benleumi": ("הבינלאומי", "Benleumi (FIBI)"), "hapoalim": ("הפועלים", "Hapoalim"),
    "mizrahi": ("מזרחי-טפחות", "Mizrahi-Tefahot"), "yerushalaim": ("ירושלים", "Jerusalem"),
    "yahav": ("יהב", "Yahav"), "harel": ("הראל", "Harel"),
}
FORM_TITLES = {
    "hasmaja": ("כתב הרשאה ליועץ משכנתאות", "Autorización al asesor", "Advisor authorization"),
    "netunei": ("הסכמה למסירת נתוני אשראי", "Consentimiento datos de crédito", "Credit-data consent"),
}

COVER_TEXT = {
    "he": {
        "title": "טפסי הסמכה ליועץ משכנתאות",
        "for": "עבור: {name}",
        "date": "תאריך: {date}",
        "what": "בקובץ זה {n} טפסים של {b} בנקים. הפרטים כבר מולאו – נא לבדוק ולתקן אם צריך.",
        "steps": [
            "להדפיס את כל הקובץ.",
            "לחתום בכל מקום שמסומן \"חתימת הלווה\" / \"חתימה\" בכל טופס (כל הלווים חותמים).",
            "לצלם או לסרוק את כל העמודים החתומים ולשלוח כאן בוואטסאפ.",
            "לצרף צילום תעודת זהות + ספח של כל לווה.",
        ],
        "cols": ("#", "בנק", "טופס", "עמודים"),
        "footer": "יהושע שפריצר ששון · יועץ משכנתאות · 055-284-8060 · spritzer-mashkanta.com",
    },
    "es": {
        "title": "Formularios de autorización para el asesor hipotecario",
        "for": "Para: {name}",
        "date": "Fecha: {date}",
        "what": "Este archivo contiene {n} formularios de {b} bancos. Los datos ya están completados: revisalos y corregí si hace falta.",
        "steps": [
            "Imprimir todo el archivo.",
            "Firmar en cada lugar marcado \"חתימת הלווה\" / \"חתימה\" en cada formulario (firman todos los solicitantes).",
            "Sacar foto o escanear todas las páginas firmadas y mandarlas por este WhatsApp.",
            "Adjuntar foto de la תעודת זהות + ספח de cada solicitante.",
        ],
        "cols": ("#", "Banco", "Formulario", "Páginas"),
        "footer": "Yeoshua Spritzer Sasson · Asesor hipotecario · 055-284-8060 · spritzer-mashkanta.com",
    },
    "en": {
        "title": "Mortgage-advisor authorization forms",
        "for": "For: {name}",
        "date": "Date: {date}",
        "what": "This file contains {n} forms from {b} banks. Your details are pre-filled – please check and correct if needed.",
        "steps": [
            "Print the whole file.",
            "Sign wherever marked \"חתימת הלווה\" / \"חתימה\" on each form (all borrowers sign).",
            "Photograph or scan all signed pages and send them back here on WhatsApp.",
            "Attach a photo of each borrower's ID card + ספח.",
        ],
        "cols": ("#", "Bank", "Form", "Pages"),
        "footer": "Yeoshua Spritzer Sasson · Mortgage advisor · 055-284-8060 · spritzer-mashkanta.com",
    },
}


def _cover(lang: str, name: str, rows: list, n_forms: int, n_banks: int, date: str) -> bytes:
    """Carátula A4. rows = [(idx, bank_label, form_label, 'p-q'), ...]"""
    t = COVER_TEXT.get(lang, COVER_TEXT["he"])
    rtl = lang == "he"
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595.0, H))
    W = 595.0
    L, R = 50, W - 50

    def txt(y, s, size, bold=False, align=None):
        c.setFont("HE", size)
        shown = _vis(s)
        a = align or ("r" if rtl else "l")
        if a == "r": c.drawRightString(R, H - y, shown)
        elif a == "c": c.drawCentredString(W / 2, H - y, shown)
        else: c.drawString(L, H - y, shown)

    c.setFillColorRGB(0.12, 0.22, 0.40)
    c.rect(0, H - 90, W, 90, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    txt(55, t["title"], 18)
    txt(78, t["footer"], 9)
    c.setFillColorRGB(0, 0, 0)
    txt(125, t["for"].format(name=name), 12)
    txt(143, t["date"].format(date=date), 10)
    txt(172, t["what"].format(n=n_forms, b=n_banks), 10)
    y = 200
    for i, step in enumerate(t["steps"], 1):
        txt(y, f"{i}. {step}", 10); y += 17
    # tabla
    y += 12
    cols = t["cols"]
    if rtl:
        xs = [R, R - 30, R - 150, L + 60]   # #, banco, formulario, páginas (derecha→izquierda)
        aligns = ["r", "r", "r", "l"]
    else:
        xs = [L, L + 30, L + 170, R]
        aligns = ["l", "l", "l", "r"]
    c.setFillColorRGB(0.92, 0.92, 0.92); c.rect(L - 5, H - y - 5, R - L + 10, 18, stroke=0, fill=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("HE", 9.5)
    for x, a, s in zip(xs, aligns, cols):
        (c.drawRightString if a == "r" else c.drawString)(x, H - y + 1, _vis(s))
    y += 18
    c.setFont("HE", 9.5)
    for row in rows:
        for x, a, s in zip(xs, aligns, row):
            (c.drawRightString if a == "r" else c.drawString)(x, H - y, _vis(str(s)))
        c.setStrokeColorRGB(0.8, 0.8, 0.8); c.line(L - 5, H - y - 5, R + 5, H - y - 5)
        y += 16
    c.setFont("HE", 8); c.setFillColorRGB(0.4, 0.4, 0.4)
    c.drawCentredString(W / 2, 40, _vis(t["footer"]))
    c.save()
    return buf.getvalue()


def pack(banks: list, data: dict, lang: str = "he", date: str = "") -> bytes:
    """Un solo PDF: carátula + todos los formularios de los bancos indicados."""
    banks = [b for b in (banks or []) if b in BANKS] or list(DEFAULT_BANKS)
    lang = lang if lang in COVER_TEXT else "he"
    li = {"he": 0, "es": 1, "en": 2}[lang]
    writer = PdfWriter()
    rows, parts, page = [], [], 2  # la carátula es la página 1
    seen = set()
    idx = 0
    for b in banks:
        for form in BANKS[b]:
            key = (form, b)
            if key in seen: continue
            seen.add(key)
            pdf = fill(form, data)
            n = len(PdfReader(io.BytesIO(pdf)).pages)
            idx += 1
            kind = "hasmaja" if form.endswith("hasmaja") else "netunei"
            bank_label = BANK_NAMES[b][0 if lang == "he" else 1]
            form_label = FORM_TITLES[kind][li]
            rows.append((idx, bank_label, form_label, f"{page}-{page + n - 1}" if n > 1 else str(page)))
            parts.append(pdf)
            page += n
    cover = _cover(lang, data.get("c1_name", "") + ((" + " + data["c2_name"]) if data.get("c2_name") else ""),
                   rows, idx, len(banks), date)
    for pdf in [cover] + parts:
        writer.append(PdfReader(io.BytesIO(pdf)))
    out = io.BytesIO(); writer.write(out)
    return out.getvalue()
