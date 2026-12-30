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


# ---------------------------------------------------------------- FIRMAS
# Dónde firma cada uno: (página, x_centro, top, quién)  quién = c1 | c2 | adv
SIG = {
    "leumi_hasmaja":       [(1, 480, 797, "c1"), (1, 400, 797, "c2"), (2, 470, 397, "c1"), (2, 290, 397, "c2"), (2, 425, 600, "adv")],
    "discount_hasmaja":    [(1, 335, 735, "c1"), (1, 115, 735, "c2"), (2, 235, 622, "c1"), (2, 235, 655, "c2"), (2, 300, 690, "adv")],
    "discount_netunei":    [(1, 225, 548, "c1")],
    "mercantil_hasmaja":   [(1, 365, 750, "c1"), (1, 160, 750, "c2"), (2, 235, 298, "c1"), (2, 235, 350, "c2"), (2, 300, 403, "adv")],
    "benleumi_hasmaja":    [(2, 415, 573, "c1"), (2, 185, 573, "c2"), (2, 220, 745, "adv")],
    "benleumi_netunei":    [(1, 110, 698, "c1")],
    "hapoalim_hasmaja":    [(3, 385, 510, "c1"), (3, 100, 510, "c2"), (4, 105, 318, "adv")],
    "hapoalim_netunei":    [(1, 200, 645, "c1")],
    "mizrahi_hasmaja":     [(3, 255, 158, "c1"), (3, 255, 171, "c2"), (3, 125, 315, "adv")],
    "mizrahi_netunei":     [(1, 200, 708, "c1")],
    "yerushalaim_hasmaja": [(3, 330, 520, "c1"), (3, 230, 520, "c2"), (3, 235, 637, "adv")],
    "yahav_netunei":       [(1, 420, 636, "c1"), (1, 410, 692, "adv")],
    "harel_netunei":       [(1, 430, 437, "c1"), (1, 135, 437, "c2")],
}
# formularios de נתוני אשראי que son por persona (un ejemplar por prestatario)
PER_PERSON = {"discount_netunei", "benleumi_netunei", "hapoalim_netunei", "mizrahi_netunei", "yahav_netunei"}


# --- firma del asesor: NUNCA en el código (repo público). Se lee de un secreto de Render:
#   ADVISOR_SIGNATURE_FILE (Secret File, default /etc/secrets/firma_adv.png) o ADVISOR_SIGNATURE_B64 (env var).
import base64 as _b64
from reportlab.lib.utils import ImageReader
_SIG_IMG = None


def _sig_image():
    global _SIG_IMG
    if _SIG_IMG is None:
        candidates = [os.environ.get("ADVISOR_SIGNATURE_FILE", ""), "/etc/secrets/firma_adv.png", "/etc/secrets/firma_adv.b64",
                      os.path.join(os.path.dirname(os.path.abspath(__file__)), "firma_adv.png")]   # la misma que usa el contrato
        raw = None
        for path in candidates:
            if path and os.path.exists(path):
                with open(path, "rb") as f:
                    raw = f.read()
                if not raw.startswith(b"\x89PNG"):          # archivo de texto con base64
                    raw = _b64.b64decode(b"".join(raw.split()))
                break
        if raw is None and os.environ.get("ADVISOR_SIGNATURE_B64"):
            raw = _b64.b64decode(os.environ["ADVISOR_SIGNATURE_B64"])
        if raw:
            _SIG_IMG = ImageReader(io.BytesIO(raw))
    return _SIG_IMG


SIG_W = 62   # ancho en puntos al estampar
# Formularios donde la línea del asesor es una firma simple (no una declaración de que presenció la firma del cliente):
# ahí la firma se estampa automáticamente. En el resto queda la marca azul y el asesor firma después de recibir el original firmado.
STAMP_FORMS = {"discount_hasmaja", "mercantil_hasmaja"}


