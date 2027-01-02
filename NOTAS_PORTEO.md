# Porteo de CRAFTERS (Argentina) a Suprabond (Uruguay)

Este proyecto es una copia de `crafters-mercadolibre` apuntada a MercadoLibre
Uruguay. Acá queda registrado **qué ya se cambió** y, sobre todo, **qué todavía
tiene números argentinos** y no se puede dar por bueno hasta medirlo contra la
cuenta real.

## Ya cambiado

| Qué | Dónde |
|---|---|
| Sitio `MLA` → `MLU` y dominio de autorización `.com.ar` → `.com.uy` | `meli.py` |
| Prefijo del código de publicación, ahora derivado del sitio (`PREFIJO_ITEM`) | `meli.py`, `actualizador.py` |
| IVA de las pantallas: 21% / 10,5% → **22% / 10%** | `suprabond_app.py`, `plata.py`, `precio_minimo.py`, `ventana.py`, `rentabilidad.py` |
| Moneda por defecto al escribir precios mayoristas: `ARS` → `UYU` | `mayoristas.py` |
| Link "Ver la publicación": `articulo.mercadolibre.com.ar` → `.com.uy` | `suprabond_app.py` |
| Marca CRAFTERS → SUPRABOND, y los identificadores derivados | todo el repo |
| `crafters_app.py` → `suprabond_app.py`, `tutorial_crafters.py` → `tutorial_suprabond.py` | — |
| Secret de GitHub Actions: `CRAFTERS_SECRETS_TOML` → `GSU_ML_SECRETS_TOML` | `.github/workflows/` |
| Contraseña de la app: `crafters_password` → `suprabond_password` | `secrets.toml.example` |

Los crones de GitHub Actions **no se tocaron**: Uruguay y Argentina están los
dos en UTC-3 todo el año, así que los horarios siguen siendo correctos.

## Radiografía de la cuenta (31 jul 2026)

Cuenta `CRAFTERSUY`, user_id 1479612053, sitio MLU, reputación 5_green.

**Catálogo — 715 publicaciones**

| | |
|---|---|
| Activas | 438 |
| Pausadas | 170 |
| **En revisión** | **107** (81 `waiting_for_patch`, 26 `forbidden`) |
| SKU distintos | 447 |
| Tipo de publicación | 100% `gold_special` |
| SKU cargado en | `SELLER_SKU` siempre, `seller_custom_field` nunca |
| Publicaciones en **Full** | **0** |
| Con variaciones | 0 |
| SKU con precios ya distintos entre sus publicaciones | 1 |
| SKU con varios destinos de stock | 1 |

**Ventas — 90 días (2 may a 31 jul 2026)**

| | |
|---|---|
| Órdenes | 135 (~1,5 por día) |
| Unidades | 272 |
| Bruto | $165.109 |
| Comisiones ML | $27.489 (**16,6%** promedio) |
| Ticket promedio | $1.223 |
| Facturación de ML, julio | $20.829 |
| Visitas, 30 días | 2.587 |

**Preguntas de compradores**: 33 en toda la historia de la cuenta, 0 sin
responder.

**Endpoints que fallan** (los mismos dos que en Argentina, no es cosa de UY):
documentos del período de facturación (404) y buscador público por nickname
(403).

### Consecuencias para el alcance

- **Full no aplica**: no hay una sola publicación en Full. La sección entera
  y `full.py` sobran.
- ~~**Preguntas con IA no es viable**~~ — **CORREGIDO el 12/08/2026, sí es
  viable y quedó activo.** El razonamiento original medía la base por TAMAÑO
  (33 preguntas) cuando lo que importa es la REPETICIÓN. El 35% de las
  preguntas de esta cuenta son de logística y se contestan casi textualmente
  igual: "no contamos con local físico" aparece 10 veces en el historial y
  "realizamos envíos a todo el país" 11. BM25 matchea eso perfecto.
  Probado contra las últimas 6 preguntas reales: respondió 5 bien (una mejor
  que la persona, linkeando el modelo alternativo correcto) y se abstuvo en 1
  detectando sola que el historial se contradecía sobre el retiro.
  Ver `responder_preguntas.yml`.
