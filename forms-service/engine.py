"""
Motor del cuestionario de WhatsApp – Spritzer Mashkanta.

step(state, msg) -> (state, out)
  state: dict serializable (lo guarda Make en el data store Sessions)
  msg:   {"text": str|None, "reply_id": str|None, "media": [{"id","mime","name"}]|None}
  out:   {"messages": [cuerpo WhatsApp Cloud API sin "to"], "events": [...], "done": bool}

Regla central: se pregunta siempre el primer nodo pendiente cuya condición se cumple.
Así las respuestas múltiples, las correcciones y los retomes funcionan solos.
"""
from __future__ import annotations
import json, os, re, time
import calc

HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(os.path.join(HERE, "bot_texts.json"), encoding="utf8"))
LANGS = ("es", "he", "en")

# ------------------------------------------------------------------ textos propios del motor
X = {
    "lang_q": {"es": "Elige tu idioma · בחר/י שפה · Choose your language", "he": "", "en": ""},
    "privacy_more": {
        "es": "Tus datos se guardan en sistemas seguros, solo los usa Yeoshua para tu hipoteca y solo se envían a un banco con tu firma. No se venden ni se comparten. Puedes pedir verlos o borrarlos escribiendo 'borrar mis datos'.",
        "he": "הפרטים נשמרים במערכות מאובטחות, משמשים את יהושע רק לצורך המשכנתא שלך ונשלחים לבנק רק בחתימתך. הם לא נמכרים ולא מועברים לאף אחד. אפשר לבקש לראות או למחוק אותם בכתיבת 'מחק את הנתונים שלי'.",
        "en": "Your data is kept in secure systems, used by Yeoshua only for your mortgage, and sent to a bank only with your signature. It's never sold or shared. You can ask to see or delete it by typing 'delete my data'."},
    "need_consent": {"es": "Sin tu aceptación no podemos seguir. Cuando quieras, toca 'Acepto'.",
                     "he": "בלי אישורך לא נוכל להמשיך. מתי שתרצה/י, לחץ/י 'מאשר/ת'.",
                     "en": "We can't continue without your consent. Whenever you're ready, tap 'I agree'."},
    "buy_or_own": {"es": "Te ayudamos a definirlo: ¿estás comprando algo o ya eres dueño de la propiedad?",
                   "he": "נעזור לך להגדיר: את/ה קונה נכס או שכבר יש לך נכס?",
                   "en": "Let's figure it out: are you buying something or do you already own the property?"},
    "n_titulares": {"es": "¿Cuántas personas van a figurar como titulares del préstamo (incluido tú)?",
                    "he": "כמה אנשים יהיו לווים בהלוואה (כולל אותך)?",
                    "en": "How many people will be borrowers on the loan (including you)?"},
    "titular": {"es": "Titular {i}", "he": "לווה {i}", "en": "Borrower {i}"},
    "titular_name": {"es": "¿Cómo se llama el titular {i}?", "he": "מה שם הלווה {i}?", "en": "What's borrower {i}'s name?"},
    "appraisal_amt": {"es": "¿Por cuánto es la tasación?", "he": "מה סכום השמאות?", "en": "What's the appraisal amount?"},
    "has_mortgage": {"es": "¿La propiedad tiene hoy una hipoteca?", "he": "האם יש היום משכנתא על הנכס?",
                     "en": "Does the property have a mortgage today?"},
    "mortgage_bal": {"es": "¿Cuál es el saldo aproximado de esa hipoteca hoy?", "he": "מה היתרה המשוערת של המשכנתא היום?",
                     "en": "What's the approximate balance of that mortgage today?"},
    "ap_amount": {"es": "¿Qué monto necesitas?", "he": "איזה סכום את/ה צריך/ה?", "en": "How much do you need?"},
    "ap_purpose": {"es": "¿Para qué?", "he": "לאיזו מטרה?", "en": "What for?"},
    "ap_purpose_opts": {"es": ["Reforma", "Pagar otras deudas", "Ayudar a un familiar", "Negocio", "Otro"],
                        "he": ["שיפוץ", "סגירת חובות", "עזרה לבן משפחה", "עסק", "אחר"],
                        "en": ["Renovation", "Pay off other debts", "Help a relative", "Business", "Other"]},
    "years_q": {"es": "¿En cuántos años te gustaría pagarlo?", "he": "בכמה שנים תרצה/י להחזיר?",
                "en": "Over how many years would you like to repay it?"},
    "money_amt": {"es": "¿Cuánto dinero esperas recibir?", "he": "כמה כסף את/ה מצפה לקבל?",
                  "en": "How much money do you expect to receive?"},
    "money_cert": {"es": "¿Con qué certeza?", "he": "באיזו ודאות?", "en": "How certain is it?"},
    "money_cert_opts": {"es": ["Segura", "Probable", "Posible"], "he": ["בטוח", "סביר", "אפשרי"],
                        "en": ["Certain", "Likely", "Possible"]},
    "money_when": {"es": "¿Cuándo?", "he": "מתי?", "en": "When?"},
    "money_when_opts": {"es": ["En menos de 5 años", "En 5-10 años", "En más de 10 años"],
                        "he": ["תוך פחות מ-5 שנים", "בעוד 5-10 שנים", "בעוד יותר מ-10 שנים"],
                        "en": ["Within 5 years", "In 5-10 years", "In more than 10 years"]},
    "drop_pct": {"es": "¿Cuánto bajarían tus ingresos del hogar? (en % o en ₪ por mes)",
                 "he": "בכמה תרד הכנסת משק הבית? (באחוזים או ב-₪ לחודש)",
                 "en": "How much would household income drop? (% or ₪ per month)"},
    "drop_when": {"es": "¿En cuántos años empieza esa baja?", "he": "בעוד כמה שנים תתחיל הירידה?",
                  "en": "In how many years does that drop start?"},
    "drop_kind": {"es": "¿Es temporal o permanente?", "he": "זמני או קבוע?", "en": "Temporary or permanent?"},
    "drop_kind_opts": {"es": ["Temporal", "Permanente"], "he": ["זמני", "קבוע"], "en": ["Temporary", "Permanent"]},
    "pay_comf": {"es": "¿Con qué cuota mensual te sientes cómodo?", "he": "עם איזה החזר חודשי נוח לך?",
                 "en": "What monthly payment feels comfortable?"},
    "pay_max": {"es": "¿Y cuál es el máximo absoluto que podrías pagar por mes?",
                "he": "ומה המקסימום המוחלט שתוכל/י לשלם בחודש?",
                "en": "And what's the absolute maximum you could pay a month?"},
    "tell_us": {"es": "Cuéntanos brevemente qué pasó.", "he": "ספר/י לנו בקצרה מה קרה.", "en": "Briefly tell us what happened."},
    "which": {"es": "¿Cuál y por qué?", "he": "איזה ולמה?", "en": "Which one and why?"},
    "nose_short": {"es": "No sé", "he": "לא יודע/ת", "en": "I don't know"},
    "hint_nose": {"es": "✍️ Escribe tu respuesta aquí abajo. Si no lo sabes, toca el botón.",
                  "he": "✍️ כתבו את התשובה כאן למטה. אם לא יודעים, לחצו על הכפתור.",
                  "en": "✍️ Type your answer below. If you don't know, tap the button."},
    "hint_opt": {"es": "✍️ Escribe tu respuesta aquí abajo. Si no tienes nada que contar, toca el botón.",
                 "he": "✍️ כתבו את התשובה כאן למטה. אם אין מה להוסיף, לחצו על הכפתור.",
                 "en": "✍️ Type your answer below. If there's nothing to add, tap the button."},
    "hint_algo": {"es": "✍️ Si quieres agregar algo, escríbelo aquí abajo. Si no, toca el botón.",
                  "he": "✍️ אם תרצו להוסיף משהו, כתבו כאן למטה. אם לא, לחצו על הכפתור.",
                  "en": "✍️ If you want to add something, type it below. If not, tap the button."},
    "skip_btn": {"es": "No, sigamos", "he": "לא, נמשיך", "en": "No, let's go on"},
    "done_docs_btn": {"es": "Ya los subí todos", "he": "העליתי את כולם", "en": "I uploaded them all"},
    "docs_wait": {"es": "Recibido ✅ ({n} archivos). Cuando termines de subir todo, toca 'Ya los subí todos'.",
                  "he": "התקבל ✅ ({n} קבצים). כשתסיים/י להעלות הכל, לחץ/י 'העליתי את כולם'.",
                  "en": "Received ✅ ({n} files). When you've uploaded everything, tap 'I uploaded them all'."},
    "docs_none": {"es": "Todavía no recibimos ningún documento. Súbelos como foto o PDF.",
                  "he": "עדיין לא קיבלנו מסמכים. העלה/י אותם כתמונה או PDF.",
                  "en": "We haven't received any documents yet. Upload them as photos or PDFs."},
    "docs_reading": {"es": "Gracias. Estamos leyendo tus documentos; en unos minutos seguimos con los datos que encontramos.",
                     "he": "תודה. אנחנו קוראים את המסמכים; בעוד כמה דקות נמשיך עם הנתונים שמצאנו.",
                     "en": "Thanks. We're reading your documents; in a few minutes we'll continue with what we found."},
    "paused": {"es": "Listo, guardamos todo. Escribe cualquier cosa para seguir cuando quieras.",
               "he": "שמרנו הכל. כתוב/כתבי כל דבר כדי להמשיך מתי שתרצה/י.",
               "en": "Saved. Write anything to continue whenever you like."},
    "didnt_get": {"es": "No lo entendí. Elige una opción o escribe el número.",
                  "he": "לא הבנתי. בחר/י אפשרות או כתוב/כתבי את המספר.",
                  "en": "I didn't get that. Pick an option or type its number."},
    "need_number": {"es": "Necesito un número (por ejemplo: 1.850.000 o 1.85M).",
                    "he": "צריך מספר (לדוגמה: 1,850,000 או 1.85 מיליון).",
                    "en": "I need a number (for example: 1,850,000 or 1.85M)."},
    "choose": {"es": "Elegir", "he": "בחירה", "en": "Choose"},
    "back_btn": {"es": "⬅️ Atrás", "he": "↩️ חזרה", "en": "⬅️ Back"},
    "back_foot": {"es": "Para volver a la anterior, escribe: atrás", "he": "כדי לחזור לשאלה הקודמת, כתבו: חזרה",
                  "en": "To go to the previous question, type: back"},
    "back_first": {"es": "Esta es la primera pregunta, no hay una anterior.", "he": "זו השאלה הראשונה, אין שאלה קודמת.",
                   "en": "This is the first question, there's no previous one."},
    "algo_mas_skip": {"es": "No, sigamos", "he": "לא, נמשיך", "en": "No, let's go on"},
    "restart": {"es": "Empezamos de nuevo.", "he": "מתחילים מחדש.", "en": "Starting over."},
    "test_on": {"es": "🧪 Modo prueba activado: en los pasos de documentos aparece el botón 'Saltar (prueba)'. Escribe #fin para desactivarlo.",
                "he": "🧪 מצב בדיקה הופעל: בשלבי המסמכים יופיע כפתור 'דלג (בדיקה)'. כתבו #fin כדי לבטל.",
                "en": "🧪 Test mode on: document steps show a 'Skip (test)' button. Type #fin to turn it off."},
    "test_off": {"es": "Modo prueba desactivado.", "he": "מצב בדיקה בוטל.", "en": "Test mode off."},
    "skip_test_btn": {"es": "Saltar (prueba)", "he": "דלג (בדיקה)", "en": "Skip (test)"},
    "already_done": {"es": "Tu cuestionario ya está completo ✅. Yeoshua te va a contactar. Si quieres agregar algo o mandar más documentos, hazlo aquí.",
                     "he": "השאלון שלך הושלם ✅. יהושע ייצור איתך קשר. אם תרצה/י להוסיף משהו או לשלוח מסמכים, אפשר כאן.",
                     "en": "Your questionnaire is complete ✅. Yeoshua will contact you. To add anything or send more documents, do it here."},
    "conf_no": {"es": "Escribe el dato correcto:", "he": "כתוב/כתבי את הנתון הנכון:", "en": "Type the correct figure:"},
    "years_unit": {"es": "años", "he": "שנים", "en": "years"},
    "k_offer": {"es": "¿Quieres que Yeoshua te acompañe hasta la firma con el banco? Si avanzas, te mandamos el contrato para firmar digitalmente desde el celular.",
                "he": "רוצה שיהושע ילווה אותך עד החתימה מול הבנק? אם ממשיכים, נשלח לך את ההסכם לחתימה דיגיטלית מהנייד.",
                "en": "Would you like Yeoshua to take you all the way to signing with the bank? If you go ahead, we'll send the agreement to sign digitally from your phone."},
    "k_go": {"es": "Quiero avanzar", "he": "רוצה להתקדם", "en": "Let's go ahead"},
    "k_q": {"es": "Tengo dudas", "he": "יש לי שאלות", "en": "I have questions"},
    "k_q_ack": {"es": "Perfecto. Yeoshua te escribe personalmente para responder tus dudas.",
                "he": "מצוין. יהושע יכתוב לך אישית כדי לענות על השאלות.",
                "en": "Great. Yeoshua will message you personally to answer your questions."},
    "k_intro": {"es": "Genial. Para preparar el contrato necesito unos datos de cada titular (1 minuto).",
                "he": "מעולה. כדי להכין את ההסכם צריך כמה פרטים על כל לווה (דקה אחת).",
                "en": "Great. To prepare the agreement I need a few details for each borrower (1 minute)."},
    "k_name": {"es": "Titular {i}: nombre completo tal como figura en la ת\"ז:", "he": "לווה {i}: שם מלא כפי שמופיע בתעודת הזהות:",
               "en": "Borrower {i}: full name exactly as on the ID:"},
    "k_tz": {"es": "Titular {i}: número de ת\"ז (9 dígitos):", "he": "לווה {i}: מספר תעודת זהות (9 ספרות):", "en": "Borrower {i}: ID number (9 digits):"},
    "k_tz_bad": {"es": "Ese número de ת\"ז no es válido. Revísalo y escríbelo de nuevo (9 dígitos).",
                 "he": "מספר תעודת הזהות לא תקין. כדאי לבדוק ולכתוב שוב (9 ספרות).", "en": "That ID number isn't valid. Please check it and type it again (9 digits)."},
    "k_email": {"es": "Titular {i}: email (ahí llega el contrato para firmar):", "he": "לווה {i}: כתובת דוא\"ל (לשם יישלח ההסכם לחתימה):",
                "en": "Borrower {i}: email (the agreement to sign goes there):"},
    "k_email_bad": {"es": "Ese email no parece válido. Escríbelo de nuevo, por ejemplo nombre@gmail.com",
                    "he": "כתובת הדוא\"ל לא נראית תקינה. אפשר לכתוב שוב, למשל name@gmail.com", "en": "That email doesn't look right. Please type it again, e.g. name@gmail.com"},
    "k_addr": {"es": "Dirección actual (calle, número y ciudad):", "he": "כתובת מגורים נוכחית (רחוב, מספר ועיר):", "en": "Current address (street, number and city):"},
    "k_confirm": {"es": "Revisemos:\n{lista}\nOperación: {op}\nHonorarios: {fee} ₪ ({detalle}). 50% al firmar el contrato y 50% cuando firmas con el banco; si no hay aprobación, pagas solo la mitad.\n\n¿Envío el contrato?",
                  "he": "נעבור על הפרטים:\n{lista}\nעסקה: {op}\nשכר טרחה: {fee} ₪ ({detalle}). 50% בחתימת ההסכם ו-50% בחתימה מול הבנק; אם אין אישור – משלמים רק חצי.\n\nלשלוח את ההסכם?",
                  "en": "Let's check:\n{lista}\nDeal: {op}\nFee: {fee} ₪ ({detalle}). 50% when you sign the agreement, 50% when you sign with the bank; no approval – you pay only half.\n\nShall I send the agreement?"},
    "k_send": {"es": "Enviar contrato", "he": "לשלוח הסכם", "en": "Send agreement"},
    "k_fix": {"es": "Corregir datos", "he": "לתקן פרטים", "en": "Fix details"},
    "k_sent": {"es": "✅ Listo. En un minuto te llega aquí el link para firmar el contrato. Lo tocas, lo lees y firmas desde el celular. Cuando firmes, te mandamos aquí los datos para el primer pago y coordinamos la llamada con Yeoshua.",
               "he": "✅ מצוין. בעוד דקה יגיע לכאן קישור לחתימה על ההסכם. לוחצים, קוראים וחותמים מהנייד. אחרי החתימה נשלח כאן את פרטי התשלום הראשון ונתאם את השיחה עם יהושע.",
               "en": "✅ Done. In a minute you'll get the signing link for the agreement here. Tap it, read it and sign from your phone. Once signed, we'll send the payment details here and book your call with Yeoshua."},
    "k_after": {"es": "¡Gracias por escribir! Ya tenemos tu contrato firmado y tus documentos, y Yeoshua está trabajando en tu caso. Le paso tu mensaje y te responde por aquí.",
                "he": "תודה שכתבת! החוזה החתום והמסמכים שלך אצלנו, ויהושע כבר עובד על התיק. אעביר לו את ההודעה והוא יחזור אליך כאן.",
                "en": "Thanks for writing! We have your signed agreement and your documents, and Yeoshua is working on your case. I'll pass him your message and he'll reply here."},
    "k_signed": {"es": "¡Gracias por escribir! Ya tenemos tu contrato firmado. Le paso tu mensaje a Yeoshua y te responde por aquí. Si todavía no mandaste el comprobante del primer pago, puedes mandarlo aquí (foto o PDF).",
                 "he": "תודה שכתבת! ההסכם החתום אצלנו. אעביר את ההודעה ליהושע והוא יחזור אליך כאן. אם עוד לא שלחת את אישור התשלום הראשון, אפשר לשלוח אותו כאן (צילום או PDF).",
                 "en": "Thanks for writing! We have your signed agreement. I'll pass your message to Yeoshua and he'll reply here. If you haven't sent the first payment receipt yet, you can send it here (photo or PDF)."},
    "k_wait": {"es": "Ya te mandamos aquí arriba el link para firmar el contrato. Si no lo encuentras o no te abre, escríbenos y te mandamos uno nuevo.",
               "he": "שלחנו לך כאן למעלה את הקישור לחתימה על ההסכם. אם הוא לא נפתח, כתבו לנו ונשלח קישור חדש.",
               "en": "We've already sent you the signing link for the agreement above. If you can't find it or it doesn't open, write to us and we'll send a new one."},
}
DOCS = {   # documentos núcleo y no numéricos
    "id": {"es": "ת\"ז + ספח de cada titular", "he": "ת\"ז + ספח של כל לווה", "en": "ID (ת\"ז + ספח) of each borrower"},
    "payslips": {"es": "3 últimos תלושים de sueldo", "he": "3 תלושי שכר אחרונים", "en": "Last 3 payslips (תלושים)"},
    "self": {"es": "שומות de los últimos 2 años + אישור רו\"ח del año en curso", "he": "שומות לשנתיים האחרונות + אישור רו\"ח לשנה השוטפת",
             "en": "Tax assessments (שומות) for 2 years + accountant's letter for this year"},
    "pension": {"es": "Comprobante de jubilación", "he": "אישור קצבה / פנסיה", "en": "Pension statement"},
    "foreign": {"es": "Comprobantes de ingresos del exterior", "he": "אישורי הכנסה מחו\"ל", "en": "Proof of foreign income"},
    "bank": {"es": "Movimientos de cuenta de los últimos 3 meses", "he": "תדפיסי עו\"ש ל-3 חודשים אחרונים", "en": "Bank statements for the last 3 months"},
    "savings": {"es": "Comprobante de ahorros / capital propio", "he": "אישור על חסכונות / הון עצמי", "en": "Proof of savings / equity"},
    "contract": {"es": "Contrato de compra o borrador", "he": "חוזה רכישה או טיוטה", "en": "Purchase contract or draft"},
    "balances": {"es": "דוח יתרות לסילוק de la hipoteca actual", "he": "דוח יתרות לסילוק של המשכנתא הקיימת", "en": "Payoff statement (דוח יתרות לסילוק)"},
    "nesach": {"es": "נסח טאבו o אישור זכויות", "he": "נסח טאבו או אישור זכויות", "en": "Land registry extract (נסח טאבו) or rights confirmation"},
    "heiter": {"es": "היתר בנייה y presupuesto de obra", "he": "היתר בנייה ותקציב בנייה", "en": "Building permit and budget"},
    "zakaut": {"es": "תעודת זכאות", "he": "תעודת זכאות", "en": "Eligibility certificate (תעודת זכאות)"},
    "lottery": {"es": "Carta de ganador del sorteo", "he": "מכתב זכייה בהגרלה", "en": "Lottery winner letter"},
    "oleh": {"es": "תעודת עולה", "he": "תעודת עולה", "en": "Immigrant certificate (תעודת עולה)"},
}


