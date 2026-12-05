import json
import os
import re
import math
import asyncio
import shutil
import sys
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import actualizar as app


class SectoresGICSTests(unittest.TestCase):
    def test_normaliza_los_11_sectores_gics_y_unifica_sus_aliases(self):
        casos = [
            ("Energy", "Energía"),
            ("Materials", "Materiales"),
            ("Industrials", "Industrial"),
            ("Consumer Discretionary", "Discrecional"),
            ("Consumer Staples", "Básico"),
            ("Health Care", "Salud"),
            ("Financials", "Finanzas"),
            ("Information Technology", "Tecnología"),
            ("Communication Services", "Comunicación"),
            ("Utilities", "Utilidades"),
            ("Real Estate", "Inmobiliario"),
            ("Consumo discrecional", "Discrecional"),
            ("Discrecional", "Discrecional"),
            ("Consumo básico", "Básico"),
            ("Básico", "Básico"),
            ("Servicios públicos", "Utilidades"),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(app.normalizar_sector_gics(entrada), esperado)
        self.assertEqual(len({app.normalizar_sector_gics(nombre) for nombre, _ in casos[:11]}), 11)



class CierreMercadoTests(unittest.TestCase):
    def test_ult_cierre_no_usa_una_rueda_de_eeuu_antes_del_cierre(self):
        original = app.AHORA
        zona = app.ZoneInfo("America/Argentina/Buenos_Aires")
        try:
            app.AHORA = app.datetime(2026, 12, 4, 0, 30, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-03")

            app.AHORA = app.datetime(2026, 12, 2, 10, 11, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-01")

            app.AHORA = app.datetime(2026, 12, 2, 18, 0, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-01")

            app.AHORA = app.datetime(2026, 12, 2, 18, 30, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-02")

            app.AHORA = app.datetime(2026, 12, 5, 10, 0, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-04")

            app.AHORA = app.datetime(2026, 12, 7, 10, 0, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2026-12-04")

            # El último cierre sigue el calendario local de NY y respeta feriados/cierres anticipados.
            app.AHORA = app.datetime(2026, 4, 3, 18, 30, tzinfo=zona)  # Good Friday
            self.assertEqual(app.ult_cierre(), "2026-04-02")

            app.AHORA = app.datetime(2026, 11, 27, 18, 30, tzinfo=zona)  # cierre 13:00 ET
            self.assertEqual(app.ult_cierre(), "2026-11-27")

            app.AHORA = app.datetime(2026, 11, 27, 15, 0, tzinfo=zona)  # aún antes del cierre anticipado
            self.assertEqual(app.ult_cierre(), "2026-11-25")

            app.AHORA = app.datetime(2027, 12, 31, 18, 30, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2027-12-31")

            app.AHORA = app.datetime(2028, 1, 3, 18, 30, tzinfo=zona)
            self.assertEqual(app.ult_cierre(), "2028-01-03")
        finally:
            app.AHORA = original


class PreciosTests(unittest.TestCase):
    def test_volumen_brk_suma_el_valor_negociado_de_las_clases_a_y_b(self):
        fechas = pd.date_range("2026-01-01", periods=60)
        activos = {
            "SPY": (500, 1_000_000),
            "QQQ": (500, 1_000_000),
            "BRK-A": (750_000, 10),
            "BRK-B": (500, 15_000),
        }
        df = pd.concat(
            {
                ticker: pd.DataFrame(
                    {
                        "Adj Close": np.full(60, precio),
                        "Close": np.full(60, precio),
                        "Volume": np.full(60, volumen),
                    },
                    index=fechas,
                )
                for ticker, (precio, volumen) in activos.items()
            },
            axis=1,
        )

        class FakeYFinance:
            def download(self, *args, **kwargs):
                return df

        with patch.object(app, "_yf", return_value=FakeYFinance()):
            precios = app.bajar_precios(app.BASE, app.NOMBRES_ETF, [])

        self.assertEqual(precios["m"]["BRK-A"]["v"], 15)
        self.assertNotEqual(precios["m"]["BRK-A"]["v"], 10 + 15_000)
        self.assertNotIn("BRK-B", precios["a"])

    def test_bajar_precios_conserva_cierre_y_dividendos_por_rueda(self):
        fechas = pd.date_range("2026-01-01", periods=60)
        activos = {}
        for ticker, precio in (("SPY", 100), ("QQQ", 200), ("BRK-A", 300)):
            dividendos = np.zeros(60)
            ganancias = np.zeros(60)
            if ticker == "SPY":
                dividendos[40] = 1.25
            if ticker == "QQQ":
                ganancias[30] = 0.50
            activos[ticker] = pd.DataFrame(
                {
                    "Adj Close": np.full(60, precio),
                    "Close": np.full(60, precio),
                    "Dividends": dividendos,
                    "Capital Gains": ganancias,
                    "Volume": np.full(60, 1000),
                },
                index=fechas,
            )
        df = pd.concat(activos, axis=1)

        class FakeYFinance:
            def download(self, *args, **kwargs):
                self.kwargs = kwargs
                return df

        fake = FakeYFinance()
        with patch.object(app, "_yf", return_value=fake):
            precios = app.bajar_precios(["SPY", "QQQ", "BRK-A"], app.NOMBRES_ETF, [])

        self.assertTrue(fake.kwargs["actions"])
        self.assertEqual(len(precios["a"]["SPY"]["c"]), 60)
        self.assertEqual(len(precios["a"]["SPY"]["d"]), 60)
        self.assertAlmostEqual(precios["a"]["SPY"]["c"][40], 100)
        self.assertAlmostEqual(precios["a"]["SPY"]["d"][40], 1.25)
        self.assertAlmostEqual(precios["a"]["SPY"]["v"][40] / precios["a"]["SPY"]["v"][39], 1.008125)
        self.assertAlmostEqual(precios["a"]["QQQ"]["v"][30] / precios["a"]["QQQ"]["v"][29], 1.001625)
        self.assertAlmostEqual(precios["a"]["BRK-A"]["v"][40] / precios["a"]["BRK-A"]["v"][39], 1.0)
        self.assertAlmostEqual(precios["retencion_dividendos"], 0.35)


    def test_indice_total_reinvierte_solo_el_65_por_ciento_de_distribuciones(self):
        cierre = pd.Series([100.0, 99.0], index=pd.RangeIndex(2))
        dividendos = pd.Series([0.0, 2.0], index=cierre.index)
        bruto = app.indice_retorno_total_neto(cierre, dividendos, fraccion_neta=1.0)
        neto = app.indice_retorno_total_neto(cierre, dividendos)
        self.assertAlmostEqual(bruto.iloc[-1] / bruto.iloc[0], 1.01)
        self.assertAlmostEqual(neto.iloc[-1] / neto.iloc[0], 1.003)
        sin_dividendos = app.indice_retorno_total_neto(
            pd.Series([300.0, 303.0]), pd.Series([0.0, 0.0])
        )
        self.assertAlmostEqual(sin_dividendos.iloc[-1] / sin_dividendos.iloc[0], 1.01)


    def test_migra_cache_bruto_a_neto_y_es_idempotente(self):
        px = {"a": {"SPY": {"v": [100.0, 101.0], "c": [100.0, 99.0], "d": [0.0, 2.0]}}}
        self.assertTrue(app.migrar_px_a_retorno_neto(px))
        self.assertAlmostEqual(px["a"]["SPY"]["v"][1] / px["a"]["SPY"]["v"][0], 1.003)
        self.assertAlmostEqual(px["retencion_dividendos"], 0.35)
        copia = list(px["a"]["SPY"]["v"])
        self.assertFalse(app.migrar_px_a_retorno_neto(px))
        self.assertEqual(px["a"]["SPY"]["v"], copia)


    def test_dividendos_netos_reducen_spy_qqq_y_no_alteran_brk_en_historicos(self):
        px = app.leer_cache()["PX"]
        for ticker in ("SPY", "QQQ", "BRK-A"):
            activo = px["a"][ticker]
            cierre = pd.Series(activo["c"])
            dividendos = pd.Series(activo["d"])
            ganancias = pd.Series(activo.get("cg", [0.0] * len(cierre)))
            bruto = app.indice_retorno_total_neto(cierre, dividendos, ganancias, fraccion_neta=1.0)
            neto = app.indice_retorno_total_neto(cierre, dividendos, ganancias)
            bruto_total = bruto.iloc[-1] / bruto.iloc[0]
            neto_total = neto.iloc[-1] / neto.iloc[0]
            if ticker == "BRK-A":
                self.assertAlmostEqual(neto_total, bruto_total, places=8)
            else:
                self.assertLess(neto_total, bruto_total)


class ProcesamientoSpyTests(unittest.TestCase):
    def workbook(self, rows):
        return pd.DataFrame(
            [
                ["As of 18-Nov-2026", "", ""],
                ["Ticker", "Name", "Weight"],
                *rows,
            ]
        )

    def parse(self, rows):
        with patch.object(app.pd, "read_excel", return_value=self.workbook(rows)):
            return app.proc_spy(b"fixture")

    def test_conserva_posiciones_especiales_y_efectivo(self):
        out = self.parse(
            [
                ["AAPL", "Apple Inc.", 98.8],
                ["12345", "Acquisition right", 0.2],
                ["", "Unidentified instrument", 0.3],
                ["USD", "US Dollar", 0.7],
            ]
        )

        self.assertAlmostEqual(out["w"]["AAPL"], 98.8)
        self.assertAlmostEqual(out["ef"], 0.7)
        self.assertAlmostEqual(out["raro"], 0.5)
        self.assertAlmostEqual(sum(out["w"]) + out["ef"], 100)
        self.assertEqual(len([k for k in out["w"].index if k.startswith("__SPY_ESPECIAL_")]), 2)

    def test_conserva_contra_posicion_con_ticker_alfanumerico_como_especial(self):
        out = self.parse(
            [
                ["AAPL", "Apple Inc.", 99.999997],
                ["2602335D", "CONTRA HOLOGIC INCORPO", 0.000003],
            ]
        )

        self.assertAlmostEqual(out["raro"], 0.000003)
        self.assertTrue(any("2602335D" in k for k in out["w"].index if k.startswith("__SPY_ESPECIAL_")))

    def test_rechaza_fuente_incompleta_y_pesos_negativos(self):
        with self.assertRaisesRegex(RuntimeError, "fecha"):
            raw = self.workbook([["AAPL", "Apple Inc.", 100]])
            raw.iloc[0, 0] = ""
            with patch.object(app.pd, "read_excel", return_value=raw):
                app.proc_spy(b"fixture")

        with self.assertRaisesRegex(RuntimeError, "negativos"):
            self.parse([["AAPL", "Apple Inc.", 101], ["MSFT", "Microsoft", -1]])

    def test_corta_pies_de_pagina_tras_fila_vacia_pero_no_omite_posiciones_sin_peso(self):
        out = self.parse(
            [
                ["AAPL", "Apple Inc.", 100],
                ["", "", ""],
                ["", "State Street legal disclaimer", ""],
            ]
        )
        self.assertEqual(out["lineas"], 1)

        with self.assertRaisesRegex(RuntimeError, "no están identificadas"):
            self.parse([["AAPL", "Apple Inc.", 99], ["", "Unknown instrument", None]])

    def test_rechaza_duplicado_crudo_y_especial_material(self):
        with self.assertRaisesRegex(RuntimeError, "repetidos"):
            self.parse([["AAPL", "Apple Inc.", 50], ["AAPL", "Apple Inc.", 50]])
        with self.assertRaisesRegex(RuntimeError, "especiales"):
            self.parse([["AAPL", "Apple Inc.", 98], ["12345", "Acquisition right", 2]])

    def test_consolida_clases_conocidas_sin_perder_tickers_extranjeros(self):
        out = self.parse(
            [
                ["GOOG", "Alphabet Class C", 30],
                ["GOOGL", "Alphabet Class A", 30],
                ["BABA.SW", "Alibaba", 20],
                ["7203.T", "Toyota", 20],
            ]
        )
        self.assertEqual(out["w"]["GOOG"], 60)
        self.assertIn("BABA.SW", out["w"].index)
        self.assertIn("7203.T", out["w"].index)

    def test_deriva_y_separa_dividendos_pendientes_sin_porcentaje(self):
        raw = pd.DataFrame(
            [
                ["As of 18-Nov-2026", "", "", ""],
                ["Ticker", "Name", "Weight", "Market Value"],
                ["AAPL", "Apple Inc.", 99, 100],
                ["", "USD Pending Dividends", None, 1],
            ]
        )
        with patch.object(app.pd, "read_excel", return_value=raw):
            out = app.proc_spy(b"fixture")

        self.assertAlmostEqual(out["w"]["AAPL"], 99)
        self.assertAlmostEqual(out["w"]["__SPY_DIVIDENDOS_PENDIENTES"], 1)
        self.assertEqual(out["ef"], 0)
        self.assertAlmostEqual(out["bruto"], 100)
        self.assertAlmostEqual(out["peso_sin_tna_derivado"], 1)

    def test_no_reescala_pesos_validos_para_ocultar_un_dividendo_pendiente_material(self):
        raw = pd.DataFrame(
            [
                ["As of 18-Nov-2026", "", "", ""],
                ["Ticker", "Name", "Weight", "Market Value"],
                ["AAPL", "Apple Inc.", 100, 100],
                ["", "USD Pending Dividends", None, 2],
            ]
        )
        with patch.object(app.pd, "read_excel", return_value=raw):
            with self.assertRaisesRegex(RuntimeError, "ya cierran en 100"):
                app.proc_spy(b"fixture")


class ProcesamientoQqqTests(unittest.TestCase):
    FECHA = "2026-11-18"

    def procesar(self, rows):
        return app.proc_qqq(
            pd.DataFrame(rows, columns=["Ticker", "Empresa", "Tipo", "Weight"]),
            self.FECHA,
        )

    def test_separa_efectivo_de_futuros_garantias_colaterales_y_sin_ticker(self):
        out = self.procesar(
            [
                ["AAPL", "Apple Inc.", "Equity", 92.5],
                ["", "Index future", "Index Future", 1],
                ["", "Guarantee", "Guarantee", 1],
                ["", "Currency collateral", "Currency Collateral", 1],
                ["", "Synthetic cash", "Synthetic Cash", 1],
                ["", "Foreign currency", "Currency", 1],
                ["USD", "CASH &amp; EQUIVALENTS", "Currency", 1],
                ["USDPDV", "USD Pending Dividends", "Currency", 0.5],
                ["JPY", "Dollar future", "Currency", 0.5],
                ["", "Unidentified", "Other", 0.5],
            ]
        )

        self.assertEqual(out["ef"], 1)
        self.assertEqual(out["w"]["__QQQ_FUTUROS"], 1)
        self.assertEqual(out["w"]["__QQQ_GARANTIAS"], 1)
        self.assertEqual(out["w"]["__QQQ_COLATERALES"], 1)
        self.assertEqual(out["w"]["__QQQ_EFECTIVO_SINTETICO"], 1)
        self.assertEqual(out["w"]["__QQQ_DIVISA"], 1.5)
        self.assertEqual(out["w"]["__QQQ_DIVIDENDOS_PENDIENTES"], 0.5)
        sin_clasificar = [k for k in out["w"].index if k.startswith("__QQQ_SIN_CLASIFICAR_")]
        self.assertEqual(sum(out["w"][k] for k in sin_clasificar), 0.5)
        self.assertAlmostEqual(out["bruto"], 100)

    def test_rechaza_fecha_faltante_pesos_negativos_duplicados_y_suma_discrepante(self):
        good = pd.DataFrame(
            [[f"T{i:02}", f"Company {i}", "Equity", 2] for i in range(50)],
            columns=["Ticker", "Empresa", "Tipo", "Weight"],
        )
        with self.assertRaisesRegex(RuntimeError, "fecha"):
            app.proc_qqq(good, None)
        with self.assertRaisesRegex(RuntimeError, "negativos"):
            self.procesar([["AAPL", "Apple", "Equity", -1]])
        with self.assertRaisesRegex(RuntimeError, "repetidos"):
            self.procesar([["AAPL", "Apple", "Equity", 50], ["AAPL", "Apple", "Equity", 50]])
        with self.assertRaisesRegex(RuntimeError, "tolerancia"):
            app._validar_tabla_qqq(good.assign(Weight=1.5), "fixture")
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app._validar_tabla_qqq(good.iloc[:49], "fixture")
        with self.assertRaisesRegex(RuntimeError, "sin clasificar"):
            self.procesar([["", "Unknown instrument", "Other", 2], ["AAPL", "Apple", "Equity", 98]])
        with self.assertRaisesRegex(RuntimeError, "sin clasificar"):
            self.procesar([["UNKN", "Unverified instrument", "", 2], ["AAPL", "Apple", "Equity", 98]])

    def test_derivados_solo_netea_contra_futuro_oficial_del_mismo_vencimiento(self):
        filas = [
            ["AAPL", "Apple Inc.", "Common Stock", 99.6],
            ["NQZ6", "CME E-Mini NASDAQ 100 Index Future", "Index Future", 0.2],
            ["", "CONTRA FUTURE FUTURE DEC 18 26", "Synthetic Cash", -0.2],
            ["USD", "CASH &amp; EQUIVALENTS", "Currency", 0.4],
        ]
        df = pd.DataFrame(filas, columns=["Ticker", "Empresa", "Tipo", "Weight"])
        df["Vencimiento"] = [None, "2026-12-18", "2026-12-18", None]
        out = app.proc_qqq(df, self.FECHA)

        self.assertAlmostEqual(out["w"]["__QQQ_FUTUROS"], 0)
        self.assertAlmostEqual(out["ef"], 0.4)
        self.assertAlmostEqual(out["bruto"], 100)

        df.loc[2, "Weight"] = -0.1
        with self.assertRaisesRegex(RuntimeError, "no coincide"):
            app.proc_qqq(df, self.FECHA)

    def test_api_oficial_reconcilia_recuento_y_dividendos_sin_peso(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "percentageOfTotalNetAssets": 1.960784,
                "securityTypeName": "American Depository Receipt - NY" if i == 0 else "Common Stock",
                "marketValueBase": 1.960784,
                "contractExpiryDate": None,
            }
            for i in range(50)
        ]
        holdings.append(
            {
                "ticker": "USDPDV",
                "issuerName": "USD Pending Dividends",
                "percentageOfTotalNetAssets": None,
                "securityTypeName": "Currency",
                "marketValueBase": 2,
                "contractExpiryDate": None,
            }
        )
        data = {
            "effectiveDate": self.FECHA,
            "totalNumberOfHoldings": len(holdings),
            "holdings": holdings,
        }
        tabla, fecha = app._tabla_qqq_oficial(data)
        procesado = app.proc_qqq(tabla, fecha)

        self.assertEqual(fecha, self.FECHA)
        self.assertEqual(len(tabla), 51)
        self.assertAlmostEqual(tabla["Weight"].sum(), 100)
        residual = 100 - 50 * 1.960784
        self.assertAlmostEqual(tabla.attrs["peso_sin_tna_derivado"], residual)
        self.assertAlmostEqual(procesado["w"]["__QQQ_DIVIDENDOS_PENDIENTES"], residual)
        self.assertAlmostEqual(procesado["ef"], 0)
        self.assertEqual(procesado["desconocido"], 0)
        self.assertAlmostEqual(procesado["bruto"], 100)

        data["totalNumberOfHoldings"] += 1
        with self.assertRaisesRegex(RuntimeError, "recuento incompleto"):
            app._tabla_qqq_oficial(data)

    def test_api_usa_el_endpoint_oficial_de_holdings_y_no_otra_tabla(self):
        url = (
            "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/"
            "46090E103/holdings/fund?idType=cusip&productType=ETF"
        )
        self.assertTrue(app._es_api_qqq(url))
        self.assertFalse(app._es_api_qqq(url.replace("holdings/fund", "weightedHoldings/fund")))
        self.assertFalse(app._es_api_qqq(url.replace("46090E103", "QQQ")))

    def test_api_descarga_la_tabla_completa_sin_parametro_de_paginacion(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "percentageOfTotalNetAssets": 2,
                "securityTypeName": "Common Stock",
            }
            for i in range(50)
        ]
        data = {
            "effectiveDate": self.FECHA,
            "totalNumberOfHoldings": len(holdings),
            "holdings": holdings,
        }
        url = (
            "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/"
            "46090E103/holdings/fund?idType=cusip&productType=ETF"
        )
        response = type(
            "Response",
            (),
            {"status_code": 200, "url": url, "json": lambda self: data},
        )()
        with patch.object(app.requests, "get", return_value=response) as get:
            tabla, fecha = app.qqq_api()

        self.assertEqual(len(tabla), 50)
        self.assertEqual(fecha, self.FECHA)
        self.assertNotIn("loadType", get.call_args.args[0])
        headers = get.call_args.kwargs["headers"]
        self.assertEqual(headers["User-Agent"], app.UA_INVESCO)
        self.assertNotIn("Mozilla", headers["User-Agent"])
        self.assertIn("finanzas", headers["User-Agent"].lower())
        with self.assertRaisesRegex(RuntimeError, "recuento incompleto"):
            app._tabla_qqq_oficial(
                {"effectiveDate": self.FECHA, "totalNumberOfHoldings": 106, "holdings": holdings[:10]}
            )

    def test_qqq_prioriza_api_oficial_directa_sobre_navegador(self):
        async def run():
            return await app.qqq_total(object(), asyncio.get_running_loop())

        with patch.object(app, "qqq_api", return_value=("tabla", self.FECHA)) as api, patch.object(
            app, "qqq_web", side_effect=AssertionError("No debe abrir navegador si la API responde")
        ) as web:
            tabla, fecha = asyncio.run(run())

        self.assertEqual(tabla, "tabla")
        self.assertEqual(fecha, self.FECHA)
        api.assert_called_once()
        web.assert_not_called()

    def test_api_deriva_dividendos_pendientes_si_los_pesos_conocidos_ya_suman_100(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "percentageOfTotalNetAssets": 2,
                "securityTypeName": "Common Stock",
                "marketValueBase": 100,
            }
            for i in range(50)
        ]
        holdings.append(
            {
                "ticker": "USDPDV",
                "issuerName": "USD Pending Dividends",
                "percentageOfTotalNetAssets": None,
                "securityTypeName": "Currency",
                "marketValueBase": 5.26,
            }
        )
        tabla, fecha = app._tabla_qqq_oficial(
            {
                "effectiveDate": self.FECHA,
                "totalNumberOfHoldings": len(holdings),
                "holdings": holdings,
            }
        )
        peso_dividendos = 100 * 5.26 / (50 * 100 + 5.26)

        self.assertEqual(fecha, self.FECHA)
        self.assertEqual(len(tabla), 51)
        self.assertAlmostEqual(tabla["Weight"].sum(), 100)
        self.assertAlmostEqual(tabla.iloc[-1]["Weight"], peso_dividendos, places=8)
        self.assertAlmostEqual(tabla.iloc[:-1]["Weight"].sum(), 100 - peso_dividendos, places=8)
        self.assertAlmostEqual(tabla.attrs["peso_sin_tna_derivado"], peso_dividendos, places=8)

    def test_api_no_infiere_pesos_qqq_solo_desde_valor_de_mercado(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "securityTypeName": "Common Stock",
                "marketValueBase": 2,
            }
            for i in range(50)
        ]
        data = {
            "effectiveDate": self.FECHA,
            "totalNumberOfHoldings": len(holdings),
            "holdings": holdings,
        }

        with self.assertRaisesRegex(RuntimeError, "sin columna de peso"):
            app._tabla_qqq_oficial(data)

    def test_api_oficial_no_acepta_posicion_sin_tipo_o_ticker_como_efectivo(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "percentageOfTotalNetAssets": 2,
                "securityTypeName": "Common Stock",
                "marketValueBase": 2,
            }
            for i in range(50)
        ]
        holdings.append(
            {
                "ticker": "",
                "issuerName": "Unidentified instrument",
                "percentageOfTotalNetAssets": None,
                "securityTypeName": "Other",
                "marketValueBase": 1,
            }
        )
        with self.assertRaisesRegex(RuntimeError, "no están identificadas"):
            app._tabla_qqq_oficial(
                {"effectiveDate": self.FECHA, "totalNumberOfHoldings": 51, "holdings": holdings}
            )

    def test_descarga_usa_el_csv_oficial_y_exige_tabla_completa(self):
        csv = "Holding Ticker,Name,Security Type,Weight,Date\n" + "".join(
            f"T{i:02},Company {i},Equity,2,2026-11-18\n" for i in range(50)
        )
        response = type(
            "Response",
            (),
            {
                "status_code": 200,
                "content": csv.encode().ljust(2100),
                "text": csv,
                "url": "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0",
            },
        )()
        with patch.object(app.requests, "get", return_value=response) as get, patch.object(app.time, "sleep"):
            tabla, fecha = app.qqq_csv()

        self.assertEqual(len(tabla), 50)
        self.assertEqual(fecha, self.FECHA)
        self.assertIn("www.invesco.com", get.call_args.args[0])
        self.assertEqual(get.call_count, 1)

        response.url = "https://www.invesco.com/us/en/financial-products/etfs.html"
        with patch.object(app.requests, "get", return_value=response) as get, patch.object(app.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "redirigió"):
                app.qqq_csv()
        self.assertEqual(get.call_count, 3)

    def test_csv_reintenta_un_error_transitorio_y_acepta_la_tabla_completa(self):
        csv = "Holding Ticker,Name,Security Type,Weight,Date\n" + "".join(
            f"T{i:02},Company {i},Equity,2,2026-11-18\n" for i in range(50)
        )
        no_disponible = type(
            "Response",
            (),
            {
                "status_code": 406,
                "content": b"",
                "text": "",
                "url": "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0",
            },
        )()
        disponible = type(
            "Response",
            (),
            {
                "status_code": 200,
                "content": csv.encode().ljust(2100),
                "text": csv,
                "url": no_disponible.url,
            },
        )()
        with patch.object(app.requests, "get", side_effect=[no_disponible, disponible]) as get, patch.object(app.time, "sleep") as sleep:
            tabla, fecha = app.qqq_csv()

        self.assertEqual(len(tabla), 50)
        self.assertEqual(fecha, self.FECHA)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(2)


    def test_qqq_web_abre_la_pagina_oficial_y_pulsa_see_all_holdings(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn('LANDINGS = ("https://www.invesco.com/qqq-etf/en/about.html",)', source)
        self.assertIn('pg.get_by_text(re.compile(r"^See all holdings$", re.I)).last', source)
        self.assertIn("await boton.click(timeout=15000)", source)
        self.assertIn("boton.click()", source)
        self.assertIn("totalNumberOfHoldings", source)
        self.assertLess(source.index('await pg.goto(LANDINGS[0]'), source.index('pg.on("response", on_resp)'))
        self.assertLess(source.index('pg.on("response", on_resp)'), source.index('await boton.click(timeout=15000)'))
        self.assertIn('d.get_log("performance")  # descartar la respuesta inicial del top 10', source)

class CNBCWebTests(unittest.TestCase):
    def test_espera_y_revalida_hasta_tabla_completa_sin_recargar(self):
        class Locator:
            async def click(self, **kwargs):
                return None

            async def evaluate_all(self, _script):
                return ["<table><tr><td>TOTAL</td></tr></table>"]

            async def inner_text(self):
                return "Berkshire Cash and Market Capitalization"

        class Mouse:
            async def wheel(self, *_args):
                return None

        class Page:
            def __init__(self):
                self.reloads = 0
                self.waits = []
                self.mouse = Mouse()

            async def goto(self, *_args, **_kwargs):
                return None

            async def reload(self, **_kwargs):
                self.reloads += 1

            async def wait_for_selector(self, *_args, **_kwargs):
                return None

            async def wait_for_timeout(self, timeout):
                self.waits.append(timeout)

            async def evaluate(self, _script):
                return "Berkshire Cash and Market Capitalization"

            def locator(self, _selector):
                return Locator()

        class Context:
            def __init__(self):
                self.page = Page()
                self.closed = False

            async def new_page(self):
                return self.page

            async def close(self):
                self.closed = True

        context = Context()
        validaciones = []

        async def abrir_contexto(_nav):
            return context

        def validar(tablas, cuerpo):
            validaciones.append((tablas, cuerpo))
            if len(validaciones) == 1:
                raise RuntimeError("tabla todavía incompleta")
            return {"valid": True}

        with patch.object(app, "contexto", side_effect=abrir_contexto), patch.object(
            app, "proc_brk", side_effect=validar
        ):
            tablas, cuerpo = asyncio.run(app.brk_web(object()))

        self.assertEqual(context.page.reloads, 0)
        self.assertTrue(context.closed)
        self.assertEqual(len(validaciones), 2)
        self.assertIn(1000, context.page.waits)
        self.assertIn("TOTAL", tablas[0])
        self.assertIn("Market Capitalization", cuerpo)

@unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the embedded optimizer")
class FronteraTests(unittest.TestCase):
    def test_frontier_is_refined_and_excludes_cartera_even_for_short_ranges(self):
        js = r"""
let source = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => source += chunk);
process.stdin.on('end', () => {
  const html = JSON.parse(source);
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const start = script.indexOf('const OPT_BASE=');
  const end = script.indexOf('function drawMarkowitz(', start);
  const C = {x: '', fee: 0.1815};
  const prices = {
    SPY: [100, 102, 101, 104],
    QQQ: [100, 103, 105, 107],
    'BRK-A': [100, 101, 100.5, 102],
    IWM: [100, 99, 102, 104]
  };
  const TS = prices.SPY.map((_, i) => Date.UTC(2026, 0, i + 1));
  const MO = TS.map(d => new Date(d).getUTCMonth() + 1);
  const YM = TS.map(d => new Date(d).getUTCFullYear()*12+new Date(d).getUTCMonth());
  const WK = TS.map(d => Math.floor(d/604800000));
  const data = {BIL:{s:0,p:[100,100.01,100.02,100.03]}};
  const ser = key => data[key] || null;
  const retornosEntre = (o,first,last) => {
    if(!o || o.s>first || last<=first)return null;
    const r=[];for(let i=first+1;i<=last;i++)r.push(o.p[i]/o.p[i-1]-1);return r;
  };
  const get = key => ({s: 0, p: prices[key]});
  const markowitz = new Function('C', 'TS', 'MO', 'YM', 'WK', 'get', 'ser', 'retornosEntre',
    script.slice(start, end) + '; return markowitz;')(C, TS, MO, YM, WK, get, ser, retornosEntre);
  const result = markowitz(0, 3);
  if (result.keys.includes('CG') || result.keys.length !== 3) throw new Error('Cartera entró en la optimización');
  if (result.points.length <= result.basePoints.length) throw new Error('La frontera no agregó refinamiento');
  for (const p of result.frontier) for (const q of result.points) {
    const dominates = q.downsideVol <= p.downsideVol + 1e-10 && q.cagr >= p.cagr - 1e-10 &&
      (q.downsideVol < p.downsideVol - 1e-10 || q.cagr > p.cagr + 1e-10);
    if (dominates) throw new Error('La frontera contiene una cartera dominada');
  }
  C.x = 'IWM';
  const short = markowitz(0, 1);
  if (!short.keys.includes('IWM') || short.n !== 1) throw new Error('Falló el caso corto o el activo Otro');
});
"""
        subprocess.run(
            ["node", "-e", js],
            input=json.dumps(app.HTML_T),
            check=True,
            capture_output=True,
            text=True,
        )


class ProcesamientoBrkTests(unittest.TestCase):
    def test_formato_cnbc_nuevo_reconcilia_cada_posicion_sin_usar_pct_of_portfolio(self):
        filas = [
            ["", "Berkshire Market Capitalization:", "", "", "", 200_000_000_000, ""],
            ["TOTAL", "", "", "", "", None, None],
        ]
        for i in range(25):
            cantidad = 1000 + i
            precio = 10 + i
            valor = cantidad * precio
            # Porcentajes deliberadamente incorrectos: el parser no debe utilizarlos.
            pct = 432607.8 if i == 0 else 100.0
            filas.append(
                [f"Company {i}", f"T{i:02}", cantidad, "1.0%", precio, valor, pct]
            )
        filas.extend(
            [
                ["Berkshire Cash as of 30 Sep 26:", "", "", "", "", None, None],
                ["$10 billion (Up 3.3% from 30 Jun 26)", "", "", "", "", None, None],
                ["Excluding Rail Cash and Subtracting T-Bills Payable:", "", "", "", "", None, None],
                ["$8 billion (Down 1.9% from 30 Jun 26)", "", "", "", "", None, None],
            ]
        )
        tabla = pd.DataFrame(
            filas,
            columns=["Company", "Symbol", "Holdings", "Stake", "Mkt. price", "Value", "Pct of portfolio"],
        ).to_html(index=False)

        out = app.proc_brk([tabla], self.cuerpo())

        esperado = sum((1000 + i) * (10 + i) for i in range(25))
        self.assertEqual(out["lineas"], 25)
        self.assertEqual(out["pub"], esperado)
        self.assertIsNone(out["total_cnbc"])
        self.assertIsNone(out["dif_total"])
        self.assertEqual(out["tipo_control"], "holdings_x_price")
        self.assertAlmostEqual(out["max_error_valor"], 0)
        self.assertAlmostEqual(out["w"]["T00"], 1000 * 10 / 200_000_000_000 * 100)

    def test_formato_cnbc_nuevo_rechaza_tabla_top10_y_valor_inconsistente(self):
        filas = [
            ["", "Berkshire Market Capitalization:", "", "", "", 200_000_000_000, ""],
            ["TOTAL", "", "", "", "", None, None],
        ]
        for i in range(10):
            cantidad, precio = 1000 + i, 10 + i
            filas.append([f"Company {i}", f"T{i:02}", cantidad, "1.0%", precio, cantidad * precio, 100])
        parcial = pd.DataFrame(
            filas,
            columns=["Company", "Symbol", "Holdings", "Stake", "Mkt. price", "Value", "Pct of portfolio"],
        ).to_html(index=False)
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app.proc_brk([parcial], self.cuerpo())

        filas = [
            ["", "Berkshire Market Capitalization:", "", "", "", 200_000_000_000, ""],
            ["TOTAL", "", "", "", "", None, None],
        ]
        for i in range(25):
            cantidad, precio = 1000 + i, 10 + i
            valor = cantidad * precio + (5000 if i == 0 else 0)
            filas.append([f"Company {i}", f"T{i:02}", cantidad, "1.0%", precio, valor, 100])
        inconsistente = pd.DataFrame(
            filas,
            columns=["Company", "Symbol", "Holdings", "Stake", "Mkt. price", "Value", "Pct of portfolio"],
        ).to_html(index=False)
        with self.assertRaisesRegex(RuntimeError, "Holdings × Mkt. price no concilia"):
            app.proc_brk([inconsistente], self.cuerpo())

    def cuerpo(self):
        return (
            "Berkshire Cash as of November 1, 2026: $10 billion\n"
            "Excluding Rail Cash: $8 billion\n"
            "Berkshire Market Capitalization: $200 billion\n"
            "Holdings are as of November 1, 2026 and 13F filing on November 14, 2026\n"
            "except for: none. For more on Berkshire"
        )

    def tabla(self, total=100_000_000_000, posiciones=None):
        if posiciones is None:
            posiciones = [
                ["Apple Inc.", "AAPL", 60_000_000_000],
                ["Microsoft Corp.", "MSFT", 39_400_000_000],
                ["Preferred investment", "", 100_000_000],
            ]
        filas = [*posiciones, ["TOTAL", "", total]]
        return pd.DataFrame(filas, columns=["Company", "Symbol", "Value"]).to_html(index=False)

    def test_reconcilia_total_con_diferencia_aceptable_y_conserva_residual_bruto(self):
        out = app.proc_brk([self.tabla()], self.cuerpo())

        self.assertAlmostEqual(out["dif_total"], 0.5)
        self.assertAlmostEqual(out["pub"], 99_500_000_000)
        self.assertEqual(out["cash"], 10_000_000_000)
        self.assertAlmostEqual(out["pv"], (200_000_000_000 - 99_500_000_000 - 10_000_000_000) / 200_000_000_000 * 100)
        self.assertTrue(any(k.startswith("__BRK_SIN_TICKER_") for k in out["w"].index))

    def test_capitalizacion_sin_unidad_no_toma_la_b_de_berkshire_como_billones(self):
        cuerpo = self.cuerpo().replace(
            "Berkshire Market Capitalization: $200 billion",
            "Berkshire Market Capitalization: $200,000,000,000\n"
            "Berkshire Cash as of November 1, 2026: $10 billion",
        )
        out = app.proc_brk([self.tabla()], cuerpo)

        self.assertEqual(out["cap"], 200_000_000_000)
        self.assertAlmostEqual(out["ef"], 5)
        self.assertAlmostEqual(out["pv"], 45.25)

    def test_formatea_capitalizacion_en_mil_millones_legibles(self):
        self.assertEqual(
            app.fmt_mil_millones(1_245_800_902_047),
            "US$ 1,245.8 mil millones",
        )

    def test_extrae_variacion_trimestral_del_efectivo_bruto_y_neto(self):
        cuerpo = self.cuerpo().replace(
            "Berkshire Cash as of November 1, 2026: $10 billion",
            "Berkshire Cash as of Sep 30, 2026: $10 billion "
            "(Up 3.3% from Jun 30, 2026)",
        ).replace(
            "Excluding Rail Cash: $8 billion",
            "Excluding Rail Cash and Subtracting T-Bills Payable: $9 billion "
            "(Down 1.9% from Jun 30, 2026)",
        )
        out = app.proc_brk([self.tabla()], cuerpo)

        self.assertEqual(out["fecha_efectivo"], "2026-09-30")
        self.assertEqual(out["cash_neto"], 9_000_000_000)
        self.assertEqual(out["cash_cambio"], 3.3)
        self.assertEqual(out["cash_cambio_desde"], "2026-06-30")
        self.assertEqual(out["cash_neto_cambio"], -1.9)
        self.assertEqual(out["cash_neto_cambio_desde"], "2026-06-30")
        self.assertEqual(
            app.fmt_variacion(3.3, "2026-06-30"),
            " · +3.3% vs. 30/06/26",
        )

    def test_rechaza_tabla_parcial_total_ausente_y_diferencia_material(self):
        incompleta = self.tabla().replace("<td>TOTAL</td>", "<td>SUMMARY</td>")
        with self.assertRaisesRegex(RuntimeError, "incompleta") as cm:
            app.proc_brk([incompleta], self.cuerpo())
        self.assertIn("TOTAL filas=0", str(cm.exception))

        parcial = self.tabla(posiciones=[["Apple Inc.", "AAPL", 98_000_000_000]])
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app.proc_brk([parcial], self.cuerpo())

        sin_nombre = self.tabla(posiciones=[["", "AAPL", 99_500_000_000]])
        with self.assertRaisesRegex(RuntimeError, "sin nombre de posición"):
            app.proc_brk([sin_nombre], self.cuerpo())

        desajustada = self.tabla(total=90_000_000_000)
        with self.assertRaisesRegex(RuntimeError, r"diferencia=10\.56%"):
            app.proc_brk([desajustada], self.cuerpo())

        esquema_nuevo = self.tabla().replace("Symbol", "Ticker")
        with self.assertRaisesRegex(RuntimeError, "Ticker"):
            app.proc_brk([esquema_nuevo], self.cuerpo())

    def test_excluye_metadatos_que_cnbc_agrega_despues_de_total(self):
        tabla = self.tabla().replace(
            "</table>",
            '<tr><td></td><td>Berkshire Market Capitalization:</td><td>$200 billion</td></tr>'
            '<tr><td>Berkshire Cash as of November 1, 2026:</td><td></td><td></td></tr>'
            '<tr><td>$10 billion (Up 3% from prior quarter)</td><td></td><td></td></tr>'
            '<tr><td>Excluding Rail Cash:</td><td></td><td></td></tr>'
            '<tr><td>$8 billion</td><td></td><td></td></tr></table>',
        )
        out = app.proc_brk([tabla], self.cuerpo())

        self.assertAlmostEqual(out["dif_total"], 0.5)
        self.assertEqual(out["pub"], 99_500_000_000)
        self.assertEqual(out["lineas"], 3)

    def test_rechaza_tickers_duplicados_y_valores_negativos(self):
        duplicada = self.tabla(
            total=100,
            posiciones=[["Apple Inc.", "AAPL", 50], ["Other Apple", "AAPL", 49.5]],
        )
        with self.assertRaisesRegex(RuntimeError, "repetidos"):
            app.proc_brk([duplicada], self.cuerpo())

        negativa = self.tabla(
            total=100,
            posiciones=[["Apple Inc.", "AAPL", 101], ["Other Inc.", "MSFT", -1]],
        )
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app.proc_brk([negativa], self.cuerpo())


class ConsolidacionTests(unittest.TestCase):
    def fuentes(self, spy=None, qqq=None):
        spy = spy or {
            "w": pd.Series({"AAPL": 95.0, "BRK": 4.0}),
            "n": pd.Series({"AAPL": "Apple", "BRK": "Berkshire"}),
            "ef": 1.0,
            "raro": 0.0,
            "bruto": 100.0,
        }
        qqq = qqq or {
            "w": pd.Series({"MSFT": 99.0}),
            "n": pd.Series({"MSFT": "Microsoft"}),
            "ef": 1.0,
            "desconocido": 0.0,
            "bruto": 100.0,
        }
        brk = {
            "w": pd.Series({"KO": 70.0}),
            "n": pd.Series({"KO": "Coca-Cola"}),
            "ef": 10.0,
            "pv": 20.0,
        }
        return spy, qqq, brk

    def test_brecha_pequena_se_expone_sin_reescalar_y_brecha_material_falla(self):
        spy, qqq, brk = self.fuentes()
        spy["w"] = pd.Series({"AAPL": 99.6})
        spy["n"] = pd.Series({"AAPL": "Apple"})
        spy["ef"] = 0.0
        spy["bruto"] = 99.6

        data, _, gap = app.armar(spy, qqq, brk, [], "")
        self.assertEqual(data["s"][data["t"].index("AAPL")], 99.6)
        residual = data["t"].index("__SPY_NO_ASIGNADO")
        self.assertEqual(data["s"][residual], 0.4)
        self.assertAlmostEqual(gap["S"], 0.4)

        spy["w"] = pd.Series({"AAPL": 98.9})
        with self.assertRaisesRegex(RuntimeError, "faltan"):
            app.armar(spy, qqq, brk, [], "")

        spy["w"] = pd.Series({"AAPL": 101.0})
        with self.assertRaisesRegex(RuntimeError, "más de 100"):
            app.armar(spy, qqq, brk, [], "")

    def test_reemplaza_brk_en_spy_sin_doble_conteo(self):
        spy, qqq, brk = self.fuentes()
        data, _, _ = app.armar(spy, qqq, brk, [], "")
        self.assertEqual(data["bs"], 4.0)
        self.assertNotIn("BRK", data["t"])

        asignacion_spy, asignacion_qqq, asignacion_brk = 60, 25, 15
        brk_total = asignacion_brk + asignacion_spy * data["bs"] / 100
        cierre = (
            asignacion_spy * (sum(data["s"]) + data["cs"]) / 100
            + asignacion_qqq * (sum(data["q"]) + data["cq"]) / 100
            + brk_total * (sum(data["b"]) + data["cb"] + data["bp"]) / 100
        )
        self.assertAlmostEqual(cierre, 100)

    def test_conserva_sufijos_de_tickers_y_cuenta_enlaces_no_empresas(self):
        self.assertEqual(app.canon("BABA.SW"), "BABA.SW")
        self.assertEqual(app.canon("7203.T"), "7203.T")
        self.assertEqual(app.canon("RDS/A"), "RDS/A")
        self.assertEqual(app.canon("BRK.B"), "BRK")
        spy, qqq, brk = self.fuentes()
        enlaces = [
            {"texto": "Negocio A", "href": "https://example.com/a"},
            {"texto": "Negocio A", "href": "https://example.com/a#about"},
            {"texto": "Negocio A", "href": "https://example.com/another"},
        ]
        _, listados, _ = app.armar(spy, qqq, brk, enlaces, "")
        self.assertEqual(len(listados), 2)
        self.assertEqual(app.contar_negocios(listados), 1)
        self.assertIn("nombre enlazado único, no por entidad legal", app.HTML_T)
        self.assertIn("__TITULO_PRIVADOS__", app.HTML_T)


class ResultadosBrkTests(unittest.TestCase):
    def texto(self, ganancias="10", antes_equity="30", antes_impuestos="32",
              impuestos="8", neto="24", atribuible="23", ingresos="100"):
        segmentos_actuales = ["10", "15", "20", "25", "5", "8", "17", ingresos]
        return "\n".join(
            [
                "CONSOLIDATED STATEMENTS OF EARNINGS",
                f"Total revenues {ingresos} 90 300 270",
                f"Investment gains {ganancias} 5 30 20",
                "Total costs and expenses 80 70 240 210",
                f"Earnings before income taxes and equity method earnings {antes_equity} 25 90 80",
                "Equity method earnings (losses) 2 1 4 2",
                f"Earnings before income taxes {antes_impuestos} 26 94 82",
                f"Income tax expense {impuestos} 6 24 20",
                f"Net earnings {neto} 20 70 62",
                "Earnings attributable to noncontrolling interests 1 1 3 2",
                f"Net earnings attributable to Berkshire shareholders {atribuible} 19 67 60",
                "CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME",
                "Note 23. Revenues from contracts with customers",
                "Three months ended September 30, 2026",
                " ".join("$ " + value for value in segmentos_actuales),
                "Nine months ended September 30, 2026",
                "Three months ended September 30, 2025",
                "$ 9 $ 13 $ 18 $ 24 $ 4 $ 7 $ 15 $ 90",
                "Nine months ended September 30, 2025",
                "Note 24. Business segment data",
            ]
        )

    def test_parsea_y_reconcilia_el_trimestre_con_el_mismo_trimestre_anterior(self):
        resultado = app.procesar_resultados_brk(
            self.texto(), 3, 2026, "https://www.berkshirehathaway.com/qtrly/3rdqtr26.pdf"
        )

        self.assertEqual(resultado["periodo"], "Q3 2026")
        self.assertEqual(resultado["comparacion"], "Q3 2025")
        self.assertEqual(resultado["corte"], "2026-09-30")
        self.assertEqual([s["actual"] for s in resultado["segmentos"]], [10, 15, 20, 25, 5, 8, 17])
        self.assertEqual([s["anterior"] for s in resultado["segmentos"]], [9, 13, 18, 24, 4, 7, 15])
        self.assertEqual(resultado["actual"]["atribuible"], 23)
        self.assertEqual(resultado["operativo"], 20)
        self.assertTrue(resultado["puente_completo"])

    def test_conserva_el_ultimo_informe_brk_validado_si_falla_la_descarga(self):
        resultado = app.procesar_resultados_brk(
            self.texto(), 3, 2026, "https://www.berkshirehathaway.com/qtrly/3rdqtr26.pdf"
        )
        with tempfile.TemporaryDirectory() as directorio:
            with patch.object(app, "CACHE_DATOS", os.path.join(directorio, "cache.json")):
                app.guardar_cache({
                    "schema": 1, "D": {}, "meta": {}, "PX": {}, "BRK_FIN": resultado,
                    "fechas": "", "criterios": "", "salvedades": "", "comparativa": "",
                    "subs": "", "titulo_privados": "",
                })

                respaldo = app.resultados_brk_con_respaldo(TimeoutError("fuente no disponible"))

        self.assertEqual(respaldo["periodo"], "Q3 2026")
        self.assertEqual(respaldo["actualizacion_error"], "TimeoutError: fuente no disponible")

    def test_no_usa_como_respaldo_un_resultado_brk_que_no_reconcilia(self):
        resultado = app.procesar_resultados_brk(
            self.texto(), 3, 2026, "https://www.berkshirehathaway.com/qtrly/3rdqtr26.pdf"
        )
        resultado["actual"]["ingresos"] += 50
        with tempfile.TemporaryDirectory() as directorio:
            with patch.object(app, "CACHE_DATOS", os.path.join(directorio, "cache.json")):
                app.guardar_cache({
                    "schema": 1, "D": {}, "meta": {}, "PX": {}, "BRK_FIN": resultado,
                    "fechas": "", "criterios": "", "salvedades": "", "comparativa": "",
                    "subs": "", "titulo_privados": "",
                })

                respaldo = app.resultados_brk_con_respaldo(TimeoutError("fuente no disponible"))

        self.assertEqual(respaldo, {"err": "TimeoutError: fuente no disponible"})

    def test_limita_el_bloque_de_ingresos_aun_sin_tabla_acumulada_de_nueve_meses(self):
        texto = self.texto().replace("September 30", "March 31")
        texto = texto.replace("Nine months ended March 31, 2026\n", "")
        texto = texto.replace("Nine months ended March 31, 2025\n", "")
        resultado = app.procesar_resultados_brk(texto, 1, 2026, "fixture")

        self.assertEqual(resultado["periodo"], "Q1 2026")
        self.assertEqual(resultado["corte"], "2026-03-31")
        self.assertEqual(sum(s["actual"] for s in resultado["segmentos"]), 100)

    def test_rechaza_informe_incompleto_o_ingresos_por_segmento_no_reconciliados(self):
        texto = self.texto()
        with self.assertRaisesRegex(RuntimeError, "fila"):
            app.procesar_resultados_brk(
                texto.replace("Income tax expense 8 6 24 20\n", ""),
                3,
                2026,
                "fixture",
            )
        with self.assertRaisesRegex(RuntimeError, "segmentos contra ingresos"):
            app.procesar_resultados_brk(
                texto.replace("$ 17 $ 100", "$ 19 $ 100"),
                3,
                2026,
                "fixture",
            )
        with self.assertRaisesRegex(RuntimeError, "nota 23"):
            app.procesar_resultados_brk(
                texto.replace("Note 23. Revenues from contracts with customers", "Note 23 missing"),
                3,
                2026,
                "fixture",
            )

    def test_no_presenta_como_flujo_positivo_una_perdida_de_inversion(self):
        resultado = app.procesar_resultados_brk(
            self.texto(ganancias="(5)", antes_equity="15", antes_impuestos="17",
                       impuestos="8", neto="9", atribuible="8"),
            3,
            2026,
            "fixture",
        )

        self.assertFalse(resultado["puente_completo"])
        self.assertEqual(resultado["actual"]["ganancias_inversion"], -5)
        self.assertEqual(resultado["actual"]["neto"], 9)

    def test_no_admite_ingresos_negativos_de_segmentos_como_flujos(self):
        texto = self.texto(
            ingresos="80", antes_equity="10", antes_impuestos="12", impuestos="8",
            neto="4", atribuible="3",
        ).replace("$ 10 $ 15", "$ (10) $ 15")
        resultado = app.procesar_resultados_brk(texto, 3, 2026, "fixture")

        self.assertFalse(resultado["segmentos_no_negativos"])
        self.assertFalse(resultado["puente_completo"])
        self.assertEqual(resultado["segmentos"][0]["actual"], -10)

    def test_descubre_el_informe_mas_reciente_sin_ordenar_mal_anios_de_dos_digitos(self):
        respuestas = [
            type("Response", (), {"text": (
                '<a href="/qtrly/links3rdqtr99.html">1999</a>'
                '<a href="/qtrly/links3rdqtr25.html">2025</a>'
                '<a href="/qtrly/links2ndqtr26.html">Q2 2026</a>'
                '<a href="/qtrly/links3rdqtr26.html">Q3 2026</a>'
                '<a href="/qtrly/links1stqtr27.html">Q1 2027</a>'
            ), "content": b"", "url": "https://www.berkshirehathaway.com/reports.html",
                                  "raise_for_status": lambda self: None})(),
            type("Response", (), {"text": '<a href="1stqtr27.pdf">PDF</a>',
                                  "content": b"", "url": "https://www.berkshirehathaway.com/qtrly/links1stqtr27.html",
                                  "raise_for_status": lambda self: None})(),
            type("Response", (), {"text": "", "content": b"%PDF fixture",
                                  "url": "https://www.berkshirehathaway.com/qtrly/1stqtr27.pdf",
                                  "raise_for_status": lambda self: None})(),
        ]
        fake_reader = type("Reader", (), {"pages": []})()
        with patch.object(app.requests.Session, "get", side_effect=respuestas), \
                patch("pypdf.PdfReader", return_value=fake_reader), \
                patch.object(app, "procesar_resultados_brk", return_value={"periodo": "Q1 2027"}) as parsear:
            resultado = app.bajar_resultados_brk()

        self.assertEqual(resultado["periodo"], "Q1 2027")
        self.assertEqual(parsear.call_args.args[1:3], (1, 2027))
        self.assertEqual(parsear.call_args.args[3], "https://www.berkshirehathaway.com/qtrly/1stqtr27.pdf")

    def test_no_infiere_un_trimestre_si_falla_el_indice_oficial(self):
        solicitudes = []

        class Response:
            def __init__(self, url, status):
                self.url, self.status_code = url, status

            def raise_for_status(self):
                if self.status_code >= 400:
                    error = app.requests.HTTPError(f"HTTP {self.status_code}")
                    error.response = self
                    raise error

        def get(url, **kwargs):
            solicitudes.append(url)
            return Response(url, 403)

        with patch.object(app.requests.Session, "get", side_effect=get):
            with self.assertRaisesRegex(RuntimeError, "no se pudo consultar el índice oficial"):
                app.bajar_resultados_brk()

        self.assertEqual(solicitudes, ["https://www.berkshirehathaway.com/reports.html"])


class SubsidiariasTests(unittest.TestCase):
    def test_navegador_respalda_http_403_y_exige_directorio_completo(self):
        enlaces = "".join(
            f'<a href="https://example.com/{i}">Negocio {i}</a>'
            for i in range(app.SUBS_MIN_ENLACES)
        )
        html = (
            "<html><head><title>LINKS TO BERKSHIRE HATHAWAY SUB. COMPANIES</title></head>"
            f"<body>{enlaces}</body></html>"
        )

        class Response:
            def __init__(self, status):
                self.status = status

        class Page:
            def __init__(self):
                self.url = app.URL_SUBS
                self.statuses = iter((403, 200))

            async def goto(self, *args, **kwargs):
                return Response(next(self.statuses))

            async def content(self):
                return html

            async def wait_for_timeout(self, _):
                pass

        class Context:
            async def new_page(self):
                return page

            async def close(self):
                pass

        class Browser:
            async def new_context(self, **_):
                return Context()

        page = Page()
        with patch.object(app, "descargar_subsidiarias", side_effect=RuntimeError("HTTP 403")):
            resultado = asyncio.run(app.subs_web(Browser()))

        self.assertEqual(len(resultado), app.SUBS_MIN_ENLACES)

    def test_descarga_reintenta_403_y_usa_el_host_oficial_con_www(self):
        enlaces = "".join(
            f'<a href="https://example.com/{i}">Negocio {i}</a>'
            for i in range(app.SUBS_MIN_ENLACES)
        )
        html = (
            "<html><head><title>LINKS TO BERKSHIRE HATHAWAY SUB. COMPANIES</title></head>"
            f"<body>{enlaces}</body></html>"
        )

        class Response:
            def __init__(self, status_code):
                self.status_code = status_code
                self.url = app.URL_SUBS
                self.text = html

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise app.requests.HTTPError(f"HTTP {self.status_code}")

        with patch.object(app.requests, "get", side_effect=[Response(403), Response(200)]) as get, \
                patch.object(app.time, "sleep") as sleep:
            resultado = app.descargar_subsidiarias()

        self.assertEqual(len(resultado), app.SUBS_MIN_ENLACES)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.args[0], "https://www.berkshirehathaway.com/subs/sublinks.html")
        sleep.assert_called_once_with(2)

    def test_acepta_el_directorio_oficial_y_cuenta_nombres_unicos(self):
        enlaces = "".join(
            f'<a href="https://example.com/{i}">Negocio {i // 2}</a>'
            for i in range(21)
        )
        html = (
            "<html><head><title>LINKS TO BERKSHIRE HATHAWAY SUB. COMPANIES</title></head>"
            f"<body>{enlaces}<a href='https://example.com/privacy'>Privacy Policy</a></body></html>"
        )

        resultado = app.extraer_subsidiarias(html)

        self.assertEqual(len(resultado), 21)
        self.assertEqual(app.contar_negocios([(x["texto"], x["href"]) for x in resultado]), 11)

    def test_rechaza_pagina_de_error_y_directorio_incompleto(self):
        error = '<title>GoDaddy</title><a href="https://godaddy.com">GoDaddy</a>'
        parcial = (
            "<title>LINKS TO BERKSHIRE HATHAWAY SUB. COMPANIES</title>"
            '<a href="https://supportx.sucuri.net/">open a support ticket</a>'
            '<a href="https://example.com/1">Negocio</a>'
            '<a href="https://godaddy.com/agreements/privacy">Privacy Policy</a></body></html>'
        )
        truncado = (
            "<title>LINKS TO BERKSHIRE HATHAWAY SUB. COMPANIES</title>"
            + "".join(f'<a href="https://example.com/{i}">Negocio {i}</a>' for i in range(21))
        )

        for html in (error, parcial, truncado):
            with self.subTest(html=html), self.assertRaisesRegex(RuntimeError, "directorio"):
                app.extraer_subsidiarias(html)


class CacheYRiesgoTests(unittest.TestCase):
    def test_directorio_reconstruye_primero_la_columna_izquierda_y_luego_la_derecha(self):
        enlaces = [
            {"texto": "Acme Brick Company", "href": "https://example.com/acme"},
            {"texto": "International Dairy Queen, Inc.", "href": "https://example.com/dq"},
            {"texto": "Alleghany Corporation", "href": "https://example.com/alleghany"},
            {"texto": "IPS", "href": "https://example.com/ips"},
            {"texto": "Bell Laboratories", "href": "https://example.com/bell"},
            {"texto": "Jazwares", "href": "https://example.com/jazwares"},
        ]
        ordenados = app.ordenar_subsidiarias_columnas(enlaces)
        self.assertEqual(
            [x["texto"] for x in ordenados],
            ["Acme Brick Company", "Alleghany Corporation", "Bell Laboratories",
             "International Dairy Queen, Inc.", "IPS", "Jazwares"],
        )
        # Las celdas sin hipervínculo se omiten en el directorio, pero no alteran
        # el orden alfabético de los enlaces que sí se conservan.
        con_celdas_sin_enlace = [
            {"texto": "Acme Brick Company", "href": "https://example.com/acme"},
            {"texto": "International Dairy Queen, Inc.", "href": "https://example.com/dq"},
            {"texto": "Alleghany Corporation", "href": "https://example.com/alleghany"},
            {"texto": "IMC International Metalworking Companies", "href": "https://example.com/imc"},
            {"texto": "IPS", "href": "https://example.com/ips"},
        ]
        ordenados = app.ordenar_subsidiarias_columnas(con_celdas_sin_enlace)
        self.assertEqual(
            [x["texto"] for x in ordenados],
            ["Acme Brick Company", "Alleghany Corporation",
             "IMC International Metalworking Companies",
             "International Dairy Queen, Inc.", "IPS"],
        )

    def test_orden_alfabetico_normaliza_acentos_sin_modificar_nombres(self):
        enlaces = [
            {"texto": "Zeta Holdings", "href": "https://example.com/z"},
            {"texto": "Élan Industries", "href": "https://example.com/e"},
            {"texto": "Acme Brick Company", "href": "https://example.com/a"},
            {"texto": "MármOn Group", "href": "https://example.com/m"},
        ]
        resultado = app.ordenar_subsidiarias_columnas(enlaces)
        self.assertEqual(
            [x["texto"] for x in resultado],
            ["Acme Brick Company", "Élan Industries", "MármOn Group", "Zeta Holdings"],
        )

    def test_ordena_alfabeticamente_directorio_ol_ya_numerado(self):
        lista = (
            '<li><a href="https://example.com/z">Zeta Holdings</a></li>'
            '<li><a href="https://example.com/a">Acme Brick Company</a></li>'
            '<li><a href="https://example.com/m">MármOn Group</a></li>'
        )
        resultado = app.normalizar_directorio_html(lista)
        self.assertLess(resultado.index("Acme Brick Company"), resultado.index("MármOn Group"))
        self.assertLess(resultado.index("MármOn Group"), resultado.index("Zeta Holdings"))

    def test_migra_directorio_de_cache_antiguo_a_ol_numerado(self):
        legado = (
            '<div>1. <a href="https://example.com/acme">Acme Brick Company</a></div>'
            '<div>2. <a href="https://example.com/dq">International Dairy Queen, Inc.</a></div>'
            '<div>3. <a href="https://example.com/alleghany">Alleghany Corporation</a></div>'
            '<div>4. <a href="https://example.com/ips">IPS</a></div>'
        )
        resultado = app.normalizar_directorio_html(legado)
        self.assertEqual(resultado.count("<li>"), 4)
        self.assertLess(resultado.index("Acme Brick Company"), resultado.index("Alleghany Corporation"))
        self.assertLess(resultado.index("Alleghany Corporation"), resultado.index("International Dairy Queen"))
        self.assertLess(resultado.index("International Dairy Queen"), resultado.index(">IPS<"))
        self.assertNotIn("<div>", resultado)

    def test_convencion_numerica_usa_coma_miles_y_punto_decimal_en_todas_las_vistas(self):
        self.assertEqual(f"{1234567.89:,.2f}", "1,234,567.89")
        self.assertEqual(app.fmt_mil_millones(1_234_567_890_000), "US$ 1,234.6 mil millones")
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("new Intl.NumberFormat('en-US'", source)
        self.assertIn("locale:'en'", source)
        self.assertIn("separators:'.,'", source)
        self.assertIn("%{y:,.2f}", source)
        self.assertIn("tickformat:',.1f'", source)
        self.assertIn("valor / 1e9:,.1f", source)

    def test_documento_tiene_idioma_y_metadatos_sociales(self):
        documento = app.pagina("<main>Finanzas</main>")
        self.assertIn('<html lang="es-AR">', documento)
        self.assertIn('name="viewport"', documento)
        self.assertIn('property="og:title"', documento)
        self.assertIn('property="og:description"', documento)
        self.assertIn('property="og:url"', documento)

    def test_extrae_datos_de_la_pagina_publicada_para_iniciar_el_cache(self):
        payload = app.extraer_cache_pagina()

        self.assertEqual(payload["schema"], 1)
        self.assertIn("consulta", payload["meta"])
        self.assertGreater(len(payload["D"]["t"]), 0)
        self.assertEqual(len(payload["D"]["t"]), len(payload["D"]["s"]))
        self.assertIn("<tr>", payload["fechas"])
        self.assertTrue(payload["subs"])

    def test_generacion_desde_cache_no_requiere_consultar_fuentes(self):
        payload = app.extraer_cache_pagina()
        html = app.renderizar_payload(payload)

        self.assertIn("Volatilidad negativa anual", html)
        self.assertNotIn("['Volatilidad anual','vol'", html)
        self.assertIn("const D=", html)
        self.assertIn('<ol class="sb">', html)
        self.assertIn("<li><a href=", html)
        self.assertNotIn("The Deflated Sharpe Ratio", html)
        self.assertNotIn("Referencia metodológica", html)
        self.assertIn("03 · Rendimiento y optimización", html)
        self.assertIn("no asesoramiento financiero", html)
        self.assertIn("const infoSector=gruposSector.map(g=>'Aportes por origen: '+detalleOrigen(g));", html)
        self.assertNotIn("Activos: '+g.activos.join", html)
        self.assertIn("clasesSector.push('Otros')", html)
        self.assertIn("'Otros':token('--gray-mid')", html)
        # La bienvenida debe estar dentro de #w para activar su overlay y animación.
        self.assertLess(html.index('<div id="w" class="app-preparing">'), html.index('<div class="fin-splash is-loading"'))
        self.assertIn("#w .fin-splash{position:fixed", html)
        html_cache = app.construir_desde_cache()
        self.assertIn("feriados recurrentes y cierres anticipados de NYSE", html_cache)

    def test_javascript_de_la_pagina_generada_compila_completo(self):
        payload = app.leer_cache()
        html = app.renderizar_payload(payload)
        scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
        self.assertTrue(scripts, "La página debe contener el JavaScript de inicialización")
        script = scripts[-1]
        runner = (
            "let source='';process.stdin.setEncoding('utf8');"
            "process.stdin.on('data',chunk=>source+=chunk);"
            "process.stdin.on('end',()=>new Function(source));"
        )
        subprocess.run(
            ["node", "-e", runner], input=script, encoding="utf-8", capture_output=True, check=True
        )


    def test_comparativa_usa_close_y_reinvierte_dividendos_netos(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function ser(k){")
        fin = source.index("\nfunction cart", inicio)
        funcion = source[inicio:fin]
        self.assertIn("const valores=o.v", funcion)
        self.assertIn("netDividend:true", funcion)
        self.assertIn("RETENCION_DIVIDENDOS = 0.35", source)
        self.assertIn("FRACCION_DIVIDENDO_NETA = 1.0 - RETENCION_DIVIDENDOS", source)
        self.assertIn("Close (splits) + distribuciones netas reinvertidas en fecha ex", source)
        self.assertIn("35% de retención supuesta", source)
        self.assertNotIn("No se descuenta una retención del 35%", source)


    def test_audio_inicio_es_serializado_y_reinicia_desde_cero(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("// El desbloqueo silencioso y la reproducción audible")
        fin = source.index("let finSplash=document.getElementById", inicio)
        audio = source[inicio:fin]
        self.assertIn("sonidoInicioDesbloqueo", audio)
        self.assertIn("function gestionarGestoSonidoInicio()", audio)
        self.assertIn("sonidoInicio.currentTime=0", audio)
        self.assertIn("sonidoInicio.pause()", audio)
        self.assertNotIn("reintentarSonidoInicio", audio)

    def test_bienvenida_sin_scroll_y_metodologia_en_una_pantalla(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("body:has(#w.app-preparing)", source)
        self.assertIn("html:has(#w .fin-splash:not(.is-hidden))", source)
        self.assertIn("#w .fin-splash{overflow:hidden!important", source)
        self.assertIn("grid-template-rows:repeat(2,minmax(0,1fr))!important", source)
        html = app.renderizar_payload(app.leer_cache())
        self.assertIn("01 · Exposición consolidada", html)
        self.assertIn("02 · Fuentes y fechas", html)
        self.assertIn("03 · Rendimiento y optimización", html)
        self.assertIn("04 · S&amp;P 500 y controles", html)
        self.assertNotIn("Síntesis editorial basada en", html)
        self.assertIn("autor.textContent='Warren Buffett'", source)

    def test_metric_opt_admite_reglas_diarias_mensuales_y_sin_rebalanceo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        funcion = source[inicio:fin]
        script = (
            "const C={fee:.1815},MO=[1,1,2],YM=[24300,24300,24301],WK=[1,1,2];"
            + funcion
            + "\nconst r=[[.10,.10],[0,0]],d=365.25;"
            + "const none=metricOpt([.5,.5],r,d,0,{kind:'none'});"
            + "const monthly=metricOpt([.5,.5],r,d,0,{kind:'months',months:1});"
            + "const daily=metricOpt([.5,.5],r,d,0,{kind:'daily'});"
            + "console.log(JSON.stringify({none:none.cagr,monthly:monthly.cagr,daily:daily.cagr}));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        valores = json.loads(resultado.stdout)
        self.assertGreater(valores["none"], valores["monthly"])
        self.assertGreater(valores["monthly"], valores["daily"])

    def test_optimizacion_usa_desviacion_negativa_y_no_volatilidad_total(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        funcion = source[inicio:fin]
        script = (
            funcion
            + "\nconst m=metricOpt([1],[[0.10,-0.10,0.05,-0.05]],365.25);"
            + "console.log(JSON.stringify(m));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        metrica = json.loads(resultado.stdout)
        esperado = math.sqrt((0.10 ** 2 + 0.05 ** 2) / 4 * 4)
        self.assertTrue(math.isclose(metrica["downsideVol"], esperado, rel_tol=1e-12))
        self.assertTrue(math.isclose(
            metrica["score"], metrica["cagr"] / esperado, rel_tol=1e-12
        ))
        self.assertNotIn("vol:", funcion)

    def test_friccion_se_aplica_a_compras_y_ventas_y_afecta_el_optimo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        metric = source[inicio:fin]
        script = (
            "let C={fee:0},MO=[1,1,2],YM=[24300,24300,24301],WK=[1,1,2];"
            + metric
            + "\nconst r=[[.10,.10],[0,0]],d=365.25;"
            + "const sin=metricOpt([.5,.5],r,d,0,{kind:'daily'});"
            + "const sinRebalanceo=metricOpt([.5,.5],r,d,0,{kind:'none'});"
            + "C.fee=5;"
            + "const alta=metricOpt([.5,.5],r,d,0,{kind:'daily'});"
            + "const sinRebalanceoAlta=metricOpt([.5,.5],r,d,0,{kind:'none'});"
            + "console.log(JSON.stringify({sin:sin,alta:alta,sinRebalanceo:sinRebalanceo,sinRebalanceoAlta:sinRebalanceoAlta}));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        valores = json.loads(resultado.stdout)
        self.assertLess(valores["alta"]["cagr"], valores["sin"]["cagr"])
        self.assertGreater(valores["alta"]["transactionCostInitialPct"], 0)
        self.assertGreater(valores["alta"]["grossTradedInitial"], 0)
        self.assertEqual(valores["sinRebalanceoAlta"]["transactionCostInitialPct"], 0)
        self.assertTrue(math.isclose(
            valores["sinRebalanceoAlta"]["cagr"],
            valores["sinRebalanceo"]["cagr"],
            rel_tol=1e-12,
        ))


    def test_nube_y_frontera_factible_se_ordenan_por_volatilidad_negativa(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        metric = source[inicio:fin]
        inicio_f = source.index("function fronteraEficiente(points){")
        fin_f = source.index("\nfunction markowitz", inicio_f)
        frontier_fn = source[inicio_f:fin_f]
        script = (
            metric + "\n" + frontier_fn
            + "\nconst m=metricOpt([1],[[0.10,-0.10,0.05,-0.05]],365.25);"
            + "const f=fronteraEficiente(["
            + "{name:'A',downsideVol:.10,cagr:.08,vol:.60},"
            + "{name:'B',downsideVol:.20,cagr:.20,vol:.10},"
            + "{name:'C',downsideVol:.15,cagr:.07,vol:.01},"
            + "{name:'D',downsideVol:.25,cagr:.18,vol:.01},"
            + "{name:'E',downsideVol:.30,cagr:.25,vol:.90}"
            + "]);"
            + "console.log(JSON.stringify({downsideVol:m.downsideVol,score:m.score,frontier:f.map(p=>p.name)}));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        calculo = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(calculo["downsideVol"], math.sqrt(.0125), rel_tol=1e-12))
        self.assertEqual(calculo["frontier"], ["A", "B", "E"])

        markowitz = source[source.index("function markowitz(a,b,keysOverride){"):source.index("function drawMarkowitz", source.index("function markowitz(a,b,keysOverride){"))]
        draw = source[source.index("function drawMarkowitz(a,b){"):source.index("function initC", source.index("function drawMarkowitz(a,b){"))]
        self.assertIn("markowitzAmplio(keys,returns,first,days,n)", markowitz)
        self.assertIn("for(const plan of OPT_REBALANCE_PLANS)", markowitz)
        self.assertIn("metricOpt(w,returns,days,first,plan)", markowitz)
        self.assertIn("searchMethod:'multi-start'", markowitz)
        self.assertIn("result.basePoints.map(p=>p.downsideVol*100)", draw)
        self.assertIn("result.frontier.map(p=>p.downsideVol*100)", draw)
        self.assertIn("title:{text:'Volatilidad negativa anual'", draw)

    def test_optimo_separa_entrenamiento_y_validacion_con_ventanas_adaptativas(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function resultadoOptimizacion(){")
        fin = source.index("\nfunction serieCombinada", inicio)
        funciones = source[inicio:fin]
        script = (
            "const N=3651,TS=Array.from({length:N},(_,i)=>i*86400000);"
            "const OPT_BASE=['SPY','QQQ','BRK-A'],C={x:'',trainPct:70};"
            "const ser=k=>({s:k==='QQQ'?30:0});let llamados=[];"
            "const universoOptimizacion=(a,b)=>({keys:OPT_BASE,excluded:[],broad:false});"
            "const markowitz=(a,b,keys)=>{llamados.push([a,b]);return {keys:keys,best:{weights:[.4,.3,.3]}};};"
            "const cache={};"
            + funciones
            + "\nconst amplio=calcularOptimo(0,N-1);"
            + "const tres=calcularOptimo(N-1096,N-1);"
            + "const cinco=calcularOptimo(N-1826,N-1);"
            + "const uno=calcularOptimo(N-366,N-1);"
            + "console.log(JSON.stringify({llamados:llamados.length,amplio:amplio.short,"
            + "tres:tres.short,tresCorto:tres.shortSample,cinco:cinco.short,"
            + "uno:uno.short,train:tres.trainDays,test:tres.testDays,"
            + "validationFirst:tres.validationFirst,validationLast:tres.validationLast}));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, encoding="utf-8", check=True
        )
        ventana = json.loads(resultado.stdout)
        self.assertFalse(ventana["amplio"])
        self.assertFalse(ventana["tres"])
        self.assertTrue(ventana["tresCorto"])
        self.assertFalse(ventana["cinco"])
        self.assertTrue(ventana["uno"])
        self.assertEqual(ventana["llamados"], 3)
        self.assertGreaterEqual(ventana["train"], 2 * 365)
        self.assertGreaterEqual(ventana["test"], 0.5 * 365)
        self.assertIn("markowitz(window.first,window.trainLast,keys)", funciones)
        self.assertIn("short:trainDays<2*365.25||testDays<.5*365.25", funciones)

    def test_porcentaje_entrenamiento_modula_el_corte_sin_cambiar_el_rango(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function ventanaOptimizacion(a,b,series){")
        fin = source.index("\nfunction calcularOptimo", inicio)
        funcion = source[inicio:fin]
        script = (
            "const TS=Array.from({length:1001},(_,i)=>i*86400000);"
            "const C={trainPct:70};const N=TS.length;"
            "const series=[{s:0},{s:0},{s:0}];"
            + funcion
            + "\nconst set=p=>{C.trainPct=p;const r=ventanaOptimizacion(0,1000,series);return Math.round((r.trainLast-r.first)/(r.last-r.first)*100);};"
            + "console.log(JSON.stringify([set(70),set(80),set(60)]));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(resultado.stdout), [70, 80, 60])

    def test_comparativa_cabe_sin_scroll_vertical_interno(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn(".cmp>div:first-child{display:flex;flex-direction:column;overflow:hidden}", source)
        self.assertNotIn(".cmp>div:first-child{overflow-y:auto", source)
        self.assertIn("#ct th:not(:first-child),#ct td:not(:first-child){text-align:center;white-space:nowrap}", source)
        self.assertIn("#w td{text-align:right", source)
        inicio = source.index("function drawMarkowitz(a,b){")
        fin = source.index("function initC", inicio)
        draw = source[inicio:fin]
        self.assertIn("panel.getBoundingClientRect().bottom", draw)
        self.assertIn("Math.floor(bottom-top-10)", draw)
        self.assertNotIn("Math.min(420", draw)
        self.assertIn("flex:1 1 auto", source[source.index("#opt{"):source.index("#cch{")])

    def test_encabezados_centrados_y_ayuda_delta_sin_leyenda_larga(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("#ct th:not(:first-child){text-align:center}", source)
        self.assertNotIn('class="delta-help"', source)
        self.assertNotIn('id="deltaHint"', source)
        self.assertNotIn(".delta-help", source)
        self.assertNotIn(".delta-note", source)
        self.assertIn('<th class="delta-col">Δ</th>', source)
        self.assertIn("Distancia hasta máximo", source)
        self.assertNotIn("Negociado promedio 60 ruedas (M USD)", source)
        self.assertNotIn("Negociado promedio 60 ruedas", source)
        self.assertNotIn("Correlación vs.", source)
        self.assertNotIn("metric-target", source)
        self.assertIn("Eficiencia (retorno/riesgo)", source)
        self.assertIn("metric-highlight", source)
        self.assertIn("#w #ct tr.metric-highlight td{font-weight:700}", source)
        self.assertNotIn("Beta vs.", source)
        self.assertNotIn("metric-target", source)
        self.assertNotIn("max-height:38px;overflow:hidden", source)
        self.assertIn('<div id="cf" class="cmp-panel-meta"></div>', source)
        self.assertNotIn("cmp-meta-extra", source)
        self.assertNotIn('<div class="nt" id="cf">', source)
        self.assertIn("#w .cmp-meta{display:flex", source)
        self.assertNotIn('id="cd"', source)
        self.assertNotIn("Verde: mejor, amarillo: medio", source)

    def test_comparativa_muestra_metadatos_junto_a_cada_titulo_y_expande_graficos(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn('<div class="section-head"><h1>Comparativa</h1></div>', source)
        self.assertIn('<div class="cmp-meta cmp-panel-head"><h2>ESTADÍSTICOS:</h2><span id="cs" class="cmp-panel-meta"></span></div>', source)
        self.assertIn('<div class="opt-head cmp-meta"><h2>HISTÓRICO:</h2><div id="cf" class="cmp-panel-meta"></div></div>', source)
        self.assertIn("#w .cmp-meta{display:flex;flex-direction:row", source)
        self.assertIn("flex-wrap:wrap;white-space:normal;overflow:visible", source)
        self.assertIn("#w #cf{max-width:none;overflow:visible;white-space:normal", source)
        self.assertIn("#w #p2 .opt-head{justify-content:flex-start;gap:8px;flex-wrap:nowrap}", source)
        self.assertIn("min-height:0;overflow:visible;text-overflow:clip;white-space:normal", source)
        self.assertIn("flex-direction:row;flex-wrap:wrap;align-items:baseline;justify-content:flex-start;gap:3px 7px", source)
        self.assertIn("#w #p2 .cmp-panel-meta{font-size:10.5px;line-height:1.3}", source)
        self.assertIn("#w .opt-head{margin:16px 0 0!important}", source)
        self.assertIn("margin:{l:62,r:14,t:18,b:32}", source)
        self.assertIn("margin:{l:54,r:10,t:8,b:52}", source)
        inicio = source.index("function drawC(){")
        fin = source.index("function animarCartera", inicio)
        draw = source[inicio:fin]
        self.assertIn("Prueba '+(100-Number(C.trainPct))+'%: '", draw)
        self.assertIn("(st.dias/365.25).toFixed(1)+' años'", draw)
        self.assertNotIn("st.n+' ruedas'", draw)
        inicio = source.index("function drawMarkowitz(a,b){")
        fin = source.index("  const punto=(nombre,pesos,color,symbol,position)=>{", inicio)
        historic = source[inicio:fin]
        self.assertIn("formatoTramoComparativa(ventana.first,ventana.trainLast)", historic)
        self.assertIn("Rebalanceo: '+result.best.plan.label.toLowerCase()", historic)
        self.assertIn("sin tramo de entrenamiento ni frecuencia de rebalanceo", historic)
        self.assertIn("Óptimo no recalculado al aplicar Portafolio", historic)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to test comparison date ranges")
    def test_formato_tramo_comparativa_muestra_fechas_y_anios_sin_ruedas(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function formatoTramoComparativa(desde,hasta){")
        fin = source.index("function fm(", inicio)
        funcion = source[inicio:fin]
        script = (
            "const inicio=Date.UTC(1999,2,10),fin=Date.UTC(2018,7,3);"
            "const TS=Array.from({length:2094},(_,i)=>inicio+(fin-inicio)*i/2093);"
            "const PX={f:TS.map(x=>new Date(x).toISOString().slice(0,10))};"
            "const fd=i=>{const z=PX.f[i].split('-');return z[2]+'/'+z[1]+'/'+z[0].slice(-2);};"
            + funcion
            + ";console.log(formatoTramoComparativa(0,2093));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(resultado.stdout.strip(), "10/03/99 a 03/08/18 · 19.4 años")

    def test_distancia_hasta_maximo_mide_la_suba_necesaria_para_recuperar_el_pico(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricasSerie(o,inicio,fin){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funcion = source[inicio:fin]
        script = (
            "const w={S:50,Q:30,B:20};"
            "const PX={m:{SPY:{v:1},QQQ:{v:1},'BRK-A':{v:1}}};"
            "const prices={SPY:[100,110,100],QQQ:[100,110,100]};"
            "const TS=[Date.UTC(2024,0,1),Date.UTC(2024,0,2),Date.UTC(2024,0,3)];"
            "const get=k=>({s:0,p:prices[k]});"
            "const mean=x=>x.reduce((s,v)=>s+v,0)/x.length;"
            "const sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            + funcion
            + ";console.log(JSON.stringify(stats(['SPY','QQQ'],0,2,'SPY').res));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(valores["SPY"]["dist"], 10.0, abs_tol=1e-9))
        self.assertTrue(math.isclose(valores["SPY"]["mdd"], -9.0909090909, abs_tol=1e-8))

    def test_composicion_de_carteras_y_redondeo_suman_cien(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertNotIn('<table id="allocTable"></table>', source)
        self.assertIn('<table id="ct"></table>', source)
        self.assertIn("function renderEstadisticos(result,st)", source)
        self.assertIn("const base=Number(C.trainPct)===0?['CG','EQ','SPY','QQQ','BRK-A']:['OPT','CG','EQ','SPY','QQQ','BRK-A'];", source)
        self.assertNotIn("COMPOSICIÓN (%)", source)
        self.assertIn('<div class="cmp-meta cmp-panel-head"><h2>ESTADÍSTICOS:</h2>', source)
        self.assertNotIn("' pp'", source)
        self.assertIn("+(da-db)+'%'", source)
        self.assertIn("function serieCombinada(weights,keys,first,last,plan)", source)
        self.assertIn("searchMethod:'multi-start'", source)
        self.assertNotIn("Equilibrado", source)
        self.assertIn("Óptimo no disponible:", source)
        self.assertIn("Rebalanceo:", source)
        self.assertIn("result.best.plan.label", source)
        inicio = source.index("function repartirPorcentaje(pesos){")
        fin = source.index("\nfunction renderEstadisticos", inicio)
        funcion = source[inicio:fin]
        script = funcion + ";console.log(JSON.stringify([repartirPorcentaje([1/3,1/3,1/3]),repartirPorcentaje([.62,.22,.16]),repartirPorcentaje([0,1,0])]));"
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores[0], [34,33,33])
        self.assertEqual(valores[1], [62,22,16])
        self.assertEqual(valores[2], [0,100,0])
        self.assertTrue(all(sum(v)==100 for v in valores))

    def test_serie_sintetica_compone_los_activos_sin_rebalanceo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function serieCombinada(weights,keys,first,last,plan){")
        fin = source.index("\nfunction obtenerSerieOpt", inicio)
        funcion = source[inicio:fin]
        script = (
            "const N=3,MO=[1,1,1],YM=[24312,24312,24312],WK=[1,1,1],C={fee:0};"
            "const data={SPY:{s:0,p:[100,110,121],netDividend:true},QQQ:{s:0,p:[100,100,100],netDividend:true}};"
            "const ser=k=>data[k];let REBALANCE_PLAN={kind:'none'};"
            + funcion
            + ";const a=serieCombinada([.5,.5],['SPY','QQQ'],0,2,{kind:'none'});"
            + "console.log(JSON.stringify(Array.from(a.p)));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(valores[0],100,abs_tol=1e-9))
        self.assertTrue(math.isclose(valores[1],105,abs_tol=1e-9))
        self.assertTrue(math.isclose(valores[2],110.5,abs_tol=1e-9))

    def test_periodo_1d_usa_las_dos_ultimas_ruedas_y_periodos_se_anclan_al_ultimo_cierre(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function aplicarPeriodo(periodo,redraw=true){")
        fin = source.index("\nfunction aplicarFechas", inicio)
        funcion = source[inicio:fin]
        self.assertIn("cb=N-1;", funcion)
        self.assertIn("periodo==='1d')ca=Math.max(0,N-2", funcion)
        self.assertIn("new Date(PX.f[N-1]+'T00:00:00Z')", funcion)
        self.assertIn("seriesBaseSeleccionadas()", funcion)
        self.assertIn("function clavesBaseSeleccionadas()", source)
        self.assertNotIn("selK()", funcion)
        self.assertNotIn("if(cb-ca<1)return;", funcion)
        self.assertNotIn("delete cache.CG;delete cache.OPT;delete cache.markowitz;", funcion)
        self.assertIn("cache.claveCG", source)
        self.assertIn("cache.claveOpt", source)

    def test_cambiar_1d_a_1s_refresca_desde_fechas_ancladas_al_ultimo_cierre(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function aplicarPeriodo(periodo,redraw=true){")
        fin = source.index("\nfunction aplicarFechas", inicio)
        funcion = source[inicio:fin]
        script = (
            "const N=40,PX={f:Array.from({length:N},(_,i)=>{const d=new Date(Date.UTC(2026,0,1+i));return d.toISOString().slice(0,10);})};"
            "const OB=['CG','SPY','QQQ','BRK-A'],OPT_BASE=['SPY','QQQ','BRK-A'];"
            "let ca=0,cb=N-1,cmpOK=true,redraws=[];"
            "const C={chk:{CG:1,SPY:1,QQQ:1,'BRK-A':1},x:'',dA:'CG',dB:'SPY',period:'all',from:'',to:''};"
            "const cache={};const ser=k=>({s:0,p:Array(N).fill(100)});"
            "const idx=(a,b)=>[PX.f.indexOf(a),PX.f.indexOf(b)];"
            "const syncPeriodControls=()=>{};const drawC=()=>redraws.push({ca,cb,period:C.period,from:C.from,to:C.to});"
            + source[source.index("function clavesBaseSeleccionadas(){"):source.index("\nfunction aplicarPeriodo",source.index("function clavesBaseSeleccionadas(){"))]
            + "\n" + funcion
            + ";aplicarPeriodo('1d');aplicarPeriodo('1w');"
            + "console.log(JSON.stringify({ca,cb,period:C.period,from:C.from,to:C.to,redraws}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["period"], "1w")
        self.assertEqual(valores["cb"], 39)
        self.assertEqual(valores["from"], valores["redraws"][-1]["from"])
        self.assertEqual(len(valores["redraws"]), 2)
        self.assertLess(valores["ca"], valores["cb"])
        self.assertNotEqual(valores["redraws"][0]["from"], valores["redraws"][1]["from"])
        draw_inicio = source.index("function drawC(){")
        draw_fin = source.index("\nfunction animarCartera", draw_inicio)
        draw = source[draw_inicio:draw_fin]
        self.assertIn("const solicitado=C.from&&C.to?idx(C.from,C.to):[ca,cb];", draw)
        self.assertIn("chartRenderQueue=chartRenderQueue.catch(()=>{}).then", draw)
        self.assertIn("const version=++chartRenderVersion;busy=true;", draw)
        self.assertIn("function reactOpt(traces,layout,options=cfg)", source)

    def test_metricas_no_aplicables_se_muestran_como_guion_y_no_como_cero(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricasSerie(o,inicio,fin){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funcion = source[inicio:fin]
        script = (
            "const prices={SPY:[100,101],QQQ:[100,99],'BRK-A':[100,100.5]};"
            "const TS=[Date.UTC(2026,0,1),Date.UTC(2026,0,2)];"
            "const get=k=>({s:0,p:prices[k]});"
            "const mean=x=>x.reduce((s,v)=>s+v,0)/x.length;"
            "const sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            + funcion
            + ";const corto=stats(['SPY','QQQ','BRK-A'],0,1,'SPY');console.log(JSON.stringify(corto.res));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertAlmostEqual(valores["SPY"]["tot"], 1.0, places=9)
        for key in ("ann", "dsd", "mdd", "dist", "rr"):
            self.assertIsNone(valores["SPY"][key])
            self.assertIsNone(valores["QQQ"][key])
        fm_inicio = source.index("function fm(")
        fm_fin = source.index("\nfunction selK", fm_inicio)
        fm = source[fm_inicio:fm_fin]
        formatted = subprocess.run(["node", "-e", "const fmtN=(v,d)=>String(v);"+fm + ";console.log(JSON.stringify([fm(NaN,0,'%'),fm(null,0,'%'),fm(0,0,'%')]));"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(formatted.stdout), ["-","-","0%"])
        self.assertNotIn("'n/d'", source)
        self.assertIn("pesos[tipo]===null?'-':", source)
        self.assertIn("da===null||db===null?'-':", source)
        weekly_script = (
            "let prices={SPY:[100,101,99,100,102,101],QQQ:[100,99,101,102,100,103],'BRK-A':[100,100.5,100.2,100.8,101,102]};"
            "let TS=Array.from({length:6},(_,i)=>Date.UTC(2026,0,1+i));"
            "const get=k=>({s:0,p:prices[k]});"
            "const mean=x=>x.reduce((s,v)=>s+v,0)/x.length;"
            "const sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            + funcion
            + ";console.log(JSON.stringify(stats(['SPY','QQQ','BRK-A'],0,5,'SPY').res));"
        )
        weekly = subprocess.run(["node", "-e", weekly_script], capture_output=True, text=True, check=True)
        weekly_values = json.loads(weekly.stdout)
        self.assertIsNotNone(weekly_values["SPY"]["mdd"])
        self.assertIsNotNone(weekly_values["SPY"]["dist"])
        self.assertIsNone(weekly_values["SPY"]["dsd"])
        self.assertNotIn("cor", weekly_values["SPY"])

    def test_todos_los_rangos_secuencia_completa_y_limites_por_cobertura(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function clavesBaseSeleccionadas(){")
        fin = source.index("\nfunction aplicarPeriodo", inicio)
        cobertura = source[inicio:fin]
        inicio = fin + 1
        fin = source.index("\nfunction limpiarGraficoComparativa", inicio)
        funciones = source[inicio:fin]
        script = (
            "const N=6200,desde=Date.UTC(2000,0,1);"
            "const PX={f:Array.from({length:N},(_,i)=>new Date(desde+i*86400000).toISOString().slice(0,10))};"
            "const TS=PX.f.map(s=>Date.parse(s+'T00:00:00Z'));"
            "const OB=['CG','SPY','QQQ','BRK-A'],OPT_BASE=['SPY','QQQ','BRK-A'];"
            "let ca=0,cb=N-1,cmpOK=true;"
            "const C={chk:{CG:1,SPY:1,QQQ:1,'BRK-A':1},x:'',dA:'CG',dB:'SPY',period:'all',from:'',to:''};"
            "const starts={SPY:10,QQQ:100,'BRK-A':300,MELI:500};"
            "const ser=k=>({s:starts[k]??0,p:Array(N).fill(100)});"
            "const cache={},syncPeriodControls=()=>{},drawC=()=>{};"
            + cobertura + "\n" + funciones
            + "\nconst periodos=['1d','1w','1m','3m','6m','ytd','1y','3y','5y','10y','all'];"
            + "const estados=[];for(const p of periodos){aplicarPeriodo(p,false);estados.push({p,ca,cb,from:C.from,to:C.to});}"
            + "for(const p of periodos.slice().reverse())aplicarPeriodo(p,false);"
            + "const todosSinOtro=estados[10].ca;"
            + "C.x='MELI';C.dB='MELI';aplicarPeriodo('all',false);"
            + "console.log(JSON.stringify({estados,todosSinOtro,todosConOtro:ca,cb,from:C.from,to:C.to}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual([x["p"] for x in valores["estados"]], ["1d","1w","1m","3m","6m","ytd","1y","3y","5y","10y","all"])
        for estado in valores["estados"]:
            self.assertLess(estado["ca"], estado["cb"])
            self.assertEqual(estado["cb"], 6199)
            self.assertTrue(estado["from"])
            self.assertTrue(estado["to"])
        self.assertEqual(valores["todosSinOtro"], 300)
        self.assertEqual(valores["todosConOtro"], 500)
        self.assertEqual(valores["cb"], 6199)


    def test_comparativa_mide_metricas_en_prueba_y_grafica_dos_bases(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricasSerie(o,inicio,fin){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funciones = source[inicio:fin]
        script = (
            "const N=80,TS=Array.from({length:N},(_,i)=>Date.UTC(2000,0,1+i));"
            "const make=(s,rate)=>{const p=Array(N).fill(NaN);let v=100;for(let i=s;i<N;i++){p[i]=v;v*=1+rate;}return {s,p};};"
            "const data={SPY:make(0,.001),QQQ:make(0,.002),'BRK-A':make(5,.0008),CG:make(40,.0012),OPT:make(45,.0015)};"
            "const get=k=>data[k]||null;const sd=x=>{const m=x.reduce((s,v)=>s+v,0)/x.length;return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            + funciones
            + "\nconst r=stats(['OPT','CG','SPY','QQQ','BRK-A'],0,N-1,'SPY');"
            + "console.log(JSON.stringify({a2:r.a2,n:r.n,spy:r.res.SPY.start,cg:r.res.CG.start,opt:r.res.OPT.start,"
            + "spyTot:r.res.SPY.tot,cgTot:r.res.CG.tot,optTot:r.res.OPT.tot}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["a2"], 45)
        self.assertEqual(valores["spy"], 45)
        self.assertEqual(valores["cg"], 45)
        self.assertEqual(valores["opt"], 45)
        self.assertTrue(all(math.isfinite(valores[k]) for k in ("spyTot", "cgTot", "optTot")))
        draw_inicio = source.index("function drawC(){")
        draw_fin = source.index("\nfunction animarCartera", draw_inicio)
        draw = source[draw_inicio:draw_fin]
        self.assertIn("const inicioSerie=Math.max(ca,o.s),baseIdx=mostrarCorte?Math.max(splitIdx,o.s):inicioSerie,b0=o.p[baseIdx]", draw)
        self.assertIn("for(let i=inicioSerie;i<=cb;i++)", draw)
        self.assertIn("const mostrarCorte=Number(C.trainPct)>0&&Number.isInteger(splitIdx)&&", draw)
        self.assertIn("x0:PX.f[splitIdx],x1:PX.f[splitIdx]", draw)
        self.assertIn("...(mostrarCorte?[{type:'line'", draw)
        self.assertIn("const esPrueba=!!(mostrarCorte&&resultado&&!resultado.short", draw)
        self.assertIn("'Prueba '+(100-Number(C.trainPct))+'%: '", draw)
        self.assertIn("y0:baseNivel,y1:baseNivel", draw)
        self.assertNotIn("arrowhead:", draw)
        self.assertNotIn("Datos de entrenamiento", draw)
        self.assertNotIn("Datos de prueba", draw)


    def test_todas_las_combinaciones_de_activos_y_delta_actualizan_estadisticos(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricasSerie(o,inicio,fin){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funciones = source[inicio:fin]
        inicio_p = source.index("function repartirPorcentaje(pesos){")
        fin_p = source.index("\nfunction renderEstadisticos", inicio_p)
        reparto = source[inicio_p:fin_p]
        inicio_r = source.index("function renderEstadisticos(result,st){")
        fin_r = source.index("\nfunction reactOpt", inicio_r)
        render = source[inicio_r:fin_r]
        inicio_s = source.index("function selK(){")
        fin_s = source.index("\nfunction metricasSerie", inicio_s)
        seleccion = source[inicio_s:fin_s]
        script = (
            "const N=90,TS=Array.from({length:N},(_,i)=>Date.UTC(2020,0,1+i));"
            "const make=(s,r)=>{const p=Array(N).fill(NaN);let v=100;for(let i=s;i<N;i++){p[i]=v;v*=1+r+(i%7)*.00001;}return {s,p};};"
            "const data={SPY:make(0,.001),QQQ:make(0,.0015),'BRK-A':make(4,.0008),IWM:make(8,.002),CG:make(45,.0011),OPT:make(50,.0013)};"
            "const get=k=>data[k]||null;const sd=x=>{const m=x.reduce((s,v)=>s+v,0)/x.length;return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            "const OPT_BASE=['SPY','QQQ','BRK-A'],OPT_LABELS={SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'};"
            "const OB=['CG','SPY','QQQ','BRK-A'],C={chk:{},x:'',dA:'CG',dB:'OPT'};let ca=0,cb=N-1;"
            "const w={S:50,Q:30,B:20},table={innerHTML:''},$=()=>table;"
            "const colK=k=>k,nmK=k=>k,fmtN=(v,d)=>Number(v).toFixed(d),fm=(v,d,u)=>Number.isFinite(v)?Number(v).toFixed(d)+(u||''):'-';"
            "const colorDelta=()=>'#eee';"
            + seleccion + "\n" + funciones + "\n" + reparto + "\n" + render
            + "\nlet probadas=0;"
            + "for(let mask=0;mask<32;mask++){for(const x of ['', 'IWM']){C.x=x;"
            + "C.chk={CG:!!(mask&1),OPT:!!(mask&2),SPY:!!(mask&4),QQQ:!!(mask&8),'BRK-A':!!(mask&16)};"
            + "const deltaOptions=['','OPT','CG','SPY','QQQ','BRK-A'].concat(x?[x]:[]);for(const da of deltaOptions)for(const db of deltaOptions){C.dA=da;C.dB=db;"
            + "const keys=['OPT','CG','SPY','QQQ','BRK-A'].concat(C.x?[C.x]:[]);"
            + "const st=stats(keys,0,N-1,db||da);if(!st)throw new Error('stats sin datos '+mask+' '+da+' '+db+' '+x);"
            + "const result={short:false,keys:OPT_BASE.concat(x?[x]:[]),best:{weights:x?[.4,.3,.15,.05]:[.4,.35,.25]}};"
            + "const sel=selK();if(sel.some(k=>!C.chk[k]))throw new Error('selector no respeta visibilidad');renderEstadisticos(result,st);"
            + "if(!table.innerHTML.includes('Eficiencia (retorno/riesgo)')||table.innerHTML.includes('metric-target')||table.innerHTML.includes('background-color')||table.innerHTML.includes('Correlación'))throw new Error('tabla incompleta o fila objetivo destacada');"
            + "if(da&&db&&!table.innerHTML.includes('delta-col'))throw new Error('falta columna diferencial');"
            + "if((!da||!db)&&table.innerHTML.includes('delta-col'))throw new Error('diferencial no se apagó');probadas++;"
            + "}}}"
            + "console.log(JSON.stringify({probadas,ultimo:table.innerHTML.length}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["probadas"], 32 * (6 * 6 + 7 * 7))

    def test_cache_de_comparativa_no_reoptimiza_por_cambios_de_presentacion(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function resultadoOptimizacion(){")
        fin = source.index("\nfunction ventanaOptimizacion", inicio)
        resultado_opt = source[inicio:fin]
        inicio = source.index("function obtenerSerieOpt(){")
        fin = source.index("\nfunction get(k){", inicio)
        obtener_opt = source[inicio:fin]
        get_fn = source[source.index("function get(k){"):source.index("\nconst mean=", source.index("function get(k){"))]
        script = (
            "let ca=0,cb=99,w={S:50,Q:30,B:20},C={x:'',fee:.1815,dA:'CG',dB:'SPY'},cache={};"
            "let llamadasCartera=0,llamadasOptimo=0;const cart=()=>{llamadasCartera++;return {s:0}};"
            "const calcularOptimo=()=>{llamadasOptimo++;return {keys:['SPY'],best:{weights:[1]},validationFirst:20,validationLast:99}};"
            "const serieCombinada=()=>({s:20});const ser=k=>({s:0});"
            + resultado_opt + "\n" + obtener_opt + "\n" + get_fn
            + "\nget('CG');get('CG');C.dA='QQQ';C.dB='BRK-A';get('CG');"
            + "get('OPT');get('OPT');C.dB='OPT';get('OPT');C.x='MELI';get('OPT');"
            + "ca=10;get('CG');get('OPT');"
            + "console.log(JSON.stringify({llamadasCartera,llamadasOptimo}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["llamadasCartera"], 2)
        self.assertEqual(valores["llamadasOptimo"], 3)

    def test_fechas_desde_hasta_se_muestran_y_parsean_dd_mm_aa(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn('id="dateFromText"', source)
        self.assertIn('id="dateToText"', source)
        self.assertIn('placeholder="dd/mm/aa"', source)
        self.assertIn('class="calendar-button"', source)
        self.assertIn("gap:14px", source[source.index(".date-controls{"):source.index(".date-controls label")])
        inicio = source.index("function fechaDMYtoISO(valor){")
        fin = source.index("\nfunction syncPeriodControls", inicio)
        funciones = source[inicio:fin]
        script = funciones + ";console.log(JSON.stringify({fechas:['01/12/2026','29/02/2024','31/02/2024','1/2/2026','01/12/99'].map(fechaDMYtoISO),display:fechaISOtoDMY('2026-12-01')}));"
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["fechas"], ["2026-12-01","2024-02-29",None,"2026-02-01","1999-12-01"])
        self.assertEqual(valores["display"], "01/12/26")

    def test_controles_de_periodo_y_escala_logaritmica_persistente(self):
        source = open(app.__file__, encoding="utf-8").read()
        for periodo in ("1d", "1w", "1m", "3m", "6m", "ytd", "1y", "3y", "5y", "10y", "all"):
            self.assertIn('data-period="'+periodo+'"', source)
        self.assertIn('data-period="ytd">Año', source)
        self.assertIn("else if(periodo==='1d')ca=Math.max(0,N-2", source)
        self.assertIn("cb=N-1;", source)
        self.assertIn("new Date(PX.f[N-1]+'T00:00:00Z')", source)
        self.assertNotIn('data-period="ytd">YTD', source)
        self.assertIn("function aplicarPeriodo(periodo,redraw=true){", source)
        self.assertIn("if(periodo==='all')", source)
        self.assertIn("lgx=!!sv.lgx", source)
        self.assertIn("Object.assign({},C,{lgx:lgx})", source)
        self.assertNotIn('id="fee"', source)
        self.assertNotIn('id="rebalance"', source)
        self.assertNotIn('id="drift"', source)
        self.assertNotIn("oninput=actualizarFriccion", source)
        self.assertIn("const plan={kind:'months',months:12,label:'Anual'}", source)
        self.assertIn("const fee=Math.max(0,Math.min(5,Number(C.fee)||0))/100,v=W.slice();", source)
        self.assertIn("for(let i=desde+1;i<=hasta;i++)", source)
        self.assertIn("const solicitado=C.from&&C.to?idx(C.from,C.to):[ca,cb];", source)
        self.assertIn('id="dateFrom"', source)
        self.assertIn('id="dateTo"', source)
        self.assertIn("fee:.1815", source)
        self.assertNotIn("rangeslider:{", source)
        self.assertNotIn("rangeselector:{", source)

    def test_resultado_operativo_se_integra_en_sankey_y_margen_en_titulo(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertNotIn('id="brkSummary"', source)
        self.assertIn('id="brkFinTitle">Resultados de Berkshire Hathaway<span id="brkFinMargin"', source)
        self.assertIn("BF.periodo+' versus '+BF.comparacion+' · importes en miles de millones de USD · '", source)
        self.assertIn("textContent=': margen operativo (actual '+", source)
        self.assertIn("margenActual=BF.actual.ingresos>0?BF.operativo/BF.actual.ingresos*100:null", source)
        self.assertIn("margenAnterior=BF.anterior.ingresos>0?operativoAnterior/BF.anterior.ingresos*100:null", source)
        self.assertIn("const operating=addNode('Resultado operativo',BF.operativo,operativoAnterior,'#27966d',.36,.75)", source)
        self.assertIn("'Resultado antes de participadas':'Resultado antes de<br>participadas'", source)
        self.assertIn("'Resultado antes de impuestos':'Resultado antes de<br>impuestos'", source)
        self.assertIn("flow.clientHeight||Math.max(320,window.innerHeight-180)", source)
        self.assertIn("pad:compacto?10:14", source)
        self.assertIn("size:compacto?10:12", source)
        self.assertIn("textContent='informe oficial'", source)
        self.assertNotIn("detalleMargen", source)
        self.assertIn("labels.push('<b>'+(nombresGrafico[label]||label)+'</b><br>'+fmtG(current)+'<br>'+fmtPct(current,prior))", source)
        self.assertIn("arrangement:'fixed'", source)
        self.assertIn("x:nodeX,y:nodeY", source)
        self.assertIn("segmentos_no_negativos", source)

    def test_historial_comparativo_usa_base_100_y_dos_series_de_origen(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function drawC(){")
        fin = source.index("\nfunction animarCartera", inicio)
        draw = source[inicio:fin]
        self.assertIn("const inicioSerie=Math.max(ca,o.s),baseIdx=mostrarCorte?Math.max(splitIdx,o.s):inicioSerie,b0=o.p[baseIdx]", draw)
        self.assertIn("for(let i=inicioSerie;i<=cb;i++)", draw)
        self.assertIn("const mostrarCorte=Number(C.trainPct)>0&&Number.isInteger(splitIdx)&&", draw)
        self.assertIn("validationFirst:window.trainLast,validationLast:window.last", source)
        self.assertIn("const valor=100*actual/b0;y[i]=valor;", draw)
        self.assertIn("const baseNivel=100;", draw)
        self.assertIn("Math.log10(Math.max(Number.MIN_VALUE,lo/1.04))", draw)
        self.assertIn("title:{text:'Valor de 100 invertidos'", draw)
        self.assertIn("range:rg,ticksuffix:''", draw)
        self.assertIn("x0:PX.f[splitIdx],x1:PX.f[splitIdx]", draw)
        self.assertIn("...(mostrarCorte?[{type:'line'", draw)
        self.assertIn("const esPrueba=!!(mostrarCorte&&resultado&&!resultado.short", draw)
        self.assertIn("'Prueba '+(100-Number(C.trainPct))+'%: '", draw)
        self.assertIn("y0:baseNivel,y1:baseNivel", draw)
        self.assertIn("annotations:annotations", draw)
        self.assertIn("if(i>=ca&&i<=cb)", draw)
        self.assertNotIn("arrowhead:", draw)
        self.assertNotIn("const yEtiqueta", draw)
        self.assertNotIn("Datos de entrenamiento", draw)
        self.assertNotIn("Datos de prueba", draw)
        self.assertIn("margin:{l:62,r:14,t:18,b:32}", draw)
        self.assertIn("if(!Number.isFinite(lo)||!Number.isFinite(hi))", draw)
        self.assertNotIn("Datos de entrenamiento", draw)
        self.assertNotIn("Datos de prueba", draw)
        self.assertIn("showlegend:false", draw)
        self.assertNotIn("hiddenChartSeries", source)
        self.assertNotIn("plotly_legendclick", draw)
        self.assertNotIn("(actual/b0-1)*100", draw)


    def test_nota_y_corte_muestran_porcentaje_de_entrenamiento_configurable(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("Entrenamiento '+trainPct+'%'+(tramo?': '+tramo:'')", source)
        self.assertIn("Rebalanceo: '+result.best.plan.label.toLowerCase()", source)
        self.assertIn("formatoTramoComparativa(ventana.first,ventana.trainLast)", source)
        self.assertIn("sin tramo de entrenamiento ni frecuencia de rebalanceo", source)
        self.assertNotIn("no es una regla universal", source)
        self.assertIn("trainPct:70", source)
        self.assertIn('id="trainPct"', source)
        self.assertIn("Math.floor((last-first)*trainPct/100)", source)
        self.assertIn("if(Number(C.trainPct)===0)", source)
        self.assertIn("if(trainPct===0)return null", source)
        self.assertIn("0%", source)
        self.assertIn("Entrenamiento 0%: optimización desactivada", source)


    def test_selector_unico_controla_series_y_diferencial_independiente(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function drawC(){")
        fin = source.index("\nfunction animarCartera", inicio)
        draw = source[inicio:fin]
        self.assertIn("showlegend:false", draw)
        self.assertNotIn("plotly_legendclick", draw)
        self.assertNotIn("hiddenChartSeries", source)
        self.assertIn("const disponibles=Number(C.trainPct)===0?['CG','EQ','SPY','QQQ','BRK-A']:['CG','OPT','EQ','SPY','QQQ','BRK-A']", source)
        self.assertIn("const renderSelector=()=>", source)
        self.assertIn("if(sv&&sv.chk&&!Object.prototype.hasOwnProperty.call(sv.chk,'OPT'))C.chk.OPT=1", source)
        self.assertIn("dA:'CG',dB:'OPT'", source)
        self.assertIn("const ex=OTHER_ETFS.filter(k=>Object.prototype.hasOwnProperty.call(PX.a,k)).sort();", source)
        self.assertIn("deltaKeys=['OPT'].concat(OB,C.x&&C.x!==TODOS_ETF?[C.x]:[])", source)
        self.assertIn("const diferencial=!!(C.dA&&C.dB)", source)

    def test_estadisticos_no_rompen_el_historico_con_un_solo_cierre_comun(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricasSerie(o,inicio,fin){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funciones = source[inicio:fin]
        script = (
            "const TS=[Date.UTC(2026,0,1)];"
            "const data={SPY:{s:0,p:[100]},QQQ:{s:0,p:[100]},'BRK-A':{s:0,p:[100]}};"
            "const get=k=>data[k]||null;"
            + funciones
            + ";const r=stats(['OPT','CG','SPY','QQQ','BRK-A'],0,0,'SPY');"
            + "console.log(JSON.stringify(r));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertIsNotNone(valores)
        self.assertEqual(valores["a2"], 0)
        self.assertEqual(valores["n"], 0)
        self.assertEqual(valores["res"]["SPY"], None)
        self.assertEqual(valores["res"]["OPT"], None)

    def test_actualizacion_tiene_segundo_intento_diario(self):
        workflow = open(os.path.join(os.path.dirname(app.__file__), ".github/workflows/actualizar.yml"), encoding="utf-8").read()
        self.assertIn('cron: "30 21 * * *"', workflow)
        self.assertIn('cron: "30 23 * * *"', workflow)
        self.assertIn('EVENT_SCHEDULE: ${{ github.event.schedule || \'\' }}', workflow)
        self.assertIn('time(18, 30)', workflow)
        self.assertIn('re.match(r"', workflow)
        self.assertIn('salida.write(f"skip=', workflow)
        self.assertIn("steps.gate.outputs.skip != 'true'", workflow)
        self.assertIn("- .github/refresh-now", workflow)
        self.assertIn("contains(github.event.head_commit.message, 'Forzar refresco excepcional')", workflow)
        self.assertIn("git rm -q --ignore-unmatch .github/refresh-now", workflow)
        self.assertIn("pdfplumber", workflow)
        self.assertIn("git add docs/index.html data/ultima_publicacion.json data/sp500_forward_eps_full.csv data/sp500_dias_chequeados.csv", workflow)

    def test_comparativa_respeta_el_ocultamiento_de_solapas(self):
        html = app.renderizar_payload(app.leer_cache())
        reglas_p2 = re.findall(r"#w #p2\s*\{([^}]*)\}", html)

        self.assertTrue(reglas_p2)
        self.assertFalse(any(re.search(r"\bdisplay\s*:\s*[^;]+!important", regla) for regla in reglas_p2))

    def test_diseno_general_mas_legible_en_las_seis_solapas(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("--accent:#A100FF", source)
        self.assertIn("--font-display:\"Source Serif 4\"", source)
        self.assertIn("columns:2", source)
        self.assertIn("prefers-reduced-motion:reduce", source)
        self.assertIn("lang=\"es-AR\"", source)
        self.assertIn('property="og:type"', source)
        self.assertIn('role="tablist"', source)
        self.assertIn('role="tabpanel"', source)
        self.assertIn("Saltar al contenido", source)
        self.assertIn('href="favicon.svg?v=20261205"', source)
        self.assertIn('class="fin-splash is-loading"', source)
        self.assertIn('<div id="w" class="app-preparing">', source)
        self.assertIn("#w.app-preparing>.nav,#w.app-preparing>.pages{visibility:hidden}", source)
        self.assertIn("if(app)app.classList.remove('app-preparing');", source)
        self.assertIn('id="finSplash"', source)
        self.assertIn('id="finSplashQuote"></blockquote>', source)
        self.assertIn('id="finSplashSource"></div>', source)
        self.assertIn("#w .fin-splash.is-loading", source)
        self.assertIn("#w .fin-splash{overflow:hidden}", source)
        self.assertIn("@media(max-width:1450px),(max-height:850px)", source)
        self.assertIn("grid-template-rows:repeat(4,minmax(0,1fr))", source)
        self.assertIn("if(bienvenida)bienvenida.classList.remove('is-loading');", source)
        self.assertIn('aria-label="Secciones de Inversión Racional" inert', source)
        self.assertIn('<main class="pages" inert>', source)
        self.assertIn("if(nav)nav.removeAttribute('inert');", source)
        self.assertIn("if(paginas)paginas.removeAttribute('inert');", source)
        self.assertIn("@keyframes ir-view-enter", source)
        self.assertIn("let vistaInicializada=false;", source)
        self.assertIn("classList.add('view-enter')", source)
        self.assertNotIn("Traducción al español", source)
        citas = app.leer_citas_buffett()
        self.assertGreaterEqual(len(citas), 35)
        self.assertTrue(any(c["year"] == 2025 and "nov1025.pdf" in c["url"] for c in citas))
        self.assertTrue(any(c["year"] == 2026 and "sep1826.pdf" in c["url"] for c in citas))
        self.assertTrue(any(c["year"] == 2026 and "nov1626.pdf" in c["url"] for c in citas))
        self.assertIn("INVERSIÓN RACIONAL", source)
        self.assertLess(source.index('<section id="p5"'), source.index('<section id="p3"'))
        self.assertNotIn("Sin afiliación con Accenture", source)
        self.assertIn("grid-template-columns:188px minmax(0,1fr)", source)
        self.assertIn("background:#09080F", source)
        inicio_css = source.index("/* Bloquear cualquier desplazamiento mientras se muestra la bienvenida. */")
        fin_css = source.index("@media(max-height:850px)", inicio_css)
        css_bienvenida = source[inicio_css:fin_css]
        self.assertIn("overflow:hidden!important", css_bienvenida)
        self.assertIn("html:has(#w .fin-splash:not(.is-hidden))", css_bienvenida)
        self.assertIn('<button class="brand" type="button"', source)
        self.assertIn('aria-label="Recargar Inversión racional"', source)
        self.assertIn("window.location.reload()", source)
        self.assertIn("media/warren-buffett.webp?v=20261205", source)
        self.assertIn("finSplash", source)
        self.assertIn("Pausar lectura", source)
        self.assertIn("Ingresar ahora", source)
        self.assertNotIn("setTimeout(reproducirSonidoInicio,180)", source)
        self.assertIn("new Audio('/InversionRacional/sounds/cash-register.mp3')", source)
        self.assertIn("sonidoInicioPendiente", source)
        self.assertIn("iniciarCuentaInicio();", source)
        self.assertIn("window.addEventListener('pointerdown',gestionarGestoSonidoInicio", source)
        self.assertIn("window.addEventListener('keydown',gestionarGestoSonidoInicio", source)
        self.assertIn("CITAS_BUFFETT=__BUFFETT_QUOTES__", source)
        self.assertIn("ir_buffett_citas_v1", source)
        self.assertNotIn("AudioContext", source)
        self.assertNotIn("reproducirClink", source)
        self.assertNotIn("PORTFOLIO LAB", source)
        self.assertIn('nav-heading">Global', source)
        self.assertIn('nav-heading">S&amp;P 500', source)
        self.assertIn('nav-heading">Berkshire<br>Hathaway', source)
        self.assertLess(source.index('nav-heading">S&amp;P 500'), source.index('id="nav5"'))
        self.assertIn('id="p6" class="view"', source)
        self.assertIn("6:'ganancias'", source)
        self.assertIn("botonesPestana.length-1", source)
        self.assertIn("nav-bottom", source)
        self.assertIn('id="restore"', source)
        self.assertIn('id="applyOpt"', source)
        self.assertIn('id="spy100"', source)
        self.assertIn('id="qqq100"', source)
        self.assertIn('id="brk100"', source)
        self.assertIn("preset-selected", source)
        self.assertIn("aria-pressed", source)
        self.assertIn("cg_preset_activo_v1", source)
        self.assertIn("marcarPreset('applyOpt')", source)
        self.assertIn("marcarPreset('restore')", source)
        self.assertIn("marcarPreset('spy100')", source)
        self.assertIn("marcarPreset('qqq100')", source)
        self.assertIn("marcarPreset('brk100')", source)
        self.assertIn("marcarPreset('es')", source)
        self.assertNotIn('id="eq"', source)
        self.assertLess(source.index('id="nav5"'), source.index('id="nav4"'))
        self.assertIn("turnover=v.reduce", source)
        self.assertIn("animarCartera();", source)
        self.assertIn('df.columns = raw.iloc[h].astype(str).str.strip()\n    requeridas =', source)
        self.assertIn('amount = float(percent.group(1).replace(",", ""))\n            price =', source)
        self.assertIn("grid-template-rows:repeat(3,minmax(0,1fr))", source)
        self.assertIn("position:sticky;top:0;z-index:100", source)
        self.assertNotIn("dec0126.pdf", source)
        self.assertNotIn("archivo histórico", source.lower())
        self.assertIn("function cart(){  // rebalanceo anual fijo, descontando compras y ventas", source)
        self.assertIn("function renderEstadisticos(result,st)", source)
        self.assertIn("function serieCombinada(weights,keys,first,last,plan)", source)
        self.assertIn("searchMethod:'multi-start'", source)
        self.assertIn("function repartirPorcentaje(pesos)", source)
        self.assertIn("stats(statsKeys,ca,cb,ref,clavesBaseSeleccionadas())", source)
        self.assertNotIn("oninput=actualizarFriccion", source)
        self.assertIn("transactionCostInitialPct", source)
        self.assertNotIn("Regla automática:", source)
        self.assertIn("Óptimo no disponible:", source)
        self.assertIn("Rebalanceo:", source)
        self.assertIn("result.best.plan.label", source)
        self.assertIn("stats(statsKeys,ca,cb,ref,clavesBaseSeleccionadas())", source)
        self.assertNotIn("Correlación y beta se calculan", source)
        for section in ('id="nav1"', 'id="nav2"', 'id="nav3"', 'id="nav4"', 'id="nav5"', 'id="nav6"'):
            self.assertIn(section, source)
        self.assertIn(".mt{min-width:0;border:1px solid", source)
        self.assertIn("#p3 .method-grid .mt:hover", source)
        self.assertIn("rebalanceo anual fijo", source)
        self.assertIn("sesgo de supervivencia", source)
        self.assertIn("costo inicial de conformación", source)
        self.assertIn("feriados recurrentes y cierres anticipados de NYSE", source)
        self.assertIn("cache.claveEQ", source)
        self.assertIn("const bloqueado=!!C.x", source)
        self.assertNotIn("Regla automática:", source)
        self.assertNotIn("Costo acumulado", source)
        self.assertNotIn("Correlación se calcula contra el segundo activo elegido", source)
        self.assertIn('<option value="0">0%</option>', source)
        self.assertIn('<option value="10">10%</option>', source)
        self.assertIn('<option value="90">90%</option>', source)
        self.assertIn("2*365.25", source)
        self.assertIn(".5*365.25", source)
        self.assertNotIn("metric-target", source)
        self.assertNotIn("Correlación vs.", source)
        self.assertIn("Cartera',carteraPesos", source)
        self.assertNotIn("punto('Equilibrado'", source)
        self.assertIn("deltaKeys=['OPT'].concat(OB,C.x&&C.x!==TODOS_ETF?[C.x]:[])", source)
        self.assertIn("SPY · State Street", source)
        self.assertIn("QQQ · Invesco", source)
        self.assertIn("Yahoo Finance", source)
        self.assertIn("CAGR anual", source)
        self.assertNotIn("Bimensual", source)
        self.assertNotIn("Cuatrimestral", source)
        self.assertIn("Eficiencia (retorno/riesgo)", source)
        self.assertIn("metric-highlight", source)
        self.assertIn("#w #ct tr.metric-highlight td{font-weight:700}", source)
        self.assertIn('data-period="1d">1d', source)
        self.assertNotIn("Caída desde el máximo del rango (%)", source)
        self.assertIn('id="brkFinTitle">Resultados de Berkshire Hathaway', source)
        self.assertIn("Privados: {negocios} {'negocio privado' if negocios == 1 else 'negocios privados'} de Berkshire Hathaway", source)
        self.assertIn('data-purpose="ajustar la mezcla SPY/QQQ/BRK y ver su exposición consolidada."', source)
        self.assertIn('data-purpose="comparar retorno, riesgo y liquidez; explorar combinaciones históricas sin ventas cortas."', source)


    def test_citas_buffett_solo_traducciones_con_fuentes_primarias(self):
        citas = app.leer_citas_buffett()
        self.assertGreaterEqual(len(citas), 35)
        self.assertEqual(len({c["id"] for c in citas}), len(citas))
        self.assertEqual({c["kind"] for c in citas}, {"traducción"})
        hosts = {c["url"].split("/")[2] for c in citas}
        self.assertTrue({"buffett.cnbc.com", "www.nytimes.com", "www.hbomax.com"}.issubset(hosts))
        self.assertTrue(any("nov1025.pdf" in c["url"] for c in citas))
        self.assertTrue(any("nov1626.pdf" in c["url"] for c in citas))
        self.assertTrue(any("sep1826.pdf" in c["url"] for c in citas))

    def test_metodologia_cabe_en_una_pantalla_y_credita_solo_autor_y_fuente(self):
        source = open(app.__file__, encoding="utf-8").read()
        start = source.index('<section id="p3"')
        end = source.index('</section>', start)
        section = source[start:end]
        self.assertEqual(section.count('class="mt '), 4)
        self.assertIn('class="section-head method-head"', section)
        self.assertIn('grid-template-rows:repeat(2,minmax(0,1fr))!important', source)
        self.assertIn('#w #p3{display:flex!important;flex-direction:column', source)
        inicio_css = source.index('/* Metodología: cuatro módulos')
        fin_css = source.index('</style>', inicio_css)
        self.assertIn('overflow:hidden!important', source[inicio_css:fin_css])
        self.assertNotIn('archive-sources', section)
        self.assertIn("autor.textContent='Warren Buffett'", source)
        self.assertIn("a.textContent=titulo.includes(String(cita.year))?titulo:titulo+' '+cita.year", source)
        self.assertNotIn("Síntesis editorial basada en Warren Buffett", source)

    def test_metodologia_resume_fuentes_enlaza_una_vez_y_actualiza_antiguedad(self):
        fragmento = (
            "<table>"
            "<tr><td>SPY · State Street</td><td>01/12/2026 · 1 d</td><td>Posiciones diarias oficiales</td></tr>"
            "<tr><td>QQQ · Invesco</td><td>01/12/2026 · 1 d</td><td>Fecha efectiva informada por la fuente</td></tr>"
            "<tr><td>BRK · acciones</td>"
            "<td>cantidades al 30/09/2026 (13F presentado el 16/11/2026), "
            "valuadas al cierre del 01/12/2026</td>"
            "<td>Excepciones de fecha: BNSF 14/10/2026, DaVita 27/10/2026</td></tr>"
            "<tr><td>BRK · efectivo bruto</td><td>30/09/2026</td><td>Incluye Rail</td></tr>"
            "<tr><td>BRK · efectivo neto</td><td>30/09/2026</td><td>Excluye Rail</td></tr>"
            "<tr><td>BRK · capitalización</td><td>01/12/2026</td><td>Último cierre</td></tr>"
            "</table>"
        )
        zona = app.ZoneInfo("America/Argentina/Buenos_Aires")
        with patch.object(app, "AHORA", app.datetime(2026, 12, 3, 12, 0, tzinfo=zona)):
            resultado = app.metodologia_fechas(fragmento)
        self.assertIn("13F: 30/09/26 · presentado 16/11/26 · valuado 01/12/26", resultado)
        self.assertIn("<details>", resultado)
        self.assertIn("<summary>2 excepciones con fecha propia</summary>", resultado)
        self.assertIn("BNSF 14/10/26", resultado)
        self.assertIn("DaVita 27/10/26", resultado)
        self.assertIn('data-date="2026-12-01"', resultado)
        self.assertEqual(resultado.count("· 2 d"), 2)
        self.assertIn('href="https://www.ssga.com/us/en/individual/etfs/state-street-spdr-sp-500-etf-trust-spy"', resultado)
        self.assertIn('href="https://www.invesco.com/qqq-etf/en/home.html"', resultado)
        self.assertEqual(resultado.count('href="https://www.cnbc.com/berkshire-hathaway-portfolio/"'), 1)
        self.assertEqual(app.dmy("2026-12-01"), "01/12/26")

    def test_selector_fechas_acepta_anios_de_dos_y_cuatro_digitos(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function fechaDMYtoISO(")
        fin = source.index("function fechaISOtoDMY(", inicio)
        funcion = source[inicio:fin]
        script = funcion + """
console.log(JSON.stringify(["01/12/99","01/12/26","01/12/2026"].map(fechaDMYtoISO)));
"""
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(resultado.stdout), ["1999-12-01", "2026-12-01", "2026-12-01"])


    def test_portafolio_no_dispara_una_optimizacion_por_el_cambio_de_preset(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("omitirOptimizacion=true;try{", source)
        self.assertIn("finally{omitirOptimizacion=false;}", source)
        inicio = source.index("function drawC(){")
        fin = source.index("function animarCartera", inicio)
        draw = source[inicio:fin]
        self.assertIn("if(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)", draw)
        self.assertIn("cache.claveOpt===clave&&Object.prototype.hasOwnProperty.call(cache,'markowitz')", draw)
        self.assertIn("resultado=(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)?null:resultadoOptimizacion()", draw)
        self.assertIn("drawMarkowitz(ca,cb)", draw)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to test the comparison selector")
    def test_portafolio_excluye_optimo_si_no_hay_resultado_en_cache(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function selK(){")
        fin = source.index("function metricasSerie", inicio)
        funcion = source[inicio:fin]
        script = (
            "const C={trainPct:70,x:'',chk:{CG:1,OPT:1,SPY:1,QQQ:1,'BRK-A':1}};"
            "let omitirOptimizacion=true;"
            "const get=k=>({s:0,p:[100,101]});"
            + funcion
            + ";const sin=selK();omitirOptimizacion=false;const con=selK();"
            + "console.log(JSON.stringify({sin,con}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["sin"], ["CG", "SPY", "QQQ", "BRK-A"])
        self.assertEqual(valores["con"], ["CG", "OPT", "SPY", "QQQ", "BRK-A"])

    def test_diseno_aplica_escala_legible_y_tokens_compartidos(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("--spy:#A100FF;--qqq:#FF50A0;--brk:#E6E6DC", source)
        self.assertIn("--optimal:#BE82FF;--portfolio:#FFFFFF", source)
        self.assertIn("--positive:#8CE1AA;--negative:#FF9A9D", source)
        self.assertIn("font:16px/1.5 var(--font-ui),sans-serif", source)
        self.assertIn("#w .sb{columns:3;column-gap:28px", source)
        self.assertIn("#w .mt{overflow:auto;font:14px/1.42", source)
        self.assertIn("#w .date-controls .date-text{width:78px;min-width:78px", source)
        self.assertIn("size:compacto?10:12", source)


@unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the continuous wide-universe optimizer")
class OptimizadorAmplioTests(unittest.TestCase):
    def test_todos_distribuye_el_capital_en_el_simplex_sin_incrementos_fijos(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("const OPT_BASE=")
        fin = source.index("function drawMarkowitz(", inicio)
        codigo = source[inicio:fin]
        script = r"""
const C={fee:0};
const YM=Array.from({length:181},(_,i)=>Math.floor(i/21));
const MO=YM.map(x=>x%12+1);
const WK=Array.from({length:181},(_,i)=>Math.floor(i/5));
""" + codigo + r"""
const keys=['A','B','C','D','E','F'];
const returns=keys.map((_,k)=>Array.from({length:180},(_,i)=>(((i*13+k*17)%29)-14)*0.0007+(k-2)*0.00001));
const mar=Array(180).fill(0.00005);
const r=markowitzAmplio(keys,returns,0,365.25,180,mar);
const suma=r.best.weights.reduce((a,b)=>a+b,0);
const dentro=r.best.weights.every(x=>x>=0&&x<=1);
console.log(JSON.stringify({approximate:r.approximate,method:r.searchMethod,sum:suma,
  dentro,starts:r.searchStarts,evaluations:r.searchEvaluations,weights:r.best.weights}));
"""
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertTrue(valores["approximate"])
        self.assertEqual(valores["method"], "multi-start")
        self.assertTrue(math.isclose(valores["sum"], 1.0, abs_tol=1e-10))
        self.assertTrue(valores["dentro"])
        self.assertGreaterEqual(valores["starts"], 7)
        self.assertGreater(valores["evaluations"], valores["starts"])
        self.assertLess(valores["evaluations"], 1000)

    def test_ratio_es_cagr_sobre_volatilidad_negativa_propia(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        metric = source[inicio:fin]
        script = (
            "const C={fee:0},MO=[1,1,2],YM=[24300,24300,24301];"
            "const ret=[[-.02,.01,.04,-.03]];"
            + metric
            + ";const m=metricOpt([1],ret,365.25,0,{kind:'none'});"
            + "const nav=.98*1.01*1.04*.97;"
            + "const expectedVol=Math.sqrt(.02*.02+.03*.03);"
            + "console.log(JSON.stringify({vol:m.downsideVol,score:m.score,cagr:m.cagr,expectedVol:expectedVol,expectedScore:(nav-1)/expectedVol}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(valores["vol"], valores["expectedVol"], rel_tol=1e-12))
        self.assertTrue(math.isclose(valores["score"], valores["expectedScore"], rel_tol=1e-12))
        self.assertTrue(math.isclose(valores["score"], valores["cagr"] / valores["vol"], rel_tol=1e-12))

    def test_otro_no_menciona_la_busqueda_por_haz_ni_el_paso_del_cinco(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("function markowitzAmplio(keys,returns,first,days,n){", source)
        self.assertIn("searchMethod:'multi-start'", source)
        self.assertNotIn("searchStepPct", source)
        self.assertNotIn("searchBeamWidth", source)
        self.assertNotIn("let haz=", source)
        self.assertNotIn("búsqueda por haz en saltos de 5%", source)
        self.assertIn("optWeightsOverlay", source)
        self.assertIn("TODOS_ETF+'\">Todos</option>", source)
        self.assertIn("if(C.x!=='__TODOS__')for(const activo of activos){", source)
        self.assertIn(
            "const ex=OTHER_ETFS.filter(k=>Object.prototype.hasOwnProperty.call(PX.a,k)).sort();",
            source,
        )
        self.assertIn("const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!base.includes(k));", source)
        self.assertIn("const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!columnasStats.includes(k));", source)
        self.assertNotIn("[C.x,C.dA,C.dB]", source)
        self.assertIn("deltaKeys=['OPT'].concat(OB,C.x&&C.x!==TODOS_ETF?[C.x]:[])", source)
        self.assertIn("RETENCION_DIVIDENDOS = 0.35", source)
        self.assertIn("const score=downsideVol>1e-12?cagr/downsideVol", source)
        self.assertNotIn("function reproducirCajaRegistradora()", source)
        self.assertNotIn("AudioContext", source)


    def test_comparativa_objetivo_original_equiponderada_y_etiquetas(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn('Entren. <select id="trainPct"', source)
        self.assertIn('<option value="0">0%</option>', source)
        self.assertIn('<option value="">Ninguno</option>', source)
        self.assertIn("function obtenerSerieEquiponderada()", source)
        self.assertIn("Eficiencia (retorno/riesgo)", source)
        self.assertIn("EQ:'Equiponderada'", source)
        self.assertIn("const OPT_REBALANCE_PLANS=[", source)
        self.assertIn("{kind:'months',months:12,label:'Anual'}", source)
        self.assertNotIn("Sortino vs. BIL", source)
        self.assertNotIn("ser('BIL')", source)

class UniversoComparativaTests(unittest.TestCase):
    def test_otro_solo_incluye_el_universo_etf_ordenado(self):
        esperado = [
            "BND", "CWB", "DBC", "EEM", "EFA", "EMB", "GBTC", "GLD",
            "HYG", "IWD", "IWF", "IWM", "LQD", "MDY", "PFF", "TIP", "TLT",
            "VNQ", "VWO",
        ]
        self.assertEqual(app.ETFS_EXTRA, esperado)
        self.assertEqual(app.ETFS_EXTRA, sorted(app.ETFS_EXTRA))
        self.assertNotIn("AAPL", app.ETFS_EXTRA)
        self.assertNotIn("BTC-USD", app.ETFS_EXTRA)
        self.assertIn("no ETF", app.NOMBRES_ETF["BTC-USD"])
        self.assertIn("Bitcoin Trust ETF", app.NOMBRES_ETF["GBTC"])

    def test_otro_no_puede_agregar_series_individuales_ni_multiples(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("const OTHER_ETFS=__OTROS_ETF__,TODOS_ETF='__TODOS__';", source)
        self.assertIn("function markowitzAmplio(keys,returns,first,days,n){", source)
        self.assertIn("searchMethod:'multi-start'", source)
        self.assertNotIn("searchStepPct", source)
        self.assertNotIn("searchBeamWidth", source)
        self.assertIn("optWeightsOverlay", source)
        self.assertIn("TODOS_ETF+'\">Todos</option>", source)
        self.assertIn("if(C.x!=='__TODOS__')for(const activo of activos){", source)
        self.assertIn(
            "const ex=OTHER_ETFS.filter(k=>Object.prototype.hasOwnProperty.call(PX.a,k)).sort();",
            source,
        )
        self.assertIn("const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!base.includes(k));", source)
        self.assertIn("const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!columnasStats.includes(k));", source)
        self.assertNotIn("[C.x,C.dA,C.dB]", source)
        self.assertIn("deltaKeys=['OPT'].concat(OB,C.x&&C.x!==TODOS_ETF?[C.x]:[])", source)
        self.assertNotIn("function reproducirCajaRegistradora()", source)
        self.assertNotIn("AudioContext", source)



@unittest.skipUnless(shutil.which("node"), "Node.js is required to test the browser-side series cache")
class CacheComparativaTests(unittest.TestCase):
    def test_equiponderada_se_cachea_y_se_invalida_solo_por_insumos(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function obtenerSerieEquiponderada(){")
        fin = source.index("\nfunction get(k){", inicio)
        funcion = source[inicio:fin]
        script = (
            "let calls=0,ca=0,cb=99,cache={};"
            "const C={x:'',fee:.1815,trainPct:70};"
            "const clavesOptimizacion=()=>['SPY','QQQ'];"
            "const ser=k=>({s:0});"
            "const ventanaOptimizacion=()=>({short:false,trainLast:40});"
            "const serieCombinada=(weights,keys,first,last,plan)=>({id:++calls,weights,keys,first,last,plan});"
            + funcion +
            "\nconst a=obtenerSerieEquiponderada(),b=obtenerSerieEquiponderada();"
            + "C.x='IWM';const c=obtenerSerieEquiponderada();"
            + "C.fee=1;const d=obtenerSerieEquiponderada();"
            + "ca=5;const e=obtenerSerieEquiponderada();"
            + "C.trainPct=0;const f=obtenerSerieEquiponderada();"
            + "console.log(JSON.stringify({calls,same:a===b,changed:[a!==c,c!==d,d!==e,e!==f],first:f.first}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores["calls"], 5)
        self.assertTrue(valores["same"])
        self.assertEqual(valores["changed"], [True, True, True, True])
        self.assertEqual(valores["first"], 5)

    def test_boton_optimo_se_bloquea_si_la_frontera_incluye_otro_activo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function sincronizarAplicarOptimo(){")
        fin = source.index("\nfunction initC", inicio)
        funcion = source[inicio:fin]
        script = (
            "const TODOS_ETF='__TODOS__',button={disabled:false,title:''};"
            "const $=()=>button;let C={x:''};"
            + funcion +
            "\nsincronizarAplicarOptimo();const ninguno={disabled:button.disabled,title:button.title};"
            + "C.x='IWM';sincronizarAplicarOptimo();const otro={disabled:button.disabled,title:button.title};"
            + "C.x=TODOS_ETF;sincronizarAplicarOptimo();const todos={disabled:button.disabled,title:button.title};"
            + "console.log(JSON.stringify({ninguno,otro,todos}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertFalse(valores["ninguno"]["disabled"])
        self.assertTrue(valores["otro"]["disabled"])
        self.assertTrue(valores["todos"]["disabled"])
        self.assertIn("Ninguno", valores["otro"]["title"])


class GananciasSP500Tests(unittest.TestCase):
    def test_variaciones_semanales_usan_t_menos_1_y_omiten_semanas_sin_informe(self):
        weekly = pd.DataFrame({
            "fecha": pd.to_datetime(["2026-01-02", "2026-01-09", "2026-01-23"]),
            "wk_end": pd.to_datetime(["2026-01-02", "2026-01-09", "2026-01-23"]),
            "price_clean": [100.0, 102.0, 104.0],
            "eps": [10.0, 10.5, 12.0],
        })

        changes = app.variaciones_semanales_sp500(weekly)

        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["date"], "2026-01-09")
        self.assertAlmostEqual(changes[0]["price_pct"], 2.0)
        self.assertAlmostEqual(changes[0]["eps_pct"], 5.0)

    def test_reprocesa_el_historico_y_resuelve_semanas_duplicadas(self):
        resultado = app.procesar_datos_sp500()

        self.assertFalse(resultado["error"])
        self.assertGreater(resultado["count"], 400)
        self.assertEqual(
            resultado["latest"],
            pd.to_datetime(resultado["series"][-1]["date"]).strftime("%d/%m/%y"),
        )
        self.assertEqual(len({fila["date"] for fila in resultado["series"]}), len(resultado["series"]))
        self.assertEqual(resultado["metrics"]["price"], resultado["series"][-1]["price"])
        self.assertGreater(resultado["metrics"]["pairs"], 300)
        self.assertGreaterEqual(len(resultado["annual_pairs"]), 8)
        self.assertEqual(resultado["annual_stats"]["n"], len(resultado["annual_pairs"]))
        for anterior, siguiente in zip(resultado["annual_pairs"], resultado["annual_pairs"][1:]):
            self.assertEqual(anterior["to"], siguiente["from"])
        self.assertTrue(all(350 <= fila["days"] <= 380 for fila in resultado["annual_pairs"]))
        self.assertGreater(len(resultado["pe_window"]), 400)
        self.assertEqual(resultado["revisions"][-1]["days"], 365)
        self.assertTrue(any(fila["p50"] is not None for fila in resultado["series"]))

    def test_parser_factset_reconoce_precio_objetivo_crecimiento_y_retorno(self):
        text = (
            "November 20, 2026. The forward 12-month P/E ratio for the S&P 500 is 17.1. "
            "The bottom-up target price for the S&P 500 is 9,099.54, which is 26.8% above "
            "the closing price of 7,175.83. For CY 2026, analysts are projecting earnings growth "
            "of 10.0%. For CY 2027, analysts are projecting earnings growth of 16.4%."
        )

        class FakePDF:
            pages = [types.SimpleNamespace(extract_text=lambda: text)]

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        pdfplumber = types.ModuleType("pdfplumber")
        pdfplumber.open = lambda _content: FakePDF()
        with patch.dict(sys.modules, {"pdfplumber": pdfplumber}):
            row = app._parsear_informe_sp500(b"%PDF-test", app.date(2026, 11, 20))

        self.assertEqual(row["fecha"], "2026-11-20")
        self.assertEqual(row["forward_pe"], 17.1)
        self.assertEqual(row["sp500_price"], 7175.83)
        self.assertEqual(row["sp500_fwd_eps"], 419.64)
        self.assertEqual(row["target_price_12m"], 9099.54)
        self.assertEqual(row["ret_12m_price_pct"], 26.8)
        self.assertEqual(row["g_cy0"], 10.0)
        self.assertEqual(row["g_cy1"], 16.4)
        self.assertLessEqual(abs(row["target_return_gap_pp"]), 0.35)

    def test_refresco_diario_registra_un_404_sin_alterar_el_historico(self):
        zona = app.ZoneInfo("America/Argentina/Buenos_Aires")
        with tempfile.TemporaryDirectory() as directorio:
            csv_path = os.path.join(directorio, "sp500_forward_eps_full.csv")
            checks_path = os.path.join(directorio, "sp500_dias_chequeados.csv")
            pd.DataFrame({"fecha": ["2026-12-02"]}).to_csv(csv_path, index=False)
            respuesta = type("Respuesta", (), {"status_code": 404, "content": b""})()
            sesion = type("Sesion", (), {
                "headers": {},
                "update": lambda self, values: None,
                "get": lambda self, url, timeout: respuesta,
            })()
            with patch.object(app, "SP500_CSV", csv_path), patch.object(app, "SP500_CHECKS", checks_path), \
                    patch.object(app, "AHORA", app.datetime(2026, 12, 3, 18, 30, tzinfo=zona)), \
                    patch.object(app.requests, "Session", return_value=sesion):
                self.assertIsNone(app.actualizar_informes_sp500())
            checks = pd.read_csv(checks_path)
            self.assertEqual(len(checks), 1)
            self.assertEqual(checks.iloc[0]["dia"], "2026-12-03")
            self.assertEqual(int(checks.iloc[0]["status"]), 404)
            self.assertEqual(pd.read_csv(csv_path).iloc[0]["fecha"], "2026-12-02")

    def test_refresco_factset_continua_despues_de_un_error_transitorio(self):
        zona = app.ZoneInfo("America/Argentina/Buenos_Aires")
        with tempfile.TemporaryDirectory() as directorio:
            csv_path = os.path.join(directorio, "sp500_forward_eps_full.csv")
            checks_path = os.path.join(directorio, "sp500_dias_chequeados.csv")
            pd.DataFrame({"fecha": ["2026-12-01"]}).to_csv(csv_path, index=False)
            calls = []

            def get(self, url, timeout):
                calls.append(url)
                if len(calls) == 1:
                    raise app.requests.ConnectionError("timeout de prueba")
                return type("Respuesta", (), {"status_code": 404, "content": b""})()

            sesion = type("Sesion", (), {
                "headers": {},
                "update": lambda self, values: None,
                "get": get,
            })()
            with patch.object(app, "SP500_CSV", csv_path), patch.object(app, "SP500_CHECKS", checks_path), patch.object(app, "AHORA", app.datetime(2026, 12, 3, 18, 30, tzinfo=zona)), patch.object(app.requests, "Session", return_value=sesion):
                error = app.actualizar_informes_sp500()

            checks = pd.read_csv(checks_path).set_index("dia")
            self.assertEqual(len(calls), 2)
            self.assertEqual(checks.loc["2026-12-02", "status"], "error")
            self.assertEqual(int(checks.loc["2026-12-03", "status"]), 404)
            self.assertIn("timeout de prueba", error)
            self.assertEqual(pd.read_csv(csv_path).iloc[0]["fecha"], "2026-12-01")

    def test_ultimo_chequeo_factset_parsea_fechas_con_y_sin_hora(self):
        with tempfile.TemporaryDirectory() as directorio:
            checks_path = os.path.join(directorio, "sp500_dias_chequeados.csv")
            pd.DataFrame({"dia": ["2026-11-28 00:00:00", "2026-12-04"]}).to_csv(checks_path, index=False)
            with patch.object(app, "SP500_CHECKS", checks_path):
                self.assertEqual(app.ultimo_dia_chequeado_sp500(), "04/12/26")

    def test_panel_ganancias_compara_crecimiento_anual_no_superpuesto_y_usa_escala_log_alternable(self):
        payload = app.leer_cache()
        payload["SPX"] = app.procesar_datos_sp500()
        html = app.renderizar_payload(payload)

        self.assertIn('id="nav6"', html)
        self.assertIn('id="p6"', html)
        self.assertIn("04/12/26", html)
        for element_id in ("spxGrowth", "spxAnnualRelation", "spxPe", "spxPeDist"):
            self.assertIn(f'id="{element_id}"', html)
        for element_id in ("spxPrice", "spxEps", "spxWeekly"):
            self.assertNotIn(f'id="{element_id}"', html)
        self.assertIn('id="spxLogToggle"', html)
        self.assertIn("Escala log: Sí", html)
        self.assertIn('data-spx-period="all" class="on"', html)
        self.assertIn("Índice base 100", html)
        self.assertIn("Tramos anuales no superpuestos", html)
        self.assertIn("Revisión de la GPA esperada a 12 meses", html)
        self.assertIn("Ganancia por acción forward", html)
        self.assertIn("S&amp;P 500 · FactSet", html)
        self.assertIn("CAGR / volatilidad negativa anualizada", html)
        self.assertNotIn("EPS forward", html)
        self.assertNotIn("P/E forward", html)
        self.assertNotIn('id="spxNotes" class="spx-notes"', html)


if __name__ == "__main__":
    unittest.main()
