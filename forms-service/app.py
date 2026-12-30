"""
Servicio de relleno de formularios bancarios – Spritzer Mashkanta.

POST /fill            JSON {"form": "leumi_hasmaja", "c1_name": ..., ...}  -> PDF
POST /fill/{form}     JSON con los datos                                     -> PDF
POST /stage/{job}     multipart "file" (uno por llamada): guarda un adjunto para el envío {job}
POST /send/{job}      JSON {"to","cc","subject","body_html"} -> manda el mail (API de Zoho Mail, o SMTP si está configurado) con los adjuntos del job
GET  /zoho/setup?code=XXX   canjea el código de la consola de Zoho por un refresh token (una sola vez; se muestra para copiarlo en Render)
POST /pack            JSON {"banks": ["leumi", ...], "lang": "he|es|en", "date": "...", ...datos} -> un solo PDF
                      con carátula + todos los formularios (banks vacío = bancos por defecto)
GET  /forms           lista de formularios y bancos
GET  /preview/{form}  PDF de prueba con datos ficticios (para revisar en el navegador)
GET  /health

Autenticación: header  X-Api-Key: <FORMS_KEY>  (variable de entorno en Render).
Si FORMS_KEY no está definida, el servicio acepta cualquier llamada (solo para pruebas).
"""
import os, re, uuid, smtplib, ssl, shutil, json, urllib.request, urllib.parse, time, threading
from email.message import EmailMessage
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, File
from fastapi.responses import JSONResponse
import fill

app = FastAPI(title="Spritzer Mashkanta · formularios", docs_url=None, redoc_url=None)
KEY = os.environ.get("FORMS_KEY", "")

DEMO = {
    "c1_name": "ישראל ישראלי", "c1_id": "012345678", "c1_phone": "050-1234567",
    "c1_email": "israel@example.com", "c1_address": "הרצל 1, תל אביב",
    "c2_name": "ישראלה ישראלי", "c2_id": "087654321", "c2_phone": "052-7654321",
    "c2_email": "israela@example.com", "c2_address": "הרצל 1, תל אביב",
}


def _check(req: Request):
    if KEY and req.headers.get("x-api-key", "") != KEY:
        raise HTTPException(status_code=401, detail="clave inválida")


@app.get("/health")
def health():
    return {"ok": True, "forms": len(fill.SPEC)}


@app.get("/forms")
def forms():
    return {"forms": list(fill.SPEC.keys()), "banks": fill.BANKS}


def _pdf(form: str, data: dict) -> Response:
    try:
        pdf = fill.fill(form, data)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{form}.pdf"'})


@app.post("/fill")
async def fill_body(req: Request):
    _check(req)
    data = await req.json()
    form = data.pop("form", None)
    if not form:
        raise HTTPException(status_code=400, detail="falta 'form'")
    return _pdf(form, data)


@app.post("/fill/{form}")
async def fill_path(form: str, req: Request):
    _check(req)
    data = await req.json()
    return _pdf(form, data)


@app.post("/pack")
async def pack_body(req: Request):
    _check(req)
    data = await req.json()
    banks = data.pop("banks", None) or []
    if isinstance(banks, str):
        banks = [b.strip() for b in banks.replace(";", ",").replace(" ", ",").split(",") if b.strip()]
    lang = data.pop("lang", "he") or "he"
    date = data.pop("date", "") or ""
    two = bool((data.get("c2_name") or "").strip())
    pdf = fill.pack(banks, data, lang, date)
    adv_pages = ",".join(str(p) for (p, _, _, _) in fill.advisor_guide(banks, two))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="pack.pdf"',
                             "X-Advisor-Pages": adv_pages})


