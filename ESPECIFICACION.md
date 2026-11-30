# Especificación madre — proyecto Finanzas

Documento de referencia para cualquier persona o IA que trabaje en el repositorio. Si algo de acá contradice una instrucción puntual del dueño, gana la instrucción y se actualiza este archivo. Última revisión: 30/11/2026.

## 1. Objetivo

Herramienta de análisis bursátil, confiable y reproducible, que:

1. Descompone económicamente una cartera de **SPY + QQQ + BRK** (sin doble conteo) en las empresas que contiene.
2. Compara activos y la cartera con series históricas y estadísticos, y optimiza ponderaciones por **rendimiento anual / volatilidad negativa**.
3. Se publica sola todos los días en GitHub Pages y también corre en Google Colab.
4. Incluye la solapa **Ganancias futuras** con histórico interactivo de FactSet Earnings Insight.

Prioridades, en orden: exactitud financiera, integridad de datos, corrección matemática, ausencia de sesgo de anticipación, robustez operativa, eficiencia y diseño. Es también una pieza de portafolio profesional: la estética y la novedad importan, pero nunca prevalecen sobre la calidad de los datos y los cálculos.

## 2. Arquitectura

| Archivo | Función |
|---|---|
| `actualizar.py` | Programa madre de la cartera: extrae SPY/QQQ/BRK, calcula y genera la interfaz. Modos: `--refresh` y `--build-from-cache`. También integra el histórico FactSet al HTML. |
| `factset.py` | Módulo único de extracción, auditoría, deduplicación y persistencia histórica de FactSet Earnings Insight. No depende de Google Drive. |
| `.github/workflows/actualizar.yml` | Actualiza cartera y FactSet todos los días a las 18:00 (Buenos Aires); la falla de FactSet no bloquea la cartera base. |
| `.github/workflows/reconstruir-factset.yml` | Reconstrucción inicial de la serie histórica en una rama de trabajo; la tarea incremental queda en el flujo diario. |
| `.github/workflows/publicar.yml` | Corre pruebas y regenera la interfaz al cambiar código o documentación. |
| `tests/test_actualizar.py`, `tests/test_factset.py` | Pruebas automáticas de cartera, interfaz y FactSet. |
| `data/ultima_publicacion.json` | Último conjunto de datos de cartera validado. |
| `data/sp500_forward_eps_full.csv` | Serie histórica de informes FactSet, una observación única por fecha. |
| `data/sp500_dias_chequeados.csv` | Caché persistente de fechas consultadas, estado y versión del parser. |
| `docs/index.html` | Página publicada (generada; no se edita a mano). |
| `Finanzas-GitHub.ipynb` | Acceso desde Colab: descarga y ejecuta `actualizar.py`. |

Regla: **una sola fuente de código por dominio**. `actualizar.py` es la fuente madre del tablero y `factset.py` el motor especializado de FactSet. La página no consulta proveedores desde el navegador: los datos se descargan en Actions, se guardan en Git y se embeben en el HTML; los gráficos y filtros son interactivos en JavaScript.

## 3. Fuentes y datos

- **SPY:** archivo diario de posiciones de State Street. **QQQ:** Invesco (CSV directo, Chrome con lectura de red o Playwright). **BRK (acciones y capitalización):** CNBC. **BRK (resultados trimestrales):** PDF oficial en berkshirehathaway.com. **Negocios de BRK:** berkshirehathaway.com/subs/sublinks.html. **Precios y dividendos:** Yahoo Finance (`yfinance`, `auto_adjust=False`, `actions=True`).
- Sin respaldos estáticos ni datos inventados: si una fuente falla, se informa cuál y el sistema conserva la publicación y el caché anteriores.
- Cada fuente muestra su fecha de dato y antigüedad. La antigüedad se expresa en **ruedas regulares de NYSE**, excluyendo fines de semana y feriados ordinarios contemplados por el calendario. No se modelan cierres extraordinarios ni horarios de cierre anticipado.
- Los nombres internos de campos de proveedores (por ejemplo, `Adj Close`) pueden conservarse en el código cuando son identificadores exigidos por su interfaz; no deben aparecer como texto explicativo para el usuario.

## 4. Metodología de la cartera

