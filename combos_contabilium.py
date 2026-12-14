"""
Combos de Contabilium para los packs "x N unidades" de MercadoLibre.

Por que existe: el integrador ML -> Contabilium busca un concepto cuyo Codigo
sea EXACTAMENTE el SELLER_SKU de la publicacion. Si no lo encuentra, factura
igual (con CAE) pero la linea queda sin concepto y NO descuenta stock, sin
avisar. Paso el 9/12/2026 con `CDB C5 65 CR x 2 unidades` (A-00033749).

Cada pack se carga como Combo (Tipo "C") con el codigo del pack y un solo
componente: el suelto x N. El stock de un combo en Contabilium es derivado (lo
armable con sus componentes, por deposito), asi que no hay que mantenerlo.

Uso:
    python combos_contabilium.py "PRT R2 FP x 2 unidades"      # uno
    python combos_contabilium.py --todos                       # los packs de ML que falten
    (sin --aplicar solo muestra lo que haria)
"""
import json
import sys
import time

import requests

import cruce_stock as cs

TIPO_CODIGO = {"Producto": "P", "Servicio": "S", "Combo": "C"}
ESTADO_CODIGO = {"Activo": "A", "Inactivo": "I"}


class Contabilium:
    def __init__(self):
        self.h = {"Authorization": f"Bearer {cs._token_cb()}", "User-Agent": cs.USER_AGENT,
                  "Content-Type": "application/json"}

    def _req(self, metodo, ruta, **kw):
        for intento in range(5):
            r = requests.request(metodo, cs.BASE_CB + ruta, headers=self.h, timeout=60, **kw)
            if r.status_code == 429:
                time.sleep(10 * (intento + 1))
                continue
            return r
        return r

    def por_codigo(self, codigo):
        """El concepto con ese Codigo, o None. Un 200 con otro codigo no cuenta.

        Contabilium guarda los codigos en MAYUSCULAS y busca sin distinguirlas
        (pero SI distingue coma de punto y espacios)."""
        r = self._req("GET", "/api/conceptos/getByCodigo", params={"codigo": codigo})
        if r.status_code == 200 and r.text.strip() not in ("", "null"):
            c = r.json()
            if c and (c.get("Codigo") or "").upper() == codigo.upper():
                return c
            return None
        if r.status_code in (400, 404):
            return None
        raise RuntimeError(f"getByCodigo {codigo!r} -> HTTP {r.status_code}: {r.text[:200]}")

    def detalle(self, id_):
        r = self._req("GET", f"/api/conceptos/{id_}")
        r.raise_for_status()
        return r.json()

    def crear(self, cuerpo):
        r = self._req("POST", "/api/conceptos", data=json.dumps(cuerpo))
        if r.status_code not in (200, 201):
            raise RuntimeError(f"POST /api/conceptos -> HTTP {r.status_code}: {r.text[:300]}")
        return r


def cuerpo_combo(base, sku_pack, unidades):
    """El combo copia del suelto lo que hace a la factura (IVA, rubro, moneda)."""
    return {
        "Nombre": f"{base['Nombre']} X {unidades} UNIDADES"[:100],
        "Codigo": sku_pack,
        "CodigoOem": "", "CodigoBarras": "", "CodigoProveedor": "",
        "Descripcion": f"Pack ML de {unidades} x {base['Codigo']}",
        "Precio": round(float(base["Precio"] or 0) * unidades, 2),
        "Iva": base["Iva"],
        "Rentabilidad": 0, "CostoInterno": 0, "Stock": 0, "StockMinimo": 0,
        "SincronizaStock": False, "SincronizaPrecio": False,
        "Observaciones": "Creado para que el integrador de MercadoLibre descuente el suelto",
        "Estado": "A", "Tipo": "C",
        "IdRubro": base.get("IdRubro"), "IdSubrubro": base.get("IdSubrubro"),
        "IDMoneda": base.get("IDMoneda"),
        "Items": [{"Id": base["Id"], "Codigo": base["Codigo"], "Cantidad": unidades}],
    }


def asegurar_combo(cb, sku_pack, aplicar=False):
    """Crea el combo del pack si falta y lo verifica releyendo. Devuelve (estado, detalle)."""
    m = cs.PACK_SKU.search(sku_pack or "")
    if not m:
        return "no_es_pack", sku_pack
    unidades, sku_base = int(m.group(1)), cs.sku_base(sku_pack)
    base = cb.por_codigo(sku_base)
    if not base:
        return "sin_suelto", f"{sku_base!r} no existe en Contabilium"
    if base.get("Tipo") == "Combo":
        # El suelto ya es un combo (ej. SGC H 12 -> lote SGC H 12-L.5). Si tiene un
        # solo componente, el pack apunta a ese componente x N; un combo de combos
        # no se arma (no se sabe si Contabilium lo explota en dos niveles).
        items = cb.detalle(base["Id"]).get("Items") or []
        if len(items) != 1:
            return "suelto_no_producto", f"{sku_base} es Combo con {len(items)} componentes"
        comp = cb.por_codigo(items[0]["Codigo"])
        if not comp or comp.get("Tipo") != "Producto":
            return "suelto_no_producto", f"el componente de {sku_base} no es un Producto"
        unidades = unidades * float(items[0]["Cantidad"])
        unidades = int(unidades) if unidades == int(unidades) else unidades
        sku_base, base = comp["Codigo"], {**comp, "Nombre": base["Nombre"]}
    elif base.get("Tipo") != "Producto":
        return "suelto_no_producto", f"{sku_base} es {base.get('Tipo')}"
    ya = cb.por_codigo(sku_pack)
    if ya:
        return verificar(cb, ya, sku_base, unidades)
    cuerpo = cuerpo_combo(base, sku_pack, unidades)
    if not aplicar:
        return "crearia", cuerpo
    cb.crear(cuerpo)
    creado = cb.por_codigo(sku_pack)
    if not creado:
        return "no_verificado", "el POST respondio OK pero el codigo no aparece"
    return verificar(cb, creado, sku_base, unidades, nuevo=True)


def verificar(cb, concepto, sku_base, unidades, nuevo=False):
    d = cb.detalle(concepto["Id"])
    items = [(i.get("Codigo"), float(i.get("Cantidad") or 0)) for i in (d.get("Items") or [])]
    ok = d.get("Tipo") == "Combo" and [(c.upper(), q) for c, q in items] == [(sku_base.upper(), float(unidades))]
    estado = ("creado" if nuevo else "ya_estaba") if ok else "MAL_ARMADO"
    return estado, f"Id {d['Id']} Tipo {d.get('Tipo')} Items {items}"


def main():
    args = sys.argv[1:]
    aplicar = "--aplicar" in args
    args = [a for a in args if a != "--aplicar"]
    cb = Contabilium()
    if args == ["--todos"]:
        from meli import Meli
        _, pubs = cs.publicaciones(Meli(verbose=False))
        skus = sorted({cs.sku_del_atributo(p) for p in pubs
                       if p.get("status") != "closed" and cs.PACK_SKU.search(cs.sku_del_atributo(p) or "")})
    else:
        skus = args
    malos = 0
    for s in skus:
        estado, det = asegurar_combo(cb, s, aplicar)
        print(f"{estado:<18} {s:<30} {det if estado != 'crearia' else ''}")
        if estado in ("MAL_ARMADO", "no_verificado", "sin_suelto", "suelto_no_producto"):
            malos += 1
            if aplicar:
                print("Freno: el resto no se toca hasta revisar este.")
                sys.exit(1)
        time.sleep(0.5)
    sys.exit(1 if malos else 0)


if __name__ == "__main__":
    main()
