import os
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class ComparativaVisualTests(unittest.TestCase):
    def test_comparativa_escritorio_y_movil_sin_errores_de_consola(self):
        raiz = Path.cwd()
        pagina = raiz / "docs" / "index.html"
        self.assertTrue(pagina.is_file(), "Primero debe regenerarse docs/index.html desde el caché.")
        salida = raiz / "artifacts"
        salida.mkdir(exist_ok=True)

        servidor = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            partial(QuietHandler, directory=str(pagina.parent)),
        )
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        errores = []

        try:
            with sync_playwright() as playwright:
                navegador = playwright.chromium.launch()
                try:
                    casos = (
                        ("escritorio", {"width": 1600, "height": 900}),
                        ("movil", {"width": 390, "height": 844}),
                    )
                    for nombre, viewport in casos:
                        pagina_web = navegador.new_page(viewport=viewport)
                        pagina_web.set_default_timeout(20000)
                        errores_vista = []
                        pagina_web.on(
                            "console",
                            lambda mensaje: errores_vista.append(mensaje.text)
                            if mensaje.type == "error" else None,
                        )
                        pagina_web.on("pageerror", lambda error: errores_vista.append(str(error)))

                        pagina_web.goto(
                            f"http://127.0.0.1:{servidor.server_port}/index.html",
                            wait_until="domcontentloaded",
                            timeout=60000,
                        )
                        pagina_web.wait_for_selector("#w", state="visible")
                        pagina_web.wait_for_function(
                            "typeof window.Plotly !== 'undefined'",
                            timeout=60000,
                        )
                        pagina_web.locator("#nav2").click()
                        pagina_web.wait_for_function(
                            "getComputedStyle(document.querySelector('#p2')).display !== 'none'"
                        )
                        pagina_web.wait_for_function(
                            "document.querySelectorAll('#ct tr').length >= 7"
                        )
                        pagina_web.wait_for_function(
                            "document.getElementById('cch')?.data?.length > 0 && document.getElementById('cdd')?.data?.length > 0"
                        )
                        pagina_web.wait_for_function(
                            "document.getElementById('cdd').layout.yaxis.range[1] === 0"
                        )
                        self.assertEqual(pagina_web.locator("#cdd").count(), 1)
                        self.assertTrue(pagina_web.locator(".chart-caption").count() == 2)
                        if nombre == "movil":
                            dimensiones = pagina_web.evaluate("""() => {
                              const panel = document.querySelector('#p2 .chart-stack');
                              const caidas = document.querySelector('#cdd');
                              return {
                                anchoPanel: panel.clientWidth,
                                anchoCaidas: caidas.clientWidth,
                                anchoScroll: document.querySelector('#p2').scrollWidth,
                                anchoVisible: document.querySelector('#p2').clientWidth
                              };
                            }""")
                            self.assertLessEqual(dimensiones["anchoCaidas"], dimensiones["anchoPanel"], dimensiones)
                            self.assertLessEqual(dimensiones["anchoScroll"], dimensiones["anchoVisible"] + 2, dimensiones)

                        self.assertFalse(
                            pagina_web.locator('#p2 #fee').count(),
                            "La fricción no debe mostrarse como control.",
                        )
                        self.assertFalse(
                            pagina_web.locator('#p2 #rebalance').count(),
                            "La frecuencia no debe ser seleccionable.",
                        )
                        self.assertEqual(
                            pagina_web.locator("#rebalanceInfo").count(),
                            1,
                            "Debe aparecer el resultado de frecuencia óptima.",
                        )
                        if nombre == "movil":
                            layout = pagina_web.evaluate("""() => {
                              const nav = document.querySelector('#w .nav');
                              const pages = document.querySelector('#w .pages');
                              const tabla = document.querySelector('#p2 .stats-scroll');
                              const estilos = getComputedStyle(document.querySelector('#w'));
                              return {
                                columnas: estilos.gridTemplateColumns.split(' ').length,
                                barraInferior: getComputedStyle(nav).gridRowStart === '2',
                                tablaDeslizable: tabla.scrollWidth > tabla.clientWidth,
                                anchoContenido: pages.clientWidth
                              };
                            }""")
                            self.assertEqual(layout["columnas"], 1, layout)
                            self.assertTrue(layout["barraInferior"], layout)
                            self.assertTrue(layout["tablaDeslizable"], layout)
                            self.assertGreaterEqual(layout["anchoContenido"], 350, layout)
                        pagina_web.screenshot(
                            path=str(salida / f"comparativa-{nombre}.png"),
                            full_page=True,
                        )
                        if nombre == "movil":
                            pagina_web.locator("#cdd").scroll_into_view_if_needed()
                            pagina_web.wait_for_function("""() => {
                              const r = document.querySelector('#cdd').getBoundingClientRect();
                              return r.top >= 0 && r.bottom <= window.innerHeight;
                            }""")
                            pagina_web.screenshot(
                                path=str(salida / "comparativa-movil-caidas.png"),
                                full_page=False,
                            )
                            geometria = pagina_web.evaluate("""() => {
                              const etiquetas = [...document.querySelectorAll('#cch .xtick text')];
                              const titulo = document.querySelector('#cdd').parentElement.querySelector('.chart-caption');
                              const datos = ['.chart-stack','.chart-panel','#cch','#cdd'];
                              const rect = el => {const r=el.getBoundingClientRect(),s=getComputedStyle(el);return {
                                top:r.top,bottom:r.bottom,height:r.height,cssHeight:s.height,display:s.display,flex:s.flex,
                                clientHeight:el.clientHeight,scrollHeight:el.scrollHeight
                              };};
                              return {
                                finalEtiquetas: Math.max(0, ...etiquetas.map(e => e.getBoundingClientRect().bottom)),
                                inicioTitulo: titulo.getBoundingClientRect().top,
                                chartLayout: datos.map(sel=>[sel,rect(document.querySelector(sel))])
                              };
                            }""")
                            self.assertLessEqual(
                                geometria["finalEtiquetas"],
                                geometria["inicioTitulo"] - 1,
                                geometria,
                            )
                        rango = pagina_web.evaluate("""() => {
                          const arriba = document.getElementById('cch').layout.xaxis.range;
                          const abajo = document.getElementById('cdd').layout.xaxis.range;
                          const ys = document.getElementById('cdd').data.flatMap(s => s.y).filter(Number.isFinite);
                          return {arriba,abajo,minimo:Math.min(...ys),maximo:Math.max(...ys)};
                        }""")
                        self.assertEqual(rango["arriba"], rango["abajo"], rango)
                        self.assertLess(rango["minimo"], -1, rango)
                        self.assertAlmostEqual(rango["maximo"], 0, delta=1e-8)

                        errores.extend(
                            f"{nombre}: {mensaje}" for mensaje in errores_vista
                        )
                        pagina_web.close()
                finally:
                    navegador.close()
        finally:
            servidor.shutdown()
            servidor.server_close()
            hilo.join(timeout=5)

        self.assertEqual(
            errores,
            [],
            "La página produjo errores de consola o excepciones JavaScript:\n" + "\n".join(errores),
        )


if __name__ == "__main__":
    unittest.main()
