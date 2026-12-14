# Términos de compartición y atribución — borrador

> **BORRADOR — sin conversaciones realizadas a fecha de redacción**
>
> Este documento es una propuesta revisable *previa* a cualquier
> conversación con ONGs, asociaciones o programas. No es un acuerdo,
> no ha sido negociado con nadie y no sustituye revisión legal ni la
> licencia de cada fuente de datos. Los campos entre `[…]` están sin
> decidir a propósito.

## 1. Objeto y naturaleza

Definir, antes de compartir nada, qué se comparte, con qué atribución
y qué queda expresamente fuera. Hasta su revisión y firma por las
partes, este texto no obliga a nadie: ni a entregar productos, ni a
ceder datos, ni a aceptar un formato o plazo.

Principio rector: **compartir un producto no transfiere la propiedad
de los datos de entrada**, y ninguna atribución convierte un producto
derivado en observación ni en predicción de incidencia de malaria
(ver límites en `guion-entrevista.md` §2, P3–P6).

## 2. Datos de entrada y sus licencias

Fuente verificable hoy: el manifest del proyecto
(`data/raw/manifest.json`), que registra licencia y atribución por
descarga. Resumen:

| Dato | Licencia registrada en el manifest | Atribución registrada |
|---|---|---|
| CHIRPS v2.0 mensual y diario (precipitación) | CC-BY-4.0 | Climate Hazards Center, UC Santa Barbara |
| ONI / Niño 3.4 (NOAA PSL) | Dominio público (NOAA PSL) | NOAA Physical Sciences Laboratory |
| Copernicus DEM GLO-30 | Copernicus DEM License (EU) — libre, pleno y abierto | Copernicus DEM 2021 — ESA/DLR e-COPERNICUS, procesado por Microsoft Planetary Computer |
| JRC Global Surface Water v1.3 | CC-BY-4.0 | JRC Global Surface Water v1.3 — Pekel et al. 2016, *Nature* 540:418–422 |

Fuentes previstas en la documentación del proyecto pero **sin
licencia verificada en el manifest leído** — no incorporar ni
redistribuir hasta verificar su licencia concreta y registrarla:
ERA5/ERA5-Land, NASADEM, MERIT, SoilGrids, SMAP y SEAS5
(`references/00-objetivo.md` §3). No asumir que «abierto» significa
redistribuible.

Método ANFAIA/En-Peu: se reutiliza el **método y el diseño
experimental, no código ni datos** En-Peu (su repositorio no declara
LICENSE; decisión registrada en `docs/references/12-enpeu-charcas.md`).
La atribución metodológica se mantiene aunque no haya código de
terceros que licenciar; si la licencia de ANFAIA se aclara, esta
decisión debe revisarse.

## 3. Productos derivados compartibles (propuesta)

Salvo que una licencia de entrada lo impida en un caso concreto, son
compartibles:

- Probabilidades de activación de depresiones por mes y miembro
  Monte Carlo, con escenario modal y bandas P10–P90.
- La capa `forcing_interannual` (Parquet por AOI) como insumo del
  SDSS/ABM.
- Índices derivados de prioridad de depresiones y productos
  agregados por localidad/distrito si se acuerda en la entrevista.
- Mapas, tablas y documentación que los acompañan, **siempre con la
  declaración de límites** (escenarios a 24 meses, skill por
  estación × bioma, degradación a climatología donde no se supere el
  gate).

Licencia de los productos derivados: `[DECIDIR — p. ej., misma
licencia CC-BY-4.0 con atribución reforzada, o licencia específica
del consorcio]`. Plazo de embargo antes de publicación pública, si lo
hubiere: `[DECIDIR]`.

## 4. Atribución

Toda redistribución conservará, como mínimo:

1. La atribución de cada fuente de entrada según la tabla del §2,
   sin eliminar ni resumir los avisos de licencia originales.
2. La atribución del proyecto: **ANFAIA — MalariaSentinel /
   mal-data-climate**, en la forma `[CRÉDITO EXACTO A FIJAR]`.
3. La atribución a las organizaciones socias que aporten datos o
   validación, **solo** en los términos que ellas indiquen
   (nombre, logo, anonimato agregado): `[OPCIÓN POR SOCIO — DECIDIR]`.