def _stamp_signature(c, x, top):
    """Estampa la firma del asesor centrada en x, apoyada sobre la línea de firma."""
    img = _sig_image()
    if img is None:
        return False
    iw, ih = img.getSize()
    w = SIG_W
    h = w * ih / iw
    c.drawImage(img, x - w / 2, H - top - h * 0.32, w, h, mask="auto")
    return True


def _marker(c, x, top, who, two):
    """Etiqueta de firma: roja para el cliente, azul para el asesor."""
    if who == "adv":
        label, rgb, w = "יועץ", (0.16, 0.38, 0.75), 30
    elif who == "c2":
        label, rgb, w = "חתימה 2", (0.80, 0.10, 0.10), 44
    else:
        label, rgb, w = ("חתימה 1" if two else "חתימה"), (0.80, 0.10, 0.10), 44
    h = 10
    y = H - top - 3          # etiqueta apoyada justo sobre la línea
    c.setFillColorRGB(*rgb)
    c.roundRect(x - w / 2, y, w, h, 2, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("HE", 7)
    c.drawCentredString(x, y + 2.5, _vis(label))
    c.setFillColorRGB(0, 0, 0)


def _vis(s: str) -> str:
    return get_display(s)


def _fmt_phone(p: str) -> str:
    """972549965740 / +972-54-996-5740 / 0549965740 -> 054-996-5740 (formato israelí)."""
    d = "".join(ch for ch in (p or "") if ch.isdigit())
    if d.startswith("972"):
        d = "0" + d[3:]
    if len(d) == 10 and d.startswith("05"):
        return f"{d[:3]}-{d[3:6]}-{d[6:]}"
    if len(d) == 9 and d.startswith("0"):
        return f"{d[:2]}-{d[2:5]}-{d[5:]}"
    return p


def _tag_rect(op, size):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    x0 = op[2] - 30
    base = H - op[3] + 1
    return (x0, base - 0.25 * size, x0 + stringWidth("{{S:R1*}}", "Helvetica", size), base + 0.9 * size)


def _tag_size(op, others, big=24, small=10):
    """Tamaño de la etiqueta de firma: Zoho arma el recuadro con el tamaño del texto (más grande = firma más visible)."""
    for size in range(big, small - 1, -1):
        r = _tag_rect(op, size)
        if all(r[2] + 3 < q[0] or q[2] + 3 < r[0] or r[3] + 3 < q[1] or q[3] + 3 < r[1]
               for q in (_tag_rect(o, size) for o in others)):
            return size
    return small


def _zs_tag(c, x, top, text, size=13):
    """Etiqueta de Zoho Sign (texto blanco invisible): Zoho la convierte en campo de firma."""
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica", size)
    c.drawString(x - 30, H - top + 1, text)
    c.setFillColorRGB(0, 0, 0)


def fill(form: str, data: dict, marks: bool = False, adv_sign: bool = True, digital: dict | None = None) -> bytes:
    """Devuelve el PDF del formulario `form` con los datos escritos encima.
    marks=True agrega etiquetas de dónde firmar (cliente en rojo, asesor en azul)."""
    if form not in SPEC:
        raise KeyError(f"formulario desconocido: {form}")
    values = {**ADVISOR, **{k: (v or "").strip() for k, v in data.items()}}
    for k in list(values):
        if k.endswith("_phone"):
            values[k] = _fmt_phone(values[k])
    reader = PdfReader(os.path.join(TEMPLATES, f"{form}.pdf"))
    writer = PdfWriter(clone_from=reader)
    ops_by_page = {}
    for op in SPEC[form]:
        ops_by_page.setdefault(op[1], []).append(op)
    two = bool(values.get("c2_name"))
    if marks:
        for (pg, x, top, who) in SIG.get(form, []):
            if who == "c2" and not two:
                continue
            ops_by_page.setdefault(pg, []).append(("sig", pg, x, top, who))
    for pi, page in enumerate(writer.pages, start=1):
        ops = ops_by_page.get(pi)
        if ops:
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=(float(page.mediabox.width), float(page.mediabox.height)))
            for op in ops:
                kind = op[0]
                if kind == "sig":
                    if op[4] == "adv" and adv_sign and form in STAMP_FORMS and _stamp_signature(c, op[2], op[3]):
                        continue
                    if digital and digital.get(op[4]):
                        # etiqueta corta y obligatoria (Zoho no deja terminar sin firmar), lo más grande posible sin pisar a otra
                        sz = _tag_size(op, [o for o in ops if o[0] == "sig" and o is not op])
                        pad = " " * 10 if sz < 16 else ""   # renglón bajo (ej. Mizrahi): recuadro más ancho para que la firma se vea
                        _zs_tag(c, op[2], op[3], "{{S:R%d*%s}}" % (digital[op[4]], pad), size=sz)
                        continue
                    _marker(c, op[2], op[3], op[4], two)
                    continue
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
        "what": "בקובץ זה {n} טפסים של {b} בנקים ({s} חתימות). הפרטים כבר מולאו – נא לבדוק ולתקן אם צריך.",
        "steps": [
            "להדפיס את כל הקובץ.",
            "לחתום בכל מקום שמסומן באדום \"חתימה\" ({s} מקומות). בתיבה האדומה כתוב מי חותם: חתימה 1 = {n1}, חתימה 2 = {n2}.",
            "את המקומות המסומנים בכחול \"יועץ\" להשאיר ריקים – שם חותם היועץ.",
            "לצלם או לסרוק את כל העמודים ולשלוח כאן בוואטסאפ, יחד עם צילום תעודת זהות + ספח של כל לווה.",
        ],
        "cols": ("#", "בנק", "טופס", "עמודים", "חתימות"),
        "footer": "יהושע שפריצר ששון · יועץ משכנתאות · 055-284-8060 · spritzer-mashkanta.com",
    },
    "es": {
        "title": "Formularios de autorización para el asesor hipotecario",
        "for": "Para: {name}",
        "date": "Fecha: {date}",
        "what": "Este archivo contiene {n} formularios de {b} bancos ({s} firmas). Los datos ya están completados: revísalos y corrige si hace falta.",
        "steps": [
            "Imprimir todo el archivo.",
            "Firmar en cada lugar marcado en rojo \"חתימה\" ({s} lugares). La etiqueta roja dice quién firma: חתימה 1 = {n1}, חתימה 2 = {n2}.",
            "Los lugares marcados en azul \"יועץ\" se dejan vacíos: ahí firma el asesor.",
            "Sacar foto o escanear todas las páginas y mandarlas por este WhatsApp, junto con foto de la תעודת זהות + ספח de cada solicitante.",
        ],
        "cols": ("#", "Banco", "Formulario", "Páginas", "Firmas"),
        "footer": "Yeoshua Spritzer Sasson · Asesor hipotecario · 055-284-8060 · spritzer-mashkanta.com",
    },
    "en": {
        "title": "Mortgage-advisor authorization forms",
        "for": "For: {name}",
        "date": "Date: {date}",
        "what": "This file contains {n} forms from {b} banks ({s} signatures). Your details are pre-filled – please check and correct if needed.",
        "steps": [
            "Print the whole file.",
            "Sign wherever marked in red \"חתימה\" ({s} places). The red label says who signs: חתימה 1 = {n1}, חתימה 2 = {n2}.",
            "Leave the blue \"יועץ\" marks empty – the advisor signs there.",
            "Photograph or scan all pages and send them back here on WhatsApp, together with a photo of each borrower's ID card + ספח.",
        ],
        "cols": ("#", "Bank", "Form", "Pages", "Signatures"),
        "footer": "Yeoshua Spritzer Sasson · Mortgage advisor · 055-284-8060 · spritzer-mashkanta.com",
    },
}


