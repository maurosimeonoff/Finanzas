# Cartera global: SPY + QQQ + BRK

Tablero interactivo que descompone una cartera repartida entre SPY, QQQ y Berkshire Hathaway en las empresas que contiene (sin doble conteo, con el efectivo y el residual de mercado de BRK identificados) y la compara con SPY, QQQ y BRK-A.

**Tablero actualizado:** https://maurosimeonoff.github.io/InversionRacional/ &nbsp;·&nbsp; [Abrir en Colab](https://colab.research.google.com/github/maurosimeonoff/InversionRacional/blob/main/Finanzas-GitHub.ipynb)

## Cómo funciona
Hay dos procesos independientes de GitHub Actions:

- **Actualizar datos:** ejecuta `actualizar.py --refresh` los días hábiles a las 18:30 (Buenos Aires), después del cierre de EE. UU. Si todas las fuentes requeridas pasan sus controles, genera la página y guarda el último conjunto válido en `data/ultima_publicacion.json`. Si una fuente falla, conserva la publicación y el caché anteriores. Hay un segundo intento programado a las 20:30.
- **Publicar interfaz:** al cambiar `actualizar.py` o sus pruebas, regenera `docs/index.html` con el último caché validado, sin consultar a los proveedores de datos. Así los cambios visuales y de cálculo pueden publicarse aunque una fuente externa esté temporalmente caída.

La fecha de los datos corresponde al último proceso de actualización exitoso; publicar una nueva interfaz no la adelanta. El cuaderno de Colab descarga y ejecuta el mismo `actualizar.py`: no hay dos copias del programa.

## Interfaz
La presentación utiliza una identidad editorial independiente inspirada en el lenguaje visual corporativo de Accenture: negro, blanco y violeta, con tipografía libre Inter. No existe afiliación con Accenture. Los números se presentan con coma para miles y punto para decimales; las fechas se muestran como `dd/mm/aaaa`.

La solapa Comparativa permite elegir entrenamiento entre 0% y 90% en pasos de 10%. Con 0% se desactiva la optimización y se muestra la historia completa disponible; los demás porcentajes mantienen la calibración y prueba fuera de muestra.

El óptimo maximiza **CAGR / volatilidad negativa**: CAGR dividido por la volatilidad anualizada de los retornos diarios negativos (umbral 0%). No utiliza BIL ni un rendimiento objetivo distinto de 0%. El Óptimo, la Cartera y la Equiponderada se rebalancean anualmente, descontando una fricción del 0,1815% sobre el volumen total transado en los rebalanceos. No se carga el costo inicial de conformación. La frecuencia de rebalanceo es fija, no se optimiza. La frecuencia es fija; se optimizan las ponderaciones, no la frecuencia de rebalanceo. Con entrenamiento mayor a 0%, las ponderaciones se calculan con el tramo inicial y se evalúan fuera de muestra; con 0%, se utiliza toda la historia. La equiponderada (1/N) se evalúa sobre el mismo universo, tramo de prueba, rebalanceo y fricción. La búsqueda utiliza múltiples puntos de partida y refinamiento local; es una heurística y no garantiza el óptimo global matemático. El universo «Todos» usa ETF vigentes del catálogo, no incorpora fondos deslistados y tiene sesgo de supervivencia.

## Archivos
| Archivo | Uso |
|---|---|
| `actualizar.py` | Único programa (se edita solo acá) |
| `.github/workflows/actualizar.yml` | Actualización de datos al cierre |
| `.github/workflows/publicar.yml` | Publicación de interfaz desde caché |
| `Finanzas-GitHub.ipynb` | Acceso desde Colab (1 celda) |
| `data/ultima_publicacion.json` | Último conjunto de datos validado |
| `docs/index.html` | Página publicada (se genera sola) |

## Puesta en marcha (una sola vez)
Settings → Pages → *Deploy from a branch* → `main`, carpeta `/docs`. Settings → Actions → General → *Read and write permissions*. Luego Actions → *Actualizar cartera global* → **Run workflow**.