- Aporte de un activo = peso dentro de su fuente × asignación de esa fuente. Cada fuente se reescala a 100% y se informa la brecha de origen (tolerancia 1.0%).
- **BRK dentro de SPY** se reemplaza por la composición de BRK y se suma a la asignación directa (sin doble conteo). Doble clase por símbolo canónico (Alphabet, Lennar, Fox, News Corp).
- **Berkshire se abre en:** acciones públicas informadas (13F + excepciones de fecha de CNBC, valuadas al último cierre hábil), **efectivo bruto** (incluye ferroviario/BNSF; el neto es informativo) y **Residual BRK** = capitalización − acciones públicas − efectivo bruto. El residual es implícito de mercado: absorbe el desfase entre el balance trimestral y el precio vigente; **no es una valuación de los negocios privados**.
- QQQ: solo el efectivo identificado va a "Efectivo"; futuros, garantías, colaterales, dividendos pendientes y divisas quedan separados.
- Control de cierre: la cartera debe sumar 100% (`assert`) y las posiciones de BRK deben coincidir con el TOTAL de CNBC dentro de 1.0%.
- Clases de BRK: 1 acción A = 1.500 acciones B (la A se convierte en B, no al revés); la B tiene 1/1.500 de los derechos económicos y 1/10.000 del voto (fuente: berkshirehathaway.com/compab.pdf). La cartera consolida por valor económico; la comparativa usa **BRK-A** (más historia) y su rendimiento porcentual representa el de la B. El volumen de BRK suma A + B.

## 5. Comparativa cuantitativa: fórmulas y supuestos

- **Activos:** Cartera (pesos del selector), SPY, QQQ, BRK-A y uno más a elección (catálogo descargado a diario: 20 principales posiciones y ETF de referencia; cualquier otro, desde Colab con `Otro_activo`).
- **Series con dividendos:** índice de rendimiento neto = producto diario de `(cierre ajustado por divisiones de acciones + porcentaje reinvertido del dividendo) / cierre anterior`. El porcentaje reinvertido por defecto es **65%**, editable en la Comparativa y persistente mediante "Establecer"; el 35% restante es una retención efectiva supuesta, no una afirmación sobre la carga fiscal individual.
- **Caché nuevo:** cada activo conserva el cierre ajustado por divisiones de acciones (`c`) y dividendos en formato disperso: pares `[índice relativo, importe]` (`d`). Se evita guardar una serie densa de ceros de dividendos y se elimina el precio ajustado redundante cuando existen ambos datos.
- **Compatibilidad histórica:** los cachés anteriores que solo contienen `v` siguen funcionando mediante la serie ajustada por dividendos de Yahoo Finance. Esa alternativa es un rendimiento total bruto; la interfaz debe advertirlo y nunca presentarlo como neto. El nuevo índice neto se activará cuando la próxima extracción produzca `c` y `d`.
- **Rendimiento anual compuesto:** `(1 + retorno total)^(365.25 / días corridos) − 1`. **Solo se muestra con un rango de al menos 365.25 días**; por debajo, "n/d".
- **Volatilidad negativa anual:** raíz de (suma de cuadrados de retornos diarios inferiores a 0 / años del rango). Umbral 0%; sin tasa libre de riesgo. Se muestra solo con **20 o más intervalos de rendimiento**.
- **Rendimiento / volatilidad negativa** = rendimiento anual ÷ volatilidad negativa anual. Es el criterio de optimización y selección de rebalanceo; si alguno de sus componentes no está disponible, se muestra "n/d".
- **Correlación y beta:** retornos del rango contra el segundo activo del Δ. Requieren 20 o más intervalos de rendimiento. Se muestran en neutro: no hay un valor universalmente mejor.
- **Caída máxima y distancia al máximo:** medidas dentro del rango elegido; el pico es el máximo del propio rango.
- **Rango común:** con "Todo", todos los activos se comparan desde la fecha del activo más joven (cuello de botella).
- **Cartera:** rebalanceo configurable: sin rebalanceo, diario, semanal, mensual, cada 2, 3, 4, 6 o 12 meses, o por desvío acumulado. El umbral mide la mitad de la suma de desvíos absolutos entre pesos actuales y objetivo; equivale al volumen de compras (o ventas) necesario para volver a los pesos objetivo como porcentaje del patrimonio. **No es una banda individual de ±5 puntos porcentuales por activo.**
- **Selección de frecuencia histórica:** compara y muestra un ranking de 15 candidatas con la fricción vigente. Maximiza rendimiento anual / volatilidad negativa después de costos. Las reglas cuyo puntaje quede a menos de **0.02 unidades del máximo** forman el grupo comparable; dentro de ese grupo se elige la de menos rebalanceos y, si también empatan en cantidad, la de mayor puntaje. El ranking informa puntaje, rendimiento, volatilidad negativa, rebalanceos y costo acumulado; resalta la regla aplicada. Es selección dentro de muestra, no predice el futuro y puede sobreajustarse.
- **Fricción:** **0.1815% sobre el monto bruto operado** (compras + ventas), editable y aplicada en cada rebalanceo. Es un supuesto integral del modelo, no una tarifa verificada; debe representar comisiones, derechos, impuestos y diferencial de compra y venta.
- **Optimización de ponderaciones:** nube factible en malla de 5% (refinamiento local a 1%), frontera no dominada en (volatilidad negativa, rendimiento anual), mejor resultado por el puntaje. Sin posiciones cortas. Combina SPY, QQQ, BRK y el activo de "Otro"; excluye Cartera. Requiere al menos un año de historia y 20 ruedas.
- La cartera de referencia no incluye costo de entrada inicial y no se aplica fricción a SPY/QQQ/BRK individuales: comparación simplificada, documentada.
- El período "1 día" significa el último intervalo entre dos observaciones disponibles del mercado; no se resta simplemente un día calendario.