def tx(key, lang, part=0, **kw):
    """(pregunta, opciones) del doc de textos o de X."""
    if key in T:
        e = T[key][lang][part]
        q, opts = e["q"], list(e["opts"])
    else:
        q, opts = X[key][lang] or X[key]["es"], []
    for k, v in kw.items():
        q = q.replace("{" + k + "}", str(v))
    return q, opts


def fmt(n):
    return f"{int(round(n)):,}".replace(",", ".") if n is not None else "?"


# ------------------------------------------------------------------ nodos
class N:
    def __init__(self, id, kind, text=None, part=0, codes=None, cond=None, block=1, per=False, nose=False,
                 opts_key=None, optional=False, store=None, info=None, calc=None, first_only=False):
        self.id, self.kind, self.text, self.part = id, kind, text or id, part
        self.codes, self.cond, self.block, self.per = codes, cond or (lambda a, s: True), block, per
        self.nose, self.opts_key, self.optional, self.store = nose, opts_key, optional, store
        self.info, self.calc, self.first_only = info, calc, first_only


def A(a, k, default=None):
    return a.get(k, default)


BUY = ("buy_resale", "buy_developer", "dira_behanacha", "self_build")
OWN = ("refi", "any_purpose", "reverse", "bridge")
is_buy = lambda a, s: A(a, "op") in BUY or A(a, "op") == "bridge"
is_own = lambda a, s: A(a, "op") in OWN
no_reverse = lambda a, s: A(a, "op") != "reverse"
op_in = lambda *ops: (lambda a, s: A(a, "op") in ops)

