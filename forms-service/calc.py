"""
Cálculos del motor hipotecario (v2, aprobado 7/12/2026).

Todo es determinista: el mismo input da el mismo output. Las tasas y supuestos
viven en PARAMS y se actualizan una vez por mes (promedios del Banco de Israel).
"""
from __future__ import annotations
from dataclasses import dataclass, field

# ---------------------------------------------------------------- parámetros
PARAMS = {
    "rates_month": "2026-10",          # mes de los promedios BoI
    "boi_rate": 3.25,
    "prime": 4.75,                     # BoI + 1,5
    "rate": {                          # tasa promedio por tramo (%)
        "klatz": 4.81,                 # קל"צ
        "prime": 4.18,                 # פריים (prime − 0,57)
        "var5": 4.53,                  # משתנה לא צמודה כל 5
        "katz": 3.33,                  # ק"צ (+ inflación)
        "var5_idx": 3.35,              # משתנה צמודה כל 5 (+ inflación)
    },
    "inflation_expected": 2.1,
    "pti_target": 0.40,                # objetivo práctico cuota/ingreso
    "pti_legal": 0.50,
    "max_years": 30,
    "bank_age_limit": 80,              # edad a la que debe terminar de pagar el titular mayor (a confirmar por banco)
    "purchase_costs_pct": 0.03,        # gastos de compra estimados sobre el precio
    "reverse_min_age": 60,
    "dira_behanacha_cap": 2_100_000,
    "dira_behanacha_min_equity": 100_000,
    "any_purpose_extra_cap": 200_000,  # lo que pase del 50% en cualquier fin
}

# ajuste de tasa por tramo de financiación (LTV) respecto del promedio del BoI
LTV_BANDS = [(0.45, -0.10), (0.60, 0.0), (1.01, +0.20)]


def ltv_adj(ltv: float) -> float:
    for top, adj in LTV_BANDS:
        if ltv <= top + 1e-9:
            return adj
    return LTV_BANDS[-1][1]


def params_for_ltv(ltv: float, params=None) -> dict:
    p = dict(params or PARAMS)
    d = ltv_adj(ltv)
    p["rate"] = {k: v + d for k, v in p["rate"].items()}
    p["ltv_adj"] = d
    return p


def ltv_threshold_hint(loan: float, base_value: float, years: float, params=None, window: float = 0.06):
    """Si el LTV está apenas arriba de un umbral, cuánto capital baja de tramo y cuánto ahorra en intereses."""
    if not base_value or not loan:
        return None
    ltv_now = loan / base_value
    for t in (0.60, 0.45):
        if t < ltv_now <= t + window:
            extra = loan - t * base_value
            new_loan = loan - extra
            p_now = params_for_ltv(ltv_now, params)
            p_new = params_for_ltv(t, params)
            n = round(years * 12)
            saving = (mix_payment(new_loan, REF_MIX, years, p_now) - mix_payment(new_loan, REF_MIX, years, p_new)) * n
            return {"threshold": t, "ltv": round(ltv_now, 4), "extra_equity": round(extra, -3),
                    "rate_drop": round(ltv_adj(ltv_now) - ltv_adj(t), 2), "saving_total": round(saving, -3)}
    return None


REF_MIX = {"klatz": 1 / 3, "prime": 1 / 3, "var5": 1 / 3}     # mix de referencia (P9.6, P10.1, P11.5)
B_MIX = {"klatz": 0.34, "prime": 0.40, "var5": 0.26}          # mix "normal" de P10.2

SCEN = {   # desplazamientos de tasa (puntos) para פריים y ancla de la variable
    "reasonable_good": (-1.0, -1.0),
    "reasonable_bad": (+1.5, +1.5),
    "extreme_good": (-1.5, -1.5),
    "extreme_bad": (+2.5, +2.5),
    "stress_expected": (+1.5, +1.5),
    "stress_hard": (+2.5, +2.5),
}


