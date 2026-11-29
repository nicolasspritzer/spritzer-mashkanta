# Spritzer Mashkanta · servicio de formularios bancarios

Rellena los formularios oficiales de los bancos (כתב הרשאה / הסכמה למסירת נתוני אשראי)
con los datos del cliente y del asesor, para que el cliente solo tenga que firmar.

Desplegado en Render (Docker). Variables de entorno: `FORMS_KEY` (clave que usa Make en el header `X-Api-Key`), `ADVISOR_ID` (ת"ז del asesor), y opcionalmente `ADVISOR_NAME`, `ADVISOR_PHONE`, `ADVISOR_EMAIL`.

Endpoints: `GET /health`, `GET /forms`, `POST /fill` (JSON con `form` + datos), `GET /preview/{form}`.