DIGITAL_STEPS = {
    "he": ["לבדוק שהפרטים נכונים.", "ללחוץ על כל שדה \"חתימה\" ולחתום מהנייד ({s} מקומות). כל לווה מקבל את הקישור שלו בוואטסאפ.",
           "אחרי שכולם חותמים, היועץ חותם ומגיש לבנקים. אין צורך להדפיס או לצלם.",
           "לשלוח בוואטסאפ צילום תעודת זהות + ספח של כל לווה, אם עוד לא נשלח."],
    "es": ["Revisar que los datos estén bien.", "Tocar cada campo \"Firma\" y firmar desde el celular ({s} lugares). Cada titular recibe su propio link por WhatsApp.",
           "Cuando firman todos, el asesor firma y presenta a los bancos. No hace falta imprimir ni sacar fotos.",
           "Mandar por WhatsApp foto de la תעודת זהות + ספח de cada titular, si todavía no la mandaron."],
    "en": ["Check that the details are correct.", "Tap each \"Signature\" field and sign on your phone ({s} places). Each borrower gets their own link on WhatsApp.",
           "Once everyone signs, the advisor signs and submits to the banks. No printing or photos needed.",
           "Send a photo of each borrower's ID card + ספח on WhatsApp, if you haven't yet."],
}