# ---------------------------------------------------------------- básicos
def pmt(principal: float, annual_rate: float, years: float) -> float:
    """Cuota mensual שפיצר."""
    n = round(years * 12)
    if principal <= 0 or n <= 0:
        return 0.0
    r = annual_rate / 100 / 12
    if r == 0:
        return principal / n
    return principal * r / (1 - (1 + r) ** -n)


def balance_after(principal: float, annual_rate: float, years: float, months: int) -> float:
    """Saldo שפיצר después de `months` pagos."""
    n = round(years * 12)
    r = annual_rate / 100 / 12
    p = pmt(principal, annual_rate, years)
    if r == 0:
        return principal - p * months
    return principal * (1 + r) ** months - p * ((1 + r) ** months - 1) / r


def annuity_factor(annual_rate: float, years: float) -> float:
    """Monto de préstamo que sostiene 1 ₪ de cuota."""
    n = round(years * 12)
    r = annual_rate / 100 / 12
    if n <= 0:
        return 0.0
    return n if r == 0 else (1 - (1 + r) ** -n) / r


def rates(params=None) -> dict:
    return dict((params or PARAMS)["rate"])


# ---------------------------------------------------------------- mix y escenarios
def mix_rate(mix: dict, params=None) -> float:
    rt = rates(params)
    return sum(share * rt[k] for k, share in mix.items())


def mix_payment(amount: float, mix: dict, years: float, params=None,
                prime_shift: float = 0.0, anchor_shift: float = 0.0) -> float:
    """Cuota mensual del mix.

    Escenario: el פריים se mueve desde el inicio (refleja la cuota una vez que el BoI
    movió la tasa); la variable cada 5 se recalcula en el mes 60 sobre su saldo, con el
    ancla desplazada. Devuelve la cuota en régimen (después del recambio si hay shift).
    """
    rt = rates(params)
    total = 0.0
    for k, share in mix.items():
        part = amount * share
        if part <= 0:
            continue
        if k == "prime":
            total += pmt(part, rt["prime"] + prime_shift, years)
        elif k in ("var5", "var5_idx") and anchor_shift and years > 5:
            bal = balance_after(part, rt[k], years, 60)
            total += pmt(bal, rt[k] + anchor_shift, years - 5)
        else:
            total += pmt(part, rt[k], years)
    return total


def scenario_payment(amount, mix, years, scen: str, params=None) -> float:
    ps, an = SCEN[scen]
    return mix_payment(amount, mix, years, params, ps, an)


# ---------------------------------------------------------------- tope de financiación
@dataclass
class Case:
    op: str = "buy_resale"          # buy_resale | buy_developer | dira_behanacha | self_build | refi | any_purpose | reverse | bridge
    owns_other: str = "no"          # no | full | share | unknown   (P3.1)
    will_sell: str = ""             # sold | will_sell | keep | unknown (P3.2)
    resident: bool = True           # False = תושב חוץ
    price: float = 0.0              # P4.1
    appraisal: float = 0.0          # P4.2 (0 = no hay)
    value: float = 0.0              # P4.4 / PB0.1 (propiedad existente)
    liens: float = 0.0              # P4.5 / PB0.6 saldo de deudas sobre la propiedad
    needed: float = 0.0             # P4.6
    ages: list = field(default_factory=list)       # P5.1
    net_incomes: list = field(default_factory=list)  # P6.2 (mensual neto por titular)
    other_payments: float = 0.0     # P6.6 + P6.7
    equity: float = 0.0             # P7.1
    costs_deducted: bool = False    # P7.3
    years_wanted: float = 0.0       # derivado de P9.6 / P11.2 (0 = máximo)


def ltv(case: Case) -> tuple[float, str]:
    """Porcentaje máximo y su motivo."""
    if not case.resident:
        return 0.50, "no residente"
    if case.op == "any_purpose":
        return 0.70, "cualquier fin (lo que pase del 50% con tope de 200k)"
    if case.op in ("refi",):
        return 0.75, "refinanciación (se mantiene el destino original; a confirmar)"
    if case.owns_other == "no":
        return 0.75, "vivienda única"
    if case.owns_other in ("share", "unknown"):
        return 0.75, "provisorio 75%: parte o dato dudoso, revisar en la llamada"
    if case.will_sell in ("sold", "will_sell"):
        return 0.70, "vivienda de reemplazo"
    return 0.50, "inversión / segunda vivienda"


