#!/usr/bin/env python3
"""
Packs de varias unidades del mismo producto, para pasar el escalon de $1.000.

    python packs.py                  -> plan en pantalla (no escribe nada)
    python packs.py --hacerlo        -> publica el plan
    python packs.py --hacerlo 1      -> publica solo el primero (prueba)

Por que existen en Uruguay
--------------------------
En MLU, abajo de $1.000 **ninguna** publicacion tiene envio gratis y arriba
**todas** lo tienen (medido ago-2026). El ticket promedio ronda $1.200 y la
mayoria del catalogo propio cuesta $200-$900: el comprador de un burlete de
$316 paga el envio aparte. Un pack que pase los $1.000 le da envio gratis, y
el envio que paga el vendedor (~$160) se reparte entre varias unidades.

Reglas (decididas con datos, no supuestas)
------------------------------------------
- **Piso de marca**: el pack nunca va debajo de N x Costo x 1,85
  (`lista_gsu`). Muchos sueltos ya estan debajo del piso; para esos el pack
  sale MAS caro por unidad que el suelto, y por eso el plan los descarta si la
  diferencia pasa del 6% (lo que el envio gratis compensa).
- **N** = el minimo que, con 5% de descuento, llega a $1.000. Entre 2 y 6.
- **Stock**: 20% de lo armable con VENTAS, tope 50, y cero es valido. El pack
  y el suelto salen del mismo deposito; publicar todo lo armable lo publica
  dos veces (ver CRAFTERS, `feedback_stock_publicado_dos_veces`).
- **Retiro en persona**: solo AQUALAF, BOSCH, DREMEL o SKU SPS (Mariano,
  7/12/2026). Los packs de marcas propias salen sin retiro.
- **SKU**: `<SKU del suelto> X <N> UNIDADES` (mayusculas, como el combo); `cruce_stock.py` lo reconoce y
  divide por N.
- **Combo en Contabilium ANTES de publicar** (`combos_contabilium`): el
  integrador factura buscando el SKU como codigo de concepto; sin el combo
  factura igual pero no descuenta stock (paso el 9/12/2026). Si el combo no
  se puede armar (el suelto no existe o es otro combo), el pack no se publica.

Trampas de POST /items heredadas de CRAFTERS: el GTIN se hereda del suelto,
los atributos se copian TODOS, no se manda `title` (lo arma `family_name`, 60
caracteres), y la garantia va en `sale_terms`. En Uruguay no hay
`official_store_id`.
"""

import collections
import copy
import math
import re
import sys
import time
from datetime import datetime, timedelta

import cruce_stock as cs
import combos_contabilium
import costos_gsu
import lista_gsu
from catalogo import sku_del_atributo
from meli import Meli, MeliError, registrar_auditoria
from ventas import traer_ordenes

SALTAR = ("SELLER_SKU",)
LARGO_NOMBRE = 60
ESCALON = 1000
DESCUENTO = 0.05
MAX_SOBREPRECIO = 0.06   # el pack puede salir hasta 6% mas caro por unidad
ENVIO_VENDEDOR = 250     # /users/{id}/shipping_options/free da list_cost $250 (<1 kg) a $295 (2 kg) con precio $1.200 (10-dic-2026). Conservador.
COMISION = 0.15          # gold_special MLU: medido 14,5-15% en /sites/MLU/listing_prices (8-dic-2026)
PARTE, TOPE_PACKS = 0.20, 50
MIN_VENTAS_90D = 2
MARCAS_PROPIAS = lista_gsu.MARCAS_PROPIAS
PALABRAS_PACK = re.compile(r"\bx\s*\d+\s*unidades\b|\bpack\b|\bkit\b|\bcombo\b|\bset\b", re.I)


def cargo_fijo(precio):
    return 15 if precio < 500 else 25 if precio < 750 else 40 if precio < 1000 else 0


def stock_del_pack(stock_suelto, unidades):
    armables = int(stock_suelto or 0) // int(unidades)
    if armables < 1:
        return 0
    return max(1, min(int(armables * PARTE), TOPE_PACKS))


RELLENO = {"de", "del", "la", "el", "para", "color", "con", "y", "-", "en"}


def _nombre(titulo, unidades):
    """
    `family_name` del pack (60 caracteres; ML no deja cambiarlo despues).

    Primero se sacan palabras de relleno y despues, si sigue largo, se corta
    en un espacio. Cortar a mitad de palabra dejo un "Perfi" y perder el
    "Perfil P" confunde un burlete con otro.
    """
    sufijo = f" Pack x{unidades}"
    lugar = LARGO_NOMBRE - len(sufijo)
    palabras = titulo.split()
    if len(" ".join(palabras)) > lugar:
        palabras = [w for k, w in enumerate(palabras) if k == 0 or w.lower() not in RELLENO]
    texto = " ".join(palabras)
    if len(texto) > lugar:
        texto = texto[:lugar + 1].rsplit(" ", 1)[0]
    return texto.strip() + sufijo