- **107 publicaciones en revisión** son el 15% del catálogo y no se pueden
  vender. Es el hallazgo más accionable de la radiografía.
- El volumen es **~3% del argentino**. Buena parte de la maquinaria analítica
  está sobredimensionada para 1,5 órdenes por día.

## Escalones del cargo fijo — MEDIDOS

Uruguay tiene la **misma estructura** que Argentina, en otra escala. Comisión
`gold_special` **13%**, igual que en MLA. Cargo fijo por unidad, medido contra
`/sites/MLU/listing_prices` con búsqueda binaria (jul 2026):

| Precio | Cargo fijo |
|---|---|
| menos de $500 | $15 |
| $500 a $749 | $25 |
| $750 a $999 | $40 |
| **$1.000 o más** | **$0** |

Ya está cargado en `tramos.py`.

## El segundo escalón: el envío, y por qué invierte el consejo

Desde **$1.000** el envío deja de pagarlo el comprador y pasa a pagarlo el
vendedor. Medido sobre 125 órdenes de 90 días, cruzando por **precio unitario**
(no por total de la orden, que ensucia el corte):

| Precio unitario | Órdenes | Con costo de envío para el vendedor |
|---|---|---|
| menos de $1.000 | 100 | **0** |
| $1.000 o más | 25 | **25** |

Mediana de lo que paga el vendedor: **$160** (rango $125-$232, promedio $183).
El cache queda en `costos_envio.json`.

**Los dos escalones caen en el mismo precio y van en direcciones opuestas:**

| Al cruzar $1.000 | |
|---|---|
| Cargo fijo | $40 → $0 · **ahorrás $40** |
| Envío | comprador → vos · **te cuesta $160** |
| Neto | **perdés ~$154 por unidad** |

Para que cruzar $1.000 empate habría que llegar a **$1.178** (+18% sobre $999),
muy por encima del 8% que el análisis se permite subir.

Por eso en Uruguay **el escalón de $1.000 es una trampa, no una oportunidad**,
al revés que en Argentina. `tramos.py` ahora modela el envío dentro de `neto()`
y busca en las dos direcciones. Resultado sobre el catálogo real: **19
sugerencias, todas de BAJA** hacia $999, y **cero** de suba. Las de baja son
doblemente buenas: dejan más neto y encima el producto se vende más barato.

### Bugs encontrados al portar (los dos afectan también a CRAFTERS Argentina)

**Bug 1 — cruzar hacia un cargo fijo más caro.** `analizar()` sugería cruzar un
escalón cada vez que el neto mejoraba, sin verificar que el cargo fijo bajara.
Cruzar hacia arriba a un tramo más caro mejora el neto igual (subiste el
precio), pero quedarse un peso por debajo deja todavía más.

Corregido con el filtro `coste(tope) < coste(precio)`, donde `coste` es cargo
fijo **más** envío. Aplicado también en el repo de Argentina, donde eliminó
casi la mitad de las sugerencias que había.

**Bug 2 — el envío tratado como constante por SKU.** Más profundo.
`precio_minimo()` recibía el envío como un número fijo por SKU (el promedio
histórico), no como una función escalonada del precio. Para un producto que hoy
está debajo del umbral ese promedio es ~0, así que cuando la herramienta lo
empuja por encima sigue calculando con envío cero — justo cuando el envío
aparece.

El patrón se repite en los dos países: **el umbral de envío gratis coincide con
el escalón donde el cargo fijo se hace cero**, y el envío pesa bastante más que
el cargo que se ahorra. O sea que cruzar ese umbral hacia arriba cuesta plata,
y lo que conviene es quedarse justo debajo.