def max_years(case: Case, params=None) -> float:
    p = params or PARAMS
    yrs = p["max_years"]
    if case.ages:
        yrs = min(yrs, max(0, p["bank_age_limit"] - max(case.ages)))
    if case.years_wanted:
        yrs = min(yrs, case.years_wanted)
    return yrs


def cap_by_value(case: Case, params=None) -> float:
    p = params or PARAMS
    pct, _ = ltv(case)
    if case.op == "dira_behanacha":
        val = min(case.appraisal or case.price, p["dira_behanacha_cap"])
        return max(0.0, min(0.75 * val, case.price - p["dira_behanacha_min_equity"]))
    if case.op in ("refi", "any_purpose", "reverse", "bridge"):
        base = case.appraisal or case.value
    else:
        base = min(x for x in (case.price, case.appraisal) if x) if (case.price or case.appraisal) else 0
    cap = pct * base
    if case.op == "any_purpose":
        cap = min(cap, 0.50 * base + p["any_purpose_extra_cap"])
    return max(0.0, cap - (case.liens if case.op in ("any_purpose",) else 0))


def cap_by_income(case: Case, years: float, params=None, rate: float | None = None) -> tuple[float, float]:
    """(monto máximo, cuota máxima) según ingreso. Método conservador: % del ingreso − otras cuotas."""
    p = params or PARAMS
    income = sum(case.net_incomes)
    max_pay = max(0.0, income * p["pti_target"] - case.other_payments)
    r = rate if rate is not None else mix_rate(REF_MIX, p)
    return max_pay * annuity_factor(r, years), max_pay


def theoretical_max(case: Case, params=None) -> dict:
    p = params or PARAMS
    yrs = max_years(case, p)
    by_val = cap_by_value(case, p)
    by_inc, max_pay = cap_by_income(case, yrs, p)
    limit = min(by_val, by_inc)
    out = {
        "ltv": ltv(case)[0], "ltv_reason": ltv(case)[1],
        "years": yrs, "by_value": round(by_val), "by_income": round(by_inc),
        "max_payment": round(max_pay), "max": round(limit),
        "limited_by": "ingreso" if by_inc < by_val else "valor",
        "base_provisional": bool(case.price and not case.appraisal),
    }
    if case.op not in ("refi", "any_purpose", "reverse"):
        costs = 0 if case.costs_deducted else case.price * p["purchase_costs_pct"]
        needed_equity = case.price + costs - limit
        out.update({"costs": round(costs), "equity_needed": round(needed_equity),
                    "equity_declared": round(case.equity),
                    "equity_gap": round(max(0.0, needed_equity - case.equity))})
    return out


# ---------------------------------------------------------------- números que ve el cliente
def numbers_p10_1(amount, years, params=None):
    x = mix_payment(amount, REF_MIX, years, params)
    return {"X": round(x, -1), "X15": round(x * 1.15, -1)}


def numbers_p10_2(amount, years, params=None):
    a = mix_payment(amount, {"klatz": 1.0}, years, params)
    b = mix_payment(amount, B_MIX, years, params)
    rg = scenario_payment(amount, B_MIX, years, "reasonable_good", params)
    rb = scenario_payment(amount, B_MIX, years, "reasonable_bad", params)
    eg = scenario_payment(amount, B_MIX, years, "extreme_good", params)
    eb = scenario_payment(amount, B_MIX, years, "extreme_bad", params)
    r10 = lambda v: int(round(v, -1))
    return {"A": r10(a), "B": r10(b), "AB": r10(a - b),
            "R1": r10(a - rg), "R2": r10(rb - a), "E1": r10(a - eg), "E2": r10(eb - a)}


def numbers_p9_6(amount, params=None):
    out = {}
    for y in (20, 30):
        x = mix_payment(amount, REF_MIX, y, params)
        out[f"X{y}"] = int(round(x, -1))
        out[f"T{y}"] = int(round(x * y * 12, -3))
    return out