def _marca(p):
    for a in p.get("attributes") or []:
        if a.get("id") == "BRAND":
            return (a.get("value_name") or "").strip().upper()
    return ""


def con_retiro(p):
    m, s = _marca(p), (sku_del_atributo(p) or "").strip().upper()
    return any(x in m for x in ("AQUALAF", "BOSCH", "DREMEL")) or s.startswith("SPS")


def plan(ml, callback=print):
    """Lista de packs a crear, con la cuenta de cada uno. Solo lee."""
    callback("Leyendo publicaciones...")
    ids, pubs = cs.publicaciones(ml)
    # cs.publicaciones reintenta de a una lo que el multiget no devuelve
    # (403 ResourceDeprecated al azar desde nov-2026).
    full = {p["id"]: p for p in pubs}
    callback("Leyendo stock, lista y costos de Contabilium...")
    tok = cs._token_cb()
    ventas = collections.defaultdict(float)
    for k, v in cs.stock_por_deposito(tok, cs.DEPOSITOS["VENTAS"]).items():
        ventas[cs.norm(re.sub(r"-L\.\d+$", "", k))] += v
    lista = {cs.norm(k): v for k, v in lista_gsu.traer_lista().items()}
    costos = {cs.norm(k): float(v) for k, v in costos_gsu.vigentes().items()}
    callback("Leyendo ventas de 90 dias...")
    u90 = collections.Counter()
    for o in traer_ordenes(ml, datetime.now() - timedelta(days=90), datetime.now()):
        if o["status"] in ("paid", "partially_refunded"):
            for it in o["order_items"]:
                u90[cs.norm(cs.sku_base(it["item"].get("seller_sku") or ""))] += it["quantity"]

    ya_tienen_pack = {cs.norm(cs.sku_base(sku_del_atributo(p) or ""))
                      for p in full.values()
                      if cs.unidades_del_pack(p) > 1 and p.get("status") != "closed"}
    base = {}
    for p in full.values():
        s = cs.norm(sku_del_atributo(p) or "")
        if (p["status"] != "active" or _marca(p) not in MARCAS_PROPIAS
                or not s or s in ya_tienen_pack or PALABRAS_PACK.search(p["title"])
                or float(p["price"]) >= ESCALON):
            continue
        # base: la tradicional antes que la de catalogo
        if s not in base or (base[s].get("catalog_listing") and not p.get("catalog_listing")):
            base[s] = p

    filas = []
    for s, p in base.items():
        precio = float(p["price"])
        n = math.ceil(ESCALON / (precio * (1 - DESCUENTO)))
        costo = costos.get(s)
        if not 2 <= n <= 6 or costo is None or s not in lista:
            continue
        piso = lista[s] * 1.85
        total = max(math.ceil(n * precio * (1 - DESCUENTO)), ESCALON, math.ceil(n * piso))
        sobre = total / (n * precio) - 1
        cont_suelto = (precio - COMISION * precio - cargo_fijo(precio)) / 1.22 - costo
        cont_pack = (total - COMISION * total - ENVIO_VENDEDOR) / 1.22 / n - costo
        stock = stock_del_pack(ventas.get(s, 0), n)
        motivo = ("" if u90[s] >= MIN_VENTAS_90D else "vende poco") \
            or ("" if sobre <= MAX_SOBREPRECIO else f"el piso lo deja {sobre:.0%} mas caro por unidad") \
            or ("" if stock >= 2 else "no alcanza el stock") \
            or ("" if cont_pack > 0 else "pierde plata")
        filas.append(dict(sku=s, item=p["id"], titulo=p["title"], precio=precio,
                          unidades=n, precio_pack=total, sobreprecio=round(sobre, 3),
                          cont_unit_suelto=round(cont_suelto), cont_unit_pack=round(cont_pack),
                          ventas_90d=u90[s], stock_ventas=int(ventas.get(s, 0)),
                          stock_pack=stock, va=not motivo, motivo=motivo))
    filas.sort(key=lambda f: (-f["ventas_90d"], -f["stock_ventas"]))
    return filas


def _num(valor):
    m = re.match(r"\s*([\d.,]+)\s*(\w+)", str(valor or ""))
    if not m:
        return None, None
    return float(m.group(1).replace(",", ".")), m.group(2)


def medidas_del_pack(d, unidades):
    """
    SELLER_PACKAGE_* del pack a partir de las del suelto: peso x N y la medida
    mas fina x N (las unidades apiladas). ML las exige para publicar. Si el
    suelto no las tiene, NO se inventan: el pack no se publica.
    """
    med = {a["id"]: a.get("value_name") for a in d.get("attributes") or []
           if a.get("id", "").startswith("SELLER_PACKAGE_")}
    lados = {k: _num(med.get(f"SELLER_PACKAGE_{k}")) for k in ("HEIGHT", "WIDTH", "LENGTH")}
    peso, up = _num(med.get("SELLER_PACKAGE_WEIGHT"))
    if peso is None or any(v[0] is None for v in lados.values()):
        raise MeliError("el suelto no tiene medidas de paquete (SELLER_PACKAGE_*): no se inventan")
    fino = min(lados, key=lambda k: lados[k][0])
    out = []
    for k, (v, u) in lados.items():
        v = v * unidades if k == fino else v
        out.append({"id": f"SELLER_PACKAGE_{k}", "value_name": f"{math.ceil(v)} {u}"})
    out.append({"id": "SELLER_PACKAGE_WEIGHT", "value_name": f"{math.ceil(peso * unidades)} {up}"})
    return out


