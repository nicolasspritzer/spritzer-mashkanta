"""Informe ejecutivo en PDF para Yeoshua (uno por cliente, al terminar el cuestionario)."""
from __future__ import annotations
import io, os, re, time
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, PageBreak)
from bidi.algorithm import get_display
import calc
import engine

HERE = os.path.dirname(os.path.abspath(__file__))


def _font(name, files):
    for f in files:
        if os.path.exists(f):
            pdfmetrics.registerFont(TTFont(name, f))
            return name
    return "Helvetica"


F = _font("RF", [os.path.join(HERE, "fonts", "FreeSans.ttf"), "/usr/share/fonts/truetype/freefont/FreeSans.ttf"])
FB = _font("RFB", [os.path.join(HERE, "fonts", "FreeSansBold.ttf"), "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"])

NAVY = colors.HexColor("#1F3A5F")
TEAL = colors.HexColor("#2E7D7A")
LIGHT = colors.HexColor("#EEF3F8")
GREY = colors.HexColor("#6B7280")
RED = colors.HexColor("#B42318")
AMBER = colors.HexColor("#FFF4E5")

ST = {
    "h1": ParagraphStyle("h1", fontName=FB, fontSize=18, leading=22, textColor=NAVY, spaceAfter=2),
    "sub": ParagraphStyle("sub", fontName=F, fontSize=9.5, leading=12, textColor=GREY),
    "h2": ParagraphStyle("h2", fontName=FB, fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=4),
    "p": ParagraphStyle("p", fontName=F, fontSize=9.5, leading=13),
    "small": ParagraphStyle("small", fontName=F, fontSize=8, leading=10, textColor=GREY),
    "cell": ParagraphStyle("cell", fontName=F, fontSize=8.8, leading=11),
    "cellb": ParagraphStyle("cellb", fontName=FB, fontSize=8.8, leading=11),
    "kpi": ParagraphStyle("kpi", fontName=FB, fontSize=13, leading=16, textColor=NAVY),
    "kpil": ParagraphStyle("kpil", fontName=F, fontSize=7.8, leading=10, textColor=GREY),
}
HEB = re.compile(r"[֐-׿]")


