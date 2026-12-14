"""
Cruce de stock: publicaciones de MercadoLibre contra el stock de Contabilium.

Contesta "que productos estan sin stock en ML y tenemos mercaderia".
SOLO LECTURA: no escribe nada en ML ni en Contabilium.

    python cruce_stock.py            # resumen en pantalla + cruce_stock.csv

Metodo (el mismo de las reposiciones de ago-nov 2026):

- Stock nuestro = StockConReservas (fisico menos reservado) de los depositos
  VENTAS (832) y MFLEX (872). No es el StockActual de la ficha.
- Regla vigente para cargar en ML (2-nov-2026): max(MFLEX, 10% de VENTAS),
  redondeado para abajo. Packs "x N unidades": se divide por N.
- Match de SKU: exacto y despues normalizado (sin espacios, coma = punto,
  mayusculas). El lote `<SKU>-L.<n>` cuenta como stock del SKU.
- Los espejos comparten pozo (user_product_id): la cantidad se escribe una
  vez por pozo, no por publicacion.
"""
import csv
import math
import re
import sys
import time
from collections import defaultdict

import requests

import almacen
from catalogo import sku_del_atributo
from meli import Meli

BASE_CB = "https://rest.contabilium.com.uy"
USER_AGENT = "GSU-MercadoLibre/1.0"
DEPOSITOS = {"VENTAS": 832, "MFLEX": 872}
ATRIBUTOS = ["id", "title", "status", "sub_status", "available_quantity", "price",
             "attributes", "user_product_id", "catalog_listing", "permalink"]


# ------------------------------------------------------------ Contabilium

def _token_cb():
    cfg = almacen._seccion("contabilium")
    for intento in range(6):
        r = requests.post(
            f"{BASE_CB}/token",
            headers={"Content-Type": "application/x-www-form-urlencoded",
                     "User-Agent": USER_AGENT},
            data={"grant_type": "client_credentials",
                  "client_id": cfg["client_id"],
                  "client_secret": cfg["client_secret"]},
            timeout=60)
        if r.status_code == 200:
            return r.json()["access_token"]
        if r.status_code == 429:  # Cloudflare 1015: pasa en unos minutos
            time.sleep(30 * (intento + 1))
            continue
        raise RuntimeError(f"Contabilium /token -> HTTP {r.status_code}: {r.text[:200]}")
    raise RuntimeError("Contabilium sigue en 429 despues de reintentar")


def codigos_combo(token):
    """Codigos de los conceptos Tipo Combo. getStockByDeposito los lista con el
    stock DERIVADO de sus componentes (lo armable): sumarlos cuenta la misma
    mercaderia dos veces (SGC H 12 = SGC H 12-L.5 daba el doble, 14/12/2026)."""
    cab = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    combos, pagina = set(), 1
    while pagina < 200:
        for intento in range(5):
            r = requests.get(f"{BASE_CB}/api/conceptos/search", headers=cab,
                             params={"page": pagina}, timeout=60)
            if r.status_code == 429:
                time.sleep(5 * (intento + 1))
                continue
            break
        if r.status_code != 200:
            raise RuntimeError(f"conceptos/search pag {pagina} -> HTTP {r.status_code}: {r.text[:200]}")
        items = r.json().get("Items") or []
        if not items:
            break
        combos |= {str(c.get("Codigo") or "").strip().upper() for c in items if c.get("Tipo") == "Combo"}
        pagina += 1
    return combos


_COMBOS = {}


def sin_lote(cod):
    """'SGC H 12-L.5' y 'SGC CBO 6 E L.6E02' cuentan como el SKU sin el lote."""
    # El punto final tambien se va: el combo 'SGC CBO 6 E.' es el lote 'SGC CBO 6 E L.6E02'.
    return re.sub(r"(-L\.\d+|\s+L\.\w+)$", "", (cod or "").strip()).rstrip(".").strip()


def stock_por_deposito(token, dep_id):
    """{Codigo: StockConReservas}, SIN los combos (ver codigos_combo).
    TotalPage en CB UY es el tamano de pagina."""
    if token not in _COMBOS:
        _COMBOS[token] = codigos_combo(token)
    combos = _COMBOS[token]
    cab = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    salida, n, pagina = {}, 0, 1
    while pagina < 500:
        for intento in range(5):
            r = requests.get(f"{BASE_CB}/api/inventarios/getStockByDeposito",
                             headers=cab, params={"id": dep_id, "page": pagina},
                             timeout=60)
            if r.status_code == 429:
                time.sleep(5 * (intento + 1))
                continue
            break
        if r.status_code != 200:
            # Una pagina fallida NO es fin de datos: cortar con error.
            raise RuntimeError(f"getStockByDeposito {dep_id} pag {pagina} -> "
                               f"HTTP {r.status_code}: {r.text[:200]}")
        cuerpo = r.json()
        items = cuerpo.get("Items") or []
        if not items:
            break
        for it in items:
            cod = str(it.get("Codigo") or "").strip()
            if cod and cod.upper() not in combos:
                salida[cod] = salida.get(cod, 0) + float(it.get("StockConReservas") or 0)
        n += len(items)
        if n >= (cuerpo.get("TotalItems") or 0):
            break
        pagina += 1
        time.sleep(0.3)
    return salida


def norm(sku):
    return re.sub(r"\s+", "", str(sku or "")).upper().replace(",", ".")


# ------------------------------------------------------------ MercadoLibre