def _cover(lang: str, name1: str, name2: str, rows: list, n_forms: int, n_banks: int, n_sigs: int, date: str, digital: bool = False) -> bytes:
    """Carátula A4. rows = [(idx, bank_label, form_label, 'p-q', firmas), ...]"""
    t = dict(COVER_TEXT.get(lang, COVER_TEXT["he"]))
    if digital:
        t["steps"] = DIGITAL_STEPS.get(lang, DIGITAL_STEPS["he"])
    rtl = lang == "he"
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595.0, H))
    W = 595.0
    L, R = 50, W - 50
    name = name1 + ((" + " + name2) if name2 else "")

    def txt(y, s, size, align=None):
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
    txt(172, t["what"].format(n=n_forms, b=n_banks, s=n_sigs), 10)
    y = 200
    steps = list(t["steps"])
    if not name2:
        steps[1] = steps[1].split(". ")[0] + "."   # sin la aclaración de חתימה 1/2
    for i, step in enumerate(steps, 1):
        txt(y, f"{i}. {step.format(s=n_sigs, n1=name1, n2=name2)}", 10); y += 17
    # tabla
    y += 12
    cols = t["cols"]
    if rtl:
        xs = [R, R - 30, R - 150, L + 110, L + 20]
        aligns = ["r", "r", "r", "l", "l"]
    else:
        xs = [L, L + 30, L + 170, R - 70, R]
        aligns = ["l", "l", "l", "r", "r"]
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
    # leyenda
    y += 10
    _marker(c, (R - 22) if rtl else (L + 22), y + 8, "c1", False)
    _marker(c, (R - 80) if rtl else (L + 70), y + 8, "adv", False)
    c.setFillColorRGB(0.3, 0.3, 0.3); c.setFont("HE", 8)
    leg = {"he": "אדום = חתימת הלקוח · כחול = חתימת היועץ (להשאיר ריק)",
           "es": "Rojo = firma el cliente · Azul = firma el asesor (dejar vacío)",
           "en": "Red = client signs · Blue = advisor signs (leave empty)"}[lang]
    if rtl: c.drawRightString(R - 110, H - y - 4, _vis(leg))
    else: c.drawString(L + 100, H - y - 4, _vis(leg))
    c.setFont("HE", 8); c.setFillColorRGB(0.4, 0.4, 0.4)
    c.drawCentredString(W / 2, 40, _vis(t["footer"]))
    c.save()
    return buf.getvalue()