NODES = [
    # bloque 1
    N("lang", "lang", "lang_q", block=1),
    N("P1.2", "info", block=1),
    N("consent", "choice", "P1.3", codes=["yes", "more"], block=1),
    N("name", "text", "P1.4", block=1),
    # bloque 2
    N("need", "choice", "P2.1 paso 1", codes=["buy", "own", "nose"], block=2),
    N("need2", "choice", "buy_or_own", codes=["buy", "own"], opts_key=("P2.1 paso 1", [0, 1]),
      cond=lambda a, s: A(a, "need") == "nose", block=2),
    N("op_buy", "choice", "P2.1 paso 2 (compra)", codes=list(BUY), store="op",
      cond=lambda a, s: "buy" in (A(a, "need"), A(a, "need2")), block=2),
    N("op_own", "choice", "P2.1 paso 2 (propiedad)", codes=list(OWN), store="op",
      cond=lambda a, s: "own" in (A(a, "need"), A(a, "need2")), block=2),
    N("stage", "choice", "P2.3", codes=["searching", "found", "negotiating", "signed", "paid"],
      cond=is_buy, block=2),
    N("when_money", "text", "P2.4", block=2, nose=True),
    # bloque 3
    N("owns_other", "choice", "P3.1", codes=["no", "full", "share"], cond=lambda a, s: A(a, "op") in BUY, block=3, nose=True),
    N("will_sell", "choice", "P3.2", codes=["sold", "will_sell", "keep"],
      cond=lambda a, s: A(a, "owns_other") in ("full", "share"), block=3),
    N("buy_before", "choice", "P3.2b", codes=["yes", "no"], cond=lambda a, s: A(a, "will_sell") == "will_sell", block=3),
    N("lottery", "text", "P3.3", cond=op_in("dira_behanacha"), block=3),
    N("buyers", "choice", "P3.4", codes=["me", "couple", "family", "partners"], cond=is_buy, block=3),
    N("helper", "choice", "P3.4", part=1, codes=["yes", "no"], cond=is_buy, block=3),
    N("registered", "choice", "PB0.3", codes=["me", "couple", "others"], cond=is_own, block=3),
    N("n", "number", "n_titulares", block=3,
      cond=lambda a, s: A(a, "buyers") in ("family", "partners") or A(a, "registered") == "others"),
    # bloque 2b – documentos núcleo
    N("docs_core", "docs", "P2b.1", block=3),
    # bloque 4 – compra
    N("price", "money", "P4.1", cond=is_buy, block=4),
    N("appraisal_has", "choice", "P4.2", codes=["yes", "no"], cond=is_buy, block=4),
    N("appraisal", "money", "appraisal_amt", cond=lambda a, s: A(a, "appraisal_has") == "yes" or A(a, "pb_appr") == "yes", block=4),
    N("market", "choice", "P4.3", codes=["below", "inline", "above"], cond=lambda a, s: A(a, "op") in ("buy_resale",), block=4, nose=True),
    N("needed", "money", "P4.6", cond=is_buy, block=4, nose=True),
    N("schedule", "text", "P4.7", cond=op_in("buy_developer"), block=4, nose=True),
    N("project", "text", "P4.8", cond=op_in("buy_developer"), block=4, nose=True),
    N("permit", "text", "P4.9", cond=op_in("self_build"), block=4),
    # rama B
    N("value", "money", "PB0.1", cond=is_own, block=4),
    N("pb_appr", "choice", "PB0.2", codes=["yes", "no"], cond=is_own, block=4),
    N("registry", "choice", "PB0.4", codes=["tabu", "rmi", "company"], cond=is_own, block=4, nose=True),
    N("live_there", "choice", "PB0.5", codes=["yes", "rented", "empty"], cond=is_own, block=4),
    N("has_mortgage", "choice", "has_mortgage", codes=["yes", "no"], cond=is_own, block=4,
      opts_key=("P3.2b", [0, 1])),
    N("liens", "money", "mortgage_bal", cond=lambda a, s: A(a, "has_mortgage") == "yes", block=4),
    N("mortgage_det", "text", "PB0.6", cond=lambda a, s: A(a, "has_mortgage") == "yes", block=4, nose=True),
    N("refi_goal", "multi", "PB1.1", codes=["lower_pay", "pay_less", "finish_sooner", "stable", "cash_out", "you_decide"],
      cond=op_in("refi"), block=4),
    N("cash_out", "text", "PB1.2", cond=lambda a, s: "cash_out" in (A(a, "refi_goal") or []), block=4),
    N("arrears", "choice", "PB1.3", codes=["no", "yes"], cond=op_in("refi"), block=4),
    N("inc_change", "choice", "PB1.4", codes=["up", "same", "down"], cond=op_in("refi"), block=4),
    N("ap_amount", "money", "ap_amount", cond=op_in("any_purpose"), block=4),
    N("ap_purpose", "choice", "ap_purpose", codes=["renovation", "debts", "family", "business", "other"],
      opts_key="ap_purpose_opts", cond=op_in("any_purpose"), block=4),
    N("rv_mode", "choice", "PB3.2", codes=["lump", "monthly", "mixed"], cond=op_in("reverse"), block=4),
    N("rv_purpose", "text", "PB3.3", cond=op_in("reverse"), block=4),
    N("rv_heirs", "choice", "PB3.4", codes=["yes", "no"], cond=op_in("reverse"), block=4),
    N("br_sold", "choice", "PB4.1", codes=["contract", "for_sale", "not_yet"], cond=op_in("bridge"), block=4),
    N("br_sale", "text", "PB4.2", cond=op_in("bridge"), block=4),
    N("algo4", "algo", "G.algo_mas", block=4, optional=True),
    # bloque 5 – por titular
    N("tname", "text", "titular_name", per=True, block=5, cond=lambda a, s: s["_i"] > 1),
    N("age", "number", "P5.1", per=True, block=5),
    N("civil", "choice", "P5.2", codes=["single", "married", "partner", "divorced", "widowed"], per=True, block=5),
    N("status", "choice", "P5.3", codes=["resident", "oleh", "temp", "nonres"], per=True, block=5),
    N("dependents", "text", "P5.4", block=5, first_only=True),
    N("zakaut", "choice", "P5.5", codes=["yes", "no", "dunno"], cond=lambda a, s: A(a, "op") in BUY, block=5),
    # bloque 6 – por titular
    N("inc_type", "choice", "P6.1", codes=["salaried", "self", "both", "pension", "foreign", "none"], per=True, block=6),
    N("contract_t", "choice", "P6.1b", codes=["permanent", "temp", "project"], per=True, block=6,
      cond=lambda a, s: s["_v"]("inc_type") in ("salaried", "both")),
    N("self_years", "text", "P6.1c", per=True, block=6, cond=lambda a, s: s["_v"]("inc_type") in ("self", "both")),
    N("indexed", "choice", "P6.1d", codes=["yes", "no"], per=True, block=6, nose=True,
      cond=lambda a, s: s["_v"]("inc_type") in ("salaried", "both")),
    N("net", "money", "P6.2", per=True, block=6, cond=lambda a, s: s["_v"]("inc_type") != "none"),
    N("deductions", "choice", "P6.2b", codes=["yes", "no"], per=True, block=6,
      cond=lambda a, s: s["_v"]("inc_type") in ("salaried", "both")),
    N("seniority", "number", "P6.3", per=True, block=6, cond=lambda a, s: s["_v"]("inc_type") not in ("none", "pension")),
    N("bonus", "choice", "P6.4", codes=["yes", "no"], per=True, block=6,
      cond=lambda a, s: s["_v"]("inc_type") in ("salaried", "both")),
    N("currency", "choice", "P6.5", codes=["ils", "other"], per=True, block=6, cond=lambda a, s: s["_v"]("inc_type") != "none"),
    N("other_income", "text", "P6.4b", block=6, nose=True),
    N("loans", "money", "P6.6", block=6),
    N("fixed", "money", "P6.7", block=6),
    N("guarantor", "choice", "P6.8", codes=["yes", "no"], block=6),
    N("expenses", "money", "P6.9", block=6, nose=True),
    N("algo6", "algo", "G.algo_mas", block=6, optional=True),
    # bloque 7
    N("equity", "money", "P7.1", cond=lambda a, s: A(a, "op") in BUY or A(a, "op") == "bridge", block=7),
    N("equity_src", "text", "P7.2", cond=lambda a, s: A(a, "op") in BUY, block=7),
    N("costs_ded", "choice", "P7.3", codes=["yes", "no"], cond=lambda a, s: A(a, "op") in BUY, block=7, nose=True),
    N("liquid", "money", "P7.4", block=7),
    # bloque 8
    N("history", "choice", "P8.1", codes=["no", "yes"], block=8),
    N("history_det", "text", "Historial dañado", cond=lambda a, s: A(a, "history") == "yes", block=8),
    N("rejected", "choice", "P8.2", codes=["no", "yes"], block=8),
    N("rejected_det", "text", "which", cond=lambda a, s: A(a, "rejected") == "yes", block=8),
    N("approval", "choice", "P8.3", codes=["no", "yes"], block=8),
    # perfiles especiales (texto libre)
    N("sp_oleh", "text", "עולה חדש", block=8, cond=lambda a, s: s["_any"]("status", "oleh")),
    N("sp_nonres", "text", "No residente", block=8, cond=lambda a, s: s["_any"]("status", "nonres")),
    N("sp_self", "text", "Independiente", block=8, cond=lambda a, s: s["_any"]("inc_type", "self", "both")),
    N("sp_fx", "text", "Ingresos en otra moneda", block=8,
      cond=lambda a, s: s["_any"]("currency", "other") or s["_any"]("inc_type", "foreign")),
    # sp_hist: unificada con history_det (antes se preguntaba dos veces)
    N("sp_55", "text", "Titular de 55+", block=8, cond=lambda a, s: any((v or 0) >= 55 for v in s["_all"]("age"))),
    N("sp_single", "choice", "Un solo ingreso", codes=["temp", "permanent"], block=8,
      cond=lambda a, s: s["n"] > 1 and s["_any"]("inc_type", "none")),
    # bloque 9
    N("horizon", "choice", "P9.1", codes=["lt5", "5_10", "gt10", "forever"], block=9, nose=True),
    N("exp_money", "choice", "P9.2", codes=["yes", "no"], block=9),
    N("em_amount", "money", "money_amt", cond=lambda a, s: A(a, "exp_money") == "yes", block=9),
    N("em_cert", "choice", "money_cert", codes=["segura", "probable", "posible"], opts_key="money_cert_opts",
      cond=lambda a, s: A(a, "exp_money") == "yes", block=9),
    N("em_when", "choice", "money_when", codes=["lt5", "5_10", "gt10"], opts_key="money_when_opts",
      cond=lambda a, s: A(a, "exp_money") == "yes", block=9),
    N("inc_drop", "choice", "P9.3", codes=["yes", "no"], block=9),
    N("drop_amt", "text", "drop_pct", cond=lambda a, s: A(a, "inc_drop") == "yes", block=9),
    N("drop_when", "number", "drop_when", cond=lambda a, s: A(a, "inc_drop") == "yes", block=9),
    N("drop_kind", "choice", "drop_kind", codes=["temp", "permanent"], opts_key="drop_kind_opts",
      cond=lambda a, s: A(a, "inc_drop") == "yes", block=9),
    N("family_plans", "text", "P9.4", block=9, optional=True),
    N("prepay", "choice", "P9.5", codes=["si", "puede", "no"], block=9, cond=no_reverse),
    N("term_pref", "choice", "P9.6", codes=["low_pay", "short", "middle"], block=9, calc="p9_6", cond=no_reverse),
    # bloque 10
    N("p10_1", "choice", "P10.1", codes=["no_afecta", "me_ajusto", "me_cuesta", "no_podria"], block=10, nose=True, calc="p10_1", cond=no_reverse),
    N("p10_2", "choice", "P10.2", codes=["fija", "mix"], block=10, calc="p10_2", cond=no_reverse),
    N("p10_3", "choice", "P10.3", codes=["me_molesta", "entiendo", "me_da_igual"], block=10),
    # bloque 11
    N("pay_comf", "money", "pay_comf", block=11, cond=no_reverse),
    N("pay_max", "money", "pay_max", block=11, cond=no_reverse),
    N("end_age", "number", "P11.2", block=11, nose=True, cond=no_reverse),
    N("banks_pref", "text", "P11.3", block=11, nose=True),
    N("insurance", "choice", "P11.4", codes=["yes", "no", "have"], block=11),
    N("smoker", "choice", "P11.4b", codes=["no", "yes"], per=True, block=11,
      cond=lambda a, s: A(a, "insurance") in ("yes", "have")),
    N("amort", "choice", "P11.5", codes=["spitzer", "equal"], block=11, calc="p11_5", cond=no_reverse),
    N("salary_bank", "text", "P11.6", block=11),
    N("bank_choice", "choice", "P11.7", codes=["cheapest", "mine", "any"], block=11),
    N("call_time", "text", "P11.8", block=11),
    # bloque 12
    N("docs_rest", "docs", "P12.1", block=12),
    N("final_note", "text", "P12.2", block=12, optional=True),
    N("summary", "final", "P12.3", block=12),
]
BY_ID = {n.id: n for n in NODES}


# ------------------------------------------------------------------ estado
def new_state(phone=""):
    return {"phone": phone, "lang": None, "a": {}, "pending": None, "pre": {}, "docs": [], "docs_core_sent": False,
            "block": 0, "paused": False, "done": False, "started": int(time.time()), "t": {}, "conf": None}


def n_titulares(a):
    if A(a, "n"):
        return max(1, min(4, int(A(a, "n"))))
    if A(a, "buyers") == "couple" or A(a, "registered") == "couple":
        return 2
    return 1


def ctx(state):
    a = state["a"]
    n = n_titulares(a)
    s = {"n": n, "_i": 1}
    s["_all"] = lambda k: [a.get(f"{k}@{i}") for i in range(1, n + 1)]
    s["_any"] = lambda k, *vals: any(v in vals for v in s["_all"](k))
    return s


def pending_nodes(state):
    """Lista de (nodo, clave, índice de titular) en orden. Los nodos por titular consecutivos
    se recorren titular por titular (todo el titular 1, después el 2)."""
    a, s = state["a"], ctx(state)
    out = []
    k = 0
    while k < len(NODES):
        nd = NODES[k]
        if nd.per:
            run = []
            while k < len(NODES) and NODES[k].per:
                run.append(NODES[k]); k += 1
            for i in range(1, s["n"] + 1):
                si = dict(s, _i=i)
                si["_v"] = lambda key, i=i: a.get(f"{key}@{i}")
                for r in run:
                    if r.cond(a, si):
                        out.append((r, f"{r.id}@{i}", i))
            continue
        s["_v"] = lambda key: a.get(f"{key}@1")
        if nd.cond(a, s):
            out.append((nd, nd.store or nd.id, 0))
        k += 1
    return out


def next_node(state):
    for nd, key, i in pending_nodes(state):
        if key not in state["a"] and not (nd.store and f"_{nd.id}" in state["a"]):
            return nd, key, i
    return None, None, None


# ------------------------------------------------------------------ cálculos
def build_case(a, s):
    op = A(a, "op") or "buy_resale"
    ages = [v for v in s["_all"]("age") if v]
    nets = [v for v in s["_all"]("net") if isinstance(v, (int, float))]
    nets = [v / 12 if v > 60000 else v for v in nets]   # independientes cargan anual
    return calc.Case(op=op if op != "bridge" else "buy_resale", owns_other=A(a, "owns_other") or "no",
                     will_sell=A(a, "will_sell") or "", resident=not s["_any"]("status", "nonres"),
                     price=num(A(a, "price")), appraisal=num(A(a, "appraisal")), value=num(A(a, "value")),
                     liens=num(A(a, "liens")), needed=num(A(a, "needed")), ages=ages, net_incomes=nets,
                     other_payments=num(A(a, "loans")) + num(A(a, "fixed")), equity=num(A(a, "equity")),
                     costs_deducted=A(a, "costs_ded") == "yes")


def num(v):
    return float(v) if isinstance(v, (int, float)) else 0.0


REVERSE_LTV = ((80, 0.35), (75, 0.30), (70, 0.25), (65, 0.20), (60, 0.15))


def reverse_ltv(age):
    for a_min, ltv in REVERSE_LTV:
        if age >= a_min:
            return ltv
    return 0.0


def reverse_amount(state):
    """Hipoteca inversa: el monto depende de la edad del titular más joven y del valor de la propiedad."""
    a, s = state["a"], ctx(state)
    ages = [v for v in s["_all"]("age") if v]
    return round(num(A(a, "value")) * reverse_ltv(min(ages) if ages else 0))


BRIDGE_MONTHS = {"contract": 12, "for_sale": 18, "not_yet": 24}
BRIDGE_SPREAD = 1.0   # puente: aprox. פריים + 1 (rango típico +0,5 a +2)


def bridge_info(state, amount):
    """Préstamo puente: solo intereses (בלון) hasta vender la otra propiedad; el capital se devuelve con la venta."""
    a = state["a"]
    months = BRIDGE_MONTHS.get(A(a, "br_sold") or "", 24)
    rate = calc.PARAMS["prime"] + BRIDGE_SPREAD
    monthly = round(amount * rate / 100 / 12)
    return {"months": months, "rate": round(rate, 2), "monthly_interest": monthly,
            "total_interest": monthly * months, "status": A(a, "br_sold") or ""}


def loan_amount(state):
    a, s = state["a"], ctx(state)
    case = build_case(a, s)
    op = case.op
    if A(a, "op") == "bridge":
        amt = num(A(a, "ap_amount")) or num(A(a, "needed"))
    elif op == "refi":
        amt = num(A(a, "liens"))
    elif op == "reverse":
        return max(reverse_amount(state), 0), case, {"max": 0, "years": 0}
    elif op == "any_purpose":
        amt = num(A(a, "ap_amount")) or 0.3 * num(A(a, "value"))
    else:
        amt = num(A(a, "needed"))
        if not amt and case.price:
            costs = 0 if case.costs_deducted else case.price * calc.PARAMS["purchase_costs_pct"]
            amt = case.price + costs - case.equity
    tm = calc.theoretical_max(case)
    if tm["max"]:
        amt = min(amt, tm["max"]) if amt else tm["max"]
    return max(amt, 100_000), case, tm


def term_years(state):
    a = state["a"]
    _, case, tm = loan_amount(state)
    yrs = tm["years"] or 30
    pref = A(a, "term_pref")
    if pref == "short":
        yrs = min(yrs, 20)
    elif pref == "middle":
        yrs = min(yrs, 25)
    if isinstance(A(a, "end_age"), (int, float)) and case.ages:
        yrs = min(yrs, max(5, num(A(a, "end_age")) - max(case.ages)))
    return max(5, yrs)


def ltv_info(state):
    """LTV real (sobre el menor entre precio y tasación) y parámetros de tasa ajustados por tramo."""
    a = state["a"]
    amt, case, tm = loan_amount(state)
    vals = [v for v in (num(A(a, "price")), num(A(a, "appraisal")), num(A(a, "value"))) if v]
    if A(a, "op") in BUY or A(a, "op") == "bridge":
        vals = [v for v in (num(A(a, "price")), num(A(a, "appraisal"))) if v] or vals
    base = min(vals) if vals else 0
    ltv = amt / base if base else 0
    p = calc.params_for_ltv(ltv) if base else dict(calc.PARAMS, ltv_adj=0)
    return {"base": base, "ltv": ltv, "params": p, "amt": amt}


def calc_vars(state, which):
    li = ltv_info(state)
    amt, p = li["amt"], li["params"]
    if which == "p9_6":
        v = calc.numbers_p9_6(amt, p)
    elif which == "p10_1":
        v = calc.numbers_p10_1(amt, term_years(state), p)
    elif which == "p10_2":
        v = calc.numbers_p10_2(amt, term_years(state), p)
    else:
        v = calc.numbers_p11_5(amt, term_years(state), p)
    return {k: fmt(x) for k, x in v.items()}


def drop_pti(a, income, amt, years, p=None):
    raw = str(A(a, "drop_amt") or "")
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", raw)
    if m:
        new_inc = income * (1 - float(m.group(1).replace(",", ".")) / 100)
    else:
        v = parse_money(raw)
        new_inc = income - (v or 0)
    pay = calc.mix_payment(amt, calc.REF_MIX, years, p)
    return pay / new_inc if new_inc > 0 else 1.0