## 6. Interfaz y estilo

- **Estructura:** seis solapas: Cartera, Comparativa, Privados, Resultados, Ganancias futuras y Metodología. En escritorio se prioriza aprovechar el alto disponible; en móvil se usa una barra inferior fija y vistas de una columna. La revisión visual manual por navegador/resolución todavía debe registrarse por separado.
- **Modo nocturno** con identidad propia (fondo azul petróleo, acento ámbar `#e5b940`, verde activo `#80e28e`). Colores de series fijos: SPY `#6FA3DB`, QQQ `#F5973A`, BRK `#6CBF6A`, Cartera ámbar.
- **Comparativa:** gráfico de retornos rebasados al inicio del rango, cursor unificado con fecha/valores y etiquetas del último punto. El panel inferior calcula la caída desde máximo desde ese mismo comienzo y sincroniza rango/zoom con el superior. El modo lineal muestra retorno porcentual; el modo `Log · base 100` representa el valor de 100 invertidos en eje logarítmico, no un retorno porcentual. Período `Desde/Hasta` y botones 1d, 1s, 1m, 3m, 6m, YTD, 1a, 3a, 5a, 10a y Todo.
- **Tipografía:** Inter con alternativas de sistema (`ui-sans-serif`, Segoe UI, Roboto); no se distribuyen ni incrustan archivos de fuentes. Se usa tipografía tabular en valores y tamaños responsivos.
- **Números:** coma como separador de miles y punto decimal en toda la interfaz; menos tipográfico `−`; asignaciones en enteros; el resto según precisión analítica; nunca mezclar puntos porcentuales (`pp`) con porcentajes (`%`).
- **Colores condicionales:** verde = mejor, ámbar = medio, rojo = peor en retorno total, rendimiento anual y rendimiento/volatilidad (más es mejor) y volatilidad negativa, caída máxima y distancia al máximo (menor pérdida es mejor). Correlación y beta van en neutro. El Δ sigue la misma regla de la fila. Acompañar con ▲/▼; nunca solo color.
- **Columna Δ:** encabezado solo "Δ" con ícono "?" que explica "Δ = A − B" con los nombres elegidos. Por defecto Cartera − SPY; se puede elegir cualquier par. Las filas "Asignación" y "Negociado" no se incluyen como diferencias porque no tienen una comparación homogénea válida.
- **Controles:** "Establecer" guarda el estado en el navegador (clave `cg_comp_v1` y las de Cartera): pesos, activos, Δ, período, rebalanceo, fricción, reinversión de dividendos y escala. "Portafolio" = SPY, QQQ, BRK y Cartera con Δ vs SPY; "Vacío" = solo el par del Δ. "Equiponderar" deja 34/33/33 (enteros).
- Todo botón o parámetro visible debe afectar al cálculo; si no puede (por rango insuficiente), se deshabilita o explica la limitación.
- Notas al pie, "?" y Metodología deben reflejar siempre las premisas reales del código. La metodología cuantitativa se genera desde el código al regenerar desde caché.

### Reglas de visualización añadidas
- La Comparativa conserva el retorno rebasado al primer día del rango actual. La caída inferior usa el pico acumulado desde ese mismo inicio; no arrastra máximos anteriores al rango seleccionado.
- El zoom o el rango temporal puede modificarse desde cualquiera de los dos gráficos y se refleja en ambos. El eje lineal es porcentual; el modo logarítmico usa un índice de riqueza base 100.
- El ranking de frecuencias depende de los pesos y de la fricción vigente; cambiar el costo invalida la cartera cacheada y fuerza recálculo.
- La solapa Ganancias futuras incorpora distribuciones de P/E, R² y retornos pronosticados/realizados en gráficos interactivos, además de series temporales y tabla histórica.