def crear_pack(ml, item_base, unidades, precio, stock, nota=""):
    """Publica el pack y lo deja ACTIVO. Devuelve el id nuevo."""
    d = ml.get(f"/items/{item_base}")
    sku = (sku_del_atributo(d) or "").strip()
    if not sku:
        raise MeliError("el suelto no tiene SKU")
    att = []
    for a in d.get("attributes") or []:
        if a.get("id") in SALTAR or (a.get("value_id") is None and not a.get("value_name")):
            continue
        x = {"id": a["id"]}
        if a.get("value_id") is not None:
            x["value_id"] = a["value_id"]
        if a.get("value_name"):
            x["value_name"] = a["value_name"]
        att.append(x)
    att = [a for a in att if not a["id"].startswith("SELLER_PACKAGE_")]
    att += medidas_del_pack(d, unidades)
    # En MAYUSCULAS: Contabilium guarda asi el codigo del combo, y el SKU de ML
    # tiene que ser identico para que el integrador lo encuentre.
    sku_pack = f"{sku} X {unidades} UNIDADES"
    try:
        estado, detalle = combos_contabilium.asegurar_combo(
            combos_contabilium.Contabilium(), sku_pack, aplicar=True)
    except Exception as e:  # noqa: BLE001 - Contabilium caido no tiene que matar el lote
        estado, detalle = "error", str(e)
    if estado not in ("creado", "ya_estaba"):
        raise MeliError(f"sin combo en Contabilium ({estado}: {detalle}); no se publica")
    att.append({"id": "SELLER_SKU", "value_name": sku_pack})
    envio = {"mode": d["shipping"].get("mode"), "local_pick_up": con_retiro(d),
             "free_shipping": precio >= ESCALON}
    cuerpo = {
        "category_id": d["category_id"], "price": precio, "currency_id": d["currency_id"],
        "available_quantity": stock, "buying_mode": "buy_it_now", "condition": "new",
        "listing_type_id": d["listing_type_id"],
        # Del TITULO, no del family_name del suelto: hay family_name raros
        # ("Suprabond Ventana 200cm X 200cm") que perdian "Mosquitero".
        "family_name": _nombre(d["title"], unidades),
        "pictures": [{"id": p["id"]} for p in (d.get("pictures") or [])[:10]],
        "attributes": att, "sale_terms": copy.deepcopy(d.get("sale_terms") or []),
        "shipping": envio,
    }
    r = ml.post("/items", payload=cuerpo)
    nuevo = r.get("id")
    if not nuevo:
        raise MeliError(f"ML no devolvio id: {r}")
    try:
        texto = (ml.get(f"/items/{item_base}/description").get("plain_text") or "").strip()
        if texto:
            ml.post(f"/items/{nuevo}/description",
                    payload={"plain_text": f"Pack por {unidades} unidades.\n\n{texto}"})
    except MeliError as e:
        print(f"  aviso: sin descripcion en {nuevo}: {e}")
    registrar_auditoria(nuevo, {"alta_pack": sku_pack}, {}, {"alta_pack": f"{sku_pack} ${precio} x{stock}"},
                        "OK", "claude", nota or f"pack de {item_base}")
    return nuevo, sku_pack


def main():
    hacerlo = "--hacerlo" in sys.argv
    tope = next((int(a) for a in sys.argv[1:] if a.isdigit()), None)
    ml = Meli(verbose=False)
    filas = plan(ml)
    van = [f for f in filas if f["va"]]
    descartes = collections.Counter(re.sub(r"\d+%", "N%", f["motivo"]) for f in filas if not f["va"])
    print(f"\n{len(filas)} candidatos, {len(van)} van. Descartes: {dict(descartes)}")
    for f in van[:tope] if tope else van:
        print(f"  {f['unidades']}x {f['sku']:<14} ${f['precio']:>5.0f} -> pack ${f['precio_pack']:>5} "
              f"({f['sobreprecio']:+.0%}/u)  contrib/u {f['cont_unit_suelto']} -> {f['cont_unit_pack']}  "
              f"stock {f['stock_pack']}  vendio {f['ventas_90d']}")
    if not hacerlo:
        print("\n(simulacro: agrega --hacerlo para publicar)")
        return 0
    for f in van[:tope] if tope else van:
        try:
            nuevo, sku_pack = crear_pack(ml, f["item"], f["unidades"], f["precio_pack"], f["stock_pack"])
            print(f"  OK  {nuevo}  {sku_pack}")
        except MeliError as e:
            print(f"  ERROR {f['sku']}: {e}")      # el mensaje entero: cortarlo escondio la causa en AR
        time.sleep(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
