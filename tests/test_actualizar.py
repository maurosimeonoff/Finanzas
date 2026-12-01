import json
import re
import math
import asyncio
import shutil
import subprocess
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import actualizar as app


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
            if ticker == "SPY":
                dividendos[40] = 1.25
            activos[ticker] = pd.DataFrame(
                {
                    "Adj Close": np.full(60, precio),
                    "Close": np.full(60, precio),
                    "Dividends": dividendos,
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
        self.assertEqual(precios["a"]["SPY"]["d"], [[40, 1.25]])
        self.assertNotIn("v", precios["a"]["SPY"])
        self.assertAlmostEqual(precios["a"]["SPY"]["c"][40], 100)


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
                ["AAPL", "Apple Inc.", 100, 100],
                ["", "USD Pending Dividends", None, 1],
            ]
        )
        with patch.object(app.pd, "read_excel", return_value=raw):
            out = app.proc_spy(b"fixture")

        self.assertAlmostEqual(out["w"]["AAPL"], 100 / 101 * 100)
        self.assertAlmostEqual(out["w"]["__SPY_DIVIDENDOS_PENDIENTES"], 1 / 101 * 100)
        self.assertEqual(out["ef"], 0)
        self.assertAlmostEqual(out["bruto"], 100)
        self.assertAlmostEqual(out["peso_sin_tna_derivado"], 1 / 101 * 100)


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

    def test_json_selecciona_tabla_completa_por_suma_no_por_longitud(self):
        correcta = [{"ticker": f"T{i:02}", "name": f"Company {i}", "weight": 100 / 50} for i in range(50)]
        distractora = [{"ticker": f"D{i:02}", "name": f"Decoy {i}", "weight": 1} for i in range(70)]
        encontrada = app.buscar({"long": distractora, "holdings": correcta})

        self.assertEqual(encontrada, correcta)
        self.assertIsNone(app.buscar({"holdings": correcta[:49]}))

    def test_api_oficial_reconcilia_recuento_y_dividendos_sin_peso(self):
        holdings = [
            {
                "ticker": f"T{i:02}",
                "issuerName": f"Company {i}",
                "percentageOfTotalNetAssets": 1.992,
                "securityTypeName": "American Depository Receipt - NY" if i == 0 else "Common Stock",
                "marketValueBase": 1.992,
                "contractExpiryDate": None,
            }
            for i in range(50)
        ]
        holdings.extend(
            [
                {
                    "ticker": "NQZ6",
                    "issuerName": "CME E-Mini NASDAQ 100 Index Future",
                    "percentageOfTotalNetAssets": 0.2,
                    "securityTypeName": "Index Future",
                    "marketValueBase": 0.2,
                    "contractExpiryDate": "2026-12-18",
                },
                {
                    "ticker": None,
                    "issuerName": "CONTRA FUTURE FUTURE DEC 18 26",
                    "percentageOfTotalNetAssets": -0.2,
                    "securityTypeName": "Synthetic Cash",
                    "marketValueBase": -0.2,
                    "contractExpiryDate": "2026-12-18",
                },
                {
                    "ticker": "USD",
                    "issuerName": "CASH &amp; EQUIVALENTS",
                    "percentageOfTotalNetAssets": 0.2,
                    "securityTypeName": "Currency",
                    "marketValueBase": 0.2,
                    "contractExpiryDate": None,
                },
                {
                    "ticker": None,
                    "issuerName": "CASH COLLATERAL",
                    "percentageOfTotalNetAssets": 0.1,
                    "securityTypeName": "Currency Collateral",
                    "marketValueBase": 0.1,
                    "contractExpiryDate": None,
                },
                {
                    "ticker": None,
                    "issuerName": "Guarantee",
                    "percentageOfTotalNetAssets": 0.1,
                    "securityTypeName": "Guarantee",
                    "marketValueBase": 0.1,
                    "contractExpiryDate": None,
                },
            ]
        )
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
        self.assertEqual(len(tabla), 56)
        self.assertAlmostEqual(tabla["Weight"].sum(), 100)
        self.assertAlmostEqual(tabla.attrs["peso_sin_tna_derivado"], 2 / 102 * 100)
        self.assertAlmostEqual(procesado["w"]["__QQQ_DIVIDENDOS_PENDIENTES"], 2 / 102 * 100)
        self.assertAlmostEqual(procesado["ef"], 0.2 * 100 / 102)
        self.assertAlmostEqual(procesado["w"]["__QQQ_FUTUROS"], 0)
        self.assertAlmostEqual(procesado["w"]["__QQQ_COLATERALES"], 0.1 * 100 / 102)
        self.assertAlmostEqual(procesado["w"]["__QQQ_GARANTIAS"], 0.1 * 100 / 102)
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
        with self.assertRaisesRegex(RuntimeError, "recuento incompleto"):
            app._tabla_qqq_oficial(
                {"effectiveDate": self.FECHA, "totalNumberOfHoldings": 106, "holdings": holdings[:10]}
            )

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