Corregido en los dos repos: el envío pasa por `tramos.envio_a_cargo()`, que lo
evalúa al precio candidato, en `precio_minimo.py`, `ventana.py`, `plata.py` y
`buybox.py`.

> **Esta nota estuvo mal desde el 31/07 hasta el 04/08/2026.** El arreglo se
> hizo en `tramos.py` y ahí quedó: `envio_a_cargo()` **no se usaba en ningún
> otro módulo** del repo uruguayo — un `grep envio_a_cargo *.py` devolvía sólo
> `tramos.py`. O sea que `ventana.py`, `precio_minimo.py` y `buybox.py`
> siguieron tratando el envío como una constante por SKU durante cuatro días,
> que es exactamente el bug que la nota daba por resuelto.
>
> Se encontró portando el resto de las mejoras, comparando función por función
> contra el repo argentino. Ahora sí está aplicado en los cuatro, y el
> comportamiento quedó cubierto por casos de prueba en `test_precios.py`.
>
> De paso apareció un segundo agujero en `ventana._mejor_con_escalon()`: sólo
> buscaba **hacia arriba**, así que en Uruguay no podía sugerir nunca la única
> jugada que rinde, que es bajar a $999. Y cruzaba a un escalón más caro si el
> neto mejoraba, sin verificar que el cargo fijo bajara — el bug 1 de acá
> arriba, que estaba corregido en `tramos.py` pero no en esta pantalla. Las dos
> se contradecían sobre la misma publicación.

**Rentabilidad nunca estuvo afectada**: mide el envío realmente pagado. El
error estaba en las proyecciones, no en la medición de lo que ya pasó.

> Los números concretos de la corrida sobre el catálogo argentino no van acá:
> este repo es público y son de otra empresa. Están en el repo de CRAFTERS y en
> los mensajes de sus commits.

## Costos por SKU — resuelto, y no era donde parecía

Los costos **no están en Contabilium**. De los 596 productos del ERP, sólo
**3 tienen `CostoInterno` cargado** (0,5%, medido jul 2026); los otros 593
están en cero. El propio proyecto *Contabilidad - Claude* ya lo dice en
`productos.py` y por eso usa `costo_efectivo = costo_sheet.fillna(erp)`.

La verdad vive en la hoja **`costos_historico`** de la Google Sheet de ese
proyecto: append-only, con `fecha_vigencia_desde` por fila, validada contra el
catálogo de Contabilium al cargarse. Son **netos sin IVA**, en las mismas
unidades que `PrecioFinal/1.22`.

`costos_gsu.py` lee esa hoja y resuelve la vigencia por SKU (el costo más
nuevo que ya empezó; las vigencias futuras se ignoran a propósito).
`rentabilidad.costos_guardados()` lo usa primero y cae a la hoja `costos`
local si no está configurado, así que **todas las pantallas lo toman solas**:
Rentabilidad, Precio óptimo, Buy Box y Plata sobre la mesa.

**Cobertura al 31/07/2026: 266 de los 293 SKU activos en ML (91%).** Los 27
que faltan están listados por `python costos_gsu.py`.

Configuración: sección `[gsheets_costos]` en los secrets, apuntando a la
planilla de Contabilidad. Es **otra** planilla que la de `[gsheets]`, que
guarda tokens y auditoría — por eso `costos_gsu.py` abre la suya y no reusa
`almacen._abrir()`.

## Pendiente

### 1. Cifras de escala de CRAFTERS en la prosa — HECHO

**Hecho.** Reemplazadas por las uruguayas en `full.py`, `conciliacion.py`,
`precio_minimo.py`, `preguntas.py`, `buybox.py`, `espejos.py`,
`conversion.py`, `promociones.py`, `tutorial_suprabond.py` y la app.

Quedó todo medido, no estimado: 438 activas, 447 SKU, 216 compitiendo en
página de catálogo, 33 preguntas históricas, ML factura ~$21.000/mes.

