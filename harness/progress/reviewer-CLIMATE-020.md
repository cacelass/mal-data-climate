# reviewer · CLIMATE-020

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-7)
R-1: cumplido — C1: data/raw/enso/ersst5.nino.mth.91-20.ascii en disco sha256 bedcd0683c07f7ccb2ae358a90cb39d57413dcc8881027e0c30a1811f6d58012 = doc 25 (67087 B, 918 filas 1950-2026); URLs nino12/nino4 404 declaradas con sonda, fichero ERSSTv5 equivalente usado (ambas series ANOM, nunca VALOR). C2: clasificacion DJF por gradiente Nino1+2-Nino4 + shrinkage w=n/(n+5), K=5, min n>=3 declarados; --real reproduce tabla eventos 2000-2020 exacta (EP 2016 grad+0.50, 2019 +0.01; EP solo 2016/2019). C3: ONIxATL3, ONIxCANI y EP/CP encogido walk-forward por bandas reproducidos: dCRPSS vs ATL3+ONI coastal ONIxATL3 +0.0421 / ONIxCANI -0.4258 / EP-CP -0.1908; forest -0.1065 / -0.6941 / +0.0399; savanna -0.0221 / -0.3599 / -1.0009. C4: CRPSS estratificado reportado tal cual; estrato EP n=2<3 sin estimar en las 3 bandas (ningun CRPSS EP afirmado, grep+--real); decision de no adopcion en doc 25; inestabilidad savanna CP -6.1274 explicada como extrapolacion split 2015 (coef -80,-274 encogidos a -30,-127, mu=13.4 vs obs 183.7), no oculta.
R-2: cumplido — 14 tests en tests/test_enso_flavors.py; parser con valores plantados por columna caza intercambio VALOR/ANOM, clasificacion/shrinkage/resultados sinteticos plantados/causalidad/estrato n<3 None y walk-forward real con EP None. Sin el modulo, imports fallan.
R-3: cumplido — codigo en mal_data_climate/ml/enso_flavors.py junto a eani_cani (CLIMATE-018), reusa hindcast/real_data; datos en data/raw/enso/ (fuera de git); doc en docs/references/25.
R-4: cumplido — solo 3 ficheros nuevos de esta feature (modulo, test, doc 25) + dato en data/raw/enso/; git status no muestra diff de la feature en ficheros tracked; trabajo paralelo DATA-012 (chirps_v3) intacto, no tocado.
R-5: cumplido — funciones concretas; sin interfaces/abstracciones especulativas, sin barrido de umbrales (0C y K=5 fijados y declarados).
R-6: cumplido — sin secretos ni rutas absolutas en los 3 ficheros; hallazgos del scan son fixtures preexistentes en agents/tests, ninguno en ficheros CLIMATE-020.
R-7: cumplido — cada cifra del doc 25 se reproduce con --real en esta sesion: tabla eventos 2000-2020, conteos (EP2/CP6/LN8/neutral5; test EP2/CP3/LN5/neutral3), CRPS clima, CRPSS incumbente (+0.0229/+0.1704/-0.0111), deltas y estratificados incl. -6.1274; sha256 ONI b792b7... y CPC bedcd068... verificados en disco/salida.

## Bloqueantes
(ninguno en el alcance acotado encargado)

## No bloqueante
- Gate completo NO ejecutado por instruccion acotada del lider (feature pending, agente paralelo DATA-012 en el arbol); aprobado en alcance acotado: pytest 14 passed (OMP=1), ruff limpio, mypy --strict limpio, --real reproducido. El lider debe pasar init.sh/harness gate al abrir/cerrar la feature (GATE-1) antes del done; por eso mu.cert=0.85 y no pleno.
- Juicio de contrato: 'ejecutado completo con decision de no adopcion y EP inestimable declarado' SI cumple los 4 criterios tal como estan escritos (evaluar, estratificar tal cual, decidir por escrito); exigir adopcion/mejora seria mover el goalpost. Reapertura condicionada en doc 25 (datos >2020 o ridge pre-registrado) es la respuesta correcta, no un defecto.
- Borde 2019 gradiente +0.01C y umbral 0C declarados; base ERSSTv5 1991-2020 no expansiva declarada (Limitaciones doc 25).

Evidencia de sesion: OMP_NUM_THREADS=1... pytest tests/test_enso_flavors.py -q -> 14 passed in 3.43s; ruff All checks passed; mypy --strict Success; sha256sum bedcd068... (919 lineas con cabecera, 67087 B); --real coincide con doc 25 al decimal.
