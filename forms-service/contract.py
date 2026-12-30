"""Contrato de servicios (hebreo) completado con los datos del cliente, listo para Zoho Sign.

El texto vive en BODY: si el abogado cambia algo, se edita acá. Las etiquetas {{Signature:RecipientN}} y
{{Signdate:RecipientN}} van en blanco (invisibles) y Zoho Sign las convierte en campos de firma.
"""
from __future__ import annotations
import io, os, time
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from bidi.algorithm import get_display
import report  # registra las fuentes

F, FB = report.F, report.FB
HERE = os.path.dirname(os.path.abspath(__file__))
SIG = os.path.join(HERE, "firma_adv.png")

ADVISOR = {"name": "יהושע שפריצר ששון", "tz": "332473958", "phone": "055-2848060",
           "email": "yeoshua@spritzer-mashkanta.com"}

PROMO = True                       # primeros 10 clientes; poner False al llegar al décimo contrato firmado
PRICES = {"buy": 4990, "other": 3490, "promo": 2999, "complex": 2000, "meeting": 1000}

OP_HE = {"buy_resale": "משכנתא לרכישת דירה (יד שנייה)", "buy_developer": "משכנתא לרכישת דירה מקבלן",
         "dira_behanacha": "משכנתא לדירה בהנחה / מחיר מטרה", "self_build": "משכנתא לבנייה עצמית",
         "refi": "מחזור משכנתא", "any_purpose": "הלוואה לכל מטרה", "reverse": "משכנתא הפוכה", "bridge": "הלוואת גישור"}