def numbers_p11_5(amount, years, params=None):
    r = mix_rate(REF_MIX, params)
    x = pmt(amount, r, years)
    n = round(years * 12)
    first_equal_principal = amount / n + amount * r / 100 / 12
    total_spitzer = x * n
    total_equal = amount + amount * r / 100 / 12 * (n + 1) / 2
    return {"X": int(round(x, -1)), "Y": int(round(first_equal_principal, -1)),
            "Z": int(round(total_spitzer - total_equal, -3))}


# ---------------------------------------------------------------- perfil T / I / F
def score_cushion_months(months: float) -> float:
    if months >= 12: return 5.0
    if months >= 6: return 3.5
    if months >= 3: return 2.0
    return 0.0


P10_1_PTS = {"no_afecta": 3.0, "me_ajusto": 2.0, "me_cuesta": 0.5, "no_podria": 0.0, "no_se": 0.5}
P10_2_PTS = {"mix": 2.0, "fija": 0.0}


def score_stability(kind: str, *, public_or_permanent: bool = False, years: float = 0,
                    temp: bool = False, yearly_incomes: list | None = None) -> float:
    """Estabilidad 0-2 (calculada, no preguntada)."""
    if kind == "salaried":
        if temp or years < 2:
            return 0.5
        if public_or_permanent and years >= 5:
            return 2.0
        return 1.5
    if kind == "self":
        inc = [v for v in (yearly_incomes or []) if v]
        if len(inc) < 2 or years < 2:
            return 0.0
        mean = sum(inc) / len(inc)
        var = max(abs(v - mean) for v in inc) / mean if mean else 1
        if var < 0.15: return 1.5
        if var <= 0.35: return 1.0
        return 0.0
    if kind == "pension":
        return 2.0
    return 0.5


def income_drop_penalty(pti_after: float, temporary: bool, starts_in_years: float) -> float:
    if pti_after < 0.30: pen = -1.0
    elif pti_after <= 0.40: pen = -2.0
    else: pen = -3.0
    if temporary or starts_in_years > 5:
        pen /= 2
    return pen


def score_T(cushion_months, p10_1, p10_2, stability, drop_penalty=0.0) -> float:
    t = score_cushion_months(cushion_months) + P10_1_PTS[p10_1] + P10_2_PTS[p10_2] + stability + drop_penalty
    return max(0.0, min(12.0, t))


def band(score: float) -> str:
    return "baja" if score <= 4 else ("media" if score <= 8 else "alta")


def inflation_intolerant(p10_3: str, horizon: str, income_drop_permanent_in_term: bool,
                         salary_indexed: str, retires_in_term: bool) -> bool:
    return (p10_3 == "me_molesta" or horizon in ("gt10", "forever") or income_drop_permanent_in_term
            or (salary_indexed == "no" and retires_in_term))


P10_3_PTS = {"me_molesta": 0.0, "entiendo": 6.0, "me_da_igual": 9.0}
I_HORIZON_PTS = {"lt5": 3.0, "5_10": 2.0, "no_se": 1.0, "gt10": 0.0, "forever": 0.0}


def score_I(p10_3: str, horizon: str, income_drop_permanent_in_term: bool, salary_indexed: str,
            retires_in_term: bool) -> tuple:
    """Tolerancia a la inflación (0-12): cuánto puede convivir con una deuda indexada al מדד."""
    parts = {"P10.3": P10_3_PTS.get(p10_3, 2.0), "horizonte": I_HORIZON_PTS.get(horizon, 1.0),
             "ingreso indexado": 3.0 if salary_indexed == "yes" else 0.0,
             "baja permanente de ingresos": -3.0 if income_drop_permanent_in_term else 0.0,
             "jubilación sin ingreso indexado": -1.0 if (retires_in_term and salary_indexed != "yes") else 0.0}
    sc = max(0.0, min(12.0, sum(parts.values())))
    if p10_3 == "me_molesta":      # si dijo que le molesta mucho, manda su respuesta: nada indexado
        sc = min(sc, 4.0)
    return sc, parts