### 2. Tabla de familias de SKU (`mayoristas.py`)

`_assets/sku_familia_subgrupo.xlsx` **se borró a propósito**: era la tabla de
CRAFTERS, con SKU tipo `CR016000000CDBAR40`. La sección Mayoristas no va a
funcionar hasta que exista la tabla equivalente de Suprabond, o hasta que se
cambie la regla de familia por otra que sirva para los SKU de Contabilium.

### 3. Assets de marca — HECHO

Generados desde el logo institucional de GSU, el mismo que usan Contabilidad y
Gestión de Vendedores (`assets/logo.png`, 2000×730 RGBA, idéntico en los tres
proyectos).

- `logo_suprabond.png` — 560×204, recortado al contenido con 5% de margen.
- `icono_suprabond.png` — 256×256, solo la "s" de *suprabond*.

**Los dos van compuestos sobre BLANCO opaco, no sobre transparente.** El
original es tinta negra sobre fondo transparente: en tema oscuro "suprabond"
desaparece contra el `#0e1117` de Streamlit. Es el mismo problema que en
CRAFTERS pero al revés — allá la tinta era clara y había que componer sobre
negro.

**Trampa del recorte del ícono:** en la columna de la "s" (x 45-278) la palabra
*grupo* y la palabra *suprabond* **se tocan verticalmente**, así que recortar
por posición mete la panza de la "o" de *grupo* dentro del favicon. Se separan
por color, que sí es limpio: *grupo* es gris (luminancia ~170) y *suprabond*
negro (~10), sin nada en el medio. El umbral está en 90.

Para regenerarlos: la "s" sola mide 233×429 en el original.

### 4. Credenciales y Google Sheet — HECHO

`credentials.txt` está cargado, la autorización OAuth hecha, y **la Google
Sheet ya está configurada y andando**: los tokens y la auditoría viven en la
hoja `tokens_ml` y `auditoria`, no en archivos locales. Verificado el
03/08/2026 leyendo y escribiendo contra la planilla.

`secrets_para_streamlit_cloud.txt` está armado con el service account
**inline**, que es lo que hace falta en la nube — un `service_account_json_path`
apunta a un archivo que en Streamlit Cloud no existe. Probado abriendo la
planilla con esa credencial tal cual está en el archivo.

`[gsheets]` y `[gsheets_costos]` apuntan **a propósito al mismo
spreadsheet_id** (`gsu-contabilidad`): cada uno usa hojas distintas adentro
(`tokens_ml` y `auditoria` por un lado, `costos_historico` por el otro) y la
planilla ya estaba compartida solo con Mariano y el service account, así que
el refresh token no queda expuesto. Si algún día conviene separarlas, alcanza
con cambiar el `spreadsheet_id` de `[gsheets]` y migrar esas dos hojas.

**Trampa del redirect_uri**: `https://www.suprabond.com.uy` **no sirve**. Ese
dominio hace un 301 a `https://www.suprabond.com` y en el camino se pierde el
`?code=`, así que la autorización nunca se completa (el navegador queda en la
home, sin código a la vista). El que funciona es `https://www.suprabond.com`,
que devuelve 200 y conserva el query string.

### 5. Preguntas con IA — no da

Descartado con datos: la cuenta tiene **33 preguntas en toda su historia**.
El motor arma su base con BM25 sobre las respuestas propias, y con 33 no hay
con qué. Dejar `ia_activa` apagado y no deployar
`responder_preguntas.yml`.

## Aprendido 2026-12-11 (vuelta diaria)

- Publicidad: los anuncios sumados a la campaña 358685928 por el panel aparecen dias despues en `IDLE` con `campaign_id: 0` (ad_group), sin que nuestras herramientas los saquen. Releer los ad_groups al dia siguiente de sumarlos. Escribir por la API (`PUT ad_groups`) da 401 "User does not have permission to write": solo anda `panel_ads.agregar`.
- Titulos: una publicacion con `family_name` no deja cambiar el titulo (error 374, BODY_INVALID_FIELDS).
- Promos de ML (DEAL/SMART): con las propias al piso exacto, no hay margen para ninguna.