def profile(state):
    a, s = state["a"], ctx(state)
    amt, case, tm = loan_amount(state)
    li = ltv_info(state)
    p = li["params"]
    years = term_years(state)
    income = sum(case.net_incomes) or 1
    exp = num(A(a, "expenses"))
    liquid = num(A(a, "liquid"))
    cushion = liquid / exp if exp else (liquid / (income * 0.7) if income > 1 else 0)
    stabs = []
    for i in range(1, s["n"] + 1):
        kind = a.get(f"inc_type@{i}")
        if kind == "none":
            continue
        k = "self" if kind in ("self", "both") else ("pension" if kind == "pension" else ("salaried" if kind == "salaried" else "other"))
        yrs = num(a.get(f"seniority@{i}"))
        yi = [v for v in (a.get(f"self_years@{i}") or []) if isinstance(v, (int, float))] if isinstance(a.get(f"self_years@{i}"), list) else []
        stabs.append(calc.score_stability(k, public_or_permanent=a.get(f"contract_t@{i}") == "permanent",
                                          years=yrs, temp=a.get(f"contract_t@{i}") in ("temp", "project"), yearly_incomes=yi))
    stab = max(stabs) if stabs else 0
    pen = 0.0
    if A(a, "inc_drop") == "yes":
        pen = calc.income_drop_penalty(drop_pti(a, income, amt, years, p), A(a, "drop_kind") == "temp", num(A(a, "drop_when")))
    p10_1 = A(a, "p10_1") or "no_se"
    p10_1 = p10_1 if p10_1 in calc.P10_1_PTS else "no_se"
    Tsc = calc.score_T(cushion, p10_1, A(a, "p10_2") or "fija", stab, pen)
    T_parts = {"colchón": calc.score_cushion_months(cushion), "P10.1": calc.P10_1_PTS[p10_1],
               "P10.2": calc.P10_2_PTS.get(A(a, "p10_2") or "fija", 0), "estabilidad": stab, "baja de ingresos": pen}
    retires = any((v or 0) + years >= 67 for v in s["_all"]("age"))
    Isc, I_parts = calc.score_I(A(a, "p10_3") or "", A(a, "horizon") or "",
                                A(a, "inc_drop") == "yes" and A(a, "drop_kind") == "permanent"
                                and num(A(a, "drop_when")) < years,
                                "yes" if s["_any"]("indexed", "yes") else "no", retires)
    I_band = calc.band(Isc)
    intol = I_band == "baja"
    surplus = max(0.0, income - exp - calc.mix_payment(amt, calc.REF_MIX, years, p)) / income if exp else 0.0
    Fsc = calc.score_F(A(a, "horizon") or "no_se", num(A(a, "em_amount")), amt, A(a, "em_cert") or "",
                       A(a, "em_when") or "", A(a, "prepay") or "no", surplus)
    F_parts = {"horizonte": calc.HORIZON_PTS.get(A(a, "horizon") or "no_se", 1.5)}
    if num(A(a, "em_amount")) and A(a, "em_cert"):
        F_parts["plata esperada"] = calc.EXPECTED_MONEY[calc.size_bucket(num(A(a, "em_amount")) / amt)][A(a, "em_cert")] * calc.WHEN_MULT.get(A(a, "em_when") or "", 1.0)
    F_parts["prepago"] = round(Fsc - sum(F_parts.values()), 2)
    mix = calc.build_mix(amt, years, Tsc, Fsc, income=income, comfortable=num(A(a, "pay_comf")),
                         max_abs=num(A(a, "pay_max")), horizon=A(a, "horizon") or "", intolerant=intol,
                         foreign_income_share=0.6 if s["_any"]("currency", "other") else 0, params=p)
    opt = {}
    try:
        opt = calc.optimize_mix(amt, years, mix, income=income, comfortable=num(A(a, "pay_comf")),
                                max_abs=num(A(a, "pay_max")), intolerant=intol, flexible=calc.band(Fsc) == "alta", params=p,
                                exit_prob=calc.EXIT_PROB[calc.band(Fsc)], idx_cap=calc.IDX_CAP[I_band])
    except Exception as e:  # el optimizador nunca debe frenar el cuestionario
        opt = {"error": str(e)}
    if opt.get("found") and opt.get("saving", 0) > 0:
        mix["rule_mix"] = mix["mix"]
        mix.update({"mix": opt["mix"], "payment": opt["payment"], "stress_expected": opt["stress_expected"],
                    "stress_hard": opt["stress_hard"]})
        mix["notes"].append(f"optimizador: {opt['evaluated']:,} evaluaciones ({opt['mixes']:,} mixes × {opt['terms']} plazos × "
                            f"{opt['scenarios']} escenarios); ahorro esperado ~{opt['saving']:,} ₪ vs mix de reglas, sin más riesgo")
    if opt.get("shorter"):
        sh = opt["shorter"]
        mix["notes"].append(f"alternativa: {sh['years']} años con cuota ~{sh['payment']:,} ₪ ahorra ~{sh['saving_vs_best']:,} ₪ más en intereses")
    hint = calc.ltv_threshold_hint(amt, li["base"], years) if li["base"] else None
    if hint:
        mix["notes"].append(f"LTV {hint['ltv']:.1%}: con {int(hint['extra_equity']):,} más de capital baja al {int(hint['threshold']*100)}% "
                            f"(−{hint['rate_drop']}% de tasa, ahorro ~{int(hint['saving_total']):,} en intereses)")
    if A(a, "history") == "yes" or A(a, "rejected") == "yes":
        mix["flags"].append("historial crediticio o rechazo previo: pedir el dirug ashrai (BDI) antes de presentar")
    if A(a, "op") == "reverse":
        mix["flags"] = [f for f in mix["flags"] if not f.startswith(("la cuota base", "no pasa las pruebas"))]
    bridge = None
    if A(a, "op") == "bridge":
        bridge = bridge_info(state, amt)
        mix["flags"] = [f for f in mix["flags"] if not f.startswith(("la cuota base", "no pasa las pruebas"))]
        comf = num(A(a, "pay_comf"))
        if comf and bridge["monthly_interest"] > comf:
            mix["flags"].append(f"puente: los intereses mensuales (~{bridge['monthly_interest']:,} ₪) superan la cuota cómoda ({int(comf):,} ₪)")
        if bridge["status"] == "not_yet":
            mix["flags"].append("puente: la otra propiedad todavía no está a la venta; el banco puede pedir plazo o garantía extra")
    return {"loan": round(amt), "years": years, "income": round(income), "cushion_months": round(cushion, 1),
            "T": Tsc, "T_band": calc.band(Tsc), "T_parts": T_parts, "F_parts": F_parts, "surplus_ratio": round(surplus, 3), "I_intolerant": intol, "I": Isc, "I_band": I_band, "I_parts": I_parts, "F": Fsc, "F_band": calc.band(Fsc),
            "max": tm, **mix, "rates_month": calc.PARAMS["rates_month"],
            "ltv_actual": round(li["ltv"], 4), "ltv_base": round(li["base"]), "ltv_rate_adj": p.get("ltv_adj", 0), "ltv_hint": hint, "opt": opt, "bridge": bridge}


# ------------------------------------------------------------------ calculadora de llamada
CALC_URL = "https://claude.ai/artifact/NzZCjzyCmrhbiYLiAmtN4A"


def calc_code(state, prof):
    """Código con los datos del cliente para cargar en la calculadora de la llamada (solo números)."""
    a = state["a"]
    if A(a, "op") == "reverse" or not prof.get("loan"):
        return ""
    mix = prof.get("mix") or {}
    pcts = [round(mix.get(k, 0) * 100) for k in ("klatz", "katz", "prime", "var5")]
    pcts[2] += 100 - sum(pcts)
    vals = [num(A(a, "price")) or num(A(a, "value")), prof.get("loan"), num(A(a, "equity")),
            0 if A(a, "costs_ded") == "yes" else 30, prof.get("years"), prof.get("income"),
            num(A(a, "loans")) + num(A(a, "fixed")), num(A(a, "pay_comf")), num(A(a, "pay_max")),
            round(((prof.get("max") or {}).get("ltv") or 0.75) * 100)] + pcts
    tel = re.sub(r"\D", "", state.get("phone") or "")
    return "c-" + (tel + "-" if tel else "") + "-".join(str(int(round(v or 0))) for v in vals) + ("-e" if A(a, "amort") == "equal" else "-s") + "-" + (state.get("lang") or "es")


def calc_link(state, prof):
    c = calc_code(state, prof)
    return f"{CALC_URL}#{c}" if c else ""

# ------------------------------------------------------------------ diagnóstico para Yeoshua
def diagnostics(state, prof):
    """Problemas detectados en el cuestionario, cada uno con pasos concretos para resolverlo (solo para el informe interno)."""
    a, s = state["a"], ctx(state)
    out = []
    add = lambda t, d, steps: out.append({"title": t, "detail": d, "steps": steps})
    op = A(a, "op")
    tm = prof.get("max") or {}
    income = prof.get("income") or 0
    pay = prof.get("payment") or 0
    comf, mx = num(A(a, "pay_comf")), num(A(a, "pay_max"))
    f = lambda v: f"{int(round(v)):,}".replace(",", ".") + " ₪"
    if op == "reverse":
        ages = [v for v in s["_all"]("age") if v]
        if ages and min(ages) < 60:
            add("Hipoteca inversa con un titular menor de 60",
                f"El titular más joven tiene {min(ages)} años; los bancos y aseguradoras piden 60+.",
                ["Confirmar las edades con las ת\"ז.", "Si el más joven no llega a 60, ver si puede salir como titular (consultar abogado: derechos de vivienda del cónyuge).",
                 "Si no, evaluar préstamo para cualquier destino o esperar a que cumpla 60."])
        return out
    # capital propio
    gap = tm.get("equity_gap") or 0
    if gap > 0:
        add("Falta capital propio", f"Con el precio y los gastos de compra falta ~{f(gap)} de capital propio.",
            ["Recalcular los gastos reales: מס רכישה según su caso, abogado, tasador, asesor y mudanza.",
             "Listar todas las fuentes posibles: ahorros, קרן השתלמות liberada, ayuda familiar (con carta de regalo firmada), venta de bienes.",
             "Si sigue faltando: negociar precio, buscar una propiedad más barata o (constructora) un plan de pagos que difiera capital.",
             "No cubrir el capital con un préstamo de consumo: el banco lo suma a las cuotas y baja la capacidad."])
    # monto pedido vs máximo
    req = num(A(a, "needed")) or num(A(a, "liens")) or num(A(a, "ap_amount"))
    if req and tm.get("max") and req > tm["max"] * 1.01:
        by = tm.get("limited_by")
        steps = (["Sumar ingresos: otro titular o un garante con ingreso.", "Cerrar o refinanciar préstamos de consumo para liberar capacidad.",
                  f"Alargar el plazo hasta el máximo por edad ({tm.get('years')} años).", "Si no alcanza, bajar el monto pedido."]
                 if by == "ingreso" else
                 ["Aumentar el capital propio para bajar el porcentaje de financiación.", "Pedir una tasación: si sale más alta que el precio, no ayuda (el banco usa el menor), pero en refinanciación sí.",
                  "Si no alcanza, bajar el monto pedido."])
        add("Pide más de lo que se puede financiar", f"Pide ~{f(req)}; el máximo estimado es ~{f(tm['max'])} (lo limita el {by}).", steps)
    # cuota
    if comf and pay and pay > comf:
        add("La cuota supera la cuota cómoda", f"Cuota estimada ~{f(pay)} vs cómoda {f(comf)}.",
            [f"Mostrarle la cuota a plazo más largo (hasta {tm.get('years') or 30} años) y cuánto cuesta en intereses.",
             "Revisar si puede subir el capital propio o bajar el monto.",
             "Preguntar si la cuota cómoda es firme o era una estimación conservadora.",
             "Si nada de eso alcanza, la operación es demasiado justa: decírselo antes de presentar a los bancos."])
    if income and pay:
        pti = (pay + num(A(a, "loans"))) / income
        if pti > 0.40:
            add("Relación cuota/ingreso alta", f"Las cuotas son el {pti:.0%} del ingreso neto (más de 40%).",
                ["Por encima de 40% los bancos son más estrictos; el tope legal es 50%.", "Bajar la relación: plazo más largo, menos monto, cerrar otros préstamos o sumar un titular.",
                 "Presentar primero a los bancos donde cobra el sueldo."])
    if any(fl.startswith("no pasa las pruebas") for fl in prof.get("flags") or []):
        add("No pasa la prueba de suba de tasas", "Si las tasas suben, la cuota pasaría su máximo o el límite por ingreso.",
            ["Explicarle en la llamada cuánto subiría la cuota en el escenario de estrés.",
             "Opciones: alargar plazo, bajar monto o subir la cuota máxima si realmente puede.",
             "No subir la parte fija por encima del tope: lo ata a la comisión de salida si las tasas bajan."])
    # historial / rechazo
    if A(a, "history") == "yes":
        add("Historial de crédito con problemas", A(a, "history_det") or "El cliente marcó problemas en los últimos 3 años.",
            ["Pedir su informe de crédito (נתוני אשראי) con su autorización.", "Confirmar que todo está cerrado: carta de cierre de deuda o de הוצאה לפועל.",
             "Preparar una explicación breve por escrito para adjuntar a la solicitud.", "Presentar primero a su banco o al que menos peso le da a eventos viejos."])
    if A(a, "rejected") == "yes":
        add("Un banco ya lo rechazó", A(a, "rejected_det") or "Rechazo en el último año.",
            ["Averiguar el motivo exacto del rechazo.", "Corregir ese punto antes de volver a presentar.", "No volver al mismo banco sin un cambio concreto."])
    # compromisos
    if num(A(a, "loans")) > 0:
        add("Tiene otros préstamos", f"Paga {f(num(A(a, 'loans')))} por mes en otros préstamos.",
            ["Pedir el saldo y la fecha de fin de cada uno.", "Evaluar cerrarlos con capital o incluirlos en la hipoteca (préstamo para cualquier destino) si baja el costo total.",
             "Los que terminan en menos de 6-12 meses a veces el banco no los cuenta: pedir la carta de saldo."])
    if A(a, "guarantor") == "yes":
        add("Es garante de otra persona", "El banco puede contar esa garantía como compromiso.",
            ["Pedir una carta del banco con el saldo de la deuda garantizada y que está al día.", "Si es posible, liberarse de la garantía antes de presentar."])
    # colchón
    if (prof.get("cushion_months") or 0) < 3:
        add("Poco ahorro de reserva", f"Le quedan ~{prof.get('cushion_months')} meses de gastos después de la operación.",
            ["Recomendarle guardar al menos 3 meses de gastos fuera de la operación.", "Si para eso tiene que poner menos capital, recalcular el monto y la cuota.",
             "Pesa más fijo en el mix: tiene menos margen para aguantar subas."])
    # empleo e ingresos por titular
    for i in range(1, s["n"] + 1):
        nm = a.get(f"tname@{i}") or (a.get("name") if i == 1 else f"Titular {i}")
        kind = a.get(f"inc_type@{i}")
        if a.get(f"contract_t@{i}") in ("temp", "project"):
            add(f"{nm}: contrato temporal o por proyecto", "Los bancos prefieren contratos permanentes.",
                ["Pedir carta del empleador con antigüedad, tipo de contrato y expectativa de renovación.", "Mostrar historial de renovaciones anteriores."])
        sen = a.get(f"seniority@{i}")
        if isinstance(sen, (int, float)) and sen < 1 and kind in ("salaried", "both"):
            add(f"{nm}: menos de 1 año en el trabajo", "Muchos bancos piden al menos un año (o fin del período de prueba).",
                ["Pedir carta del empleador confirmando que pasó el período de prueba.", "Si viene del mismo rubro, mostrar continuidad laboral con el empleo anterior."])
        if kind in ("self", "both"):
            yrs = a.get(f"self_years@{i}")
            n_years = len(yrs) if isinstance(yrs, list) else 0
            if n_years < 2:
                add(f"{nm}: independiente con poco historial", "Los bancos piden 2 años de declaraciones (שומות) para calcular el ingreso.",
                    ["Pedir las שומות de los últimos 2 años y el balance del año en curso firmado por contador.", "Si tiene menos de 2 años, sumar un titular asalariado o un garante."])
        if a.get(f"status@{i}") == "nonres":
            add(f"{nm}: no residente", "Financiación máxima menor (50%) y más documentos.",
                ["Confirmar el tope de financiación para no residentes.", "Preparar documentos del exterior traducidos y certificados.", "Considerar un banco con área de clientes del exterior."])
        if a.get(f"status@{i}") == "oleh":
            add(f"{nm}: עולה חדש", "Puede tener derecho a préstamo de זכאות para olim y le falta historial local.",
                ["Verificar su תעודת זכאות en el Ministerio de Vivienda.", "Juntar historial de ingresos del exterior si lleva poco tiempo trabajando en Israel."])
    if s["_any"]("currency", "other") or s["_any"]("inc_type", "foreign"):
        add("Ingresos en otra moneda", "El banco aplica un descuento al ingreso por riesgo cambiario.",
            ["Pedir los últimos 3-6 meses de ingresos con conversión a shekels.", "Evaluar un tramo en la misma moneda del ingreso.", "Calcular la cuota con un tipo de cambio 10% peor."])
    ages = [v for v in s["_all"]("age") if v]
    if ages and max(ages) + (prof.get("years") or 0) > 75:
        add("Plazo limitado por edad", f"El mayor tiene {max(ages)} años: el plazo termina después de los 75.",
            ["Usar el plazo que permita el banco según la edad del más joven, si es titular.", "Si no, acortar el plazo y revisar si la cuota sigue entrando."])
    if A(a, "inc_drop") == "yes":
        add("Espera que bajen sus ingresos", f"{A(a, 'drop_amt') or ''} en {A(a, 'drop_when') or '?'} años ({'temporal' if A(a, 'drop_kind') == 'temp' else 'permanente'}).",
            ["Calcular la cuota con el ingreso después de la baja.", "Si es temporal, guardar reserva para esos meses.", "Si es permanente, más parte fija o una cuota que baja (קרן שווה) para que pese menos después."])
    if op == "refi" and A(a, "arrears") == "yes":
        add("Atrasos en la hipoteca actual", "Con atrasos, los bancos casi no refinancian.",
            ["Ponerse al día antes de pedir la refinanciación.", "Pedir carta del banco actual que confirme que está al día."])
    br = prof.get("bridge")
    if br:
        if comf and br["monthly_interest"] > comf:
            add("Puente: los intereses superan la cuota cómoda", f"Intereses ~{f(br['monthly_interest'])} por mes vs cómoda {f(comf)}.",
                ["Revisar si puede pagar intereses con ahorros durante el plazo del puente.", "Bajar el monto del puente o pedir que los intereses se capitalicen (בלון מלא) si el banco lo acepta."])
        if br["status"] == "not_yet":
            add("Puente: la otra propiedad no está a la venta", "Sin venta en marcha, el banco puede pedir más garantías o un plazo más corto.",
                ["Poner la propiedad a la venta y conseguir una tasación.", "Preparar un plan B si no se vende en el plazo: alquilarla y pasar el puente a hipoteca normal."])
    return out


