"""Ficha de presentación por banco (en hebreo): resumen de la solicitud para subir al portal del banco
y para copiar los datos en sus campos. Sale del estado del bot + el mix decidido en la llamada."""
from __future__ import annotations
import io, time
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from bidi.algorithm import get_display
import calc
import fill
import engine
from report import F, FB, NAVY, LIGHT, GREY

BANK_HE = {"leumi": "בנק לאומי", "discount": "בנק דיסקונט", "mercantil": "בנק מרכנתיל", "benleumi": "הבנק הבינלאומי",
           "hapoalim": "בנק הפועלים", "mizrahi": "בנק מזרחי-טפחות", "yerushalaim": "בנק ירושלים", "yahav": "בנק יהב"}
OP_HE = {"buy_resale": "רכישת דירה – יד שנייה", "buy_developer": "רכישת דירה מקבלן", "dira_behanacha": "דירה בהנחה",
         "self_build": "בנייה עצמית", "refi": "מיחזור משכנתא", "any_purpose": "הלוואה לכל מטרה בשעבוד דירה",
         "reverse": "משכנתא הפוכה", "bridge": "הלוואת גישור"}
TRACK_HE = {"klatz": "קבועה לא צמודה (קל\"צ)", "katz": "קבועה צמודה (ק\"צ)", "prime": "פריים", "var5": "משתנה כל 5 שנים לא צמודה"}
INC_HE = {"salaried": "שכיר/ה", "self": "עצמאי/ת", "both": "שכיר/ה ועצמאי/ת", "pension": "פנסיונר/ית", "foreign": "הכנסה מחו\"ל", "none": "ללא הכנסה"}
STATUS_HE = {"resident": "תושב/ת ישראל", "oleh": "עולה חדש/ה", "temp": "תושב/ת ארעי/ת", "nonres": "תושב/ת חוץ"}
CIVIL_HE = {"single": "רווק/ה", "married": "נשוי/אה", "partner": "ידוע/ה בציבור", "divorced": "גרוש/ה", "widowed": "אלמן/ה"}
CONTRACT_HE = {"permanent": "קבוע", "temp": "זמני", "project": "לפי פרויקט"}
STAGE_HE = {"searching": "בחיפוש נכס", "found": "נמצא נכס", "negotiating": "במשא ומתן", "signed": "נחתם חוזה", "paid": "שולם חלק מהתמורה"}

R = ParagraphStyle("r", fontName=F, fontSize=9.5, leading=13, alignment=TA_RIGHT)
RB = ParagraphStyle("rb", fontName=FB, fontSize=9.5, leading=13, alignment=TA_RIGHT)
H1 = ParagraphStyle("h1", fontName=FB, fontSize=16, leading=20, alignment=TA_RIGHT, textColor=NAVY)
H2 = ParagraphStyle("h2", fontName=FB, fontSize=11.5, leading=15, alignment=TA_RIGHT, textColor=NAVY, spaceBefore=8, spaceAfter=3)
SM = ParagraphStyle("sm", fontName=F, fontSize=8, leading=10, alignment=TA_RIGHT, textColor=GREY)


