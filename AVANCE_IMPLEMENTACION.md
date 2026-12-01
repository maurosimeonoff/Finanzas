# Bitácora de implementación — Finanzas

**Corte:** 30/11/2026  
**Rama de trabajo:** `codex/bloque-1-integridad-20261130`  
**Rama base:** `main`  
**Estado:** implementación parcial. PR #14 en borrador; `main` permanece intacta hasta completar la validación visual.

## Objetivo de esta rama

Implementar el Bloque 1 de la auditoría y los ajustes adicionales pedidos durante la ejecución. Mantener `actualizar.py` como única fuente de código; la página publicada y el caché se regeneran desde el flujo existente.

## Cambios incorporados

### Integridad de la Comparativa
- El rendimiento anual compuesto se informa solo con un período de al menos 365,25 días.
- Volatilidad negativa anualizada, correlación y beta requieren 20 o más rendimientos diarios. Las muestras inferiores se muestran como no disponibles.
- Se retiró el botón de período `1d`, que no aplicaba un rango válido.
- La antigüedad de datos se calcula en ruedas hábiles de EE.UU., descontando feriados de cierre de NYSE. No se modelan cierres anticipados.
- La tabla Estadísticos quedó reducida a seis filas: Retorno total, Rendimiento anual, Volatilidad negativa anual, Máxima caída del rango, Distancia hasta máximo y Rendimiento / volatilidad negativa.
- Se retiraron correlación, beta y negociación promedio de la tabla.
- La fila Rendimiento / volatilidad negativa está destacada.
- Distancia hasta máximo ahora expresa el retorno positivo necesario para recuperar el máximo del período: máximo / último valor − 1. Máxima caída conserva su definición de caída porcentual desde el pico.
- Se retiraron Asignación y Negociado de la columna Δ. La columna se identifica como Δ = A − B; correlación/beta ya no aparecen en esta tabla.

### Frecuencia óptima de rebalanceo
- Se retiró el selector manual de periodicidad.
- La Comparativa indica la frecuencia óptima calculada para la cartera SPY/QQQ/BRK, sus pesos y el rango que se está analizando.
- Se evalúan 15 alternativas: sin rebalanceo, siete frecuencias periódicas, diario, semanal y seis umbrales de desvío.
- Se utiliza una tolerancia absoluta de 0,02 puntos de puntaje; dentro de ese margen se prioriza la alternativa con menos rebalanceos.
- Para períodos menores a un año o con menos de 20 ruedas, no se anuncia un óptimo. Se usa trimestral solo como trayectoria provisional de la cartera y se muestra que no hay muestra suficiente.
- El test de la Comparativa usa el mismo criterio temporal para los eventos de rebalanceo del puntaje y de la serie de cartera.

### Supuesto de costo operativo
- Se quitó de la interfaz el selector de fricción y toda referencia visible al porcentaje y al costo monetario.
- El supuesto se mantiene en el código de cálculo para que los costos sigan afectando la comparación entre reglas.
- **Limitación importante:** la web actual es estática y ejecuta JavaScript en el navegador. Todo valor que intervenga en ese cálculo del lado del cliente puede inspeccionarse en el código descargado; quitarlo de la interfaz no lo vuelve secreto. Para confidencialidad real habría que trasladar el cálculo a un servicio del lado servidor, lo que requiere una arquitectura distinta y resolver cómo responder a rangos y pesos variables.

### Dividendos y tamaño del caché
- El caché guarda dividendos como pares dispersos `[índice relativo, importe]`, en vez de una serie diaria llena de ceros.
- El cierre se conserva con cuatro decimales.
- Se quitó el campo redundante de Adj Close cuando el cálculo neto por Close y Dividendos está disponible; el código de lectura conserva compatibilidad con cachés antiguos.
- La tasa de reinversión permanece editable y persistente en la Comparativa.

### Documentación
- Se quitó del `README.md` el enlace público directo a Google Colab solicitado. El cuaderno permanece en el repositorio.
- Este archivo registra el estado para poder retomar la tarea en otra sesión.

## Archivos modificados en la rama

- `actualizar.py`: reglas de cálculo, interfaz, caché compacto, antigüedad bursátil y metodología.
- `tests/test_actualizar.py`: pruebas adaptadas y nuevas para caché disperso, períodos breves, recuperación hasta máximo, frecuencia automática y costo interno.
- `README.md`: eliminado el enlace directo al cuaderno de Colab.
- `AVANCE_IMPLEMENTACION.md`: esta bitácora.

## Validaciones