EXPECTED_MONEY = {   # tamaño (% del préstamo) × certeza
    "gt25": {"segura": 4.0, "probable": 3.0, "posible": 1.5},
    "15_25": {"segura": 3.5, "probable": 2.5, "posible": 1.0},
    "5_15": {"segura": 2.5, "probable": 1.5, "posible": 0.5},
    "lt5": {"segura": 1.0, "probable": 0.5, "posible": 0.0},
}
WHEN_MULT = {"lt5": 1.0, "5_10": 0.6, "gt10": 0.25}
HORIZON_PTS = {"lt5": 4.0, "5_10": 2.5, "gt10": 1.0, "forever": 0.0, "no_se": 1.5}


def size_bucket(pct: float) -> str:
    if pct > 0.25: return "gt25"
    if pct >= 0.15: return "15_25"
    if pct >= 0.05: return "5_15"
    return "lt5"


def score_F(horizon, money_amount=0.0, loan=1.0, certainty="", when="", prepay="no", surplus_ratio=0.0) -> float:
    f = HORIZON_PTS.get(horizon, 1.5)
    if money_amount and certainty:
        f += EXPECTED_MONEY[size_bucket(money_amount / loan)][certainty] * WHEN_MULT.get(when, 1.0)
    intent = {"si": 2.0, "puede": 1.0, "no": 0.0}.get(prepay, 0.0)
    if intent:
        cap = 2.0 if surplus_ratio >= 0.15 else (1.0 if surplus_ratio >= 0.05 else 0.0)
        f += intent + cap
    return max(0.0, min(12.0, f))


# ---------------------------------------------------------------- mix y reglas duras
BASE_MIX = {
    "baja": {"klatz": 0.50, "prime": 0.20, "var5": 0.30},
    "media": {"klatz": 0.34, "prime": 0.33, "var5": 0.33},
    "alta": {"klatz": 0.34, "prime": 0.40, "var5": 0.26},
}


def build_mix(amount, years, T, F, *, income, comfortable, max_abs, horizon, intolerant,
              zakaut=0.0, foreign_income_share=0.0, params=None) -> dict:
    p = params or PARAMS
    mix = dict(BASE_MIX[band(T)])
    notes, flags = [], []
    short_fixed = False
    if band(F) == "alta":
        move = min(0.125, mix["var5"])
        mix["var5"] -= move; mix["prime"] += move
        short_fixed = True
        notes.append("flexibilidad alta: 12,5% de variable cada 5 → פריים; plazo del קל\"צ más corto")
    if horizon == "lt5":
        extra = mix["klatz"] - 0.34
        if extra > 0:
            mix["klatz"] = 0.34; mix["prime"] += extra
        short_fixed = True
        notes.append("horizonte < 5 años: fija en el mínimo y con plazo corto")
    # pruebas de estrés: subir קל"צ de a 5% hasta pasar
    def passes(m):
        se = mix_payment(amount, m, years, p, *SCEN["stress_expected"])
        sh = mix_payment(amount, m, years, p, *SCEN["stress_hard"])
        ok_e = se <= min(comfortable or 1e12, p["pti_target"] * income)
        ok_h = sh <= min(max_abs or 1e12, p["pti_legal"] * income)
        return ok_e and ok_h, se, sh
    ok, se, sh = passes(mix)
    base_mix, base_se, base_sh = dict(mix), se, sh
    base_pay = mix_payment(amount, mix, years, p)
    if comfortable and base_pay > comfortable:
        flags.append(f"la cuota base ({round(base_pay)}) ya supera la cuota cómoda ({round(comfortable)}): bajar monto o alargar plazo")
    # tope de fija: no atar al cliente a una tasa fija (comisión de salida y riesgo de baja de tasas)
    fixed_cap = 0.5 if band(F) == "alta" else 2 / 3
    while not ok and mix["klatz"] < fixed_cap - 1e-9:
        step = min(0.05, fixed_cap - mix["klatz"])
        take = min(step, mix["prime"]); mix["prime"] -= take
        rest = step - take
        if rest: mix["var5"] = max(0.0, mix["var5"] - rest)
        mix["klatz"] += step
        ok, se, sh = passes(mix)
        if not notes or not notes[-1].startswith("estrés"):
            notes.append("estrés: se subió el קל\"צ hasta pasar las pruebas")
    if not ok:
        mix, se, sh = base_mix, base_se, base_sh
        notes = [n for n in notes if not n.startswith("estrés")]
        flags.append(f"no pasa las pruebas de estrés ni con {round(fixed_cap * 100)}% fija (tope para no quedar atado si las tasas bajan): "
                     "se deja el mix base; alargar plazo, bajar monto o revisar la cuota máxima en la llamada")
    if mix["klatz"] < 1 / 3:
        mix["klatz"] = 1 / 3
    if foreign_income_share > 0.5:
        flags.append("más del 50% del ingreso en otra moneda: evaluar tramo מט\"ח")
    if not intolerant:
        be = p["rate"]["klatz"] - p["rate"]["katz"]
        if p["inflation_expected"] < be:
            notes.append(f"tolera inflación y la esperada ({p['inflation_expected']}%) < equilibrio ({be:.2f}%): evaluar ק\"צ")
        else:
            notes.append(f"tolera inflación, pero la esperada ({p['inflation_expected']}%) ≥ equilibrio ({be:.2f}%): sin indexados")
    else:
        notes.append("no tolera inflación: sin tramos indexados")
    if zakaut:
        notes.append(f"incluir זכאות por {int(zakaut):,} ₪")
    mix = {k: round(v, 4) for k, v in mix.items()}
    return {"mix": mix, "short_fixed": short_fixed, "stress_expected": round(se), "stress_hard": round(sh),
            "payment": round(mix_payment(amount, mix, years, p)), "notes": notes, "flags": flags}