def p(s, st=R):
    s = "" if s is None else str(s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(get_display(s), st)


def ils(v):
    try:
        return f"{int(round(float(v))):,} ₪"
    except (TypeError, ValueError):
        return "—"


def grid(rows, widths, head=False):
    """Tabla RTL: la primera columna lógica queda a la derecha."""
    data = [[p(c, RB if (head and i == 0) else R) for c in reversed(r)] for i, r in enumerate(rows)]
    tb = Table(data, colWidths=list(reversed(widths)), hAlign="RIGHT")
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9DEE5")),
          ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    if head:
        st.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    tb.setStyle(TableStyle(st))
    return tb


def parse_code(code):
    """c-[tel-]valor-monto-capital-gastos×10-plazo-ingreso-otras-cómoda-máxima-%fin-fija-indexada-prime-variable-s|e"""
    if not code or not code.startswith("c-"):
        return None
    parts = code.split("-")
    if parts[-1] in ("es", "he", "en"):
        parts = parts[:-1]
    amort = parts[-1]
    nums = [int(x) for x in parts[1:-1] if x.isdigit()]
    if len(nums) == 15:
        nums = nums[1:]
    if len(nums) != 14:
        return None
    k = ["value", "loan", "equity", "costs", "years", "income", "other", "comf", "pmax", "ltvmax", "klatz", "katz", "prime", "var5"]
    d = dict(zip(k, nums))
    d["amort"] = "equal" if amort == "e" else "spitzer"
    tot = d["klatz"] + d["katz"] + d["prime"] + d["var5"] or 1
    d["mix"] = {t: d[t] / tot for t in ("klatz", "katz", "prime", "var5") if d[t]}
    return d



import re as _re

def _latin(t):
    return bool(_re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]", str(t or "")))


_SRC_HE = [(r"ahorr|saving|חסכ", "חסכונות"), (r"venta|vend|sale|sell|מכיר", "מכירת נכס"),
           (r"regal|gift|padres|parents|familia|family|מתנ", "מתנה מהמשפחה"), (r"herenc|inherit|ירוש", "ירושה"),
           (r"gemel|hishtal|השתלמ|גמל", "קופת גמל / קרן השתלמות"), (r"inver|invest|acci|stock|השקע", "השקעות")]


def _src_he(t):
    """Fuente del capital propio (texto libre del cliente) en hebreo; si no se reconoce y no es hebreo, se omite."""
    t = str(t or "").strip()
    if not t:
        return ""
    hits = [he for pat, he in _SRC_HE if _re.search(pat, t, _re.I)]
    if hits:
        return ", ".join(dict.fromkeys(hits))
    return "" if _latin(t) else t


def _when_he(t):
    t = str(t or "").strip()
    m = _re.search(r"(\d+)\s*(mes|month|semana|week|d[ií]a|day|a[ñn]o|year)", t, _re.I)
    if m:
        n, u = m.group(1), m.group(2).lower()
        unit = "חודשים" if u.startswith(("mes", "month")) else "שבועות" if u.startswith(("sem", "week")) else \
               "ימים" if u.startswith(("d", "day")) else "שנים"
        return f"תוך {n} {unit}"
    return "" if _latin(t) else t


def build(state: dict, bank: str, code: str = "") -> bytes:
    a = state.get("a") or {}
    A = lambda k: engine.A(a, k)
    s = engine.ctx(state)
    prof = state.get("profile") or {}
    k = (state.get("k") or {}).get("b") or []
    dec = parse_code(code)
    loan = (dec or {}).get("loan") or prof.get("loan")
    years = (dec or {}).get("years") or prof.get("years")
    mix = (dec or {}).get("mix") or prof.get("mix") or {}
    amort = (dec or {}).get("amort") or ("equal" if A("amort") == "equal" else "spitzer")
    op = A("op")
    price = engine.num(A("price")) or engine.num(A("value"))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"בקשה למשכנתא – {BANK_HE.get(bank, bank)}", author="Spritzer Mashkanta")
    W = A4[0] - 32 * mm
    el = [p(f"סיכום בקשה למשכנתא – {BANK_HE.get(bank, bank)}", H1),
          p(f"הוגש באמצעות יועץ משכנתאות חיצוני: יהושע שפריצר ששון · 055-284-8060 · yeoshua@spritzer-mashkanta.com · {time.strftime('%d/%m/%Y')}", SM),
          Spacer(1, 6)]

    # לווים
    el.append(p("הלווים", H2))
    rows = [["", *[f"לווה {i}" for i in range(1, s["n"] + 1)]]]
    def row(lbl, f):
        rows.append([lbl, *[f(i) for i in range(1, s["n"] + 1)]])
    kb = lambda i, key: (k[i - 1].get(key) if len(k) >= i else "") or ""
    row("שם מלא", lambda i: kb(i, "name") or (a.get(f"tname@{i}") or (A("name") if i == 1 else "")))
    row("מספר ת\"ז", lambda i: kb(i, "tz") or "—")
    row("טלפון / דוא\"ל", lambda i: " · ".join(x for x in (fill._fmt_phone(kb(i, "phone")), kb(i, "email")) if x) or "—")
    row("כתובת", lambda i: kb(i, "address") or "—")
    row("גיל", lambda i: a.get(f"age@{i}", "—"))
    row("מצב משפחתי", lambda i: CIVIL_HE.get(a.get(f"civil@{i}"), "—"))
    row("מעמד", lambda i: STATUS_HE.get(a.get(f"status@{i}"), "—"))
    row("סוג הכנסה", lambda i: INC_HE.get(a.get(f"inc_type@{i}"), "—"))
    row("סוג העסקה", lambda i: CONTRACT_HE.get(a.get(f"contract_t@{i}"), "—"))
    row("ותק (שנים)", lambda i: a.get(f"seniority@{i}", "—"))
    row("הכנסה נטו חודשית", lambda i: ils(a.get(f"net@{i}")))
    row("מטבע ההכנסה", lambda i: "שקלים" if a.get(f"currency@{i}") in (None, "ils") else "מט\"ח")
    n = s["n"]
    el.append(grid(rows, [45 * mm] + [(W - 45 * mm) / n] * n, head=True))
    el.append(Spacer(1, 3))
    el.append(grid([["תלויים", A("dependents") or "—"], ["הכנסות נוספות", A("other_income") if A("other_income") not in (None, "no", "no_se") else "אין"]],
                   [45 * mm, W - 45 * mm]))

    # העסקה
    el.append(p("העסקה וההלוואה המבוקשת", H2))
    tr = [["סוג העסקה", OP_HE.get(op, op or "—")]]
    if A("stage"):
        tr.append(["שלב", STAGE_HE.get(A("stage"), A("stage"))])
    if engine.num(A("price")):
        tr.append(["מחיר הנכס", ils(A("price"))])
    if engine.num(A("value")):
        tr.append(["שווי הנכס (הערכת הלקוח)", ils(A("value"))])
    if engine.num(A("appraisal")):
        tr.append(["שמאות", ils(A("appraisal"))])
    if engine.num(A("liens")):
        tr.append(["יתרת משכנתא קיימת", ils(A("liens"))])
    if engine.num(A("equity")):
        src = _src_he(A("equity_src"))
        tr.append(["הון עצמי", ils(A("equity")) + (f" (מקור: {src})" if src else "")])
    tr.append(["סכום ההלוואה המבוקש", ils(loan)])
    if price and loan:
        tr.append(["שיעור מימון", f"{loan / price:.1%}"])
    tr.append(["תקופה", f"{years} שנים"])
    tr.append(["לוח סילוקין", "שפיצר" if amort == "spitzer" else "קרן שווה"])
    if A("project"):
        tr.append(["פרויקט", A("project")])
    if A("schedule"):
        tr.append(["לוח תשלומים לקבלן", A("schedule")])
    if A("when_money") and A("when_money") != "no_se" and _when_he(A("when_money")):
        tr.append(["מועד נדרש לכסף", _when_he(A("when_money"))])
    el.append(grid(tr, [55 * mm, W - 55 * mm]))

    # התמהיל המבוקש
    if mix and loan:
        el.append(p("התמהיל המבוקש", H2))
        rt = calc.rates(calc.params_for_ltv(loan / price if price else 0.6))
        mr = [["מסלול", "שיעור", "סכום", "תקופה"]]
        for t in ("klatz", "katz", "prime", "var5"):
            if mix.get(t):
                mr.append([TRACK_HE[t], f"{round(mix[t] * 100)}%", ils(loan * mix[t]), f"{years} שנים"])
        mr.append(["סה\"כ", "100%", ils(loan), ""])
        el.append(grid(mr, [70 * mm, 25 * mm, 40 * mm, W - 135 * mm], head=True))
        el.append(p("נבקש הצעה לתמהיל זה וכן את הצעות שלושת הסלים האחידים.", SM))

    # התחייבויות
    el.append(p("התחייבויות", H2))
    hist = ("כן – ראו הסבר" if not _latin(A("history_det")) else "כן – פרטים יימסרו על ידי היועץ") if A("history") == "yes" else "לא"
    el.append(grid([["החזרי הלוואות אחרות (חודשי)", ils(A("loans") or 0)], ["תשלומים קבועים נוספים", ils(A("fixed") or 0)],
                    ["ערבות להלוואת צד ג'", "כן" if A("guarantor") == "yes" else "לא"],
                    ["אירועים חריגים ב-3 השנים האחרונות", hist]], [70 * mm, W - 70 * mm]))
    if A("history") == "yes" and A("history_det") and not _latin(A("history_det")):
        el.append(p("הסבר: " + str(A("history_det")), R))

    # מסמכים
    el.append(p("מסמכים מצורפים", H2))
    docs = ["כתב הרשאה ליועץ משכנתאות חיצוני חתום", "הסכמה למסירת נתוני אשראי חתומה", "צילומי ת\"ז + ספח של כל הלווים",
            "3 תלושי שכר אחרונים / שומות מס (עצמאים)", "דפי עו\"ש של 3 החודשים האחרונים"]
    if op in ("buy_resale", "buy_developer", "dira_behanacha", "bridge"):
        docs.append("חוזה רכישה / טיוטת חוזה (אם קיים)")
    if op in ("refi",):
        docs.append("דוח יתרות לסילוק מהבנק הנוכחי")
    if A("zakaut") == "yes":
        docs.append("תעודת זכאות")
    el.append(p(" · ".join(docs), R))
    el.append(Spacer(1, 8))
    el.append(p("נשמח לקבל אישור עקרוני והצעה. לכל שאלה או מסמך נוסף ניתן לפנות אליי ישירות.", R))
    doc.build(el)
    return buf.getvalue()
