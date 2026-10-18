# Compresión de modelos

## Por qué comprimir

El serving paga en tres monedas: latencia, memoria y coste. La compresión las
reduce todas a la vez: menos parámetros → menos memoria por instancia → menos
bandwidth en los kernels → menos latencia y menos cómputo contratado. El coste
se paga en un cuarto término, la precisión, y es el único que hay que vigilar.
Ver [servir-modelos.md](../backend/servir-modelos.md).

| Dimensión | Qué cambia con la compresión | Dónde duele |
|---|---|---|
| Tamaño | memoria residente, footprint del artefacto | deploy, cold start, red |
| Velocidad | latencia por predicción, throughput | usuarios síncronos, batch |
| Coste | infraestructura, GPU/CPU contratadas | valles de carga |
| Precisión | métrica del modelo, calibración | siempre que se reduce |

El triángulo precisión/velocidad/tamaño: puedes ganar dos vértices solo si
aceptas pagar el tercero. Comprimir bien es elegir qué vértice se sacrifica y
cuánto, con un umbral acordado antes de empezar — no descubrir la pérdida al
final.

Cuándo la compresión es casi gratis: modelos sobreparametrizados con capacidad
sobrante (convnets, transformers, MLPs grandes), pesos con poca entropía, y
tareas donde el margen sobre el umbral es amplio. Cuándo duele: modelos
pequeños que ya operan en el borde de su capacidad, tareas con clases raras o
outliers decisivos, y despliegues donde "cada punto de accuracy" se traduce
directamente en coste o riesgo. En un modelo pequeño, comprimir es devolver
capacidad que no sobra.



## Evaluación post-compresión

Un modelo comprimido no es "el mismo modelo más pequeño": es un modelo distinto
que solo se parece al original en promedio. Evaluarlo solo por la accuracy
global es evaluarlo en su mejor luz.

### No solo accuracy

- **Calibración**: la probabilidad predicha ya no es la del original. Mide
  ECE/Brier antes y después; la compresión puede empujar las confianzas sin
  mover el accuracy (ver [gestion-incertidumbre.md](gestion-incertidumbre.md)).
- **Latencia real**: mide en el hardware de destino con el runtime de
  producción (ONNX Runtime, TensorRT, TorchScript), no en el ordenador de
  desarrollo. Una cuantización que no acelera el kernel concreto no vale nada.
- **Tamaño del artefacto**: bytes serializados + runtime necesario, no solo
  parámetros.

### Comportamiento en slices raros

Los errores de compresión no son uniformes: se concentran donde la capacidad
sobrante del modelo ya era escasa. Las zonas de alto riesgo:

- Outliers de features y colas de distribución (los outliers estiran la escala
  de cuantización).
- Clases raras y slices poco poblados — la pérdida relativa es mayor.
- Entradas OOD, donde el modelo ya confiaba mal y la compresión añade ruido.

Mide por slices el *cambio* frente al original: una caída del 1% global puede
ser una caída del 10% en el slice de la clase minoritaria.

### El test de regresión

La compresión entra como cualquier otro cambio de código: con un test de
regresión. Un set golden de casos con predicción esperada (o tolerancia de
diferencia frente al original) y umbral acordado:

- **Test de paridad**: para un set fijo de entradas, la predicción del
  comprimido difiere del original menos que un umbral ($\|p_c - p_o\|_\infty
  < \epsilon$).
- **Test de calidad**: la métrica de negocio sobre el test de evaluación se
  mantiene por encima del umbral acordado antes de comprimir.
- **Test de calibración**: ECE dentro de banda, sobre el set de validación.

Estos tres se ejecutan en CI/agenda cada vez que se regenera el artefacto
comprimido, y son la puerta de entrada al serving (ver
[servir-modelos.md](../backend/servir-modelos.md)).

## Práctica: la escalera de compresión



## Cuándo NO comprimir

- **Modelos pequeños**: ya viven en el borde de su capacidad; la compresión
  devuelve precisión que no sobra. Un MLP de 10k parámetros no se comprime.
- **Tareas donde cada punto cuenta**: diagnóstico, scoring de riesgo, decisión
  sobre colas de distribución — el margen de error no admite el 0.5-2% que la
  compresión cuesta.
- **El serving no es el cuello**: si la latencia la domina la red, la
  serialización o el preprocesado, comprimir el modelo no mueve el SLA.
- **Coste de oportunidad**: la complejidad de cuantizar (calibración, QAT,
  tooling) tiene un coste de mantenimiento; comprimir un modelo que se sirve
  en batch nocturno sobre CPU barata puede no recuperar ese coste.



## Fuentes

- Hinton, G., Vinyals, O., Dean, J., "Distilling the Knowledge in a Neural
  Network" — arXiv:1503.02531 — https://arxiv.org/abs/1503.02531
- Jacob, B., et al., "Quantization and Training of Neural Networks for
  Efficient Integer-Arithmetic-Only Inference" — arXiv:1712.05877 —
  https://arxiv.org/abs/1712.05877
- Han, S., Mao, H., Dally, W. J., "Deep Compression: Compressing Deep Neural
  Networks with Pruning, Trained Quantization and Huffman Coding" —
  arXiv:1510.00149 — https://arxiv.org/abs/1510.00149
- Frantar, E., et al., "GPTQ: Accurate Post-Training Quantization for
  Generative Pre-trained Transformers" — arXiv:2210.17323 —
  https://arxiv.org/abs/2210.17323
- Frankle, J., Carbin, M., "The Lottery Ticket Hypothesis: Finding Sparse,
  Trainable Neural Networks" — arXiv:1803.03635 —
  https://arxiv.org/abs/1803.03635