def publicaciones(ml):
    ids = list(ml.scan_items())
    pubs = {p["id"]: p for p in ml.items_detalle(ids, ATRIBUTOS)}
    # El multiget a veces da 500 en algunas: reintentar de a una, si no el
    # cruce se saltea publicaciones en silencio.
    faltan = [i for i in ids if i not in pubs]
    for i in faltan:
        try:
            pubs[i] = ml.get(f"/items/{i}", attributes=",".join(ATRIBUTOS))
        except Exception as e:  # noqa: BLE001
            print(f"  no se pudo leer {i}: {e}")
    return ids, list(pubs.values())


PACK_SKU = re.compile(r"\s+x\s*(\d+)\s*unidades\s*$", re.I)


def unidades_del_pack(pub):
    # Los packs creados por packs.py llevan "<SKU> x N unidades" en el SKU y
    # "Pack N Unidades" en el titulo; los viejos, "x N unidades" en el titulo.
    m = PACK_SKU.search(sku_del_atributo(pub) or "")
    if not m:
        m = re.search(r"\b(?:x|pack)\s*(\d+)\s*unidades\b", pub.get("title") or "", re.I)
    return int(m.group(1)) if m else 1


def sku_base(sku):
    """El SKU del suelto: a un pack se le saca el ' x N unidades'."""
    return PACK_SKU.sub("", sku or "").strip()


# ------------------------------------------------------------ cruce

def main():
    ml = Meli(verbose=False)
    print("Leyendo publicaciones de ML...")
    ids, pubs = publicaciones(ml)
    print(f"  {len(pubs)} de {len(ids)} publicaciones leidas")

    print("Leyendo stock de Contabilium (VENTAS + MFLEX)...")
    tok = _token_cb()
    dep = {nombre: stock_por_deposito(tok, i) for nombre, i in DEPOSITOS.items()}
    idx = defaultdict(lambda: {"VENTAS": 0.0, "MFLEX": 0.0})
    for nombre, d in dep.items():
        for cod, q in d.items():
            # El lote cuenta como el SKU: "SGC H 12-L.5" y tambien
            # "SGC CBO 6 E L.6E02" (con espacio y letras; ojo que el lote
            # puede llevar letras que el SKU publicado no tiene).
            base = sin_lote(cod)
            idx[norm(base)][nombre] += q
    print(f"  VENTAS {len(dep['VENTAS'])} conceptos, MFLEX {len(dep['MFLEX'])}")

    por_sku = defaultdict(list)
    sin_sku = 0
    for p in pubs:
        sku = sku_del_atributo(p)
        if not sku:
            sin_sku += 1
            continue
        por_sku[sku].append(p)

    filas = []
    for sku, ps in por_sku.items():
        st = idx.get(norm(sin_lote(sku_base(sku))))
        ventas = st["VENTAS"] if st else 0
        mflex = st["MFLEX"] if st else 0
        if ventas + mflex <= 0:
            continue
        activas_con_stock = [p for p in ps if p["status"] == "active"
                             and (p.get("available_quantity") or 0) > 0]
        if activas_con_stock:
            continue  # el SKU vende por alguna publicacion: no es el caso
        regla = max(math.floor(mflex), math.floor(ventas * 0.10))
        for p in ps:
            filas.append({
                "sku": sku,
                "publicacion": p["id"],
                "titulo": p.get("title"),
                "estado": p["status"],
                "sub_estado": ",".join(p.get("sub_status") or []),
                "cantidad_ml": p.get("available_quantity") or 0,
                "pozo": p.get("user_product_id") or "",
                "ventas_cb": int(ventas),
                "mflex_cb": int(mflex),
                "regla_a_cargar": regla // unidades_del_pack(p),
                "link": p.get("permalink") or "",
            })

    filas.sort(key=lambda f: (-(f["ventas_cb"] + f["mflex_cb"]), f["sku"]))
    with open("cruce_stock.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]) if filas else ["sku"])
        w.writeheader()
        w.writerows(filas)

    skus = defaultdict(list)
    for f in filas:
        skus[f["sku"]].append(f)

    def grupo(fs):
        est = {f["estado"] for f in fs}
        if "under_review" in est and not (est - {"under_review"}):
            return "en revision (solo se arregla por el panel)"
        if any(f["regla_a_cargar"] > 0 and f["estado"] != "under_review" for f in fs):
            return "reponible por API"
        return "stock chico: la regla da 0"

    grupos = defaultdict(list)
    for sku, fs in skus.items():
        grupos[grupo(fs)].append((sku, fs))

    print(f"\nSKU sin stock vendible en ML y con mercaderia nuestra: {len(skus)} "
          f"({len(filas)} publicaciones). Sin SKU en ML: {sin_sku}.")
    for nombre, lista in grupos.items():
        u = sum(fs[0]["ventas_cb"] + fs[0]["mflex_cb"] for _, fs in lista)
        print(f"\n== {nombre}: {len(lista)} SKU, {u:,} u ==".replace(",", "."))
        for sku, fs in lista:
            f = fs[0]
            estados = ", ".join(sorted({x['estado'] + ('/' + x['sub_estado'] if x['sub_estado'] else '') for x in fs}))
            print(f"  {sku:<22} VENTAS {f['ventas_cb']:>6}  MFLEX {f['mflex_cb']:>5}  "
                  f"regla {f['regla_a_cargar']:>4}  {len(fs)} pub  [{estados}]  "
                  f"{(f['titulo'] or '')[:45]}")
    print("\nDetalle por publicacion en cruce_stock.csv")


if __name__ == "__main__":
    sys.exit(main())