## Aprendido 2026-12-12 (vuelta diaria)

- Publicidad: despues de `panel_ads.cambiar(...,'paused')`, `ad_groups/{id}` sigue diciendo ACTIVE unos segundos; a los ~20 s da PAUSED. Esperar antes de verificar.
- Anuncios que pausamos pueden volver a ACTIVE por cambios hechos en el panel (campana nueva "Navidad" 8510013 y presupuesto de la principal subido a $381 el 11/12-dic, fuera de nuestras herramientas). El cron no los re-evalua por el enfriamiento de 21 dias: revisar a mano los que mas gastan.

## Aprendido 2026-12-14 (vuelta diaria)

- **No lanzar varios scripts a la vez con el token vencido**: cada uno renueva y la hoja `tokens_ml` quedo con la cabecera en el medio (KeyError 'refresh_token'). `almacen.guardar_tokens` ahora escribe A1:F2 de una sola vez. Si vuelve a pasar: probar los access_token de cada fila contra /users/me, dejar cabecera + una fila y forzar `Meli()._renovar()`.
- `items_detalle`: despues del primer 403 ResourceDeprecated ya no prueba el multiget (cada intento costaba ~30 s). catalogo.py: 20 min -> 1,5 min.
- Publicidad: cuando una publicacion se queda sin stock y se pausa, ML la saca de la campana (queda en campaign 346226144 / idle). Eso explica los anuncios "que desaparecian" el 11-dic. Al reponer, volver a sumarla con `panel_ads.agregar`.
- La jeringa SGC E 12 y su pack x2 quedaron en 0 a las 08:09 hora UY (MFLEX = 0) con sub_status paused_by_seller: es el ajuste de stock de horario de oficina, no una pausa a mano.

## Aprendido 2026-12-15 (vuelta diaria)

- Entre el 14 y el 15-dic cayeron a 0 en ML **33 SKU, todos con MFLEX = 0** y mercaderia en VENTAS, sin ninguna escritura nuestra en la auditoria. Refuerza que algo sincroniza ML con el deposito MFLEX. El arreglo de fondo es tener mercaderia en MFLEX; mientras tanto, reponer con la regla.
- Al reactivar publicaciones pausadas hace tiempo, **tienen el precio viejo**: correr `lista_gsu.py --aplicar` en la misma vuelta (el 15-dic quedaron 27 debajo del piso). `lista_gsu.py` lee `catalogo.json` (cache): para verificar, releer los items.
- Los espejos no-catalogo con titulo `#ref!` (family_name roto) vuelven a revision ("titulo/fotos no coinciden") cada vez que se reactivan. Su gemela de catalogo comparte pozo y sigue vendiendo.
- `facturas_sin_concepto.py` lista ventas viejas aunque el SKU ya se haya corregido: mirar el SKU actual antes de tocar.

## Aprendido 2026-12-16 (vuelta diaria)

- Publicaciones en revision `waiting_for_patch` con infraccion CATALOG ("Verifica el producto de catalogo que te sugerimos") **se destraban por API**: si `/items/{id}/catalog_listing_eligibility` dice READY_FOR_OPTIN y la ficha sugerida es el mismo producto (mirar MODEL/medidas de `/products/{id}`), `POST /items/catalog_listings {item_id, catalog_product_id}` crea la gemela de catalogo y **la original vuelve a active** en segundos. Hecho con topetina TPR BC y adhesivo ARN FL 2 B. Si la ficha sugerida es otro producto (burlete SLT EA -> "Normal" en vez de "Extra Ancho"), NO: va por el panel ("Es diferente").
- `/users/{id}/items/search?status=under_review` devuelve 0 aunque haya items en revision: filtrar despues de leer todo con `scan_items`.
- `lista_gsu.plan_subir_al_piso` solo mira activas. Las **pausadas sin stock tambien tienen que estar al piso**: si el deposito les vuelve a dar stock, ML las reactiva sola con el precio viejo. El 16-dic habia 36 pausadas debajo del piso (subidas). Subir precio a una pausada no la reactiva.

