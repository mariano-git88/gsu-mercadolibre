#!/usr/bin/env python3
"""
Foto de portada para un pack: las N unidades juntas, sin texto.

    python foto_pack.py MLU...            -> arma la foto y la deja en /tmp (no sube)
    python foto_pack.py MLU... --subir    -> la sube y la pone de portada

Por que: el pack nace con las fotos del suelto, que muestran UNA unidad. ML
modero el pack de linga x2 por "el titulo y/o las fotos no coinciden con el
producto" (7/12/2026). Mostrar las N unidades es lo que pide la regla y ademas
es lo que el comprador necesita ver para entender que lleva varias.

La foto se arma con la foto real del producto (no se inventa nada): se repite
N veces sobre fondo blanco, como pide ML para la portada. **Sin sello ni
texto**: ML no acepta texto ni logos agregados en la portada (ya hubo una
publicacion moderada por "logo en portada"). El "Pack xN" va en el titulo.
"""
import io
import sys
import tempfile

import requests
from PIL import Image

import cruce_stock as cs
from catalogo import sku_del_atributo
from meli import Meli, registrar_auditoria

LADO = 1200
GRILLA = {2: (2, 1), 3: (3, 1), 4: (2, 2), 5: (3, 2), 6: (3, 2)}


def _recortar_blanco(img):
    """Saca el borde blanco de la foto para que las unidades se vean grandes."""
    gris = img.convert("L")
    caja = gris.point(lambda p: 255 if p < 245 else 0).getbbox()
    return img.crop(caja) if caja else img


def armar(url_foto, n):
    base = Image.open(io.BytesIO(requests.get(url_foto, timeout=60).content)).convert("RGB")
    base = _recortar_blanco(base)
    cols, filas = GRILLA[n]
    margen = 40
    celda_w = (LADO - margen * (cols + 1)) // cols
    celda_h = (LADO - margen * (filas + 1)) // filas
    lienzo = Image.new("RGB", (LADO, LADO), "white")
    escala = min(celda_w / base.width, celda_h / base.height)
    u = base.resize((int(base.width * escala), int(base.height * escala)), Image.LANCZOS)
    k = 0
    alto_total = filas * celda_h + (filas - 1) * margen
    y0 = (LADO - alto_total) // 2
    for f in range(filas):
        en_fila = min(cols, n - k)
        ancho_fila = en_fila * celda_w + (en_fila - 1) * margen
        x0 = (LADO - ancho_fila) // 2
        for c in range(en_fila):
            x = x0 + c * (celda_w + margen) + (celda_w - u.width) // 2
            y = y0 + f * (celda_h + margen) + (celda_h - u.height) // 2
            lienzo.paste(u, (x, y))
            k += 1
    return lienzo


def subir_portada(ml, item_id, img, nota=""):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    buf.seek(0)
    r = requests.post("https://api.mercadolibre.com/pictures/items/upload",
                      headers={"Authorization": f"Bearer {ml.token}"},
                      files={"file": ("pack.jpg", buf, "image/jpeg")}, timeout=120)
    r.raise_for_status()
    nueva = r.json()["id"]
    d = ml.get(f"/items/{item_id}", attributes="pictures")
    viejas = [{"id": p["id"]} for p in d.get("pictures") or []]
    ml.put(f"/items/{item_id}", {"pictures": [{"id": nueva}] + viejas[:9]})
    registrar_auditoria(item_id, {"portada": nueva}, {"portada": viejas[0]["id"] if viejas else ""},
                        {"portada": nueva}, "OK", "claude", nota or "portada de pack con las N unidades")
    return nueva


def main():
    item = sys.argv[1]
    ml = Meli(verbose=False)
    d = ml.get(f"/items/{item}", attributes="id,title,pictures,attributes")
    n = cs.unidades_del_pack(d)
    if n < 2:
        print("no es un pack")
        return 1
    img = armar(d["pictures"][0]["secure_url"], n)
    ruta = f"{tempfile.gettempdir()}/pack_{item}.jpg"
    img.save(ruta, "JPEG", quality=92)
    print("foto:", ruta)
    if "--subir" in sys.argv:
        print("subida:", subir_portada(ml, item, img))
    return 0


if __name__ == "__main__":
    sys.exit(main())