@app.post("/pack_sign")
async def pack_sign(req: Request):
    """Como /pack pero para firma digital en Zoho Sign: etiquetas de firma en vez de marcas rojas.
    Devuelve JSON {pdf_b64, actions, request_name, two}. Firmantes: titular(es) y después el asesor."""
    _check(req)
    import base64
    data = await req.json()
    banks = data.pop("banks", None) or []
    if isinstance(banks, str):
        banks = [b.strip() for b in banks.replace(";", ",").replace(" ", ",").split(",") if b.strip()]
    lang = data.pop("lang", "he") or "he"
    date = data.pop("date", "") or ""
    data = {k: (v if isinstance(v, str) else str(v or "")) for k, v in data.items()}
    two = bool((data.get("c2_name") or "").strip())
    pdf = fill.pack(banks, data, lang, date, digital=True)
    # firma embebida: Zoho no manda mails, cada firmante recibe su link por WhatsApp
    # los clientes firman en paralelo (orden 1) con su link de WhatsApp; el asesor firma último (orden 2) y Zoho
    # le manda el mail a su casilla recién cuando firmaron todos los clientes (no embebido)
    acts = [{"recipient_name": data.get("c1_name", ""), "recipient_email": data.get("c1_email", ""), "action_type": "SIGN",
             "signing_order": 1, "is_embedded": True}]
    if two:
        acts.append({"recipient_name": data.get("c2_name", ""), "recipient_email": data.get("c2_email") or data.get("c1_email", ""),
                     "action_type": "SIGN", "signing_order": 1, "is_embedded": True})
    acts.append({"recipient_name": fill.ADVISOR["adv_name"], "recipient_email": fill.ADVISOR["adv_email"], "action_type": "SIGN",
                 "signing_order": 2})
    names = data.get("c1_name", "") + (" ו" + data.get("c2_name", "") if two else "")
    return {"pdf_b64": base64.b64encode(pdf).decode(), "actions": acts, "two": two,
            "request_name": f"טפסי הרשאה לבנקים – {names}", "file_name": f"Formularios_bancos_{data.get('c1_phone', '')}.pdf"}


@app.post("/split")
async def split(req: Request, file: UploadFile = File(...)):
    """Separa el pack firmado en un PDF por banco. Form: file, banks, two (1/0). Devuelve {files: [{name, b64}]}."""
    _check(req)
    import base64
    f = await req.form()
    banks = [b for b in (f.get("banks") or "").replace(";", ",").replace(" ", ",").split(",") if b]
    two = str(f.get("two") or "").lower() in ("1", "true", "yes", "si")
    parts = fill.split_signed(await file.read(), banks, two)
    return {"files": [{"name": n, "b64": base64.b64encode(b).decode()} for n, b in parts], "n": len(parts)}


@app.get("/preview/{form}")
def preview(form: str, req: Request):
    _check(req)
    return _pdf(form, DEMO)


@app.exception_handler(Exception)
async def on_error(_, exc):
    return JSONResponse(status_code=500, content={"error": str(exc)})


# ---------------------------------------------------------------- ENVÍO A BANCOS (SMTP Zoho)
STAGE = "/tmp/stage"
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.zoho.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER = os.environ.get("SMTP_USER", "yeoshua@spritzer-mashkanta.com")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
SMTP_FROM_NAME = os.environ.get("SMTP_FROM_NAME", "יהושע שפריצר ששון")


def _jobdir(job: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,64}", job or ""):
        raise HTTPException(status_code=400, detail="job inválido")
    d = os.path.join(STAGE, job)
    os.makedirs(d, exist_ok=True)
    return d


@app.post("/stage/{job}")
async def stage(job: str, req: Request, file: UploadFile = File(...)):
    _check(req)
    d = _jobdir(job)
    name = re.sub(r"[^\w.\-\u0590-\u05FF ]", "_", file.filename or "adjunto")
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"ok": True, "job": job, "file": name, "size": os.path.getsize(path), "files": sorted(os.listdir(d))}


# --- Zoho Mail API (plan gratuito: sin SMTP) ---
ZOHO_ACCOUNTS = os.environ.get("ZOHO_ACCOUNTS_URL", "https://accounts.zoho.com")
ZOHO_API = os.environ.get("ZOHO_API_URL", "https://mail.zoho.com")
ZOHO_CLIENT_ID = os.environ.get("ZOHO_CLIENT_ID", "")
ZOHO_CLIENT_SECRET = os.environ.get("ZOHO_CLIENT_SECRET", "")
ZOHO_REFRESH_TOKEN = os.environ.get("ZOHO_REFRESH_TOKEN", "")
ZOHO_ACCOUNT_ID = os.environ.get("ZOHO_ACCOUNT_ID", "")
_zoho_cache = {"token": "", "exp": 0}