## Aprendido 2026-12-17 (vuelta diaria)

- Pausar anuncios: `publicidad.cambiar_estado` (API) da 401 tambien en la campana Navidad 8510013; `panel_ads.cambiar` anda y `panel_ads.estado_real` confirma PAUSED a los ~25 s.
- La sincronizacion de stock deja muchas **activas** con ML = MFLEX, muy por debajo de la regla (ej. abrojo AFX VA 2 con 7 u y 350 en VENTAS). Las que tienen MFLEX = 0 terminan cayendo a 0 cuando venden lo poco que tienen: conviene reponer con la regla tambien a las activas con stock chico, no solo a las pausadas.
- `/products/{id}/items` da 403 para esta app: la competencia en una ficha de catalogo no se puede leer por API.
- Recalcular margenes desde script: `costos, _ = costos_gsu.traer_costos()` (devuelve tupla); en un clon nuevo no hay `catalogo.json`, usar `catalogo.bajar_catalogo(ml)`; ids con `rentabilidad.items_de_costos(costos, pubs)`. Tarda ~8 min.
- Si un anuncio vende pero su ACOS supera el margen (mosquitero 100x120, 18-dic), subir un poco el precio en temporada antes que pausar el anuncio.

## Aprendido 2026-12-19 (vuelta diaria)

- Mirar la publicidad en ventanas de 2-3 dias, no solo 7: el mosquitero 100x120 tenia ACOS 48% en 7 dias pero el 15-16 dic fue 19% y el 17-18 dic 161% (gasto $1.518, 1 venta). El promedio de 7 dias tapaba que ya estaba perdiendo. Pausado por panel.
- La jeringa 12 g (pozo MLUU2829373119) volvio a bajar de 29 a 11 (= casi MFLEX) entre el 15 y el 19-dic: la sincronizacion sigue pisando lo que cargamos.

## Aprendido 2026-12-21 (vuelta diaria)

- Al pausar un anuncio que se comia el presupuesto, ML reparte ese gasto en el resto de la campana: despues de pausar el mosquitero 100x120 (19-dic), la jeringa 12 g MLU1521865196 (campana 358685928) gasto $1.067 en 19-20 dic con 24 clics y 0 ventas, y el combo Aqualaf $397 en 2 dias. Revisar la campana en ventanas de 2 dias el dia siguiente a cada pausa. Jeringa pausada por panel (ad_group 2779856168).
- Los presupuestos diarios leidos por API el 21-dic: Navidad 8510013 $441, principal 358685928 $381 (no $201 como decia la consigna). No los toco el agente.
- 27 pozos activos volvieron a quedar debajo de la regla max(MFLEX, 10% VENTAS) en 2 dias (la jeringa otra vez 29 -> 26). La reposicion hay que repetirla cada vuelta.

## Aprendido 2026-12-22 (vuelta diaria)

- El multiget `/items?ids=` ahora devuelve **410 Gone** (antes 403 ResourceDeprecated). `meli.items_detalle` cae a leer de a una tambien con 410; sin eso `cruce_stock.py` se cortaba.
- Mosquitero 100x120: sin anuncio desde el 19-dic siguio vendiendo organico (5 u el 19, 6 u el 21) porque gana el catalogo. El anuncio solo compraba ventas que iban a llegar igual. Precio 659 -> 699 para probar elasticidad.
- Combo Aqualaf (Navidad): $1.027 en 7 dias sin ventas, pausado por panel al superar el margen de una venta.

## Aprendido 2026-12-23 (vuelta diaria)