# ---------------------------------------------------------------- optimizador (búsqueda exhaustiva)
OPT_STEP = 0.05
OPT_TRACKS = ("klatz", "prime", "var5", "katz")
OPT_SCEN = {                 # (prime_shift, anchor_shift, inflación anual % para tramos indexados)
    "base": (0.0, 0.0, None),
    "baja": (-1.5, -1.5, None),
    "baja_fuerte": (-2.5, -2.5, 1.0),
    "suba": (+1.5, +1.5, 4.0),
    "extremo": (+2.5, +2.5, 5.0),
    "inflacion": (0.0, 0.0, 4.0),
}
# escenarios simétricos para el costo esperado
OPT_WEIGHTS = {"base": 0.40, "baja": 0.20, "suba": 0.20, "baja_fuerte": 0.10, "extremo": 0.10}
# probabilidad de salir antes (prepagar / refinanciar) según la flexibilidad F
EXIT_PROB = {"baja": 0.10, "media": 0.30, "alta": 0.60}
EXIT_MONTH = 60
# tope de tramos indexados según la tolerancia a la inflación I
IDX_CAP = {"baja": 0.0, "media": 0.20, "alta": 0.40}


def exit_fee(amount, mix, years, p, drop, at_month=EXIT_MONTH):
    """Comisión de cancelación anticipada (עמלת היוון) estimada de los tramos fijos si el cliente sale en
    `at_month` y las tasas de mercado bajaron `drop` puntos: valor presente de las cuotas que faltan a la
    tasa nueva menos el saldo. פריים y variable cada 5 (en su fecha) no pagan esta comisión."""
    if drop <= 0 or years * 12 <= at_month:
        return 0.0
    rt = rates(p)
    fee = 0.0
    n_left = round(years * 12) - at_month
    for k in ("klatz", "katz"):
        if not mix.get(k):
            continue
        part = amount * mix[k]
        pay = pmt(part, rt[k], years)
        bal = balance_after(part, rt[k], years, at_month)
        r2 = max(0.05, rt[k] - drop) / 100 / 12
        pv = pay * (1 - (1 + r2) ** -n_left) / r2
        fee += max(0.0, pv - bal)
    return fee