4. La atribución metodológica a ANFAIA/En-Peu cuando se use el método
   adaptado de predicción de lámina/persistencia.

Plantilla mínima de crédito para productos derivados (a fijar):

> «Derivado de CHIRPS v2.0 (Climate Hazards Center, UC Santa Barbara,
> CC-BY-4.0), ONI/Niño 3.4 (NOAA PSL, dominio público), Copernicus DEM
> GLO-30 (ESA/DLR e-COPERNICUS, procesado por Microsoft Planetary
> Computer) y JRC Global Surface Water v1.3 (Pekel et al. 2016,
> CC-BY-4.0). Producto de ANFAIA — MalariaSentinel /
> mal-data-climate `[+ socios, si procede]`. Probabilidad modelada
> de activación de depresiones; no es observación de campo ni
> predicción de incidencia de malaria.»

## 5. Qué NO se comparte y por qué

| No se comparte | Por qué |
|---|---|
| Datos en bruto cuya licencia no permite redistribución, o cuya licencia aún no se ha verificado (§2). | La licencia de la fuente manda sobre el borrador; ante la duda se enlaza a la fuente en vez de copiar el dato. |
| Código o datos de ANFAIA/En-Peu. | No se han incorporado (sin LICENSE declarada); solo se reutiliza el método (§2). |
| Credenciales, claves de API ni configuración interna de descarga. | Seguridad operativa; no son un producto. |
| Datos aportados por socios bajo restricción expresa, datos personales, o localizaciones precisas cuya difusión pueda dañar a comunidades o al propio programa. | Se comparten solo en la forma agregada y con el consentimiento acordados (§6). |
| Fixtures sintéticas etiquetadas como si fueran datos reales. | Serían evidencia falsa: se comparten, si acaso, como demostración etiquetada. |
| Afirmaciones fuera de alcance: incidencia de malaria, alerta meteorológica a días, charcas sub-píxel observadas. | No es un problema de licencia: el sistema no produce eso (`guion-entrevista.md` §2). |

## 6. Datos aportados por las organizaciones socias

Propuesta a discutir — no acordada — en cada entrevista:

- **Finalidad:** los datos aportados se usarán para `[calibrar /
  validar / contextualizar — DECIDIR, caso por caso]`, nunca para
  fines no declarados.
- **Titularidad y licencia de uso:** la organización conserva sus
  derechos; concede al proyecto la licencia `[ALCANCE Y DURACIÓN A
  DECIDIR]` para la finalidad anterior.
- **Agregación mínima:** `[DECIDIR umbral — p. ej., no publicar por
  debajo de localidad/distrito, ni observaciones identificables,
  sin permiso expreso]`.
- **Atribución o anonimato:** a elección de la organización (§4.3).
- **Conservación y retirada:** plazo de conservación `[DECIDIR]` y
  procedimiento para retirar datos aún no publicados
  `[DECIDIR]`.
- **Sin contraprestación implícita:** aportar datos no compromete
  entrega de productos en plazo, formato ni zona concretos.

## 7. Uso por terceros y garantías

- Quien reciba un producto derivado debe conservar las atribuciones
  del §4 y la declaración de límites del §3, y no presentarlo como
  observación, dato oficial de otro organismo ni aval de ANFAIA o de
  las fuentes de entrada.
- Los productos se entregan **sin garantía** de skill en una zona o
  estación concretas: el gate por estación × bioma y la degradación
  a climatología forman parte del producto, no un defecto ocultable
  (`references/00-objetivo.md` §2 y §4).
- Ninguna parte avala a la otra por el hecho de compartir datos.

## 8. Revisión de este borrador

Antes de cualquier compartición real:

- [ ] Verificar la licencia vigente de cada fuente incorporada y su
      asiento en el manifest (incluidas las pendientes del §2).
- [ ] Fijar la licencia de productos derivados y el crédito exacto
      (§3–§4).
- [ ] Revisión legal `[RESPONSABLE Y FECHA — DECIDIR]`.
- [ ] Sustituir cada `[…]` tras las conversaciones reales y guardar
      la versión firmada fuera de este borrador.
- [ ] Registrar fecha de revisión y cambios aquí:

| Fecha | Cambio | Motivo |
|---|---|---|
| *(sin conversaciones a fecha de redacción — tabla vacía)* | | |