class CNBCWebTests(unittest.TestCase):
    def test_recarga_hasta_capturar_la_tabla_completa_en_el_mismo_contexto(self):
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
                self.waits = 0
                self.mouse = Mouse()

            async def goto(self, *_args, **_kwargs):
                return None

            async def reload(self, **_kwargs):
                self.reloads += 1

            async def wait_for_selector(self, *_args, **_kwargs):
                return None

            async def wait_for_timeout(self, _timeout):
                return None

            async def wait_for_function(self, *_args, **_kwargs):
                self.waits += 1
                if self.waits == 1:
                    raise RuntimeError("tabla todavía incompleta")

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

        async def abrir_contexto(_nav):
            return context

        with patch.object(app, "contexto", side_effect=abrir_contexto), patch.object(
            app, "proc_brk", return_value={"valid": True}
        ) as validar:
            tablas, cuerpo = asyncio.run(app.brk_web(object()))

        self.assertEqual(context.page.reloads, 1)
        self.assertTrue(context.closed)
        validar.assert_called_once()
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
  const get = key => ({s: 0, p: prices[key]});
  const soporte = `
    const COSTO_OPERATIVO = 0.1815;
    const WK = TS.map(d => Math.floor((d - ((new Date(d).getUTCDay()+6)%7)*86400000) / 604800000));
    const YM = TS.map(d => new Date(d).getUTCFullYear()*12 + new Date(d).getUTCMonth());
    const REBALANCE_PLAN = {kind:'months',months:3,label:'Trimestral'};
    function correspondeRebalanceo(plan,indice,desvio,pesosObjetivo){
      if(plan.kind==='daily')return true;
      if(plan.kind==='weekly')return WK.length>indice&&WK[indice]!==WK[indice-1];
      if(plan.kind==='months'){const n=Math.max(1,Number(plan.months)||1);return Math.floor(YM[indice]/n)!==Math.floor(YM[indice-1]/n);}
      if(plan.kind==='drift')return desvio.reduce((s,v,k)=>s+Math.abs(v-pesosObjetivo[k]),0)/2 >= Number(plan.drift)/100;
      return false;
    }
  `;
  const markowitz = new Function('C', 'TS', 'MO', 'get', soporte + script.slice(start, end) + '; return markowitz;')(C, TS, MO, get);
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
            " · +3.3% vs. 30/06/2026",
        )

    def test_rechaza_tabla_parcial_total_ausente_y_diferencia_material(self):
        incompleta = self.tabla().replace("<td>TOTAL</td>", "<td>SUMMARY</td>")
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app.proc_brk([incompleta], self.cuerpo())

        parcial = self.tabla(posiciones=[["Apple Inc.", "AAPL", 98_000_000_000]])
        with self.assertRaisesRegex(RuntimeError, "incompleta"):
            app.proc_brk([parcial], self.cuerpo())

        sin_nombre = self.tabla(posiciones=[["", "AAPL", 99_500_000_000]])
        with self.assertRaisesRegex(RuntimeError, "sin nombre de posición"):
            app.proc_brk([sin_nombre], self.cuerpo())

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
            ["node", "-e", runner], input=script, capture_output=True, text=True, check=True
        )

    def test_indice_de_retornos_reinvierte_el_65_por_ciento_del_dividendo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function indiceNeto(close,dividendos,retencion=.65){")
        fin = source.index("\nfunction ser(k)", inicio)
        funcion = source[inicio:fin]
        script = (
            funcion
            + "\nconst p=indiceNeto([100,100,110],[0,10,0],.65);"
            + "console.log(JSON.stringify(Array.from(p)));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        precios = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(precios[1], 106.5, rel_tol=1e-12))
        self.assertTrue(math.isclose(precios[2], 117.15, rel_tol=1e-12))

        script_dispersa = (
            funcion
            + "\nconsole.log(JSON.stringify(Array.from(indiceNeto([100,100,110],[[1,10]],.65))));"
        )
        resultado = subprocess.run(
            ["node", "-e", script_dispersa], capture_output=True, text=True, check=True
        )
        dispersos = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(dispersos[1], 106.5, rel_tol=1e-12))
        self.assertTrue(math.isclose(dispersos[2], 117.15, rel_tol=1e-12))

    def _contexto_rebalanceo_js(self):
        return (
            "const COSTO_OPERATIVO=0.1815,MO=[1,1,2],YM=[24300,24300,24301],WK=[1,1,2];"
            "function correspondeRebalanceo(plan,indice,desvio,pesosObjetivo){"
            "if(plan.kind==='daily')return true;"
            "if(plan.kind==='weekly')return WK.length>indice&&WK[indice]!==WK[indice-1];"
            "if(plan.kind==='months'){const n=Math.max(1,Number(plan.months)||1);"
            "return YM.length>indice?Math.floor(YM[indice]/n)!==Math.floor(YM[indice-1]/n):(n===1&&MO[indice]!==MO[indice-1]);}"
            "if(plan.kind==='drift'){const v=desvio.reduce((s,x,k)=>s+Math.abs(x-pesosObjetivo[k]),0)/2;"
            "return v+1e-12>=Math.max(.5,Number(plan.drift)||5)/100;}return false;}"
        )

    def test_metric_opt_admite_reglas_diarias_mensuales_y_sin_rebalanceo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        funcion = source[inicio:fin]
        script = (
            self._contexto_rebalanceo_js()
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

    def test_costo_interno_afecta_calculo_sin_exponerse_en_interfaz(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function metricOpt(weights,returns,dias,first,planOverride){")
        fin = source.index("\nfunction fronteraEficiente", inicio)
        metric = source[inicio:fin]
        script = (
            self._contexto_rebalanceo_js().replace("COSTO_OPERATIVO=0.1815", "COSTO_OPERATIVO=5")
            + metric
            + "\nconst r=[[.10,.10],[0,0]],d=365.25;"
            + "const diario=metricOpt([.5,.5],r,d,0,{kind:'daily'});"
            + "const nunca=metricOpt([.5,.5],r,d,0,{kind:'none'});"
            + "console.log(JSON.stringify({diario:diario.cagr,nunca:nunca.cagr}));"
        )
        resultado = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True
        )
        valores = json.loads(resultado.stdout)
        self.assertLess(valores["diario"], valores["nunca"])
        self.assertIn("const COSTO_OPERATIVO=0.1815", source)
        for texto in ('id="fee"', 'id="rebalance"', "Fricción total", "transactionCostInitialPct"):
            self.assertNotIn(texto, source)
        self.assertIn("delete C.fee;delete C.rebalance;delete C.drift", source)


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

        markowitz = source[source.index("function markowitz(a,b){"):source.index("function drawMarkowitz", source.index("function markowitz(a,b){"))]
        draw = source[source.index("function drawMarkowitz(a,b){"):source.index("function initC", source.index("function drawMarkowitz(a,b){"))]
        self.assertIn("metricOpt(pesos.concat(restantes/units),returns,days,first)", markowitz)
        self.assertIn("m.score>siguiente.score", markowitz)
        self.assertIn("result.basePoints.map(p=>p.downsideVol*100)", draw)
        self.assertIn("result.frontier.map(p=>p.downsideVol*100)", draw)
        self.assertIn("title:{text:'Volatilidad negativa anual'", draw)

    def test_comparativa_cabe_sin_scroll_vertical_interno(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn(".cmp>div:first-child{display:flex;flex-direction:column;overflow:hidden}", source)
        self.assertNotIn(".cmp>div:first-child{overflow-y:auto", source)
        self.assertIn("#ct th:not(:first-child){text-align:center}", source)
        self.assertIn("#w td{text-align:right", source)
        inicio = source.index("function drawMarkowitz(a,b){")
        fin = source.index("function initC", inicio)
        draw = source[inicio:fin]
        self.assertIn("panel.getBoundingClientRect().bottom", draw)
        self.assertIn("bottom-top-noteH-20", draw)
        self.assertIn("scrollHeight", draw)
        self.assertIn("flex:1 1 auto", source[source.index("#opt{"):source.index("#cch{")])

    def test_encabezados_centrados_y_ayuda_delta_sin_leyenda_larga(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("#ct th:not(:first-child){text-align:center}", source)
        self.assertNotIn('class="delta-help"', source)
        self.assertNotIn('id="deltaHint"', source)
        self.assertNotIn(".delta-help", source)
        self.assertNotIn(".delta-note", source)
        self.assertIn("Δ = A − B; A: '+nmK(C.dA)", source)
        self.assertIn("Distancia hasta máximo", source)
        self.assertNotIn("Correlación vs. '+nmK(ref)", source)
        self.assertNotIn("Beta vs. '+nmK(ref)", source)
        self.assertNotIn("Negociado promedio 60 ruedas", source)
        self.assertIn('class="fila-clave"', source)
        self.assertNotIn('id="cd"', source)
        self.assertNotIn("Verde: mejor, amarillo: medio", source)

    def test_controles_de_periodo_y_escala_logaritmica_persistente(self):
        source = open(app.__file__, encoding="utf-8").read()
        for periodo in ("1w", "1m", "3m", "6m", "ytd", "1y", "3y", "5y", "10y", "all"):
            self.assertIn('data-period="'+periodo+'"', source)
        self.assertIn("function aplicarPeriodo(periodo,redraw=true){", source)
        self.assertIn("if(periodo==='all')", source)
        self.assertIn('id="scalePct"', source)
        self.assertIn('id="scaleLog"', source)
        self.assertIn('id="cdd"', source)
        self.assertIn("#cch,#cdd{width:100%;flex:1 1 0;height:auto;min-height:0}", source)
        self.assertIn("const alturaGrafico=id=>", source)
        self.assertIn("height:alturaRetorno", source)
        self.assertIn("height:alturaCaidas", source)
        self.assertNotIn("Plotly.Plots.resize(id)", source[source.indexOf("function show(n){"):source.indexOf("function renderObjetivo")])
        self.assertIn("function calcularCaidas(precios,inicio,fin){", source)
        self.assertIn("Plotly.react('cdd',seriesCaidas,layCaidas", source)
        self.assertIn("$('cdd').on('plotly_relayout',sincronizarRango)", source)
        self.assertNotIn('id="lg"', source)
        self.assertIn("lgManual=Object.prototype.hasOwnProperty.call(sv,'lgManual')", source)
        self.assertIn("lgManual:lgManual", source)
        self.assertIn("function actualizarEscalaAutomatica(){", source)
        self.assertIn("function etiquetaRetornoLog(ratio){", source)
        self.assertIn("Math.abs(Math.log(v))>=0.02", source)
        self.assertIn("ticktext=tickvals.map(etiquetaRetornoLog)", source)
        self.assertIn("function sincronizarBotonesEscala(){", source)
        self.assertIn('id="dateFrom"', source)
        self.assertIn('id="dateTo"', source)
        self.assertIn("retencion:65", source)
        self.assertIn('id="retencion"', source)
        self.assertNotIn('id="fee"', source)
        self.assertNotIn('id="rebalance"', source)
        self.assertNotIn('data-period="1d"', source)
        self.assertIn("delete C.fee;delete C.rebalance;delete C.drift", source)
        self.assertIn('id="rebalanceInfo"', source)
        self.assertNotIn("rangeslider:{", source)
        self.assertNotIn("rangeselector:{", source)

    def test_escala_log_automatica_se_activa_solo_con_mas_de_cinco_anios(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function actualizarEscalaAutomatica(){")
        fin = source.index("\nfunction sincronizarBotonesEscala(){", inicio)
        funcion = source[inicio:fin]
        script = (
            "const TS=[Date.UTC(1999,0,1),Date.UTC(2004,0,2),Date.UTC(2005,0,2)];"
            "let ca=0,cb=1,lgManual=false,lgx=false;"
            + funcion
            + ";actualizarEscalaAutomatica();const largo=lgx;"
            + "ca=1;cb=2;actualizarEscalaAutomatica();const corto=lgx;"
            + "lgManual=true;lgx=true;ca=0;cb=2;actualizarEscalaAutomatica();"
            + "console.log(JSON.stringify({largo,corto,manual:lgx}));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        escalas = json.loads(resultado.stdout)
        self.assertTrue(escalas["largo"])
        self.assertFalse(escalas["corto"])
        self.assertTrue(escalas["manual"])

    def test_calculo_de_caidas_reinicia_el_maximo_al_inicio_del_rango(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function calcularCaidas(precios,inicio,fin){")
        fin = source.index("\nfunction etiquetaRetornoLog(ratio){", inicio)
        funcion = source[inicio:fin]
        script = (
            "const precios=[100,120,100,130,117,90];"
            + funcion
            + ";console.log(JSON.stringify(calcularCaidas(precios,1,5)));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        caidas = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(caidas[1], 0.0, abs_tol=1e-12))
        self.assertTrue(math.isclose(caidas[2], -16.6666666667, abs_tol=1e-8))
        self.assertTrue(math.isclose(caidas[3], 0.0, abs_tol=1e-12))
        self.assertTrue(math.isclose(caidas[4], -10.0, abs_tol=1e-12))
        self.assertTrue(math.isclose(caidas[5], -30.7692307692, abs_tol=1e-8))
        self.assertIsNone(caidas[0])

    def test_calculo_de_caidas_no_arrastra_un_maximo_antes_del_periodo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function calcularCaidas(precios,inicio,fin){")
        fin = source.index("\nfunction etiquetaRetornoLog(ratio){", inicio)
        funcion = source[inicio:fin]
        script = (
            "const precios=[200,100,90];"
            + funcion
            + ";console.log(JSON.stringify(calcularCaidas(precios,1,2)));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        caidas = json.loads(resultado.stdout)
        self.assertEqual(caidas[1], 0)
        self.assertTrue(math.isclose(caidas[2], -10.0, abs_tol=1e-12))

    def test_etiqueta_del_eje_log_no_muestra_cero_negativo_por_redondeo(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function etiquetaRetornoLog(ratio){")
        fin = source.index("\nfunction sincronizarBotonesEscala(){", inicio)
        funcion = source[inicio:fin]
        script = (
            "const fmtN=(v,d)=>Number(v).toFixed(d);"
            + funcion
            + ";console.log(JSON.stringify([1,0.999999999999,1.05,0.5].map(etiquetaRetornoLog)));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        etiquetas = json.loads(resultado.stdout)
        self.assertEqual(etiquetas, ["0%", "0%", "+5.0%", "-50%"])

    def test_sankey_de_resultados_usa_unidades_uniformes_y_etiquetas_en_tres_lineas(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertNotIn('id="brkSummary"', source)
        self.assertNotIn('class="brk-kpi"', source)
        self.assertIn("importes en miles de millones de USD", source)
        self.assertIn("fmtG(current)", source)
        self.assertIn("fmtN(Math.abs(v/1000),1)", source)
        self.assertIn("labels.push('<b>'+(nombresGrafico[label]||label)+'</b><br>'+fmtG(current)", source)
        self.assertIn("rgba('+rgb.join(',')+',.40)", source)
        self.assertIn("window.innerHeight-(compacto?210:165)", source)
        self.assertIn("arrangement:'fixed'", source)
        self.assertIn("x:nodeX,y:nodeY", source)
        self.assertIn("segmentos_no_negativos", source)
        self.assertIn("flowColors.push('rgba('+rgb.join(',')+',.40)')", source)

    def test_diseno_general_mas_legible_en_las_cinco_solapas(self):
        source = open(app.__file__, encoding="utf-8").read()
        self.assertIn("--bg:#09131c;--sf:#111e29", source)
        self.assertIn('<div class="brand">Finanzas</div>', source)
        self.assertNotIn("PORTFOLIO LAB", source)
        self.assertIn('nav-heading">Global', source)
        self.assertIn('nav-heading">Berkshire Hathaway', source)
        self.assertIn("nav-bottom", source)
        self.assertIn('id="restore"', source)
        self.assertIn("turnover=v.reduce", source)
        self.assertIn("animarCartera();", source)
        self.assertIn("function cart(){", source)
        self.assertIn("stats(keys,ca,cb)", source)
        self.assertNotIn("Negociado:", source)
        self.assertNotIn("Correlación", source[source.index("function stats(keys,a,b){"):source.index("const OPT_BASE=")])
        self.assertIn("const COSTO_OPERATIVO=0.1815", source)
        self.assertIn("function correspondeRebalanceo(", source)
        self.assertIn("function evaluarFrecuenciasOptimas(", source)
        self.assertIn("function inicioComun(", source)
        self.assertIn('id="rebalanceInfo"', source)
        self.assertNotIn("oninput=actualizarFriccion", source)
        self.assertNotIn("transactionCostInitialPct", source)
        for section in ('id="nav1"', 'id="nav2"', 'id="nav3"', 'id="nav4"', 'id="nav5"'):
            self.assertIn(section, source)
        self.assertIn(".mt{min-width:0;border:1px solid", source)
        self.assertIn("#p3 .method-grid .mt:hover", source)
        self.assertIn("se calcula la frecuencia que maximiza el rendimiento anual", source)
        self.assertIn("Óptimo para cartera SPY/QQQ/BRK en este rango", source)
        self.assertIn("Distancia hasta máximo", source)
        self.assertIn("Cartera',carteraPesos", source)
        self.assertIn("Equiponderado',Array(result.keys.length).fill(1/result.keys.length),'#B79CED'", source)
        self.assertIn("Retorno anual", source)
        self.assertIn("Bimensual", source)
        self.assertIn("Cuatrimestral", source)
        self.assertIn("Rendimiento / volatilidad negativa", source)
        self.assertNotIn('data-period="1d"', source)
        self.assertNotIn("Caída desde el máximo del rango (%)", source)


    def test_distancia_hasta_maximo_es_retorno_necesario_para_recuperar(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function stats(keys,a,b){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funcion = source[inicio:fin]
        script = (
            "const mean=x=>x.reduce((s,v)=>s+v,0)/x.length;"
            "const sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};"
            "const prices={SPY:[100,120,100],QQQ:[100,120,100]};"
            "const TS=[Date.UTC(2020,0,1),Date.UTC(2021,0,1),Date.UTC(2022,0,1)];"
            "const get=k=>({s:0,p:prices[k]});const w={S:60,Q:25,B:15};const PX={m:{}};"
            + funcion
            + ";console.log(JSON.stringify(stats(['SPY','QQQ'],0,2,'SPY').res));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        valores = json.loads(resultado.stdout)
        self.assertTrue(math.isclose(valores["SPY"]["dist"], 20.0, abs_tol=1e-9))
        self.assertTrue(math.isclose(valores["SPY"]["mdd"], -16.6666666667, abs_tol=1e-8))

    def test_estadisticos_no_anualizan_muestras_cortas_ni_miden_riesgo_con_menos_de_20_ruedas(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function stats(keys,a,b){")
        fin = source.index("\nconst OPT_BASE=", inicio)
        funcion = source[inicio:fin]
        soporte = (
            "const mean=x=>x.reduce((s,v)=>s+v,0)/x.length;"
            "const get=k=>({s:0,p:prices[k]});"
        )
        breve = (
            "const prices={SPY:[100,101,99,102,101,103],QQQ:[100,102,101,103,104,105]};"
            "const TS=Array.from({length:6},(_,i)=>Date.UTC(2026,0,1+i));"
            + soporte + funcion
            + ";console.log(JSON.stringify(stats(['SPY','QQQ'],0,5,'SPY').res));"
        )
        resultado = subprocess.run(["node", "-e", breve], capture_output=True, text=True, check=True)
        corto = json.loads(resultado.stdout)
        for activo in ("SPY", "QQQ"):
            self.assertIsNone(corto[activo]["ann"])
            self.assertIsNone(corto[activo]["dsd"])
            self.assertIsNone(corto[activo]["rr"])
            self.assertIsNotNone(corto[activo]["tot"])

        precios = "Array.from({length:20},(_,i)=>100+0.3*i+(i%2?0.4:-0.2))"
        fechas = "Array.from({length:20},(_,i)=>Date.UTC(2024,0,1)+Math.round(i*500/19)*86400000)"
        menos_veinte = (
            "const prices={SPY:" + precios + ",QQQ:" + precios + "};"
            "const TS=" + fechas + ";"
            + soporte + funcion
            + ";console.log(JSON.stringify(stats(['SPY','QQQ'],0,19,'SPY').res));"
        )
        resultado = subprocess.run(["node", "-e", menos_veinte], capture_output=True, text=True, check=True)
        riesgo = json.loads(resultado.stdout)
        self.assertIsNotNone(riesgo["SPY"]["ann"])
        self.assertIsNone(riesgo["SPY"]["dsd"])
        self.assertIsNone(riesgo["SPY"]["rr"])

    def test_antiguedad_bursatil_cuenta_solo_ruedas_y_feriados(self):
        self.assertEqual(app.dias_habiles_eeuu("2026-11-25", "2026-11-30"), 2)
        self.assertEqual(app.dias_habiles_eeuu("2026-11-27", "2026-11-29"), 0)
        self.assertEqual(app.dias_habiles_eeuu("2026-11-25", "2026-11-25"), 0)

    def test_seleccion_optima_toma_menos_operaciones_dentro_de_tolerancia(self):
        source = open(app.__file__, encoding="utf-8").read()
        inicio = source.index("function elegirFrecuenciaOptima(W,returns,days,first){")
        fin = source.index("\nfunction cart(){", inicio)
        funcion = source[inicio:fin]
        script = (
            "let PLANES_EVALUADOS=[];let MUESTRA_OPTIMA=true;"
            "const PLANES=["
            "{kind:'months',months:1,label:'Mensual',score:.73,rebalanceCount:12},"
            "{kind:'months',months:12,label:'Anual',score:.72,rebalanceCount:1},"
            "{kind:'none',label:'Sin rebalanceo',score:.70,rebalanceCount:0}];"
            "function evaluarFrecuenciasOptimas(){return PLANES;}"
            + funcion
            + ";console.log(JSON.stringify(elegirFrecuenciaOptima([.6,.25,.15],[Array(20).fill(.01)],730,0)));"
        )
        resultado = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        elegido = json.loads(resultado.stdout)
        self.assertEqual(elegido["label"], "Anual")
if __name__ == "__main__":
    unittest.main()