- **GitHub Actions, corrida 110:** 59 pruebas aprobadas; incluye la compilación del JavaScript embebido.
- **GitHub Actions, corrida 110:** regeneración de `docs/index.html` desde el caché validado aprobada.
- **No se ejecutaron** scraping en vivo ni actualización diaria real.
- **GitHub Actions, corrida 114:** falló antes de generar la interfaz porque un test esperaba el texto anterior de la metodología; esa expectativa se corrigió.
- **GitHub Actions, corrida 117:** falló una sola aserción que confundía la limpieza de propiedades antiguas de `localStorage` con una exposición pública; el test se separó para validar ambos comportamientos correctamente.
- **GitHub Actions, corrida 118:** 59 pruebas aprobadas; regeneración desde caché aprobada; recorrido Chromium en 1600×900 y 390×844 aprobado y sin errores de consola.
- **Revisión manual de capturas de la corrida 118:** escritorio correcto; móvil todavía muestra los problemas anteriores de navegación lateral y superposición de columnas en Estadísticos. Esos defectos motivaron el ajuste CSS incorporado después.
- **GitHub Actions, corrida 121:** 59 pruebas aprobadas; regeneración desde el último caché validado aprobada; captura y recorrido Chromium en 1600×900 y 390×844 aprobados, sin errores de consola.
- **Revisión de capturas de la corrida 121:** escritorio legible, seis estadísticos y cociente destacado; móvil con navegación inferior y tabla desplazable.
- **Réplica independiente de frecuencia sobre el caché:** pendiente. El archivo de datos excede el límite de lectura del conector en esta sesión; no se declara validada.

El Bloque 1 tiene pruebas y verificación visual aprobadas sobre el código de la corrida 121, pero queda pendiente la réplica independiente de frecuencia antes de integrarlo. El PR #14 continúa en borrador y `main` no se modificó.

La corrida 130 aprobó las 60 pruebas, regeneración desde caché y capturas de escritorio/móvil; se revisó el nuevo eje de escala logarítmica. La etapa del panel de caídas se incorpora ahora y queda sujeta a una nueva validación.

## Segundo avance — escala del gráfico
- Se reemplazó el selector único de escala por botones `%` y `Log`.
- El gráfico selecciona automáticamente `Log` cuando el período supera cinco años; al acortar el rango vuelve a `%`, salvo que el usuario haya elegido manualmente una escala.
- En escala logarítmica, el eje y sus marcas muestran la variación acumulada porcentual y el cursor conserva el mismo formato. El título queda unificado como «Variación acumulada (%)».
- La escala elegida manualmente se guarda con «Establecer».
- **GitHub Actions, corrida 129:** 60 pruebas aprobadas; generación desde caché aprobada; capturas y verificación Chromium en escritorio y móvil aprobadas, sin errores de consola.
- **Revisión de capturas:** en 1600×900, «Todo» ya utiliza Log y la historia 1999–2015 se distingue; en 390×844, los botones de escala entran en el panel sin desbordar.
- Se ajustó una marca del eje que podía mostrarse como «−0.0%» por redondeo; se añadió prueba específica. La siguiente corrida debe validar esta corrección visual.

No se verificaron en esta rama la extracción en vivo de proveedores, los flujos diarios de Actions, Safari/Firefox ni las solapas Privados y Resultados BRK.

## Tercera etapa — panel de caídas desde máximos

- La Comparativa ahora muestra dos gráficos apilados: retorno acumulado y caída desde máximos.
- La caída se mide contra el máximo alcanzado por cada activo **desde el inicio del rango seleccionado**, no contra máximos anteriores al período.
- Al registrar un nuevo máximo, la serie de caída vuelve a 0%. Cartera, SPY, QQQ, BRK y el activo adicional comparten colores y fechas.
- Ambos gráficos comparten el rango temporal: el zoom o desplazamiento horizontal en cualquiera actualiza el otro, los estadísticos y la frecuencia óptima.
- Se evita el relleno opaco entre series para que las caídas superpuestas sigan siendo distinguibles.
- Se amplió la separación vertical y el margen del eje superior para evitar que sus etiquetas se acerquen al título del panel inferior en móvil.
- En móvil los gráficos quedan apilados; el smoke test desplaza hasta el panel inferior, captura esa vista y comprueba que las etiquetas del gráfico superior no invadan su título. Esta etapa requiere pruebas unitarias y smoke visual antes de publicarse.

## Continuación recomendada

1. Leer esta bitácora y comparar `codex/bloque-1-integridad-20261130` con `main`.
2. Completar las pruebas antes de abrir o actualizar el Pull Request.
3. No reemplazar el historial diario de `data/ultima_publicacion.json`; la publicación de interfaz debe usar `--build-from-cache`.
4. No fusionar cambios hasta tener pruebas y regeneración en verde.
5. Después del Bloque 1, seguir con los bloques 2 a 5 del entregable de auditoría.

## Decisiones vigentes del usuario

- No mostrar controles ni cifras de fricción/costo operativo en la herramienta pública.
- El período de rebalanceo no es seleccionable: se informa automáticamente el mejor período para rango y pesos activos.
- La tabla Estadísticos debe ser compacta; mantener la fila Rendimiento / volatilidad negativa como indicador central y eliminar correlación, beta y negociación promedio.
- Eliminar la referencia directa al enlace de Google Colab del README.


**Tercera etapa subida al PR:** panel de caídas desde máximos, cálculo limitado al rango elegido, gráficos con fechas y zoom sincronizados, pruebas unitarias y verificación visual ampliada. Pendiente de nueva corrida de GitHub Actions sobre el commit de esta etapa.