def _post_form(url: str, fields: dict) -> dict:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def _zoho_token() -> str:
    if _zoho_cache["token"] and _zoho_cache["exp"] > time.time() + 60:
        return _zoho_cache["token"]
    if not (ZOHO_CLIENT_ID and ZOHO_CLIENT_SECRET and ZOHO_REFRESH_TOKEN):
        raise HTTPException(status_code=500, detail="Zoho no configurado (ZOHO_CLIENT_ID / ZOHO_CLIENT_SECRET / ZOHO_REFRESH_TOKEN)")
    j = _post_form(f"{ZOHO_ACCOUNTS}/oauth/v2/token", {"refresh_token": ZOHO_REFRESH_TOKEN, "client_id": ZOHO_CLIENT_ID,
                                                       "client_secret": ZOHO_CLIENT_SECRET, "grant_type": "refresh_token"})
    if "access_token" not in j:
        raise HTTPException(status_code=502, detail=f"Zoho token: {j}")
    _zoho_cache.update(token=j["access_token"], exp=time.time() + int(j.get("expires_in", 3600)))
    return j["access_token"]


def _zoho_req(method: str, path: str, body: bytes = None, headers: dict = None) -> dict:
    h = {"Authorization": f"Zoho-oauthtoken {_zoho_token()}"}
    h.update(headers or {})
    req = urllib.request.Request(f"{ZOHO_API}{path}", data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Zoho {method} {path}: {e.code} {e.read().decode()[:300]}")


def _zoho_account_id() -> str:
    global ZOHO_ACCOUNT_ID
    if ZOHO_ACCOUNT_ID:
        return ZOHO_ACCOUNT_ID
    j = _zoho_req("GET", "/api/accounts")
    ZOHO_ACCOUNT_ID = str(j["data"][0]["accountId"])
    return ZOHO_ACCOUNT_ID


def _zoho_upload(acc: str, name: str, content: bytes) -> dict:
    boundary = "----forms" + uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"attach\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    j = _zoho_req("POST", f"/api/accounts/{acc}/messages/attachments?uploadType=multipart", body,
                  {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    d = j.get("data")
    d = d[0] if isinstance(d, list) else d
    return {"storeName": d["storeName"], "attachmentPath": d["attachmentPath"], "attachmentName": d["attachmentName"]}


@app.get("/zoho/setup")
def zoho_setup(code: str = ""):
    """Canje único del código generado en api-console.zoho.com (Self Client) por un refresh token."""
    if ZOHO_REFRESH_TOKEN:
        return {"ok": False, "detail": "ZOHO_REFRESH_TOKEN ya está configurado"}
    if not (ZOHO_CLIENT_ID and ZOHO_CLIENT_SECRET):
        return {"ok": False, "detail": "faltan ZOHO_CLIENT_ID / ZOHO_CLIENT_SECRET en Render"}
    if not code:
        return {"ok": False, "detail": "falta ?code=..."}
    j = _post_form(f"{ZOHO_ACCOUNTS}/oauth/v2/token", {"code": code, "client_id": ZOHO_CLIENT_ID, "client_secret": ZOHO_CLIENT_SECRET,
                                                       "grant_type": "authorization_code"})
    if "refresh_token" not in j:
        return {"ok": False, "detail": j}
    return {"ok": True, "ZOHO_REFRESH_TOKEN": j["refresh_token"], "siguiente": "copiá este valor en Render → Environment → ZOHO_REFRESH_TOKEN y guardá"}


@app.post("/send/{job}")
async def send(job: str, req: Request):
    _check(req)
    data = await req.json()
    d = _jobdir(job)
    files = sorted(os.listdir(d))
    if not files and not data.get("allow_empty"):
        raise HTTPException(status_code=400, detail="sin adjuntos")
    to = data["to"]; cc = data.get("cc") or ""; subject = data.get("subject", ""); html = data.get("body_html", "")
    if ZOHO_REFRESH_TOKEN:
        acc = _zoho_account_id()
        atts = []
        for name in files:
            with open(os.path.join(d, name), "rb") as f:
                atts.append(_zoho_upload(acc, name, f.read()))
        payload = {"fromAddress": f"{SMTP_FROM_NAME} <{SMTP_USER}>", "toAddress": to, "subject": subject,
                   "content": html, "mailFormat": "html", "encoding": "UTF-8", "attachments": atts}
        if cc:
            payload["ccAddress"] = cc
        j = _zoho_req("POST", f"/api/accounts/{acc}/messages", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        shutil.rmtree(d, ignore_errors=True)
        return {"ok": True, "via": "zoho-api", "sent_to": to, "attachments": files, "messageId": (j.get("data") or {}).get("messageId")}
    if not SMTP_PASS:
        raise HTTPException(status_code=500, detail="ni Zoho API ni SMTP configurados")
    msg = EmailMessage()
    msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg.set_content(re.sub(r"<[^>]+>", "", html))
    msg.add_alternative(html, subtype="html")
    for name in files:
        p = os.path.join(d, name)
        ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
        maintype, subtype = {"pdf": ("application", "pdf"), "jpg": ("image", "jpeg"), "jpeg": ("image", "jpeg"),
                             "png": ("image", "png")}.get(ext, ("application", "octet-stream"))
        with open(p, "rb") as f:
            msg.add_attachment(f.read(), maintype=maintype, subtype=subtype, filename=name)
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=60) as smtp:
        smtp.login(SMTP_USER, SMTP_PASS)
        smtp.send_message(msg)
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True, "via": "smtp", "sent_to": to, "attachments": files}


# ------------------------------------------------------------------ bot del cuestionario
import engine as bot_engine


CONTRACT_HOOK = os.environ.get("CONTRACT_HOOK", "https://hook.eu1.make.com/12clifysqwgwnaddc3onr6mcnu5u3zd9")


def _post_hook(payload):
    """Manda contrato/avisos al escenario 6 de Make sin demorar la respuesta del bot."""
    import threading, urllib.request

    def go():
        try:
            req = urllib.request.Request(CONTRACT_HOOK, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:  # el aviso no puede romper el bot
            print("hook error:", e)
    threading.Thread(target=go, daemon=True).start()


# ------------------------------------------------------------------ filtro de WhatsApp (Meta → Make)
# Meta manda a esta URL todos los eventos: mensajes reales y avisos de estado (enviado/entregado/leído).
# A Make solo pasan los mensajes reales y los avisos de error: los demás gastaban créditos sin hacer nada.
WA_MAKE_HOOK = os.environ.get("WA_MAKE_HOOK", "https://hook.eu1.make.com/fh6wa4jepf1ao0qsmozl9ido5g9ajdgv")


@app.get("/wa")
def wa_verify(req: Request):
    q = req.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.challenge"):
        want = os.environ.get("WA_VERIFY_TOKEN", "")
        if want and q.get("hub.verify_token") != want:
            raise HTTPException(403, "token")
        return Response(content=q.get("hub.challenge"), media_type="text/plain")
    return {"ok": True}


def _wa_filter(body: dict):
    """Devuelve el evento a reenviar (solo mensajes y estados 'failed'), o None si no hay nada útil."""
    keep = False
    for entry in body.get("entry") or []:
        for ch in entry.get("changes") or []:
            v = ch.get("value") or {}
            if v.get("messages"):
                keep = True
            sts = [s for s in (v.get("statuses") or []) if s.get("status") == "failed"]
            if "statuses" in v:
                v["statuses"] = sts
                if sts:
                    keep = True
    return body if keep else None


@app.post("/wa")
async def wa_in(req: Request):
    """Contesta 200 enseguida (si Meta espera más de unos segundos, reintenta y el bot contesta dos veces)
    y reenvía a Make en segundo plano, una sola vez por mensaje."""
    raw = await req.body()
    try:
        body = json.loads(raw or b"{}")
    except Exception:
        return {"ok": True, "skip": "json"}
    fwd = _wa_filter(body)
    if fwd is None:
        return {"ok": True, "skip": "status"}
    ids = [m.get("id") for e in fwd.get("entry") or [] for c in e.get("changes") or []
           for m in ((c.get("value") or {}).get("messages") or []) if m.get("id")]
    if ids and all(i in _WA_SEEN for i in ids):
        return {"ok": True, "skip": "dup"}
    for i in ids:
        _WA_SEEN[i] = time.time()
    if len(_WA_SEEN) > 2000:
        for k in sorted(_WA_SEEN, key=_WA_SEEN.get)[:1000]:
            _WA_SEEN.pop(k, None)
    threading.Thread(target=_wa_forward, args=(fwd,), daemon=True).start()
    return {"ok": True}


_WA_SEEN = {}


def _wa_forward(fwd):
    data = json.dumps(fwd).encode()
    for intento in range(3):
        try:
            r = urllib.request.Request(WA_MAKE_HOOK, data=data, headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(r, timeout=90).read()
            return
        except Exception as e:
            print("wa forward error:", intento, e)
            if "timed out" in str(e):
                return          # Make lo recibió y sigue procesando: no reenviar
            time.sleep(5)


@app.post("/bot")
async def bot_step(req: Request):
    """Form fields: phone, state (JSON o vacío), text, reply_id, media_id, mime, filename.
    Devuelve: state_json, messages (lista de strings JSON listos para POST /messages), events_json, done,
    notify (texto para Yeoshua o vacío), result_json (perfil al terminar)."""
    _check(req)
    f = await req.form()
    phone = (f.get("phone") or "").strip()
    raw = f.get("state") or ""
    try:
        state = json.loads(raw) if raw.strip() else None
    except ValueError:
        state = None
    state = state or bot_engine.new_state(phone)
    msg = {"text": f.get("text") or "", "reply_id": f.get("reply_id") or ""}
    if f.get("media_id"):
        msg["media"] = [{"id": f.get("media_id"), "mime": f.get("mime") or "", "name": f.get("filename") or ""}]
    state, out = bot_engine.step(state, msg)
    msgs = []
    for m in out["messages"]:
        dest = {"to": phone} if phone.isdigit() else {"recipient": phone}
        body = {"messaging_product": "whatsapp", "recipient_type": "individual", **dest, **m}
        msgs.append(json.dumps(body, ensure_ascii=False))
    notify, result, s1, report_b64 = "", "", "", ""
    for ev in out["events"]:
        if ev["type"] == "done":
            p = ev.get("profile") or {}
            a = ev.get("answers") or {}
            mx = p.get("max") or {}
            g = lambda k: a.get(k, "")
            notify = "\n".join([
                f"✅ Cuestionario completo: {g('name')} ({phone}) · {ev.get('minutes')} min",
                f"Operación: {g('op')} · etapa {g('stage')} · precio {g('price') or g('value')} · préstamo ~{p.get('loan')} a {p.get('years')} años",
                f"Tope: {mx.get('max')} (limita {mx.get('limited_by')}; LTV {mx.get('ltv')} {mx.get('ltv_reason')}; por valor {mx.get('by_value')}, por ingreso {mx.get('by_income')}, cuota máx {mx.get('max_payment')})",
                f"Capital: declarado {mx.get('equity_declared')} · necesario {mx.get('equity_needed')} · faltan {mx.get('equity_gap')}",
                f"Ingreso neto {p.get('income')} · otras cuotas {g('loans')} + {g('fixed')} · gastos {g('expenses')} · líquido {g('liquid')} ({p.get('cushion_months')} meses)",
                f"Horizonte {g('horizon')} · plata esperada {g('em_amount')} {g('em_cert')} {g('em_when')} · prepago {g('prepay')} · baja de ingresos {g('inc_drop')} {g('drop_amt')} {g('drop_kind')}",
                f"P10.1 {g('p10_1')} · P10.2 {g('p10_2')} · P10.3 {g('p10_3')} · cómoda {g('pay_comf')} / máx {g('pay_max')}",
                f"T {p.get('T')} ({p.get('T_band')}) · F {p.get('F')} ({p.get('F_band')}) · {'NO tolera' if p.get('I_intolerant') else 'tolera'} inflación",
                f"Mix: {p.get('mix')} · cuota ~{p.get('payment')} · estrés esperable {p.get('stress_expected')} / duro {p.get('stress_hard')}",
                f"Notas: {'; '.join(p.get('notes') or []) or '-'}",
                f"Alertas: {'; '.join(p.get('flags') or []) or 'ninguna'}",
                "(El cliente recibió su análisis con el mix teórico, sin puntajes ni alertas.)"])
            result = json.dumps({"phone": phone, "answers": a, "profile": p}, ensure_ascii=False)
            s1 = _s1_contract(phone, a, p)
            try:
                import base64, report
                report_b64 = base64.b64encode(report.build(state, phone)).decode()
            except Exception as e:  # el informe no puede frenar el cierre
                report_b64 = ""
                notify += f"\n(No se pudo generar el PDF: {e})"
    alert, contract_b64, contract_json, contract_name = "", "", "", ""
    for ev in out["events"]:
        if ev["type"] == "done":
            p, a = ev.get("profile") or {}, ev.get("answers") or {}
            alert += ("🧪 PRUEBA · " if state.get("test") else "") + (f"📋 Cuestionario completo: {a.get('name') or ''} ({phone}) · {a.get('op') or a.get('need') or ''} · "
                      f"préstamo ~{p.get('loan')} a {p.get('years')} años · cuota ~{p.get('payment')} · "
                      f"{len(p.get('problems') or p.get('flags') or [])} problema(s) para revisar. El informe PDF queda en su carpeta de Drive.\n")
            try:
                lk = bot_engine.calc_link(state, p)
                if lk:
                    alert += f"🧮 Calculadora con sus datos: {lk}\n"
            except Exception:
                pass
        if ev["type"] == "note" and state.get("done"):
            alert += f"💬 {state['a'].get('name') or ''} ({phone}): {ev.get('text')}\n"
        if ev["type"] == "contract":
            d = ev["data"]
            try:
                import base64, contract
                contract_b64 = base64.b64encode(contract.build(d)).decode()
                contract_name = f"Contrato_{d['borrowers'][0]['name'].replace(' ', '_')}_{phone}.pdf"
                contract_json = json.dumps({"a": [{"recipient_email": b["email"], "recipient_name": b["name"], "action_type": "SIGN",
                                             "signing_order": i, "is_embedded": True} for i, b in enumerate(d["borrowers"], 1)]},
                                           ensure_ascii=False)
                alert += (f"📝 Contrato enviado a firmar: {' y '.join(b['name'] for b in d['borrowers'])} ({phone}) · "
                          f"{d['op']} · honorarios {d['fee']} ₪ ({d['fee_detail']}). Te aviso cuando firme.\n")
            except Exception as e:
                alert += f"⚠️ No se pudo generar el contrato de {phone}: {e}\n"
    if alert or contract_b64:
        _post_hook({"key": os.environ.get("FORMS_KEY", ""), "phone": phone, "lang": state.get("lang") or "es",
                    "name": (contract_name or "").replace(".pdf", ""), "alert": alert.strip(), "contract_b64": contract_b64,
                    "contract_name": contract_name, "actions": json.loads(contract_json)["a"] if contract_json else [],
                    "borrowers": [{k: b.get(k, "") for k in ("name", "tz", "email", "address", "phone")}
                                  for b in ((state.get("k") or {}).get("b") or [])] if contract_b64 else []})
    return {"lang": state.get("lang") or "es", "alert": alert.strip(), "contract_b64": contract_b64, "contract_name": contract_name, "contract_json": contract_json,
            "report_b64": report_b64, "report_name": f"Informe_{(state['a'].get('name') or 'cliente').replace(' ', '_')}_{phone}.pdf" if report_b64 else "",
            "extract": any(e["type"] == "extract" for e in out["events"]), "s1_json": s1 if notify else "","state_json": json.dumps(state, ensure_ascii=False), "messages": msgs, "n": len(msgs),
            "events_json": json.dumps(out["events"], ensure_ascii=False), "done": bool(out.get("done")),
            "notify": notify, "result_json": result}


def _s1_contract(phone, a, p):
    """Traduce las respuestas del bot v2 al contrato viejo de S1 (crea el expediente)."""
    op = a.get("op") or ""
    num = lambda v: v if isinstance(v, (int, float)) else ""
    n = 2 if a.get("buyers") == "couple" or a.get("registered") == "couple" else int(a.get("n") or 1)
    typ = "refi" if op in ("refi", "any_purpose", "reverse") else (
        "mejoradores" if a.get("will_sell") in ("sold", "will_sell") or op == "bridge" else (
            "inversion" if a.get("owns_other") == "full" and a.get("will_sell") == "keep" else "primera"))
    kind = "refi" if typ == "refi" else ("nueva" if op in ("buy_developer", "dira_behanacha", "self_build") else "segunda_mano")
    inc = {"salaried": "salaried", "both": "self", "self": "self", "pension": "pension", "foreign": "foreign"}
    c = {"event": "cuestionario", "phone": phone, "name": a.get("name", ""), "lang": a.get("lang", "es"),
         "type": typ, "kind": kind, "op_v2": op, "price": num(a.get("price")) or num(a.get("value")), "city": "",
         "refiBalance": num(a.get("liens")), "resident": "no" if any(a.get(f"status@{i}") == "nonres" for i in range(1, n + 1)) else "si",
         "oleh": "si" if any(a.get(f"status@{i}") == "oleh" for i in range(1, n + 1)) else "no",
         "equity": num(a.get("equity")), "gift": "", "abroadFunds": "", "saleProceeds": "", "n": n,
         "loans": num(a.get("loans")) or 0, "otherMortgage": 0, "alimony": 0, "rentAfter": num(a.get("fixed")) or 0,
         "overdraft": "no", "returned": "si" if a.get("history") == "yes" else "no", "bdi": "si" if a.get("history") == "yes" else "no",
         "horizon": {"lt5": "short", "5_10": "mid"}.get(a.get("horizon"), "long"),
         "extra": {"si": "yes", "puede": "maybe"}.get(a.get("prepay"), "no"),
         "buffer": p.get("cushion_months", ""), "years": p.get("years", ""),
         "perfil_v2": json.dumps({k: p.get(k) for k in ("T", "T_band", "I_intolerant", "F", "F_band", "mix", "payment", "flags", "notes")}, ensure_ascii=False)}
    docs = ["tz", "bank3"]
    for i in range(1, n + 1):
        t = a.get(f"inc_type@{i}")
        c[f"b{i}_age"] = num(a.get(f"age@{i}"))
        c[f"b{i}_incomeType"] = inc.get(t, "")
        c[f"b{i}_net"] = num(a.get(f"net@{i}"))
        c[f"b{i}_seniority"] = int(num(a.get(f"seniority@{i}")) * 12) if num(a.get(f"seniority@{i}")) != "" else ""
        c[f"b{i}_selfYears"] = num(a.get(f"seniority@{i}")) if t in ("self", "both") else ""
        c[f"b{i}_indexed"] = "si" if a.get(f"indexed@{i}") == "yes" else "no"
        docs += {"salaried": ["payslips", "form106"], "both": ["payslips", "shuma", "roeh"], "self": ["shuma", "roeh", "vat"],
                 "pension": ["pension"], "foreign": ["foreignIncome"]}.get(t, [])
    if num(a.get("equity")): docs.append("equity")
    if c["oleh"] == "si": docs.append("oleh")
    if num(a.get("loans")): docs.append("loans")
    if typ == "mejoradores": docs.append("currentSale")
    if op in ("refi", "any_purpose") or a.get("has_mortgage") == "yes": docs.append("mortgageStmt")
    if a.get("stage") in ("negotiating", "signed", "paid"): docs.append("contract")
    c["docs_requeridos"] = ",".join(dict.fromkeys(docs))
    return json.dumps(c, ensure_ascii=False)


@app.post("/bot/prefill")
async def bot_prefill(req: Request):
    """Form: phone, state, items (lecturas JSON separadas por |||). Carga los datos y devuelve la siguiente pregunta
    con el mismo formato que /bot."""
    _check(req)
    f = await req.form()
    phone = (f.get("phone") or "").strip()
    try:
        state = json.loads(f.get("state") or "")
    except ValueError:
        return {"state_json": f.get("state") or "", "messages": [], "n": 0, "pre": {}}
    items = []
    for chunk in (f.get("items") or "").split("|||"):
        c = chunk.strip().replace("```json", "").replace("```", "").strip()
        if not c:
            continue
        try:
            items.append(json.loads(c))
        except ValueError:
            m = re.search(r"\{.*\}", c, re.S)
            if m:
                try:
                    items.append(json.loads(m.group(0)))
                except ValueError:
                    pass
    pre = bot_engine.extraction_to_prefill(state, items)
    state, out = bot_engine.resume_after_extraction(state, pre)
    msgs = [json.dumps({"messaging_product": "whatsapp", "recipient_type": "individual", **({"to": phone} if phone.isdigit() else {"recipient": phone}), **m}, ensure_ascii=False)
            for m in out["messages"]]
    return {"state_json": json.dumps(state, ensure_ascii=False), "messages": msgs, "n": len(msgs),
            "pre": pre, "items_read": len(items), "done": bool(out.get("done"))}


@app.post("/contract/test")
async def contract_test(req: Request):
    """Manda a firmar un contrato de prueba al email indicado (para probar Zoho Sign de punta a punta)."""
    _check(req)
    f = await req.form()
    import base64, contract
    email = f.get("email") or "yeoshua@spritzer-mashkanta.com"
    phone = f.get("phone") or ""
    d = {"borrowers": [{"name": "לקוח לדוגמה", "tz": "000000018", "phone": phone, "email": email, "address": "רחוב הדוגמה 1, לוד"}],
         "op": contract.OP_HE["buy_resale"], "fee": 2999, "fee_detail": "מבצע השקה"}
    name = "Contrato_PRUEBA"
    _post_hook({"key": os.environ.get("FORMS_KEY", ""), "phone": phone, "lang": "es", "name": name,
                "alert": f"🧪 Contrato de PRUEBA enviado a {email}.", "contract_name": name + ".pdf",
                "contract_b64": base64.b64encode(contract.build(d)).decode(),
                "actions": [{"recipient_email": email, "recipient_name": "Cliente de prueba", "action_type": "SIGN", "signing_order": 1}]})
    return {"ok": True}


@app.post("/ficha")
async def ficha_pdf(req: Request):
    """Ficha en hebreo para presentar al banco. JSON: {"bank": "leumi", "state": "<state_json del bot>", "code": "c-..."}"""
    _check(req)
    d = await req.json()
    import ficha
    st = d.get("state") or {}
    if isinstance(st, str):
        try:
            st = json.loads(st) if st.strip() else {}
        except ValueError:
            st = {}
    if not st.get("profile"):
        try:
            st["profile"] = bot_engine.profile(st)
        except Exception:
            st["profile"] = {}
    pdf = ficha.build(st, (d.get("bank") or "").strip().lower(), (d.get("code") or "").strip())
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="Ficha_{d.get("bank", "banco")}.pdf"'})


@app.post("/admin/wa_photo")
async def admin_wa_photo(req: Request):
    """Sube wa_perfil.jpg como foto de perfil del número de WhatsApp Business (Graph API, carga reanudable)."""
    _check(req)
    b = await req.json()
    tok, ver, pid = b["token"], b.get("graph_version", "v22.0"), b["phone_number_id"]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wa_perfil.jpg")
    data = open(path, "rb").read()
    G = f"https://graph.facebook.com/{ver}"
    def call(url, body=None, headers=None, method="GET"):
        h = {"Authorization": f"Bearer {tok}"}
        h.update(headers or {})
        r = urllib.request.Request(url, data=body, headers=h, method=method)
        try:
            with urllib.request.urlopen(r, timeout=60) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"{url.split('?')[0]} -> {e.code} {e.read().decode()[:400]}")
    app_id = b.get("app_id") or call(f"{G}/app")["id"]
    sess = call(f"{G}/{app_id}/uploads?" + urllib.parse.urlencode({"file_name": "wa_perfil.jpg", "file_length": len(data), "file_type": "image/jpeg"}), b"", method="POST")
    up = urllib.request.Request(f"{G}/{sess['id']}", data=data, method="POST",
                                headers={"Authorization": f"OAuth {tok}", "file_offset": "0"})
    try:
        with urllib.request.urlopen(up, timeout=60) as resp:
            h = json.loads(resp.read().decode())["h"]
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"upload -> {e.code} {e.read().decode()[:400]}")
    res = call(f"{G}/{pid}/whatsapp_business_profile",
               json.dumps({"messaging_product": "whatsapp", "profile_picture_handle": h}).encode(),
               {"Content-Type": "application/json"}, "POST")
    return {"ok": True, "app_id": app_id, "result": res}
