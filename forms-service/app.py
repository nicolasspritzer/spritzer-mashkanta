"""
Servicio de relleno de formularios bancarios – Spritzer Mashkanta.

POST /fill            JSON {"form": "leumi_hasmaja", "c1_name": ..., ...}  -> PDF
POST /fill/{form}     JSON con los datos                                     -> PDF
POST /pack            JSON {"banks": ["leumi", ...], "lang": "he|es|en", "date": "...", ...datos} -> un solo PDF
                      con carátula + todos los formularios (banks vacío = bancos por defecto)
GET  /forms           lista de formularios y bancos
GET  /preview/{form}  PDF de prueba con datos ficticios (para revisar en el navegador)
GET  /health

Autenticación: header  X-Api-Key: <FORMS_KEY>  (variable de entorno en Render).
Si FORMS_KEY no está definida, el servicio acepta cualquier llamada (solo para pruebas).
"""
import os
from fastapi import FastAPI, HTTPException, Request, Response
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
