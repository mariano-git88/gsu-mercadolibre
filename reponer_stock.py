"""
Reposicion diaria de stock en ML con la regla max(MFLEX, 10% VENTAS).

    python reponer_stock.py            # simula: lista los pozos debajo de la regla
    python reponer_stock.py --aplicar  # escribe (una vez por pozo, con auditoria)

Toca solo pozos (user_product_id) con alguna publicacion activa o pausada
SOLO por out_of_stock; saltea pozos con algo en revision, cerradas y
pausadas por el vendedor. Packs 'x N unidades': la regla se divide por N.
Solo sube cantidades, nunca baja. Despues de reactivar pausadas, correr
lista_gsu.py --aplicar (precio viejo) y releer los items.
"""
import sys, math, json
from collections import defaultdict
import cruce_stock as cs
from catalogo import sku_del_atributo
from meli import Meli
aplicar = '--aplicar' in sys.argv
ml = Meli(verbose=False)
ids, pubs = cs.publicaciones(ml)
tok = cs._token_cb()
dep = {n: cs.stock_por_deposito(tok, i) for n, i in cs.DEPOSITOS.items()}
idx = defaultdict(lambda: {"VENTAS": 0.0, "MFLEX": 0.0})
for n, d in dep.items():
    for cod, q in d.items():
        idx[cs.norm(cs.sin_lote(cod))][n] += q
pozos = defaultdict(list)
for p in pubs:
    pozos[p.get('user_product_id') or p['id']].append(p)
plan = []
for pozo, ps in pozos.items():
    ok = [p for p in ps if p['status'] == 'active' or (p['status'] == 'paused' and (p.get('sub_status') or []) == ['out_of_stock'])]
    if not ok or any(p['status']=='under_review' for p in ps): continue
    p = ok[0]
    sku = sku_del_atributo(p)
    if not sku: continue
    st = idx.get(cs.norm(cs.sin_lote(cs.sku_base(sku))))
    if not st: continue
    regla = max(math.floor(st['MFLEX']), math.floor(st['VENTAS']*0.10)) // cs.unidades_del_pack(p)
    cur = p.get('available_quantity') or 0
    if regla > cur:
        plan.append((p['id'], pozo, sku, cur, regla, p['status'], p.get('price'), (p.get('title') or '')[:40], [x['id'] for x in ps]))
plan.sort(key=lambda x: -(x[4]-x[3]))
for x in plan: print(x[:8])
print(len(plan), 'pozos')
json.dump(plan, open('reponer_stock_plan.json', 'w'))
if aplicar:
    for iid, pozo, sku, cur, regla, *_ in plan:
        r = ml.actualizar_publicacion(iid, {'available_quantity': regla}, {'available_quantity': cur}, operador='agente', nota=f'regla max(MFLEX,10% VENTAS) {sku}')
        print(iid, r)