# ------------------------------------------------------------------ parseo
WORDS = [(r"מיליון|millones|millón|millon|million|mill|\bm\b", 1e6), (r"אלף|mil\b|thousand|\bk\b", 1e3)]


def parse_money(t):
    if t is None:
        return None
    s = str(t).lower().replace("₪", "").replace("nis", "").replace("ש\"ח", "").replace("שח", "").strip()
    s = re.sub(r"(\d)\s*(m|k)\b", r"\1 \2", s)
    mult = 1
    for pat, m in WORDS:
        if re.search(pat, s):
            mult = m
            s = re.sub(pat, " ", s)
            break
    m = re.search(r"\d[\d.,\s]*", s)
    if not m:
        return 1e6 * mult / 1e6 if mult > 1 and re.search(r"un|one|מיליון|a ", t.lower()) else None
    d = m.group(0).strip().replace(" ", "")
    if mult > 1:
        d = d.replace(",", ".")
        if d.count(".") > 1:
            d = d.replace(".", "")
    else:
        if re.fullmatch(r"\d{1,3}([.,]\d{3})+", d):
            d = re.sub(r"[.,]", "", d)
        else:
            d = d.replace(",", ".")
    try:
        return float(d) * mult
    except ValueError:
        return None


def parse_number(t):
    m = re.search(r"\d+(?:[.,]\d+)?", str(t or ""))
    return float(m.group(0).replace(",", ".")) if m else None


CONFUSED_WORDS = ("no entiendo", "no entendi", "no entendí", "no comprendo", "que significa", "qué significa", "que quiere decir",
                  "qué quiere decir", "explica", "explicame", "explícame", "no me queda claro", "no está claro", "no esta claro",
                  "a que te refieres", "a qué te refieres", "que es eso", "qué es eso", "cómo es", "como es eso",
                  "לא הבנתי", "לא מבין", "לא מבינה", "מה זה", "מה הכוונה", "תסביר", "תסבירי", "מה זאת אומרת", "לא ברור",
                  "don't understand", "dont understand", "do not understand", "what does", "what do you mean", "explain",
                  "not clear", "what is that", "confused", "huh")


def is_confused(text, nd):
    low = (text or "").lower().strip()
    if any(w in low for w in CONFUSED_WORDS):
        return True
    # en preguntas de opciones, una pregunta del cliente ("?") no es una respuesta
    return nd.kind in ("choice", "multi") and "?" in low


HELP = {
    "P10.1": {"es": "Te explico: parte de la hipoteca suele tener tasa variable o atada a la inflación, así que la cuota puede subir con los años. Quiero saber cuánto aguantaría tu presupuesto si eso pasa. Elige la opción que mejor describa cómo te afectaría.",
              "he": "אסביר: חלק מהמשכנתא בדרך כלל בריבית משתנה או צמוד למדד, ולכן ההחזר יכול לעלות עם השנים. אני רוצה לדעת כמה התקציב שלכם יכול לספוג אם זה יקרה. בחרו את האפשרות שהכי מתארת איך זה ישפיע עליכם.",
              "en": "Let me explain: part of a mortgage usually has a variable rate or is linked to inflation, so the payment can rise over the years. I want to know how much your budget could absorb if that happens. Pick the option that best describes how it would affect you."},
    "P10.2": {"es": "En simple: puedes tomar toda la hipoteca a tasa fija (pagas siempre lo mismo, pero más caro) o un mix (arrancas pagando menos, pero la cuota puede subir o bajar con las tasas). No hay respuesta correcta: depende de si para ti vale más la tranquilidad o pagar menos.",
              "he": "בפשטות: אפשר לקחת את כל המשכנתא בריבית קבועה (משלמים תמיד אותו סכום, אבל יקר יותר) או תמהיל (מתחילים בתשלום נמוך יותר, אבל ההחזר יכול לעלות או לרדת עם הריביות). אין תשובה נכונה: זה תלוי אם חשוב לכם יותר השקט או לשלם פחות.",
              "en": "Simply put: you can take the whole mortgage at a fixed rate (you always pay the same, but it costs more) or a mix (you start lower, but the payment can go up or down with rates). There's no right answer: it depends on whether peace of mind or paying less matters more to you."},
    "P10.3": {"es": "Te explico: parte de las hipotecas en Israel está atada a la inflación (צמוד למדד). Si hay inflación, lo que debes crece aunque pagues todos los meses. A cambio, esos tramos suelen tener cuota más baja. Te pregunto cómo te sentirías si vieras eso en tu estado de cuenta.",
              "he": "אסביר: חלק מהמשכנתאות בישראל צמוד למדד. כשיש אינפלציה, יתרת החוב גדלה גם אם משלמים כל חודש. בתמורה, במסלולים האלה ההחזר בדרך כלל נמוך יותר. אני שואל איך תרגישו אם תראו את זה בדוח מהבנק.",
              "en": "Let me explain: part of Israeli mortgages is linked to inflation. If there's inflation, what you owe grows even though you pay every month. In exchange, those tracks usually have a lower payment. I'm asking how you'd feel seeing that on your statement."},
    "P11.5": {"es": "Son dos formas de devolver el mismo préstamo. Con *cuota fija* pagas lo mismo todos los meses y es más fácil de planificar. Con *cuota que baja* empiezas pagando más, pero como devuelves la deuda más rápido pagas menos intereses en total. Si quieres la cuota inicial más baja, elige cuota fija; si puedes pagar más al principio y prefieres ahorrar, cuota que baja.",
              "he": "אלה שתי דרכים להחזיר את אותה הלוואה. ב*החזר קבוע* משלמים אותו סכום כל חודש, וקל יותר לתכנן. ב*החזר יורד* מתחילים בתשלום גבוה יותר, אבל כיוון שמחזירים את החוב מהר יותר משלמים פחות ריבית בסך הכול. אם חשוב לכם החזר התחלתי נמוך, בחרו החזר קבוע; אם אפשר לשלם יותר בהתחלה ורוצים לחסוך, החזר יורד.",
              "en": "These are two ways to repay the same loan. With a *fixed payment* you pay the same every month, which is easier to plan. With a *decreasing payment* you start higher, but because you repay the debt faster you pay less interest in total. If you want the lowest starting payment, choose fixed; if you can pay more at first and want to save, choose decreasing."},
    "P11.4": {"es": "Con la hipoteca el banco exige dos seguros: de vida (si falta un titular, se cancela la deuda) y de la vivienda (incendio, terremoto). No hace falta contratarlos con el banco y suele salir más barato afuera. Si respondes Sí, te doy el rango de precios del mercado para que compares.",
              "he": "עם המשכנתא הבנק דורש שני ביטוחים: ביטוח חיים (אם אחד הלווים נפטר, החוב מכוסה) וביטוח מבנה (שריפה, רעידת אדמה). לא חייבים לעשות אותם דרך הבנק, ובחוץ זה בדרך כלל זול יותר. אם תענו כן, אתן לכם טווח מחירי שוק להשוואה.",
              "en": "With a mortgage the bank requires two insurances: life (if a borrower dies, the debt is covered) and property (fire, earthquake). You don't have to buy them through the bank, and outside it's usually cheaper. If you answer Yes, I'll give you the market price range to compare."},
    "P11.7": {"es": "Tu banco a veces da mejores condiciones a quien ya tiene cuenta ahí, pero no siempre es el más barato. ¿Prefieres ir directo al más barato, o quedarte en tu banco si la diferencia es poca?",
              "he": "הבנק שלכם לפעמים נותן תנאים טובים יותר ללקוחות קיימים, אבל הוא לא תמיד הזול ביותר. מעדיפים ללכת ישר לזול ביותר, או להישאר בבנק שלכם אם ההפרש קטן?",
              "en": "Your own bank sometimes gives better terms to existing customers, but it's not always the cheapest. Would you rather go straight to the cheapest, or stay with your bank if the difference is small?"},
    "_": {"es": "No hay respuesta correcta o incorrecta: elige lo que más se parezca a tu situación. Si sigue sin quedar claro, responde lo que te parezca y Yeoshua lo revisa contigo en la llamada.",
          "he": "אין תשובה נכונה או לא נכונה: בחרו את מה שהכי דומה למצב שלכם. אם עדיין לא ברור, ענו מה שנראה לכם ויהושע יעבור על זה איתכם בשיחה.",
          "en": "There's no right or wrong answer: pick what's closest to your situation. If it's still unclear, answer what seems right and Yeoshua will go over it with you on the call."},
}


NOSE_WORDS = ("no se", "no sé", "nose", "לא יודע", "לא יודעת", "don't know", "dont know", "idk", "prefiero no")


# ------------------------------------------------------------------ mensajes WhatsApp
def wa_text(body):
    return {"type": "text", "text": {"body": body[:4096]}}


def wa_choice(body, opts, ids, lang, header=None):
    """Botones si son ≤3 y cortos; si no, lista."""
    if len(opts) <= 3 and all(len(o) <= 20 for o in opts):
        msg = {"type": "interactive", "interactive": {"type": "button", "body": {"text": body[:1024]},
               "action": {"buttons": [{"type": "reply", "reply": {"id": i, "title": o}} for o, i in zip(opts, ids)]}}}
    else:
        rows = []
        for o, i in zip(opts[:10], ids[:10]):
            r = {"id": i, "title": o if len(o) <= 24 else o[:23] + "…"}
            if len(o) > 24:
                r["description"] = o[:72]
            rows.append(r)
        msg = {"type": "interactive", "interactive": {"type": "list", "body": {"text": body[:1024]},
               "action": {"button": X["choose"][lang], "sections": [{"title": " ", "rows": rows}]}}}
    if header:
        msg["interactive"]["header"] = {"type": "text", "text": header[:60]}
    return msg