## 7. Idioma y glosario

| No usar | Usar |
|---|---|
| Long only / long-only | sin posiciones cortas |
| CAGR | rendimiento anual compuesto |
| ratio | cociente (o "rendimiento / volatilidad negativa") |
| spread | diferencial de compra y venta |
| Rail | ferroviario (BNSF) |
| T-Bills | letras del Tesoro de EE.UU. |
| Sankey | diagrama de flujo (Sankey, solo en el nombre técnico) |
| cache | caché |
| top / ticker / cash | principales / símbolo / efectivo |
| Privados de BRK (residual) | **Residual BRK** |
| i.a. | interanual |

Se aceptan: ETF, beta, SPY, QQQ, BRK, YTD (con "?" que lo explique), nombres propios de empresas y nombres de campos internos requeridos por proveedores si no se muestran al usuario.

## 8. Decisiones cerradas (no reabrir sin pedido expreso)

- Efectivo de BRK = bruto de CNBC; el neto es informativo.
- Residual BRK = capitalización − acciones − efectivo bruto; nunca se lo llama valuación.
- BRK-A en la comparativa; 1 A = 1.500 B.
- Criterio de riesgo y optimización = volatilidad negativa (no la convencional); la volatilidad anual convencional no se muestra.
- Fricción inicial 0.1815% sobre compras + ventas; reinversión inicial de dividendos 65%, editable.
- No hay respaldo estático de datos; el caché validado es la última publicación de datos, no un dato de respaldo inventado.

## 9. Reglas de trabajo con IA

- Inspeccionar archivos reales del repositorio antes de actuar; no suponer que un adjunto o resumen representa la última versión.
- Un bloque por vez; no avanzar sin autorización. No reescribir lo que funciona ni reimprimir archivos sin cambios.
- Comentar finalidad, entradas, salidas y supuestos de cada función o grupo lógico (no instrucciones triviales). Fórmulas y supuestos documentados.
- No declarar pruebas no ejecutadas. Informar archivos modificados, pruebas efectivamente ejecutadas y pendientes.
- Mantener los cambios en rama y solicitar revisión antes de integrar en `main`.
- Si un cambio obliga a tocar otro bloque, explicarlo antes de ampliar el alcance.
- No alterar fuentes, pesos, costos, fechas o definiciones financieras sin documentar el motivo y el efecto.

## 10. Pruebas mínimas

`python -m unittest discover -s tests -v` · compilación del JavaScript completo · regeneración con `--build-from-cache` · réplica independiente del rendimiento anual, volatilidad negativa y puntaje de la Cartera (tolerancia 0.05 pp) · renderizado sin errores de consola en 1600×900, 1920×1080 y 390×844 · suma de la cartera = 100% · cierre del diagrama de resultados de BRK.

Las pruebas de extracción en vivo y navegador real son distintas de las pruebas desde caché y deben identificarse por separado.

## 12. Ganancias futuras del S&P 500 — FactSet

### Fuente, persistencia y actualización
- Proveedor: **FactSet Earnings Insight**, PDF semanal. El sondeo histórico empieza el 01/04/2011 para localizar la primera fecha que realmente responda; no se presume que exista un informe descargable exactamente desde la fecha de lanzamiento.
- URL principal: `https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_MMDDYY.pdf`. El parser reconoce también revisiones con sufijos A/B si aparecen en una URL histórica.
- No se usa Google Drive. La base (`data/sp500_forward_eps_full.csv`) y la caché (`data/sp500_dias_chequeados.csv`) se guardan en el repositorio. Las filas sin precio verificable no entran en los cálculos de EPS/precio.
- GitHub Actions ejecuta el proceso incremental a diario. Se guardan checkpoints; los estados transitorios quedan elegibles para la próxima corrida. Se reconsultan los últimos 21 días para capturar reimpresiones y correcciones. Un fallo externo de FactSet no debe impedir la publicación de la cartera global.
- Parser versionado. Al cambiar la versión, los fallos de parseo previos vuelven a ser elegibles. Una fecha con PDF válido o 404 no se repite indefinidamente, salvo la ventana reciente.