def t(s):
    s = "" if s is None else str(s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return get_display(s) if HEB.search(s) else s


def P(s, st="p"):
    return Paragraph(t(s), ST[st])


def money(v):
    if v in (None, "", "no_se"):
        return "—"
    try:
        return f"{int(round(float(v))):,}".replace(",", ".") + " ₪"
    except (TypeError, ValueError):
        return str(v)


def pct(v):
    return f"{round(v * 100)}%" if isinstance(v, (int, float)) else "—"


def table(rows, widths, header=True, zebra=True):
    data = [[c if hasattr(c, "wrap") else P("—" if c in (None, "") else str(c), "cellb" if (header and i == 0) else "cell") for c in r]
            for i, r in enumerate(rows)]
    tb = Table(data, colWidths=widths, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
             ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 3),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9DEE5"))]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), LIGHT)]
    tb.setStyle(TableStyle(style))
    return tb


def kv(rows, w1=62 * mm, w2=110 * mm):
    return table([[k, v] for k, v in rows], [w1, w2], header=False)


LBL = {
    "op": {"buy_resale": "Compra – segunda mano", "buy_developer": "Compra – constructora", "dira_behanacha": "דירה בהנחה",
           "self_build": "Construcción propia", "refi": "Refinanciación", "any_purpose": "Cualquier fin",
           "reverse": "Hipoteca inversa", "bridge": "Préstamo puente"},
    "inc_type": {"salaried": "Asalariado", "self": "Independiente", "both": "Asalariado + independiente", "pension": "Jubilado",
                 "foreign": "Ingresos del exterior", "none": "Sin ingresos"},
    "horizon": {"lt5": "< 5 años", "5_10": "5-10 años", "gt10": "> 10 años", "forever": "Para siempre", "no_se": "No sabe"},
}


def lab(state, key, v=None):
    """Texto en español de la opción elegida (o el valor tal cual)."""
    a = state["a"]
    v = a.get(key) if v is None else v
    nid = key.split("@")[0]
    nd = engine.BY_ID.get(nid) or next((n for n in engine.NODES if n.store == nid), None)
    if v in (None, ""):
        return "—"
    if v == "no_se":
        return "No sabe"
    if v == "skip":
        return "—"
    if nd and nd.codes and v in nd.codes:
        o = engine.options_for(nd, "es")
        i = nd.codes.index(v)
        return o[i] if i < len(o) else v
    return v


def answers_annex(state):
    """Todas las respuestas con el texto de la pregunta (en español)."""
    a = state["a"]
    rows = [["Pregunta", "Respuesta"]]
    for nd, key, i in engine.pending_nodes(state):
        if key not in a or nd.kind in ("info", "final", "lang"):
            continue
        try:
            q, opts = engine.tx(nd.text, "es", nd.part)
            if nd.calc:
                q = re.sub(r"\{[^}]+\}", "…", q)
        except Exception:
            q, opts = key, []
        v = a[key]
        if nd.codes and isinstance(v, str) and v in (nd.codes or []):
            o = engine.options_for(nd, "es")
            idx = nd.codes.index(v)
            v = o[idx] if idx < len(o) else v
        elif isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        elif isinstance(v, dict):
            v = f"{v.get('files', '')} archivo(s)"
        elif v == "no_se":
            v = "No sabe"
        elif v == "skip":
            v = "—"
        elif nd.kind == "money" and isinstance(v, (int, float)):
            v = money(v)
        q = q if len(q) < 160 else q[:157] + "…"
        pre = " (confirmado de documento)" if key in state.get("pre", {}) else ""
        rows.append([(f"[T{i}] " if i else "") + q, f"{v}{pre}"])
    return rows


def build(state: dict, phone: str) -> bytes:
    a = state["a"]
    p = state.get("profile") or {}
    mx = p.get("max") or {}
    mix = p.get("mix") or {}
    s = engine.ctx(state)
    loan, years = p.get("loan") or 0, p.get("years") or 25
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"Informe {a.get('name', '')}", author="Spritzer Mashkanta")
    W = A4[0] - 32 * mm
    el = []
    mins = round(((state.get("finished") or time.time()) - (state.get("started") or time.time())) / 60)
    el.append(P(("PRUEBA – " if state.get("test") else "") + f"Informe ejecutivo – {a.get('name', '')}", "h1"))
    el.append(P(f"{phone} · idioma {a.get('lang', '')} · {time.strftime('%d/%m/%Y')} · cuestionario en {mins} min · "
                f"tasas BoI {calc.PARAMS['rates_month']} · uso interno, no compartir con el cliente", "sub"))
    el.append(Spacer(1, 6))

    # KPIs
    kp = [("Préstamo estimado", money(loan)), ("Tope", money(mx.get("max"))), ("Cuota inicial", money(p.get("payment"))),
          ("Préstamo / valor", pct(p.get("ltv_actual")))]
    kt = Table([[Paragraph(t(v), ST["kpi"]) for _, v in kp], [Paragraph(t(k), ST["kpil"]) for k, _ in kp]],
               colWidths=[W / 4] * 4)
    kt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, 1), (-1, 1), 7),
                            ("LINEAFTER", (0, 0), (-2, -1), 0.5, colors.white)]))
    el.append(kt)

    # calculadora de la llamada con los datos del cliente
    try:
        ccode = engine.calc_code(state, p)
    except Exception:
        ccode = ""
    if ccode:
        el.append(Spacer(1, 4))
        lk = f"{engine.CALC_URL}#{ccode}"
        el.append(Paragraph(f'<b>Calculadora para la llamada:</b> <a href="{lk}" color="#0b5cad"><u>abrir con los datos de este cliente</u></a> · código: {ccode}', ST["small"]))

    # perfil en palabras
    if p.get("T_band"):
        el.append(Spacer(1, 4))
        el.append(kv([("Tolerancia a cambios en la cuota", f"{p.get('T_band')} ({p.get('T')} de 12)"),
                      ("Flexibilidad (salir o prepagar antes)", f"{p.get('F_band')} ({p.get('F')} de 12)"),
                      ("Tolerancia a la inflación", f"{p.get('I_band')} ({p.get('I')} de 12)")]))

    # problemas y cómo resolverlos
    probs = p.get("problems")
    if probs is None:
        try:
            probs = engine.diagnostics(state, p)
        except Exception:
            probs = []
    el.append(P("Problemas detectados y cómo resolverlos", "h2"))
    if not probs:
        el.append(P("No se detectaron problemas en el cuestionario.", "p"))
    for k, pr in enumerate(probs, 1):
        rows = [[P(f"{k}. {pr['title']}", "cellb")], [P(pr["detail"], "cell")]]
        rows += [[P(f"Paso {j}: {st}", "cell")] for j, st in enumerate(pr["steps"], 1)]
        tb = Table(rows, colWidths=[W])
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), AMBER), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.lightgrey)]))
        el.append(KeepTogether([tb, Spacer(1, 4)]))

    # Operación y tope
    el.append(P("1. Operación y tope de financiación", "h2"))
    el.append(kv([
        ("Operación", LBL["op"].get(a.get("op"), a.get("op", ""))),
        ("Etapa / para cuándo", f"{lab(state, 'stage')} · {a.get('when_money', '—')}"),
        ("Precio / valor", money(a.get("price") or a.get("value"))),
        ("Tasación", money(a.get("appraisal")) + (" (base provisoria: sin tasación)" if mx.get("base_provisional") else "")),
        ("LTV aplicado", f"{pct(mx.get('ltv'))} – {mx.get('ltv_reason', '')}"),
        ("Tope por valor", money(mx.get("by_value"))),
        ("Tope por ingreso", f"{money(mx.get('by_income'))} (cuota máx {money(mx.get('max_payment'))} = 40% del ingreso − otras cuotas)"),
        ("Tope final", f"{money(mx.get('max'))} – limita {mx.get('limited_by', '')}"),
        ("Plazo usado", f"{years} años (máx por edad {mx.get('years')})"),
        ("LTV real (sobre min precio/tasación)", f"{pct(p.get('ltv_actual'))} de {money(p.get('ltv_base'))} → ajuste de tasa {p.get('ltv_rate_adj', 0):+.2f}% (tramos ≤45 −0,10 · 45-60 0 · >60 +0,20)"),
        ("Umbral cercano", (lambda h: f"con {money(h['extra_equity'])} más de capital baja al {int(h['threshold']*100)}% · ahorro ~{money(h['saving_total'])}" if h else "—")(p.get("ltv_hint"))),
    ]))
    if mx.get("equity_needed") is not None:
        el.append(Spacer(1, 4))
        el.append(kv([("Gastos de compra estimados", money(mx.get("costs"))), ("Capital necesario", money(mx.get("equity_needed"))),
                      ("Capital declarado", money(mx.get("equity_declared"))), ("Brecha", money(mx.get("equity_gap")))]))

    # Titulares
    el.append(P("2. Titulares, ingresos y compromisos", "h2"))
    rows = [["", *[a.get(f"tname@{i}") or (a.get("name") if i == 1 else f"Titular {i}") for i in range(1, s["n"] + 1)]]]
    def row(lbl, k, f=lambda v: v if v not in (None, "") else "—"):
        rows.append([lbl, *[str(f(a.get(f"{k}@{i}"))) for i in range(1, s["n"] + 1)]])
    row("Edad", "age")
    def rowl(lbl, k):
        rows.append([lbl, *[str(lab(state, f"{k}@{i}")) for i in range(1, s["n"] + 1)]])
    rowl("Estatus", "status")
    row("Ingreso", "inc_type", lambda v: LBL["inc_type"].get(v, v or "—"))
    row("Neto mensual", "net", money)
    row("Antigüedad (años)", "seniority")
    rowl("Contrato", "contract_t")
    rowl("Sueldo indexado", "indexed")
    rowl("Moneda", "currency")
    cw = [45 * mm] + [(W - 45 * mm) / s["n"]] * s["n"]
    el.append(table(rows, cw))
    el.append(Spacer(1, 4))
    el.append(kv([("Ingreso neto del hogar", money(p.get("income"))), ("Otras cuotas", money(a.get("loans"))),
                  ("Pagos fijos", money(a.get("fixed"))), ("Gastos de vida", money(a.get("expenses"))),
                  ("Ahorro líquido", f"{money(a.get('liquid'))} · colchón {p.get('cushion_months')} meses"),
                  ("Otros ingresos", a.get("other_income", "—")), ("Garante de terceros", lab(state, "guarantor")),
                  ("Historial", f"{lab(state, 'history')} {a.get('history_det', '')} · rechazos {lab(state, 'rejected')} {a.get('rejected_det', '')}")]))

    # Perfil
    el.append(P("3. Perfil de riesgo", "h2"))
    el.append(P("Tolerancia a cambios en la cuota", "cellb"))
    tp = p.get("T_parts") or {}
    fp = p.get("F_parts") or {}
    el.append(table([["Componente", "Puntos", "Dato"],
                     ["Colchón", str(tp.get("colchón")), f"{p.get('cushion_months')} meses de gastos"],
                     ["P10.1 (cuota +15%)", str(tp.get("P10.1")), str(lab(state, "p10_1"))],
                     ["P10.2 (fija vs mix)", str(tp.get("P10.2")), str(lab(state, "p10_2"))],
                     ["Estabilidad", str(tp.get("estabilidad")), "calculada de contrato y antigüedad"],
                     ["Baja de ingresos", str(tp.get("baja de ingresos")), f"{lab(state, 'inc_drop')} {a.get('drop_amt', '')} {lab(state, 'drop_kind')}"],
                     ["Total", f"{p.get('T')} ({p.get('T_band')})", "0-4 baja · 5-8 media · 9-12 alta · define cuánto fijo lleva el mix"]],
                    [55 * mm, 30 * mm, W - 85 * mm]))
    el.append(Spacer(1, 4))
    el.append(P("Flexibilidad (probabilidad de salir o prepagar antes)", "cellb"))
    el.append(table([["Componente", "Puntos", "Dato"],
                     ["Horizonte", str(fp.get("horizonte")), LBL["horizon"].get(a.get("horizon"), a.get("horizon", "—"))],
                     ["Plata esperada", str(round(fp.get("plata esperada", 0), 2)), f"{money(a.get('em_amount'))} · {lab(state, 'em_cert')} · {lab(state, 'em_when')}"],
                     ["Prepago × capacidad", str(fp.get("prepago")), f"{lab(state, 'prepay')} · excedente {pct(p.get('surplus_ratio'))} del ingreso"],
                     ["Total", f"{p.get('F')} ({p.get('F_band')})", "define cuánto pesa la comisión de salida de la parte fija"]],
                    [55 * mm, 30 * mm, W - 85 * mm]))
    el.append(Spacer(1, 4))
    ip = p.get("I_parts") or {}
    if ip:
        el.append(P("Tolerancia a la inflación", "cellb"))
        el.append(table([["Componente", "Puntos", "Dato"],
                         ["P10.3 (deuda que crece)", str(ip.get("P10.3")), str(lab(state, "p10_3"))],
                         ["Horizonte", str(ip.get("horizonte")), LBL["horizon"].get(a.get("horizon"), a.get("horizon", "—"))],
                         ["Ingreso indexado", str(ip.get("ingreso indexado")), ""],
                         ["Baja permanente de ingresos", str(ip.get("baja permanente de ingresos")), ""],
                         ["Jubilación sin ingreso indexado", str(ip.get("jubilación sin ingreso indexado")), ""],
                         ["Total", f"{p.get('I')} ({p.get('I_band')})",
                          "tope indexado: " + pct(calc.IDX_CAP.get(p.get("I_band"), 0))]],
                        [55 * mm, 30 * mm, W - 85 * mm]))
        el.append(Spacer(1, 4))
    el.append(kv([("Tolerancia a la inflación", (p.get("I_band") or ("baja" if p.get("I_intolerant") else "—")) +
                   (" – sin indexados" if p.get("I_intolerant") else "")),
                  ("Probabilidad de salir antes (por flexibilidad)", pct(calc.EXIT_PROB.get(p.get("F_band"), 0))),
                  ("P10.3", lab(state, "p10_3")), ("Cuota cómoda / máxima", f"{money(a.get('pay_comf'))} / {money(a.get('pay_max'))}"),
                  ("Terminar de pagar a los", a.get("end_age", "—")), ("Amortización preferida", lab(state, "amort"))]))

    br = p.get("bridge")
    if br:
        el.append(P("Préstamo puente (solo intereses / בלון)", "h2"))
        el.append(kv([("Monto", money(p.get("loan"))), ("Tasa estimada", f"{br['rate']:.2f}% (פריים + 1)"),
                      ("Intereses por mes", money(br["monthly_interest"])), ("Plazo estimado", f"{br['months']} meses"),
                      ("Intereses totales del plazo", money(br["total_interest"])),
                      ("Estado de la venta", {"contract": "vendida con contrato", "for_sale": "a la venta", "not_yet": "todavía no está a la venta"}.get(br["status"], br["status"] or "—"))]))
        el.append(P("El capital se devuelve con la venta de la otra propiedad. El mix de abajo es solo de referencia "
                    "por si una parte queda como hipoteca permanente después de vender.", "small"))
    if a.get("op") == "reverse":
        el.append(P("Hipoteca inversa: no hay cuota mensual. El mix y las cuotas de abajo no aplican; "
                    "el monto sale del valor y la edad del titular más joven.", "small"))
    # Mix
    el.append(P("4. Mix teórico y cuotas", "h2"))
    names = {"klatz": "Fija sin indexar (Kalatz)", "katz": "Fija indexada (Katz)", "prime": "Prime", "var5": "Variable cada 5 sin indexar"}
    rt = calc.rates(calc.params_for_ltv(p.get("ltv_actual") or 0.5))
    mrows = [["Tramo", "%", "Monto", "Tasa ref.", "Cuota"]]
    for k in ("klatz", "katz", "prime", "var5"):
        if mix.get(k):
            m = loan * mix[k]
            mrows.append([names[k], pct(mix[k]), money(m), f"{rt[k]:.2f}%", money(calc.pmt(m, rt[k], years))])
    mrows.append(["Total", "100%", money(loan), f"{sum(mix[k] * rt[k] for k in mix):.2f}%" if mix else "—", money(p.get("payment"))])
    el.append(table(mrows, [55 * mm, 18 * mm, 35 * mm, 25 * mm, W - 133 * mm]))
    if loan:
        n = calc.numbers_p10_2(loan, years)
        el.append(Spacer(1, 4))
        el.append(kv([("100% fija (referencia)", money(n["A"])),
                      ("Escenario razonable vs fija", f"ahorra hasta {money(n['R1'])}/mes · paga hasta {money(n['R2'])}/mes más"),
                      ("Escenario extremo vs fija", f"−{money(n['E1'])} / +{money(n['E2'])}"),
                      ("Estrés esperable (P+1,5, infl 4%)", f"{money(p.get('stress_expected'))} – límite min(cómoda, 40%)"),
                      ("Estrés duro (P+2,5, infl 5%)", f"{money(p.get('stress_hard'))} – límite min(máxima, 50%)")]))
    op = p.get("opt") or {}
    if op.get("evaluated"):
        el.append(Spacer(1, 4))
        rm = p.get("rule_mix") or {}
        fmtm = lambda m: " / ".join(f"{k} {round(v * 100)}%" for k, v in m.items() if v) or "—"
        rows = [("Combinaciones evaluadas", f"{op['evaluated']:,} ({op['mixes']:,} mixes × {op['terms']} plazos × {op['scenarios']} escenarios)"),
                ("1) Mix por perfil (punto de partida)", fmtm(rm) if rm else fmtm(mix) + " (el optimizador no encontró uno mejor sin más riesgo)")]
        if rm:
            rows.append(("2) Mix optimizado (el que ve el cliente)", f"{fmtm(mix)} · ahorro esperado ~{money(op.get('saving'))} vs el mix por perfil"))
        if op.get("shorter"):
            sh = op["shorter"]
            rows.append(("3) Alternativa de plazo (solo para ti)", f"{sh['years']} años: {fmtm(sh['mix'])}, cuota {money(sh['payment'])}, ~{money(sh['saving_vs_best'])} menos de intereses"))
        el.append(kv(rows))
        el.append(P("Cómo leerlo: (1) es el mix que sale de las reglas según el perfil (tolerancia a cambios en la cuota, "
                    "flexibilidad para salir o prepagar antes y tolerancia a la inflación). (2) es el más barato entre los que no suben el riesgo de (1) en ningún "
                    "escenario de tasa e inflación ni pasan los límites de cuota del cliente; es el que se le mostró. (3) es un plazo más "
                    "corto que ahorra intereses: se ofrece solo si la cuota más alta le entra cómoda y el perfil lo permite.", "p"))
        sc = op.get("scen_costs") or {}
        if sc:
            hdr = ["Intereses + comisión esperada", "Base", "Baja 1,5", "Baja 2,5", "Suba 1,5", "Suba 2,5", "Esperado"]
            rws = [hdr]
            for nm, key in (("Mix por perfil", "perfil"), ("Mix optimizado", "optimizado"), ("Alternativa de plazo", "alternativa")):
                r_ = sc.get(key)
                if r_:
                    rws.append([nm] + [money(r_.get(k)) for k in ("base", "baja", "baja_fuerte", "suba", "extremo", "esperado")])
            el.append(Spacer(1, 4))
            el.append(table(rws, [38 * mm] + [(W - 38 * mm) / 6] * 6))
            el.append(P(f"Costo esperado = 40% base, 20% baja 1,5, 20% suba 1,5, 10% baja 2,5, 10% suba 2,5. En los escenarios de baja se suma "
                        f"la comisión de salida de los tramos fijos × {pct(op.get('exit_prob', 0))} (probabilidad de salir antes según F).", "p"))
        # comisión de salida de los tramos fijos
        warn = []
        for lbl, mm_ in (("mix optimizado", mix), ("alternativa de plazo", (op.get("shorter") or {}).get("mix") or {})):
            yrs = (op.get("shorter") or {}).get("years", years) if lbl.startswith("alternativa") else years
            fx = mm_.get("klatz", 0) + mm_.get("katz", 0)
            if fx >= 0.5 and loan and yrs and yrs > 5:
                r = rt.get("klatz", 5.0)
                bal0 = loan * fx
                pay = calc.pmt(bal0, r, yrs)
                rm_ = r / 100 / 12
                n_left = round((yrs - 5) * 12)
                bal5 = pay * (1 - (1 + rm_) ** -n_left) / rm_
                r2 = (r - 1) / 100 / 12
                pv_new = pay * (1 - (1 + r2) ** -n_left) / r2
                fee = max(0, pv_new - bal5)
                warn.append(f"{lbl}: {round(fx * 100)}% fijo. Si a los 5 años cancela o refinancia y las tasas bajaron 1 punto, "
                            f"la comisión de cancelación (עמלת היוון) sería ~{money(fee)} sobre un saldo fijo de ~{money(bal5)}")
        if warn:
            fband = p.get("F_band")
            extra = " Su flexibilidad es " + (fband or "—") + (": riesgo real, revisarlo en la llamada." if fband in ("media", "alta") else ": riesgo bajo, pero explicárselo igual.")
            el.append(P("Atención – comisión de salida de los tramos fijos — " + "; ".join(warn) + "." + extra
                        + " Prime y variable cada 5 (en su fecha) no tienen esta comisión.", "p"))
    if p.get("notes"):
        el.append(Spacer(1, 4))
        el.append(P("Notas del motor: " + "; ".join(p["notes"]), "p"))

    # Preferencias
    el.append(P("5. Preferencias y logística", "h2"))
    el.append(kv([("Bancos preferidos / evitar", a.get("banks_pref", "—")), ("Banco del sueldo", a.get("salary_bank", "—")),
                  ("Más barato vs propio", lab(state, "bank_choice")), ("Seguros", lab(state, "insurance")),
                  ("Horario para la llamada", a.get("call_time", "—")), ("Nota final del cliente", a.get("final_note", "—")),
                  ("Documentos recibidos", str(len(state.get("docs") or [])))]))

    # Seguros
    ins = a.get("insurance")
    el.append(P("6. Seguros de la hipoteca – referencia de precios", "h2"))
    if ins == "no":
        el.append(P("El cliente no pidió comparar seguros. Igual conviene mencionarle en la llamada que puede contratarlos fuera del banco.", "p"))
    else:
        ages = [a.get(f"age@{i}") for i in range(1, s["n"] + 1)]
        prop = a.get("price") or a.get("value") or a.get("appraisal")
        el.append(P(("El cliente YA TIENE seguros: comparar su precio actual contra el mercado. " if ins == "have" else "")
                    + "Cargar estos datos en las calculadoras oficiales de la רשות שוק ההון, en 2-3 minutos, y pasar al cliente el rango. "
                    "Solo referencia de precios: no recomendar una póliza ni gestionar la contratación porque eso requiere licencia de agente de seguros.", "p"))
        el.append(Spacer(1, 4))
        el.append(kv([
            ("Seguro de vida – calculadora", "life.cma.gov.il → השוואת תעריפי ביטוח חיים למשכנתה"),
            ("Asegurados", " · ".join(f"titular {i}: {v or '—'} años, " + {"yes": "fuma", "no": "no fuma"}.get(a.get(f"smoker@{i}"), "fumador: preguntar") for i, v in enumerate(ages, 1))),
            ("Monto y plazo", f"{money(loan)} a {years} años (cobertura decreciente con el saldo)"),
            ("Seguro de la propiedad – calculadora", "calculadora de ביטוח דירה de la רשות שוק ההון (solo estructura, póliza estándar)"),
            ("Valor de la propiedad", money(prop)),
            ("Referencia publicada (vida)", "pareja de 35, no fumadores, 1.000.000 ₪ a 25 años: ~100-120 ₪/mes de promedio tras descuentos (TheMarker, 2026)"),
        ]))
        el.append(Spacer(1, 4))
        el.append(P("Texto para el cliente: \"Por tu perfil, el seguro de vida en el mercado anda entre X y Y ₪ por mes y el de la propiedad entre X y Y. "
                    "Con estos números negociá con el banco o pedí cotización a un agente: no estás obligado a contratarlos con el banco.\"", "small"))

    el.append(PageBreak())
    el.append(P("Anexo – respuestas completas", "h2"))
    el.append(table(answers_annex(state), [110 * mm, W - 110 * mm]))
    el.append(Spacer(1, 6))
    el.append(P("Generado automáticamente por el sistema de Spritzer Mashkanta. Los montos son estimaciones con tasas promedio del "
                "Banco de Israel; el mix definitivo se ajusta con las ofertas reales.", "small"))
    doc.build(el)
    return buf.getvalue()
