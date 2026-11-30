# Finanzas

Tablero interactivo para analizar la cartera **SPY + QQQ + Berkshire Hathaway**, comparar activos y estudiar las ganancias futuras del S&P 500 con datos históricos de **FactSet Earnings Insight**.

**Aplicación:** https://maurosimeonoff.github.io/Finanzas/  
**Cuaderno Colab:** https://colab.research.google.com/github/maurosimeonoff/Finanzas/blob/main/Finanzas-GitHub.ipynb

## Secciones
- **Cartera:** descomposición económica de SPY, QQQ y BRK sin doble conteo.
- **Comparativa:** rendimiento, riesgo, dividendos, fricción y optimización histórica de rebalanceo.
- **Metodología:** fuentes, fechas, fórmulas y controles.
- **Privados / Resultados:** subsidiarias y resultados trimestrales de Berkshire.
- **Ganancias futuras:** Forward P/E, EPS forward, estimaciones CY, objetivos a 12 meses, auditoría de pronósticos y gráficos interactivos de FactSet.

## Actualización automática
GitHub Actions ejecuta el proceso de cartera y la actualización incremental de FactSet todos los días a las **18:00 de Buenos Aires**. FactSet se procesa de manera independiente: una falla de ese proveedor no bloquea la cartera base.

La base histórica y la caché de consultas se guardan en el repositorio, dentro de `data/`. No se usa Google Drive. La reconstrucción inicial comienza el 01/04/2011 para identificar la primera publicación que responda; el proceso conserva checkpoints y puede continuar en ejecuciones siguientes.

## Arquitectura
| Archivo | Función |
|---|---|
| `actualizar.py` | Programa madre del tablero y generación del HTML |
| `factset.py` | Descarga, parseo, auditoría y persistencia del histórico FactSet |
| `.github/workflows/actualizar.yml` | Actualización diaria de cartera y FactSet |
| `.github/workflows/reconstruir-factset.yml` | Reconstrucción inicial del histórico en la rama de integración |
| `.github/workflows/publicar.yml` | Pruebas y publicación del HTML desde el caché |
| `data/ultima_publicacion.json` | Últimos datos validados de la cartera |
| `data/sp500_forward_eps_full.csv` | Histórico de informes FactSet |
| `data/sp500_dias_chequeados.csv` | Fechas y estados ya consultados |
| `ESPECIFICACION.md` | Especificación madre y metodología detallada |
| `AUDITORIA_Y_PROPUESTA.md` | Auditoría cuantitativa, cambios y pendientes |

## Validación
Ejecutar pruebas con:

`python -m unittest discover -s tests -v`

La reconstrucción histórica y la revisión visual en navegador son validaciones separadas. No se considera una extracción terminada hasta comprobar el CSV, el caché, el HTML generado y el estado de GitHub Actions.
