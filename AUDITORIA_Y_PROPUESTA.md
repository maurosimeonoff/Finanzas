# Auditoría y propuesta — proyecto Finanzas

**Corte de auditoría:** 30/11/2026  
**Repositorio:** https://github.com/maurosimeonoff/Finanzas  
**Página publicada:** https://maurosimeonoff.github.io/Finanzas/  
**Rama de trabajo:** `auditoria-bloque-1`  
**Alcance:** auditoría del código y del caché publicado; implementación del Bloque 1. Los cambios todavía no están integrados en `main`.

## 1. Conclusión ejecutiva

La descomposición económica SPY + QQQ + BRK y el motor de simulación tienen una base funcional, pero la revisión detectó cuestiones que podían inducir a conclusiones cuantitativas incorrectas:

1. El rendimiento anual se mostraba incluso con rangos de apenas 30 días.
2. La volatilidad negativa, la correlación y la beta se informaban con muestras insuficientes.
3. La frecuencia histórica ganadora se elegía con el mejor puntaje puntual, sin tolerancia para diferencias pequeñas ni desempate por menor rotación.
4. La frecuencia "Óptima" podía parecer una recomendación prospectiva, aunque es una selección retrospectiva dentro de la misma muestra.
5. La reinversión de dividendos estaba fijada en 65%, aunque la especificación la definía como editable.
6. El período "1 día" restaba un día calendario, no una rueda observada.
7. La tabla Δ incluía diferencias de asignación y negociado que no eran comparaciones homogéneas.
8. La etiqueta de costos del optimizador podía mostrar el costo de una cartera distinta de la regla de rebalanceo realmente aplicada.

El Bloque 1 incorpora correcciones para esos puntos, comprime el almacenamiento de dividendos y añade pruebas. **GitHub Actions ejecutó 62 pruebas, todas aprobadas, y regeneró la interfaz desde el caché validado.** La solicitud sigue abierta y no fue integrada en `main`.

## 2. Frecuencia de rebalanceo: qué dice realmente la evidencia

### 2.1 Resultado replicado con el caché vigente

Se replicó de forma independiente la lógica de simulación sobre el caché del repositorio, con:

- Cartera: **60% SPY / 25% QQQ / 15% BRK-A**.
- Inicio común: **10/03/1999** (QQQ es el activo que limita la historia).
- Fin: **27/11/2026**.
- Horizonte: **27.72 años**.
- Fricción: **0.1815% sobre compras + ventas**.
- Precios: serie ajustada de Yahoo Finance que traía el caché al momento de la revisión. Como el caché todavía no tenía cierres y dividendos separados, el resultado es bruto de la retención de dividendos que el modelo contempla para la nueva serie neta.

| Regla | Puntaje | Rendimiento anual | Volatilidad negativa anual | Rebalanceos | Costo acumulado sobre capital inicial |
|---|---:|---:|---:|---:|---:|
| Desvío 15% | 0.7329 | 9.86% | 13.45% | 3 | 0.37% |
| Desvío 10% | 0.7110 | 9.64% | 13.56% | 5 | 0.71% |
| Desvío 7.5% | 0.7023 | 9.56% | 13.61% | 8 | 0.62% |
| Anual | 0.7002 | 9.48% | 13.54% | 27 | 0.69% |
| Semestral | 0.6995 | 9.48% | 13.55% | 55 | 0.96% |
| Trimestral | 0.6963 | 9.47% | 13.59% | 111 | 1.48% |
| Cada 4 meses | 0.6960 | 9.44% | 13.57% | 83 | 1.29% |
| Cada 2 meses | 0.6918 | 9.40% | 13.58% | 166 | 1.86% |
| Desvío 5% | 0.6898 | 9.39% | 13.61% | 13 | 0.37% |
| Mensual | 0.6887 | 9.38% | 13.61% | 332 | 2.54% |
| Desvío 2% | 0.6874 | 9.37% | 13.63% | 65 | 1.20% |
| Semanal | 0.6858 | 9.34% | 13.62% | 1 446 | 5.05% |
| Diario | 0.6825 | 9.30% | 13.63% | 6 973 | 11.00% |
| Sin rebalanceo / Desvío 20% | 0.6610 | 9.05% | 13.69% | 0 | 0.00% |

La réplica redondea a **9.86% de rendimiento anual y 13.45% de volatilidad negativa anual** para la cartera 60/25/15. El cociente es aproximadamente 0.733.

### 2.2 No existe una frecuencia universalmente óptima

El ganador cambia al dividir la historia:

