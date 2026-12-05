# Inversión Racional: Cartera global y ganancias del S&P 500

Tablero interactivo que descompone una cartera repartida entre SPY, QQQ y Berkshire Hathaway en las empresas que contiene (sin doble conteo, con el efectivo y el residual de mercado de BRK identificados), la compara con SPY, QQQ y BRK-A, e incorpora la pestaña **S&P 500 → Ganancias** con valuación forward y proyecciones de FactSet.

**Tablero actualizado:** https://maurosimeonoff.github.io/InversionRacional/ &nbsp;·&nbsp; [Abrir en Colab](https://colab.research.google.com/github/maurosimeonoff/InversionRacional/blob/main/Finanzas-GitHub.ipynb)

## Cómo funciona
Hay dos procesos independientes de GitHub Actions:

- **Actualizar datos:** ejecuta `actualizar.py --refresh` todos los días a las 18:30 (Buenos Aires), después del cierre de EE. UU. Consulta FactSet a diario; sus informes suelen publicarse semanalmente, por lo que un chequeo sin informe conserva la última observación válida. Hay un segundo intento a las 20:30. Los errores de FactSet se muestran en la pestaña sin borrar el histórico disponible.
- **Publicar interfaz:** al cambiar `actualizar.py` o sus pruebas, regenera `docs/index.html` con el último caché validado, sin consultar a los proveedores de datos. Así los cambios visuales y de cálculo pueden publicarse aunque una fuente externa esté temporalmente caída.

La fecha de los datos corresponde al último proceso de actualización exitoso; publicar una nueva interfaz no la adelanta. El histórico FactSet se reprocesa desde los CSV versionados en cada generación y la serie analítica `SPX` queda persistida en `data/ultima_publicacion.json`; los huecos no se interpolan para estadísticas. La relación semanal usa variaciones contemporáneas de semanas consecutivas con informe, sin desfase ni interpolación. El cuaderno de Colab descarga el mismo `actualizar.py` y los datos versionados: no hay dos copias del programa.

## Interfaz
La presentación utiliza una identidad editorial independiente inspirada en el lenguaje visual corporativo de Accenture: negro, blanco y violeta, con tipografía libre Inter. No existe afiliación con Accenture. Los números se presentan con coma para miles y punto para decimales; las fechas se muestran como `dd/mm/aaaa`.

La bienvenida selecciona la frase aleatoria antes de hacerse visible: no muestra una cita de respaldo ni permite acceder a la navegación lateral mientras está abierta. El banco distingue traducciones de citas originales y síntesis editoriales, siempre enlazadas al documento primario de Berkshire.

La navegación sigue una regla común: las vistas permanecen estables al desplazar el contenido; el scroll no cambia de sección ni activa efectos. Las secciones se abren mediante clic explícito en la navegación y reciben una transición breve y sutil. La preferencia del sistema por movimiento reducido se respeta.

El archivo editorial de Warren Buffett enlaza las cartas oficiales a accionistas de 1977–2024 y amplía el corpus con el mensaje del 10/11/2025, la carta de transición del 18/09/2026 y el mensaje de Acción de Gracias del 16/11/2026. Las síntesis se identifican como tales y no se presentan como citas literales. Berkshire anunció el fallecimiento de Warren E. Buffett el 01/12/2026; el carrusel queda definido como archivo histórico, sin sugerir nuevas publicaciones del autor.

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
| `data/sp500_forward_eps_full.csv` | Informes históricos FactSet, incluidas revisiones para auditoría |
| `data/sp500_dias_chequeados.csv` | Auditoría de fechas consultadas y estado del parser |
| `docs/index.html` | Página publicada (se genera sola) |
| `docs/media/warren-buffett.webp` | Retrato de bienvenida (WebP sin pérdida visual, transparente) |
| `docs/sounds/cash-register.mp3` | Sonido de bienvenida (CC0; origen y licencia en `docs/sounds/README.md`) |
| `data/buffett_citas.json` | Banco editorial de citas traducidas y síntesis, diferenciadas y vinculadas a documentos oficiales de Buffett (1977–2026) |

## Puesta en marcha (una sola vez)
Settings → Pages → *Deploy from a branch* → `main`, carpeta `/docs`. Settings → Actions → General → *Read and write permissions*. Luego Actions → *Actualizar cartera global* → **Run workflow**.