# (tipo, texto). Tipos: h1, h2, p, li (ítem numerado), sp (espacio)
BODY = [
    ("h1", "הסכם למתן שירותי ייעוץ משכנתאות"),
    ("h2", "1. הצדדים"),
    ("p", "ההסכם נחתם ביום {date} בין:"),
    ("p", "היועץ: {adv_name}, ת\"ז {adv_tz}, עוסק פטור, הפועל בשם המסחרי Spritzer Mashkanta (שפריצר משכנתאות), לוד. "
          "טלפון/וואטסאפ: {adv_phone}. דוא\"ל: {adv_email} (להלן: \"היועץ\")."),
    ("p", "הלקוח/ות (להלן יחד ולחוד: \"הלקוח\"):"),
    ("borrowers", ""),
    ("p", "העסקה: {op}."),
    ("h2", "2. השירות"),
    ("p", "היועץ ילווה את הלקוח בהשגת הלוואה לדיור בתנאים המיטביים שניתן להשיג עבורו, כמפורט להלן."),
    ("p", "השירות כולל:"),
    ("li", "ניתוח הפרופיל הפיננסי של הלקוח על בסיס השאלון והמסמכים שמסר, וחישוב סכום ההלוואה המקסימלי."),
    ("li", "בניית תמהיל מסלולים מומלץ, לרבות בדיקתו מול תרחישי ריבית ואינפלציה, והסבר ההמלצה בשיחה עם הלקוח (\"שיחת הסגירה\")."),
    ("li", "הכנת תיק ההלוואה ומילוי מראש של טפסי הבנקים לחתימת הלקוח."),
    ("li", "הגשת התיק לבנקים שהלקוח הסמיך, השוואת ההצעות וניהול משא ומתן על הריביות והתנאים."),
    ("li", "בדיקת האישור העקרוני ומסמכי ההלוואה לפני החתימה, וזמינות טלפונית ביום החתימה."),
    ("p", "השירות אינו כולל: ייעוץ משפטי, שמאות, המלצה על פוליסה או רכישת ביטוחי חיים ומבנה (היועץ מוסר טווח מחירי שוק לביטוחים להשוואה בלבד), ייצוג מול הקבלן או המוכר, הגעה פיזית לבנק או לחתימה, "
          "ופגישה פרונטלית (זמינה בתשלום נוסף לפי סעיף 3)."),
    ("p", "השירות ניתן מרחוק, בוואטסאפ, בטלפון ובדוא\"ל, בעברית, ספרדית או אנגלית."),
    ("h2", "3. שכר טרחה ותשלום"),
    ("p", "שכר הטרחה סופי וקבוע מראש. היועץ עוסק פטור ולכן לא יתווסף מע\"מ."),
    ("p", "מחירון: משכנתא לרכישת דירה – 4,990 ₪; מחזור משכנתא / הלוואה לכל מטרה / גישור – 3,490 ₪; "
          "מבצע השקה ל-10 הלקוחות הראשונים – 2,999 ₪; תוספת לתיק מורכב – 2,000 ₪; תוספת לפגישה פרונטלית – 1,000 ₪."),
    ("pb", "שכר הטרחה המוסכם בהסכם זה: {fee} ₪ ({fee_detail})."),
    ("p", "מועדי התשלום:"),
    ("li", "50% ({half} ₪) במעמד חתימת ההסכם. התשלום הוא תנאי לקביעת שיחת הסגירה ולהגשה לבנקים."),
    ("li", "50% ({half2} ₪) במעמד חתימת הלקוח על הסכם ההלוואה מול הבנק, ולא יאוחר מ-7 ימים ממנה."),
    ("p", "התשלום בהעברה בנקאית לחשבון היועץ או באפליקציית Bit בלבד. היועץ ימסור קבלה על כל תשלום."),
    ("p", "עצמאות היועץ: היועץ אינו מקבל עמלה, תגמול או טובת הנאה מבנק או מגוף מלווה כלשהו. שכר הטרחה לפי הסכם זה הוא התמורה היחידה שלו."),
    ("h2", "4. אין אישור, ערבות חיסכון וביטול"),
    ("p", "אין אישור: אם אף בנק לא יאשר את ההלוואה בתוך 90 יום מהמועד שבו הלקוח מסר את כל המסמכים הנדרשים, הלקוח פטור מהתשלום "
          "השני (50%). התשלום הראשון לא יוחזר, שכן הוא משקף את העבודה שבוצעה."),
    ("p", "ערבות חיסכון (מחזור משכנתא): לפני חתימת הסכם זה מסר היועץ ללקוח אומדן של החיסכון הכולל הצפוי מהמחזור. היועץ יגבה שכר "
          "טרחה רק אם האומדן עולה על פי 10 משכר הטרחה. אם לפי ההצעות הסופיות של הבנקים החיסכון הכולל לא יעלה על פי 10 משכר "
          "הטרחה והלקוח יחליט שלא למחזר, הלקוח פטור מהתשלום השני והיועץ יחזיר לו את התשלום הראשון במלואו תוך 14 יום. "
          "אם הלקוח יבחר למחזר בכל זאת, ישלם את מלוא שכר הטרחה."),
    ("p", "הגדרת החיסכון הכולל: ההפרש בין סך התשלומים שנותרו בהלוואה הקיימת לבין סך התשלומים בהלוואה החדשה, לאותה תקופה ולאותה יתרה, "
          "כשהצמדה למדד מחושבת לפי תחזית האינפלציה של בנק ישראל ביום קבלת ההצעות הסופיות, בניכוי עמלות הפירעון המוקדם ועלויות "
          "פתיחת התיק והרישום. החיסכון נמדד פעם אחת בלבד, לפי ההצעה הסופית הטובה ביותר שהתקבלה, ואינו תלוי בשינויים עתידיים "
          "בריבית או במדד. הערבות אינה חלה אם הלקוח מסר מידע לא מלא או לא נכון, או אם ההצעות התקבלו בתנאים שונים מאלה שעליהם התבסס האומדן "
          "(סכום, תקופה או ביטחונות) לבקשת הלקוח."),
    ("p", "ביטול על ידי הלקוח:"),
    ("li", "לפני שיחת הסגירה – התשלום הראשון יוחזר במלואו."),
    ("li", "אחרי שיחת הסגירה – התשלום הראשון לא יוחזר."),
    ("li", "אם הלקוח יחתום על הלוואה בתוך 6 חודשים מביטול ההסכם, בבנק שהיועץ הגיש אליו את התיק או על בסיס הצעה שהיועץ השיג, "
           "ישלם את מלוא שכר הטרחה."),
    ("p", "הפסקה עקב הלקוח: אם ההלוואה לא תצא לפועל בשל מסירת מידע לא נכון או חלקי, או משום שהלקוח בחר שלא להמשיך אף שקיבל "
          "אישור, לא יחול הפטור מהתשלום השני והוא ישולם בתוך 14 יום מקבלת האישור."),
    ("h2", "5. הרשאה, פרטיות ואחריות"),
    ("p", "הרשאה לפנות לבנקים: הלקוח מסמיך את היועץ לפנות בשמו לבנקים ולגופים מלווים, להעביר להם את תיק ההלוואה, לקבל מהם הצעות "
          "ואישורים ולנהל מולם משא ומתן. הלקוח יחתום על טפסי ההרשאה של כל בנק, לרבות הסכמה למסירת נתוני אשראי כנדרש בחוק נתוני "
          "אשראי. היועץ לא יחתום בשם הלקוח על שום התחייבות."),
    ("p", "התחייבויות הלקוח:"),
    ("li", "למסור מידע מלא, נכון ועדכני, ולעדכן מיד על כל שינוי בהכנסות, בהתחייבויות או בעסקה."),
    ("li", "למסור את המסמכים שהיועץ יבקש בזמן סביר."),
    ("li", "ליידע את היועץ על כל פנייה שלו ישירות לבנק או ליועץ אחר בעניין ההלוואה במשך תקופת ההסכם."),
    ("p", "פרטיות: המידע והמסמכים של הלקוח ישמשו רק למתן השירות ויועברו רק לבנקים שהלקוח אישר. הם נשמרים במערכות מאובטחות בענן, "
          "בהתאם לחוק הגנת הפרטיות, התשמ\"א-1981, ויימחקו לבקשת הלקוח, למעט מה שהיועץ חייב לשמור לפי דין."),
    ("p", "אחריות: ההמלצות מבוססות על המידע שמסר הלקוח ועל ריביות ותנאי שוק במועד מתן הייעוץ. ההחלטה אם ובאילו תנאים ללוות היא "
          "של הלקוח בלבד, והאישור והתנאים הסופיים נקבעים על ידי הבנק. היועץ אינו מתחייב לקבלת אישור או לריבית מסוימת, ואינו "
          "אחראי לשינויים בריבית, במדד או במדיניות הבנקים. אחריותו של היועץ מוגבלת לסכום שכר הטרחה ששולם לו בפועל, למעט במקרה "
          "של רשלנות חמורה או זדון."),
    ("h2", "6. כללי"),
    ("li", "תקופת ההסכם: עד חתימת הלקוח על הסכם ההלוואה, או 12 חודשים מיום חתימתו – המוקדם מביניהם."),
    ("li", "הודעות בוואטסאפ או בדוא\"ל לפרטים שבסעיף 1 ייחשבו כהודעה בכתב. הסכם זה ייחתם בחתימה אלקטרונית, באמצעות קישור לחתימה "
           "דיגיטלית שהיועץ ישלח ללקוח בוואטסאפ או בדוא\"ל. חתימה כזו מחייבת את הצדדים כחתימה בכתב יד, בהתאם לחוק חתימה "
           "אלקטרונית, התשס\"א-2001, והעתק חתום יישלח לשני הצדדים."),
    ("li", "הסכם זה ממצה את ההסכמות בין הצדדים. שינוי בו יהיה בכתב בלבד, כולל בוואטסאפ."),
    ("li", "על הסכם זה חל הדין הישראלי. סמכות שיפוט ייחודית נתונה לבתי המשפט המוסמכים במחוז מרכז."),
    ("p", "ולראיה באו הצדדים על החתום:"),
    ("signatures", ""),
]


