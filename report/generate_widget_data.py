"""Small JSON for the iPhone widget: Visa vs Mastercard share of card spend.

Usage: python report/generate_widget_data.py sfc_dashboard.html docs/widget.json
Reads the arrays embedded in the dashboard (RAW_TOTAL / RAW_CREDITO / RAW_DEBITO).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from generate_resumen import Datos, cargar, pasos_waterfall  # noqa: E402


def r1(x):
    return round(x, 1)


def main(src, dst):
    d = Datos(cargar(src))
    meses = d.meses
    last = meses[-1]
    y, m = int(last[:4]), int(last[5:7])
    ytd = [x for x in meses if x[:4] == str(y) and int(x[5:7]) <= m]
    ytd_prev = [x for x in meses if x[:4] == str(y - 1) and int(x[5:7]) <= m]

    def scope(esc):
        a, b = d.cuota(ytd, esc), d.cuota(ytd_prev, esc)
        return {
            "visa": r1(a["VISA"]), "mc": r1(a["MASTERCARD"]),
            "visaYoY": round(a["VISA"] - b["VISA"], 1), "mcYoY": round(a["MASTERCARD"] - b["MASTERCARD"], 1),
        }

    monthly = []
    for x in meses[-24:]:
        t, c, dd = d.cuota([x], "T"), d.cuota([x], "C"), d.cuota([x], "D")
        monthly.append({"m": x, "visa": r1(t["VISA"]), "mc": r1(t["MASTERCARD"]),
                        "credit": r1(c["VISA"]), "debit": r1(dd["VISA"])})

    def bridge(f):
        a, b = d.cuota(ytd)[f], d.cuota(ytd_prev)[f]
        steps, _, _ = pasos_waterfall(d.aportes(ytd_prev, ytd, f), a - b, 3)
        return {"start": round(b, 2), "end": round(a, 2),
                "steps": [{"name": s["name"], "val": round(s["val"], 2)} for s in steps]}

    out = {
        "cut": last,
        "period": f"{y}-01..{last}",
        "total": scope("T"), "credit": scope("C"), "debit": scope("D"),
        "monthly": monthly,
        "years": [y - 1, y],
        "waterfall": {"visa": bridge("VISA"), "mc": bridge("MASTERCARD")},
        "url": "https://danielcastaed.github.io/visa-intelligence/",
    }
    Path(dst).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"widget data → {dst}: cut {last}, Visa {out['total']['visa']}%")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