def options_for(nd, lang):
    if nd.opts_key:
        if isinstance(nd.opts_key, tuple):
            key, idx = nd.opts_key
            _, o = tx(key, lang)
            return [o[i] for i in idx]
        return list(X[nd.opts_key][lang])
    _, o = tx(nd.text, lang, nd.part)
    return o


def ask(state, nd, key, i):
    msgs = _ask(state, nd, key, i)
    if msgs and nd.kind not in ("lang", "info", "final") and state.get("hist"):
        msgs[-1] = with_back(msgs[-1], state["lang"] or "es")
    return msgs


def with_back(m, lang):
    """Agrega la opción de volver a la pregunta anterior: botón si hay lugar; si no, una línea al pie."""
    btn, foot = X["back_btn"][lang], X["back_foot"][lang]
    if m["type"] == "text":
        body = m["text"]["body"]
        if len(body) <= 1024:
            return {"type": "interactive", "interactive": {"type": "button", "body": {"text": body},
                    "action": {"buttons": [{"type": "reply", "reply": {"id": "nav|back", "title": btn}}]}}}
        m["text"]["body"] = body + "\n\n" + foot
        return m
    it = m["interactive"]
    if it["type"] == "button" and len(it["action"]["buttons"]) < 3:
        it["action"]["buttons"].append({"type": "reply", "reply": {"id": "nav|back", "title": btn}})
    elif it["type"] == "list" and len(it["action"]["sections"][0]["rows"]) < 10:
        it["action"]["sections"][0]["rows"].append({"id": "nav|back", "title": btn})
    else:
        it["footer"] = {"text": foot[:60]}
    return m


def go_back(state, events):
    """Borra la última respuesta dada; la próxima pregunta vuelve a ser esa."""
    hist = state.setdefault("hist", [])
    if not hist:
        return False
    key, nid, store = hist.pop()
    state["a"].pop(key, None)
    if store:
        state["a"].pop(f"_{nid}", None)
    state["conf"] = None
    state["tit"] = None
    state["waiting_extraction"] = False
    state["extract_requested"] = False
    events.append({"type": "note", "text": f"El cliente volvió atrás para cambiar la respuesta a {key}"})
    return True


def _ask(state, nd, key, i):
    lang = state["lang"] or "es"
    a = state["a"]
    msgs = []
    header = None
    if nd.block != state["block"] and nd.block > 1:
        state["block"] = nd.block
        state["t"][str(nd.block)] = int(time.time())
        header = tx("G.progreso", lang, n=nd.block)[0]
    if i and ctx(state)["n"] > 1 and state.get("tit") != i:
        state["tit"] = i
        nm = a.get(f"tname@{i}") or (a.get("name") if i == 1 else None)
        header = (header + " · " if header else "") + (nm or X["titular"][lang].format(i=i))
    kw = {}
    if nd.calc:
        kw = calc_vars(state, nd.calc)
    q, _ = tx(nd.text, lang, nd.part, i=i, **kw)
    # dato precargado desde los documentos
    if key in state["pre"] and nd.kind in ("money", "number") and state.get("conf") != key:
        p = state["pre"][key]
        state["conf"] = key
        cq, copts = tx("P2b.conf", lang, dato=p.get("label", {}).get(lang, key), X=fmt(p["value"]))
        return [wa_choice(cq, copts, [f"conf|yes", f"conf|no"], lang, header)]
    if nd.kind == "lang":
        return [wa_choice(X["lang_q"]["es"], ["עברית", "Español", "English"], ["lang|he", "lang|es", "lang|en"], "es")]
    if nd.kind in ("choice", "multi"):
        opts = options_for(nd, lang)
        ids = [f"{nd.id}|{c}" for c in nd.codes]
        if nd.nose:
            opts = opts + [X["nose_short"][lang]]
            ids = ids + [f"{nd.id}|no_se"]
        if nd.kind == "multi":
            body = q + "\n\n" + "\n".join(f"{k + 1}. {o}" for k, o in enumerate(opts)) + \
                   {"es": "\n\nEscribe los números (por ejemplo: 1,3).", "he": "\n\nכתוב/כתבי את המספרים (לדוגמה: 1,3).",
                    "en": "\n\nType the numbers (e.g. 1,3)."}[lang]
            return msgs + [wa_text((header + "\n" if header else "") + body)]
        return msgs + [wa_choice(q, opts, ids, lang, header)]
    if nd.kind == "algo":
        return msgs + [wa_choice(q + "\n\n" + X["hint_algo"][lang], [X["algo_mas_skip"][lang]], [f"{nd.id}|skip"], lang, header)]
    if nd.kind == "docs":
        lst = doc_list(state, core=nd.id == "docs_core")
        q, _ = tx(nd.text, lang, lista="\n" + "\n".join("• " + d for d in lst) + "\n")
        state["docs_needed"] = lst
        if nd.id == "docs_core":
            q += "\n\n" + tx("G.pausa", lang)[0]
        if state.get("test"):
            return msgs + [wa_choice(q, [X["done_docs_btn"][lang], X["skip_test_btn"][lang]],
                                     [f"{nd.id}|done", f"{nd.id}|skip_test"], lang, header)]
        return msgs + [wa_choice(q, [X["done_docs_btn"][lang]], [f"{nd.id}|done"], lang, header)]
    if nd.kind == "info":
        return msgs + [wa_text(q)]
    if nd.nose or nd.optional:
        lbl = X["nose_short"][lang] if nd.nose else X["skip_btn"][lang]
        q = q + "\n\n" + X["hint_nose" if nd.nose else "hint_opt"][lang]
        return msgs + [wa_choice(q, [lbl[:20]], [f"{nd.id}|no_se" if nd.nose else f"{nd.id}|skip"], lang, header)]
    return msgs + [wa_text((f"*{header}*\n" if header else "") + q)]


def doc_list(state, core):
    a, s, lang = state["a"], ctx(state), state["lang"] or "es"
    keys = []
    if core:
        keys.append("id")
        types = set(s["_all"]("inc_type"))
        # en el bloque 2b todavía no sabemos el tipo de ingreso: pedimos según lo más común y lo aclaramos
        if not types - {None}:
            keys.append("payslips_or_self")
        else:
            if types & {"salaried", "both"}: keys.append("payslips")
            if types & {"self", "both"}: keys.append("self")
            if "pension" in types: keys.append("pension")
            if "foreign" in types: keys.append("foreign")
        keys += ["bank", "savings"]
        op = A(a, "op")
        if op in BUY and A(a, "stage") in ("negotiating", "signed", "paid", "found"):
            keys.append("contract")
        if op in ("refi", "any_purpose", "reverse") or A(a, "has_mortgage") == "yes":
            keys.append("balances")
    else:
        op = A(a, "op")
        if op in OWN or A(a, "stage") in ("signed", "paid"):
            keys.append("nesach")
        if op == "self_build": keys.append("heiter")
        if A(a, "zakaut") == "yes": keys.append("zakaut")
        if op == "dira_behanacha": keys.append("lottery")
        if s["_any"]("status", "oleh"): keys.append("oleh")
    out = []
    for k in keys:
        if k == "payslips_or_self":
            out.append({"es": "Ingresos: 3 últimos תלושים (empleados) o שומות de 2 años + אישור רו\"ח (independientes)",
                        "he": "הכנסות: 3 תלושי שכר אחרונים (שכירים) או שומות לשנתיים + אישור רו\"ח (עצמאים)",
                        "en": "Income: last 3 payslips (employees) or 2 years of tax assessments + accountant's letter (self-employed)"}[lang])
        else:
            out.append(DOCS[k][lang])
    return out


# ------------------------------------------------------------------ paso principal
CMD_PAUSE = ("pausa", "pause", "הפסקה")
CMD_BACK = ("atras", "atrás", "volver", "volver atrás", "volver atras", "anterior", "back", "go back", "חזרה", "אחורה", "חזור", "לחזור")
CMD_RESTART = ("reiniciar", "restart", "התחל מחדש", "empezar de nuevo")
CMD_TEST_ON = ("#prueba", "#test", "#בדיקה")
CMD_TEST_OFF = ("#fin", "#end", "#סוף")


def detect_lang(t):
    if re.search(r"[֐-׿]", t or ""):
        return "he"
    return None


def step(state, msg):
    state = state or new_state()
    msg = msg or {}
    text = (msg.get("text") or "").strip()
    rid = msg.get("reply_id") or ""
    media = msg.get("media") or []
    low = text.lower()
    out, events = [], []
    lang = state.get("lang") or "es"

    if low in CMD_TEST_ON or low in CMD_TEST_OFF:
        state["test"] = low in CMD_TEST_ON
        msgs = [wa_text(X["test_on" if state["test"] else "test_off"][lang])]
        nd, key, i = next_node(state)
        if nd and not state.get("done") and state.get("pending"):
            msgs += ask(state, nd, key, i)
        return state, {"messages": msgs, "events": events, "done": state.get("done", False)}
    if low in CMD_RESTART:
        phone, test = state.get("phone", ""), state.get("test")
        state = new_state(phone)
        if test:
            state["test"] = True
        out.append(wa_text(X["restart"][lang]))
    elif low in CMD_PAUSE:
        state["paused"] = True
        events.append({"type": "paused"})
        return state, {"messages": [wa_text(X["paused"][lang])], "events": events, "done": False}

    if state.get("done"):
        kst = (state.get("k") or {}).get("stage")
        if not media and kst == "signed" and text and not rid.startswith("k|"):
            events.append({"type": "note", "text": text})
            got_docs = any(d.get("stage") == "post" for d in state.get("docs") or [])
            return state, {"messages": [wa_text(X["k_after" if got_docs else "k_signed"][lang])], "events": events, "done": True}
        if not media and (rid.startswith("k|") or kst not in (None, "sent", "q", "signed") or (kst is None and low in GO_WORDS)):
            return contract_step(state, text, rid, events)
        if not media and kst == "sent" and text:
            events.append({"type": "note", "text": text})
            return state, {"messages": [wa_text(X["k_wait"][lang])], "events": events, "done": True}
        if media:
            state["docs"] += [dict(m, at=int(time.time()), stage="post") for m in media]
            events.append({"type": "docs", "media": media})
            return state, {"messages": [wa_text(tx("G.recibido", lang)[0])], "events": events, "done": True}
        if text:
            events.append({"type": "note", "text": text})
        return state, {"messages": [wa_text(X["already_done"][lang])], "events": events, "done": True}

    if state.get("paused"):
        state["paused"] = False
        nd, key, i = next_node(state)
        if nd and nd.id != "lang":
            out.append(wa_text(tx("G.retomar", lang, n=nd.block)[0]))
            out += ask(state, nd, key, i)
            state["pending"] = key
            return state, {"messages": out, "events": events, "done": False}

    # volver a la pregunta anterior (se puede repetir hasta el principio)
    if (rid == "nav|back" or (low in CMD_BACK and not rid)) and not media:
        if not go_back(state, events):
            out.append(wa_text(X["back_first"][lang]))
            nd, key, i = next_node(state)
            if nd:
                out += ask(state, nd, key, i)
            return state, {"messages": out, "events": events, "done": False}
        out = advance(state, out, events)
        return state, {"messages": out, "events": events, "done": False}

    # medios: van a la etapa de documentos en curso (o se guardan igual)
    if media:
        stage = "core" if not state["a"].get("docs_core") else "rest"
        state["docs"] += [dict(m, at=int(time.time()), stage=stage) for m in media]
        events.append({"type": "docs", "media": media, "stage": stage})
        nd, key, i = next_node(state)
        if nd and nd.kind == "docs":
            n = sum(1 for d in state["docs"] if d["stage"] == stage)
            return state, {"messages": [wa_choice(X["docs_wait"][lang].format(n=n), [X["done_docs_btn"][lang]],
                                                  [f"{nd.id}|done"], lang)], "events": events, "done": False}
        if not text and not rid:
            out.append(wa_text(tx("G.recibido", lang)[0]))

    # el cliente no entiende la pregunta: explicamos y volvemos a preguntar
    if state.get("pending") and text and not rid and not state.get("conf"):
        nd, key, i = next_node(state)
        if nd and key == state["pending"] and is_confused(text, nd):
            events.append({"type": "note", "text": f"El cliente no entendió la pregunta {nd.text}: \"{text}\""})
            h = HELP.get(nd.text, HELP["_"])
            return state, {"messages": out + [wa_text("💡 " + h[lang])] + ask(state, nd, key, i),
                           "events": events, "done": False}

    # interpretar respuesta a la pregunta pendiente
    if state.get("pending") and (text or rid) and low not in CMD_RESTART:
        err = absorb(state, text, rid, events)
        if err:
            nd, key, i = next_node(state)
            out.append(wa_text(err))
            if nd:
                out += ask(state, nd, key, i)
            return state, {"messages": out, "events": events, "done": False}
    elif not state.get("pending") and not state.get("lang"):
        lg = detect_lang(text)
        if lg:
            state["lang"] = lg
            state["a"]["lang"] = lg

    if state.get("waiting_extraction"):
        if state.get("extract_requested"):
            state["extract_requested"] = False
            return state, {"messages": out + [wa_text(X["docs_reading"][lang])], "events": events, "done": False}
        state["waiting_extraction"] = False   # el cliente escribió antes de que terminara la lectura: seguimos sin precarga
    out = advance(state, out, events)
    return state, {"messages": out, "events": events, "done": state.get("done", False)}


TZ_RE = re.compile(r"\d{5,9}")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GO_WORDS = ("avanzar", "quiero avanzar", "להתקדם", "go ahead", "si", "sí", "yes", "כן")


def valid_tz(v):
    v = re.sub(r"\D", "", v or "")
    if not 5 <= len(v) <= 9:
        return None
    v = v.zfill(9)
    tot = 0
    for k, ch in enumerate(v):
        d = int(ch) * (1 + k % 2)
        tot += d - 9 if d > 9 else d
    return v if tot % 10 == 0 else None