def fee_for(a, profile=None):
    """Honorarios según la operación, la promo y si el caso es complejo."""
    need = a.get("need") or ""
    op = a.get("op") or need
    is_buy = need == "buy" or str(op).startswith(("buy", "dira", "self"))
    base = PRICES["promo"] if PROMO else (PRICES["buy"] if is_buy else PRICES["other"])
    detail = ["מבצע השקה" if PROMO else ("משכנתא לרכישה" if is_buy else "מחזור / לכל מטרה")]
    vals = [str(v) for k, v in a.items() if k.startswith(("inc_type", "currency"))]
    complex_ = (any(v in ("self", "both", "foreign", "other") for v in vals) or a.get("history") == "yes"
                or a.get("rejected") == "yes" or op == "reverse" or need == "reverse")
    fee = base + (PRICES["complex"] if complex_ else 0)
    if complex_:
        detail.append("כולל תוספת תיק מורכב 2,000 ₪")
    return fee, ", ".join(detail), OP_HE.get(op, OP_HE.get(need, "משכנתא"))


# ------------------------------------------------------------------ maquetado RTL
W, H = A4
MX = 20 * mm
TOP = H - 20 * mm
BOT = 22 * mm


def _wrap(text, font, size, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if stringWidth(test, font, size) <= width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class Doc:
    def __init__(self):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4)
        self.c.setTitle("Spritzer Mashkanta - הסכם ייעוץ")
        self.y = TOP
        self.page = 1

    def need(self, h):
        if self.y - h < BOT:
            self.footer()
            self.c.showPage()
            self.page += 1
            self.y = TOP

    def footer(self):
        self.c.setFont(F, 8)
        self.c.setFillGray(0.45)
        self.c.drawCentredString(W / 2, 12 * mm, f"Spritzer Mashkanta · {self.page}")
        self.c.setFillGray(0)

    def text(self, s, font=F, size=10, lead=14.5, indent=0, prefix=""):
        width = W - 2 * MX - indent
        lines = _wrap(s, font, size, width - (stringWidth(prefix, font, size) + 4 if prefix else 0))
        self.need(lead * len(lines) + 4)
        for k, ln in enumerate(lines):
            self.c.setFont(font, size)
            x = W - MX - indent
            if prefix and k == 0:
                self.c.drawRightString(x, self.y, prefix)
            off = (stringWidth(prefix, font, size) + 4) if prefix else 0
            self.c.drawRightString(x - off, self.y, get_display(ln))
            self.y -= lead
        self.y -= 3

    def tag(self, x, y, s, size=9):
        """Etiqueta de Zoho Sign: texto blanco, invisible al imprimir."""
        self.c.setFillColorRGB(1, 1, 1)
        self.c.setFont("Helvetica", size)
        self.c.drawString(x, y, s)
        self.c.setFillColorRGB(0, 0, 0)

    def save(self):
        self.footer()
        self.c.save()
        return self.buf.getvalue()


