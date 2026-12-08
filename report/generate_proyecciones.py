#!/usr/bin/env python3
"""Genera docs/proyecciones.html: posiciones de mercado de todos los emisores,
heatmap de participación proyectado a 5 años y escenarios Visa vs Mastercard.

Lee los datos embebidos en el dashboard (RAW_CREDITO / RAW_DEBITO), los agrega por
emisor en ventanas de 12 meses que terminan en el último mes disponible y los
inserta en report/proyecciones_template.html. Las proyecciones se calculan en el
navegador, así que los supuestos se pueden mover en la página.

Uso:
    python report/generate_proyecciones.py [dashboard.html] [salida.html]
    (por defecto: docs/index.html -> docs/proyecciones.html)
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_resumen import EVENTOS, banco, cargar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "proyecciones_template.html"

RETAIL = {"BANCO FALABELLA S.A.", "TUYA S.A C.F", "BANCO SERFINANZA S.A."}
BANCOS = {
    "BANCOLOMBIA S.A.", "BANCO DAVIVIENDA S.A.", "SCOTIABANK COLPATRIA S.A.", "BANCO DE BOGOTA S. A.",
    "BANCO BILBAO VIZCAYA ARGENTARIA COLOMBIA S.A. BBVA COLOMBIA", "BANCO DE OCCIDENTE S.A.",
    "ITAU CORPBANCA COLOMBIA S.A.", "BANCO COMERCIAL AV VILLAS S.A.", "BANCO CAJA SOCIAL S.A.",
    "BANCO POPULAR S.A.", "CITIBANK - COLOMBIA S.A.", "BANCO GNB SUDAMERIS S.A.",
    "BANCO AGRARIO DE COLOMBIA S.A.", "BANCO COOMEVA S.A.", "BANCO PICHINCHA S.A.",
}
FIRST_YEAR = 2019

# Emisores que se pueden ver sumados en la página (historia incluida), para comparar peras con peras
# cuando hay integraciones o separaciones de reporte. "desde": mes desde el cual la vista sumada es la
# predeterminada (None = solo si el usuario la activa).
UNIONES = {
    "cibest": {"name": "Bancolombia + Nequi", "g": "B", "desde": None,
               "members": ["BANCOLOMBIA S.A.", "NEQUI (Bancolombia)"]},
    "davi": {"name": "Davivienda + Scotiabank", "g": "B", "desde": "2026-11",
             "members": ["BANCO DAVIVIENDA S.A.", "SCOTIABANK COLPATRIA S.A."]},
}


def grupo(ent):
    if ent in RETAIL:
        return "R"
    if ent in BANCOS:
        return "B"
    return "F"  # pequeños y fintech (Nu, Nequi, Lulo, Bold, cooperativas, microfinancieras…)


def red(fr):
    return {"VISA": 0, "MASTERCARD": 1}.get(fr, 2)


def pv(r):
    return (r.get("MTO_COMPRAS_NAL") or 0) + (r.get("MTO_COMPRAS_EXT") or 0)


def mes_menos(m, n):
    y, mm = int(m[:4]), int(m[5:])
    k = y * 12 + (mm - 1) - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def construir(raw):
    filas = {"c": raw["RAW_CREDITO"], "d": raw["RAW_DEBITO"]}
    asof = max(r["MES"] for r in filas["c"] + filas["d"])
    last_year = int(asof[:4])
    years = list(range(FIRST_YEAR, last_year + 1))

    def ventana(m):  # año de la ventana de 12 meses que termina en el mes de asof
        y = int(m[:4])
        return y if m[5:] <= asof[5:] else y + 1

    agg = {p: collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0, 0.0])) for p in "cd"}
    rec3 = {p: collections.defaultdict(lambda: [0.0, 0.0]) for p in "cd"}  # [últimos 3 meses, mismos 3 meses año previo]
    cards = {p: collections.defaultdict(float) for p in "cd"}
    ult3 = {mes_menos(asof, i) for i in range(3)}
    prev3 = {mes_menos(asof, 12 + i) for i in range(3)}
    for p, rows in filas.items():
        for r in rows:
            y = ventana(r["MES"])
            v = pv(r)
            if FIRST_YEAR <= y <= last_year:
                agg[p][r["ENTIDAD"]][y][red(r["FRANQUICIA"])] += v
            if r["MES"] in ult3:
                rec3[p][r["ENTIDAD"]][0] += v
            elif r["MES"] in prev3:
                rec3[p][r["ENTIDAD"]][1] += v
            if r["MES"] == asof:
                cards[p][r["ENTIDAD"]] += r.get("VIGENTES_FECHA_CORTE") or 0

    ents = set(agg["c"]) | set(agg["d"])
    issuers = []
    for e in ents:
        tot_last = sum(sum(agg[p][e][last_year]) for p in "cd")
        if tot_last <= 0:
            continue
        it = {"name": banco(e), "g": grupo(e), "raw": e}
        for p in "cd":
            it[p] = [[round(x / 1e9, 1) for x in agg[p][e][y]] for y in years]
            a, b = rec3[p][e]
            it[p + "g"] = round(a / b - 1, 4) if b > 0 else None
            it[p + "k"] = int(cards[p][e])
        issuers.append(it)
    issuers.sort(key=lambda i: -sum(sum(i[p][-1]) for p in "cd"))

    uniones = {}
    for k, u in UNIONES.items():
        it = {"name": u["name"], "g": u["g"], "raw": k.upper()}
        for p in "cd":
            it[p] = [[round(sum(agg[p][e][y][j] for e in u["members"]) / 1e9, 1) for j in range(3)] for y in years]
            a = sum(rec3[p][e][0] for e in u["members"])
            b = sum(rec3[p][e][1] for e in u["members"])
            it[p + "g"] = round(a / b - 1, 4) if b > 0 else None
            it[p + "k"] = int(sum(cards[p][e] for e in u["members"]))
        uniones[k] = {"issuer": it, "members": u["members"],
                      "default": bool(u["desde"] and asof >= u["desde"])}

    mkt = {}
    for p in "cd":
        a = sum(v[0] for v in rec3[p].values())
        b = sum(v[1] for v in rec3[p].values())
        mkt[p] = round(a / b - 1, 4) if b else 0
    notas = [e["nota"] for e in EVENTOS]
    return {"asof": asof, "years": years, "issuers": issuers, "uniones": uniones, "mkt": mkt, "notas": notas}


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "index.html"
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "proyecciones.html"
    data = construir(cargar(src))
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("/*__DATA__*/null", payload)
    dst.write_text(html, encoding="utf-8")
    print(f"✅ {dst} — {len(data['issuers'])} emisores, corte {data['asof']}")


if __name__ == "__main__":
    main()
