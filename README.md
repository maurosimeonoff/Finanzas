# Finanzas

Panel interactivo para descomponer una cartera de **SPY + QQQ + Berkshire Hathaway** sin doble conteo y comparar rendimiento, riesgo y ponderaciones.

- **Aplicación:** https://maurosimeonoff.github.io/Finanzas/
- **Especificación madre:** [ESPECIFICACION.md](ESPECIFICACION.md)
- **Ejecución en Colab:** [Finanzas-GitHub.ipynb](Finanzas-GitHub.ipynb)

## Arquitectura

`actualizar.py` es la única fuente de código. GitHub Actions actualiza las fuentes al cierre y publica la interfaz; el flujo de publicación también permite reconstruir `docs/index.html` desde `data/ultima_publicacion.json`, sin volver a consultar proveedores.

## Desarrollo

```bash
python -m unittest discover -s tests -v
python actualizar.py --build-from-cache
```

La arquitectura, fuentes, fórmulas, supuestos financieros, controles y pruebas están documentados en **[ESPECIFICACION.md](ESPECIFICACION.md)**. No se incluyen respaldos estáticos de datos.