def build(data: dict) -> bytes:
    """data: borrowers [{name, tz, phone, email, address}], op, fee, fee_detail, date (dd/mm/aaaa)."""
    b = data["borrowers"]
    fee = int(data["fee"])
    half = fee // 2
    vals = {"date": data.get("date") or time.strftime("%d/%m/%Y"), "adv_name": ADVISOR["name"], "adv_tz": ADVISOR["tz"],
            "adv_phone": ADVISOR["phone"], "adv_email": ADVISOR["email"], "op": data["op"],
            "fee": f"{fee:,}", "fee_detail": data["fee_detail"], "half": f"{half:,}", "half2": f"{fee - half:,}"}
    d = Doc()
    for kind, s in BODY:
        s = s.format(**vals) if s else s
        if kind == "h1":
            d.text(s, FB, 16, 20)
            d.c.setFont(F, 9)
            d.c.setFillGray(0.4)
            d.c.drawRightString(W - MX, d.y + 4, "Spritzer Mashkanta · spritzer-mashkanta.com")
            d.c.setFillGray(0)
            d.y -= 10
            n = 0
        elif kind == "h2":
            d.y -= 4
            d.text(s, FB, 12, 16)
            n = 0
        elif kind == "p":
            d.text(s)
        elif kind == "pb":
            d.text(s, FB)
        elif kind == "li":
            n += 1
            d.text(s, indent=4 * mm, prefix=f".{n}")
        elif kind == "borrowers":
            for i, br in enumerate(b, 1):
                d.text(f"לווה {i}: {br['name']}, ת\"ז {br['tz']}, כתובת: {br.get('address') or '—'}, "
                       f"טלפון: {br.get('phone') or '—'}, דוא\"ל: {br.get('email') or '—'}", indent=4 * mm)
        elif kind == "signatures":
            boxes = [("היועץ", ADVISOR["name"], None)] + [(f"לווה {i}", br["name"], i) for i, br in enumerate(b, 1)]
            for label, name, rec in boxes:
                d.need(32 * mm)
                y = d.y
                d.c.setFont(FB, 10)
                d.c.drawRightString(W - MX, y, get_display(f"{label}: {name}"))
                d.c.setFont(F, 9)
                d.c.drawRightString(W - MX, y - 16 * mm, get_display("חתימה"))
                d.c.drawRightString(W - MX - 85 * mm, y - 16 * mm, get_display("תאריך"))
                d.c.line(W - MX - 75 * mm, y - 17 * mm, W - MX - 12 * mm, y - 17 * mm)
                d.c.line(W - MX - 150 * mm, y - 17 * mm, W - MX - 97 * mm, y - 17 * mm)
                if rec is None:
                    if os.path.exists(SIG):
                        d.c.drawImage(SIG, W - MX - 60 * mm, y - 16.5 * mm, width=36 * mm, height=13.5 * mm, mask="auto")
                    d.c.drawString(W - MX - 145 * mm, y - 15 * mm, vals["date"])
                else:
                    d.tag(W - MX - 74 * mm, y - 16.5 * mm, f"{{{{S:R{rec}*}}}}", size=32)   # recuadro grande, como la firma del asesor
                    d.tag(W - MX - 150 * mm, y - 15.5 * mm, f"{{{{Signdate:Recipient{rec}}}}}", size=12)
                d.y = y - 26 * mm
    return d.save()


if __name__ == "__main__":
    pdf = build({"borrowers": [{"name": "ישראל ישראלי", "tz": "123456782", "phone": "050-0000000",
                                "email": "a@b.com", "address": "הרצל 1, תל אביב"},
                               {"name": "שרה ישראלי", "tz": "987654321", "phone": "", "email": "s@b.com", "address": ""}],
                 "op": OP_HE["buy_resale"], "fee": 2999, "fee_detail": "מבצע השקה"})
    open("/tmp/contrato_prueba.pdf", "wb").write(pdf)
    print(len(pdf))