| Período | Regla ganadora | Puntaje | Rendimiento anual | Volatilidad negativa | Rebalanceos |
|---|---|---:|---:|---:|---:|
| Toda la muestra | Desvío 15% | 0.7329 | 9.86% | 13.45% | 3 |
| Primera mitad (1999–2013) | Desvío 15% | 0.2973 | 4.37% | 14.71% | 2 |
| Segunda mitad (2013–2026) | Trimestral | 1.2972 | 15.53% | 11.97% | 55 |
| 2000–2009 | Desvío 20% / sin rebalanceo | 0.0170 | 0.25% | 14.93% | 1 / 0 |
| 2010–2019 | Cada 2 meses | 1.3768 | 14.51% | 10.54% | 59 |
| 2020–2026 | Desvío 5% | 1.1027 | 15.52% | 14.07% | 3 |

La comparación por subperíodos es diagnóstica, no una validación estadística completa: los períodos y regímenes de mercado no son independientes y se eligieron retrospectivamente. Aun así, es suficiente para demostrar que no corresponde vender el ganador de toda la historia como una frecuencia óptima para el futuro.

**Recomendación metodológica:** mantener la selección histórica como herramienta de análisis y transparencia, no como recomendación automática de inversión. Presentar puntaje, cantidad de operaciones y costo acumulado de las 15 reglas; agregar validación temporal fuera de muestra (por ejemplo, elegir en una ventana de entrenamiento y evaluar en la ventana siguiente). No fijar mensual por costumbre ni reemplazarlo por trimestral sin evidencia.

### 2.3 Qué significa el umbral de desvío del 5%

El código no usa una banda individual de ±5 puntos porcentuales para cada activo. Calcula:

`desvío = 0.5 × Σ |peso actual − peso objetivo|`

Cuando ese desvío alcanza el umbral, la cartera vuelve a los pesos objetivo. Por construcción, ese valor equivale al porcentaje del patrimonio que debe comprarse (o venderse) para volver a la asignación objetivo. Es una regla de rotación total de un solo lado, no la regla clásica de bandas 5/25. No cambiar esta definición sin crear una modalidad separada y describirla.

### 2.4 Contexto externo

Vanguard estudió decisiones de rebalanceo en una cartera diversificada de acciones y bonos y encuentra que el resultado cambia según calendario, umbrales, costos y supuestos de mercado. Su análisis no justifica trasladar una frecuencia fija a esta cartera, que combina tres exposiciones de renta variable y tiene concentraciones/solapamientos diferentes.