- Mosquitero 100x120 (MLU1477968066): a $699 convirtio 2% (1 venta / 45 visitas) contra 11% a $659 (6 / 52), siempre ganando el catalogo. Vuelto a $659: es el techo en temporada. Para probar precios, mirar ventas/visitas con `/items/{id}/visits/time_window?last=N&unit=day`, no solo unidades.
- Griferia ducha Aqualaf (campana principal): ~$45 por clic y 0 ventas en 2 dias tras correrse el gasto de la jeringa. Pausada: con ese costo por clic la venta por anuncio sale mas cara que el margen aunque el margen sea alto.
- La sincronizacion volvio a bajar 13 pozos activos a MFLEX en un dia (mosquitero 100x120 30 -> 14). Seguir reponiendo cada vuelta.

## Aprendido 2026-12-24 (vuelta diaria)

- La sincronizacion bajo a MFLEX **toda la linea de candados Bulit** (16 pozos): CDB H 40 (1.440 u en VENTAS) quedo pausado sin stock, igual CDB AR 50 L y CDB H 60. Repuestos con la regla. Nuevo `reponer_stock.py` (simula / `--aplicar`) hace la reposicion completa (pausadas por out_of_stock + activas debajo de la regla) en un paso.
- Al reactivar CDB H 60, el espejo MLU657647168 volvio a revision (waiting_for_patch), como los otros espejos `#ref!`. La gemela MLU633940525 quedo activa.
- Erpox Acero MLU658490798 (Navidad): $390 en 7 dias por 1 venta con margen ~$233. Pausado por panel. A-40 MLU669167684 empezo a recibir el gasto corrido ($117 en 2 dias, 0 ventas, margen ~$233): pausar si pasa $233 sin vender.

## Aprendido 2026-12-25 (vuelta diaria)

- `buybox.py` (sin tope, ~10 min) sobre 263 publicaciones de catalogo: 62 pierden. Cruzado con el piso (`lista_gsu.pisos_por_sku`), solo 7 tenian `price_to_win` >= piso. Las otras 55 de marca propia pierden contra revendedores que venden por debajo de PrecioFinal x 1,85: no se arregla con precio.
- Bajados a `price_to_win` (sobre piso, neto positivo con `/sites/MLU/listing_prices`): CDB C5 65 CR 859->515, DSD S80 180 T 999->786, CDB AS 40 662->501. Pasaron a `winning` en <45 s, sin pausa por moderacion.
- No bajar por debajo de $1.000 publicaciones con envio gratis sin medir el envio: el neto puede quedar negativo (CDB WR 40 L / WR 50 L quedaron sin tocar).
- `ml.get` toma los parametros como kwargs (`ml.get(path, price=..)`), no `params=`.

## Aprendido 2026-12-26 (vuelta diaria)

- Habia mercaderia Bulit nueva sin publicar: candados Ultra Seguridad 64 mm (CDB US A 64, 504 u; CDB US A 64 L, 360 u) y mini inflador de pie serie 200 (INF S2 M PIE MA, 60 u). Sus fichas de catalogo (MLU84669290, MLU74715717, MLU67632511) no tenian ningun vendedor. Publicadas sobre catalogo a 2,8x / 2,8x / 2,6x PrecioFinal: MLU706460283, MLU706460287, MLU706460289.
- Alta sobre catalogo: `POST /items` con `catalog_product_id`, `catalog_listing: true`, `category_id`, precio, stock, `gold_special`, `SELLER_SKU` y `SELLER_PACKAGE_*`, sin titulo ni fotos (los pone la ficha). Sale `active` en segundos; `price_to_win` dice `not_listed` los primeros minutos.
- Cruce rapido de SKU con stock y sin publicacion: armar el indice de `cruce_stock.stock_por_deposito` y restar los SKU de las publicaciones; despues filtrar material de punto de venta (MKT, EX, ICJ, TOT, precio 0,01).
- La silicona acetica transparente tiene dos codigos en Contabilium (GFX A S5 280 T con 36 u y T1 con 1.143 u); la publicacion factura contra T.