def contract_offer(lang):
    return wa_choice(X["k_offer"][lang], [X["k_go"][lang], X["k_q"][lang]], ["k|go", "k|q"], lang)


def contract_data(state):
    import contract
    a, k = state["a"], state["k"]
    fee, detail, op = contract.fee_for(a, state.get("profile"))
    return {"borrowers": k["b"], "op": op, "fee": fee, "fee_detail": detail, "phone": state.get("phone", ""),
            "lang": state.get("lang") or "es", "date": time.strftime("%d/%m/%Y")}


def contract_step(state, text, rid, events):
    lang = state.get("lang") or "es"
    k = state.get("k") or {}
    n = max(1, ctx(state)["n"])
    out = []

    def ask_next():
        st, i = k["stage"], k["i"]
        if st == "addr":
            return [wa_text(X["k_addr"][lang])]
        if st == "confirm":
            d = contract_data(state)
            lista = "\n".join(f"• {b['name']} · {b['tz']} · {b['email']}" for b in k["b"]) + f"\n• {k['b'][0].get('address', '')}"
            body = X["k_confirm"][lang].format(lista=lista, op=d["op"], fee=fmt(d["fee"]), detalle=d["fee_detail"])
            return [wa_choice(body, [X["k_send"][lang], X["k_fix"][lang]], ["k|send", "k|fix"], lang)]
        return [wa_text(X["k_" + st][lang].format(i=i))]

    if rid == "k|q":
        k["stage"] = "q"
        state["k"] = k
        events.append({"type": "note", "text": "El cliente tiene dudas antes de avanzar: escribirle."})
        return state, {"messages": [wa_text(X["k_q_ack"][lang])], "events": events, "done": True}
    if rid in ("k|go", "k|fix") or (not k and text.lower() in GO_WORDS):
        k = {"stage": "name", "i": 1, "b": [{"phone": state.get("phone", "")} if j == 0 else {} for j in range(n)]}
        state["k"] = k
        if rid != "k|fix":
            out.append(wa_text(X["k_intro"][lang]))
        return state, {"messages": out + ask_next(), "events": events, "done": True}
    if rid == "k|send" and k.get("stage") == "confirm":
        k["stage"] = "sent"
        k["sent_at"] = int(time.time())
        state["k"] = k
        events.append({"type": "contract", "data": contract_data(state)})
        return state, {"messages": [wa_text(X["k_sent"][lang])], "events": events, "done": True}
    if not k:
        return state, {"messages": [wa_text(X["already_done"][lang])], "events": events, "done": True}

    st, i = k["stage"], k["i"]
    b = k["b"][i - 1]
    if st == "name":
        if len(text) < 4:
            return state, {"messages": ask_next(), "events": events, "done": True}
        b["name"] = text.strip()
        k["stage"] = "tz"
    elif st == "tz":
        tz = valid_tz(text)
        if not tz:
            return state, {"messages": [wa_text(X["k_tz_bad"][lang])], "events": events, "done": True}
        b["tz"] = tz
        k["stage"] = "email"
    elif st == "email":
        em = text.strip().lower()
        if not EMAIL_RE.match(em):
            return state, {"messages": [wa_text(X["k_email_bad"][lang])], "events": events, "done": True}
        b["email"] = em
        if i < n:
            k["i"], k["stage"] = i + 1, "name"
        else:
            k["stage"] = "addr"
    elif st == "addr":
        if len(text) < 4:
            return state, {"messages": ask_next(), "events": events, "done": True}
        for x in k["b"]:
            x["address"] = text.strip()
        k["stage"] = "confirm"
    elif st == "confirm":
        pass
    state["k"] = k
    return state, {"messages": ask_next(), "events": events, "done": True}


def advance(state, out, events):
    """Manda los nodos 'info' seguidos y la siguiente pregunta."""
    while True:
        nd, key, i = next_node(state)
        if nd is None:
            break
        if nd.kind == "info":
            out += ask(state, nd, key, i)
            state["a"][key] = True
            continue
        if nd.kind == "final":
            out += finish(state, events)
            break
        out += ask(state, nd, key, i)
        state["pending"] = key
        break
    return out


def resume_after_extraction(state, data):
    """Llamado por /bot/prefill: carga los datos leídos y manda la siguiente pregunta."""
    prefill(state, data)
    state["waiting_extraction"] = False
    events = []
    lang = state.get("lang") or "es"
    out = []
    n = len(state["pre"])
    if n:
        out.append(wa_text({"es": f"Listo ✅ Leímos tus documentos y encontramos {n} datos. Te los vamos a mostrar para que confirmes cada uno.",
                            "he": f"מוכן ✅ קראנו את המסמכים ומצאנו {n} נתונים. נציג לך אותם לאישור אחד-אחד.",
                            "en": f"Done ✅ We read your documents and found {n} figures. We'll show each one for you to confirm."}[lang]))
    out = advance(state, out, events)
    return state, {"messages": out, "events": events, "done": state.get("done", False)}


def absorb(state, text, rid, events):
    """Guarda la respuesta a state['pending']. Devuelve un mensaje de error o None."""
    a = state["a"]
    lang = state.get("lang") or "es"
    key = state["pending"]
    nd, k2, i = next_node(state)
    if nd is None or k2 != key:
        return None   # respuesta tardía a algo ya respondido: se ignora
    # confirmación de dato precargado
    if state.get("conf") == key:
        if rid == "conf|yes" or text.lower() in ("si", "sí", "yes", "כן"):
            a[key] = state["pre"][key]["value"]
            state.setdefault("hist", []).append((key, nd.id, bool(nd.store)))
            state["conf"] = None
            return None
        if rid == "conf|no":
            state["pre"].pop(key, None)
            state["conf"] = None
            return None
        state["pre"].pop(key, None)
        state["conf"] = None   # escribió otro número: lo tomamos como corrección
    code = rid.split("|", 1)[1] if "|" in rid and rid.split("|", 1)[0] in (nd.id, "lang") else None
    low = text.lower()
    nose = code == "no_se" or any(w in low for w in NOSE_WORDS)

    def put(v):
        a[key] = v
        if nd.store:
            a[f"_{nd.id}"] = True
        state.setdefault("hist", []).append((key, nd.id, bool(nd.store)))
        events.append({"type": "answer", "key": key, "value": v})

    if nd.kind == "lang":
        lg = code or {"1": "he", "2": "es", "3": "en", "עברית": "he", "español": "es", "english": "en"}.get(low) or detect_lang(text)
        if not lg:
            return X["didnt_get"][lang]
        state["lang"] = lg
        put(lg)
        return None
    if nd.kind == "choice":
        if nose and nd.nose:
            put("no_se"); return None
        if not code:
            opts = options_for(nd, lang)
            if low.isdigit() and 1 <= int(low) <= len(nd.codes):
                code = nd.codes[int(low) - 1]
            else:
                for c, o in zip(nd.codes, opts):
                    if low and (o.lower().startswith(low) or low in o.lower()):
                        code = c; break
        if not code or code not in nd.codes:
            return X["didnt_get"][lang]
        if nd.id == "consent" and code == "more":
            return X["privacy_more"][lang]
        put(code)
        return None
    if nd.kind == "multi":
        idx = [int(x) for x in re.findall(r"\d+", text) if 1 <= int(x) <= len(nd.codes)]
        if not idx:
            return X["didnt_get"][lang]
        put([nd.codes[k - 1] for k in idx])
        return None
    if nd.kind in ("money", "number"):
        if nose and nd.nose:
            put("no_se"); return None
        v = parse_money(text) if nd.kind == "money" else parse_number(text)
        if v is None:
            return X["need_number"][lang]
        put(int(v) if nd.kind == "number" or v >= 100 else v)
        return None
    if nd.kind in ("text", "algo"):
        if code in ("skip", "no_se"):
            put(code); return None
        if nd.id == "self_years":
            nums = [parse_money(x) for x in re.findall(r"[\d.,]+\s*(?:k|m|אלף|mil)?", text)]
            put([v for v in nums if v and v > 1000] or text)
            return None
        put(text or code or "")
        return None
    if nd.kind == "docs":
        if code == "skip_test" and state.get("test"):
            put({"files": 0, "test_skip": True})
            return None
        if code == "done" or low in ("listo", "ya", "done", "סיימתי"):
            stage = "core" if nd.id == "docs_core" else "rest"
            n = sum(1 for d in state["docs"] if d["stage"] == stage)
            if n == 0 and nd.id == "docs_core":
                return X["docs_none"][lang]
            put({"files": n})
            if nd.id == "docs_core":
                state["waiting_extraction"] = True
                state["extract_requested"] = True
                events.append({"type": "extract", "files": [d for d in state["docs"] if d["stage"] == "core"]})
            return None
        return X["docs_none"][lang] if not state["docs"] else None
    return None


PRE_LABEL = {
    "age": {"es": "edad", "he": "גיל", "en": "age"},
    "net": {"es": "ingreso neto mensual", "he": "הכנסה נטו חודשית", "en": "monthly net income"},
    "seniority": {"es": "años en el trabajo", "he": "שנות ותק", "en": "years at the job"},
    "loans": {"es": "cuotas mensuales de otros préstamos", "he": "החזרים חודשיים של הלוואות אחרות", "en": "monthly payments on other loans"},
    "price": {"es": "precio de compra", "he": "מחיר הרכישה", "en": "purchase price"},
    "liens": {"es": "saldo de la hipoteca actual", "he": "יתרת המשכנתא הקיימת", "en": "current mortgage balance"},
    "equity": {"es": "capital propio", "he": "הון עצמי", "en": "equity"},
    "liquid": {"es": "ahorro líquido", "he": "חיסכון נזיל", "en": "liquid savings"},
}


def _num(v):
    try:
        return float(str(v).replace(",", "")) if v not in (None, "", "null") else None
    except ValueError:
        return None


def extraction_to_prefill(state, items):
    """items: lista de dicts devueltos por la lectura de cada documento -> {clave: {"value": ...}}"""
    from datetime import date
    a = state["a"]
    people = {}   # índice de titular -> datos
    hh = {"loans": [], "price": [], "liens": [], "savings": []}
    for it in items:
        if not isinstance(it, dict):
            continue
        idx = 1 if it.get("titular_principal") in (True, "true", None, "") else 2
        p = people.setdefault(idx, {"nets": [], "birth": None, "start": None, "annual": {}})
        t = it.get("tipo") or ""
        if it.get("fecha_nacimiento"):
            p["birth"] = it["fecha_nacimiento"]
        if t in ("payslip", "pension") and _num(it.get("neto_mensual")):
            p["nets"].append(_num(it["neto_mensual"]))
        if it.get("fecha_inicio_trabajo"):
            p["start"] = it["fecha_inicio_trabajo"]
        if t in ("shuma", "roeh") and _num(it.get("ingreso_anual")):
            p["annual"][str(it.get("anio") or len(p["annual"]))] = _num(it["ingreso_anual"])
        if t == "bank" and _num(it.get("cuotas_prestamos_mensuales")) is not None:
            hh["loans"].append(_num(it["cuotas_prestamos_mensuales"]))
        if _num(it.get("precio")):
            hh["price"].append(_num(it["precio"]))
        if _num(it.get("saldo_hipoteca")):
            hh["liens"].append(_num(it["saldo_hipoteca"]))
        if t == "savings" and _num(it.get("saldo_ahorros")):
            hh["savings"].append(_num(it["saldo_ahorros"]))
    out = {}
    today = date.today()
    for i, p in people.items():
        if p["birth"]:
            try:
                d, m, y = [int(x) for x in re.split(r"[/.-]", p["birth"])[:3]]
                out[f"age@{i}"] = {"value": today.year - y - ((today.month, today.day) < (m, d))}
            except Exception:
                pass
        if p["nets"]:
            out[f"net@{i}"] = {"value": round(sum(p["nets"]) / len(p["nets"]))}
        elif p["annual"]:
            last = sorted(p["annual"].items())[-1][1]
            out[f"net@{i}"] = {"value": round(last)}
        if p["start"]:
            try:
                y, m = [int(x) for x in p["start"].split("-")[:2]]
                out[f"seniority@{i}"] = {"value": max(0, round((today.year - y) + (today.month - m) / 12))}
            except Exception:
                pass
    if hh["loans"]:
        out["loans"] = {"value": round(max(hh["loans"]))}
    if hh["price"]:
        out["price"] = {"value": round(hh["price"][-1])}
    if hh["liens"]:
        out["liens"] = {"value": round(hh["liens"][-1])}
    if hh["savings"]:
        k = "equity" if A(a, "op") in BUY else "liquid"
        out[k] = {"value": round(sum(hh["savings"]))}
    for v in out.values():
        v["value"] = v["value"] if v["value"] else None
    return {k: v for k, v in out.items() if v["value"]}


def prefill(state, data):
    """Carga datos leídos de los documentos: {"net@1": {"value":..., "label": {"es":..}}, ...}"""
    for k, v in (data or {}).items():
        if k not in state["a"] and v and v.get("value"):
            v.setdefault("label", PRE_LABEL.get(k.split("@")[0], {}))
            state["pre"][k] = v
    return state