def scen_cost(amount, mix, years, p, scen, exit_prob=0.0):
    """Intereses totales en un escenario + comisión de salida esperada si las tasas bajan."""
    ps, an, infl = OPT_SCEN[scen]
    c = _total_cost(amount, mix, years, p, ps, an, infl)
    if ps < 0 and exit_prob:
        c += exit_prob * exit_fee(amount, mix, years, p, -ps)
    return c


def expected_cost(amount, mix, years, p, exit_prob=0.0):
    return sum(w * scen_cost(amount, mix, years, p, s, exit_prob) for s, w in OPT_WEIGHTS.items())


def _grid(tracks, step=OPT_STEP):
    n = round(1 / step)
    def rec(i, left):
        if i == len(tracks) - 1:
            yield (left,)
            return
        for k in range(left + 1):
            for rest in rec(i + 1, left - k):
                yield (k,) + rest
    for combo in rec(0, n):
        yield {t: c * step for t, c in zip(tracks, combo) if c}


def _pay(amount, mix, years, p, ps=0.0, an=0.0, infl=None):
    """Cuota en régimen; los tramos indexados (katz) se llevan a la cuota del año 5 con la inflación dada."""
    base = mix_payment(amount, {k: v for k, v in mix.items() if k != "katz"}, years, p, ps, an)
    if mix.get("katz"):
        i = p["inflation_expected"] if infl is None else infl
        base += pmt(amount * mix["katz"], rates(p)["katz"], years) * (1 + i / 100) ** min(5, years)
    return base


def _total_cost(amount, mix, years, p, ps=0.0, an=0.0, infl=None):
    """Intereses totales del préstamo en un escenario (פריים desplazado toda la vida; variable cada 5
    desplazada desde el mes 60; indexados con la inflación dada o la esperada)."""
    rt = rates(p)
    n = round(years * 12)
    tot = 0.0
    for k, s in mix.items():
        part = amount * s
        if k == "prime":
            tot += pmt(part, rt[k] + ps, years) * n
        elif k == "var5" and an and years > 5:
            bal = balance_after(part, rt[k], years, 60)
            tot += pmt(part, rt[k], years) * 60 + pmt(bal, rt[k] + an, years - 5) * (n - 60)
        elif k == "katz":
            i = p["inflation_expected"] if infl is None else infl
            tot += pmt(part, rt[k] + i, years) * n
        else:
            tot += pmt(part, rt[k], years) * n
    return tot - amount