### Esquema de datos
`fecha, sp500_price, forward_pe, sp500_fwd_eps, target_price_12m, ret_12m_price_pct, g_cy0, g_cy1, price_source, target_source, target_return_gap_pp, deep_parse, url`.
- `sp500_fwd_eps = precio del S&P 500 / Forward P/E`; no se interpola ni se extrapola.
- `g_cy0` y `g_cy1` son los crecimientos CY del año calendario de publicación y del siguiente, extraídos del texto de FactSet. Un faltante es n/d, nunca cero.
- `target_return_gap_pp` audita el retorno implícito del objetivo contra el porcentaje declarado por FactSet.
- La deduplicación por fecha prioriza: consistencia objetivo/precio/retorno, completitud de campos, extracción profunda y revisión más reciente.
- Error antiguo conocido: si el precio quedó igual al objetivo y existe un retorno explícito, se reconstruye como `objetivo / (1 + retorno)`; si no hay porcentaje explícito, no se fuerza la reconstrucción.

### Auditoría de calidad
- Precio verificado: `(objetivo / precio - 1) × 100` coincide con el retorno declarado dentro de 0.35 puntos porcentuales.
- Un crash genuino verificado nunca se elimina por ser extremo.
- Un precio sin verificación se contrasta mediante el EPS forward implícito (`precio / P/E`) con la mediana de hasta tres observaciones verificadas anteriores y tres posteriores. Si el desvío logarítmico supera 12%, se excluye del análisis, pero se conserva el registro bruto y la marca de auditoría.
- Las observaciones con P/E inválido o precio no verificable no alimentan los indicadores que dependen de esas cifras. Los faltantes siguen siendo n/d.

### Indicadores de la solapa interactiva
- Forward P/E actual, percentil histórico del período elegido, mediana y bandas P10–P90.
- EPS forward actual, cambio interanual si existe un par temporal válido y crecimientos CY actual/siguiente.
- Objetivo FactSet a 12 meses y retorno implícito.
- Escenario EPS a 12 meses: usa el crecimiento CY siguiente de FactSet y asume el mismo crecimiento para CY+2 porque FactSet no publica esa tasa en el dato extraído. Si falta CY siguiente, utiliza el cambio interanual de EPS forward como respaldo claramente rotulado. No se presenta como pronóstico oficial.
- P/E implícito al objetivo = precio objetivo / EPS forward proyectado a 12 meses.
- Auditoría histórica del objetivo: empareja el informe inicial con el primer informe disponible dentro de ±10 días de la fecha de vencimiento a 12 meses. Bias = realizado − pronosticado; MAE en puntos porcentuales; también correlación y error de un pronóstico plano.
- R² precio/EPS: se calcula sobre variaciones logarítmicas interanuales encadenadas en tramos de 12 meses no solapados. No se presenta R² de niveles como evidencia de relación porque la tendencia común domina esa medida.
- Los controles de período recalculan estadísticas y distribuciones sobre la muestra elegida. No se incorporan semanas interpoladas a métricas.

### Presentación y límites
- La solapa es interactiva (Plotly): series temporales, bandas, histogramas, zoom, desplazamiento, selección de período y tabla histórica. No genera PNG ni figura estática.
- Fuente, fecha de informe y enlace PDF quedan visibles en la tabla.
- La fecha de cada punto es la del informe. La ausencia de publicaciones semanales no se rellena para los cálculos.
- Los CSV del repositorio son la fuente persistente; el HTML solo contiene una copia embebida para visualización.

## 11. Bitácora y pendientes

- **30/11/2026:** Bloque 1 validado en GitHub Actions (62 pruebas aprobadas; regeneración desde caché exitosa). La rama de integración incorpora el motor FactSet, la nueva solapa y su reconstrucción histórica; la validación del nuevo conjunto se registra solo después de que GitHub Actions la ejecute.
- **Bloque 1:** mínimos de muestra, regla histórica con desempate, control de reinversión editable, compresión dispersa de dividendos, período de una rueda, edad de datos por sesiones NYSE y limpieza de tabla Δ.
- **Pendiente de activación:** el caché vigente al iniciar la auditoría no contenía cierres y dividendos (`c`/`d`); la serie neta y el almacenamiento disperso entran en uso después de una nueva extracción exitosa. Hasta entonces sigue funcionando la serie histórica y su advertencia.
- **Pendientes de verificación:** ejecución completa de la reconstrucción FactSet, revisión visual real en 1600×900, 1920×1080 y 390×844, revisión de consola y validación fuera de muestra de la frecuencia de rebalanceo.
- Pendientes funcionales conocidos: ampliar catálogo "Otro" sin degradar el peso de la página; validar el selector de frecuencia fuera de muestra; revisar fuentes/extracción en vivo; completar pruebas de navegador y accesibilidad.