OP_LBL = {
    "buy_resale": {"es": "compra de vivienda de segunda mano", "he": "רכישת דירה יד שנייה", "en": "resale home purchase"},
    "buy_developer": {"es": "compra a constructora", "he": "רכישה מקבלן", "en": "purchase from a developer"},
    "dira_behanacha": {"es": "compra por דירה בהנחה", "he": "רכישה בדירה בהנחה", "en": "purchase via דירה בהנחה"},
    "self_build": {"es": "construcción en terreno propio", "he": "בנייה עצמית", "en": "self-build"},
    "refi": {"es": "refinanciación", "he": "מחזור משכנתא", "en": "refinancing"},
    "any_purpose": {"es": "préstamo para cualquier fin", "he": "הלוואה לכל מטרה", "en": "any-purpose loan"},
    "reverse": {"es": "hipoteca inversa", "he": "משכנתא הפוכה", "en": "reverse mortgage"},
    "bridge": {"es": "préstamo puente", "he": "הלוואת גישור", "en": "bridge loan"},
}
T_TXT = {
    "baja": {"es": "baja: te conviene una cuota estable y previsible", "he": "נמוכה: מתאים לך החזר יציב וצפוי", "en": "low: a stable, predictable payment suits you"},
    "media": {"es": "media: puedes aceptar algo de movimiento en la cuota a cambio de pagar menos", "he": "בינונית: אפשר לקבל תנודה מסוימת בהחזר תמורת עלות נמוכה יותר", "en": "medium: you can accept some movement in exchange for paying less"},
    "alta": {"es": "alta: tienes margen para aprovechar tramos variables", "he": "גבוהה: יש לך מרווח לנצל מסלולים משתנים", "en": "high: you have room to use variable tracks"},
}
F_TXT = {
    "baja": {"es": "baja: es probable que mantengas el préstamo muchos años", "he": "נמוכה: סביר שתחזיק/י בהלוואה שנים רבות", "en": "low: you'll likely keep the loan for many years"},
    "media": {"es": "media: puede que adelantes pagos o cambies algo en el camino", "he": "בינונית: ייתכן שתקדים/י תשלומים או תשנה/י משהו בדרך", "en": "medium: you may prepay or change something along the way"},
    "alta": {"es": "alta: es probable que adelantes pagos o cierres antes; te conviene poder salir sin costo", "he": "גבוהה: סביר שתקדים/י פירעון; חשוב לך לצאת בלי עמלה", "en": "high: you'll likely prepay or exit early; penalty-free exits matter"},
}


I_TXT = {
    "baja": {"es": "baja: mejor que tu deuda no esté atada a la inflación", "he": "נמוכה: עדיף שהחוב לא יהיה צמוד למדד", "en": "low: better if your debt isn't linked to inflation"},
    "media": {"es": "media: una parte chica atada a la inflación puede convenir si baja el costo", "he": "בינונית: חלק קטן צמוד למדד יכול להשתלם אם הוא מוזיל", "en": "medium: a small inflation-linked part can pay off if it lowers the cost"},
    "alta": {"es": "alta: puedes usar tramos atados a la inflación cuando conviene", "he": "גבוהה: אפשר להשתמש במסלולים צמודים כשמשתלם", "en": "high: you can use inflation-linked tracks when they pay off"},
}


def client_summary(state, prof):
    lang = state["lang"] or "es"
    a, s = state["a"], ctx(state)
    L = lambda es, he, en: {"es": es, "he": he, "en": en}[lang]
    lines = [L("*Tu análisis, {n}*", "*הניתוח שלך, {n}*", "*Your analysis, {n}*").format(n=A(a, "name") or "")]
    lines.append("")
    lines.append(L("*Lo que nos contaste*", "*מה שסיפרת לנו*", "*What you told us*"))
    lines.append("• " + L("Operación", "עסקה", "Transaction") + ": " + OP_LBL.get(A(a, "op"), {}).get(lang, ""))
    if num(A(a, "price")):
        lines.append("• " + L("Precio", "מחיר", "Price") + f": {fmt(A(a, 'price'))} ₪")
    if num(A(a, "value")):
        lines.append("• " + L("Valor de la propiedad", "שווי הנכס", "Property value") + f": {fmt(A(a, 'value'))} ₪")
    lines.append("• " + L("Titulares", "לווים", "Borrowers") + f": {s['n']}")
    if prof.get("income"):
        lines.append("• " + L("Ingreso neto del hogar", "הכנסה נטו של משק הבית", "Household net income") + f": {fmt(prof['income'])} ₪")
    other = num(A(a, "loans")) + num(A(a, "fixed"))
    lines.append("• " + L("Otros compromisos mensuales", "התחייבויות חודשיות אחרות", "Other monthly commitments") + f": {fmt(other)} ₪")
    if num(A(a, "equity")):
        lines.append("• " + L("Capital propio", "הון עצמי", "Equity") + f": {fmt(A(a, 'equity'))} ₪")
    if A(a, "op") == "reverse":
        ages = [v for v in s["_all"]("age") if v]
        young = min(ages) if ages else 0
        amt = reverse_amount(state)
        lines.append("")
        lines.append(L("*Tu hipoteca inversa*", "*המשכנתא ההפוכה שלך*", "*Your reverse mortgage*"))
        if amt:
            lines.append("• " + L("Monto estimado que podrías recibir", "סכום משוער שתוכלו לקבל", "Estimated amount you could receive") +
                         f": ~{fmt(amt)} ₪ ({round(reverse_ltv(young) * 100)}% " + L("del valor, según la edad del titular más joven", "מהשווי, לפי גיל הלווה הצעיר", "of the value, based on the youngest borrower's age") + ")")
        else:
            lines.append("• " + L("La hipoteca inversa es para mayores de 60: con las edades que nos diste no aplica todavía.",
                                  "משכנתא הפוכה מיועדת לבני 60 ומעלה: לפי הגילים שמסרתם היא עדיין לא רלוונטית.",
                                  "Reverse mortgages are for people over 60: with the ages you gave, it doesn't apply yet."))
        lines.append("• " + L("No hay cuota mensual: los intereses se suman a la deuda y todo se paga al vender la propiedad o desde la herencia.",
                              "אין החזר חודשי: הריבית מצטרפת לחוב, והכול נפרע במכירת הנכס או מהעיזבון.",
                              "There's no monthly payment: interest is added to the debt, and everything is repaid when the property is sold or from the estate."))
        lines.append("• " + L("Se puede recibir todo junto, en pagos mensuales o combinado. Yeoshua compara las ofertas de los bancos y aseguradoras que lo ofrecen.",
                              "אפשר לקבל הכול בבת אחת, בתשלומים חודשיים או בשילוב. יהושע ישווה בין ההצעות של הבנקים וחברות הביטוח שמציעים את זה.",
                              "You can receive it all at once, monthly, or a mix. Yeoshua compares offers from the banks and insurers that provide it."))
        lines.append("")
        lines.append(L("Yeoshua te contacta dentro de las próximas 24-48 horas.", "יהושע ייצור איתך קשר תוך 24-48 שעות.",
                       "Yeoshua will contact you within 24-48 hours."))
        return "\n".join(lines)
    br = prof.get("bridge")
    if br:
        lines.append("")
        lines.append(L("*Tu préstamo puente*", "*הלוואת הגישור שלך*", "*Your bridge loan*"))
        lines.append("• " + L("Monto", "סכום", "Amount") + f": ~{fmt(prof['loan'])} ₪")
        lines.append("• " + L("Pagas solo intereses mientras vendes la otra propiedad: unos {m} ₪ por mes (tasa estimada ~{r}%).",
                              "משלמים רק ריבית עד שמוכרים את הנכס השני: כ-{m} ₪ בחודש (ריבית משוערת כ-{r}%).",
                              "You pay interest only until you sell the other property: about {m} ₪ a month (estimated rate ~{r}%).").format(
            m=fmt(br["monthly_interest"]), r=str(br["rate"]).replace(".", "," if lang == "es" else ".")))
        lines.append("• " + L("Plazo estimado: {n} meses. Con la venta devuelves el capital de una vez.",
                              "תקופה משוערת: {n} חודשים. עם המכירה מחזירים את הקרן בבת אחת.",
                              "Estimated period: {n} months. When you sell, you repay the principal in one go.").format(n=br["months"]))
        lines.append("• " + L("Intereses totales estimados en ese plazo: ~{t} ₪.", "סך הריבית המשוער בתקופה הזו: כ-{t} ₪.",
                              "Estimated total interest over that period: ~{t} ₪.").format(t=fmt(br["total_interest"])))
        lines.append("• " + L("Si después de vender queda una parte como hipoteca normal, Yeoshua arma el mix de esa parte en la llamada.",
                              "אם אחרי המכירה נשאר חלק כמשכנתא רגילה, יהושע יבנה את התמהיל שלו בשיחה.",
                              "If part of it stays as a regular mortgage after the sale, Yeoshua will build that part's mix on the call."))
        lines.append("")
        if prof.get("flags"):
            lines.append(L("Hay {k} punto(s) que conviene revisar juntos en la llamada.", "יש {k} נקודות שכדאי לעבור עליהן יחד בשיחה.",
                           "There are {k} point(s) worth reviewing together on the call.").format(k=len(prof["flags"])))
        lines.append(L("Yeoshua te contacta dentro de las próximas 24-48 horas.", "יהושע ייצור איתך קשר תוך 24-48 שעות.",
                       "Yeoshua will contact you within 24-48 hours."))
        return "\n".join(lines)
    if prof.get("loan"):
        lines.append("• " + L("Préstamo estimado", "הלוואה משוערת", "Estimated loan") + f": ~{fmt(prof['loan'])} ₪ · {prof.get('years')} " + X["years_unit"][lang])
    lines.append("")
    lines.append(L("*Tu perfil*", "*הפרופיל שלך*", "*Your profile*"))
    if prof.get("T_band"):
        lines.append("• " + L("Tolerancia a cambios en la cuota", "סבילות לשינויים בהחזר", "Tolerance to payment changes") + ": " + T_TXT[prof["T_band"]][lang])
        lines.append("• " + L("Flexibilidad", "גמישות", "Flexibility") + ": " + F_TXT[prof["F_band"]][lang])
        lines.append("• " + L("Tolerancia a la inflación", "סבילות לאינפלציה", "Inflation tolerance") + ": " +
                     I_TXT[prof.get("I_band") or ("baja" if prof.get("I_intolerant") else "media")][lang])
    mix = prof.get("mix") or {}
    if mix:
        names = {"klatz": L("Tasa fija sin indexar (קל\"צ)", "קבועה לא צמודה (קל\"צ)", "Fixed, unindexed (קל\"צ)"),
                 "prime": L("פריים", "פריים", "Prime (פריים)"),
                 "var5": L("Variable cada 5 años sin indexar", "משתנה כל 5 לא צמודה", "Variable every 5 years, unindexed"),
                 "katz": L("Tasa fija indexada (ק\"צ)", "קבועה צמודה (ק\"צ)", "Fixed, CPI-indexed (ק\"צ)")}
        lines.append("")
        lines.append(L("*Tu mix teórico ideal*", "*התמהיל התיאורטי האידיאלי שלך*", "*Your theoretical ideal mix*"))
        for k in ("klatz", "katz", "prime", "var5"):
            if mix.get(k):
                lines.append(f"• {round(mix[k] * 100)}% {names[k]}")
        ev = (prof.get("opt") or {}).get("evaluated")
        if ev:
            lines.append(L("Este mix está armado según tu perfil: cuánto riesgo toleras, tu horizonte, y escenarios de inflación y de suba de tasas.",
                           "התמהיל הזה בנוי לפי הפרופיל שלך: רמת הסיכון שנוחה לך, טווח הזמן, ותרחישי אינפלציה ועליית ריבית.",
                           "This mix is built around your profile: your risk tolerance, time horizon, and inflation and rate-rise scenarios."))
        if prof.get("payment"):
            lines.append(L("Cuota inicial estimada", "החזר התחלתי משוער", "Estimated starting payment") + f": ~{fmt(prof['payment'])} ₪")
        if mix.get("klatz", 0) + mix.get("katz", 0) >= 0.5:
            lines.append(L("Ojo: los tramos de tasa fija tienen comisión si los cancelas antes de tiempo y las tasas bajaron. Yeoshua te explica en la llamada cuánto podría ser en tu caso.",
                           "שימו לב: במסלולים בריבית קבועה יש עמלת פירעון מוקדם אם סוגרים אותם לפני הזמן והריבית ירדה. יהושע יסביר בשיחה כמה זה יכול להיות אצלכם.",
                           "Note: fixed-rate tracks carry an early-repayment fee if you close them early and rates have dropped. Yeoshua will explain on the call how much it could be in your case."))
    h = prof.get("ltv_hint")
    if h:
        lines.append("")
        lines.append(L("*Una oportunidad*", "*הזדמנות*", "*An opportunity*"))
        lines.append(L("Hoy financias el {l}% del valor. Con {e} ₪ más de capital propio bajas al {t}%, donde los bancos cobran menos tasa: el ahorro estimado es de ~{s} ₪ en intereses.",
                       "כרגע אחוז המימון שלך {l}%. עם עוד {e} ₪ הון עצמי תרד/י ל-{t}%, מדרגה שבה הבנקים גובים ריבית נמוכה יותר: חיסכון משוער של כ-{s} ₪ בריבית.",
                       "You're financing {l}% of the value. With {e} ₪ more equity you'd drop to {t}%, where banks charge less: estimated interest saving ~{s} ₪.").format(
            l=round(h["ltv"] * 100, 1), e=fmt(h["extra_equity"]), t=int(h["threshold"] * 100), s=fmt(h["saving_total"])))
    lines.append("")
    lines.append(L("Este mix es teórico: en la llamada Yeoshua lo ajusta con las ofertas reales de los bancos y te explica el porqué de cada decisión.",
                   "התמהיל תיאורטי: בשיחה יהושע יתאים אותו להצעות האמיתיות של הבנקים ויסביר כל החלטה.",
                   "This mix is theoretical: on the call Yeoshua will fine-tune it with real bank offers and explain each decision."))
    if prof.get("flags"):
        lines.append(L("Hay {k} punto(s) que conviene revisar juntos en la llamada.", "יש {k} נקודות שכדאי לעבור עליהן יחד בשיחה.",
                       "There are {k} point(s) worth reviewing together on the call.").format(k=len(prof["flags"])))
    lines.append(L("Yeoshua te contacta dentro de las próximas 24-48 horas.", "יהושע ייצור איתך קשר תוך 24-48 שעות.",
                   "Yeoshua will contact you within 24-48 hours."))
    return "\n".join(lines)


def finish(state, events):
    lang = state["lang"] or "es"
    a = state["a"]
    try:
        prof = profile(state)
    except Exception as e:      # el resumen no puede romper el cierre
        prof = {"error": str(e)}
    try:
        prof["problems"] = diagnostics(state, prof)
    except Exception as e:
        prof["problems"] = [{"title": "No se pudo armar el diagnóstico", "detail": str(e), "steps": []}]
    state["profile"] = prof
    try:
        q = client_summary(state, prof)
    except Exception:
        q, _ = tx("P12.3", lang, nombre=A(a, "name") or "", resumen="")
    state["done"] = True
    state["pending"] = None
    a["summary"] = True
    state["finished"] = int(time.time())
    events.append({"type": "done", "profile": prof, "answers": a,
                   "minutes": round((state["finished"] - state["started"]) / 60)})
    return [wa_text(q), contract_offer(lang)]
