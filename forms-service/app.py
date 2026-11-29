"""
Servicio de relleno de formularios bancarios – Spritzer Mashkanta.

POST /fill            JSON {"form": "leumi_hasmaja", "c1_name": ..., ...}  -> PDF
POST /fill/{form}     JSON con los datos                                     -> PDF
POST /stage/{job}     multipart "file" (uno por llamada): guarda un adjunto para el envío {job}
POST /send/{job}      JSON {"to","cc","subject","body_html"} -> manda el mail por SMTP (Zoho) con los adjuntos del job
POST /pack            JSON {"banks": ["leumi", ...], "lang": "he|es|en", "date": "...", ...datos} -> un solo PDF
                      con carátula + todos los formularios (banks vacío = bancos por defecto)
GET  /forms           lista de formularios y bancos
GET  /preview/{form}  PDF de prueba con datos ficticios (para revisar en el navegador)
GET  /health

Autenticación: header  X-Api-Key: <FORMS_KEY>  (variable de entorno en Render).
Si FORMS_KEY no está definida, el servicio acepta cualquier llamada (solo para pruebas).
"""
import os, re, uuid, smtplib, ssl, shutil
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


@app.post("/send/{job}")
async def send(job: str, req: Request):
    _check(req)
    if not SMTP_PASS:
        raise HTTPException(status_code=500, detail="SMTP_PASS no configurado")
    data = await req.json()
    d = _jobdir(job)
    files = sorted(os.listdir(d))
    if not files and not data.get("allow_empty"):
        raise HTTPException(status_code=400, detail="sin adjuntos")
    msg = EmailMessage()
    msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
    msg["To"] = data["to"]
    if data.get("cc"):
        msg["Cc"] = data["cc"]
    msg["Subject"] = data.get("subject", "")
    msg.set_content(re.sub(r"<[^>]+>", "", data.get("body_html", "")))
    msg.add_alternative(data.get("body_html", ""), subtype="html")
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
    return {"ok": True, "sent_to": data["to"], "attachments": files}