def pack(banks: list, data: dict, lang: str = "he", date: str = "", digital: bool = False) -> bytes:
    """Un solo PDF: carátula + todos los formularios de los bancos indicados, con marcas de firma."""
    banks = [b for b in (banks or []) if b in BANKS] or list(DEFAULT_BANKS)
    lang = lang if lang in COVER_TEXT else "he"
    li = {"he": 0, "es": 1, "en": 2}[lang]
    two = bool((data.get("c2_name") or "").strip())
    writer = PdfWriter()
    rows, parts, page = [], [], 2  # la carátula es la página 1
    idx, total_sigs = 0, 0
    for b in banks:
        for form in BANKS[b]:
            copies = [data]
            if two and form in PER_PERSON:
                d2 = {k: v for k, v in data.items() if not k.startswith("c")}
                d2.update({"c1_name": data.get("c2_name", ""), "c1_id": data.get("c2_id", ""), "c1_phone": data.get("c2_phone", ""),
                           "c1_email": data.get("c2_email", ""), "c1_address": data.get("c2_address", ""), "c2_name": ""})
                copies = [dict(data, c2_name=""), d2]   # ejemplar por persona, sin marca "2"
            for ci, d in enumerate(copies):
                dg = None
                if digital:
                    dg = {"c1": 2 if ci == 1 else 1, "c2": 2, "adv": 3 if two else 2}   # asesor: estampado en Discount/Mercantil, link propio en el resto
                pdf = fill(form, d, marks=True, digital=dg)
                n = len(PdfReader(io.BytesIO(pdf)).pages)
                idx += 1
                kind = "hasmaja" if form.endswith("hasmaja") else "netunei"
                bank_label = BANK_NAMES[b][0 if lang == "he" else 1]
                form_label = FORM_TITLES[kind][li]
                if len(copies) == 2:
                    form_label += " – " + (d.get("c1_name") or "")
                sigs = sum(1 for (_, _, _, who) in SIG.get(form, []) if who == "c1" or (who == "c2" and bool(d.get("c2_name"))))
                total_sigs += sigs
                rows.append((idx, bank_label, form_label, f"{page}-{page + n - 1}" if n > 1 else str(page), sigs))
                parts.append(pdf)
                page += n
    cover = _cover(lang, data.get("c1_name", ""), data.get("c2_name", "") if two else "", rows, idx, len(banks), total_sigs, date, digital)
    for pdf in [cover] + parts:
        writer.append(PdfReader(io.BytesIO(pdf)))
    out = io.BytesIO(); writer.write(out)
    return out.getvalue()


def advisor_guide(banks: list, two: bool = False) -> list:
    """Páginas (dentro del pack) donde firma el asesor: [(pack_page, bank, form, x, top)]"""
    banks = [b for b in (banks or []) if b in BANKS] or list(DEFAULT_BANKS)
    out, page = [], 2
    for b in banks:
        for form in BANKS[b]:
            n = len(PdfReader(os.path.join(TEMPLATES, f"{form}.pdf")).pages)
            copies = 2 if (two and form in PER_PERSON) else 1
            for _ in range(copies):
                for (pg, x, top, who) in SIG.get(form, []):
                    if who == "adv" and form not in STAMP_FORMS:
                        out.append((page + pg - 1, b, form, pg))
                page += n
    return out


def pack_ranges(banks: list, two: bool) -> list:
    """[(bank, primera_página, última_página)] dentro del pack (la carátula es la página 1)."""
    banks = [b for b in (banks or []) if b in BANKS] or list(DEFAULT_BANKS)
    out, page = [], 2
    for b in banks:
        start = page
        for form in BANKS[b]:
            n = len(PdfReader(os.path.join(TEMPLATES, f"{form}.pdf")).pages)
            page += n * (2 if (two and form in PER_PERSON) else 1)
        out.append((b, start, page - 1))
    return out


def split_signed(pdf: bytes, banks: list, two: bool) -> list:
    """Separa el pack firmado en un PDF por banco: [(nombre, bytes)]. Si Zoho agregó un certificado al final, se ignora."""
    rd = PdfReader(io.BytesIO(pdf))
    out = []
    for b, a, z in pack_ranges(banks, two):
        w = PdfWriter()
        for i in range(a - 1, min(z, len(rd.pages))):
            w.add_page(rd.pages[i])
        buf = io.BytesIO(); w.write(buf)
        out.append((f"firma_{b}.pdf", buf.getvalue()))
    return out