def optimize_mix(amount, years, rule, *, income, comfortable, max_abs, intolerant, flexible, params=None,
                 term_options=None, exit_prob=0.0, idx_cap=None):
    """Prueba todas las combinaciones de tramos (pasos de 5%) y plazos contra todos los escenarios.

    Riesgo primero: solo acepta combinaciones que cumplen BoI (fija ≥ 1/3), los límites de cuota en
    estrés y que no son más riesgosas que el mix de reglas (`rule`). Entre esas, elige la de menor
    costo total. Devuelve el mejor mix al plazo pedido, la mejor alternativa de plazo y el conteo.
    """
    p = params or PARAMS
    if idx_cap is None:
        idx_cap = 0.0 if intolerant else 1.0
    tracks = OPT_TRACKS if idx_cap > 0 else OPT_TRACKS[:3]
    rmix = rule["mix"]
    r_se, r_sh = _pay(amount, rmix, years, p, *OPT_SCEN["suba"]), _pay(amount, rmix, years, p, *OPT_SCEN["extremo"])
    r_base = _pay(amount, rmix, years, p, *OPT_SCEN["base"])
    r_fixed = rmix.get("klatz", 0) + rmix.get("katz", 0)
    import math
    r_fixed = math.ceil(r_fixed / OPT_STEP - 1e-6) * OPT_STEP          # tolerancia de la grilla
    r_var = 1 - math.floor(rmix.get("klatz", 0) / OPT_STEP + 1e-6) * OPT_STEP - rmix.get("katz", 0)
    r_worst = _total_cost(amount, rmix, years, p, *OPT_SCEN["extremo"])
    r_worst_down = scen_cost(amount, rmix, years, p, "baja_fuerte", exit_prob)
    lim_e = min(comfortable or 1e12, p["pti_target"] * income)
    lim_h = min(max_abs or 1e12, p["pti_legal"] * income)
    terms = sorted(set(term_options or [t for t in range(max(5, int(years) - 5), int(years) + 1)] + [years]))
    mixes = [m for m in _grid(tracks) if m.get("klatz", 0) + m.get("katz", 0) >= 1 / 3 - 1e-9
             and m.get("katz", 0) <= idx_cap + 1e-9]
    evaluated = 0
    best = {}
    for y in terms:
        for m in mixes:
            pays = {s: _pay(amount, m, y, p, *v) for s, v in OPT_SCEN.items()}
            evaluated += len(OPT_SCEN)
            fixed = m.get("klatz", 0) + m.get("katz", 0)
            ok = (pays["suba"] <= lim_e and pays["extremo"] <= lim_h
                  and (pays["suba"] <= r_se * 1.0001 and pays["extremo"] <= r_sh * 1.0001 if y == years else
                       pays["suba"] - pays["base"] <= (r_se - r_base) * 1.0001 + 1
                       and pays["extremo"] - pays["base"] <= (r_sh - r_base) * 1.0001 + 1)
                  and pays["inflacion"] <= max(lim_e, pays["base"]) and (not comfortable or pays["base"] <= comfortable)
                  and (not flexible or fixed <= r_fixed + 1e-9)
                  and (1 - fixed) <= r_var + 1e-9 and m.get("prime", 0) <= rmix.get("prime", 0) + 0.10 + 1e-9)
            if not ok:
                continue
            if y == years and _total_cost(amount, m, y, p, *OPT_SCEN["extremo"]) > r_worst * 1.005:
                continue
            # plazos alternativos: misma estructura de riesgo que el perfil (no cargar más fija para "ahorrar")
            if y != years and fixed > r_fixed + 0.10 + 1e-9:
                continue
            # protección contra la baja de tasas: no peor que el mix de reglas si las tasas caen fuerte
            if y == years and scen_cost(amount, m, y, p, "baja_fuerte", exit_prob) > r_worst_down * 1.005:
                continue
            c = expected_cost(amount, m, y, p, exit_prob)
            if y not in best or c < best[y][0]:
                best[y] = (c, m, pays)
    rule_cost = expected_cost(amount, rmix, years, p, exit_prob)
    out = {"evaluated": evaluated, "mixes": len(mixes), "terms": len(terms), "scenarios": len(OPT_SCEN),
           "rule_cost": round(rule_cost), "found": years in best}
    if years in best:
        c, m, pays = best[years]
        out.update({"mix": {k: round(v, 4) for k, v in m.items()}, "cost": round(c), "saving": round(rule_cost - c),
                    "payment": round(pays["base"]), "stress_expected": round(pays["suba"]), "stress_hard": round(pays["extremo"])})
    shorter = [(y, v) for y, v in best.items() if y < years]
    if shorter and years in best:
        y, (c, m, pays) = min(shorter, key=lambda t: t[0])
        out["shorter"] = {"years": y, "mix": {k: round(v, 4) for k, v in m.items()}, "payment": round(pays["base"]),
                          "saving_vs_best": round(best[years][0] - c)}
    # tabla de costos por escenario (intereses + comisión de salida esperada) para el informe
    def row(m, y):
        return {sc: round(scen_cost(amount, m, y, p, sc, exit_prob)) for sc in OPT_WEIGHTS} | \
               {"esperado": round(expected_cost(amount, m, y, p, exit_prob)),
                "comision_salida_baja_fuerte": round(exit_fee(amount, m, y, p, 2.5))}
    out["exit_prob"] = exit_prob
    out["idx_cap"] = idx_cap
    out["scen_costs"] = {"perfil": row(rmix, years)}
    if years in best:
        out["scen_costs"]["optimizado"] = row(best[years][1], years)
    if out.get("shorter"):
        out["scen_costs"]["alternativa"] = row(out["shorter"]["mix"], out["shorter"]["years"])
    return out