Referencia: [Vanguard — Rational rebalancing: An analytical approach to multiasset portfolio rebalancing decisions and insights (2022)](https://corporate.vanguard.com/content/dam/corp/research/pdf/rational_rebalancing_analytical_approach_to_multiasset_portfolio_rebalancing.pdf).

## 3. Cambios implementados en el Bloque 1

Cambios preparados en `auditoria-bloque-1`:

| Área | Cambio |
|---|---|
| Rendimiento anual | Se calcula y muestra solo con al menos 365.25 días corridos. |
| Riesgo y relación | Volatilidad negativa, correlación y beta requieren al menos 20 intervalos de rendimiento; por debajo se muestra n/d. El cociente rendimiento/volatilidad también queda n/d cuando falta alguno de sus componentes. |
| Optimización de período corto | Requiere al menos un año de historia y 20 ruedas de datos. |
| Selección histórica | Se conserva el universo de 15 reglas. Se consideran comparables las reglas a menos de 0.02 unidades de puntaje respecto del máximo; entre ellas se elige la de menor número de rebalanceos y luego mayor puntaje. Se conserva el ranking completo en el resultado interno. |
| Etiqueta | "Óptimo histórico" pasa a "Mejor resultado histórico" para no sugerir optimalidad futura. |
| Período 1 día | Usa las dos últimas observaciones disponibles, no el día calendario anterior. |
| Dividendos | Porcentaje de reinversión editable entre 0% y 100%, 65% inicial, guardable mediante "Establecer". Al cambiarlo se invalidan las series almacenadas en memoria y se recalculan las estadísticas. |
| Tamaño del caché | Los dividendos se guardan como pares de índice e importe, no como vectores densos de ceros. Se guarda el cierre ajustado por divisiones de acciones con cuatro decimales y se elimina el precio redundante cuando hay datos de dividendos. |
| Compatibilidad | El motor conserva la lectura de cachés anteriores que solo tengan `v`; el nuevo cálculo neto se usa cuando existen `c` y `d`. |
| Tabla Δ | Se quitan las filas Asignación y Negociado; el encabezado queda como Δ con una ayuda dinámica A − B. Correlación y beta quedan neutras. |
| Costos | La nota del optimizador muestra el número de rebalanceos y costo de la regla efectivamente aplicada, no el costo del vector de ponderaciones óptimo de Markowitz. |
| Antigüedad | Se calcula en ruedas regulares de NYSE y contempla feriados ordinarios. No contempla cierres extraordinarios ni horarios reducidos. |
| Documentación | Se crea `ESPECIFICACION.md` como documento madre. |

### Compatibilidad de dividendos

El caché vigente al comenzar la auditoría tenía fechas y series `v`, pero no `c` ni `d`. Por ese motivo, una regeneración desde ese caché sigue mostrando la serie histórica de rendimiento total bruto y su advertencia. La serie neta configurable y la compresión de dividendos se activan después de una extracción nueva exitosa. No debe afirmarse que la publicación actual ya está usando el índice neto hasta verificarlo en el nuevo caché.

## 4. Auditoría financiera y de controles

### Correcto o razonable en la versión revisada

- La fricción se aplica sobre compras más ventas (monto bruto negociado) en cada rebalanceo y modifica el rendimiento simulado. Las pruebas existentes ya cubrían que un costo alto reduce el rendimiento y que sin rebalanceo no se incurre en costo de rebalanceo.
- La regla de desvío se activa por la mitad de la suma de diferencias absolutas de ponderaciones.
- El optimizador de ponderaciones excluye la Cartera como activo constituyente, para no optimizar una cartera contra sí misma.
- La frontera eficiente filtra puntos dominados y refina localmente la malla.
- El cálculo de desglose BRK se documenta como acciones públicas + efectivo bruto + residual implícito; el residual no se debe presentar como valor razonable de negocios privados.
- La página se genera desde datos embebidos; las interacciones del navegador no realizan consultas de precios en vivo.

### Problemas corregidos en este bloque

Los siete primeros puntos de la lista del apartado 1, además de la compresión y la edad de los datos, se corrigen en esta rama. La batería nueva agrega pruebas unitarias para dividendos dispersos, reinversión variable, muestras cortas, muestras largas, desempate y calendario bursátil.

### Pendientes de auditoría y verificaciones

- **Extracción en vivo:** no se verificó en esta tarea que State Street, Invesco, CNBC, Berkshire y Yahoo Finance estén respondiendo hoy con los formatos esperados. Debe comprobarse en la próxima ejecución de `actualizar.yml`.
- **GitHub Actions:** validación realizada el 30/11/2026: 62 pruebas aprobadas en 5.96 segundos y regeneración desde el caché validado completada. No se ejecutó extracción en vivo.
- **Navegadores:** no se realizaron capturas ni pruebas manuales en Chromium, Safari y Firefox a 1600×900, 1920×1080 y 390×844. El problema móvil sigue pendiente.
- **Cartera y Privados:** no se completó en esta etapa una auditoría visual exhaustiva de esas dos solapas.
- **Crecimiento del repositorio:** todavía no se midió la reducción real del JSON después de una extracción con dividendos. Medir antes/después cuando haya un nuevo caché con `c`/`d`.
- **Calendario:** la antigüedad cubre feriados regulares, pero no cierres extraordinarios ni sesiones abreviadas. Para precisión completa conviene evaluar una dependencia con calendario oficial mantenido o probar los feriados contra la tabla oficial de NYSE.
- **Datos fuente:** comprobar en una extracción real que los cierres, dividendos, split adjustments y fechas estén alineados para cada activo. El fallback anterior se mantiene explícitamente bruto.

### Limpieza del código: no adelantar decisiones

Claude sugirió borrar `buscar`, `fasof`, `tabla_dom` y las funciones de recuperación del caché desde HTML. No se eliminan en el Bloque 1:

- Que una función tenga una única aparición textual no demuestra que esté muerta: puede usarse mediante callbacks, referencias dinámicas o pruebas.
- `extraer_cache_pagina`, `_inner_html` y `_contenido_despues_del_titulo` forman parte de la ruta de recuperación si no existe el JSON de caché; quitarlas exige eliminar formalmente esa recuperación.
- La eventual eliminación de `lxml` requiere probar la dependencia efectiva de `pandas.read_html`.
- `cart()` y `metricOpt()` comparten lógica de simulación. La unificación puede evitar divergencias, pero debe encararse con pruebas de equivalencia y sin mezclarla con el ajuste cuantitativo ya realizado.
- Eliminar archivos del repositorio requiere comprobar sus referencias en el cuaderno y en los flujos de GitHub Actions.

## 5. Plan de trabajo restante

### Bloque 2 — Comparativa estilo TradingView

Objetivo: profesionalizar el gráfico y la lectura de la tabla sin tocar fórmulas financieras ya estabilizadas.

1. Dos modos de escala claramente diferenciados: "%" y "Log". Mantener la misma definición de variación porcentual y explicar los valores base; evitar que la escala log transforme el significado del eje.
2. En "Todo", resolver la compresión visual de los años iniciales sin ocultar caídas ni dar una impresión falsa de variación. Evaluar escala logarítmica con etiquetas porcentuales y alternativa de rango/recorte.
3. Panel inferior de caídas desde máximos, con escala y rango sincronizados con el gráfico superior.
4. Cruz de seguimiento con fecha y valor por serie; etiqueta de último valor.
5. Fuente Inter consistente en página y Plotly, cifras tabulares y formato argentino: punto decimal y espacio fino para miles. No usar coma de miles.
6. Colores condicionales solo donde existe orden económico unívoco; acompañar con símbolo o texto.
7. Gráfico horizontal de las 15 reglas de rebalanceo, ordenadas por puntaje, con cantidad de operaciones, costo acumulado y fricción activa. El control de fricción debe actualizar efectivamente el ranking y la regla seleccionada.
8. Diseño de escritorio a 1600×900 y 1920×1080 sin desplazamiento vertical innecesario, sin superposición de controles.

### Bloque 3 — Móvil y Cartera

1. Navegación inferior real en pantallas angostas, no una barra lateral comprimida.
2. Diseño de una columna, gráficos con altura mínima útil y tablas desplazables horizontalmente cuando sea necesario.
3. Revisar la solapa Cartera en escritorio y móvil: jerarquía de títulos, leyendas, tablas, espacios y actualización de tamaños.
4. Mantener coherencia de nombres, incluyendo "Residual BRK".

### Bloque 4 — Diagrama de flujo y resultados

1. Reordenar nodos para evitar superposición de etiquetas.
2. Unificar "Energía (BHE)" y BHE, y los nombres de ganancias atribuibles.
3. Mostrar "interanual" completo, sin abreviatura ambigua.
4. Incorporar márgenes porcentuales solo si el denominador y el período están explícitos.
5. Mantener conciliación contable: no inventar flujos ni convertir partidas negativas en flujos positivos.

### Bloque 5 — Limpieza, idioma e integración

1. Revisar funciones sin uso con búsqueda de referencias y pruebas; eliminar únicamente lo demostrado como muerto.
2. Revisar la recuperación desde HTML, dependencias, flujos y duplicación de simulación.
3. Revisar variables CSS repetidas y dependencias tipográficas.
4. Completar glosario castellano en todo texto visible, incluidos avisos, gráficos, nombres de botones y documentación.
5. Reemplazar el README por una portada breve que enlace a `ESPECIFICACION.md` y a la página.
6. Medir el peso de los archivos generados después de siete actualizaciones.
7. Actualizar la bitácora con cambios ya integrados, fecha, pruebas y pendientes reales.

## 6. Instrucción de ejecución para la próxima IA

Trabajar exclusivamente sobre una rama, leer primero `ESPECIFICACION.md` y esta auditoría, inspeccionar el código real antes de editar y ejecutar un solo bloque por vez. No modificar `main` ni integrar la solicitud de cambios sin autorización del dueño. No cambiar premisas financieras cerradas sin explicar el efecto y pedir autorización. Al terminar cada bloque, informar archivos modificados, pruebas ejecutadas, pruebas no ejecutadas y pendientes. No afirmar que una interfaz se ve bien en un tamaño de pantalla sin haberla renderizado y revisado.



---

## 7. Integración de ganancias futuras — FactSet

**Rama de implementación:** `integracion-factset-ganancias-futuras`.

### Alcance incorporado
- Motor independiente `factset.py` para descubrir informes, descargar PDF, extraer fecha, precio, Forward P/E, EPS, objetivo, retorno y crecimiento CY; mantiene el histórico y la caché en el repositorio, sin Google Drive.
- Reconstrucción inicial desde el 01/04/2011, fecha alineada con el lanzamiento de Earnings Insight informado en 2011. Se conserva el avance por lotes y cada corrida incremental continúa las fechas pendientes.
- Reconsulta de los últimos 21 días para capturar revisiones. La versión del parser permite invalidar resultados de parseo previos.
- Deduplicación por fecha con prioridad a consistencia, completitud y revisión.
- Auditoría que conserva movimientos extremos verificados y excluye precios no verificables o incompatibles con el EPS forward de vecinos verificados.
- Nueva solapa interactiva de FactSet, con Forward P/E, EPS, crecimiento CY, target 12m, escenario EPS/P/E implícito, sesgo, MAE, correlación, R² de cambios no solapados y tabla histórica.
- Gráficos Plotly y tabla navegable; no se genera imagen estática.
- Actualización diaria independiente, con tolerancia a fallas externas de FactSet.

### Archivos nuevos o ampliados
`factset.py`, `tests/test_factset.py`, `.github/workflows/reconstruir-factset.yml`, `actualizar.py`, `.github/workflows/actualizar.yml`, `.github/workflows/publicar.yml`, `ESPECIFICACION.md` y `README.md`.

### Criterios de aceptación pendientes de resultado
1. El primer workflow debe reconstruir y guardar `data/sp500_forward_eps_full.csv` y `data/sp500_dias_chequeados.csv`.
2. El número de observaciones, fechas inicial/final, errores de parseo y días comprobados se deben leer de los archivos generados; no se supone que coincidan con los 508 informes y 9.402 chequeos del extracto compartido.
3. Las pruebas nuevas de parser, deduplicación y auditoría deben pasar junto con la batería de cartera.
4. `actualizar.py --build-from-cache` debe generar el HTML con la solapa y sus datos embebidos.
5. Falta la inspección visual real del tablero y de la nueva solapa en escritorio y móvil; no se declara aprobada antes de ejecutarla.

### Limitaciones metodológicas
- La reconstrucción comienza el 01/04/2011, cuando se lanzó Earnings Insight; la primera fecha con un PDF disponible se determina con el sondeo, no se fija por supuesto.
- El Forward EPS es precio del índice / Forward P/E, no un EPS reportado independiente.
- El escenario a 12 meses iguala el crecimiento CY+2 al CY+1 cuando no hay una tasa CY+2 disponible. Es una hipótesis transparente, no una proyección publicada por FactSet.
- La auditoría de pronósticos usa vencimientos aproximados de 12 meses con tolerancia de ±10 días. Las ventanas emparejadas se solapan en el histórico semanal; por ello el tamaño efectivo de muestra es sustancialmente menor que el número de informes.



---

## 8. Estado de implementación ampliada — 30/11/2026

### Código incorporado en la rama
- **Bloque 1:** controles de muestras cortas, mínimo anual para la selección, tolerancia del selector, desempate por menos operaciones, dividendos editables, fricción activa y rango de 1 día basado en dos ruedas.
- **Bloque 2:** panel inferior de caídas rebasado al rango, sincronización temporal con el gráfico de retornos, cursor unificado y rótulos de último valor; selector de escala lineal porcentual o logarítmica con base 100; ranking horizontal de las 15 reglas recalculado con la fricción y pesos vigentes.
- **Bloque 3:** navegación inferior para móvil, seis solapas, vistas apiladas y controles/gráficos responsivos. El código está adaptado, pero no se declara verificado visualmente hasta inspeccionar Chromium/Safari/Firefox y resoluciones.
- **Bloque 4:** variación «interanual» escrita completa, consolidación de nombres BHE y BRK atribuible, nodos posicionados explícitamente y tratamiento de pérdidas sin convertirlas en flujos positivos. La ausencia de solapamiento visual debe comprobarse con una captura real.
- **Bloque 5:** README breve y especificación madre ampliada. No se borraron funciones ni CSS sin probar que fueran código muerto; la limpieza exhaustiva de duplicaciones y medición de tamaño queda pendiente.

### Validación automática
- **74/74 pruebas aprobadas** en GitHub Actions en el commit `bacff183`.
- Regeneración de `docs/index.html` desde caché validado exitosa en esa misma corrida.
- Hubo cambios posteriores de documentación/metodología y presentación que se vuelven a validar en el CI más reciente. El resultado de ese CI debe ser la referencia final.
- La compilación JavaScript se prueba con Node; no sustituye una inspección visual en navegador.

### Histórico FactSet: estado real
- La reconstrucción inicial está en cola detrás de una ejecución histórica anterior. La corrida anterior usa un corte temporal más reciente y una revisión previa del workflow; si no puede publicar el resultado, se conserva la nueva corrida incremental de abril de 2011.
- **No declarar reconstruida la base ni informar cantidades** hasta comprobar que los archivos `data/sp500_forward_eps_full.csv` y `data/sp500_dias_chequeados.csv` existen en la rama, leer sus fechas/número de filas, y verificar que el HTML incorpora sus observaciones.
- La tarea diaria en `actualizar.yml` se ejecuta después de incorporar la rama a la rama principal y conserva el histórico en GitHub.