## Aprendido 2026-12-28 (vuelta diaria)

- Mas mercaderia Bulit sin publicar con ficha de catalogo exacta: engrampadora martillo CAB PRO MT (ficha MLU69637300) y grampas Standard S6/S8 x1000 (CAB R 1000 N / CAB R 1000/8 N, fichas MLU24258433 / MLU24260152). Publicadas: MLU706540467, MLU1571014278, MLU706531833.
- `domain_discovery` puso la engrampadora en "Martillos"; usar la categoria de las engrampadoras ya publicadas (MLU371993). Grampas: MLU372124 anduvo.
- Silicona acetica transparente: SKU pasado a GFX A S5 280 T1 (el codigo con mercaderia).
- Codigos gemelos con stock en uno solo: jeringa 12 g SGC E 12 (EXTRA, 800 u) vs SGC H 12-L.5 (291 u, en uso). Cambiar el SKU cuando se agote el segundo.
- `/sites/MLU/search` da 403 para esta app y listado.mercadolibre.com.uy da 403 al fetch: no hay precio de competencia sin navegador.

## Aprendido 2026-12-29 (vuelta diaria)

- Toda la linea de candados Bulit volvio a caer a MFLEX (igual que el 24-dic): 16 pozos repuestos con `reponer_stock.py --aplicar`.
- Las publicaciones sobre fichas de catalogo nuevas (sin vendedores previos) quedan `winning` pero con **0 visitas** en 3-4 dias: la ficha no tiene trafico. Se sumaron al anuncio de la campana principal (sin subir presupuesto) con `panel_ads.agregar(sesion, [ad_group], 72307, 358685928)`; el `ad_group` sale de `publicidad.leer_ad` (viene `idle` en la campana 346226144) y puede tardar ~1 min en figurar activo.
- `publicidad.traer_todo` devuelve una tupla: el DataFrame es `[0]`; columnas `gasto`, `facturado`, `unidades`.
- `preguntas_cron.py` no tiene `--help`: cualquier corrida sin `--simular` es en vivo.

## Aprendido 2026-12-30 (vuelta diaria)

- **Pausa masiva de la cuenta**: el 30-dic a las 08:58 (UY) quedaron 792 publicaciones `paused` con `sub_status` `paused_by_seller` y el mismo `last_updated`; ningun proceso nuestro escribio a esa hora. Coincide con el "Modo vacaciones" que ML sugiere para las fiestas. Regla: al arrancar cada vuelta, mirar `/users/{id}/items/search?status=active`; si da ~0, avisar al dueno y **no reactivar por cuenta propia** (puede ser cierre de deposito: vender sin poder despachar castiga la reputacion).

## Aprendido 2026-12-31 (vuelta diaria)

- La cuenta sigue con 0 publicaciones activas y 792 `paused_by_seller` (mismo `last_updated` 30-dic 11:58 UTC); sin respuesta del dueno. No se reactivo. Ojo: `m.get(url, params={'status':...})` ignora el filtro (devuelve el total de todas); poner `?status=` en la URL.
- (01-ene) Items `under_review` con sub_status `forbidden`: ML rechaza el cambio de precio (`item.price.not_modifiable`). Con `waiting_for_patch` si deja. `lista_gsu.plan_subir_al_piso` solo mira activas: con la cuenta pausada, revisar pausadas/en revision a mano contra `piso_de`.
- (01-ene) Cuenta pausada a proposito por Mariano (modo vacaciones) hasta el 18-ene. No reactivar. Al volver: reponer_stock, lista_gsu sobre todo, recalcular margenes (vencen 17-ene) y revisar anuncios.
- (02-ene) Sin cambios: cuenta en pausa, 0 facturas sin concepto, 0 preguntas. Las 3 `under_review/forbidden` siguen igual.
