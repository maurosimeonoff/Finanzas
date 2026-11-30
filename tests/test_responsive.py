import importlib.util
import os
import unittest
from pathlib import Path


PLAYWRIGHT_DISPONIBLE = importlib.util.find_spec("playwright") is not None
if os.environ.get("CI") == "true" and not PLAYWRIGHT_DISPONIBLE:
    raise RuntimeError("El CI visual requiere Playwright instalado; no se permite omitir la prueba.")


@unittest.skipUnless(PLAYWRIGHT_DISPONIBLE, "Playwright solo se instala en el CI visual")
class InterfazResponsiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls._playwright = sync_playwright().start()
        cls.browser = cls._playwright.chromium.launch(headless=True)
        cls.url = (Path("docs") / "index.html").resolve().as_uri()
        cls.screenshots = Path("artifacts") / "screenshots"
        cls.screenshots.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._playwright.stop()

    def test_seis_solapas_y_sin_desborde_horizontal_en_tres_resoluciones(self):
        resoluciones = [
            {"width": 1600, "height": 900},
            {"width": 1920, "height": 1080},
            {"width": 390, "height": 844},
        ]
        solapas = [("nav1", "p1"), ("nav2", "p2"), ("nav4", "p4"),
                   ("nav5", "p5"), ("nav6", "p6"), ("nav3", "p3")]

        for viewport in resoluciones:
            with self.subTest(viewport=viewport):
                page = self.browser.new_page(viewport=viewport)
                errores_js = []
                page.on("pageerror", lambda error: errores_js.append(str(error)))
                page.goto(self.url, wait_until="load", timeout=60000)
                page.wait_for_function("typeof Plotly !== 'undefined'", timeout=45000)

                for boton, vista in solapas:
                    page.locator("#" + boton).click()
                    page.wait_for_function(
                        "(id) => getComputedStyle(document.getElementById(id)).display !== 'none'",
                        arg=vista,
                    )
                    page.wait_for_timeout(100)
                    page.screenshot(
                        path=str(self.screenshots / f"{vista}_{viewport['width']}x{viewport['height']}.png"),
                        full_page=False,
                    )

                    medidas = page.evaluate("""() => {
                      const root=document.getElementById('w');
                      const nav=root.querySelector('.nav');
                      const pages=root.querySelector('.pages');
                      const r=nav.getBoundingClientRect(),p=pages.getBoundingClientRect();
                      return {
                        viewport:window.innerWidth,
                        document:document.documentElement.scrollWidth,
                        body:document.body.scrollWidth,
                        root:root.scrollWidth,
                        pages:pages.clientWidth,
                        pagesScroll:pages.scrollWidth,
                        navBottom:r.bottom,
                        pagesBottom:p.bottom,
                        mobile:window.innerWidth<=680
                      };
                    }""")
                    self.assertLessEqual(
                        medidas["document"], medidas["viewport"] + 1,
                        f"Desborde horizontal de documento en {boton}: {medidas}",
                    )
                    self.assertLessEqual(
                        medidas["body"], medidas["viewport"] + 1,
                        f"Desborde horizontal de body en {boton}: {medidas}",
                    )
                    if medidas["mobile"]:
                        self.assertLessEqual(
                            medidas["navBottom"], viewport["height"] + 1,
                            f"La navegación inferior queda fuera de pantalla: {medidas}",
                        )
                        self.assertLessEqual(
                            medidas["pagesBottom"], medidas["navBottom"] + 1,
                            f"El contenido invade la navegación inferior: {medidas}",
                        )

                self.assertEqual(errores_js, [], f"Errores JavaScript: {errores_js}")
                page.close()


if __name__ == "__main__":
    unittest.main()
