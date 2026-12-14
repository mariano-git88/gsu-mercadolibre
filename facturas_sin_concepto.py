"""
Facturas de MercadoLibre en Contabilium con lineas SIN concepto.

El integrador ML -> Contabilium busca el SELLER_SKU como codigo de concepto
(sin distinguir mayusculas, pero SI coma de punto y espacios). Si no lo
encuentra, factura igual y la linea queda con Codigo vacio: esa venta NO
descuenta stock y no avisa. Este script las encuentra.

    python facturas_sin_concepto.py            # ultimos 7 dias
    python facturas_sin_concepto.py 90         # ultimos 90 dias

Sale con codigo 1 si encuentra alguna (sirve para un cron).
No detecta los combos VACIOS (concepto Combo sin Items, ej. SGC H 12): esos
si matchean pero tampoco descuentan nada.
"""
import sys
import time
from datetime import date, timedelta

import requests

import cruce_stock as cs


def _get(h, ruta, **params):
    for intento in range(5):
        r = requests.get(cs.BASE_CB + ruta, headers=h, params=params, timeout=60)
        if r.status_code == 429:
            time.sleep(10 * (intento + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def sin_concepto(dias=7):
    h = {"Authorization": f"Bearer {cs._token_cb()}", "User-Agent": cs.USER_AGENT}
    desde, hasta = (date.today() - timedelta(days=dias)).isoformat(), date.today().isoformat()
    cabezas, pagina = [], 1
    while pagina < 200:
        items = _get(h, "/api/comprobantes/search", page=pagina,
                     fechaDesde=desde, fechaHasta=hasta).get("Items") or []
        if not items:
            break
        cabezas += [c for c in items if c.get("Origen") == "MercadoLibre"]
        pagina += 1
    malas = []
    for c in cabezas:
        d = _get(h, f"/api/comprobantes/{c['Id']}")
        for i in d.get("Items") or []:
            if not (i.get("Codigo") or "").strip():
                malas.append(dict(fecha=c["FechaEmision"][:10], numero=c["Numero"],
                                  orden_ml=c.get("IDVentaIntegracion"), cantidad=i.get("Cantidad"),
                                  concepto=i.get("Concepto")))
        time.sleep(0.2)
    return len(cabezas), malas


def main():
    dias = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    n, malas = sin_concepto(dias)
    print(f"{n} facturas de MercadoLibre en {dias} dias; {len(malas)} lineas sin concepto")
    for m in malas:
        print(f"  {m['fecha']} {m['numero']} orden {m['orden_ml']}  {m['cantidad']:g} x {m['concepto']}")
    if malas:
        print("Esas ventas no descontaron stock: revisar el SKU de la publicacion y ajustar a mano.")
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())
