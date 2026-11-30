import tempfile
import unittest
from pathlib import Path
from datetime import date
from unittest.mock import patch

import numpy as np
import pandas as pd

import factset


class ParserFactSetTests(unittest.TestCase):
    def test_extrae_pe_precio_objetivo_retorno_y_crecimiento(self):
        texto = (
            "EARNINGS INSIGHT November 20, 2026. "
            "The forward 12-month P/E ratio for the S&P 500 is 17.1. "
            "The bottom-up target price for the S&P 500 index is 9,099.54, "
            "which is 26.8% above the closing price of 7,175.83. "
            "For CY 2026, analysts are projecting earnings growth of 33.7%. "
            "For CY 2027, analysts are projecting earnings growth of 16.4%."
        )
        row, status = factset.parsear_texto(texto)
        self.assertEqual(status, "ok")
        self.assertEqual(row["fecha"], "2026-11-20")
        self.assertAlmostEqual(row["forward_pe"], 17.1)
        self.assertAlmostEqual(row["sp500_price"], 7175.83)
        self.assertAlmostEqual(row["target_price_12m"], 9099.54)
        self.assertAlmostEqual(row["ret_12m_price_pct"], 26.8)
        self.assertAlmostEqual(row["sp500_fwd_eps"], 7175.83 / 17.1, places=2)
        self.assertAlmostEqual(row["g_cy0"], 33.7)
        self.assertAlmostEqual(row["g_cy1"], 16.4)
        self.assertLessEqual(abs(row["target_return_gap_pp"]), 0.05)

    def test_reconstruye_cierre_si_el_parser_tomo_el_objetivo_como_precio(self):
        texto = (
            "November 20, 2026. "
            "The forward 12-month P/E ratio for the S&P 500 is 17.1. "
            "The bottom-up target price for the S&P 500 index is 9,099.54, "
            "which is 26.8% above the closing price of 9,099.54."
        )
        row, status = factset.parsear_texto(texto)
        self.assertEqual(status, "ok")
        self.assertEqual(row["price_source"], "precio_reconstruido_objetivo_retorno")
        self.assertAlmostEqual(row["sp500_price"], 9099.54 / 1.268, places=2)

    def test_rechaza_precio_no_verificable_y_pe_invalido(self):
        row, status = factset.parsear_texto(
            "November 20, 2026. The forward 12-month P/E ratio for the S&P 500 is 17.1."
        )
        self.assertIsNone(row)
        self.assertEqual(status, "sin_precio_verificable")

        row, status = factset.parsear_texto(
            "November 20, 2026. The forward 12-month P/E ratio for the S&P 500 is 0."
        )
        self.assertIsNone(row)
        self.assertEqual(status, "forward_pe_invalido")

    def test_html_servido_como_200_no_se_cachea_como_pdf_ausente(self):
        class Respuesta:
            status_code = 200
            content = b"<html>blocked</html>"

        class Sesion:
            def get(self, *args, **kwargs):
                return Respuesta()

        with (
            patch.object(factset, "_esperar_turno"),
            patch.object(factset, "_session", return_value=Sesion()),
        ):
            status, row = factset.descargar(date(2026, 11, 20))
        self.assertEqual(status, "ambiguous_200_sin_pdf")
        self.assertIsNone(row)

    def test_pdf_200_sin_campos_se_guarda_como_sin_match_cacheable(self):
        class Respuesta:
            status_code = 200
            content = b"%PDF-1.4 prueba"

        class Sesion:
            def get(self, *args, **kwargs):
                return Respuesta()

        with (
            patch.object(factset, "_esperar_turno"),
            patch.object(factset, "_session", return_value=Sesion()),
            patch.object(factset, "parsear_pdf", return_value=(None, "sin_forward_pe")),
        ):
            status, row = factset.descargar(date(2026, 11, 20))
        self.assertEqual(status, "sin_match")
        self.assertIsNone(row)
        self.assertGreater(factset._STATS.get("parser_sin_forward_pe", 0), 0)

    def test_utiliza_fecha_de_url_si_la_fecha_del_pdf_no_coincide(self):
        row, status = factset.parsear_texto(
            "January 1, 2020. The forward 12-month P/E ratio for the S&P 500 is 17.1. "
            "The bottom-up target price for the S&P 500 index is 120, "
            "which is 10% above the closing price of 109.",
            fecha_url_pdf=pd.Timestamp("2026-11-20").date(),
        )
        self.assertEqual(status, "ok")
        self.assertEqual(row["fecha"], "2026-11-20")


class IntegridadHistoricaTests(unittest.TestCase):
    def _row(self, fecha, precio, pe=20, target=None, retorno=None, url=""):
        gap = (
            (target / precio - 1) * 100 - retorno
            if target is not None and retorno is not None else np.nan
        )
        return {
            "fecha": fecha, "sp500_price": precio, "forward_pe": pe,
            "sp500_fwd_eps": precio / pe if precio else np.nan,
            "target_price_12m": target if target is not None else np.nan,
            "ret_12m_price_pct": retorno if retorno is not None else np.nan,
            "g_cy0": np.nan, "g_cy1": np.nan,
            "price_source": "cierre_directo", "target_source": "frase_objetivo",
            "target_return_gap_pp": gap, "deep_parse": False, "url": url,
        }

    def test_prioriza_consistencia_interna_sobre_completitud_y_revision(self):
        a = self._row("2024-01-05", 4700, target=5170, retorno=10, url="EarningsInsight_010524A.pdf")
        b = self._row("2024-01-05", 4650, target=5170, retorno=10, url="EarningsInsight_010524B.pdf")
        resultado = factset.normalizar_base(pd.DataFrame([b, a]))
        self.assertEqual(len(resultado), 1)
        self.assertAlmostEqual(float(resultado.iloc[0]["sp500_price"]), 4700)

    def test_repara_precio_igual_al_objetivo(self):
        fila = self._row("2024-01-05", 5000, target=5000, retorno=10)
        resultado = factset.reparar_precios(pd.DataFrame([fila]))
        self.assertAlmostEqual(float(resultado.iloc[0]["sp500_price"]), 5000 / 1.1)
        self.assertAlmostEqual(float(resultado.iloc[0]["sp500_fwd_eps"]), (5000 / 1.1) / 20)

    def test_carga_payload_excluye_precio_atipico_no_verificado(self):
        filas = [
            self._row("2023-01-06", 4000, target=4400, retorno=10, url="https://advantage.factset.com/a.pdf"),
            self._row("2023-01-13", 1000, target=None, retorno=None, url="https://advantage.factset.com/b.pdf"),
            self._row("2023-01-20", 4100, target=4510, retorno=10, url="https://advantage.factset.com/c.pdf"),
        ]
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "base.csv"
            pd.DataFrame(filas).to_csv(ruta, index=False)
            payload = factset.cargar_payload(ruta)
        self.assertEqual(payload["count"], 3)
        anomalía = next(x for x in payload["rows"] if x["d"] == "2023-01-13")
        self.assertIsNone(anomalía["p"])
        self.assertEqual(anomalía["flag"], "precio_no_verificado")

    def test_parsea_fecha_url_y_sufijo(self):
        fecha, sufijo = factset.fecha_url(
            "https://advantage.factset.com/EarningsInsight_112026B.pdf"
        )
        self.assertEqual(fecha, pd.Timestamp("2026-11-20").date())
        self.assertEqual(sufijo, "B")


if __name__ == "__main__":
    unittest.main()
