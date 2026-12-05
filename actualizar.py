# actualizar.py — ÚNICA fuente del código. Genera la cartera global y la comparativa.
# GitHub Actions actualiza los datos al cierre; otro workflow publica cambios de interfaz usando la última extracción validada.
# El cuaderno de Colab (Finanzas-GitHub.ipynb) descarga y ejecuta este mismo archivo.
# Parámetros: si el que ejecuta (Colab) los define antes, se respetan; si no, valen estos.
Peso_SPY = globals().get("Peso_SPY", 60)
Peso_QQQ = globals().get("Peso_QQQ", 25)
Peso_BRK = globals().get("Peso_BRK", 15)
Otro_activo = globals().get("Otro_activo", "")

# =====================================================================================================
# CRITERIOS DE DISEÑO (leer antes de modificar; vigentes para cualquier mejora futura)
# Objetivo: ponderación económica final de una cartera SPY + QQQ + BRK desarmando cada una en sus empresas (descomposición recursiva).
# Forma:    una sola celda oculta (formulario) y una sola salida; la salida es una página HTML autosuficiente (datos embebidos, Plotly por CDN).
# Idioma:   castellano rioplatense, cero anglicismos en tablas y gráficos ("Efectivo", "Privados BRK", "Resto", "Símbolo"); mayúscula solo inicial.
# Números:  asignaciones SPY/QQQ/BRK en enteros (60%); todo lo demás con un decimal (x.x%); punto decimal; diferenciales siempre expresados en "%".
# Valor:    no mostrar lo que no agrega valor ni repetir información (la fecha de consulta aparece una sola vez); sin títulos ni ejes redundantes.
# Selector: se fija SPY (QQQ y BRK se reparten el resto en su proporción); luego QQQ (solo se ajusta BRK; SPY no se toca); si se mueve BRK se ajustan
#           SPY y QQQ. Unidad mínima 1%. Siempre suma 100. Todo se recalcula en el navegador, sin volver a consultar las fuentes.
# Gráficos: Cartera (asignación), Ponderación (posiciones principales configurables + resto, barras verticales y acumulado) y Consolidado.
#           Ponderación ordena todos los activos por exposición final; el selector permite ajustar cuántas posiciones se muestran. Colores: SPY #A100FF, QQQ #FF50A0, BRK #E6E6DC; Óptimo #BE82FF y Cartera #FFFFFF. Nada recortado en ningún ancho.
# Cálculo:  aporte = peso en la fuente × asignación de la fuente; BRK dentro de SPY se reemplaza por la composición de BRK (sin doble conteo);
#           doble clase por símbolo canónico; no se reescalan fuentes; diferencias menores se muestran sin asignar; "Residual de BRK" =
#           capitalización − acciones − efectivo bruto (residual, no valuación contable); futuros y colaterales de QQQ no son efectivo.
# Datos:    SPY/QQQ/BRK sin valores estáticos de respaldo. FactSet conserva su histórico versionado; si falla el informe diario se muestra el error y se mantienen las observaciones válidas.
#           SPY: archivo diario de State Street; QQQ: página oficial About, clic en See all holdings y captura de la respuesta completa (CSV/Chrome como respaldo); BRK: CNBC (se reabre la
#           página y se espera a que cargue la tabla). Las tres consultas son independientes: se informa la fecha de dato de cada una.
# Fechas:   acciones de BRK = cantidades del último 13F (más excepciones informadas por CNBC) valuadas a precio de mercado del último cierre
#           hábil de la consulta (si es fin de semana, el viernes); efectivo = último balance trimestral; se verifica contra el TOTAL de CNBC.
# Eficiencia: descargas en paralelo, un solo navegador, sin recálculo en Python al mover selectores, JSON mínimo, tabla completa solo al abrirla.
# Publicación: GitHub Pages desde /docs; los datos se actualizan a las 18:30 y la interfaz puede publicarse por separado desde el último caché validado. Salida siempre en
#           modo nocturno de alto contraste (negro, grises, violeta corporativo y tipografía Inter),
#           legible en pantallas anchas y en celulares, con presentación cuidada para lectores no técnicos.
# Comparativa: SPY, QQQ, BRK (BRK-A en Yahoo: 1 A = 1.500 B; retorno % equivalente, más historia), Cartera global y uno más (catálogo).
#           Cartera = SPY/QQQ/BRK con los pesos elegidos y rebalanceo anual fijo; el Óptimo optimiza los pesos, no la frecuencia. Precios de retorno total.
#           Δ por defecto = Cartera menos Óptimo, pero se elige cualquier par o se desactiva. Incluye retornos, riesgos, correlación y valor negociado en M USD.
#           Rangos: 1 día, 1 semana, 1/3/6 meses, En el año, 1/3/5/10 años y Todo. Markowitz long-only optimiza SPY/QQQ/BRK y suma el activo Otro elegido;
#           porcentaje temporal de entrenamiento (70% por defecto), seleccionable de 0% a 90% en incrementos de 10%; con 0% no se optimiza y se conserva toda la historia.
#           funciona con una rueda y advierte que anualizar ventanas cortas amplifica el ruido.
#           Cartera: Óptimo, Cartera guardada y SPY/QQQ/BRK 100%; Establecer conserva el guardado secundario. Comparativa: Portafolio y Vacío.
#           Los precios se descargan en cada actualización diaria de datos y quedan embebidos; la publicación visual recompone la página desde el último caché validado.
#           (parámetro Otro_activo). Sin recorte de historia para los activos del catálogo. El selector y la comparativa guardan su estado con "Establecer".
# Interfaz: navegación de seis pantallas, con Ganancias de SPX entre Global y Berkshire Hathaway. Gráficos de cartera sin zoom; comparativa y ganancias permiten explorar períodos.
# =====================================================================================================

import asyncio, glob, importlib.util, io, json, os, re, subprocess, sys, time, unicodedata, warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from html import escape, unescape
from zoneinfo import ZoneInfo
from io import StringIO
from urllib.parse import parse_qs, urljoin, urlparse
import numpy as np, pandas as pd, requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
try: from IPython.display import HTML, display, clear_output
except ImportError: HTML = display = clear_output = None   # fuera de Jupyter no se usan
warnings.filterwarnings("ignore")

# ---------- constantes y utilidades ----------
UNIF = {"GOOGL": "GOOG", "GOOG": "GOOG", "FOXA": "FOX", "FOX": "FOX", "NWSA": "NWS", "NWS": "NWS",
        "BRKB": "BRK", "BRKA": "BRK", "BRK.B": "BRK", "BRK.A": "BRK"}
EFEC = {"CASH_USD", "CASH", "USD", "CASH_GLOBAL"}
TOL_FUENTE = 1.0
TOL_TOTAL_BRK = 1.0
TOL_VALOR_BRK = 0.15  # diferencia máxima entre Holdings × Mkt. price y Value, por redondeo del precio
MIN_POSICIONES_BRK = 25
UMBRAL_DESCONOCIDO = 1.0
KT = ["ticker", "symbol", "securityticker", "securitysymbol"]
KP = ["percentageoftotalnetassets", "weight", "weightpct", "percentoffund", "percentage", "percent", "allocation"]
KN = ["issuername", "securityname", "companyname", "name", "company"]
KY = ["securitytypename", "securitytype", "assettype", "type"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
# Invesco bloquea agentes de navegador con HTTP 406; identificar la aplicación.
UA_INVESCO = "Finanzas-portfolio-refresh/1.0 (+https://github.com/maurosimeonoff/Finanzas)"
BLOQ = ["doubleclick", "googlesyndication", "google-analytics", "googletagmanager", "adsafeprotected", "moatads", "scorecardresearch", "facebook.net", "adnxs", "amazon-adsystem", "criteo", "taboola", "outbrain", "chartbeat", "permutive"]
AHORA = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
FMT_ASOF = r"(\d{1,2}[ -][A-Za-z]{3,9}[ -]\d{2,4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{4}|\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2})"

def canon(x):
    t = str(x).upper().strip()
    if t in ("NAN", "NONE"):
        t = ""
    return "EFECTIVO" if t in EFEC else UNIF.get(t, t)

def iso(x):
    t = pd.to_datetime(str(x).strip()[:30], errors="coerce")
    return None if pd.isna(t) else t.strftime("%Y-%m-%d")

def dmy(s): return "s/d" if not s else datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%y")
def fmt_mil_millones(valor): return f"US$ {valor / 1e9:,.1f} mil millones"
def fmt_variacion(porcentaje, desde):
    return f" · {porcentaje:+,.1f}% vs. {dmy(desde)}" if porcentaje is not None and desde else " · variación trimestral s/d"
def nk(x): return re.sub(r"[^a-z0-9]", "", str(x).lower())

def col(df, claves):
    m = {nk(c): c for c in df.columns}
    for k in claves:
        if k in m: return m[k]
    for c in df.columns:
        if any(k in nk(c) for k in claves): return c
    return None

def fjson(o):
    if isinstance(o, dict):
        for k, v in o.items():
            n = nk(k)
            if v and not isinstance(v, (dict, list)) and (("effective" in n and "date" in n) or "asofdate" in n or n in ("date", "holdingsdate", "valuationdate")): return str(v)
        for v in o.values():
            r = fjson(v)
            if r: return r
    elif isinstance(o, list):
        for v in o:
            r = fjson(v)
            if r: return r

def _pesos(serie, fuente):
    bruto = serie.astype(str).str.strip()
    limpio = bruto.str.replace(r"[%,]", "", regex=True)
    peso = pd.to_numeric(limpio, errors="coerce")
    invalidos = bruto.ne("") & ~bruto.str.lower().isin(("nan", "none")) & peso.isna()
    if invalidos.any():
        raise RuntimeError(f"{fuente}: hay pesos ilegibles en {int(invalidos.sum())} posiciones.")
    if peso.isna().any() or not np.isfinite(peso.to_numpy(dtype=float)).all():
        raise RuntimeError(f"{fuente}: hay pesos vacíos o no finitos.")
    if (peso < 0).any():
        raise RuntimeError(f"{fuente}: hay pesos negativos.")
    return peso.astype(float)

def _pesos_parciales(serie, fuente):
    bruto = serie.astype(str).str.strip()
    limpio = bruto.str.replace(r"[%,]", "", regex=True)
    peso = pd.to_numeric(limpio, errors="coerce")
    vacios = serie.isna() | bruto.eq("") | bruto.str.lower().isin(("nan", "none", "n/a", "--", "-"))
    invalidos = ~vacios & peso.isna()
    if invalidos.any():
        raise RuntimeError(f"{fuente}: hay pesos ilegibles en {int(invalidos.sum())} posiciones.")
    if not np.isfinite(peso.dropna().to_numpy(dtype=float)).all():
        raise RuntimeError(f"{fuente}: hay pesos no finitos.")
    return peso.astype(float)

def _pesos_qqq(df, fuente, permitir_vacios=False):
    peso = _pesos_parciales(df["Weight"], fuente)
    if peso.isna().any() and not permitir_vacios:
        raise RuntimeError(f"{fuente}: hay pesos vacíos.")
    tipo = df["Tipo"].fillna("").astype(str).str.strip().str.lower()
    nombre = df["Empresa"].fillna("").astype(str).str.strip().str.upper()
    vencimiento = df["Vencimiento"] if "Vencimiento" in df else pd.Series("", index=df.index)
    vencimiento = vencimiento.map(iso)
    for i in peso.index[peso.lt(0).fillna(False)]:
        if tipo.loc[i] != "synthetic cash" or not re.match(r"^CONTRA\s+FUTURE\b", nombre.loc[i]):
            raise RuntimeError(f"{fuente}: hay pesos negativos que no son un contra-futuro identificado.")
        fecha = vencimiento.loc[i]
        if not fecha:
            raise RuntimeError(f"{fuente}: el contra-futuro negativo no informa vencimiento.")
        pares = tipo.str.contains(r"\bfuture\b", regex=True) & tipo.ne("synthetic cash") & vencimiento.eq(fecha) & peso.gt(0)
        if int(pares.sum()) != 1 or not np.isclose(float(peso.loc[i]), -float(peso.loc[pares].iloc[0]), rtol=1e-5, atol=1e-6):
            raise RuntimeError(f"{fuente}: el contra-futuro negativo no coincide con un futuro positivo del mismo vencimiento.")
    return peso

def _valor_mercado(serie, fuente):
    bruto = serie.astype(str).str.strip()
    limpio = bruto.str.replace(r"[$,]", "", regex=True)
    valores = pd.to_numeric(limpio, errors="coerce")
    vacios = serie.isna() | bruto.eq("") | bruto.str.lower().isin(("nan", "none", "n/a", "--", "-"))
    invalidos = ~vacios & valores.isna()
    if invalidos.any() or not np.isfinite(valores.dropna().to_numpy(dtype=float)).all():
        raise RuntimeError(f"{fuente}: hay valores de mercado ilegibles o no finitos.")
    return valores.astype(float)

def _es_efectivo_sin_peso(fila):
    ticker = str(fila.get("Ticker", "") or "").strip().upper()
    nombre = str(fila.get("Empresa", fila.get("Name", "")) or "").replace("&amp;", "&").strip().upper()
    tipo = str(fila.get("Tipo", "") or "").strip().lower()
    if re.fullmatch(r"(?:U\.?S\.?\s+)?DOLLARS?|USD|CASH|CASH\s*(?:AND|&)\s*EQUIVALENTS", nombre):
        return True
    return ticker in EFEC and tipo in ("cash", "cash equivalent", "cash equivalents", "cash and equivalents")

def _es_pendiente_dividendos(fila):
    nombre = str(fila.get("Empresa", fila.get("Name", "")) or "").replace("&amp;", "&").strip().upper()
    return bool(re.search(r"\bPENDING\s+DIVIDENDS?\b", nombre))

def _completar_posicion_sin_tna(df, fuente, qqq=False):
    peso = _pesos_qqq(df, fuente, permitir_vacios=True) if qqq else _pesos_parciales(df["Weight"], fuente)
    faltan = peso.isna()
    if not faltan.any():
        return (_pesos_qqq(df, fuente) if qqq else _pesos(df["Weight"], fuente)), 0.0
    conocidas = df.apply(lambda fila: _es_efectivo_sin_peso(fila) or _es_pendiente_dividendos(fila), axis=1)
    if (~conocidas[faltan]).any():
        raise RuntimeError(f"{fuente}: hay posiciones sin %TNA que no están identificadas como efectivo o dividendos pendientes.")
    cv = col(df, ["marketvaluebase", "marketvalue", "valormercado"])
    if not cv:
        raise RuntimeError(f"{fuente}: no se puede ponderar la posición sin %TNA; falta el valor de mercado.")
    mv = _valor_mercado(df[cv], fuente)
    if mv.isna().any() or (mv.loc[faltan] <= 0).any():
        raise RuntimeError(f"{fuente}: no se puede ponderar la posición sin %TNA; faltan valores de mercado positivos.")
    base_mv, sin_tna_mv = float(mv.loc[~faltan].sum()), float(mv.loc[faltan].sum())
    total_mv, suma_pesos = base_mv + sin_tna_mv, float(peso.loc[~faltan].sum())
    if base_mv <= 0 or sin_tna_mv <= 0 or total_mv <= 0:
        raise RuntimeError(f"{fuente}: valores de mercado incompatibles para ponderar la posición sin %TNA.")
    residual = 100.0 - suma_pesos
    if residual < -TOL_FUENTE or residual > 100.0:
        raise RuntimeError(f"{fuente}: las posiciones conocidas suman {suma_pesos:.4f}% y dejan una diferencia incompatible.")
    ajustado = peso.copy()
    if residual <= 1e-9 and sin_tna_mv > 0:
        if not qqq:
            faltantes = df.loc[faltan, [c for c in ("Ticker", "Empresa", "Tipo", cv) if c in df]].to_dict("records")
            peso_mercado = 100.0 * sin_tna_mv / total_mv if total_mv > 0 else None
            raise RuntimeError(
                f"{fuente}: una posición sin %TNA es material y los pesos conocidos ya cierran en 100%; "
                f"no se oculta la posición. Diagnóstico: peso por valor de mercado={peso_mercado:.8f}%; "
                f"posiciones sin %TNA={faltantes}"
            )
        # QQQ: el emisor puede redondear las posiciones informadas a 100%
        # y omitir el %TNA de USD Pending Dividends. Se deriva ese saldo por
        # valor de mercado y se reescala el resto de forma proporcional.
        residual = 100.0 * sin_tna_mv / total_mv
        if not (0 < residual <= 100.0) or suma_pesos <= 0:
            faltantes = df.loc[faltan, [c for c in ("Ticker", "Empresa", "Tipo", cv) if c in df]].to_dict("records")
            raise RuntimeError(
                f"{fuente}: no se puede derivar una ponderación coherente desde el valor de mercado; "
                f"posiciones sin %TNA={faltantes}"
            )
        ajustado.loc[~faltan] = peso.loc[~faltan] * ((100.0 - residual) / suma_pesos)
    else:
        ajustado.loc[~faltan] = peso.loc[~faltan]
    pct_derivado = residual
    ajustado.loc[faltan] = mv.loc[faltan] / sin_tna_mv * residual
    resultado = _pesos_qqq(df.assign(Weight=ajustado), fuente) if qqq else _pesos(ajustado, fuente)
    if abs(float(resultado.sum()) - 100) > TOL_FUENTE:
        raise RuntimeError(f"{fuente}: las posiciones conocidas más las derivadas suman {resultado.sum():.4f}%, fuera de tolerancia.")
    return resultado, pct_derivado

def _duplicados(df, col_ticker, fuente, col_tipo=None):
    tk = df[col_ticker].fillna("").astype(str).str.strip().str.upper()
    if col_tipo:
        tk = tk + "\0" + df[col_tipo].fillna("").astype(str).str.strip().str.upper()
    dups = tk.ne("") & tk.duplicated(keep=False)
    if dups.any():
        nombres = sorted(set(tk[dups].tolist()))
        raise RuntimeError(f"{fuente}: símbolos repetidos en la fuente: {', '.join(nombres[:8])}.")

def _clave_categoria(fuente, clase, etiqueta):
    slug = re.sub(r"[^A-Z0-9]+", "_", str(etiqueta).upper()).strip("_")[:32] or "SIN_DETALLE"
    return f"__{fuente}_{clase}_{slug}"

def _validar_tabla_qqq(df, fuente, minimo=50):
    if len(df) < minimo:
        raise RuntimeError(f"{fuente}: tabla incompleta ({len(df)} filas; se esperaban al menos {minimo}).")
    peso = _pesos(df["Weight"], fuente)
    if peso.sum() > 100 + 1e-6 or 100 - peso.sum() > TOL_FUENTE:
        raise RuntimeError(f"{fuente}: los pesos suman {peso.sum():.4f}%, fuera de tolerancia.")
    if 100 - peso.sum() < -1e-6:
        raise RuntimeError(f"{fuente}: los pesos superan 100% ({peso.sum():.4f}%).")
    return float(peso.sum())

def _validar_tabla_qqq_completa(df, fuente, minimo=50):
    if len(df) < minimo:
        raise RuntimeError(f"{fuente}: tabla incompleta ({len(df)} filas; se esperaban al menos {minimo}).")
    peso = _pesos_qqq(df, fuente)
    suma = float(peso.sum())
    if suma > 100 + 1e-6 or 100 - suma > TOL_FUENTE:
        raise RuntimeError(f"{fuente}: los pesos suman {suma:.4f}%, fuera de tolerancia.")
    return suma

def _elegir_qqq(candidatos):
    validos = []
    for tabla, fecha in candidatos:
        try:
            suma = _validar_tabla_qqq(tabla, "QQQ")
        except RuntimeError:
            continue
        pesos = _pesos(tabla["Weight"], "QQQ")
        firma = tuple((str(t).strip().upper(), float(w)) for t, w in zip(tabla["Ticker"], pesos))
        if not any(f == firma for _, _, f in validos):
            validos.append((tabla, fecha, firma, abs(100 - suma)))
    if not validos:
        raise RuntimeError("QQQ: no se encontró una tabla oficial completa con pesos no negativos que cierren en 100%.")
    validos.sort(key=lambda x: x[3])
    if len(validos) > 1 and abs(validos[0][3] - validos[1][3]) < 1e-9:
        raise RuntimeError("QQQ: hay más de una tabla completa igualmente plausible; fuente ambigua.")
    return validos[0][0], validos[0][1]

# ---------- descargas (única parte con red) ----------
def spy_bytes():
    H = {"User-Agent": UA, "Accept": "*/*", "Referer": "https://www.ssga.com/us/en/intermediary/etfs/spdr-sp-500-etf-trust-spy"}
    s = requests.Session(); s.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])))
    pre = "https://www.ssga.com/us/en/"; fin = "library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx"
    for u in (pre + "intermediary/" + fin, pre + "individual/" + fin, pre + "institutional/etfs/" + fin, "https://www.ssga.com/" + fin):
        try:
            r = s.get(u, headers=H, timeout=30)
            if r.status_code == 200 and len(r.content) > 10000 and r.content[:2] == b"PK": return r.content
        except requests.RequestException: pass
    raise RuntimeError("SSGA no entregó un .xlsx válido (posible bloqueo de IP o cambio de ruta).")

def pw_listo():
    if importlib.util.find_spec("playwright") is None:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright"], check=True)
    if not glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*")):
        subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True, capture_output=True)

async def contexto(nav):
    c = await nav.new_context(user_agent=UA)
    async def bloquear(route):
        r = route.request
        if r.resource_type in ("image", "media", "font") or any(d in r.url for d in BLOQ): return await route.abort()
        await route.continue_()
    await c.route("**/*", bloquear)
    return c

async def qqq_web(nav):
    """Abre la página pública de QQQ, pulsa See all holdings y captura la respuesta completa."""
    ctx = await contexto(nav); hits = []; errores = []; pg = await ctx.new_page()
    async def on_resp(r):
        try:
            if not _es_api_qqq(r.url):
                return
            if r.status != 200:
                errores.append(f"holdings oficial: HTTP {r.status}")
                return
            hits.append(_tabla_qqq_oficial(await r.json()))
        except Exception as e:
            errores.append(f"holdings oficial: {type(e).__name__}: {e}")
    try:
        await pg.goto(LANDINGS[0], wait_until="domcontentloaded", timeout=45000)
        boton = pg.get_by_text(re.compile(r"^See all holdings$", re.I)).last
        try:
            await boton.scroll_into_view_if_needed(timeout=10000)
            pg.on("response", on_resp)  # escuchar únicamente las respuestas posteriores al clic
            await boton.click(timeout=15000)
        except Exception as e:
            raise RuntimeError(f"No se pudo abrir 'See all holdings' en Invesco: {type(e).__name__}: {e}") from e
        # El top 10 aparece primero. El botón abre el listado completo y dispara
        # la consulta que contiene todas las posiciones; se valida el total declarado.
        for _ in range(60):
            if hits:
                return hits[-1]
            await pg.wait_for_timeout(500)
        detalle = "; ".join(dict.fromkeys(errores[-8:]))
        raise RuntimeError("Invesco no entregó la tabla completa tras pulsar 'See all holdings'"
                           + (f": {detalle}" if detalle else "."))
    finally:
        await ctx.close()

async def brk_web(nav):
    err = None
    ctx = await contexto(nav)
    try:
        pg = await ctx.new_page()
        for intento in range(4):                       # carga inicial y hasta tres recargas
            try:
                if intento == 0:
                    await pg.goto("https://www.cnbc.com/berkshire-hathaway-portfolio/",
                                  wait_until="domcontentloaded", timeout=45000)
                else:
                    await pg.reload(wait_until="domcontentloaded", timeout=45000)
                try:
                    await pg.locator("#onetrust-accept-btn-handler").click(timeout=3000)
                except Exception:
                    pass
                await pg.wait_for_selector("table", timeout=25000, state="attached")
                for _ in range(4):
                    await pg.mouse.wheel(0, 1200)
                    await pg.wait_for_timeout(600)

                async def leer():
                    tablas = await pg.locator("table").evaluate_all("t => t.map(x => x.outerHTML)")
                    cuerpo = await pg.locator("body").inner_text()
                    cuerpo += "\n" + (await pg.evaluate("document.body.textContent") or "")
                    return tablas, cuerpo

                # CNBC muestra primero un DOM parcial. La presencia de filas y de
                # alguna fila TOTAL no garantiza que todas las posiciones estén cargadas.
                # Se acepta únicamente cuando el parser completo concilia posiciones,
                # TOTAL, efectivo, capitalización y fechas; mientras tanto se espera
                # en la misma página para dar tiempo a que termine la carga asíncrona.
                for segundo in range(15):
                    tablas, cuerpo = await leer()
                    try:
                        proc_brk(tablas, cuerpo)
                        return tablas, cuerpo
                    except Exception as e:
                        err = e
                    if segundo < 14:
                        await pg.wait_for_timeout(1000)
            except Exception as e:
                err = e

            if intento < 3:
                print(f"CNBC: la tabla todavía no está completa; se recarga ({intento + 1}/3).")
                await pg.wait_for_timeout(1500)
    finally:
        await ctx.close()
    raise RuntimeError(f"CNBC no entregó una tabla válida tras 4 intentos y hasta 60 s de espera: {err}")

URL_SUBS = "https://www.berkshirehathaway.com/subs/sublinks.html"
SUBS_MIN_ENLACES = 20
SUBS_INTENTOS = 3
SUBS_ENLACES_GENERICOS = {
    "click here", "click here to find out more", "open a support ticket",
    "privacy policy", "terms of use", "terms and conditions",
}

def clave_alfabetica_subs(nombre):
    import unicodedata
    normalizado = unicodedata.normalize("NFKD", str(nombre))
    return "".join(c for c in normalizado if not unicodedata.combining(c)).casefold()


def ordenar_subsidiarias_columnas(enlaces):
    # Las columnas originales forman una secuencia alfabética continua al concatenarlas:
    # la izquierda llega hasta IMC y la derecha continúa desde International. Ordenar
    # por nombre evita errores cuando Berkshire muestra celdas sin hipervínculo.
    return sorted(enlaces, key=lambda item: clave_alfabetica_subs(item["texto"]))


def extraer_subsidiarias(html, pagina=URL_SUBS):
    titulo = re.search(r"<title\b[^>]*>(.*?)</title\s*>", html, re.I | re.S)
    titulo = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", titulo.group(1)))).strip().casefold() if titulo else ""
    if "links to berkshire hathaway sub. companies" not in titulo:
        raise RuntimeError("El sitio oficial no entregó el directorio esperado de subsidiarias.")
    if not re.search(r"</body\s*>.*</html\s*>\s*$", html, re.I | re.S):
        raise RuntimeError("El directorio oficial está incompleto: faltan los cierres del documento HTML.")

    resultado, destinos = [], set()
    for atributos, contenido in re.findall(r"<a\b([^>]*)>(.*?)</a\s*>", html, re.I | re.S):
        href = re.search(r"\bhref\s*=\s*(['\"])(.*?)\1", atributos, re.I | re.S)
        nombre = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", contenido))).strip()
        if not href or not nombre or nombre.casefold() in SUBS_ENLACES_GENERICOS:
            continue
        url = urljoin(pagina, unescape(href.group(2).strip()))
        partes = urlparse(url)
        host = (partes.hostname or "").lower()
        if (partes.scheme not in ("http", "https") or not host
                or host == "berkshirehathaway.com" or host.endswith(".berkshirehathaway.com")):
            continue
        destino = url.split("#", 1)[0].rstrip("/")
        if destino in destinos:
            continue
        destinos.add(destino)
        resultado.append({"texto": nombre, "href": url})
    if len(resultado) < SUBS_MIN_ENLACES:
        raise RuntimeError(
            f"El directorio oficial parece incompleto: {len(resultado)} enlaces externos válidos "
            f"(mínimo {SUBS_MIN_ENLACES})."
        )
    return ordenar_subsidiarias_columnas(resultado)

def descargar_subsidiarias():
    ultimo_error = None
    for intento in range(SUBS_INTENTOS):
        try:
            respuesta = requests.get(URL_SUBS, headers={"User-Agent": UA}, timeout=30)
            respuesta.raise_for_status()
            destino = urlparse(respuesta.url)
            if destino.scheme != "https" or destino.hostname not in ("berkshirehathaway.com", "www.berkshirehathaway.com"):
                raise RuntimeError("El directorio de subsidiarias redirigió fuera del sitio oficial.")
            return extraer_subsidiarias(respuesta.text, respuesta.url)
        except (requests.RequestException, RuntimeError) as error:
            ultimo_error = error
            if intento + 1 < SUBS_INTENTOS:
                time.sleep(2 * (intento + 1))
    raise RuntimeError(
        f"No se pudo validar el directorio oficial tras {SUBS_INTENTOS} intentos: {ultimo_error}"
    ) from ultimo_error

async def subs_web(nav):
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(None, descargar_subsidiarias)
    except Exception as error_http:
        ctx = await nav.new_context(user_agent=UA)
        try:
            pg = await ctx.new_page()
            ultimo_error = error_http
            for intento in range(SUBS_INTENTOS):
                try:
                    respuesta = await pg.goto(URL_SUBS, wait_until="domcontentloaded", timeout=30000)
                    if respuesta is not None and respuesta.status >= 400:
                        raise RuntimeError(f"HTTP {respuesta.status}")
                    destino = urlparse(pg.url)
                    if destino.scheme != "https" or destino.hostname not in (
                        "berkshirehathaway.com", "www.berkshirehathaway.com"
                    ):
                        raise RuntimeError("El directorio de subsidiarias redirigió fuera del sitio oficial.")
                    return extraer_subsidiarias(await pg.content(), pg.url)
                except Exception as error:
                    ultimo_error = error
                    if intento + 1 < SUBS_INTENTOS:
                        await pg.wait_for_timeout(2000 * (intento + 1))
            raise RuntimeError(
                f"No se pudo validar el directorio oficial por HTTP ni navegador: {ultimo_error}"
            ) from ultimo_error
        finally:
            await ctx.close()

LANDINGS = ("https://www.invesco.com/qqq-etf/en/about.html",)

def hold_df(h):  # lista JSON de posiciones -> tabla estándar
    df = pd.json_normalize(h); ct, cp, cn, cy = col(df, KT), col(df, KP), col(df, KN), col(df, KY)
    if not (ct and cp):
        faltan = [nombre for presente, nombre in ((ct, "símbolo"), (cp, "peso")) if not presente]
        detalle = " y ".join(faltan)
        raise RuntimeError(f"JSON sin columna de {detalle}: {list(df.columns)}")
    out = pd.DataFrame({"Ticker": df[ct], "Empresa": df[cn] if cn else "", "Tipo": df[cy] if cy else "", "Weight": df[cp]})
    cv, ce = col(df, ["marketvaluebase", "marketvalue"]), col(df, ["contractexpirydate"])
    if cv: out["Valor mercado"] = df[cv]
    if ce: out["Vencimiento"] = df[ce]
    return out

def _es_api_qqq(url):
    p = urlparse(url); q = parse_qs(p.query)
    return (p.scheme == "https" and p.hostname == "dng-api.invesco.com"
            and p.path == "/cache/v1/accounts/en_US/shareclasses/46090E103/holdings/fund"
            and q.get("idType") == ["cusip"] and q.get("productType") == ["ETF"])

def _tabla_qqq_oficial(data):
    if not isinstance(data, dict) or not isinstance(data.get("holdings"), list):
        raise RuntimeError("QQQ Invesco: la respuesta oficial no contiene la lista holdings.")
    filas = data["holdings"]
    total = data.get("totalNumberOfHoldings")
    if isinstance(total, bool) or not isinstance(total, (int, float)) or not float(total).is_integer() or int(total) != len(filas):
        raise RuntimeError(f"QQQ Invesco: recuento incompleto ({len(filas)} filas frente a totalNumberOfHoldings={total}).")
    fecha = iso(data.get("effectiveDate"))
    if not fecha:
        raise RuntimeError("QQQ Invesco: la respuesta oficial no informa effectiveDate.")
    if len(filas) < 50 or not all(isinstance(f, dict) for f in filas):
        raise RuntimeError(f"QQQ Invesco: tabla incompleta o inválida ({len(filas)} filas).")
    tabla = hold_df(filas)
    tabla["Ticker"] = tabla["Ticker"].fillna("").astype(str).str.strip()
    tabla["Empresa"] = tabla["Empresa"].fillna("").astype(str).str.strip()
    tabla["Tipo"] = tabla["Tipo"].fillna("").astype(str).str.strip()
    if (tabla["Ticker"].eq("") & tabla["Empresa"].eq("")).any():
        raise RuntimeError("QQQ Invesco: hay posiciones sin símbolo ni nombre.")
    pesos, derivado = _completar_posicion_sin_tna(tabla, "QQQ Invesco", qqq=True)
    tabla["Weight"] = pesos
    _validar_tabla_qqq_completa(tabla, "QQQ Invesco")
    tabla.attrs["peso_sin_tna_derivado"] = float(derivado)
    return tabla, fecha

def qqq_api():
    u = "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/46090E103/holdings/fund?idType=cusip&productType=ETF"
    r = requests.get(
        u,
        headers={"User-Agent": UA_INVESCO, "Accept": "application/json"},
        timeout=30,
    )
    if r.status_code != 200:
        raise RuntimeError(f"API oficial de Invesco: HTTP {r.status_code}")
    if not _es_api_qqq(r.url):
        raise RuntimeError(f"API oficial de Invesco redirigió fuera de holdings/fund: {r.url}")
    return _tabla_qqq_oficial(r.json())

def qqq_csv():  # respaldo: descarga directa del CSV oficial de posiciones
    u = "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0?audienceType=Investor&action=download&ticker=QQQ"
    ultimo = None
    for intento, espera in enumerate((0, 2, 5), start=1):
        if espera: time.sleep(espera)
        try:
            r = requests.get(u, headers={"User-Agent": UA_INVESCO, "Accept": "text/csv,*/*"}, timeout=20)
            if r.status_code != 200 or len(r.content) < 2000:
                raise RuntimeError(f"HTTP {r.status_code} ({len(r.content)} bytes)")
            if not re.match(r"^https?://www\.invesco\.com/.*/holdings/", r.url, re.I):
                raise RuntimeError(f"El CSV de Invesco redirigió fuera del endpoint de posiciones: {r.url}")
            df = pd.read_csv(io.StringIO(r.text)); ct, cp, cn, cf = col(df, ["holdingticker"] + KT), col(df, KP), col(df, ["name"] + KN), col(df, ["date", "asofdate"])
            cy, cv, ce = col(df, KY), col(df, ["marketvaluebase", "marketvalue"]), col(df, ["contractexpirydate"])
            if not (ct and cp and (cn or cy)): raise RuntimeError("CSV oficial de Invesco sin columnas de símbolo, peso e identificación del instrumento")
            tk = df[ct].fillna("").astype(str).str.strip()
            out = pd.DataFrame({"Ticker": tk, "Empresa": df[cn].fillna("").astype(str) if cn else "",
                                "Tipo": df[cy].fillna("").astype(str) if cy else "", "Weight": df[cp]})
            if cv: out["Valor mercado"] = df[cv]
            if ce: out["Vencimiento"] = df[ce]
            out = out[out[["Ticker", "Empresa", "Tipo", "Weight"]].astype(str).apply(lambda row: any(v.strip() for v in row), axis=1)].copy()
            out["Weight"], derivado = _completar_posicion_sin_tna(out, "CSV oficial de Invesco", qqq=True)
            _validar_tabla_qqq_completa(out, "CSV oficial de Invesco")
            fecha = iso(df[cf].iloc[0]) if cf else None
            if not fecha: raise RuntimeError("CSV oficial de Invesco sin fecha efectiva.")
            out.attrs["peso_sin_tna_derivado"] = float(derivado)
            return out, fecha
        except (requests.RequestException, RuntimeError, ValueError, UnicodeError) as e:
            ultimo = e
    raise RuntimeError(f"CSV oficial de Invesco: 3 intentos fallidos; último error: {ultimo}")

def chrome_listo():
    if importlib.util.find_spec("selenium") is None: subprocess.run([sys.executable, "-m", "pip", "install", "-q", "selenium"], check=True)
    if not os.path.exists("/usr/bin/google-chrome"):
        subprocess.run(["bash", "-c", "wget -q -O /tmp/gc.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && apt-get update -qq && apt-get install -y -qq /tmp/gc.deb"], check=True, capture_output=True)

def qqq_selenium():  # último respaldo: navegador real y clic en See all holdings
    chrome_listo()
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    o = Options(); o.binary_location = "/usr/bin/google-chrome"
    for a in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu",
              "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
              "--disable-extensions", "--window-size=1920,1080", "--lang=en-US",
              "--user-data-dir=/tmp/selenium-qqq-profile"):
        o.add_argument(a)
    o.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    d = webdriver.Chrome(service=Service(), options=o); errores = []
    try:
        d.execute_cdp_cmd("Network.enable", {})
        d.get(LANDINGS[0])
        boton = WebDriverWait(d, 25).until(lambda driver: next(
            (el for el in driver.find_elements(By.XPATH,
             "//*[self::button or self::a][contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'see all holdings')]")
             if el.is_displayed()), None))
        d.execute_script("arguments[0].scrollIntoView({block:'center'});", boton)
        try:
            d.get_log("performance")  # descartar la respuesta inicial del top 10
        except Exception:
            pass
        boton.click()
        time.sleep(3)
        pendientes = {}
        for e in d.get_log("performance"):
            try:
                m = json.loads(e["message"])["message"]
            except Exception:
                continue
            metodo, p = m.get("method"), m.get("params", {})
            if metodo == "Network.responseReceived":
                response = p.get("response", {})
                url = response.get("url", "")
                if _es_api_qqq(url):
                    if response.get("status") == 200:
                        pendientes[p["requestId"]] = url
                    else:
                        errores.append(f"holdings oficial HTTP {response.get('status')}")
            elif metodo == "Network.loadingFinished" and p.get("requestId") in pendientes:
                request_id = p["requestId"]
                try:
                    cuerpo = d.execute_cdp_cmd("Network.getResponseBody", {"requestId": request_id}).get("body", "")
                    return _tabla_qqq_oficial(json.loads(cuerpo))
                except Exception as e:
                    errores.append(f"respuesta oficial incompleta: {type(e).__name__}: {e}")
                finally:
                    pendientes.pop(request_id, None)
        for request_id in list(pendientes):
            try:
                cuerpo = d.execute_cdp_cmd("Network.getResponseBody", {"requestId": request_id}).get("body", "")
                return _tabla_qqq_oficial(json.loads(cuerpo))
            except Exception as e:
                errores.append(f"respuesta oficial incompleta: {type(e).__name__}: {e}")
        raise RuntimeError("No se recibió la respuesta completa de holdings después del clic: " + "; ".join(errores[-8:]))
    finally:
        d.quit()

async def qqq_total(nav, loop):
    errs = []
    # Invesco bloquea User-Agent de navegador (HTTP 406); consultar primero su API
    # oficial con identificación de aplicación. La página queda como respaldo.
    try: return await loop.run_in_executor(None, qqq_api)
    except Exception as e: errs.append(f"API oficial directa: {e}")
    try: return await qqq_web(nav)
    except Exception as e: errs.append(f"API oficial en navegador: {e}")
    try: return await loop.run_in_executor(None, qqq_csv)
    except Exception as e: errs.append(f"descarga directa: {e}")
    for nombre, fn in (("Chrome", qqq_selenium),):
        try: return await loop.run_in_executor(None, fn)
        except Exception as e: errs.append(f"{nombre}: {e}")
    raise RuntimeError(" | ".join(errs))

def bajar_resultados_brk():
    informes = "https://www.berkshirehathaway.com/reports.html"
    sesion = requests.Session()
    sesion.mount("https://", HTTPAdapter(max_retries=Retry(
        total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504]
    )))
    cabeceras = {"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"}

    def es_oficial(url):
        partes = urlparse(url)
        return partes.scheme == "https" and partes.hostname == "www.berkshirehathaway.com"

    def obtener(url):
        if not es_oficial(url):
            raise RuntimeError("Berkshire: se rechazó un enlace fuera del sitio oficial.")
        respuesta = sesion.get(url, headers=cabeceras, timeout=30)
        if not es_oficial(respuesta.url):
            raise RuntimeError("Berkshire: la descarga redirigió fuera del sitio oficial.")
        respuesta.raise_for_status()
        return respuesta

    # El índice oficial define el último trimestre publicado; no se infiere por calendario.
    try:
        pagina = obtener(informes).text
    except requests.RequestException as e:
        raise RuntimeError(f"Berkshire: no se pudo consultar el índice oficial; no se usa un trimestre supuesto. {e}") from e

    candidatos = []
    for href in re.findall(r"""href\s*=\s*["']([^"']+)["']""", pagina, re.I):
        m = re.search(r"links(1st|2nd|3rd)qtr(\d{2})\.html", href, re.I)
        if not m:
            continue
        trimestre = {"1st": 1, "2nd": 2, "3rd": 3}[m.group(1).lower()]
        dos_digitos = int(m.group(2))
        anio = 1900 + dos_digitos if dos_digitos >= 80 else 2000 + dos_digitos
        url = urljoin(informes, href)
        if es_oficial(url):
            candidatos.append((anio, trimestre, url))

    if not candidatos:
        raise RuntimeError("Berkshire: el índice oficial no contiene informes trimestrales identificables; no se infiere uno por calendario.")

    anio, trimestre, pagina_trimestral = max(candidatos)
    try:
        html = obtener(pagina_trimestral).text
        pdfs = [urljoin(pagina_trimestral, href) for href in
                re.findall(r"""href\s*=\s*["']([^"']+\.pdf(?:\?[^"']*)?)["']""", html, re.I)]
        if len(pdfs) != 1:
            raise RuntimeError(
                f"Berkshire Q{trimestre} {anio}: el último informe listado debe enlazar un único PDF oficial; se encontraron {len(pdfs)}."
            )
        fuente_pdf = pdfs[0]
        respuesta = obtener(fuente_pdf)
    except requests.RequestException as e:
        raise RuntimeError(
            f"Berkshire Q{trimestre} {anio}: no se pudo descargar el último informe listado; no se reemplazó por uno anterior. {e}"
        ) from e

    if len(respuesta.content) > 20_000_000 or not respuesta.content.startswith(b"%PDF"):
        raise RuntimeError("Berkshire: el último informe trimestral descargado no es un PDF válido.")
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError("Berkshire: falta pypdf para leer el informe trimestral oficial.") from e
    lector = PdfReader(io.BytesIO(respuesta.content))
    texto = "\n".join(p.extract_text() or "" for p in lector.pages)
    return procesar_resultados_brk(texto, trimestre, anio, fuente_pdf)

async def traer():
    pw_listo()
    from playwright.async_api import async_playwright
    loop = asyncio.get_running_loop()
    async with async_playwright() as p:
        nav = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        try: r = await asyncio.gather(loop.run_in_executor(None, spy_bytes), qqq_total(nav, loop), brk_web(nav), subs_web(nav), loop.run_in_executor(None, descargar_sectores_spdr), return_exceptions=True)
        finally: await nav.close()
    for n, x in zip(("SPY (State Street)", "QQQ (Invesco)", "BRK (CNBC)"), r[:3]):
        if isinstance(x, Exception): raise RuntimeError(f"{n}: {x}")
    sector_map = {} if isinstance(r[4], Exception) else r[4]
    if isinstance(r[4], Exception): print(f"Select Sector SPDR no disponible; se usa fuente secundaria: {r[4]}")
    return dict(spy=r[0], qqq=r[1], brk=r[2], subs=None if isinstance(r[3], Exception) else r[3], subs_err=str(r[3]) if isinstance(r[3], Exception) else "", sector_map=sector_map)

# ---------- procesamiento puro (sin red) ----------
SECTORES_SPDR = {
    "XLE": "Energía", "XLB": "Materiales", "XLI": "Industrial",
    "XLY": "Consumo discrecional", "XLP": "Consumo básico", "XLV": "Salud",
    "XLF": "Finanzas", "XLK": "Tecnología",
    "XLC": "Comunicación", "XLU": "Servicios públicos", "XLRE": "Inmobiliario",
}

def descargar_sectores_spdr():
    # Precarga el motor antes de abrir hilos: evita carreras de importación de openpyxl en la primera lectura.
    import openpyxl
    # Cada Select Sector SPDR replica un sector GICS; sus posiciones identifican el sector oficial de cada acción.
    def descargar(item):
        ticker, sector = item
        fin = f"library-content/products/fund-data/etfs/us/holdings-daily-us-en-{ticker.lower()}.xlsx"
        base = "https://www.ssga.com/us/en/"
        cab = {"User-Agent": UA, "Accept": "*/*", "Referer": f"https://www.ssga.com/us/en/intermediary/etfs/state-street-select-sector-spdr-etf-{ticker.lower()}"}
        for url in (base+"intermediary/"+fin, base+"individual/"+fin, base+"institutional/etfs/"+fin, "https://www.ssga.com/"+fin):
            try:
                resp = requests.get(url, headers=cab, timeout=25)
                if resp.status_code == 200 and len(resp.content)>5000 and resp.content[:2]==b"PK":
                    raw = pd.read_excel(io.BytesIO(resp.content), header=None)
                    h = next((i for i in range(min(20,len(raw))) if "Ticker" in set(raw.iloc[i].astype(str).str.strip())), None)
                    if h is None: raise RuntimeError(f"{ticker}: no se encontró columna Ticker.")
                    df = raw.iloc[h+1:].copy(); df.columns = raw.iloc[h].astype(str).str.strip()
                    ct = col(df, ["ticker"])
                    if not ct: raise RuntimeError(f"{ticker}: falta columna Ticker.")
                    valores = df[ct].fillna("").astype(str).str.strip().str.upper()
                    return sector, [canon(t) for t in valores if t and t not in ("NAN","NONE","-","CASH","USD")]
            except requests.RequestException:
                continue
        raise RuntimeError(f"{ticker}: State Street no entregó posiciones válidas.")
    resultado = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for sector, tickers in pool.map(descargar, SECTORES_SPDR.items()):
            for ticker in tickers:
                previo = resultado.get(ticker)
                if previo and previo != sector:
                    raise RuntimeError(f"{ticker}: aparece en dos sectores SPDR ({previo} y {sector}).")
                resultado[ticker] = sector
    if len(resultado) < 450:
        raise RuntimeError(f"Mapa sectorial SPDR incompleto: {len(resultado)} acciones.")
    return resultado

def normalizar_sector_gics(valor):
    if not valor or pd.isna(valor): return None
    clave = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(valor).casefold()).encode("ascii", "ignore").decode("ascii"))
    sectores = {
        "energy": "Energía", "energia": "Energía",
        "materials": "Materiales", "basicmaterials": "Materiales", "materiales": "Materiales",
        "industrials": "Industrial", "industrial": "Industrial",
        "consumerdiscretionary": "Discrecional", "consumercyclical": "Discrecional",
        "consumodiscrecional": "Discrecional", "discrecional": "Discrecional",
        "consumerstaples": "Básico", "consumerdefensive": "Básico",
        "consumobasico": "Básico", "basico": "Básico",
        "healthcare": "Salud", "salud": "Salud",
        "financials": "Finanzas", "financialservices": "Finanzas", "finanzas": "Finanzas",
        "informationtechnology": "Tecnología", "technology": "Tecnología", "tecnologia": "Tecnología",
        "communicationservices": "Comunicación", "communications": "Comunicación", "comunicacion": "Comunicación",
        "utilities": "Utilidades", "serviciospublicos": "Utilidades", "utilidades": "Utilidades",
        "realestate": "Inmobiliario", "inmobiliario": "Inmobiliario",
    }
    return sectores.get(clave)

def resolver_sectores(S, Q, B, sector_map=None):
    # Select Sector SPDR es la fuente primaria; Yahoo completa cualquier acción nueva o fuera del S&P 500.
    resultado = {t: normalizar_sector_gics(v) for t, v in (sector_map or {}).items() if normalizar_sector_gics(v)}
    resultado.update(S.get("sectores", {}))
    tickers = set(S["w"].index) | set(Q["w"].index) | set(B["w"].index)
    faltantes = sorted(t for t in tickers if t and t != "EFECTIVO" and t not in EFEC and not str(t).startswith("__") and t not in resultado)
    if faltantes:
        import yfinance as yf
        alias_yahoo = {"FISV": "FI", "BRK": "BRK-B"}
        def ticker_yahoo(ticker):
            if ticker in alias_yahoo: return alias_yahoo[ticker]
            if re.match(r"^\d{4}:TYO$", ticker): return ticker.replace(":TYO", ".T")
            return ticker.replace(".", "-")
        def consultar(ticker):
            simbolo = ticker_yahoo(ticker)
            try:
                info = yf.Ticker(simbolo).info
                sector = normalizar_sector_gics(info.get("sector"))
                if not sector:
                    sector = normalizar_sector_gics(info.get("sectorDisp"))
                return ticker, sector
            except Exception:
                return ticker, None
        with ThreadPoolExecutor(max_workers=6) as pool:
            for ticker, sector in pool.map(consultar, faltantes):
                if sector: resultado[ticker] = sector
    sin_clasificar = sorted(t for t in tickers if t and t != "EFECTIVO" and t not in EFEC and not str(t).startswith("__") and t not in resultado)
    if sin_clasificar:
        raise RuntimeError("Actualización cancelada: no se pudo verificar el sector GICS de: " + ", ".join(sin_clasificar))
    print(f"Clasificación GICS verificada: {len(resultado)} símbolos empresariales; 11 sectores posibles.")
    return resultado

def proc_spy(b):
    raw = pd.read_excel(io.BytesIO(b), header=None)
    fecha = next((iso(m.group(1)) for v in raw.head(12).to_numpy().ravel() for m in [re.search(r"As\s+of\s+(\d{1,2}-[A-Za-z]{3}-\d{2,4})", str(v), re.I)] if m), None)
    if not fecha: raise RuntimeError("SPY: el archivo de State Street no informa una fecha de posiciones.")
    h = next((i for i in range(min(20, len(raw))) if "Ticker" in set(raw.iloc[i].astype(str).str.strip())), None)
    if h is None: raise RuntimeError("SPY: no se encontró el encabezado oficial de posiciones.")
    df = raw.iloc[h + 1:].copy()
    df.columns = raw.iloc[h].astype(str).str.strip()
    requeridas = {"Ticker", "Name", "Weight"}
    if not requeridas.issubset(df.columns): raise RuntimeError(f"SPY: faltan columnas oficiales: {sorted(requeridas - set(df.columns))}.")
    filas_vacias = df.apply(lambda c: c.isna() | c.astype(str).str.strip().eq("")).all(axis=1)
    if filas_vacias.any():
        df = df.iloc[:int(np.flatnonzero(filas_vacias.to_numpy())[0])].copy()
    cv, cs = col(df, ["marketvaluebase", "marketvalue"]), col(df, ["sector"])
    columnas = ["Ticker", "Name", "Weight"] + ([cv] if cv else []) + ([cs] if cs and cs not in ("Ticker", "Name", "Weight", cv) else [])
    df = df[columnas].copy()
    if cv: df = df.rename(columns={cv: "Valor mercado"})
    if cs: df = df.rename(columns={cs: "Sector fuente"})
    df["Ticker"] = df["Ticker"].fillna("").astype(str).str.strip().str.upper()
    df.loc[df["Ticker"].isin(("NAN", "NONE", "N/A")), "Ticker"] = ""
    df["Name"] = df["Name"].fillna("").astype(str).str.strip()
    tiene_peso = df["Weight"].fillna("").astype(str).str.strip().ne("")
    presentes = df["Ticker"].ne("") | df["Name"].ne("") | tiene_peso
    df = df[presentes].copy()
    if df.empty: raise RuntimeError("SPY: la tabla no contiene posiciones.")
    df["Weight"], peso_sin_tna = _completar_posicion_sin_tna(df, "SPY")
    _duplicados(df, "Ticker", "SPY")
    nombre = df["Name"].str.upper().str.replace("&AMP;", "&", regex=False)
    dividendos = nombre.str.contains(r"\bPENDING\s+DIVIDENDS?\b", regex=True)
    cash = (nombre.isin(("US DOLLAR", "USD", "CASH", "CASH & EQUIVALENTS")) | df["Ticker"].isin(EFEC)) & ~dividendos
    especial = ~cash & ~dividendos & (
        df["Ticker"].eq("") | df["Ticker"].str.match(r"^(?:\d+$|-)") | nombre.str.match(r"^CONTRA\b")
    )
    emp = df[~cash & ~especial].copy()
    emp = emp[~dividendos.loc[emp.index]]
    emp["T"] = emp["Ticker"].map(canon)
    w, n = emp.groupby("T")["Weight"].sum(), emp.groupby("T")["Name"].first()
    sectores = (emp.groupby("T")["Sector fuente"].first().map(normalizar_sector_gics).dropna().to_dict()
                if "Sector fuente" in emp else {})
    if dividendos.any():
        clave = "__SPY_DIVIDENDOS_PENDIENTES"
        w.loc[clave] = float(df.loc[dividendos, "Weight"].sum())
        n.loc[clave] = "SPY · dividendos pendientes"
    esp = df[especial].copy()
    for _, row in esp.iterrows():
        detalle = row["Ticker"] or row["Name"] or "sin símbolo ni nombre"
        clave = _clave_categoria("SPY", "ESPECIAL", detalle)
        w.loc[clave] = float(w.get(clave, 0.0)) + float(row["Weight"])
        n.loc[clave] = f"SPY · posición especial ({detalle})"
    raro = float(esp["Weight"].sum())
    if raro > UMBRAL_DESCONOCIDO:
        raise RuntimeError(f"SPY: {raro:.2f}% está en posiciones especiales o sin clasificar; revisión requerida.")
    return dict(w=w, n=n, sectores=sectores, ef=float(df.loc[cash, "Weight"].sum()), raro=raro, peso_sin_tna_derivado=peso_sin_tna,
                bruto=float(df["Weight"].sum()), fecha=fecha, lineas=len(df))

def proc_qqq(df, fecha):
    requeridas = {"Ticker", "Empresa", "Tipo", "Weight"}
    if not requeridas.issubset(df.columns): raise RuntimeError(f"QQQ: faltan columnas de posiciones: {sorted(requeridas - set(df.columns))}.")
    df = df.copy()
    peso_sin_tna_fuente = float(df.attrs.get("peso_sin_tna_derivado", 0.0))
    for c in ("Ticker", "Empresa", "Tipo"): df[c] = df[c].fillna("").astype(str).str.strip()
    df["Ticker"] = df["Ticker"].str.upper()
    df.loc[df["Ticker"].isin(("NAN", "NONE", "N/A", "-")), "Ticker"] = ""
    tiene_peso = df["Weight"].fillna("").astype(str).str.strip().ne("")
    presentes = df[["Ticker", "Empresa", "Tipo"]].ne("").any(axis=1) | tiene_peso
    df = df[presentes].copy()
    if df.empty: raise RuntimeError("QQQ: la tabla no contiene posiciones.")
    df["Weight"], peso_sin_tna = _completar_posicion_sin_tna(df, "QQQ", qqq=True)
    peso_sin_tna = max(peso_sin_tna, peso_sin_tna_fuente)
    _duplicados(df, "Ticker", "QQQ", "Tipo")
    if not fecha: raise RuntimeError("QQQ: la fuente no informa fecha efectiva de posiciones.")
    tipo = df["Tipo"].str.strip().str.lower()
    nombre = df["Empresa"].str.strip().str.upper()
    efectivo_nombre = nombre.str.replace("&AMP;", "&", regex=False).str.match(
        r"^(?:(?:U\.?S\.?\s+)?DOLLARS?|CASH(?:\s*(?:AND|&)\s*EQUIVALENTS)?|USD)$"
    )
    efectivo_tipo = tipo.isin(("cash", "cash equivalent", "cash equivalents", "cash and equivalents"))
    dividendos = df.apply(_es_pendiente_dividendos, axis=1)
    efectivo = (efectivo_nombre | efectivo_tipo) & ~dividendos
    tipo_no_efectivo = (tipo.str.contains(r"future|guarantee|collateral", regex=True)
                        | tipo.eq("synthetic cash") | (tipo.eq("currency") & ~efectivo))
    especial = pd.Series("", index=df.index, dtype=object)
    especial[tipo.str.contains(r"\bfuture", regex=True)] = "FUTUROS"
    contra_futuro = tipo.eq("synthetic cash") & nombre.str.match(r"^CONTRA\s+FUTURE\b")
    especial[contra_futuro] = "FUTUROS"
    especial[tipo.str.contains("guarantee", regex=False)] = "GARANTIAS"
    especial[tipo.str.contains("collateral", regex=False)] = "COLATERALES"
    especial[tipo.eq("synthetic cash") & ~contra_futuro] = "EFECTIVO_SINTETICO"
    especial[tipo.eq("currency") & ~efectivo] = "DIVISA"
    especial[dividendos] = "DIVIDENDOS_PENDIENTES"
    tipo_accion = tipo.isin(("equity", "stock", "common stock", "common shares", "ordinary shares",
                             "american depository receipt", "american depository receipt - ny"))
    tipo_desconocido = ~tipo_no_efectivo & ~efectivo_tipo & ~tipo_accion
    no_clasificado = ~efectivo & especial.eq("") & (
        tipo_desconocido | df["Ticker"].eq("") | df["Ticker"].str.match(r"^(?:\d+$|-)")
    )
    otros = ~efectivo & especial.eq("") & ~no_clasificado
    w, n = pd.Series(dtype=float), pd.Series(dtype=object)
    emp = df[otros].copy(); emp["T"] = emp["Ticker"].map(canon)
    if not emp.empty:
        w = emp.groupby("T")["Weight"].sum()
        n = emp.groupby("T")["Empresa"].first()
    for clase in sorted(set(especial[especial.ne("")])):
        m = especial.eq(clase)
        clave = f"__QQQ_{clase}"
        w.loc[clave] = float(df.loc[m, "Weight"].sum())
        n.loc[clave] = "QQQ · " + {"FUTUROS": "futuros", "GARANTIAS": "garantías", "COLATERALES": "colaterales",
                                    "EFECTIVO_SINTETICO": "efectivo sintético", "DIVISA": "instrumentos en divisa",
                                    "DIVIDENDOS_PENDIENTES": "dividendos pendientes"}.get(clase, clase.lower())
    for _, row in df[no_clasificado].iterrows():
        detalle = row["Ticker"] or row["Empresa"] or row["Tipo"] or "sin detalle"
        clave = _clave_categoria("QQQ", "SIN_CLASIFICAR", detalle)
        w.loc[clave] = float(w.get(clave, 0.0)) + float(row["Weight"])
        n.loc[clave] = f"QQQ · sin clasificar ({detalle})"
    desconocido = float(df.loc[no_clasificado, "Weight"].sum())
    if desconocido > UMBRAL_DESCONOCIDO:
        raise RuntimeError(f"QQQ: {desconocido:.2f}% está en posiciones sin clasificar; revisión requerida.")
    return dict(w=w, n=n, ef=float(df.loc[efectivo, "Weight"].sum()), bruto=float(df["Weight"].sum()),
                desconocido=desconocido, peso_sin_tna_derivado=peso_sin_tna, fecha=fecha, lineas=len(df))

def proc_brk(htmls, cuerpo):
    dfs = []
    for h in htmls:
        try: dfs.extend(pd.read_html(StringIO(h)))
        except ValueError: continue
    if not dfs: raise RuntimeError("tablas de CNBC ilegibles")

    def monto(valor):
        if pd.isna(valor): return np.nan
        s = str(valor).strip().replace(",", "").replace("$", "").replace("%", "").strip()
        negativo = s.startswith("(") and s.endswith(")")
        s = s.strip("() ")
        m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*(trillion|billion|million|[TBMK])?", s, re.I)
        if not m: return pd.to_numeric(s, errors="coerce")
        u = (m.group(2) or "").lower()
        mult = {"trillion": 1e12, "t": 1e12, "billion": 1e9, "b": 1e9,
                "million": 1e6, "m": 1e6, "k": 1e3}.get(u, 1)
        n = float(m.group(1)) * mult
        return -n if negativo else n

    tablas, errores, descuadres, observadas = [], [], [], []
    for numero, tabla in enumerate(dfs, start=1):
        tabla = tabla.copy()
        tabla.columns = [str(c).strip() for c in tabla.columns]
        if not {"Company", "Symbol", "Value"} <= set(tabla.columns):
            muestra = tabla.head(3).fillna("").astype(str).to_dict("records")
            observadas.append(
                f"tabla #{numero}: filas={len(tabla)}; columnas={list(tabla.columns)[:12]}; muestra={muestra}"
            )
            continue
        tabla["Company"] = tabla["Company"].fillna("").astype(str).str.strip()
        tabla["Symbol"] = tabla["Symbol"].fillna("").astype(str).str.strip()
        tabla.loc[tabla["Symbol"].str.lower().isin(("nan", "none", "n/a", "-")), "Symbol"] = ""
        tabla["Value"] = tabla["Value"].map(monto)
        tr = tabla[tabla["Company"].str.upper().eq("TOTAL")]

        # CNBC cambió el diseño: la fila TOTAL ahora aparece arriba y sin importe.
        # La tabla incorpora Holdings, Stake, Mkt. price, Value y un Pct of portfolio
        # defectuoso. En ese formato no se usa ese porcentaje ni se inventa un TOTAL:
        # se valida cada registro mediante cantidad × precio = valor.
        if {"Holdings", "Mkt. price"} <= set(tabla.columns):
            if len(tr) != 1:
                observadas.append(
                    f"tabla #{numero}: formato CNBC nuevo con {len(tr)} filas TOTAL; "
                    f"columnas={list(tabla.columns)[:12]}"
                )
                continue

            tabla["_holdings_num"] = tabla["Holdings"].map(monto)
            tabla["_precio_num"] = tabla["Mkt. price"].map(monto)
            tabla["_stake_num"] = tabla["Stake"].map(monto) if "Stake" in tabla.columns else np.nan

            empresa = tabla["Company"].ne("") & ~tabla["Company"].str.upper().eq("TOTAL")
            con_datos = tabla["_holdings_num"].notna() | tabla["_precio_num"].notna() | tabla["Value"].notna()
            sin_nombre = tabla["Company"].eq("") & (
                tabla["_holdings_num"].notna() | tabla["_precio_num"].notna()
            )
            if sin_nombre.any():
                errores.append(f"CNBC: {int(sin_nombre.sum())} posiciones con cantidad/precio y sin nombre.")
                continue

            posiciones = tabla.loc[empresa & con_datos].copy()
            if len(posiciones) < MIN_POSICIONES_BRK:
                observadas.append(
                    f"tabla #{numero}: solo {len(posiciones)} posiciones detectadas; "
                    f"se exigen al menos {MIN_POSICIONES_BRK} para descartar el top 10 parcial."
                )
                continue

            columnas_numericas = ["_holdings_num", "_precio_num", "Value"]
            if posiciones[columnas_numericas].isna().any().any():
                faltantes = posiciones.loc[
                    posiciones[columnas_numericas].isna().any(axis=1),
                    ["Company", "Symbol", "Holdings", "Mkt. price", "Value"]
                ].head(5).fillna("").to_dict("records")
                errores.append(f"CNBC: posiciones incompletas (faltan cantidad, precio o valor): {faltantes}")
                continue
            if (posiciones[columnas_numericas] <= 0).any().any():
                errores.append("CNBC: cantidad, precio y valor de las posiciones deben ser positivos.")
                continue
            if "Stake" in posiciones.columns:
                stake = posiciones["_stake_num"]
                if stake.isna().any() or (stake < 0).any() or (stake > 100).any():
                    errores.append("CNBC: hay participaciones (%) faltantes o fuera de 0–100.")
                    continue

            try:
                _duplicados(posiciones, "Symbol", "BRK · CNBC")
            except RuntimeError as e:
                errores.append(str(e))
                continue

            calculado = posiciones["_holdings_num"] * posiciones["_precio_num"]
            error_valor = (posiciones["Value"] - calculado).abs() / posiciones["Value"] * 100
            max_error_valor = float(error_valor.max())
            if max_error_valor > TOL_VALOR_BRK:
                muestra = posiciones.loc[
                    error_valor > TOL_VALOR_BRK,
                    ["Company", "Symbol", "Holdings", "Mkt. price", "Value"]
                ].head(6).copy()
                muestra["diferencia_pct"] = error_valor[error_valor > TOL_VALOR_BRK].head(6)
                errores.append(
                    f"CNBC: Holdings × Mkt. price no concilia con Value "
                    f"(máximo {max_error_valor:.3f}%; tolerancia {TOL_VALOR_BRK:.2f}%); "
                    f"muestra={muestra.fillna('').to_dict('records')}"
                )
                continue

            pub = float(posiciones["Value"].sum())
            valor_total = tr["Value"].iloc[0]
            if pd.notna(valor_total) and float(valor_total) > 0:
                total_cnbc = float(valor_total)
                dif = abs(pub / total_cnbc - 1) * 100
                if dif > TOL_TOTAL_BRK:
                    descuadres.append(
                        f"CNBC: {len(posiciones)} posiciones; suma={pub:,.0f}; "
                        f"TOTAL={total_cnbc:,.0f}; diferencia={dif:.2f}%."
                    )
                    continue
                tipo_control = "total_cnbc"
            else:
                total_cnbc = None
                dif = None
                tipo_control = "holdings_x_price"

            tablas.append((tabla, posiciones, total_cnbc, pub, dif, tipo_control, max_error_valor))
            continue

        # Compatibilidad con la tabla anterior, que publicaba TOTAL numérico debajo
        # de las posiciones y no incluía las columnas Holdings / Mkt. price.
        if len(tr) != 1 or pd.isna(tr["Value"].iloc[0]) or float(tr["Value"].iloc[0]) <= 0:
            muestra = pd.concat([tabla.head(2), tr, tabla.tail(4)]).drop_duplicates()
            filas_muestra = muestra.fillna("").astype(str).to_dict("records")
            valor_total = tr["Value"].tolist() if not tr.empty else []
            observadas.append(
                f"tabla #{numero}: filas={len(tabla)}; TOTAL filas={len(tr)}; "
                f"valor TOTAL={valor_total}; columnas={list(tabla.columns)[:12]}; "
                f"muestra encabezado/cola={filas_muestra}"
            )
            continue
        pos_total = tabla.index.get_loc(tr.index[0])
        holdings = tabla.iloc[:pos_total].copy()
        if (holdings["Company"].eq("") & (holdings["Symbol"].ne("") | holdings["Value"].notna())).any():
            errores.append("CNBC: hay filas con valor o símbolo y sin nombre de posición.")
            continue
        holdings = holdings[holdings["Company"].ne("")].copy()
        if holdings.empty or holdings["Value"].isna().any() or (holdings["Value"] < 0).any():
            continue
        try:
            _duplicados(holdings, "Symbol", "BRK · CNBC")
        except RuntimeError as e:
            errores.append(str(e))
            continue
        total_cnbc = float(tr["Value"].iloc[0])
        pub = float(holdings["Value"].sum())
        dif = abs(pub / total_cnbc - 1) * 100
        if dif > TOL_TOTAL_BRK:
            muestra = [
                {"empresa": str(f.Company)[:48], "ticker": str(f.Symbol)[:16],
                 "valor": round(float(f.Value), 2)}
                for f in pd.concat([holdings.head(3), holdings.tail(3)]).drop_duplicates().itertuples()
            ]
            descuadres.append(
                f"CNBC: {len(holdings)} posiciones; suma={pub:,.0f}; TOTAL={total_cnbc:,.0f}; "
                f"diferencia={dif:.2f}%; muestra={muestra}"
            )
            continue
        tablas.append((tabla, holdings, total_cnbc, pub, dif, "total_cnbc", None))
    if not tablas:
        detalle_items = errores + descuadres + observadas
        detalle = " " + " ".join(detalle_items) if detalle_items else ""
        raise RuntimeError(f"CNBC: tabla incompleta o posiciones fuera de tolerancia frente a TOTAL (máximo {TOL_TOTAL_BRK:.1f}%).{detalle}")
    firmas = {tuple((r["Company"], r["Symbol"], float(r["Value"])) for _, r in h.iterrows()) for _, h, *_ in tablas}
    if len(firmas) > 1:
        raise RuntimeError("CNBC: se encontraron varias tablas completas de posiciones; la fuente es ambigua.")
    df, emp, total_cnbc, pub, dif_total, tipo_control, max_error_valor = tablas[0]
    UN = r"(trillion|billion|million|[TBM])(?![A-Za-z])"; esc = {"trillion": 1e12, "t": 1e12, "billion": 1e9, "b": 1e9, "million": 1e6, "m": 1e6}
    def diag():
        ls = [l.strip()[:140] for l in cuerpo.splitlines() if re.search(r"cash|capitali", l, re.I) and l.strip()][:8]
        return " Líneas halladas en la página: " + (" || ".join(ls) if ls else "ninguna con 'cash' o 'capitalization'") + "."
    mc = re.search(r"Berkshire Cash[^\$]*\$\s*([\d,]+(?:\.\d+)?)\s*" + UN, cuerpo, re.I)          # efectivo bruto (balance trimestral)
    if not mc: raise RuntimeError("no se pudo leer el efectivo de Berkshire en CNBC." + diag())
    cash = float(mc.group(1).replace(",", "")) * esc[mc.group(2).lower()]
    f = re.search(r"as of\s+" + FMT_ASOF, mc.group(0), re.I); fc = iso(f.group(1)) if f else None
    if not fc: raise RuntimeError("no se pudo leer la fecha del efectivo bruto de Berkshire en CNBC.")
    mn = re.search(r"Excluding Rail Cash[^\$]*\$\s*([\d,]+(?:\.\d+)?)\s*" + UN, cuerpo, re.I)   # efectivo neto (sin BNSF, menos letras a pagar)
    cash_neto = float(mn.group(1).replace(",", "")) * esc[mn.group(2).lower()] if mn else None
    def variacion(frase):
        patron = re.escape(frase) + r"[^\$]*\$\s*[\d,]+(?:\.\d+)?\s*" + UN + r"\s*\(\s*(Up|Down)\s+([\d.]+)%\s+from\s+" + FMT_ASOF + r"\s*\)"
        m = re.search(patron, cuerpo, re.I)
        if not m: return None, None
        pct = float(m.group(3)) * (-1 if m.group(2).lower() == "down" else 1)
        return pct, iso(m.group(4))
    cash_cambio, cash_cambio_desde = variacion("Berkshire Cash")
    cash_neto_cambio, cash_neto_cambio_desde = variacion("Excluding Rail Cash")
    m2 = re.search(r"Berkshire Market Capitali[sz]ation:?[^\$]{0,40}\$\s*([\d,]+(?:\.\d+)?)\s*(?:" + UN + r")?", cuerpo, re.I)
    if not m2: raise RuntimeError("no se pudo leer la capitalización de mercado de Berkshire en CNBC." + diag())
    cap = float(m2.group(1).replace(",", "")) * esc[(m2.group(2) or "").lower()] if m2.group(2) else float(m2.group(1).replace(",", ""))
    if cap < pub + cash: raise RuntimeError(f"inconsistencia: capitalización {cap:,.0f} < acciones {pub:,.0f} + efectivo {cash:,.0f}")
    # fechas de las posiciones: 13F base y excepciones con fecha propia, tal como las informa CNBC
    mh = re.search(r"Holdings are as of\s+([A-Za-z]+ \d{1,2}, \d{4}).{0,200}?13F filing on\s+([A-Za-z]+ \d{1,2}, \d{4})", cuerpo, re.I | re.S)
    f13, f13p = (iso(mh.group(1)), iso(mh.group(2))) if mh else (None, None)
    if not f13 or not f13p: raise RuntimeError("CNBC: faltan las fechas de posiciones y presentación del 13F.")
    seg = re.search(r"except for:(.*?)For more on", cuerpo, re.I | re.S); seg = seg.group(1) if seg else cuerpo
    exc = [(n.strip(), iso(d)) for n, d in re.findall(r"([A-Z][\w’'&.\- ]{1,30}?)\s*(?:and [^,\n]+?)?\s*,\s*which (?:is|are)(?: [^,]*?)? as of\s+([A-Za-z]+ \d{1,2}, \d{4})", seg)]
    simbolo = emp["Symbol"].str.upper()
    valido = simbolo.str.match(r"^[A-Z0-9][A-Z0-9.:\-/]{0,20}$") & simbolo.ne("")
    emp["T"] = ""
    emp.loc[valido, "T"] = simbolo[valido].map(canon)
    for i in emp.index[~valido]:
        emp.loc[i, "T"] = _clave_categoria("BRK", "SIN_TICKER", emp.loc[i, "Company"])
    emp["P"] = emp["Value"] / cap * 100
    if (emp["T"] == "BRK").any():
        raise RuntimeError("CNBC incluye Berkshire como posición propia; no puede descomponerse recursivamente sin doble conteo.")
    return dict(w=emp.groupby("T")["P"].sum(), n=emp.groupby("T")["Company"].first(), ef=cash / cap * 100, pv=(cap - pub - cash) / cap * 100,
                fecha_efectivo=fc, f13=f13, f13p=f13p, exc=exc, cap=cap, pub=pub, cash=cash, cash_neto=cash_neto,
                cash_cambio=cash_cambio, cash_cambio_desde=cash_cambio_desde,
                cash_neto_cambio=cash_neto_cambio, cash_neto_cambio_desde=cash_neto_cambio_desde,
                total_cnbc=total_cnbc, dif_total=dif_total, tipo_control=tipo_control,
                max_error_valor=max_error_valor, lineas=len(emp))

BRK_SEGMENTOS = ("BNSF", "Energía (BHE)", "Manufactura", "Servicios y comercio minorista", "Pilot",
                 "McLane", "Seguros, corporativo y otros")
BRK_FILAS_RESULTADOS = {
    "ingresos": ("Total revenues",),
    "ganancias_inversion": ("Investment gains", "Investment gains (losses)"),
    "gastos": ("Total costs and expenses",),
    "antes_equity": ("Earnings before income taxes and equity method earnings",),
    "equity": ("Equity method earnings (losses)", "Equity method earnings"),
    "antes_impuestos": ("Earnings before income taxes",),
    "impuestos": ("Income tax expense", "Income taxes"),
    "neto": ("Net earnings",),
    "no_controlantes": ("Earnings attributable to noncontrolling interests",),
    "atribuible": ("Net earnings attributable to Berkshire shareholders",
                   "Net earnings attributable to Berkshire Hathaway shareholders"),
}

def _numero_pdf(token):
    s = str(token).strip().replace(",", "").replace("\u2212", "-")
    if s in ("-", "\u2013", "\u2014"):
        return 0.0
    negativo = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    valor = float(s)
    return -valor if negativo else valor

def _fila_pdf_resultados(texto, alternativas):
    todas = [etiqueta for grupo in BRK_FILAS_RESULTADOS.values() for etiqueta in grupo]
    for linea in texto.splitlines():
        linea = " ".join(linea.split())
        for etiqueta in alternativas:
            if (linea.casefold().startswith(etiqueta.casefold())
                    and not any(len(otra) > len(etiqueta)
                                and otra.casefold().startswith(etiqueta.casefold())
                                and linea.casefold().startswith(otra.casefold())
                                for otra in todas)):
                valores = re.findall(r"\(?-?[\d,]+(?:\.\d+)?\)?|[\u2013\u2014-]", linea[len(etiqueta):])
                if len(valores) >= 4:
                    return [_numero_pdf(v) for v in valores[:4]]
    raise RuntimeError(f"Berkshire: el estado trimestral no contiene la fila «{alternativas[0]}».")

def _bloque_segmentos(texto, anio):
    inicio = re.search(r"Note 23\.\s*Revenues from contracts with customers", texto, re.I)
    if not inicio:
        raise RuntimeError("Berkshire: falta la nota oficial de ingresos por segmento (nota 23).")
    fin = re.search(r"Note 24\.\s*Business segment data", texto[inicio.end():], re.I)
    if not fin:
        raise RuntimeError("Berkshire: falta el límite de la nota de ingresos por segmento.")
    nota = texto[inicio.end():inicio.end() + fin.start()]
    periodo = re.search(
        rf"Three months ended\s+(?:March|June|September)\s+\d{{1,2}},?\s+{anio}\b(.*?)"
        r"(?=(?:(?:First\s+)?(?:six|nine)\s+months ended)|Three months ended|$)",
        nota, re.I | re.S,
    )
    if not periodo:
        raise RuntimeError(f"Berkshire: falta el desglose de ingresos del mismo trimestre de {anio}.")
    patron = r"\$\s*(\(?-?[\d,]+(?:\.\d+)?\)?|[\u2013\u2014-])"
    encontrados = list(re.finditer(patron, periodo.group(1)))
    filas = []
    for i in range(len(encontrados) - 7):
        grupo = encontrados[i:i + 8]
        tramo = periodo.group(1)[grupo[0].start():grupo[-1].end()]
        if tramo.count("$") == 8 and len(tramo) < 500:
            filas.append([_numero_pdf(m.group(1)) for m in grupo])
    if not filas:
        raise RuntimeError(f"Berkshire: no se pudo leer la fila total de ingresos por segmento de {anio}.")
    valores = filas[-1]
    return valores[:7], valores[7]

def procesar_resultados_brk(texto, trimestre, anio, fuente):
    inicio = re.search(r"^CONSOLIDATED STATEMENTS OF EARNINGS\s*$", texto, re.M)
    if not inicio:
        raise RuntimeError("Berkshire: falta el estado consolidado de resultados.")
    fin = re.search(r"^CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME\s*$", texto[inicio.end():], re.M)
    if not fin:
        raise RuntimeError("Berkshire: el estado consolidado de resultados está incompleto.")
    estado = texto[inicio.end():inicio.end() + fin.start()]
    filas = {k: _fila_pdf_resultados(estado, etiquetas) for k, etiquetas in BRK_FILAS_RESULTADOS.items()}
    actuales, anteriores = {}, {}
    for clave, valores in filas.items():
        actuales[clave], anteriores[clave] = valores[0], valores[1]
    actual_segmentos, total_segmentos = _bloque_segmentos(texto, anio)
    previo_segmentos, total_previo_segmentos = _bloque_segmentos(texto, anio - 1)

    def reconciliar(datos, segmentos, total_segmentos, periodo):
        checks = (
            (sum(segmentos), datos["ingresos"], "segmentos contra ingresos"),
            (datos["ingresos"] - datos["gastos"] + datos["ganancias_inversion"], datos["antes_equity"], "resultado antes de equity"),
            (datos["antes_equity"] + datos["equity"], datos["antes_impuestos"], "resultado antes de impuestos"),
            (datos["antes_impuestos"] - datos["impuestos"], datos["neto"], "ganancia neta"),
            (datos["neto"] - datos["no_controlantes"], datos["atribuible"], "ganancia atribuible"),
            (total_segmentos, datos["ingresos"], "total de la tabla de segmentos"),
        )
        for observado, esperado, nombre in checks:
            if not np.isclose(observado, esperado, atol=1.0, rtol=0):
                raise RuntimeError(
                    f"Berkshire {periodo}: no reconcilia {nombre} "
                    f"({observado:,.0f} frente a {esperado:,.0f} millones)."
                )

    reconciliar(actuales, actual_segmentos, total_segmentos, f"Q{trimestre} {anio}")
    reconciliar(anteriores, previo_segmentos, total_previo_segmentos, f"Q{trimestre} {anio - 1}")
    operativo = actuales["ingresos"] - actuales["gastos"]
    segmentos_no_negativos = all(valor >= 0 for valor in actual_segmentos)
    puente_completo = all(actuales[k] >= 0 for k in (
        "ingresos", "gastos", "antes_equity",
        "ganancias_inversion", "equity", "antes_impuestos", "impuestos", "neto",
        "no_controlantes", "atribuible",
    )) and operativo >= 0 and segmentos_no_negativos
    mes, dia = {1: (3, 31), 2: (6, 30), 3: (9, 30)}[trimestre]
    return {
        "periodo": f"Q{trimestre} {anio}",
        "comparacion": f"Q{trimestre} {anio - 1}",
        "corte": f"{anio}-{mes:02d}-{dia:02d}",
        "unidad": "US$ millones",
        "fuente": fuente,
        "segmentos": [
            {"nombre": nombre, "actual": valor, "anterior": previo}
            for nombre, valor, previo in zip(BRK_SEGMENTOS, actual_segmentos, previo_segmentos)
        ],
        "actual": actuales,
        "anterior": anteriores,
        "operativo": operativo,
        "segmentos_no_negativos": segmentos_no_negativos,
        "puente_completo": puente_completo,
    }

def armar(S, Q, B, subs, subs_err, sectores=None):
    def fuente(datos, clave):
        w = datos["w"].astype(float).copy()
        ef = float(datos["ef"])
        if not np.isfinite(w.to_numpy()).all() or not np.isfinite(ef) or (w < 0).any() or ef < 0:
            raise RuntimeError(f"{clave}: pesos no finitos o negativos.")
        bruto = float(w.sum() + ef)
        if bruto > 100 + 1e-6:
            raise RuntimeError(f"{clave}: los pesos suman {bruto:.4f}%, más de 100%; no se reescalan.")
        faltante = 100 - bruto
        if faltante > TOL_FUENTE + 1e-6:
            raise RuntimeError(f"{clave}: faltan {faltante:.2f} pp para completar la fuente (tolerancia {TOL_FUENTE:.1f}%).")
        n = datos["n"].copy()
        if faltante > 1e-6:
            k = f"__{clave}_NO_ASIGNADO"
            w.loc[k] = faltante
            n.loc[k] = f"{clave} · brecha de fuente sin asignar"
        return w, n, ef, faltante

    sw, sn, sef, gap_s = fuente(S, "SPY")
    qw, qn, qef, gap_q = fuente(Q, "QQQ")
    bs = float(sw.get("BRK", 0.0)); sw = sw.drop("BRK", errors="ignore")       # BRK dentro de SPY se reemplaza por su composición
    bw = B["w"].drop("BRK", errors="ignore")
    T = sorted(set(sw.index) | set(qw.index) | set(bw.index))
    nom = {}
    for n in (sn, B["n"], qn): nom.update(n.to_dict())
    r6 = lambda x: round(float(x), 7)
    sectores = sectores or S.get("sectores", {})
    D = dict(t=T, n=[str(nom.get(t, t)) for t in T],
             sector=[sectores.get(t, "No aplica" if str(t).startswith("__") else "Sin clasificar") for t in T],
             s=[r6(sw.get(t, 0)) for t in T], q=[r6(qw.get(t, 0)) for t in T], b=[r6(bw.get(t, 0)) for t in T],
             bs=r6(bs), cs=r6(sef), cq=r6(qef), cb=r6(B["ef"]), bp=r6(B["pv"]))
    vistos, lst = set(), []
    for e in subs or []:
        n, h = (e["texto"] or "").strip(), e["href"]; dom = re.sub(r"^https?://(www\.)?", "", h).split("/")[0].lower()
        url = h.split("#", 1)[0].rstrip("/")
        if n and "berkshirehathaway.com" not in dom and url not in vistos: vistos.add(url); lst.append([n, h])
    gap = dict(S=gap_s, Q=gap_q, raro=S.get("raro", 0.0), desconocido=Q.get("desconocido", 0.0),
               sin_tna_S=S.get("peso_sin_tna_derivado", 0.0), sin_tna_Q=Q.get("peso_sin_tna_derivado", 0.0))
    return D, lst, gap

def contar_negocios(subs):
    return len({re.sub(r"\s+", " ", str(nombre)).strip().casefold()
                for nombre, _ in subs if str(nombre).strip()})

GITHUB_OWNER, GITHUB_REPO = "maurosimeonoff", "InversionRacional"
URL_WEB = f"https://{GITHUB_OWNER}.github.io/{GITHUB_REPO}/"

def _nth_weekday(anio, mes, weekday, n):
    primero = date(anio, mes, 1)
    return primero + timedelta(days=(weekday - primero.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(anio, mes, weekday):
    siguiente = date(anio + (mes == 12), 1 if mes == 12 else mes + 1, 1)
    ultimo = siguiente - timedelta(days=1)
    return ultimo - timedelta(days=(ultimo.weekday() - weekday) % 7)


def _domingo_pascua(anio):
    # Algoritmo gregoriano de Meeus/Jones/Butcher.
    a = anio % 19
    b, c = divmod(anio, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def _observado(fecha):
    if fecha.weekday() == 5:
        return fecha - timedelta(days=1)
    if fecha.weekday() == 6:
        return fecha + timedelta(days=1)
    return fecha


def feriados_bursatiles_eeuu(anio):
    """Feriados recurrentes de NYSE; el 1 de enero sábado no se observa."""
    primero = date(anio, 1, 1)
    feriados = set()
    if primero.weekday() != 5:
        feriados.add(_observado(primero))
    feriados.update({
        _nth_weekday(anio, 1, 0, 3),       # Martin Luther King Jr.
        _nth_weekday(anio, 2, 0, 3),       # Washington's Birthday
        _domingo_pascua(anio) - timedelta(days=2),  # Good Friday
        _last_weekday(anio, 5, 0),         # Memorial Day
        _observado(date(anio, 6, 19)),     # Juneteenth
        _observado(date(anio, 7, 4)),      # Independence Day
        _nth_weekday(anio, 9, 0, 1),       # Labor Day
        _nth_weekday(anio, 11, 3, 4),      # Thanksgiving
        _observado(date(anio, 12, 25)),    # Christmas
    })
    return feriados


def _cierre_anticipado(fecha):
    # NYSE: 13:00 ET el día posterior a Thanksgiving, en Christmas Eve
    # y en la víspera hábil de Independence Day cuando cae martes a viernes.
    thanksgiving = _nth_weekday(fecha.year, 11, 3, 4)
    if fecha == thanksgiving + timedelta(days=1):
        return True
    if fecha == date(fecha.year, 12, 24) and fecha.weekday() < 5:
        return True
    independencia = date(fecha.year, 7, 4)
    return independencia.weekday() in (1, 2, 3, 4) and fecha == independencia - timedelta(days=1)


def ult_cierre():
    # Usa el calendario NYSE y un margen de 15 minutos tras el cierre ordinario o anticipado.
    ny = AHORA.astimezone(ZoneInfo("America/New_York"))
    d = ny.date()
    while True:
        if d.weekday() >= 5 or d in feriados_bursatiles_eeuu(d.year):
            d -= timedelta(days=1)
            continue
        cierre = 13 * 60 + 15 if _cierre_anticipado(d) else 16 * 60 + 15
        if d == ny.date() and ny.hour * 60 + ny.minute < cierre:
            d -= timedelta(days=1)
            continue
        return d.strftime("%Y-%m-%d")

def ant(dato, umbral=None):
    if not dato: return ""
    n = (AHORA.date() - datetime.strptime(dato, "%Y-%m-%d").date()).days
    clase = "w data-age" if umbral else "data-age"
    aviso = ": verificar" if umbral and n > umbral else ""
    return f' <span class="{clase}" data-date="{dato}" data-threshold="{umbral or ""}">· {n} d{aviso}</span>'

def enteros(v):  # reparte 100 en enteros (método del mayor resto)
    v = np.array(v, float); v = v / v.sum() * 100; f = np.floor(v)
    for i in np.argsort(-(v - f))[:int(round(100 - f.sum()))]: f[i] += 1
    return [int(x) for x in f]

def pagina(frag):  # envoltorio para publicar como página web independiente
    return ('<!doctype html><html lang="es-AR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="description" content="Tablero independiente de análisis, exposición y comparación histórica de SPY, QQQ y Berkshire Hathaway.">'
            '<meta property="og:type" content="website">'
            '<meta property="og:title" content="Inversión Racional · Finanzas">'
            '<meta property="og:description" content="Análisis de exposición, rendimiento y riesgo de SPY, QQQ y Berkshire Hathaway.">'
            '<meta property="og:url" content="https://maurosimeonoff.github.io/InversionRacional/">'
            '<meta name="theme-color" content="#000000">'
            '<meta name="application-name" content="Inversión Racional">'
            '<link rel="icon" type="image/svg+xml" href="favicon.svg?v=20261205">'
            '<link rel="preconnect" href="https://fonts.googleapis.com">'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,400;8..60,500&display=swap" rel="stylesheet">'
            '<title>Inversión Racional · Finanzas</title>'
            """<style>html,body{height:100%;margin:0;overflow:hidden;background:#09080F;color:#F5F1FA;color-scheme:dark}body{padding:0}
/* Tokens visuales Accenture sobre tema oscuro */
#w{--bg:#08070D;--sf:#15111E;--bd:#30283E;--tx:#FFFFFF;--t2:#D4CCDE;--t3:#A2A2A0;--ac:#A100FF;--active:#A100FF;--spy:#A100FF;--qqq:#FF50A0;--brk:#E6E6DC;--optimal:#BE82FF;--portfolio:#FFFFFF;--gray-dark:#202020;--gray-mid:#616160;--gray-light:#A2A2A0;font:16px/1.5 Inter,ui-sans-serif,system-ui,sans-serif;grid-template-columns:158px minmax(0,1fr);gap:10px;padding:10px}
#w .nav{padding:13px 8px}#w .brand{font-size:22px;padding:4px 8px 15px}#w .nav-heading{font-size:10px;line-height:1.25}
#w .nav-bottom{margin-top:7px;padding-top:0;border:0}#w .nav-bottom button{justify-content:flex-start;text-align:left}
#w .nav button{font-size:13.5px;padding:11px 9px}#w .pages{padding:8px 10px 5px}
#w .view>h1{display:inline-block;vertical-align:baseline;margin:0 12px 7px 0}#w .view>.sub{display:inline-block;vertical-align:baseline;margin:0 0 9px;color:#A2A2A0;font-size:14px;line-height:1.45}
#w h2{font-size:14px}#w .ctl .it,#w .ctl input[type=number],#w .ctl select{font-size:14px}#w .ctl button{font-size:13px}
#w table{font-size:14px}#w th{font-size:13px}#w td{font-size:14px}#w .cmp #ct th,#w .cmp #ct td{font-size:12.5px;line-height:1.3}
#w .date-controls{gap:12px}#w .date-field{gap:6px;flex:0 0 auto}#w .date-controls .date-text{width:78px;min-width:78px;flex:0 0 78px;font-size:11.5px}#w .calendar-button{flex:0 0 28px;width:28px;height:28px}
#w .method-grid{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:10px;height:calc(100% - 46px)}
#w .mt{padding:12px 13px;overflow:auto;font-size:14px;line-height:1.45}#w .mt h4{font-size:12.5px;margin-bottom:8px}#w .mt li{margin:4px 0}#w .mt table,#w .mt td,#w .mt th{font-size:13px!important;line-height:1.35}
#w #objectiveText li{font-size:13px;line-height:1.4;margin:5px 0}
#w #p4{display:flex;flex-direction:column}#w #p4 .sb{flex:1 1 auto;height:calc(100% - 62px);min-height:0;overflow:auto;columns:3;font-size:14px;line-height:1.45}
#w #p5{display:flex;flex-direction:column;min-height:0}#w #brkSummary{flex:0 0 auto;margin:0 0 7px;grid-template-columns:minmax(240px,1fr)}
#w #brkSummary>div{font-size:14px;line-height:1.45;padding:9px 12px}#w #brkSummary b{font-size:15px}#w #brkSummary strong{display:inline-block;font-size:17px;color:#FFFFFF;margin-right:14px}#w #brkSummary div div{display:inline-block;margin-right:16px}
#w #brkFlow{height:auto!important;min-height:0;flex:1 1 auto}#w .S{color:var(--spy)!important}#w .Q{color:var(--qqq)!important}#w .B{color:var(--brk)!important}
#w .chip{font-size:13px}#w .range-controls button{font-size:11.5px}#w .flow-note,#w #brkFinNote{font-size:12.5px}
@media(max-width:1250px){#w{grid-template-columns:150px minmax(0,1fr)}#w .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr))}#w #p4 .sb{columns:2}}
@media(max-width:960px){#w{grid-template-columns:138px minmax(0,1fr)}#w .nav-heading{font-size:9px}#w .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto;height:auto}#w .mt{min-height:180px}}
@media(max-width:760px){#w .view>h1,#w .view>.sub{display:block;margin-right:0}#w .view>.sub{font-size:13px;margin-bottom:8px}#w .method-grid{grid-template-columns:repeat(2,minmax(0,1fr))}#w .mt{min-height:0}#w #p4 .sb{height:auto;columns:2}#w #brkSummary>div{display:block}#w #brkSummary strong,#w #brkSummary div div{display:block;margin:3px 0}#w #brkFlow{height:620px!important;min-height:620px}}
@media(max-width:460px){#w .method-grid{grid-template-columns:1fr}#w .mt{min-height:0}#w #p4 .sb{columns:1}#w .date-controls{flex-wrap:wrap;gap:8px}#w .date-controls .date-text{width:78px;min-width:78px;flex-basis:78px}}
@media(prefers-reduced-motion:reduce){#w .gr>div,#w .nav button,#w button{transition:none!important}}


/* Metodología: sección independiente, anclada al pie de la navegación. */
#w .nav-bottom{
  display:block!important;
  flex:0 0 auto;
  width:100%;
  margin: auto 0 0!important;
  padding:12px 0 0!important;
  border-top:1px solid rgba(166,157,180,.24)!important;
}
#w .nav-bottom button{
  width:100%;
  justify-content:flex-start;
  text-align:left;
}
@media(max-width:760px){
  #w .nav-bottom{
    display:block!important;
    flex:0 0 100%;
    width:100%;
    margin:5px 0 0!important;
    padding:7px 0 0!important;
    border-top:1px solid rgba(166,157,180,.24)!important;
  }
  #w .nav-bottom button{
    flex:0 0 100%;
    width:100%;
    justify-content:flex-start;
    text-align:left;
  }
}


/* Metodología: lectura continua, sin tarjetas con scroll independiente. */
#w #p3{overflow-y:auto;overscroll-behavior:contain}
#w #p3 .method-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:none;grid-auto-rows:auto;align-content:start;height:auto;gap:12px;padding-bottom:18px}
#w #p3 .method-grid>.mt:first-child{grid-column:1/-1}
#w #p3 .mt{overflow:visible;min-height:0;padding:16px 18px;font-size:14.5px;line-height:1.55}
#w #p3 .mt h4{font-size:14px;line-height:1.35;margin:0 0 10px}
#w #p3 .mt li{margin:7px 0}
#w #p3 .mt table,#w #p3 .mt td,#w #p3 .mt th{font-size:13.5px!important;line-height:1.45}
#w #p3 #objectiveText li{font-size:14px;line-height:1.5;margin:6px 0}
@media(max-width:460px){#w #p3 .method-grid{grid-template-columns:1fr}#w #p3 .method-grid>.mt:first-child{grid-column:auto}}
/* Navegación: vistas estables; la transición se activa por selección explícita, nunca por scroll. */
#w .view.view-enter{animation:ir-view-enter .28s cubic-bezier(.2,.75,.25,1) both}
@keyframes ir-view-enter{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}
#w .archive-sources{margin-top:8px;padding-top:7px;border-top:1px solid rgba(166,157,180,.22);color:#BFB4CC;font-size:11.5px;line-height:1.55}
#w .archive-sources .archive-label{display:block;margin-bottom:3px;color:#E8D7F5;font-weight:750;letter-spacing:.025em}
#w .archive-note{margin:5px 0 0;color:#A99EB4;font-size:10.5px;line-height:1.4}
#w .archive-sources a{color:#D5A9FF;text-decoration:none;border-bottom:1px solid rgba(213,169,255,.25)}
#w .archive-sources a:hover{color:#FFFFFF;border-color:#A100FF}
/* Metodología: 1 bloque introductorio + 6 módulos, sin filas implícitas. */
#w #p3 .method-grid{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr));height:calc(100% - 42px);gap:9px}
#w #p3 .method-grid>.mt:first-child{grid-column:1/-1}
#w #p3 .mt{min-height:0;overflow:auto;padding:10px 11px;font-size:12.5px;line-height:1.34}
#w #p3 .mt h4{font-size:12px;line-height:1.3;margin:0 0 6px}
#w #p3 .mt li{margin:3px 0}
#w #p3 .archive-sources details{margin-top:5px}
#w #p3 .archive-sources summary{color:#D5A9FF;font-size:11.5px;font-weight:700;cursor:pointer}
#w #p3 .archive-sources p{margin:5px 0 0}
@media(max-width:1250px){#w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(4,minmax(0,1fr))}}
@media(max-width:760px){
 #w .nav{position:sticky;top:0;z-index:100}
 #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:none;height:auto}
 #w #p3 .mt{overflow:visible}
}
@media(max-width:460px){#w #p3 .method-grid{grid-template-columns:1fr}}
@media(max-width:1450px),(max-height:850px){
 #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(4,minmax(0,1fr));height:calc(100% - 42px)}
}
@media(prefers-reduced-motion:reduce){#w .view.view-enter{animation:none!important}}
/* La bienvenida ocupa una pantalla fija: sin scroll y sin mostrar la app detrás mientras se prepara la cita. */
#w .fin-splash{overflow:hidden}
#w.app-preparing>.nav,#w.app-preparing>.pages{visibility:hidden}
</style></head><body>"""
            + frag + '</body></html>')


BASE = ["SPY", "QQQ", "BRK-A", "BRK-B"]
# Universo permitido en «Otro». BTC-USD es una referencia spot, no un ETF.
ETFS_EXTRA = [
    "BND", "CWB", "DBC", "EEM", "EFA", "EMB", "GBTC", "GLD",
    "HYG", "IWD", "IWF", "IWM", "LQD", "MDY", "PFF", "TIP", "TLT",
    "VNQ", "VWO",
]
NOMBRES_ETF = {
    "SPY": "State Street SPDR S&P 500 ETF Trust",
    "QQQ": "Invesco QQQ Trust, Series 1",
    "BRK-A": "Berkshire Hathaway Inc. (Clase A)",
    "BRK-B": "Berkshire Hathaway Inc. (Clase B)",
    "BND": "Vanguard Total Bond Market ETF",
    "BTC-USD": "Bitcoin · precio spot (referencia, no ETF)",
    "CWB": "SPDR Bloomberg Convertible Securities ETF",
    "DBC": "Invesco DB Commodity Index Tracking Fund",
    "EEM": "iShares MSCI Emerging Markets ETF",
    "EFA": "iShares MSCI EAFE ETF",
    "EMB": "iShares J.P. Morgan USD Emerging Markets Bond ETF",
    "GBTC": "Grayscale Bitcoin Trust ETF",
    "GLD": "SPDR Gold Shares",
    "HYG": "iShares iBoxx $ High Yield Corporate Bond ETF",
    "IWD": "iShares Russell 1000 Value ETF",
    "IWF": "iShares Russell 1000 Growth ETF",
    "IWM": "iShares Russell 2000 ETF",
    "LQD": "iShares iBoxx $ Investment Grade Corporate Bond ETF",
    "MDY": "SPDR S&P MidCap 400 ETF Trust",
    "PFF": "iShares Preferred and Income Securities ETF",
    "TIP": "iShares TIPS Bond ETF",
    "TLT": "iShares 20+ Year Treasury Bond ETF",
    "VNQ": "Vanguard Real Estate ETF",
    "VWO": "Vanguard FTSE Emerging Markets ETF",
}


def pagina_404():
    # GitHub Pages sirve este archivo al abrir o refrescar una ruta interna.
    return """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Abriendo sección…</title></head><body><script>
(function(){var destino='/InversionRacional/?__ruta='+encodeURIComponent(location.pathname+location.search+location.hash);location.replace(destino);})();
</script></body></html>"""


def _yf():  # usa yfinance si está instalado y es reciente; si no, lo instala/actualiza una sola vez
    try:
        import yfinance as yf
        v = tuple(int(x) for x in yf.__version__.split(".")[:3] if x.isdigit())
        if v < (0, 2, 50): raise ImportError
    except Exception:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yfinance"], check=True)
        import importlib, yfinance as yf
        importlib.reload(yf)
    return yf

def leer_extras():  # símbolo adicional opcional: parámetro Otro_activo (Colab)
    ex = []
    if (Otro_activo or "").strip(): ex.append(Otro_activo.strip().upper())
    return list(dict.fromkeys(ex))

RETENCION_DIVIDENDOS = 0.35
FRACCION_DIVIDENDO_NETA = 1.0 - RETENCION_DIVIDENDOS

def indice_retorno_total_neto(cierre, dividendos, ganancias_capital=None, fraccion_neta=FRACCION_DIVIDENDO_NETA):
    """Índice de retorno total: Close (splits) + distribuciones netas reinvertidas en fecha ex."""
    if not 0 <= float(fraccion_neta) <= 1:
        raise ValueError("La fracción neta de distribuciones debe estar entre 0 y 1.")
    c = cierre.copy() if isinstance(cierre, pd.Series) else pd.Series(cierre)
    d = dividendos.copy() if isinstance(dividendos, pd.Series) else pd.Series(dividendos, index=c.index)
    g = (ganancias_capital.copy() if isinstance(ganancias_capital, pd.Series)
         else pd.Series(ganancias_capital if ganancias_capital is not None else 0.0, index=c.index))
    c = c[~c.index.duplicated(keep="last")]
    d = d.groupby(level=0).sum()
    g = g.groupby(level=0).sum()
    indices = c.index.union(d.index).union(g.index).sort_values()
    c = pd.to_numeric(c.reindex(indices), errors="coerce").ffill()
    d = pd.to_numeric(d.reindex(indices), errors="coerce").fillna(0.0)
    g = pd.to_numeric(g.reindex(indices), errors="coerce").fillna(0.0)
    valido = c.notna() & np.isfinite(c.to_numpy(dtype=float)) & c.gt(0)
    c, distribuciones = c.loc[valido], (d + g).loc[valido]
    if c.empty:
        return pd.Series(dtype=float)
    if not np.isfinite(distribuciones.to_numpy(dtype=float)).all() or (distribuciones < -1e-9).any():
        raise RuntimeError("Yahoo Finance informó distribuciones no válidas.")
    factores = (c + distribuciones * float(fraccion_neta)) / c.shift(1)
    factores.iloc[0] = 1.0
    if not np.isfinite(factores.to_numpy(dtype=float)).all() or (factores <= 0).any():
        raise RuntimeError("No se pudo construir un índice de retorno total coherente.")
    return c.iloc[0] * factores.cumprod()


def migrar_px_a_retorno_neto(px):
    """Migra el caché histórico desde Adj Close bruto usando Close y distribuciones guardadas."""
    if not isinstance(px, dict) or not isinstance(px.get("a"), dict) or not px["a"]:
        return False
    actual = px.get("retencion_dividendos")
    try:
        if actual is not None and abs(float(actual) - RETENCION_DIVIDENDOS) <= 1e-12:
            return False
    except (TypeError, ValueError):
        pass
    for ticker, activo in px["a"].items():
        cierre, dividendos = activo.get("c"), activo.get("d")
        if not isinstance(cierre, list) or not isinstance(dividendos, list) or len(cierre) != len(dividendos) or not cierre:
            raise RuntimeError(f"{ticker}: el caché no contiene Close y dividendos completos; no se puede aplicar la retención neta.")
        ganancias = activo.get("cg", [0.0] * len(cierre))
        if not isinstance(ganancias, list) or len(ganancias) != len(cierre):
            raise RuntimeError(f"{ticker}: la serie de ganancias de capital no coincide con Close.")
        indice = indice_retorno_total_neto(pd.Series(cierre), pd.Series(dividendos), pd.Series(ganancias))
        if len(indice) != len(cierre):
            raise RuntimeError(f"{ticker}: el índice neto no conserva la longitud de la serie original.")
        activo["v"] = np.round(indice.to_numpy(dtype=float), 8).tolist()
        activo["cg"] = [float(x or 0.0) for x in ganancias]
    px["retencion_dividendos"] = RETENCION_DIVIDENDOS
    return True

def bajar_precios(tks, nombres, extras):  # Close ajustado por splits + distribuciones netas, alineados al calendario de SPY
    yf = _yf()
    df = yf.download(tks, period="max", interval="1d", auto_adjust=False, actions=True,
                     group_by="ticker", progress=False, threads=True)
    cols = set(df.columns.get_level_values(0))
    if "SPY" not in cols: raise RuntimeError("Yahoo Finance no entregó datos de SPY")
    def serie(t):
        x = df[t]
        c = x["Close"].dropna()
        d = x["Dividends"] if "Dividends" in x.columns else pd.Series(0.0, index=c.index)
        cg = x["Capital Gains"] if "Capital Gains" in x.columns else pd.Series(0.0, index=c.index)
        for s in (c, d, cg):
            s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
        c = c[~c.index.duplicated(keep="last")]
        d = d.groupby(level=0).sum()
        cg = cg.groupby(level=0).sum()
        p = indice_retorno_total_neto(c, d, cg)
        return x, p[p > 0], c[c > 0], pd.to_numeric(d, errors="coerce").fillna(0), pd.to_numeric(cg, errors="coerce").fillna(0)
    cal = serie("SPY")[1].index
    A, M, DV = {}, {}, {}
    for t in tks:
        if t not in cols: continue
        x, p, c, d, cg = serie(t)
        if len(p) < 30: continue
        calendario = p.index.union(cal)
        pcal = p.reindex(calendario).ffill().reindex(cal)
        ccal = c.reindex(calendario).ffill().reindex(cal)
        dcal = d.reindex(calendario).fillna(0).reindex(cal).fillna(0)
        cgcal = cg.reindex(calendario).fillna(0).reindex(cal).fillna(0)
        valid = pcal.notna() & ccal.notna()
        indices = np.flatnonzero(valid.to_numpy())
        if not len(indices): continue
        i0 = int(indices[0])
        v = pcal.iloc[i0:].to_numpy()
        cierre = ccal.iloc[i0:].to_numpy()
        dividendos = dcal.iloc[i0:].to_numpy()
        ganancias_capital = cgcal.iloc[i0:].to_numpy()
        dv = (x["Close"] * x["Volume"]).dropna().tail(60).mean() / 1e6 if "Volume" in x else np.nan
        DV[t] = float(dv) if np.isfinite(dv) else None
        nom, mon = nombres.get(t), "USD"
        if t in extras:                                           # los símbolos personalizados deben cotizar en USD
            try:
                tk = yf.Ticker(t); mon = tk.fast_info["currency"] or "s/d"; nom = nom or tk.info.get("longName") or tk.info.get("shortName")
            except Exception: mon = "s/d"
            if str(mon).upper() != "USD":
                continue                                             # excluye activos en otra moneda o sin moneda verificable
        if t != "BRK-B" or t in extras:                           # BRK-B puede ser auxiliar para sumar el volumen de BRK-A
            A[t] = {
                "s": i0,
                "v": np.round(v, 8).tolist(),                     # índice de retorno total con 65% de distribuciones reinvertidas
                "c": np.round(cierre, 6).tolist(),                # Close, con ajustes por splits
                "d": np.round(dividendos, 8).tolist(),            # dividendos por acción en fecha ex
                "cg": np.round(ganancias_capital, 8).tolist(),    # distribuciones de ganancias de capital, si Yahoo las informa
            }
        M[t] = {"n": nom or t, "c": mon, "v": None if not np.isfinite(dv) else round(float(dv), 0), "w": "índice de precios: no incluye dividendos" if t.startswith("^") else ""}
    if "BRK-A" in M:
        va, vb = DV.get("BRK-A"), DV.get("BRK-B")
        M["BRK-A"]["v"] = round(va + vb, 0) if va is not None and vb is not None else None
    return {"f": [d.strftime("%Y-%m-%d") for d in cal], "a": A, "m": M,
            "retencion_dividendos": RETENCION_DIVIDENDOS}
# ---------- salida ----------
HTML_T = r'''
<style>
#w{--bg:#FFFFFF;--sf:#FFFFFF;--bd:#E5E5E5;--tx:#f3f7f8;--t2:#202020;--t3:#666666;--ac:#A100FF;--active:#80e28e;color-scheme:dark;font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-size:14px;color:var(--tx);background:var(--bg);padding:8px;box-sizing:border-box;width:100%;height:100vh;min-height:0;overflow:hidden;margin:0;display:grid;grid-template-columns:148px minmax(0,1fr);gap:8px}
#w *{box-sizing:border-box}
#w .nav{position:sticky;top:8px;align-self:start;height:calc(100vh - 16px);display:flex;flex-direction:column;gap:5px;padding:8px;background:var(--sf);border:1px solid var(--bd);border-radius:12px}
#w .brand{font:600 20px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;padding:5px 8px 14px;color:var(--tx)}
#w .nav button{width:100%;padding:11px 9px;border:1px solid transparent;border-radius:8px;background:transparent;color:var(--t2);font:600 14px Inter,ui-sans-serif,system-ui,sans-serif;text-align:left;cursor:pointer}
#w .nav button:hover{border-color:var(--bd);color:var(--tx)}
#w .nav button.on{background:var(--active);color:#08120d;border-color:var(--active)}
#w .pages{min-width:0;height:calc(100vh - 16px);min-height:0;overflow:hidden}
#w .view{min-width:0;height:100%;overflow-x:hidden;overflow-y:auto}
#w #p1{display:flex;flex-direction:column;min-height:0;overflow:hidden}
#w #p1>h1,#w #p1>.sub,#w #p1>.ctl,#w #p1>.gr,#w #p1>#tableTitle{flex:0 0 auto}
#w #p1>#tableTitle{margin:8px 0 5px}
#w #p1>.sc{flex:1 1 auto;min-height:0;max-height:none;overflow:auto}
#w h1{font:550 30px/1.15 Inter,ui-sans-serif,system-ui,sans-serif;margin:0 0 4px;letter-spacing:-.35px;color:var(--tx)!important}
#w h2{font-size:13px;margin:18px 0 7px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:var(--t3)!important}
#w .sub{font-size:14px;color:var(--t2);margin-bottom:10px;line-height:1.35}
.ctl{display:flex;gap:7px;align-items:center;flex-wrap:wrap;background:var(--sf);border:1px solid var(--bd);border-radius:12px;padding:6px 8px}
.ctl .it{display:flex;align-items:center;gap:8px;font-size:14px;font-weight:650}
.ctl input[type=range]{width:120px;accent-color:var(--ac)}
.ctl .S input[type=range],.ctl .Q input[type=range],.ctl .B input[type=range]{accent-color:currentColor}
.ctl input[type=number]{width:58px;padding:4px 6px;border:1px solid var(--bd);border-radius:7px;font-size:14px;background:#FFFFFF!important;color:var(--tx)!important}
.ctl button{font-size:13px;border:1px solid var(--bd);background:var(--bg)!important;color:var(--t2)!important;border-radius:7px;padding:5px 11px;cursor:pointer}
.ctl button:hover{border-color:var(--ac);color:var(--tx)!important}
.ctl button:disabled{opacity:.42;cursor:not-allowed;transform:none}
.gr{display:grid;grid-template-columns:minmax(160px,.8fr) minmax(280px,1.4fr) minmax(220px,1fr);gap:6px;margin-top:8px;background:var(--sf);border:1px solid var(--bd);border-radius:12px;padding:7px 6px 4px}
.gr h3{font:600 17px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;margin:0;text-align:center;color:var(--tx)!important}
.gr p{font-size:13px;color:var(--t2);margin:2px 0 0;text-align:center}
.g2{display:grid;grid-template-columns:1fr 1.4fr;gap:26px}@media(max-width:980px){.g2{grid-template-columns:1fr}}
#w table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums;background:transparent;color:var(--tx)}
#w th{text-align:right;padding:5px 7px;border-bottom:1px solid var(--ac);background:var(--bg);position:sticky;top:0;font-weight:700;color:var(--tx)}
#w td{text-align:right;padding:4px 7px;border-bottom:1px solid var(--bd);color:var(--t2)}
#w .tf th:nth-child(-n+3),#w .tf td:nth-child(-n+3),#w .kp td:first-child,#w .kp th:first-child{text-align:left}
#w .kp td:first-child{white-space:nowrap;color:var(--tx)}#w .kp td:nth-child(2),#w .kp td:nth-child(3){text-align:left}#w .kp.n td:nth-child(2){text-align:right}
#w .tf td b{color:var(--tx)}
.sc{max-height:440px;overflow:auto;border:1px solid var(--bd);border-radius:10px}
.sb{columns:3 230px;column-gap:24px;font-size:13px;line-height:1.5;color:var(--t2)}.sb div{break-inside:avoid}.sb a{color:var(--ac);text-decoration:none}.sb a:hover{text-decoration:underline}
.w{color:#ff8585}.nt{font-size:12px;color:var(--t3);line-height:1.4;margin-top:14px;border-top:1px solid var(--bd);padding-top:8px}
.S{color:#6FA3DB}.Q{color:#F5973A}.B{color:#6CBF6A}.S,.Q,.B{font-weight:650}

.ctl select{background:#FFFFFF!important;color:var(--tx)!important;border:1px solid var(--bd);border-radius:7px;padding:4px 6px;font-size:13px;max-width:190px}
.ctl label.it{font-weight:600;color:var(--t2)}
/* Comparativa: etiquetas y texto auxiliar con contraste alto; los desplegables conservan texto oscuro sobre fondo blanco. */
#w .ctl label.it{color:#FFFFFF!important}
#w .ctl label.it select{color:#202020!important;background:#FFFFFF!important}
#w .ctl label.it input[type=checkbox]{accent-color:#A100FF}
.chip{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:650;padding:4px 9px;border:1px solid var(--bd);border-radius:999px;cursor:pointer;margin-right:5px}
.delta-col{font-weight:750!important;border-left:1px solid rgba(229,185,64,.35);background:rgba(229,185,64,.035)}
#trainPct{min-width:62px}
.chip input{accent-color:var(--ac)}
.cmp{display:grid;grid-template-columns:minmax(500px,1.08fr) minmax(0,1fr);gap:10px;margin-top:8px;height:calc(100vh - 205px);min-height:0}
.cmp>div{min-width:0;min-height:0;background:var(--sf);border:1px solid var(--bd);border-radius:10px;padding:7px 8px;overflow:hidden}
.cmp>div:first-child{display:flex;flex-direction:column;overflow:hidden}
.cmp>div:first-child>h2{flex:0 0 auto;margin:2px 0 5px!important}
#ct{flex:0 0 auto;table-layout:fixed;width:100%;border-collapse:collapse}
#ct th:first-child,#ct td:first-child{width:39%;white-space:nowrap;text-align:left;overflow-wrap:normal}
#ct th:not(:first-child),#ct td:not(:first-child){text-align:center;white-space:nowrap}
#ct th,#ct td{padding:3px 2px!important;font-size:10.3px!important;line-height:1.2}
#ct tr.metric-first td{border-top:2px solid var(--bd)}
#w .cmp h2{margin-bottom:4px}#w #cd{font-size:11px;line-height:1.25;color:var(--t2)}
#opt{width:100%;height:0;min-height:220px;flex:1 1 auto;min-width:0}
#cch{width:100%}
#cf .rebalance-note{font-size:11.5px;line-height:1.3;color:var(--t2);margin-bottom:3px}
.method-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.mt{min-width:0;border:1px solid var(--bd);border-radius:10px;padding:8px 10px;background:var(--sf);font-size:13px;line-height:1.35;color:var(--t2)}.mt p{margin:0}
.mt h4{margin:0 0 5px;font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:var(--ac);font-weight:700}
.mt ol,.mt ul{margin:0;padding-left:17px}.mt li{margin:2px 0}.mt b{color:var(--tx)}
.mt td,.mt th{padding:3px 5px!important;font-size:12px}#w .mt th{position:static}

#brkSummary{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:7px;margin-top:8px}
#brkSummary>div{background:var(--sf);border:1px solid var(--bd);border-radius:8px;padding:8px 10px;color:var(--t2);font-size:12px;line-height:1.35}
#brkSummary b{display:block;color:var(--tx);font-size:14px;margin-bottom:3px}
.flow-note{font-size:12px;color:var(--t3);line-height:1.4;margin-top:6px}
@media(max-width:900px){#brkSummary>div{padding:5px 7px;font-size:11px}#brkSummary b{font-size:12px;margin-bottom:1px}}
@media(max-width:900px){.cmp{grid-template-columns:1fr;height:auto}.cmp>div{overflow:visible}.cmp>div:last-child{min-height:520px}}
@media(max-width:1180px){.gr{grid-template-columns:minmax(160px,.8fr) minmax(0,1.4fr)}.gr>div:nth-child(3){grid-column:1/-1}}
@media(max-width:900px){#w{grid-template-columns:120px minmax(0,1fr);gap:6px;padding:6px}.method-grid{grid-template-columns:1fr}}
@media(max-width:680px){#w{grid-template-columns:104px minmax(0,1fr);gap:6px;padding:6px}#w .nav{padding:6px;gap:4px}#w .brand{font-size:17px;padding:5px 4px 10px}#w .nav button{font-size:12px;padding:8px 6px}.gr{grid-template-columns:1fr}.gr>div:nth-child(3){grid-column:auto}.ctl{gap:7px;padding:8px}.ctl input[type=range]{width:90px}}
@media(max-width:680px){#w #p1>.ctl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;padding:5px}#w #p1>.ctl .it{min-width:0;gap:3px;font-size:12px}#w #p1>.ctl input[type=range]{width:55px}#w #p1>.ctl input[type=number]{width:42px;padding:3px 4px}#w #p1>.ctl>button{font-size:11px;padding:4px 6px}}

/* Identidad visual: terminal financiero independiente, con jerarquía y contraste más claros */
#w{
  --bg:#09131c;--sf:#111e29;--bd:#2a3d4d;--tx:#202020;--t2:#cbd7e1;--t3:#94a8b8;
  --ac:#A100FF;--active:#b7e58c;--glow:rgba(239,189,78,.10);
  font-size:15px;grid-template-columns:168px minmax(0,1fr);gap:10px;padding:10px;
  background:radial-gradient(ellipse at 85% 0%,rgba(47,81,104,.18),transparent 38%),var(--bg)
}
#w .nav{
  top:10px;height:calc(100vh - 20px);padding:10px 8px;gap:6px;border-radius:14px;
  background:linear-gradient(180deg,#142431 0%,#101c26 100%);
  border-color:#2c4252;box-shadow:0 12px 34px rgba(0,0,0,.22),inset 0 1px rgba(255,255,255,.025)
}
#w .brand{display:block;padding:9px 8px 17px;color:#202020;font-size:22px;font-weight:750;letter-spacing:-.5px}
#w .brand-mark{display:grid;place-items:center;width:30px;height:30px;border-radius:9px;background:linear-gradient(145deg,#f2c861,#c08b2a);color:#101923;font:800 17px/1 Inter,system-ui,sans-serif;box-shadow:0 4px 14px rgba(239,189,78,.18)}
#w .brand small{display:block;margin-top:3px;color:var(--t3);font:700 9px/1.1 Inter,system-ui,sans-serif;letter-spacing:.16em}
#w .nav button{position:relative;padding:11px 10px 11px 13px;border:1px solid transparent;border-radius:9px;font-size:14px;letter-spacing:.01em;transition:background .16s,border-color .16s,color .16s,transform .16s}
#w .nav button:hover{background:rgba(255,255,255,.035);border-color:#344b5c;transform:translateX(2px)}
#w .nav button.on{color:#fff;background:linear-gradient(90deg,rgba(239,189,78,.17),rgba(239,189,78,.045));border-color:rgba(239,189,78,.36);box-shadow:inset 3px 0 var(--ac)}
#w .nav button.on::after{content:"";position:absolute;right:10px;top:50%;width:5px;height:5px;border-radius:50%;background:var(--ac);transform:translateY(-50%);box-shadow:0 0 10px rgba(239,189,78,.7)}
#w .pages{height:calc(100vh - 20px)}
#w .view{scrollbar-color:#3d5364 #0b151e;scrollbar-width:thin}
#w .view::-webkit-scrollbar{width:8px}
#w .view::-webkit-scrollbar-thumb{background:#344b5b;border:2px solid #0b151e;border-radius:8px}
#w h1{font-size:31px;line-height:1.12;font-weight:620;letter-spacing:-.6px;margin:2px 0 5px}
#w h2{font-size:15px;letter-spacing:.055em;margin:13px 0 7px;color:#b8c7d2!important}
#w .sub{font-size:14px;line-height:1.4;color:#b9c8d4;margin-bottom:9px}
.ctl{gap:9px;padding:8px 10px;border-radius:11px;background:linear-gradient(135deg,rgba(24,40,52,.98),rgba(16,29,39,.98));border-color:#2a4051;box-shadow:0 8px 22px rgba(0,0,0,.12)}
.ctl .it{font-size:14px}
.ctl input[type=number],.ctl select{font-size:14px;border-radius:8px}
.ctl button{font-size:13px;font-weight:650;border-radius:8px;padding:6px 12px;transition:all .15s}
.ctl button:hover{transform:translateY(-1px);box-shadow:0 4px 12px rgba(0,0,0,.2)}
.ctl button.preset-selected{border-color:var(--ac)!important;color:#ffe4a3!important;background:rgba(239,189,78,.16)!important;box-shadow:inset 0 0 0 1px rgba(239,189,78,.28),0 0 0 1px rgba(239,189,78,.08)!important}
.ctl button.preset-selected.save-preset{opacity:1}
.gr{display:grid;grid-template-columns:minmax(170px,.82fr) minmax(300px,1.45fr) minmax(230px,1fr);gap:9px;margin-top:10px;background:transparent;border:0;padding:0}
.gr>div{min-width:0;padding:10px 10px 6px;border:1px solid #2b4152;border-radius:13px;background:linear-gradient(150deg,rgba(22,38,50,.98),rgba(14,26,36,.98));box-shadow:0 10px 26px rgba(0,0,0,.15);transition:border-color .18s,transform .18s,box-shadow .18s}
.gr>div:hover{border-color:#476174;transform:translateY(-2px);box-shadow:0 14px 30px rgba(0,0,0,.22)}
.gr h3{font-size:16px;font-weight:700;letter-spacing:.01em}
.gr p{font-size:13px;color:#666666;margin:4px 0 0}
#w table{font-size:14px}
#w th{font-size:13px;padding:7px 8px;background:#13212c;border-bottom-color:var(--ac)}
#w td{font-size:13.5px;padding:6px 8px}
#w .tf tbody tr:hover td{background:rgba(255,255,255,.025)}
.sc{border-color:#2d4354;border-radius:11px;background:rgba(13,25,35,.55)}
.sb{font-size:14px;line-height:1.55;column-gap:26px}
.sb div{padding:3px 7px;border-bottom:1px solid rgba(47,68,84,.55);border-radius:4px;transition:background .14s}
.sb div:hover{background:rgba(255,255,255,.035)}
.sb a{font-weight:550}
.nt{font-size:12px;line-height:1.4;color:#9eafbd}
.method-grid{gap:10px}
.mt{padding:12px 14px;border-color:#2b4050;border-radius:12px;background:linear-gradient(150deg,#152430,#111d27);font-size:14px;line-height:1.48;box-shadow:0 8px 24px rgba(0,0,0,.12)}
.mt h4{font-size:13px;letter-spacing:.07em;margin-bottom:7px}
.mt li{margin:4px 0}
.mt b{color:#f0f4f7}
#p3 h1,#p4 h1,#p5 h1{margin-bottom:8px}
#p3 .method-grid{padding-bottom:10px}
.cmp{grid-template-columns:minmax(345px,.92fr) minmax(0,1.4fr);gap:10px;margin-top:8px}
.cmp>div{padding:9px 10px;border-radius:12px;border-color:#E5E5E5;background:linear-gradient(150deg,#14232e,#101c26);box-shadow:0 9px 24px rgba(0,0,0,.16)}
.cmp>div:first-child>h2{font-size:14px;letter-spacing:.07em;color:#d2dde5!important}
#ct th,#ct td{font-size:12.5px;line-height:1.25;padding:4px 3px}
#ct th:first-child,#ct td:first-child{width:39%;white-space:nowrap;overflow-wrap:normal}
#ct th:not(:first-child){text-align:center}
#w .cmp th,#w .cmp td{font-size:12.5px;line-height:1.28;padding:3px 3px}


#optNote{font-size:11.5px;line-height:1.3;color:#666666}
#p2{display:flex;flex-direction:column;overflow:hidden}
#p2>h1,#p2>.sub,#p2>.ctl{flex:0 0 auto}
#p2>.sub{margin-bottom:6px}
#p2>.ctl{padding:6px 8px;gap:7px}
#p2 .cmp{flex:1 1 auto;height:auto;min-height:0}

.cmp>div:last-child{display:flex;flex-direction:column;min-height:0}
.range-controls{display:flex;flex:0 0 auto;justify-content:flex-end;align-items:center;gap:4px;overflow-x:auto;white-space:nowrap;padding:0 0 7px;scrollbar-width:none}
.range-controls::-webkit-scrollbar{display:none}
.range-controls button{flex:0 0 auto;border:1px solid #BDBDBD;border-radius:6px;background:#FFFFFF;color:#adbdca;font:650 11.5px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;padding:5px 7px;cursor:pointer;transition:all .14s}
.range-controls button:hover{border-color:#6c8192;color:#f1f5f8;transform:translateY(-1px)}
.range-controls button.active{border-color:var(--ac);color:#ffe4a3;background:rgba(239,189,78,.12);box-shadow:0 0 0 1px rgba(239,189,78,.08)}
.chart-wrap{position:relative;display:flex;flex:1 1 auto;min-height:0;width:100%;overflow:hidden}
#cch{width:100%;height:100%;min-height:0;flex:1 1 auto}
.opt-weights-overlay{position:absolute;top:10px;left:10px;z-index:8;width:min(270px,48%);max-height:calc(100% - 20px);overflow:auto;padding:8px 10px;border:1px solid rgba(181,191,204,.24);border-radius:9px;background:rgba(13,25,35,.91);box-shadow:0 8px 22px rgba(0,0,0,.2);backdrop-filter:blur(7px);color:#E8E0EF;font:11px/1.35 Inter,ui-sans-serif,system-ui,sans-serif}
.opt-weights-overlay[hidden]{display:none}
.opt-w-title{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:5px;color:#F2E9FF;font-size:11px}
.opt-w-title span,.opt-w-foot{color:#AEB8C5;font-size:9.5px}
.opt-w-grid{display:grid;grid-template-columns:1fr 1fr;column-gap:14px;row-gap:2px}
.opt-w-item{display:flex;justify-content:space-between;gap:8px;white-space:nowrap}
.opt-w-item b{font-variant-numeric:tabular-nums;color:#F0D9FF}
.opt-w-metrics{margin-top:6px;padding-top:5px;border-top:1px solid rgba(181,191,204,.18);font-variant-numeric:tabular-nums}
.opt-w-foot{margin-top:4px;line-height:1.35}
@media(max-width:900px){.opt-weights-overlay{width:min(310px,72%);max-height:48%;font-size:10px}}
#opt{width:100%;height:0;min-height:120px;flex:1 1 auto;min-width:0}
#opt{width:100%;height:0;min-height:120px;flex:1 1 auto;min-width:0}
#optNote{flex:0 0 auto;min-height:26px;max-height:none;overflow:visible;white-space:normal}
#brkFinSub{font-size:14px;color:#c4d2dd}
#brkFinNote{font-size:13px;line-height:1.45;color:#666666;margin:5px 0 9px}

#brkFinNote.brk-stale{color:#f2bf5e;font-weight:600}
#p5>.sub{margin-bottom:8px}






#brkFinNote{margin:0 0 9px;padding:9px 12px;border:1px solid #293f50;border-left:3px solid #647f92;border-radius:9px;background:rgba(17,30,41,.82);font-size:12px;line-height:1.45;color:#666666}
#brkFinNote a{color:#efc65b;font-weight:700;text-decoration:none}
#brkFinNote a:hover{text-decoration:underline}
#p5{padding-bottom:14px}
#p5 .flow-note a{color:var(--ac);font-weight:650}
@keyframes finanzas-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
#w .view[style*="display:"]{animation:finanzas-enter .22s ease-out}
@media(max-width:1180px){
  #w{grid-template-columns:150px minmax(0,1fr);gap:8px}
  .gr{grid-template-columns:minmax(150px,.8fr) minmax(260px,1.4fr)}
  .gr>div:nth-child(3){grid-column:1/-1}
  .range-controls{justify-content:flex-start}
  .range-controls button{padding:5px 6px}
}
@media(max-width:900px){
  #w{grid-template-columns:132px minmax(0,1fr);gap:7px}
  #w h1{font-size:27px}
  .cmp{grid-template-columns:1fr;height:auto}
  #p2{overflow-y:auto}
  #p2 .cmp{flex:0 0 auto;height:auto}
  #p2 .cmp>div:first-child{overflow:visible}
  #p2 .cmp>div:last-child{min-height:470px}
  #p2 #cch{height:420px;min-height:420px;flex:0 0 auto}
  #opt{height:260px;min-height:260px;flex:0 0 auto}
  #p2>.nt{max-height:none}
  
}
@media(max-width:680px){
  #w{grid-template-columns:105px minmax(0,1fr);gap:6px;padding:6px}
  #w .nav{height:calc(100vh - 12px);top:6px;padding:6px 4px;gap:4px}
  #w .brand{font-size:14px;gap:5px;padding:5px 2px 12px}
  #w .brand-mark{width:25px;height:25px;font-size:14px}
  #w .brand small{font-size:7px;letter-spacing:.1em}
  #w .nav button{font-size:11px;padding:9px 6px}
  #w .nav button.on::after{right:5px}
  #w .pages{height:calc(100vh - 12px)}
  #w h1{font-size:24px}
  #w .sub{font-size:12.5px}
  .gr{grid-template-columns:1fr}
  .gr>div:nth-child(3){grid-column:auto}
  .ctl{gap:6px;padding:7px}
  .ctl input[type=range]{width:75px}
  #ct th,#ct td{font-size:11.5px}
  .range-controls{justify-content:flex-start}
  .range-controls button{font-size:10.5px;padding:5px 6px}
  #brkSummary{grid-template-columns:repeat(2,minmax(0,1fr))}
  
  
}


.nav-group{display:flex;flex-direction:column;gap:3px;margin-top:5px}
.nav-heading{padding:8px 10px 3px;color:#8ea5b6;font-size:10px;font-weight:800;letter-spacing:.14em;text-transform:uppercase}
.nav-group button{padding-left:19px!important}
.save-preset{opacity:.72;font-size:10px!important;padding:5px 8px!important}
.nav-bottom{margin-top:auto;padding-top:10px;border-top:1px solid rgba(142,165,182,.18)}



.chart-tools{display:flex;justify-content:space-between;align-items:center;gap:5px;flex-wrap:nowrap;padding:0 0 7px;min-width:0}
.date-controls{display:flex;align-items:center;gap:14px;white-space:nowrap;flex:0 0 auto}
.date-controls label{display:flex;align-items:center;gap:6px;color:#666666;font-size:10px;font-weight:650}
.date-field{position:relative;display:inline-flex;align-items:center;gap:5px}
.date-controls .date-text{box-sizing:border-box;width:91px;min-width:91px;padding:5px 7px;border:1px solid #BDBDBD;border-radius:6px;background:#FFFFFF;color:#eaf0f4;font:600 10.5px Inter,system-ui,sans-serif;letter-spacing:.02em}
.date-controls .date-text::placeholder{color:#748b9b;opacity:1}
.calendar-button{display:inline-flex;align-items:center;justify-content:center;flex:0 0 27px;width:27px;height:27px;padding:0;border:1px solid #BDBDBD;border-radius:6px;background:#F5F5F5;color:#c8d5de;cursor:pointer}
.calendar-button:hover{border-color:#A100FF;color:#A100FF}
.calendar-button:focus-visible{outline:2px solid #A100FF;outline-offset:2px}
.date-native{position:absolute!important;right:0;top:0;left:auto;width:27px!important;min-width:27px!important;height:27px!important;padding:0!important;border:0!important;opacity:0;pointer-events:none;color-scheme:dark}
#fee{width:64px;max-width:64px!important;padding:3px 4px}#drift{width:42px;max-width:42px!important;padding:3px 4px}#rebalance{max-width:132px!important}
#optControls{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:5px;padding:4px 6px;margin:0 0 4px;box-shadow:none}
#optControls .it{font-size:10.5px!important;gap:3px}
#optControls select{max-width:132px!important;font-size:10.5px;padding:3px 4px}
#optControls input{font-size:10.5px}
#optControls label{white-space:nowrap}
.range-controls{display:flex;flex:1 1 auto;min-width:0;justify-content:flex-end;align-items:center;gap:2px;overflow:hidden;white-space:nowrap;padding:0;scrollbar-width:none}
.range-controls button{flex:0 0 auto;border:1px solid #BDBDBD;border-radius:6px;background:#FFFFFF;color:#adbdca;font:650 10.5px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;padding:4px 5px;cursor:pointer;transition:all .14s}
#optNote{flex:0 0 auto;min-height:30px;max-height:none;overflow:visible;white-space:normal;font-size:10.8px;line-height:1.28;margin:4px 0 0;color:#666666}
.opt-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:5px}
.opt-head>h2{margin:2px 0 4px!important}
@media(max-width:1180px){.chart-tools{gap:5px}.date-controls{gap:11px}.date-controls .date-text{width:78px;min-width:78px}.range-controls button{padding:4px 4px;font-size:10px}}
@media(max-width:900px){.chart-tools{overflow-x:auto;justify-content:flex-start}.range-controls{flex:0 0 auto;overflow:visible}.date-controls{flex:0 0 auto}}

@media(max-width:900px){
  
  
  
}
@media(max-width:680px){
  
  
  
  
}
.brk-fallback{height:100%;overflow:auto;border:1px solid #E5E5E5;border-radius:12px;background:rgba(13,25,35,.55);padding:12px}
.brk-fallback table{width:100%;border-collapse:collapse}
.brk-fallback th,.brk-fallback td{padding:7px 9px;border-bottom:1px solid #2a3d4d;text-align:right}
.brk-fallback th:first-child,.brk-fallback td:first-child{text-align:left}
.brk-fallback td strong{color:#202020}
#p3 .method-grid .mt{border-left:2px solid rgba(239,189,78,.38);position:relative}
#p3 .method-grid .mt:hover{border-left-color:var(--ac);box-shadow:0 10px 26px rgba(0,0,0,.18)}
.gr>div:hover{transform:none!important}
.gr>div{transition:border-color .18s,box-shadow .18s}
.gr .color-load{animation:cartera-color-load .72s ease-out both}
@keyframes cartera-color-load{0%{filter:saturate(.08);opacity:.58}65%{filter:saturate(.72);opacity:.9}100%{filter:saturate(1);opacity:1}}
@media(max-width:680px){#w .brand{font-size:18px;padding:6px 3px 12px}.nav-heading{font-size:8px;letter-spacing:.06em;padding:7px 4px 2px}.date-controls{width:100%;justify-content:flex-start;gap:14px}.date-controls .date-text{width:78px;min-width:78px}}

#brkFinSub{font-size:14px;color:#c4d2dd}
#p5>.brk-fin-meta{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px;margin:0 0 8px}
#brkFinNote{display:inline;margin:0;padding:0;border:0;background:none;box-shadow:none;font-size:12px;line-height:1.4;color:#666666}
#brkFinNote.brk-stale{color:#f2bf5e;font-weight:600}
#brkFinNote a{color:#efc65b;font-weight:700;text-decoration:none}
#brkFinNote a:hover{text-decoration:underline}
#brkFlow{width:100%;height:calc(100vh - 220px);min-height:420px;border:1px solid #E5E5E5;border-radius:13px;background:linear-gradient(145deg,#13232e,#FFFFFF);box-shadow:0 10px 28px rgba(0,0,0,.16);overflow:hidden}
#p5{padding-bottom:14px}
/* Identidad editorial inspirada en consultoría global: negro, blanco y violeta. */
:root{--acn-black:#000000;--acn-white:#FFFFFF;--acn-violet:#A100FF;--acn-purple:#7500C0;--acn-indigo:#460073;--accent:#A100FF;--ink:#202020;--muted:#666666;--line:#E5E5E5;--paper:#FFFFFF;--surface:#F5F5F5;--font-display:"Source Serif 4",Georgia,serif;--font-ui:"Inter","Helvetica Neue",Arial,sans-serif}
html{scroll-behavior:smooth}
#w{--bg:#FFFFFF;--sf:#FFFFFF;--bd:#E5E5E5;--tx:#202020;--t2:#444444;--t3:#666666;--ac:#A100FF;--active:#A100FF;--glow:rgba(161,0,255,.08);display:flex;flex-direction:column;gap:0;width:100%;height:100vh;min-height:0;overflow:hidden;padding:0;background:#FFFFFF;color:#202020;color-scheme:light;font:14px/1.5 var(--font-ui),sans-serif}
#w *{box-sizing:border-box}
#w .skip-link{position:absolute;z-index:1000;left:12px;top:-60px;padding:10px 14px;background:#A100FF;color:#FFFFFF;font-weight:700;text-decoration:none}
#w .skip-link:focus{top:12px}
#w .nav{position:relative;top:auto;align-self:stretch;display:flex;flex:0 0 auto;flex-direction:row;align-items:center;gap:22px;width:100%;height:auto;min-height:72px;padding:10px clamp(18px,3vw,48px);border:0;border-bottom:1px solid #333;border-radius:0;background:#000000;color:#FFFFFF;box-shadow:none}
#w .brand{display:block;flex:0 0 auto;padding:0 20px 0 0;color:#FFFFFF;font:500 25px/1.1 var(--font-display),Georgia,serif;letter-spacing:-.02em}
#w .brand-mark{display:none}
#w .brand small{display:block;margin-top:4px;color:#C7C7C7;font:600 9px/1 var(--font-ui),sans-serif;letter-spacing:.15em}
#w .nav-group{display:flex;flex-direction:row;align-items:center;gap:5px;margin:0}
#w .nav-heading{padding:0 8px 0 0;color:#AFAFAF;font:600 9px/1.2 var(--font-ui),sans-serif;letter-spacing:.12em;text-transform:uppercase;white-space:nowrap}
#w .nav button,#w .nav-group button,#w .nav-bottom button{position:relative;width:auto;min-width:0;padding:15px 11px 14px;border:0;border-radius:0;background:transparent;color:#FFFFFF;font:600 12px/1.2 var(--font-ui),sans-serif;text-align:left;white-space:nowrap;cursor:pointer;transition:color .18s ease,background .18s ease}
#w .nav button:hover{transform:none;border-color:transparent;background:rgba(255,255,255,.08);color:#FFFFFF}
#w .nav button.on{border:0;border-radius:0;background:transparent;color:#FFFFFF;box-shadow:none}
#w .nav button.on::after{content:"";position:absolute;left:10px;right:10px;bottom:0;top:auto;width:auto;height:3px;border-radius:0;background:#A100FF;transform:none;box-shadow:none}
#w .nav-bottom{margin:0 0 0 auto;padding:0;border:0}
#w .nav-bottom button{padding-right:0}
#w .pages{flex:1 1 auto;min-width:0;width:100%;max-width:1680px;height:auto;min-height:0;margin:0 auto;padding:24px clamp(18px,3vw,48px);overflow:hidden}
#w .view{width:100%;height:100%;min-width:0;overflow-x:hidden;overflow-y:auto;scrollbar-color:#A100FF #F5F5F5;scrollbar-width:thin}
#w .view::-webkit-scrollbar{width:8px}
#w .view::-webkit-scrollbar-thumb{background:#BFA0D0;border:2px solid #FFFFFF;border-radius:0}
#w h1{margin:0 0 7px;color:#000000!important;font:400 clamp(32px,4vw,52px)/1.08 var(--font-display),Georgia,serif;letter-spacing:-.025em}
#w h2{margin:20px 0 9px;color:#202020!important;font:600 13px/1.3 var(--font-ui),sans-serif;letter-spacing:.06em;text-transform:uppercase}
#w .sub{margin-bottom:14px;color:#666666;font-size:14px;line-height:1.5}
#w .ctl{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:10px 0;border:0;border-top:1px solid #E5E5E5;border-bottom:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;box-shadow:none}
#w .ctl .it{gap:7px;color:#202020;font-size:13px;font-weight:600}
#w .ctl input[type=range]{accent-color:#A100FF}
#w .ctl input[type=number],#w .ctl select{padding:6px 8px;border:1px solid #BDBDBD;border-radius:0;background:#FFFFFF!important;color:#202020!important;font:13px var(--font-ui),sans-serif}
#w .ctl button,#w button:not(.calendar-button){border:1px solid #202020;border-radius:0;background:#FFFFFF!important;color:#202020!important;font:600 12px/1.2 var(--font-ui),sans-serif;transition:background .18s ease,color .18s ease,border-color .18s ease}
#w .ctl button{padding:8px 12px}
#w .ctl button:hover,#w button:not(.calendar-button):hover{border-color:#A100FF;background:#A100FF!important;color:#FFFFFF!important;transform:none;box-shadow:none}
#w .ctl button.preset-selected{border-color:#A100FF!important;background:#A100FF!important;color:#FFFFFF!important;box-shadow:none!important;opacity:1}
#w .nav button:not(.on){background:transparent!important;border-color:transparent!important;color:#C9C1D3!important;box-shadow:none!important}
#w .nav button:hover:not(.on){transform:translateX(3px)!important;border-color:rgba(161,0,255,.52)!important;background:rgba(161,0,255,.14)!important;color:#FFFFFF!important;box-shadow:0 5px 16px rgba(161,0,255,.12)!important}
#w .nav button.on{border-color:#E7D3F7!important;background:linear-gradient(110deg,#FFFFFF,#F5EBFF)!important;color:#542078!important;box-shadow:0 5px 20px rgba(161,0,255,.19),inset 3px 0 #A100FF!important}
#w .gr{display:grid;grid-template-columns:minmax(170px,.82fr) minmax(290px,1.45fr) minmax(230px,1fr);gap:14px;margin-top:15px;padding:0;border:0;border-radius:0;background:transparent}
#w .gr>div{min-width:0;padding:14px 12px 9px;border:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;box-shadow:none;transition:border-color .18s ease,background .18s ease}
#w .gr>div:hover{border-color:#A100FF;background:#FFFFFF;transform:none;box-shadow:none}
#w .gr h3{color:#202020!important;font:600 15px/1.3 var(--font-ui),sans-serif}
#w .gr p{color:#666666;font-size:12px}
#w table{width:100%;border-collapse:collapse;background:#FFFFFF;color:#202020;font:13px/1.4 var(--font-ui),sans-serif;font-variant-numeric:tabular-nums}
#w th{position:sticky;top:0;padding:8px 9px;border:0;border-bottom:2px solid #A100FF;background:#000000;color:#FFFFFF;font-size:11px;font-weight:600}
#w td{padding:7px 9px;border:0;border-bottom:1px solid #E5E5E5;color:#333333}
#w .tf tbody tr:hover td{background:#F5F5F5}
#w .tf td b,#w .kp td b{color:#000000}
#w .sc{max-height:440px;overflow:auto;border:0;border-top:1px solid #E5E5E5;border-radius:0;background:#FFFFFF}
#w .sb{columns:2;column-gap:42px;column-fill:balance;margin:12px 0;padding:0 0 0 30px;color:#202020;font:13px/1.5 var(--font-ui),sans-serif}
#w .sb li{break-inside:avoid;padding:5px 7px;border-bottom:1px solid #E5E5E5}
#w .sb li::marker{color:#A100FF;font-weight:700}
#w .sb a{color:#202020;text-decoration:none;font-weight:500}
#w .sb a:hover{color:#7500C0;text-decoration:underline;text-underline-offset:3px}
#w .w{color:#B42318}
#w .nt{margin-top:14px;padding-top:9px;border-top:1px solid #E5E5E5;color:#666666;font-size:12px;line-height:1.45}
#w .S{color:#3974B9}.Q{color:#BB6500}.B{color:#31804A}
#w .ctl select{max-width:190px;background:#FFFFFF!important;color:#202020!important;border:1px solid #BDBDBD;border-radius:0}
#w .ctl label.it{color:#333333}
#w .chip{border:1px solid #BDBDBD;border-radius:0;background:#FFFFFF;color:#202020}
#w .chip input{accent-color:#A100FF}
#w .delta-col{border-left:1px solid #A100FF;background:rgba(161,0,255,.045);font-weight:700!important}
#w .cmp{grid-template-columns:minmax(345px,.92fr) minmax(0,1.4fr);gap:14px;margin-top:14px}
#w .cmp>div{min-width:0;padding:13px;border:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;box-shadow:none}
#w .cmp>div:first-child>h2{color:#202020!important}
#w #ct th,#w #ct td{font-size:11.5px;line-height:1.3;padding:5px 4px}
#w #ct tr.metric-first td{border-top:2px solid #A100FF}
#w #cd{color:#666666}
#w #cf .rebalance-note,#w #optNote{color:#666666}
#w .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
#w .mt{min-width:0;padding:15px 16px;border:1px solid #E5E5E5;border-left:2px solid #E5E5E5;border-radius:0;background:#FFFFFF;color:#444444;box-shadow:none;font:13px/1.55 var(--font-ui),sans-serif}
#w .mt:hover,#w #p3 .method-grid .mt:hover{border-color:#A100FF;border-left-color:#A100FF;background:#FFFFFF;box-shadow:none}
#w .mt h4{margin:0 0 9px;color:#7500C0;font:700 11px/1.3 var(--font-ui),sans-serif;letter-spacing:.1em}
#w .mt p{margin:0}
#w .mt li{margin:4px 0}
#w .mt b{color:#202020}
#w .method-intro{list-style:none;margin-left:-17px;margin-bottom:8px;font-weight:700;color:#202020}
#w .method-reference a{color:#7500C0;text-decoration:underline;text-underline-offset:3px}
#w #brkSummary>div{padding:12px 14px;border:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;color:#444444;font-size:12px;box-shadow:none}
#w #brkSummary b{color:#202020;font-size:15px}
#w .flow-note,#w #brkFinSub{color:#666666}
#w #brkFinNote{padding:0;border:0;border-radius:0;background:transparent;color:#666666}
#w #brkFinNote a,#w #p5 .flow-note a{color:#7500C0}
#w #brkFlow{border:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;box-shadow:none}
#w .brk-fallback{border:1px solid #E5E5E5;border-radius:0;background:#FFFFFF;color:#202020}
#w .brk-fallback th{background:#000000;color:#FFFFFF}
#w .date-controls label{color:#444444}
#w .date-controls .date-text{border:1px solid #BDBDBD;border-radius:0;background:#FFFFFF;color:#202020;font:600 11px var(--font-ui),sans-serif}
#w .calendar-button{border:1px solid #BDBDBD;border-radius:0;background:#FFFFFF;color:#202020}
#w .calendar-button:hover,#w .calendar-button:focus-visible{border-color:#A100FF;color:#7500C0;outline-color:#A100FF}
#w .range-controls button{border:1px solid #BDBDBD;border-radius:0;background:#FFFFFF;color:#202020;font:600 11px/1.2 var(--font-ui),sans-serif}
#w .range-controls button:hover,#w .range-controls button.active{border-color:#A100FF;background:#A100FF;color:#FFFFFF}
#w .site-footer{flex:0 0 auto;padding:8px clamp(18px,3vw,48px);border-top:1px solid #333;background:#000000;color:#BDBDBD;font:11px/1.4 var(--font-ui),sans-serif}
#w ::selection{background:#A100FF;color:#FFFFFF}
#w :focus-visible{outline:2px solid #A100FF;outline-offset:3px}
@media(max-width:1180px){#w .nav{gap:10px;padding-inline:18px}#w .nav-heading{display:none}#w .gr{grid-template-columns:minmax(150px,.8fr) minmax(260px,1.4fr)}#w .gr>div:nth-child(3){grid-column:1/-1}}
@media(max-width:900px){#w .nav{min-height:62px;gap:8px;padding:8px 12px}#w .brand{font-size:22px;padding-right:6px}#w .nav button{font-size:11px;padding:13px 7px}#w .nav-group{gap:0}#w .pages{padding:18px 16px}#w h1{font-size:36px}#w .method-grid{grid-template-columns:1fr}#w .cmp{grid-template-columns:1fr}}
@media(max-width:680px){#w .nav{flex-wrap:wrap;gap:3px;padding:8px 10px}#w .brand{flex:0 0 100%;padding:2px 4px 5px;font-size:21px}#w .nav-group{display:contents}#w .nav-heading{display:none}#w .nav button,#w .nav-bottom button{flex:1 1 18%;min-width:0;padding:10px 3px;font-size:10.5px;text-align:center}#w .nav-bottom{display:contents}#w .nav button.on::after{left:4px;right:4px;height:2px}#w .pages{padding:14px 12px}#w h1{font-size:29px}#w .sub{font-size:12.5px}#w .gr{grid-template-columns:1fr}#w .gr>div:nth-child(3){grid-column:auto}#w .ctl{gap:6px;padding:7px 0}#w .ctl input[type=range]{width:70px}#w #ct th,#w #ct td{font-size:10.5px;padding:4px 2px}#w .range-controls{justify-content:flex-start;overflow-x:auto}#w .chart-tools{flex-wrap:wrap;overflow:visible}#w .date-controls{width:100%;justify-content:flex-start;gap:10px}#w .sb{columns:2;column-gap:20px;font-size:11px}#w .site-footer{padding:8px 12px}}
@media(prefers-reduced-motion:reduce){#w *,#w *::before,#w *::after{scroll-behavior:auto!important;animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}

/* Tema nocturno y navegación lateral. */
:root{--acn-black:#08070D;--acn-white:#FFFFFF;--acn-violet:#A100FF;--acn-purple:#7500C0;--accent:#A100FF;--ink:#F5F1FA;--muted:#A69DB4;--line:#30283E;--paper:#09080F;--surface:#15111E;--font-display:"Inter",Arial,sans-serif;--font-ui:"Inter","Helvetica Neue",Arial,sans-serif}
html,body{height:100%;margin:0;overflow:hidden;background:#09080F;color:#F5F1FA;color-scheme:dark}
#w{--bg:#09080F;--sf:#12101B;--bd:#30283E;--tx:#F5F1FA;--t2:#CEC6D9;--t3:#9A91A7;--ac:#A100FF;--active:#FFFFFF;display:grid!important;grid-template-columns:188px minmax(0,1fr);grid-template-rows:minmax(0,1fr);gap:14px;width:100%;height:100vh;height:100dvh;min-height:0;overflow:hidden;padding:12px;background:radial-gradient(ellipse at 82% 0%,rgba(92,25,131,.16),transparent 38%),var(--bg);color:var(--tx);color-scheme:dark;font:14px/1.45 var(--font-ui),sans-serif}
#w *{box-sizing:border-box}
#w .nav{grid-column:1;grid-row:1;position:relative;top:auto;align-self:stretch;display:flex;flex-direction:column;align-items:stretch;width:100%;height:100%;min-height:0;gap:7px;padding:16px 10px 18px;border:1px solid #30263D;border-radius:16px;background:linear-gradient(165deg,#171121,#100D17 68%,#0D0A13);box-shadow:0 14px 42px rgba(0,0,0,.28)}
#w .brand{display:block;flex:0 0 auto;padding:4px 10px 22px;color:#FFFFFF;font:750 23px/1.1 var(--font-ui),sans-serif;letter-spacing:-.7px}
#w .brand-mark{display:none}
#w .nav-group{display:flex;flex-direction:column;align-items:stretch;gap:4px;margin:8px 0 0}
#w .nav-heading{padding:7px 10px 5px;color:#92869F;font:750 9px/1.2 var(--font-ui),sans-serif;letter-spacing:.16em;text-transform:uppercase}
#w .nav button,#w .nav-group button,#w .nav-bottom button{position:relative;display:flex;align-items:center;width:100%;min-width:0;padding:11px;border:1px solid transparent;border-radius:9px;background:transparent;color:#C9C1D3;font:650 13px/1.25 var(--font-ui),sans-serif;text-align:left;white-space:normal;cursor:pointer;transition:background .18s,color .18s,border-color .18s,transform .18s,box-shadow .18s}
#w .nav-group button{padding-left:14px}
#w .nav button:hover{transform:translateX(3px);border-color:rgba(161,0,255,.42);background:rgba(161,0,255,.13);color:#FFFFFF}
#w .nav button.on{border-color:#D8DDE2;background:linear-gradient(110deg,#FFFFFF,#F5F6F7);color:#303943;box-shadow:0 3px 12px rgba(0,0,0,.07),inset 3px 0 #AEB6BF}
#w .nav button.on::after{content:none}
#w .nav-icon{display:block;flex:0 0 17px;width:17px;height:17px;margin-right:10px;fill:none;stroke:#89939E;stroke-width:1.55;stroke-linecap:round;stroke-linejoin:round;opacity:.78}
#w .nav button.on .nav-icon{stroke:#68737E;opacity:.95}
#w .nav button span{min-width:0}
#w .nav-bottom{margin-top:auto;padding-top:10px;border-top:1px solid rgba(166,157,180,.18)}
#w .pages{grid-column:2;grid-row:1;min-width:0;width:100%;max-width:none;height:100%;min-height:0;margin:0;padding:9px 10px 5px;overflow:hidden}
#w .view{width:100%;height:100%;min-width:0;min-height:0;overflow:hidden;scrollbar-width:none}
#w .view::-webkit-scrollbar{display:none}
#w h1{margin:0 0 5px;color:#FFFFFF!important;font:700 clamp(25px,2.2vw,34px)/1.12 var(--font-ui),sans-serif;letter-spacing:-.7px}
#w h2{margin:13px 0 7px;color:#D9D0E5!important;font:750 12px/1.3 var(--font-ui),sans-serif;letter-spacing:.09em;text-transform:uppercase}
#w .sub{margin:0 0 8px;color:#AAA1B7;font-size:12.5px;line-height:1.35}
#w a{color:#D5A9FF}#w a:hover{color:#FFFFFF}
#w .ctl{display:flex;gap:7px;align-items:center;flex-wrap:wrap;padding:7px 9px;border:1px solid #30283E;border-radius:11px;background:linear-gradient(130deg,#171321,#110E18);box-shadow:0 8px 24px rgba(0,0,0,.16)}
#w .ctl .it{gap:7px;color:#E8E1EF;font-size:12.5px;font-weight:700}
#w .ctl input[type=range],#w .chip input{accent-color:#A100FF}
#w .ctl input[type=number],#w .ctl select{padding:5px 7px;border:1px solid #463650;border-radius:7px;background:#0E0B14!important;color:#F5F1FA!important;font:650 12px var(--font-ui),sans-serif}
#w .ctl button,#w button:not(.calendar-button){padding:6px 10px;border:1px solid #493653;border-radius:8px;background:#1A1422!important;color:#EDE6F4!important;font:650 11.5px/1.2 var(--font-ui),sans-serif;transition:all .18s}
#w .ctl button:hover,#w button:not(.calendar-button):hover{transform:translateY(-1px);border-color:#FFFFFF;background:#FFFFFF!important;color:#542078!important;box-shadow:0 5px 16px rgba(161,0,255,.18)}
#w .ctl button.preset-selected{border-color:#E9D8F7!important;background:#FFFFFF!important;color:#542078!important;box-shadow:0 0 0 1px rgba(161,0,255,.18),0 5px 16px rgba(161,0,255,.17)!important;opacity:1}
#w .gr{display:grid;grid-template-columns:minmax(150px,.82fr) minmax(270px,1.45fr) minmax(205px,1fr);gap:9px;margin-top:9px;padding:0;border:0;background:transparent}
#w .gr>div{min-width:0;min-height:0;padding:9px;border:1px solid #30283E;border-radius:12px;background:linear-gradient(150deg,#171321,#100D17);box-shadow:0 8px 22px rgba(0,0,0,.16);transition:border-color .18s,transform .18s}
#w .gr>div:hover{transform:translateY(-1px);border-color:#76518B;background:linear-gradient(150deg,#1D1729,#130F1C)}
#w .gr h3{color:#F5F1FA!important;font:700 14px/1.25 var(--font-ui),sans-serif}
#w .gr p{color:#A69DB4;font-size:11.5px;margin:3px 0 0}
#w table{width:100%;border-collapse:collapse;background:transparent;color:#F1ECF6;font:12px/1.3 var(--font-ui),sans-serif;font-variant-numeric:tabular-nums}
#w th{position:sticky;top:0;padding:6px 7px;border:0;border-bottom:1px solid #A100FF;background:#20172A;color:#F8F3FC;font-size:10.5px;font-weight:750}
#w td{padding:4px 7px;border:0;border-bottom:1px solid rgba(153,133,171,.18);color:#D4CCDE}
#w .tf tbody tr:hover td{background:rgba(255,255,255,.045)}
#w .tf td b,#w .kp td b{color:#FFFFFF}
#w .sc{flex:1 1 auto;min-height:0;max-height:none;overflow:auto;border:1px solid #30283E;border-radius:10px;background:#100D17}
#w .sb{columns:4;column-gap:22px;column-fill:balance;height:calc(100% - 66px);overflow:hidden;margin:8px 0 0;padding:0 0 0 23px;color:#E7E0ED;font:12px/1.32 var(--font-ui),sans-serif}
#w .sb li{break-inside:avoid;padding:3px 5px;border-bottom:1px solid rgba(153,133,171,.17)}
#w .sb li::marker{color:#C58AFF;font-weight:800}
#w .sb a{color:#E9D8F7;text-decoration:none;font-weight:550}
#w .sb a:hover{color:#FFFFFF;text-decoration:underline;text-decoration-color:#A100FF;text-underline-offset:3px}
#w .w{color:#FF9A9D}
#w .nt{margin-top:5px;padding-top:5px;border-top:1px solid #30283E;color:#A69DB4;font-size:10.5px;line-height:1.3}
#w .S{color:var(--spy)!important}#w .Q{color:var(--qqq)!important}#w .B{color:var(--brk)!important}
#w .chip{border:1px solid #493653;border-radius:8px;background:#171321;color:#EDE6F4}
#w .delta-col{border-left:1px solid #B56AF0!important;background:rgba(161,0,255,.18)!important;color:#FFFFFF!important;font-weight:750!important}
#w .delta-col b{color:#FFFFFF}
#w #ct th.delta-col{background:#5A267B!important;border-bottom:1px solid #D7A5FF;color:#FFFFFF!important}
#w .cmp{display:grid;grid-template-columns:minmax(340px,.92fr) minmax(0,1.35fr);gap:9px;margin-top:8px;min-height:0}
#w .cmp>div{min-width:0;min-height:0;padding:8px 9px;border:1px solid #30283E;border-radius:11px;background:linear-gradient(150deg,#171321,#100D17);box-shadow:0 7px 20px rgba(0,0,0,.16);overflow:hidden}
#w .cmp>div:first-child{display:flex;flex-direction:column}
#w .cmp>div:first-child>h2{margin:1px 0 5px;color:#D9D0E5!important}
#w #ct{flex:0 0 auto;table-layout:fixed;width:100%;background:transparent}
#w #ct th,#w #ct td{font-size:10.5px;line-height:1.2;padding:3px}
#w #ct th:first-child,#w #ct td:first-child{width:39%;white-space:nowrap;text-align:left}
#w #ct th:not(:first-child),#w #ct td:not(:first-child){text-align:center}
#w #ct th{background:#20172A}
#w #ct tr.metric-first td{border-top:1px solid #594365}
#w #ct tr.metric-highlight td{font-weight:700}
#w #cd{color:#C9C0D3}
#w #cf .rebalance-note,#w #optNote{color:#A69DB4}
#w #p2{display:flex;flex-direction:column;overflow:hidden}
#w #p2>h1,#w #p2>.sub,#w #p2>.ctl{flex:0 0 auto}
#w #p2>.sub{margin-bottom:5px}
#w #p2>.ctl{padding:5px 7px;gap:6px}
#w #p2 .cmp{flex:1 1 auto;height:auto;min-height:0}
#w #p2 .chart-wrap{height:0;flex:1 1 0;min-height:0}
#w #p2 .cmp>div:last-child{height:100%;min-height:0}
#w #p2 #cch{height:100%;min-height:0;flex:1 1 0}

#w .cmp>div:last-child{display:flex;flex-direction:column;min-height:0}
#w .chart-tools{display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:nowrap;padding:0 0 5px;min-width:0}
#w .date-controls{display:flex;align-items:center;gap:9px;white-space:nowrap;flex:0 0 auto}
#w .date-controls label{display:flex;align-items:center;gap:5px;color:#BEB5CA;font-size:10px;font-weight:650}
#w .date-controls .date-text{width:85px;min-width:85px;padding:4px 6px;border:1px solid #493653;border-radius:7px;background:#0E0B14;color:#F1ECF6;font:600 10px var(--font-ui),sans-serif}
#w .date-controls .date-text::placeholder{color:#81758D}
#w .calendar-button{display:inline-flex;align-items:center;justify-content:center;flex:0 0 25px;width:25px;height:25px;padding:0;border:1px solid #493653;border-radius:7px;background:#171321;color:#E6DBEF;cursor:pointer}
#w .calendar-button:hover,#w .calendar-button:focus-visible{border-color:#D9B4F5;background:#FFFFFF;color:#542078;outline-color:#A100FF}
#w .date-native{color-scheme:dark}
#w .range-controls{display:flex;flex:1 1 auto;min-width:0;justify-content:flex-end;align-items:center;gap:3px;overflow:hidden;white-space:nowrap;padding:0}
#w .range-controls button{flex:0 0 auto;padding:4px 6px;border:1px solid #493653;border-radius:7px;background:#171321;color:#D6CDDF;font:650 10px/1.2 var(--font-ui),sans-serif}
#w .range-controls button:hover,#w .range-controls button.active{border-color:#FFFFFF;background:#FFFFFF;color:#542078}
#w #cch{width:100%;height:0;min-height:0;flex:1 1 0}
#w #opt{width:100%;height:0;min-height:130px;flex:1 1 auto;min-width:0}
#w .opt-head>h2{margin:1px 0 3px!important}
#w #optNote{flex:0 0 auto;min-height:22px;max-height:34px;overflow:hidden;white-space:normal;font-size:10px;line-height:1.25}
#w .method-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:9px;height:calc(100% - 46px);min-height:0}
#w .mt{min-width:0;min-height:0;overflow:hidden;padding:10px 11px;border:1px solid #30283E;border-left:2px solid #68427B;border-radius:10px;background:linear-gradient(145deg,#171321,#100D17);color:#D4CCDE;box-shadow:0 7px 18px rgba(0,0,0,.14);font:12px/1.32 var(--font-ui),sans-serif}
#w .mt:hover,#w #p3 .method-grid .mt:hover{border-color:#8F5CAE;border-left-color:#A100FF;background:linear-gradient(145deg,#1C1627,#120E1A)}
#w .mt h4{margin:0 0 6px;color:#D4A9F5;font:800 10px/1.3 var(--font-ui),sans-serif;letter-spacing:.1em}
#w .mt p{margin:0 0 5px}
#w .mt ul,#w .mt ol{margin:0;padding-left:16px}
#w .mt li{margin:2px 0}
#w .mt b{color:#FFFFFF}
#w .mt table{font-size:10px;line-height:1.2}
#w .mt th,#w .mt td{padding:3px 4px!important;font-size:10px!important}
#w .mt th{position:static;background:#21182B}
#w .mt td{color:#D4CCDE}
#w #objectiveText li{font-size:11.5px;line-height:1.28}
#w #p4>.sub{margin-bottom:5px}
#w #p5{display:flex;flex-direction:column;overflow:hidden}
#w #p5>.sub{margin-bottom:7px}
#w #brkFinSub{color:#D2C8DD;font-size:12px}
#w #brkFinNote{padding:0;border:0;border-radius:0;background:transparent;color:#BDB2CA;font-size:11px}
#w #brkFinNote.brk-stale{color:#FFCC77;font-weight:700}
#w #brkFinNote a,#w #p5 .flow-note a{color:#D5A9FF}
#w .flow-note{color:#A69DB4}
#w #brkSummary>div{padding:9px 11px;border:1px solid #30283E;border-radius:10px;background:#15111E;color:#CFC6D9;font-size:11px}
#w #brkSummary b{color:#FFFFFF;font-size:14px}
#w #brkFlow{flex:1 1 auto;width:100%;height:0;min-height:0;border:1px solid #30283E;border-radius:11px;background:#12101B;box-shadow:none;overflow:hidden}
#w .brk-fallback{border:1px solid #30283E;border-radius:10px;background:#12101B;color:#E7E0ED}
#w .brk-fallback th{background:#21182B;color:#FFFFFF}
#w ::selection{background:#A100FF;color:#FFFFFF}
#w :focus-visible{outline:2px solid #C98AFF;outline-offset:2px}
@media(max-width:1250px){#w{grid-template-columns:166px minmax(0,1fr);gap:10px;padding:10px}#w .pages{padding:7px}#w .gr{grid-template-columns:minmax(145px,.8fr) minmax(250px,1.4fr)}#w .gr>div:nth-child(3){grid-column:1/-1}#w .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr))}#w .sb{columns:3}}
@media(max-width:960px){#w{grid-template-columns:142px minmax(0,1fr);gap:8px;padding:8px}#w .nav{padding:12px 7px}#w .brand{font-size:20px;padding:4px 7px 17px}#w .nav button{font-size:12px;padding:10px 8px}#w h1{font-size:25px}#w .cmp{grid-template-columns:minmax(310px,.95fr) minmax(0,1.05fr)}#w .cmp>div{padding:6px}#w .sb{columns:3}}
@media(max-width:760px){html,body{height:auto;min-height:100%;overflow:auto}#w{display:flex!important;flex-direction:column;height:auto;min-height:100vh;overflow:visible;padding:7px;gap:7px}#w .nav{position:relative;display:flex;flex-direction:row;align-items:center;flex-wrap:wrap;gap:3px;width:100%;height:auto;min-height:0;padding:7px;border-radius:11px}#w .brand{flex:0 0 100%;padding:2px 5px 5px;font-size:19px}#w .nav-group{display:contents}#w .nav-heading{display:none}#w .nav button,#w .nav-bottom button{flex:1 1 17%;width:auto;min-width:0;padding:9px 4px;font-size:10px;text-align:center;justify-content:center}
#w .nav-icon{flex-basis:15px;width:15px;height:15px;margin-right:5px}#w .nav-bottom{display:contents}#w .pages{height:auto;min-height:calc(100vh - 115px);padding:7px 4px;overflow:visible}#w .view{height:auto;min-height:calc(100vh - 125px);overflow:visible}#w #p1,#w #p2,#w #p3,#w #p4,#w #p5{overflow:visible}#w .gr{grid-template-columns:1fr 1fr}#w .gr>div:nth-child(3){grid-column:1/-1}#w .method-grid{height:auto;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto}#w .mt{overflow:visible}#w .sb{height:auto;overflow:visible;columns:2}#w .cmp{grid-template-columns:1fr;height:auto}#w .cmp>div:last-child{min-height:470px}#w #cch{height:410px;min-height:410px;flex:0 0 auto}#w #opt{height:260px;min-height:260px;flex:0 0 auto}#w .chart-tools{flex-wrap:wrap;overflow:visible}#w .date-controls{width:100%;justify-content:flex-start}#w .range-controls{justify-content:flex-start;overflow-x:auto}}
@media(max-width:460px){#w .gr{grid-template-columns:1fr}#w .gr>div:nth-child(3){grid-column:auto}#w .method-grid{grid-template-columns:1fr}#w .sb{columns:1}#w .ctl{gap:5px}#w .ctl input[type=range]{width:55px}#w #ct th,#w #ct td{font-size:9.5px;padding:3px 1px}}
@media(prefers-reduced-motion:reduce){#w *,#w *::before,#w *::after{scroll-behavior:auto!important;animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}

/* Ajustes finales de navegación y proporciones del área de trabajo. */
#w{grid-template-columns:158px minmax(0,1fr)!important}
#w .nav-heading{max-width:95px;white-space:normal;line-height:1.25}
#w .nav-bottom{margin:7px 0 0;padding:0;border:0}
#w .nav-bottom button{padding-right:11px;justify-content:flex-start;text-align:left}
@media(max-width:1250px){#w{grid-template-columns:150px minmax(0,1fr)!important}}
@media(max-width:960px){#w{grid-template-columns:138px minmax(0,1fr)!important}}

/* Escalas, paleta y distribuciones finales. */
#w{
  --spy:#A100FF;--qqq:#FF50A0;--brk:#E6E6DC;--optimal:#BE82FF;--portfolio:#FFFFFF;
  --gray-dark:#202020;--gray-mid:#616160;--gray-light:#A2A2A0;
  --accent-deep:#7500C0;--accent-soft:#C9A6E8;--neutral-mid:#8A8790;--neutral-soft:#D6D3CC;
  --positive:#8CE1AA;--negative:#FF9A9D;--neutral:#D7C2E8;--cash:#BFA7D5;
  font:16px/1.5 var(--font-ui),sans-serif
}
#w .nav button,#w .nav-group button,#w .nav-bottom button{font-size:13.5px}
#w h2{font-size:14px}
#w .sub{font-size:14px;line-height:1.45}
#w .ctl .it{font-size:14px}
#w .ctl input[type=number],#w .ctl select{font-size:14px}
#w .ctl button,#w button:not(.calendar-button){font-size:13px}
#w table{font-size:14px;line-height:1.4}
#w th{font-size:13px}
#w td{font-size:14px}
#w .gr>div{padding:12px 11px 10px}
#w .gr h3{display:inline-block;margin:0 8px 0 0;font-size:16px}
#w .gr p{display:inline-block;margin:0;color:#AAA1B7;font-size:13.5px;line-height:1.35}
#w .sb{columns:3;column-gap:28px;height:calc(100% - 66px);overflow:auto;font:14px/1.45 var(--font-ui),sans-serif}
#w .sb li{padding:5px 7px}
#w .mt{overflow:auto;font:14px/1.42 var(--font-ui),sans-serif}
#w .mt h4{font-size:13px;margin-bottom:7px}
#w .mt table,#w .mt td,#w .mt th{font-size:13px!important;line-height:1.32}
#w .mt td,#w .mt th{padding:4px 5px!important}
#w .mt details{margin-top:3px}
#w .mt details summary{color:#D5A9FF;font-size:12.5px;font-weight:700;cursor:pointer}
#w .mt details small{display:block;margin-top:5px;color:#D4CCDE;font-size:12.5px;line-height:1.4}
#w #objectiveText li{font-size:13.5px;line-height:1.38;margin:5px 0}
#w .date-controls{gap:11px}
#w .date-field{gap:6px}
#w .date-controls .date-text{width:78px;min-width:78px;flex:0 0 78px;padding:6px 7px;font-size:13px}
#w .calendar-button{flex:0 0 30px;width:30px;height:30px}
#w #ct th,#w #ct td{font-size:13px;line-height:1.28;padding:4px 3px}
#w #brkSummary>div{font-size:14px;line-height:1.45}
#w #brkSummary b{font-size:15px}
#w .flow-note,#w #brkFinNote{font-size:13px;line-height:1.4}
#w #p3 .method-grid{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:12px;height:calc(100% - 42px)}
#w #p3 .mt{min-height:0}
@media(max-width:1250px){
  #w .sb{columns:2}
  #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr))}
}
@media(max-width:760px){
  #w .gr h3,#w .gr p{display:block}
  #w .gr p{margin-top:2px}
  #w .sb{height:auto;columns:2;overflow:visible}
  #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto;height:auto}
  #w #p3 .mt{overflow:visible}
  #w .date-controls .date-text{width:96px;min-width:96px;flex-basis:96px}
}
@media(max-width:460px){
  #w .sb{columns:1}
  #w #p3 .method-grid{grid-template-columns:1fr}
  #w .date-controls{flex-wrap:wrap;gap:8px}
  #w .date-controls .date-text{width:78px;min-width:78px;flex-basis:78px;font-size:12.5px}
  #w .calendar-button{width:28px;flex-basis:28px;height:28px}
}

/* Ajustes de experiencia y responsive — 02/12/2026 */
#w{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#w h1,#w h2,#w h3,#w h4,#w button,#w input,#w select,#w table{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#w .pages{max-width:2400px;margin:0 auto}
#w .section-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:nowrap;min-width:0;min-height:37px;margin:0 0 5px}
#w .section-head h1{flex:0 0 auto;margin:0;font-family:Inter,ui-sans-serif,system-ui,sans-serif;font-size:clamp(24px,2vw,31px);line-height:1.12;letter-spacing:-.55px;white-space:nowrap}
#w .section-head>.sub{flex:1 1 auto;min-width:0;max-width:none;margin:0 0 3px auto;color:#AAA1B7;font-size:11.5px;line-height:1.25;text-align:right}
#w .cmp-meta{display:flex;flex-direction:row;align-items:baseline;justify-content:space-between;gap:9px;flex-wrap:wrap;white-space:normal;overflow:visible;min-width:0}
#w .cmp-panel-head{min-height:20px;margin:1px 0 5px;justify-content:flex-start;gap:8px;flex-wrap:nowrap}
#w .cmp-panel-head h2,#w .opt-head h2{flex:0 0 auto;margin:0!important}
#w #p2 .opt-head{justify-content:flex-start;gap:8px;flex-wrap:nowrap}
#w .cmp-panel-meta{display:flex;flex:1 1 auto;align-items:baseline;justify-content:flex-start;gap:6px;min-width:0;color:#AAA1B7;font-size:10.5px;line-height:1.25;text-align:left}
#w #cs{display:block;overflow:visible;white-space:normal;text-overflow:clip}
#w #cf{max-width:none;overflow:visible;white-space:normal;font-size:10.5px;line-height:1.25;color:#AAA1B7;flex-direction:row;flex-wrap:wrap;align-items:baseline;justify-content:flex-start;gap:3px 7px}
#w #cf .rebalance-note{display:block;flex:0 1 auto;min-width:0;min-height:0;overflow:visible;text-overflow:clip;white-space:normal;font-size:10.5px;line-height:1.25;color:inherit;text-align:left;margin:0}
#w #cf .w{flex:1 1 100%;font-size:10.5px;line-height:1.25;white-space:normal;overflow:visible;text-align:left;margin:0}
#w .kp .source-link{color:#D5A9FF;text-decoration:none;font-weight:700}
#w .kp .source-link:hover{text-decoration:underline;text-underline-offset:2px}
#w .date-controls .date-text{width:78px;min-width:78px;flex-basis:78px}
#w .section-head .header-alloc{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;font-size:12.5px;font-weight:700}
#w .section-head .header-plus,#w .section-head .header-sep{color:#776A83}
#w .section-head .header-meta{color:#AAA1B7;font-size:11.5px;font-weight:500;white-space:nowrap}
#w #p5{display:flex;flex-direction:column;min-height:0;overflow:hidden}
#w #p5 .section-head{flex:0 0 auto}
#w #p5 .brk-fin-meta{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:baseline;gap:3px 12px;margin:0;text-align:right}
#w #brkFinSub{color:#AAA1B7;font-size:12.5px}
#w #brkFinNote{flex:1 1 100%;margin:0;padding:0;border:0;background:transparent;color:#AAA1B7;font-size:11px;line-height:1.25}
#w #p5 #brkSummary{display:block;flex:0 0 auto;margin:2px 0 8px}
#w #brkSummary>.brk-operating-summary{display:grid;grid-template-columns:minmax(0,1fr);gap:2px;padding:7px 11px;border:1px solid #30283E;border-radius:9px;background:linear-gradient(135deg,#171321,#110E18);color:#CEC6D9;font-size:12px;line-height:1.3}
#w #brkSummary .brk-summary-heading b{display:block;margin:0;color:#F5F1FA;font-size:13px}
#w #brkSummary .brk-summary-amount strong{display:block;color:#FFFFFF;font-size:17px;line-height:1.2}
#w #brkSummary .brk-summary-change,#w #brkSummary .brk-summary-margin,#w #brkSummary .brk-summary-margin-change{font-size:12px;color:#CEC6D9}
#w #brkSummary .brk-summary-spacer{height:6px}
#w #p5 #brkFlow{flex:1 1 auto;min-height:0;max-height:calc(100vh - 170px);margin:0}
#w #p4 .sb{font-size:15px;line-height:1.48}
#w #p3{display:flex;flex-direction:column;min-height:0;overflow:hidden}
#w #p3 .method-grid{flex:1 1 auto;min-height:0;height:auto;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:12px;padding-bottom:0}
#w #p3 .mt{min-width:0;min-height:0;overflow:hidden;padding:12px 14px;font-size:14px;line-height:1.38}
#w #p3 .mt h4{font-size:13px;margin-bottom:7px}
#w #p3 .mt li{margin:3px 0}
#w #p3 .mt:nth-child(3){font-size:13px;line-height:1.3}
#w #p3 .mt table,#w #p3 .mt td,#w #p3 .mt th{font-size:12.5px!important;line-height:1.28}
#w #p3 .mt td,#w #p3 .mt th{padding:3px 5px!important}
#w #ct th:not(:first-child),#w #ct td:not(:first-child){text-align:right!important}
#w #ct th:first-child,#w #ct td:first-child{text-align:left!important}
#w .opt-head{margin:16px 0 0!important}
#w #opt{min-height:0;flex:1 1 auto}
#w .cmp>div:last-child{position:relative;min-height:0}
#w #p2 .cmp{height:auto;min-height:0;flex:1 1 auto}
#w #p2 .cmp>div:last-child{min-height:0}
#w #p2 #cch{height:0;min-height:0;flex:1 1 0}
#w #p2>.nt{flex:0 0 auto;max-height:28px;margin-top:4px}
/* Comparativa: el panel de valor base 100 ocupa toda la altura útil disponible. */
#w #p2 .cmp>div:last-child{min-height:0;display:flex;flex-direction:column}
#w #p2 .cmp>div:last-child .chart-wrap{height:auto;min-height:0;flex:1 1 0}
#w #p2 .cmp>div:last-child #cch{height:100%;min-height:0;flex:1 1 0}

#w .gr>div,#w .gr>div:hover{transform:none;transition:none;box-shadow:0 8px 22px rgba(0,0,0,.13)}
#w .gr>div:hover{border-color:#3B2F4A}
#w .range-controls button:hover{transform:none}
#w .fin-splash{position:fixed;inset:0;z-index:99999;display:grid;place-items:center;overflow:auto;padding:clamp(16px,3vw,34px);background:radial-gradient(ellipse at 66% 48%,rgba(161,0,255,.13),transparent 44%),#08070D;pointer-events:auto;opacity:1;visibility:visible;transition:opacity .38s ease,visibility .38s ease}
#w .fin-splash.is-loading{opacity:0;visibility:hidden;pointer-events:none}
#w .fin-splash.is-hidden{opacity:0;visibility:hidden;pointer-events:none}
#w .fin-splash-content{width:min(1080px,100%);margin:auto;display:flex;flex-direction:column;gap:clamp(14px,2.6vh,24px);animation:fin-splash-in .55s cubic-bezier(.2,.75,.25,1) both}
#w .fin-splash-content::before{content:"";position:absolute;z-index:-1;width:min(65vw,700px);height:min(65vw,700px);top:12%;right:10%;border-radius:50%;background:radial-gradient(circle,rgba(161,0,255,.18),rgba(255,80,160,.09) 48%,transparent 72%);filter:blur(22px);animation:fin-splash-glow 3.2s ease-in-out infinite alternate}
#w .fin-splash-brand{color:#FFFFFF;font:700 13px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;letter-spacing:.28em;text-align:center}
#w .fin-splash-main{display:grid;grid-template-columns:minmax(220px,.78fr) minmax(0,1fr);align-items:center;gap:clamp(16px,4vw,58px);min-height:0}
#w .fin-splash-copy{min-width:0;padding:clamp(14px,2.7vw,34px) 0}
#w .fin-splash-kicker{margin-bottom:14px;color:#C5A9E3;font:600 10px/1.3 Inter,ui-sans-serif,system-ui,sans-serif;letter-spacing:.2em;text-transform:uppercase}
#w .fin-splash-quote{margin:0;color:#FFFFFF;font:italic 500 clamp(22px,3.1vw,36px)/1.32 "Source Serif 4",Georgia,serif;text-wrap:balance}
#w .fin-splash-source{margin-top:22px;color:#B5AABE;font:500 12px/1.4 Inter,ui-sans-serif,system-ui,sans-serif;text-align:right}
#w .fin-splash-source a{color:inherit;text-decoration:none;border-bottom:1px solid rgba(197,169,227,.35)}
#w .fin-splash-source a:hover{color:#FFFFFF;border-color:#A100FF}
#w .fin-splash-portrait{display:flex;align-items:center;justify-content:center;min-width:0;min-height:0}
#w .fin-splash img{display:block;width:min(100%,360px);max-width:100%;max-height:61vh;height:auto;object-fit:contain;border-radius:0;box-shadow:none;filter:drop-shadow(0 0 16px rgba(161,0,255,.2)) drop-shadow(0 0 35px rgba(255,80,160,.14))}
#w .fin-splash-controls{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap}
#w .fin-splash-pause{display:flex;align-items:center;justify-content:flex-start;gap:9px;width:188px;min-width:188px;flex:0 0 188px;box-sizing:border-box;padding:8px 12px;border:1px solid #49395B;border-radius:999px;background:#15111E;color:#FFFFFF;cursor:pointer;font:500 11px/1 Inter,ui-sans-serif,system-ui,sans-serif}
#w #finSplashPauseLabel{display:inline-block;flex:1 1 auto;min-width:0;text-align:center;white-space:nowrap}
#w .fin-splash-pause:hover{border-color:#A100FF}
#w .fin-splash-count{display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:conic-gradient(#C77DFF var(--progress,100%),#40344C 0);color:#FFFFFF;font:700 11px/1 Inter,ui-sans-serif,system-ui,sans-serif;position:relative}
#w .fin-splash-count::before{content:"";position:absolute;inset:3px;border-radius:50%;background:#15111E}
#w .fin-splash-count span{position:relative;z-index:1;letter-spacing:0;font:700 11px/1 Inter,ui-sans-serif,system-ui,sans-serif}
#w .fin-splash-status{color:#A2A2A0;font:12px/1.4 Inter,ui-sans-serif,system-ui,sans-serif}
#w .fin-splash-enter{border:1px solid #A100FF;border-radius:999px;background:#A100FF;color:#FFFFFF;padding:11px 18px;cursor:pointer;font:600 12px/1 Inter,ui-sans-serif,system-ui,sans-serif;transition:background .15s ease,border-color .15s ease}
#w .fin-splash-enter:hover{background:#8700D6;border-color:#8700D6}
@keyframes fin-splash-in{from{opacity:0;transform:translateY(8px) scale(.985)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes fin-splash-glow{from{opacity:.55;transform:scale(.96)}to{opacity:1;transform:scale(1.04)}}
@media(max-width:760px){#w .fin-splash-main{grid-template-columns:minmax(125px,.56fr) minmax(0,1fr);gap:8px}#w .fin-splash img{width:100%;max-height:46vh}#w .fin-splash-copy{padding:5px 0}#w .fin-splash-quote{font-size:clamp(19px,5vw,27px)}#w .fin-splash-source{font-size:10px;margin-top:12px}#w .fin-splash-brand{font-size:11px}#w .fin-splash-status{flex-basis:100%;text-align:center;order:3}#w .fin-splash-controls{gap:8px}}
@media(max-width:420px){#w .fin-splash-main{grid-template-columns:112px minmax(0,1fr)}#w .fin-splash img{max-height:40vh}#w .fin-splash-quote{font-size:19px}}
@media(max-height:640px) and (min-width:761px){#w .fin-splash-content{gap:8px}#w .fin-splash img{max-height:48vh}#w .fin-splash-copy{padding:4px 0}#w .fin-splash-quote{font-size:24px}}
@media(prefers-reduced-motion:reduce){#w .fin-splash-content,#w .fin-splash-content::before{animation:none}#w .fin-splash{transition:none}}
@media(max-width:1450px),(max-height:850px){
  #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr))}
  #w #p3 .mt{padding:9px 11px;font-size:13px;line-height:1.3}
  #w #p3 .mt:nth-child(3){font-size:12.5px}
  #w #p3 .mt h4{font-size:12.5px;margin-bottom:5px}
  #w .section-head>.sub{max-width:72%}
}
@media(max-width:960px){
  #w #p5 #brkFlow{max-height:calc(100vh - 150px)}
  #w #p4 .sb{font-size:14px}
}
@media(max-width:760px){
  #w .section-head{flex-direction:column;align-items:flex-start;gap:2px;min-height:0;margin-bottom:8px}
  #w .section-head h1{white-space:normal}
  #w .section-head>.sub{max-width:100%;width:100%;margin:0;text-align:left}
  #w .section-head .header-meta{white-space:normal}
  #w #p2 .cmp-meta{align-items:flex-start;gap:3px 8px}
  #w #p2 .cmp-panel-meta{font-size:10.5px;line-height:1.3}
  #w #p2 #cf .rebalance-note{font-size:10.5px}
  #w #p5 .brk-fin-meta{justify-content:flex-start;text-align:left}
  #w #p5 #brkFlow{max-height:none;flex:0 0 auto}
  #w #p3 .method-grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto;height:auto;flex:0 0 auto}
  #w #p3 .mt{overflow:visible}
  #w #p2 .cmp{height:auto;flex:0 0 auto}
  #w #p2 .chart-wrap{height:410px;min-height:410px;flex:0 0 410px}
  #w #p2 #cch{height:410px;min-height:410px;flex:0 0 auto}
}
@media(max-width:460px){
  #w #p3 .method-grid{grid-template-columns:1fr;grid-template-rows:auto}
}
@media(prefers-reduced-motion:reduce){
  #w .fin-splash,#w .fin-splash-content{animation-duration:.01ms!important;animation-delay:0ms!important}
  #w .fin-splash-content::before{filter:none}
}
/* Marca principal: isotipo degradado a la izquierda y título blanco, centrados como conjunto. */
#w .nav button.brand{
  display:flex;align-items:center;justify-content:center;gap:11px;
  width:100%;min-width:0;min-height:66px;margin:0;padding:10px 9px;
  border:1px solid transparent;border-radius:9px;background:transparent;
  color:#FFFFFF;font:750 16px/1.15 var(--font-ui),sans-serif;letter-spacing:-.35px;
  text-align:left;white-space:normal;cursor:pointer;
  transition:color .18s ease,background .18s ease,border-color .18s ease;
}
#w .nav button.brand img{
  display:block;flex:0 0 42px;width:42px;height:42px;object-fit:contain;
  filter:drop-shadow(0 0 7px rgba(161,0,255,.28)) drop-shadow(0 0 15px rgba(255,80,160,.16));
}
#w .nav button.brand span{display:block;flex:0 1 auto;min-width:0;max-width:145px;text-align:left}
#w .nav button.brand:hover{
  transform:none;border-color:rgba(161,0,255,.35);
  background:rgba(161,0,255,.08);color:#FFFFFF;
}
#w .nav button.brand:active{background:rgba(161,0,255,.16)}
@media(max-width:960px){
  #w .nav button.brand{min-height:60px;gap:8px;padding:8px 6px;font-size:15px}
  #w .nav button.brand img{flex-basis:38px;width:38px;height:38px}
  #w .nav button.brand span{max-width:125px}
}
@media(max-width:760px){
  #w .nav button.brand{flex:0 0 100%;width:100%;min-height:54px;padding:6px 5px;font-size:17px}
  #w .nav button.brand img{flex-basis:36px;width:36px;height:36px}
  #w .nav button.brand span{max-width:none}
}

/* Berkshire: metadatos compactos en una sola línea y Sankey limitado al espacio disponible. */
#w #p5 .section-head h1 .brk-title-margin{display:inline;font-size:clamp(11px,.78vw,14px);font-weight:500;letter-spacing:0;color:#776A83;white-space:normal}
#w #p5 .brk-fin-meta{display:flex;flex-wrap:nowrap;align-items:baseline;justify-content:flex-end;gap:0;min-width:0;max-width:100%;overflow:hidden;white-space:nowrap}
#w #p5 #brkFinSub,#w #p5 #brkFinNote{flex:0 1 auto;min-width:0;margin:0;white-space:nowrap;font-size:clamp(8.5px,.55vw,10.5px);line-height:1.25}
#w #p5 #brkFinNote{overflow:hidden;text-overflow:ellipsis}
#w #p5 #brkFinNote a{color:#7500C0;white-space:nowrap}
#w #p5 #brkFlow{flex:1 1 0;height:0;min-height:0;max-height:calc(100vh - 120px);margin:0;overflow:hidden}
@media(max-width:760px){
  #w #p5 .brk-fin-meta{width:100%;justify-content:flex-start;overflow:hidden}
  #w #p5 #brkFinSub,#w #p5 #brkFinNote{font-size:8.5px}
  #w #p5 #brkFlow{height:clamp(360px,calc(100vh - 210px),520px)!important;min-height:360px!important;max-height:none;flex:0 0 auto}
}

/* Ponderación: selector compacto y encabezado alineado; barras verticales y acumulado en eje secundario. */
#w .weight-head{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0;margin:0 0 5px}
#w .weight-head>div{flex:1 1 auto;min-width:0}
#w .gr .weight-head h3{display:block;margin:0!important}
#w .gr .weight-head p{display:block;margin:2px 0 0!important;color:#A69DB4;font-size:11.5px;line-height:1.3;white-space:normal}
#w .weight-head label{display:flex;align-items:center;gap:5px;flex:0 0 auto;color:#A69DB4;font-size:10.5px;font-weight:650;white-space:nowrap}
#w .weight-head input[type=number]{width:52px;min-width:0;padding:4px 5px;border:1px solid #493653;border-radius:7px;background:#0E0B14;color:#F5F1FA;font:650 12px var(--font-ui),sans-serif;text-align:center;font-variant-numeric:tabular-nums}
#w .weight-head input[type=number]:focus{border-color:#C58AFF;outline:1px solid #A100FF}
@media(max-width:460px){#w .weight-head{gap:6px}#w .weight-head label{font-size:10px}#w .weight-head input[type=number]{width:48px}}

/* Comparativa: usar todo el alto real del área de trabajo, sin depender de alturas intrínsecas. */
#w #p2{
  display:flex;flex-direction:column!important;
  height:100%!important;min-height:0!important;overflow:hidden!important;
}
#w #p2>.section-head,#w #p2>#cc{flex:0 0 auto!important}
#w #p2>.cmp{
  display:grid!important;
  grid-template-columns:minmax(340px,.92fr) minmax(0,1.35fr)!important;
  grid-template-rows:minmax(0,1fr)!important;
  flex:1 1 0!important;height:0!important;min-height:0!important;
  max-height:none!important;overflow:hidden!important;
}
#w #p2>.cmp>div{height:100%!important;min-height:0!important;overflow:hidden!important}
#w #p2>.cmp>div:last-child{
  display:grid!important;grid-template-columns:minmax(0,1fr)!important;
  grid-template-rows:auto minmax(0,1fr)!important;
  align-self:stretch!important;min-height:0!important;height:100%!important;
  overflow:hidden!important;
}
#w #p2 .chart-tools{grid-row:1;min-width:0;min-height:0}
#w #p2 .chart-wrap{
  grid-row:2;display:block!important;position:relative!important;
  width:100%!important;height:100%!important;min-height:0!important;
  max-height:none!important;flex:none!important;overflow:hidden!important;
}
#w #p2 #cch{
  display:block!important;width:100%!important;height:100%!important;
  min-height:0!important;max-height:none!important;flex:none!important;
}
@media(max-width:960px) and (min-width:761px){
  #w #p2>.cmp{grid-template-columns:minmax(0,.95fr) minmax(0,1.05fr)!important}
}
@media(max-width:760px){
  #w #p2{height:auto!important;min-height:calc(100vh - 120px)!important;overflow:visible!important}
  #w #p2>.cmp{
    grid-template-columns:minmax(0,1fr)!important;
    grid-template-rows:auto auto!important;
    flex:0 0 auto!important;height:auto!important;overflow:visible!important;
  }
  #w #p2>.cmp>div:last-child{height:470px!important;min-height:470px!important;grid-template-rows:auto minmax(0,1fr)!important}
  #w #p2 .chart-wrap{height:100%!important;min-height:0!important}
  #w #p2 #cch{height:100%!important;min-height:0!important}
}
#w #p6{height:100%;min-height:0;display:flex;flex-direction:column;overflow:hidden;padding:0 3px;gap:5px}
#w #p6 .section-head{flex:0 0 auto;display:flex;align-items:baseline;gap:12px;min-width:0;margin:0}
#w #p6 .section-head h1{font-size:clamp(22px,2vw,29px);margin:0}
#w #p6 .section-head .sub{margin:0;font-size:11px}
#w #p6 .spx-intro{flex:0 0 auto;display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:0;margin:0;color:#C9C0D3;font-size:11px;line-height:1.3}
#w #p6 .spx-intro #spxSummary{font-variant-numeric:tabular-nums}
#w #p6 .spx-intro #spxCoverage{color:#A69DB4;white-space:nowrap}
#w #p6 .spx-revision{flex:0 0 auto;margin:0;color:#C9C0D3;font-size:11px;line-height:1.3;font-variant-numeric:tabular-nums}
#w #p6 .spx-revision b{color:#F2EAF8}
#w #p6 .spx-error{flex:0 0 auto;margin:0;padding:5px 8px;border:1px solid #7B3B42;border-radius:7px;color:#FFD2D5;background:#2C1117;font-size:10px}
#w #p6 .spx-controls{flex:0 0 auto;display:flex;align-items:center;gap:10px;min-height:27px;margin:0}
#w #p6 .spx-period,#w #p6 .spx-scale{display:flex;align-items:center;gap:4px}
#w #p6 .spx-period button,#w #p6 .spx-scale button{border:1px solid #493653;border-radius:6px;background:#15111B;color:#C9C0D3;padding:4px 9px;font:600 10px var(--font-ui),sans-serif;cursor:pointer}
#w #p6 .spx-period button.on,#w #p6 .spx-scale button.on{border-color:#A100FF;background:#321647;color:#FFF}
#w #p6 .spx-period button:focus-visible,#w #p6 .spx-scale button:focus-visible{outline:2px solid #C58AFF;outline-offset:2px}
#w #p6 #spxUpdated{margin-left:auto;color:#A69DB4;font-size:10px;white-space:nowrap}
#w #p6 .spx-grid{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:minmax(0,2.05fr) minmax(275px,.95fr);grid-template-rows:minmax(0,1.02fr) minmax(0,.98fr);gap:8px}
#w #p6 .spx-card{display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden;padding:7px 9px;border:1px solid #342B40;border-radius:9px;background:linear-gradient(145deg,#15111B,#100D15)}
#w #p6 .spx-card-head{flex:0 0 auto;display:flex;align-items:baseline;justify-content:space-between;gap:8px;min-width:0}
#w #p6 .spx-card h2{margin:0;color:#E9E1F0;font-size:12px;font-weight:750;letter-spacing:.025em}
#w #p6 .spx-card-head>span{color:#A69DB4;font-size:10px;white-space:nowrap}
#w #p6 .spx-statline{flex:0 0 auto;min-height:15px;margin:3px 0 3px;color:#C9C0D3;font-size:11px;line-height:1.3;font-variant-numeric:tabular-nums}
#w #p6 .spx-chart{flex:1 1 auto;width:100%;height:100%;min-height:0}
#w #p6 .spx-fill{flex:1 1 auto;min-height:0}
#w #p3 .spx-method-notes{color:#C9C0D3;font-size:11px;line-height:1.5}
#w #p3 .spx-method-notes a{color:#C58AFF}
@media(max-width:1050px){#w #p6 .spx-grid{grid-template-columns:minmax(0,1.7fr) minmax(255px,1fr)}}
@media(max-height:730px) and (min-width:761px){#w #p6{gap:3px}#w #p6 .spx-card{padding:5px 7px}#w #p6 .spx-grid{gap:5px}}
@media(max-width:760px){
 #w #p6{height:auto;min-height:calc(100vh - 120px);overflow:visible;padding:0}
 #w #p6 .section-head{display:block}
 #w #p6 .spx-intro{display:block;white-space:normal}
 #w #p6 .spx-intro #spxCoverage{display:block;white-space:normal} #w #p6 .spx-revision{white-space:normal}
 #w #p6 .spx-controls{flex-wrap:wrap}
 #w #p6 .spx-grid{flex:none;grid-template-columns:minmax(0,1fr);grid-template-rows:auto;gap:8px}
 #w #p6 .spx-card{min-height:260px}
 #w #p6 .spx-evolution{height:390px}
 #w #p6 .spx-weekly,#w #p6 .spx-pe-card,#w #p6 .spx-distribution{height:280px}
}
/* Metodología: cuatro módulos legibles en una sola pantalla. */
#w #p3{display:flex!important;flex-direction:column;gap:7px;min-height:0;height:100%;overflow:hidden!important;padding-bottom:0}
#w #p3 .method-head{display:flex;flex:0 0 auto;flex-direction:row;align-items:baseline;justify-content:space-between;gap:12px;min-height:0;margin:0 0 5px}
#w #p3 .method-head h1{margin:0;white-space:nowrap}
#w #p3 .method-head .sub{max-width:76%;margin:0;text-align:right;font-size:12px;line-height:1.3}
#w #p3 .method-grid{display:grid!important;flex:1 1 auto;min-height:0;height:auto!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;grid-template-rows:repeat(2,minmax(0,1fr))!important;align-content:stretch;gap:9px;overflow:hidden;padding:0!important}
#w #p3 .mt{min-width:0;min-height:0;overflow:hidden!important;padding:11px 13px!important;font:12.5px/1.34 var(--font-ui),sans-serif}
#w #p3 .mt h4{margin:0 0 7px;font-size:11.5px;line-height:1.25;letter-spacing:.075em}
#w #p3 .mt p{margin:0 0 6px;line-height:1.34}
#w #p3 .mt ul{display:grid;gap:4px;margin:0;padding:0 0 0 16px}
#w #p3 .mt li{margin:0;line-height:1.32}
#w #p3 .mt table{width:100%;table-layout:auto;margin:0 0 6px}
#w #p3 .mt th,#w #p3 .mt td{padding:3px 5px!important;font-size:10.5px!important;line-height:1.22}
#w #p3 .method-sources td{overflow-wrap:anywhere}
#w #p3 .method-exposure #kp td:first-child{width:66%}
#w #p3 .method-exposure #kp td:last-child{text-align:right;white-space:nowrap}
#w #p3 .method-note{margin:5px 0 0;color:#A69DB4;font-size:10.5px;line-height:1.3}
#w #p3 .method-quality ul+ul{margin-top:5px;padding-top:5px;border-top:1px solid rgba(166,157,180,.2)}
/* Bloquear cualquier desplazamiento mientras se muestra la bienvenida. */
html:has(#w.app-preparing),body:has(#w.app-preparing),
html:has(#w .fin-splash:not(.is-hidden)),body:has(#w .fin-splash:not(.is-hidden)){
 height:100%!important;min-height:0!important;overflow:hidden!important;overscroll-behavior:none!important
}
#w.app-preparing{height:100vh!important;min-height:0!important;overflow:hidden!important}
#w .fin-splash{overflow:hidden!important;overscroll-behavior:none!important;touch-action:none}
@media(max-height:850px) and (min-width:761px){
 #w #p3{gap:5px}
 #w #p3 .method-head{margin-bottom:2px}
 #w #p3 .method-head h1{font-size:27px}
 #w #p3 .method-head .sub{font-size:11px}
 #w #p3 .method-grid{gap:7px}
 #w #p3 .mt{padding:8px 10px!important;font-size:11.5px;line-height:1.28}
 #w #p3 .mt h4{margin-bottom:5px;font-size:11px}
 #w #p3 .mt ul{gap:3px}
 #w #p3 .mt li{line-height:1.27}
 #w #p3 .mt th,#w #p3 .mt td{padding:2px 4px!important;font-size:10px!important}
}
@media(max-height:650px) and (min-width:761px){
 #w #p3 .method-head .sub{display:none}
 #w #p3 .mt{padding:6px 8px!important;font-size:10.5px;line-height:1.22}
 #w #p3 .mt li{line-height:1.2}
}
@media(max-width:760px){
 #w #p3{height:100%;overflow-y:auto!important;overscroll-behavior:contain}
 #w #p3 .method-head{flex-wrap:wrap;align-items:flex-start}
 #w #p3 .method-head .sub{max-width:100%;text-align:left}
 #w #p3 .method-grid{flex:0 0 auto;height:auto!important;grid-template-columns:minmax(0,1fr)!important;grid-template-rows:auto!important;overflow:visible;padding-bottom:8px!important}
 #w #p3 .mt{overflow:visible!important}
}

/* Metodología: cuatro módulos compactos, sin solapamiento y adaptables. */
#w #p3{display:flex!important;flex-direction:column;gap:6px;min-height:0;height:100%;overflow:hidden!important;padding:0 2px 0 0}
#w #p3 .method-head{display:flex;flex:0 0 auto;align-items:baseline;justify-content:space-between;gap:12px;min-height:0;margin:0 0 2px}
#w #p3 .method-head h1{margin:0;white-space:nowrap;font-size:clamp(22px,1.9vw,28px)}
#w #p3 .method-head .sub{max-width:78%;margin:0;text-align:right;font-size:11px;line-height:1.25}
#w #p3 .method-grid{display:grid!important;flex:1 1 auto;min-height:0;height:auto!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;grid-template-rows:repeat(2,minmax(0,1fr))!important;align-content:stretch;gap:8px;overflow:hidden;padding:0!important}
#w #p3 .mt{box-sizing:border-box;min-width:0;min-height:0;overflow:hidden!important;padding:9px 11px!important;font:11.5px/1.3 var(--font-ui),sans-serif}
#w #p3 .mt h4{margin:0 0 5px;font-size:11px;line-height:1.2;letter-spacing:.07em}
#w #p3 .mt p{margin:0 0 4px;line-height:1.26}
#w #p3 .mt ul{display:grid;gap:2px;margin:0;padding:0 0 0 14px}
#w #p3 .mt li{margin:0;line-height:1.25;overflow-wrap:anywhere}
#w #p3 .mt table{width:100%;table-layout:fixed;margin:0 0 4px;border-collapse:collapse}
#w #p3 .mt th,#w #p3 .mt td{padding:2px 4px!important;font-size:9.5px!important;line-height:1.18;vertical-align:top}
#w #p3 .method-sources td{overflow-wrap:anywhere}
#w #p3 .method-sources td:nth-child(1){width:25%}
#w #p3 .method-sources td:nth-child(2){width:27%;font-variant-numeric:tabular-nums}
#w #p3 .method-sources td:nth-child(3){width:48%}
#w #p3 .method-exposure #kp td:first-child{width:65%}
#w #p3 .method-exposure #kp td:last-child{text-align:right;white-space:nowrap}
#w #p3 .method-note{margin:3px 0 0;color:#A69DB4;font-size:9.5px;line-height:1.2}
#w #p3 .method-quality ul+ul{margin-top:4px;padding-top:4px;border-top:1px solid rgba(166,157,180,.2)}
@media(max-height:850px) and (min-width:761px){
 #w #p3{gap:4px}
 #w #p3 .method-head .sub{font-size:10px}
 #w #p3 .method-grid{gap:6px}
 #w #p3 .mt{padding:7px 9px!important;font-size:10.8px;line-height:1.24}
 #w #p3 .mt h4{margin-bottom:4px;font-size:10.5px}
 #w #p3 .mt li{line-height:1.2}
 #w #p3 .mt th,#w #p3 .mt td{padding:1px 3px!important;font-size:9px!important}
}
@media(max-height:650px) and (min-width:761px){
 #w #p3 .method-head .sub{display:none}
 #w #p3 .mt{padding:5px 7px!important;font-size:10px;line-height:1.18}
 #w #p3 .mt li{line-height:1.16}
 #w #p3 .method-note{font-size:8.8px}
}
@media(max-width:760px){
 #w #p3{height:auto!important;min-height:calc(100vh - 120px);overflow:visible!important}
 #w #p3 .method-head{flex-wrap:wrap;align-items:flex-start}
 #w #p3 .method-head .sub{max-width:100%;text-align:left}
 #w #p3 .method-grid{flex:0 0 auto;height:auto!important;grid-template-columns:minmax(0,1fr)!important;grid-template-rows:auto!important;overflow:visible;padding-bottom:8px!important}
 #w #p3 .mt{overflow:visible!important}
 #w #p3 .method-sources table{table-layout:auto}
 #w #p3 .method-sources td{overflow-wrap:anywhere}
}
</style>
<div id="w" class="app-preparing">
<div class="fin-splash is-loading" id="finSplash" role="dialog" aria-modal="true" aria-label="Bienvenida a Inversión Racional">
 <div class="fin-splash-content">
  <div class="fin-splash-brand">INVERSIÓN RACIONAL</div>
  <div class="fin-splash-main">
   <div class="fin-splash-portrait"><img src="media/warren-buffett.webp?v=20261205b" alt="Ilustración de Warren Buffett" fetchpriority="high" decoding="async"></div>
   <div class="fin-splash-copy">
    <div class="fin-splash-kicker">Una idea para empezar</div>
    <blockquote class="fin-splash-quote" id="finSplashQuote"></blockquote>
    <div class="fin-splash-source" id="finSplashSource"></div>
   </div>
  </div>
  <div class="fin-splash-controls">
   <button class="fin-splash-pause" id="finSplashPause" type="button" autofocus aria-label="Pausar cuenta regresiva">
    <span class="fin-splash-count" id="finSplashCount" style="--progress:100%"><span id="finSplashSeconds">12</span></span>
    <span id="finSplashPauseLabel">Pausar lectura</span>
   </button>
   <span class="fin-splash-status" id="finSplashStatus" aria-live="polite">Ingresando automáticamente al terminar la lectura</span>
   <button class="fin-splash-enter" id="finSplashEnter" type="button">Ingresar ahora</button>
  </div>
 </div>
</div>
<a class="skip-link" href="#p1">Saltar al contenido</a>
<aside class="nav" role="tablist" aria-label="Secciones de Inversión Racional" inert>
 <button class="brand" type="button" aria-label="Recargar Inversión racional" title="Volver a la pantalla de inicio"><img src="favicon.svg?v=20261205" alt="" aria-hidden="true"><span>Inversión racional</span></button>
 <div class="nav-group"><div class="nav-heading">Global</div>
  <button id="nav1" class="on" role="tab" aria-selected="true" aria-controls="p1" tabindex="0" data-purpose="ajustar la mezcla SPY/QQQ/BRK y ver su exposición consolidada."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 7.5h17v12h-17z"/><path d="M3.5 9.5h17M7 7.5V5h10v2.5M15.5 13.5h5"/></svg><span>Cartera</span></button>
  <button id="nav2" role="tab" aria-selected="false" aria-controls="p2" tabindex="-1" data-purpose="comparar retorno, riesgo y liquidez; explorar combinaciones históricas sin ventas cortas."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19.5V4.5M4 19.5h17"/><path d="m6.5 15 4-4 3 2 5.5-6"/></svg><span>Comparativa</span></button>
 </div>
 <div class="nav-group"><div class="nav-heading">S&amp;P 500</div>
  <button id="nav6" role="tab" aria-selected="false" aria-controls="p6" tabindex="-1" data-purpose="explorar la valuación fundamental, las ganancias forward y las proyecciones del S&amp;P 500."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19.5V4.5M4 19.5h17"/><path d="m6.5 15 4-4 3 2 5.5-6"/><path d="M16 5.5h3v3"/></svg><span>Ganancias</span></button>
 </div>
 <div class="nav-group"><div class="nav-heading">Berkshire<br>Hathaway</div>
  <button id="nav5" role="tab" aria-selected="false" aria-controls="p5" tabindex="-1" data-purpose="explorar ingresos, gastos y resultados trimestrales publicados por Berkshire Hathaway."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19.5V4.5M4 19.5h17"/><path d="M7 16v-4M12 16V8M17 16V5.5"/></svg><span>Resultados</span></button>
  <button id="nav4" role="tab" aria-selected="false" aria-controls="p4" tabindex="-1" data-purpose="ver las empresas enlazadas en el directorio oficial de Berkshire Hathaway."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 20V5.5h17V20M2.5 20h19"/><path d="M8 20v-4h8v4M7.5 9h2M14.5 9h2M7.5 12.5h2M14.5 12.5h2"/></svg><span>Privados</span></button>
 </div>
 <div class="nav-group nav-bottom"><button id="nav3" role="tab" aria-selected="false" aria-controls="p3" tabindex="-1" data-purpose="explicar fuentes, fechas, premisas, cálculos y controles principales."><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5c3-1.5 5.7-1.2 8 1v13c-2.3-2.2-5-2.5-8-1zM20 5.5c-3-1.5-5.7-1.2-8 1v13c2.3-2.2 5-2.5 8-1z"/></svg><span>Metodología</span></button></div>
</aside>
<main class="pages" inert>
<section id="p1" class="view" role="tabpanel" aria-labelledby="nav1" tabindex="-1">
<div class="section-head"><h1 id="tt"></h1><div class="sub" id="st"></div></div>
<div class="ctl">
 <div class="it S">SPY <input id="rS" type="range" min="0" max="100" step="1"><input id="nS" type="number" min="0" max="100" step="1">%</div>
 <div class="it Q">QQQ <input id="rQ" type="range" min="0" max="100" step="1"><input id="nQ" type="number" min="0" max="100" step="1">%</div>
 <div class="it B">BRK <input id="rB" type="range" min="0" max="100" step="1"><input id="nB" type="number" min="0" max="100" step="1">%</div>
 <button id="applyOpt" title="Aplica la mejor combinación histórica para SPY, QQQ y BRK">Óptimo</button><button id="restore" title="Recupera la cartera guardada o la asignación inicial">Cartera</button><button id="spy100">SPY 100%</button><button id="qqq100">QQQ 100%</button><button id="brk100">BRK 100%</button><button id="es" class="save-preset" title="Guarda la ponderación actual para próximas consultas">Establecer</button>
</div>
<div class="gr">
 <div><h3>Cartera</h3><p id="s1"></p><div id="g1"></div></div>
 <div><div class="weight-head"><div><h3>Ponderación</h3><p id="s2"></p></div><label for="topN">Posiciones <input id="topN" type="number" min="1" max="1" step="1" value="10" inputmode="numeric" aria-label="Cantidad de posiciones visibles en Ponderación"></label></div><div id="g2"></div></div>
 <div><h3>Consolidado</h3><p id="s3"></p><div id="g3"></div></div>
</div>
<h2 id="tableTitle">Detalle</h2><div class="sc"><table class="tf" id="tf"></table></div>
</section>
<section id="p2" class="view" role="tabpanel" aria-labelledby="nav2" tabindex="-1" style="display:none">
<div class="section-head"><h1>Comparativa</h1></div>
<div class="ctl" id="cc">
 <span id="chips"></span>
 <label class="it">Otro <select id="cx"></select></label>
 <label class="it">Entren. <select id="trainPct"><option value="0">0%</option><option value="10">10%</option><option value="20">20%</option><option value="30">30%</option><option value="40">40%</option><option value="50">50%</option><option value="60">60%</option><option value="70" selected>70%</option><option value="80">80%</option><option value="90">90%</option></select></label>
 <label class="it">Δ <select id="da"></select> menos <select id="db"></select></label>
 <label class="it"><input type="checkbox" id="lg" style="accent-color:#A100FF"> Escala log</label>
  <button id="ce" title="Guarda esta comparativa como base para las próximas consultas en este navegador">Establecer</button><button id="cp">Portafolio</button><button id="cv">Vacío</button>
</div>
<div class="cmp" id="cmp"><div><div class="cmp-meta cmp-panel-head"><h2>ESTADÍSTICOS:</h2><span id="cs" class="cmp-panel-meta"></span></div><table id="ct"></table><div class="opt-head cmp-meta"><h2>HISTÓRICO:</h2><div id="cf" class="cmp-panel-meta"></div></div><div id="opt"></div></div><div><div class="chart-tools"><div class="date-controls"><label>Desde <span class="date-field"><input type="text" id="dateFromText" class="date-text" inputmode="numeric" maxlength="10" placeholder="dd/mm/aa" autocomplete="off" aria-label="Fecha desde, formato día/mes/aa"><button type="button" class="calendar-button" data-date-target="dateFrom" aria-label="Abrir calendario desde"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></svg></button><input type="date" id="dateFrom" class="date-native" tabindex="-1" aria-hidden="true"></span></label><label>Hasta <span class="date-field"><input type="text" id="dateToText" class="date-text" inputmode="numeric" maxlength="10" placeholder="dd/mm/aa" autocomplete="off" aria-label="Fecha hasta, formato día/mes/aa"><button type="button" class="calendar-button" data-date-target="dateTo" aria-label="Abrir calendario hasta"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></svg></button><input type="date" id="dateTo" class="date-native" tabindex="-1" aria-hidden="true"></span></label></div><div id="rangeControls" class="range-controls" aria-label="Período analizado"><button type="button" data-period="1d">1d</button><button type="button" data-period="1w">1s</button><button type="button" data-period="1m">1m</button><button type="button" data-period="3m">3m</button><button type="button" data-period="6m">6m</button><button type="button" data-period="ytd">Año</button><button type="button" data-period="1y">1a</button><button type="button" data-period="3y">3a</button><button type="button" data-period="5y">5a</button><button type="button" data-period="10y">10a</button><button type="button" data-period="all">Todo</button></div></div><div class="chart-wrap"><div id="cch"></div><aside id="optWeightsOverlay" class="opt-weights-overlay" role="status" aria-live="polite" hidden></aside></div></div></div>

</section>
<section id="p6" class="view" role="tabpanel" aria-labelledby="nav6" tabindex="-1" style="display:none">
<div class="section-head"><h1>Ganancias del S&amp;P 500</h1><div class="sub" id="spxSubtitle"></div></div>
<div id="spxError" class="spx-error" role="status" hidden></div>
<div class="spx-intro"><span id="spxSummary"></span><span id="spxCoverage"></span></div>
<div id="spxRevision" class="spx-revision"></div>
<div class="spx-controls">
 <div class="spx-period" role="group" aria-label="Período de análisis">
  <button type="button" data-spx-period="1" aria-pressed="false">1a</button><button type="button" data-spx-period="3" aria-pressed="false">3a</button><button type="button" data-spx-period="5" aria-pressed="false">5a</button><button type="button" data-spx-period="10" aria-pressed="false">10a</button><button type="button" data-spx-period="all" class="on" aria-pressed="true">Todo</button>
 </div>
 <div class="spx-scale" role="group" aria-label="Alternar escala logarítmica"><button type="button" id="spxLogToggle" class="on" aria-pressed="true">Escala log: Sí</button></div>
 <span id="spxUpdated"></span>
</div>
<div class="spx-grid">
 <article class="spx-card spx-evolution">
  <div class="spx-card-head"><h2>Crecimiento acumulado: precio y ganancias esperadas</h2><span>Índice base 100 · dos ejes</span></div>
  <p id="spxGrowthStats" class="spx-statline"></p>
  <div id="spxGrowth" class="spx-chart spx-fill" role="img" aria-label="Crecimiento relativo acumulado del precio del S&amp;P 500 y de la ganancia esperada por acción a doce meses"></div>
 </article>
 <article class="spx-card spx-weekly">
  <div class="spx-card-head"><h2>¿El crecimiento de ganancias acompaña al precio?</h2><span>Tramos anuales no superpuestos</span></div>
  <p id="spxAnnualStats" class="spx-statline"></p>
  <div id="spxAnnualRelation" class="spx-chart spx-fill" role="img" aria-label="Relación entre crecimiento anual del precio y de la ganancia esperada por acción, con períodos no superpuestos"></div>
 </article>
 <article class="spx-card spx-pe-card">
  <div class="spx-card-head"><h2>Múltiplo precio/ganancias y valuación</h2><span>Bandas móviles · 5 años</span></div>
  <p id="spxPeStats" class="spx-statline"></p>
  <div id="spxPe" class="spx-chart spx-fill" role="img" aria-label="Evolución histórica del múltiplo precio sobre ganancias esperadas y proyección a doce meses"></div>
 </article>
 <article class="spx-card spx-distribution">
  <div class="spx-card-head"><h2>Distribución del múltiplo precio/ganancias</h2><span id="spxPeDistRange">Historia completa</span></div>
  <p id="spxPeDistStats" class="spx-statline"></p>
  <div id="spxPeDist" class="spx-chart spx-fill" role="img" aria-label="Distribución histórica completa del múltiplo precio sobre ganancias esperadas"></div>
 </article>
</div>
</section>

<section id="p4" class="view" role="tabpanel" aria-labelledby="nav4" tabindex="-1" style="display:none">
<h1 id="privadosTitle">__TITULO_PRIVADOS__</h1>
<div class="sub">Directorio del sitio oficial; conteo por nombre enlazado único, no por entidad legal. <a href="https://www.berkshirehathaway.com/" target="_blank" rel="noopener">Sitio oficial de Berkshire Hathaway</a>.</div>
<ol class="sb">__SUBS__</ol>
</section>
<section id="p5" class="view" role="tabpanel" aria-labelledby="nav5" tabindex="-1" style="display:none">
<div class="section-head"><h1 id="brkFinTitle">Resultados de Berkshire Hathaway<span id="brkFinMargin" class="brk-title-margin"></span></h1><div class="sub brk-fin-meta"><span id="brkFinSub"></span><span class="flow-note" id="brkFinNote"></span></div></div>
<div id="brkFlow"></div>

</section>
<section id="p3" class="view" role="tabpanel" aria-labelledby="nav3" tabindex="-1" style="display:none">
<div class="section-head method-head">
 <h1>Metodología</h1>
 <div class="sub">Fuentes, supuestos y límites del modelo · Herramienta analítica, no asesoramiento financiero.</div>
</div>
<div class="method-grid">
 <div class="mt method-exposure">
  <h4>01 · Exposición consolidada</h4>
  <p>SPY, QQQ y BRK se descomponen por tenencia. La exposición final consolida cada empresa una sola vez.</p>
  <table class="kp" id="kp"></table>
  <p class="method-note">Residual BRK = capitalización − acciones públicas − efectivo bruto. Es una exposición implícita, no una valuación de sus negocios privados.</p>
 </div>
 <div class="mt method-sources">
  <h4>02 · Fuentes y fechas</h4>
  <table class="kp">__FECHAS__</table>
  <p class="method-note">Cada fuente conserva su fecha efectiva. Las diferencias temporales se muestran; no se fuerzan fechas comunes.</p>
 </div>
 <div class="mt method-comparativa">
  <h4>03 · Rendimiento y optimización</h4>
  __COMPARATIVA__
 </div>
 <div class="mt method-quality">
  <h4>04 · S&amp;P 500 y controles</h4>
  __CRITERIOS__
  __SALVEDADES__
 </div>
</div>
</section>
</main>

</div>

<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
(function(){
const D=__DATA__,M=__META__,PX=__PX__,BF=__BRK_FIN__,SPX=__SPX__,CITAS_BUFFETT=__BUFFETT_QUOTES__,$=id=>document.getElementById(id);
const CITA_BUFFETT_ACTUAL=(function(){
  const clave='ir_buffett_citas_v1',total=Array.isArray(CITAS_BUFFETT)?CITAS_BUFFETT.length:0;
  if(!total)return null;
  let vistos=[];
  try{const guardado=JSON.parse(localStorage.getItem(clave)||'[]');if(Array.isArray(guardado))vistos=guardado.filter(i=>Number.isInteger(i)&&i>=0&&i<total);}catch(e){}
  let disponibles=Array.from({length:total},(_,i)=>i).filter(i=>!vistos.includes(i));
  if(!disponibles.length){vistos=[];disponibles=Array.from({length:total},(_,i)=>i);}
  const indice=disponibles[Math.floor(Math.random()*disponibles.length)];
  vistos.push(indice);
  try{localStorage.setItem(clave,JSON.stringify(vistos));}catch(e){}
  const cita=CITAS_BUFFETT[indice];
  const texto=$('finSplashQuote'),fuente=$('finSplashSource');
  if(texto)texto.textContent=cita.kind==='traducción'?'“'+cita.text+'”':cita.text;
  if(fuente){
    const autor=document.createElement('span');
    autor.textContent='Warren Buffett';
    const a=document.createElement('a');a.href=cita.url;a.target='_blank';a.rel='noopener noreferrer';
    const titulo=String(cita.source||'Fuente primaria');
    a.textContent=titulo.includes(String(cita.year))?titulo:titulo+' '+cita.year;
    a.title='Abrir la fuente primaria original';
    fuente.replaceChildren(autor,document.createTextNode(' · '),a);
  }
  const bienvenida=$('finSplash');
  if(bienvenida)bienvenida.classList.remove('is-loading');
  const app=$('w');
  if(app)app.classList.remove('app-preparing');
  return cita;
})();
if($('spxNotes'))$('spxNotes').innerHTML=(SPX&&SPX.notes)||'';
const errorVisible=e=>{const target=$('st')||$('cs');if(target)target.textContent='Error al inicializar la vista: '+((e&&e.message)||String(e||'desconocido'))+'. Revisá la consola del navegador.';};
window.addEventListener('error',e=>errorVisible(e.error||e.message));
window.addEventListener('unhandledrejection',e=>errorVisible(e.reason));
if(typeof Plotly==='undefined'){$('g2').innerHTML='<p class="w">No se pudo cargar Plotly (requiere acceso a cdn.plot.ly).</p>';return;}
const LS={get:k=>{try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}},set:(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v));return true}catch(e){return false}}};
const TOP_N_KEY='cg_ponderacion_posiciones_v1';let posiciones=Math.max(1,Math.round(Number(LS.get(TOP_N_KEY))||10));
const estilos=getComputedStyle($('w')),token=k=>estilos.getPropertyValue(k).trim();
const CS={S:token('--spy'),Q:token('--qqq'),B:token('--brk')},BG=token('--sf'),
  PAL=[token('--spy'),token('--qqq'),token('--optimal'),token('--brk'),token('--gray-light'),token('--gray-mid'),token('--portfolio'),token('--accent-deep'),token('--accent-soft'),token('--neutral-mid'),token('--neutral-soft'),token('--cash')],
  COL={'Efectivo':token('--cash'),'Privados BRK':token('--gray-light'),'Otros':token('--gray-mid'),'Sin clasificar':token('--neutral-mid')};
let w=(()=>{const s=LS.get('cg_pesos_v1');return s&&[s.S,s.Q,s.B].every(x=>Number.isInteger(x)&&x>=0)&&s.S+s.Q+s.B===100?{S:s.S,Q:s.Q,B:s.B}:{S:M.w[0],Q:M.w[1],B:M.w[2]};})(),cn=0;
const SECTORES_GICS=['Energía','Materiales','Industrial','Discrecional','Básico','Salud','Finanzas','Tecnología','Comunicación','Utilidades','Inmobiliario'];
const COLORES_SECTOR=['#A100FF','#7500C0','#460073','#B455AA','#A055F5','#BE82FF','#DCAFFF','#E6DCFF','#FF50A0','#0041F0','#00FFFF']; // Accenture: 3 violetas core, 5 violetas de acento y 3 secundarios para diferenciar 11 sectores.
SECTORES_GICS.forEach((s,i)=>{COL[s]=COLORES_SECTOR[i];});
const col=l=>COL[l]||(COL[l]=PAL[cn++%PAL.length]);
const fmtCache=new Map(),fmtN=(v,d=0)=>{
  const n=Number(v);if(!Number.isFinite(n))return '—';
  let f=fmtCache.get(d);
  if(!f){f=new Intl.NumberFormat('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});fmtCache.set(d,f);}
  return f.format(Math.abs(n)<5e-10?0:n);
};
const p1=v=>fmtN(Math.abs(v)<5e-10?0:v,1)+'%',p2=v=>v>1e-10?fmtN(v,2)+'%':'—';
function conectarHover(id,tipo){const el=$(id);if(!el||el.__finHover)return;el.__finHover=true;el.on('plotly_hover',ev=>{const p=ev&&ev.points&&ev.points[0];if(!p)return;if(tipo==='pie'){const n=el.data&&el.data[0]&&el.data[0].labels?el.data[0].labels.length:0;const pull=Array(n).fill(0);pull[p.pointNumber]=.025;Plotly.restyle(el,{pull:[pull]},[0]);}else{const n=el.data?el.data.length:0;Plotly.restyle(el,{opacity:Array.from({length:n},(_,i)=>i===p.curveNumber?1:.28)});}});el.on('plotly_unhover',()=>{if(tipo==='pie'){const n=el.data&&el.data[0]&&el.data[0].labels?el.data[0].labels.length:0;Plotly.restyle(el,{pull:[Array(n).fill(0)]},[0]);}else Plotly.restyle(el,{opacity:1});});}
function ajustarAlturas(){
  const columnas=window.innerWidth<=460?1:window.innerWidth<=1180?2:3;
  const filas=Math.ceil(3/columnas);
  const factor=filas===1?.72:filas===2?.60:.50;
  const minimo=window.innerWidth<=680?220:filas===1?230:200;
  const h=Math.max(minimo,Math.min(620,Math.round((window.innerHeight-170)*factor/filas)));
  ['g1','g2','g3'].forEach(i=>$(i).style.height=h+'px');
}
ajustarAlturas();
function calc(){
  const pb=w.B+w.S*D.bs/100,R=[];
  for(let i=0;i<D.t.length;i++){const S=w.S*D.s[i]/100,Q=w.Q*D.q[i]/100,B=pb*D.b[i]/100,T=S+Q+B;if(T>1e-10)R.push({t:D.t[i],l:D.t[i],n:D.n[i],sector:D.sector?.[i]||'Sin clasificar',S:S,Q:Q,B:B,T:T});}
  const E={t:'Efectivo',l:'Efectivo',n:'Efectivo y equivalentes',sector:'Efectivo',S:w.S*D.cs/100,Q:w.Q*D.cq/100,B:pb*D.cb/100},P={t:'Privados BRK',l:'Privados BRK',n:'Residual de mercado implícito de Berkshire: capitalización − acciones − efectivo (no es una valuación de negocios)',sector:'Privados BRK',S:0,Q:0,B:pb*D.bp/100};
  const acc=R.slice().sort((a,b)=>b.T-a.T),sp=[E,P];sp.forEach(x=>x.T=x.S+x.Q+x.B);
  const all=R.concat(sp.filter(x=>x.T>1e-10));all.sort((a,b)=>b.T-a.T||a.l.localeCompare(b.l));
  all.forEach(r=>r.k=(r.S>1e-10)+(r.Q>1e-10)+(r.B>1e-10));
  const on=sp.filter(x=>x.T>1e-10),sel=acc.slice(0,10-on.length).concat(on).sort((a,b)=>b.T-a.T);
  const tot=all.reduce((s,r)=>s+r.T,0),rest=tot-sel.reduce((s,r)=>s+r.T,0);
  return {pb,all,sel,tot,rest,nres:all.length-sel.length};
}
const cfg={displayModeBar:false,responsive:true,scrollZoom:false,doubleClick:false,showAxisDragHandles:false,locale:'en'},L0={separators:'.,',margin:{l:8,r:8,t:8,b:8},paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',showlegend:false,dragmode:false,font:{family:'Inter, sans-serif',size:14,color:'#F1ECF6'},hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFFFFF',size:13}}};
function donutDomain(id){
  // Igualar el diámetro en píxeles aunque las tres columnas tengan anchos distintos.
  const base=$( 'g1' ),actual=$(id);
  const margen=48,baseW=Math.max(1,(base?.clientWidth||320)-margen),baseH=Math.max(1,(base?.clientHeight||240)-margen);
  const target=Math.min(baseW*.8,baseH*.8);
  const w=Math.max(1,(actual?.clientWidth||320)-margen),h=Math.max(1,(actual?.clientHeight||240)-margen);
  const dx=Math.min(.8,target/w),dy=Math.min(.8,target/h);
  return {x:[(1-dx)/2,(1+dx)/2],y:[(1-dy)/2,(1+dy)/2]};
}
function donutLabelSize(id){
  const el=$(id),ancho=el?el.clientWidth:320;
  return Math.max(10,Math.min(11.5,ancho/32));
}
const pie=(lb,vl,cl,t,rot,dom,info,labelSize=11)=>({type:'pie',hole:.58,rotation:rot||0,pull:0,domain:dom||{x:[.08,.92],y:[.08,.92]},labels:lb,values:vl,customdata:info||lb,marker:{colors:cl,line:{color:BG,width:2}},sort:false,direction:'clockwise',automargin:false,
  textfont:{size:labelSize},texttemplate:'%{label}<br>%{value:.'+t+'f}%',textposition:'outside',hovertemplate:'<b>%{customdata}</b><extra></extra>'});
function render(){
  const c=calc(),ov=c.all.filter(r=>r.k>1).length,n=[w.S,w.Q,w.B].filter(x=>x>0).length;
  $('tt').textContent='Cartera';
  $('st').innerHTML='<span class="header-alloc"><span class="S">SPY '+w.S+'%</span><span class="header-plus">+</span><span class="Q">QQQ '+w.Q+'%</span><span class="header-plus">+</span><span class="B">BRK '+w.B+'%</span></span><span class="header-sep"> · </span><span class="header-meta">'+c.all.length+' activos · '+ov+' con solapamiento · consulta: '+M.consulta+'</span>';
  $('s1').textContent=n+(n>1?' asignaciones':' asignación');
  const pct0=v=>fmtN(c.tot>0?100*v/c.tot:0,0)+'%';
  const cantidad=Math.min(c.all.length,Math.max(1,Math.round(posiciones)||10)),visibles=c.all.slice(0,cantidad),resto=c.all.slice(cantidad);
  posiciones=cantidad;
  $('s2').textContent=cantidad+(cantidad===1?' primer activo':' primeros activos')+' ('+pct0(visibles.reduce((a,r)=>a+r.T,0))+') · '+resto.length+' en resto ('+pct0(resto.reduce((a,r)=>a+r.T,0))+')';
  $('topN').max=String(Math.max(1,c.all.length));$('topN').value=String(cantidad);
  const sectoresPresentes=new Set(c.all.filter(r=>!['Efectivo','Privados BRK'].includes(r.l)).map(r=>r.sector).filter(s=>SECTORES_GICS.includes(s)));
  const clasesSector=[sectoresPresentes.size+' sectores GICS'];
  if(c.all.some(r=>r.l==='Efectivo'))clasesSector.push('Efectivo');
  if(c.all.some(r=>r.l==='Privados BRK'))clasesSector.push('Privados BRK');
  if(c.all.some(r=>r.sector==='Sin clasificar'))clasesSector.push('Sin clasificar');
  if(c.all.some(r=>r.sector==='No aplica'))clasesSector.push('Otros');
  $('s3').textContent=clasesSector.join(' · ');
  const ks=['S','Q','B'].filter(k=>w[k]>0);
  const asignacionInfo={S:'SPDR S&P 500 ETF Trust<br>Administrado por State Street Global Advisors<br>Exposición al índice S&P 500',Q:'Invesco QQQ Trust<br>Administrado por Invesco<br>Exposición al índice Nasdaq-100',B:'Berkshire Hathaway Inc.<br>Holding con negocios operativos y cartera de inversiones'};
   Plotly.react('g1',[pie(ks.map(k=>({S:'SPY',Q:'QQQ',B:'BRK'}[k])),ks.map(k=>w[k]),ks.map(k=>CS[k]),0,0,donutDomain('g1'),ks.map(k=>asignacionInfo[k]),donutLabelSize('g1'))],Object.assign({},L0,{margin:{l:24,r:24,t:24,b:24},transition:{duration:0},hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFFFFF',size:13},align:'left',namelength:0}}),cfg);conectarHover('g1','pie');
  const etiquetas=visibles.map(r=>r.l==='Privados BRK'?'Privados BRK':r.l==='Efectivo'?'Efectivo':r.t);
  const detalleActivo=visibles.map(r=>[r.n,r.T]),acumulado=[];let acumuladoActual=0;
  visibles.forEach(r=>{acumuladoActual+=r.T;acumulado.push(acumuladoActual);});
  const tr=[];
  for(const k of ['S','Q','B'])tr.push({type:'bar',orientation:'v',name:{S:'SPY',Q:'QQQ',B:'BRK'}[k],x:etiquetas,y:visibles.map(r=>r[k]),marker:{color:CS[k]},customdata:detalleActivo,
    hovertemplate:'<b>%{customdata[0]}</b><br>Aporte vía '+{S:'SPY · State Street Global Advisors',Q:'QQQ · Invesco',B:'BRK · Berkshire Hathaway'}[k]+': %{y:.1f}%<br>Total: %{customdata[1]:.1f}%<extra></extra>'});
  tr.push({type:'scatter',mode:'lines+markers',name:'Acumulado',x:etiquetas,y:acumulado,yaxis:'y2',line:{color:'rgba(197,138,255,.72)',width:1.6},marker:{color:'rgba(197,138,255,.8)',size:3},hovertemplate:'<b>%{x}</b><br>Acumulado: %{y:.1f}%<extra></extra>'});
  tr.push({type:'scatter',mode:'text',x:etiquetas,y:visibles.map(r=>r.T),text:visibles.map(r=>p1(r.T)),textposition:'top center',textfont:{color:'#F1ECF6',size:10},showlegend:false,hoverinfo:'skip',cliponaxis:false});
  const maxTotal=Math.max(1,...visibles.map(r=>r.T));
  Plotly.react('g2',tr,Object.assign({},L0,{transition:{duration:140},barmode:'stack',margin:{l:30,r:36,t:14,b:74},
    xaxis:{type:'category',tickangle:-45,tickfont:{size:Math.max(7,Math.min(10,Math.round(1000/cantidad))),color:'#BFB4CC'},automargin:true,fixedrange:true},
    yaxis:{ticksuffix:'%',gridcolor:'rgba(205,196,220,.28)',griddash:'dot',linecolor:'rgba(229,229,229,.35)',zeroline:false,range:[0,maxTotal*1.28],fixedrange:true},
    yaxis2:{overlaying:'y',side:'right',range:[0,100],tickvals:[0,25,50,75,100],ticksuffix:'%',showgrid:false,zeroline:false,showline:false,tickfont:{size:9,color:'rgba(197,138,255,.62)'},title:{text:'Acum.',font:{size:9,color:'rgba(197,138,255,.62)'}}}}),cfg);conectarHover('g2','bar');
  const detalleOrigen=r=>[['SPY',r.S],['QQQ',r.Q],['BRK',r.B]].filter(x=>x[1]>1e-8).map(x=>x[0]+' '+p1(x[1])).join(' · ')||'Sin aporte material';
  const porSector=new Map();
  c.all.forEach(r=>{
    const sector=r.l==='Efectivo'?'Efectivo':r.l==='Privados BRK'?'Privados BRK':r.sector==='No aplica'?'Otros':r.sector||'Sin clasificar';
    if(!porSector.has(sector))porSector.set(sector,{sector,T:0,S:0,Q:0,B:0});
    const g=porSector.get(sector);g.T+=r.T;g.S+=r.S;g.Q+=r.Q;g.B+=r.B;
  });
  const gruposSector=[...porSector.values()].sort((a,b)=>b.T-a.T);
  const lb=gruposSector.map(g=>g.sector),vl=gruposSector.map(g=>g.T);
  const infoSector=gruposSector.map(g=>'Aportes por origen: '+detalleOrigen(g));
  Plotly.react('g3',[pie(lb,vl,lb.map(col),0,75,donutDomain('g3'),infoSector,donutLabelSize('g3'))],Object.assign({},L0,{margin:{l:24,r:24,t:24,b:24},transition:{duration:0}}),cfg);conectarHover('g3','pie');
  const sum=k=>c.all.reduce((s,r)=>s+r[k],0),eff=c.all.find(r=>r.l==='Efectivo'),prv=c.all.find(r=>r.l==='Privados BRK');
  $('kp').innerHTML='<tr><td>Asignación SPY / QQQ / BRK</td><td>'+w.S+'% / '+w.Q+'% / '+w.B+'%</td></tr><tr><td>BRK recibido vía SPY</td><td>'+p1(w.S*D.bs/100)+'</td></tr><tr><td>BRK descompuesto (directo + vía SPY)</td><td>'+p1(c.pb)+'</td></tr>'+
   '<tr><td>Aporte final de SPY / QQQ / BRK</td><td>'+p1(sum('S'))+' / '+p1(sum('Q'))+' / '+p1(sum('B'))+'</td></tr>'+
   '<tr><td>Efectivo / residual BRK</td><td>'+p1(eff?eff.T:0)+' / '+p1(prv?prv.T:0)+'</td></tr><tr><td><b>Total</b></td><td><b>'+p1(c.tot)+'</b></td></tr>';
  $('tableTitle').textContent='Detalle';
  $('tf').innerHTML='<tr><th>#</th><th>Símbolo</th><th>Empresa</th><th>Sector GICS</th><th>SPY</th><th>QQQ</th><th>BRK</th><th>Final</th><th>Fuentes</th></tr>'+
   c.all.map((r,i)=>'<tr><td>'+(i+1)+'</td><td>'+r.t+'</td><td>'+r.n+'</td><td>'+(r.l==='Efectivo'?'Efectivo':r.l==='Privados BRK'?'Privados BRK':r.sector==='No aplica'?'No aplica':r.sector||'Sin clasificar')+'</td><td>'+p2(r.S)+'</td><td>'+p2(r.Q)+'</td><td>'+p2(r.B)+'</td><td><b>'+p2(r.T)+'</b></td><td>'+
   [r.S>1e-10?'SPY':'',r.Q>1e-10?'QQQ':'',r.B>1e-10?'BRK':''].filter(Boolean).join(' + ')+'</td></tr>').join('');
  delete cache.CG; if(tab==2&&cmpOK)drawC();
}
let q=0;const go=()=>{cancelAnimationFrame(q);q=requestAnimationFrame(render);};
function sync(){for(const k of ['S','Q','B']){$('r'+k).value=w[k];$('n'+k).value=w[k];}}
const PRESET_IDS=['applyOpt','restore','spy100','qqq100','brk100','es'];
const PRESET_KEY='cg_preset_activo_v1';
const presetGuardado=LS.get(PRESET_KEY);
let presetActivo=PRESET_IDS.includes(presetGuardado)?presetGuardado:'restore';
function marcarPreset(id,guardar=true){
  if(!PRESET_IDS.includes(id))return;
  presetActivo=id;
  PRESET_IDS.forEach(pid=>{
    const boton=$(pid),activo=pid===id;
    boton.classList.toggle('preset-selected',activo);
    boton.setAttribute('aria-pressed',activo?'true':'false');
  });
  if(guardar)LS.set(PRESET_KEY,id);
}
function set(k,v){  // enteros que siempre suman 100: SPY reparte entre QQQ y BRK; QQQ solo mueve a BRK; BRK reparte entre SPY y QQQ
  v=Math.max(0,Math.min(100,Math.round(+v||0)));
  if(k==='Q'){v=Math.min(v,100-w.S);w.Q=v;w.B=100-w.S-v;}
  else{const o=k==='S'?['Q','B']:['S','Q'],r=100-v,so=w[o[0]]+w[o[1]],a=so<1?Math.round(r/2):Math.round(r*w[o[0]]/so);w[o[0]]=a;w[o[1]]=r-a;w[k]=v;}
  sync();go();
}
for(const k of ['S','Q','B']){$('r'+k).oninput=e=>set(k,e.target.value);$('n'+k).onchange=e=>set(k,e.target.value);}
$('topN').onchange=e=>{const max=calc().all.length;posiciones=Math.min(Math.max(1,max),Math.max(1,Math.round(Number(e.target.value)||10)));LS.set(TOP_N_KEY,posiciones);go();};
const aviso=(b,ok)=>{const t=b.dataset.t||(b.dataset.t=b.textContent);b.textContent=ok?'Guardado ✓':'No se pudo guardar';setTimeout(()=>b.textContent=t,1600);};
$('es').onclick=function(){marcarPreset('es');aviso(this,LS.set('cg_pesos_v1',w));};
$('restore').onclick=()=>{const saved=LS.get('cg_pesos_v1');w=saved&&[saved.S,saved.Q,saved.B].every(x=>Number.isInteger(x)&&x>=0)&&saved.S+saved.Q+saved.B===100?{S:saved.S,Q:saved.Q,B:saved.B}:{S:M.w[0],Q:M.w[1],B:M.w[2]};marcarPreset('restore');sync();go();};
$('spy100').onclick=()=>{w={S:100,Q:0,B:0};marcarPreset('spy100');sync();go();};
$('qqq100').onclick=()=>{w={S:0,Q:100,B:0};marcarPreset('qqq100');sync();go();};
$('brk100').onclick=()=>{w={S:0,Q:0,B:100};marcarPreset('brk100');sync();go();};
$('applyOpt').onclick=()=>{
  if(Number(C.trainPct)===0||!PX||!PX.f)return;
  if(!cmpOK)initC();
  if(!cmpOK||!N)return;
  if(C.x){sincronizarAplicarOptimo();return;}
  C.period='all';ca=0;cb=N-1;C.from=PX.f[0];C.to=PX.f[cb];
  delete cache.CG;delete cache.OPT;delete cache.markowitz;
  drawC();
  const resultado=resultadoOptimizacion();
  if(!resultado||resultado.short||!resultado.best)return;
  const pesos=repartirPorcentaje(resultado.best.weights);
  w={S:pesos[resultado.keys.indexOf('SPY')],Q:pesos[resultado.keys.indexOf('QQQ')],B:pesos[resultado.keys.indexOf('BRK-A')]};
  marcarPreset('applyOpt');
  sync();
  delete cache.CG;delete cache.OPT;delete cache.markowitz;
  drawC();go();
};
// ---------------- comparativa cuantitativa ----------------
const OTHER_ETFS=__OTROS_ETF__,TODOS_ETF='__TODOS__';
const CP={OPT:token('--optimal'),CG:token('--portfolio'),EQ:'#E5B85C',SPY:CS.S,QQQ:CS.Q,'BRK-A':CS.B},LB={OPT:'Óptimo',CG:'Cartera',EQ:'Equiponderada',SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'},OB=['CG','SPY','QQQ','BRK-A'];
const DIRECCION_DELTA={tot:1,ann:1,dsd:-1,mdd:1,dist:-1,rr:1,cor:-1,beta:-1};
const DIRECCION_VALOR={tot:1,ann:1,dsd:-1,mdd:1,dist:-1,rr:1};
const TONO_RANK={mejor:'rgba(112,220,139,.24)',medio:'rgba(229,185,64,.2)',peor:'rgba(255,117,117,.24)'};
let chartRenderQueue=Promise.resolve(),chartRenderVersion=0;
let optRenderQueue=Promise.resolve(),optRenderVersion=0;
let tab=1,cmpOK=false,C={chk:{CG:1,OPT:1,SPY:1,QQQ:1,'BRK-A':1},x:M.otro||'',dA:'CG',dB:'OPT',trainPct:70,period:'all',fee:.1815,from:'',to:''},lgx=false,ca=0,cb=0,busy=false,bound=false,N=0,TS=[],MO=[],YM=[],WK=[],REBALANCE_PLAN={kind:'months',months:1,label:'Mensual'};const cache={};let omitirOptimizacion=false;
window.addEventListener('resize',()=>{ajustarAlturas();if(tab===1)['g1','g2','g3'].forEach(i=>{try{Plotly.Plots.resize(i)}catch(e){}});else if(tab===2&&cmpOK)drawC();});
const colK=k=>CP[k]||'#B79CED',nmK=k=>LB[k]||k;
const colorDelta=(k,delta,d,a,b)=>{
  const visible=k==='cor'?Math.abs(b)-Math.abs(a):k==='beta'?Math.abs(b-1)-Math.abs(a-1):Number(delta.toFixed(d))*DIRECCION_DELTA[k];
  return visible>1e-10?token('--positive'):visible< -1e-10?token('--negative'):token('--neutral');
};
function puntajeFila(k,v){
  if(k==='cor')return-Math.abs(v);                 // menor correlación absoluta = más diversificación
  if(k==='beta')return-Math.abs(v-1);              // beta más próxima a 1
  return DIRECCION_VALOR[k]===undefined?NaN:v*DIRECCION_VALOR[k];
}
function coloresFila(k,valores,d){
  const puntos=valores.map(v=>v===null||v===undefined||!Number.isFinite(Number(v))?NaN:puntajeFila(k,Number(Number(v).toFixed(d))));
  const validos=puntos.filter(Number.isFinite),mejor=Math.max(...validos),peor=Math.min(...validos);
  if(validos.length<2||mejor===peor)return puntos.map(()=>'');
  return puntos.map(v=>!Number.isFinite(v)?'':v===mejor?TONO_RANK.mejor:v===peor?TONO_RANK.peor:TONO_RANK.medio);
}
function fin(o){return o;}
function ser(k){
  if(cache[k])return cache[k];const o=PX.a[k];if(!o)return null;
  const valores=o.v,p=new Float64Array(N).fill(NaN);
  for(let i=0;i<valores.length;i++)p[o.s+i]=valores[i];
  return cache[k]=fin({s:o.s,p:p,netDividend:true});
}
function cart(){  // rebalanceo anual fijo, descontando compras y ventas
  const A=['SPY','QQQ','BRK-A'].map(ser);if(A.some(x=>!x))return null;
  const inicio=Math.max(0,Math.min(N-1,Number.isInteger(ca)?ca:0));
  const s0=Math.max(inicio,...A.map(x=>x.s)),hasta=Number.isInteger(cb)&&cb>s0?Math.min(cb,N-1):N-1;
  if(hasta<=s0)return null;
  const p=new Float64Array(N).fill(NaN),W=[w.S,w.Q,w.B].map(x=>x/100);
  const ventana=Number(C.trainPct)>0?ventanaOptimizacion(inicio,hasta,A):null;
  const desde=ventana&&!ventana.short?ventana.trainLast:s0;
  const fee=Math.max(0,Math.min(5,Number(C.fee)||0))/100,v=W.slice();
  const plan={kind:'months',months:12,label:'Anual'};REBALANCE_PLAN=plan;p[desde]=100;
  for(let i=desde+1;i<=hasta;i++){
    let total=0;for(let k=0;k<3;k++){v[k]*=A[k].p[i]/A[k].p[i-1];total+=v[k];}
    if(!(total>0&&Number.isFinite(total)))return null;
    if(YM.length>i&&Math.floor(YM[i]/12)!==Math.floor(YM[i-1]/12)){
      const turnover=v.reduce((sum,value,k)=>sum+Math.abs(value/total-W[k]),0);
      total*=Math.max(0,1-fee*turnover);
      for(let k=0;k<3;k++)v[k]=total*W[k];
    }
    p[i]=100*total;
  }
  return fin({s:desde,p:p,rebalance:plan,netDividends:A.every(x=>x.netDividend)});
}
function resultadoOptimizacion(){
  if(Number(C.trainPct)===0){delete cache.markowitz;delete cache.OPT;return null;}
  const clave=[ca,cb,C.x,C.fee,C.trainPct].join('|');
  if(cache.claveOpt!==clave){
    delete cache.markowitz;delete cache.OPT;cache.claveOpt=clave;
  }
  if(!Object.prototype.hasOwnProperty.call(cache,'markowitz'))cache.markowitz=calcularOptimo(ca,cb);
  return cache.markowitz;
}
function ventanaOptimizacion(a,b,series){
  if(!series.length||series.some(x=>!x))return null;
  const first=Math.max(a,...series.map(x=>x.s)),last=Math.min(b,N-1);
  if(last<=first)return null;
  const trainPct=Number(C.trainPct);
  if(trainPct===0)return null;
  const trainLast=first+Math.floor((last-first)*trainPct/100);
  const trainDays=(TS[trainLast]-TS[first])/864e5,testDays=(TS[last]-TS[trainLast])/864e5;
  return {first:first,trainLast:trainLast,last:last,trainPct:trainPct,trainDays:trainDays,testDays:testDays,
    short:trainDays<2*365.25||testDays<.5*365.25};
}
function calcularOptimo(a,b){
  const universo=universoOptimizacion(a,b),keys=universo.keys;
  if(!keys.length||(!universo.broad&&universo.excluded.length))
    return {short:true,universe:universo};
  const window=ventanaOptimizacion(a,b,keys.map(ser));
  if(!window||window.short)return Object.assign({short:true,universe:universo},window||{});
  const result=markowitz(window.first,window.trainLast,keys);
  if(!result||result.short)return Object.assign(result||{short:true},{universe:universo});
  return Object.assign(result,{
    short:false,universe:universo,
    shortSample:window.trainDays<3*365.25||window.testDays<365.25,
    trainFirst:window.first,trainLast:window.trainLast,trainPct:window.trainPct,
    validationFirst:window.trainLast,validationLast:window.last,
    trainDays:window.trainDays,testDays:window.testDays
  });
}
function serieCombinada(weights,keys,first,last,plan){
  const series=keys.map(ser);if(series.some(x=>!x))return null;
  const s=Math.max(first,...series.map(x=>x.s));if(last<=s)return null;
  const target=weights.slice(),current=weights.slice(),p=new Float64Array(N).fill(NaN);
  let nav=1;p[s]=100;
  const fee=Math.max(0,Math.min(5,Number(C.fee)||0))/100,regla=plan||REBALANCE_PLAN;
  for(let i=s+1;i<=last;i++){
    let growth=0;const drift=[];
    for(let k=0;k<keys.length;k++){
      const previo=series[k].p[i-1],actual=series[k].p[i];
      if(!(previo>0&&actual>0))return null;
      const value=current[k]*(actual/previo);drift[k]=value;growth+=value;
    }
    if(!(growth>0&&Number.isFinite(growth)))return null;
    for(let k=0;k<drift.length;k++)drift[k]/=growth;
    let rebalancear=false;
    if(regla.kind==='daily')rebalancear=true;
    else if(regla.kind==='weekly')rebalancear=WK.length>i&&WK[i]!==WK[i-1];
    else if(regla.kind==='months'){
      const n=Math.max(1,Number(regla.months)||1);
      rebalancear=YM.length>i?Math.floor(YM[i]/n)!==Math.floor(YM[i-1]/n):(n===1&&MO[i]!==MO[i-1]);
    }else if(regla.kind==='drift'){
      const desvio=drift.reduce((sum,value,k)=>sum+Math.abs(value-target[k]),0)/2;
      rebalancear=desvio+1e-12>=Math.max(.5,Number(regla.drift)||5)/100;
    }
    if(rebalancear){
      const turnover=drift.reduce((sum,value,k)=>sum+Math.abs(value-target[k]),0);
      growth*=Math.max(0,1-fee*turnover);
      for(let k=0;k<current.length;k++)current[k]=target[k];
    }else for(let k=0;k<current.length;k++)current[k]=drift[k];
    nav*=growth;p[i]=100*nav;
  }
  return {s:s,p:p,rebalance:regla,netDividends:series.every(x=>x.netDividend)};
}
function obtenerSerieOpt(){
  const resultado=resultadoOptimizacion();
  if(Object.prototype.hasOwnProperty.call(cache,'OPT'))return cache.OPT;
  if(!resultado||resultado.short)return cache.OPT=null;
  return cache.OPT=serieCombinada(resultado.best.weights,resultado.keys,
    resultado.validationFirst,resultado.validationLast,resultado.best.plan);
}
function obtenerSerieEquiponderada(){
  const clave=[ca,cb,C.x,C.fee,C.trainPct].join('|');
  if(cache.claveEQ===clave&&Object.prototype.hasOwnProperty.call(cache,'EQ'))return cache.EQ;
  cache.claveEQ=clave;
  const keys=clavesOptimizacion(ca,cb),series=keys.map(ser);
  if(!keys.length||series.some(x=>!x))return cache.EQ=null;
  const ventana=Number(C.trainPct)>0?ventanaOptimizacion(ca,cb,series):null;
  if(Number(C.trainPct)>0&&(!ventana||ventana.short))return cache.EQ=null;
  const desde=ventana?ventana.trainLast:Math.max(ca,...series.map(x=>x.s));
  return cache.EQ=serieCombinada(Array(keys.length).fill(1/keys.length),keys,desde,cb,
    {kind:'months',months:12,label:'Anual'});
}
function get(k){
  if(k==='CG'){
    const clave=[ca,cb,w.S,w.Q,w.B,C.x,C.fee,C.trainPct].join('|');
    if(cache.claveCG!==clave){delete cache.CG;cache.claveCG=clave;}
    if(!Object.prototype.hasOwnProperty.call(cache,'CG'))cache.CG=cart();
    return cache.CG;
  }
  if(k==='OPT')return obtenerSerieOpt();
  if(k==='EQ')return obtenerSerieEquiponderada();
  return ser(k);
}
const mean=x=>x.reduce((s,v)=>s+v,0)/x.length,sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};
const fd=i=>{const z=PX.f[i].split('-');return z[2]+'/'+z[1]+'/'+z[0].slice(-2);};
function formatoTramoComparativa(desde,hasta){
  const dias=(TS[hasta]-TS[desde])/864e5;
  return fd(desde)+' a '+fd(hasta)+' · '+(dias/365.25).toFixed(1)+' años';
}
function fm(v,d,u,sg){if(v===Infinity)return '∞';if(v===-Infinity)return '−∞';if(v===null||v===undefined||!Number.isFinite(v))return '-';const n=Number(v.toFixed(d));return (n<0?'−':(sg&&n>0?'+':''))+fmtN(Math.abs(n),d)+(u||'');}
function selK(){
  const disponibles=Number(C.trainPct)===0?['CG','EQ','SPY','QQQ','BRK-A']:['CG','OPT','EQ','SPY','QQQ','BRK-A'];
  if(C.x&&C.x!=='__TODOS__')disponibles.push(C.x);
  return disponibles.filter(k=>C.chk[k]&&(!(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)||k!=='OPT')&&get(k));
}
function metricasSerie(o,inicio,fin){
  if(!o||o.s>fin)return null;
  const desde=Math.max(inicio,o.s);
  if(desde>fin||!(Number.isFinite(o.p[desde])&&o.p[desde]>0))return null;
  if(fin-desde<1)return null;
  const p=o.p,r=[];
  for(let i=desde+1;i<=fin;i++){
    if(!(Number.isFinite(p[i-1])&&Number.isFinite(p[i])&&p[i-1]>0&&p[i]>0))return null;
    r.push(p[i]/p[i-1]-1);
  }
  const dias=(TS[fin]-TS[desde])/864e5;
  if(!(dias>0))return null;
  const F=r.length/(dias/365.25),tot=p[fin]/p[desde]-1;
  const ann=dias>=30?Math.pow(1+tot,365.25/dias)-1:NaN;
  const vol=r.length>=20?sd(r)*Math.sqrt(F):NaN;
  let negativos2=0,dsd=NaN,rr=NaN;
  if(r.length>=20){
    for(const retorno of r)if(retorno<0)negativos2+=retorno*retorno;
    const anios=dias/365.25;
    dsd=Math.sqrt(negativos2/anios)*100;
    const cagrPct=ann*100;
    rr=Number.isFinite(cagrPct)?(dsd>1e-12?cagrPct/dsd:cagrPct>1e-12?Infinity:cagrPct< -1e-12?-Infinity:NaN):NaN;
  }
  let mdd=NaN,dist=NaN;
  if(r.length>=2){
    mdd=0;let pk=-Infinity;
    for(let i=desde;i<=fin;i++){const v=p[i];if(v>pk)pk=v;const caida=(v/pk-1)*100;if(caida<mdd)mdd=caida;}
    dist=pk>0?Math.max(0,(pk/p[fin]-1)*100):NaN;
  }
  return {tot:tot*100,ann:ann*100,vol:vol*100,dsd:dsd,mdd:mdd,dist:dist,
    rr:rr,start:desde,n:fin-desde,dias:dias};
}
function stats(keys,a,b,ref,anchors){

  const S=keys.map(get),res={};
  const disponibles=S.map((o,i)=>({o,k:keys[i]})).filter(x=>x.o&&x.o.s<=b&&Number.isFinite(x.o.p[b])&&x.o.p[b]>0);
  if(!disponibles.length)return null;
  const a2=Math.max(a,...disponibles.map(x=>x.o.s));
  if(b<a2)return null;
  if(b-a2<1){keys.forEach(k=>{res[k]=null;});return {a2,res,dias:0,n:0,start:a2,end:b};}
  keys.forEach((k,i)=>{res[k]=metricasSerie(S[i],a2,b);});
  const dias=(TS[b]-TS[a2])/864e5;
  return {a2,res,dias,n:b-a2,start:a,end:b};
}
const OPT_BASE=['SPY','QQQ','BRK-A'],OPT_LABELS={SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'};
function universoOptimizacion(a=ca,b=cb){
  const extras=C.x===TODOS_ETF?OTHER_ETFS.slice():C.x&&!OPT_BASE.includes(C.x)?[C.x]:[];
  const solicitados=[...new Set(OPT_BASE.concat(extras))];
  const cargados=solicitados.map(k=>({k,o:ser(k)}))
    .filter(x=>x.o&&x.o.s<=b&&Number.isFinite(x.o.p[b])&&x.o.p[b]>0);
  const first=cargados.length?Math.max(a,...cargados.map(x=>x.o.s)):a;
  const completos=cargados.filter(({o})=>{
    for(let i=first;i<=b;i++)if(!(Number.isFinite(o.p[i])&&o.p[i]>0))return false;
    return first<b;
  });
  const validos=new Set(completos.map(x=>x.k));
  return {
    keys:completos.map(x=>x.k),first:first,total:solicitados.length,
    available:completos.length,excluded:solicitados.filter(k=>!validos.has(k)),
    broad:C.x===TODOS_ETF
  };
}
function clavesOptimizacion(a=ca,b=cb){return universoOptimizacion(a,b).keys;}
const OPT_REBALANCE_PLANS=[
  {kind:'months',months:12,label:'Anual'}
];
function metricOpt(weights,returns,dias,first,planOverride){
  const n=returns[0].length,anios=dias/365.25;if(!n||anios<=0)return null;
  const target=weights.slice(),current=weights.slice();
  const plan=planOverride||(typeof REBALANCE_PLAN!=='undefined'&&REBALANCE_PLAN?REBALANCE_PLAN:{kind:'months',months:12,label:'Anual'});
  const fee=first===undefined?0:Math.max(0,Math.min(5,Number(C.fee)||0))/100;
  let log=0,negativos2=0,nav=1,costoAcumulado=0,volumenOperado=0,rebalanceos=0;
  for(let i=0;i<n;i++){
    let growth=0;const drift=[];
    for(let k=0;k<weights.length;k++){
      const r=returns[k][i];if(!Number.isFinite(r)||r<=-1)return null;
      const value=current[k]*(1+r);drift[k]=value;growth+=value;
    }
    if(!Number.isFinite(growth)||growth<=0)return null;
    for(let k=0;k<drift.length;k++)drift[k]/=growth;
    let r=growth-1,rebalancear=false;
    if(first!==undefined){
      const idx=first+i+1;
      if(plan.kind==='daily')rebalancear=true;
      else if(plan.kind==='weekly')rebalancear=typeof WK!=='undefined'&&WK.length>idx&&WK[idx]!==WK[idx-1];
      else if(plan.kind==='months'){
        const m=Math.max(1,Number(plan.months)||1);
        rebalancear=typeof YM!=='undefined'&&YM.length>idx
          ?Math.floor(YM[idx]/m)!==Math.floor(YM[idx-1]/m)
          :(m===1&&MO[idx]!==MO[idx-1]);
      }else if(plan.kind==='drift'){
        const desvio=drift.reduce((sum,value,k)=>sum+Math.abs(value-target[k]),0)/2;
        rebalancear=desvio+1e-12>=Math.max(.5,Number(plan.drift)||5)/100;
      }
    }
    if(rebalancear){
      const turnover=drift.reduce((sum,value,k)=>sum+Math.abs(value-target[k]),0);
      const volumen=nav*growth*turnover;
      volumenOperado+=volumen;costoAcumulado+=volumen*fee;rebalanceos++;
      r=growth*(1-fee*turnover)-1;
      for(let k=0;k<current.length;k++)current[k]=target[k];
    }else for(let k=0;k<current.length;k++)current[k]=drift[k];
    if(r<=-1)return null;
    if(r<0)negativos2+=r*r;
    nav*=1+r;log+=Math.log1p(r);
  }
  const downsideVol=Math.sqrt(negativos2/anios),cagr=Math.expm1(log/anios);
  const score=downsideVol>1e-12?cagr/downsideVol:(cagr>1e-12?Infinity:cagr< -1e-12?-Infinity:0);
  return Number.isFinite(cagr)&&Number.isFinite(downsideVol)?{
    weights:weights.slice(),plan:Object.assign({},plan),cagr:cagr,downsideVol:downsideVol,
    score:score,feeRate:fee*100,rebalanceCount:rebalanceos,
    grossTradedInitial:volumenOperado,transactionCostInitialPct:costoAcumulado*100
  }:null;
}
function fronteraEficiente(points){
  const ordenados=points.slice().sort((x,y)=>x.downsideVol-y.downsideVol||y.cagr-x.cagr),frontera=[];
  let mayor=-Infinity;
  for(const p of ordenados)if(p.cagr>mayor+1e-9){frontera.push(p);mayor=p.cagr;}
  return frontera;
}
function markowitz(a,b,keysOverride){
  const keys=keysOverride||OPT_BASE.concat(C.x&&!OPT_BASE.includes(C.x)?[C.x]:[]);
  const series=keys.map(get);
  if(series.some(x=>!x))return {short:true};
  const first=Math.max(a,...series.map(x=>x.s)),n=b-first;
  if(n<1)return {short:true,first:first};
  const returns=series.map(x=>{const r=[];for(let i=first+1;i<=b;i++)r.push(x.p[i]/x.p[i-1]-1);return r;});
  const days=(TS[b]-TS[first])/864e5;
  if(days<=0)return {short:true,first:first};
  return markowitzAmplio(keys,returns,first,days,n);
}
function markowitzAmplio(keys,returns,first,days,n){
  const cantidad=keys.length,evaluados=new Map();
  if(!cantidad||!returns.length||returns.some(x=>x.length!==returns[0].length))return null;
  const normalizar=pesos=>{
    const ajustados=pesos.map(x=>Math.max(0,Number(x)||0)),suma=ajustados.reduce((a,b)=>a+b,0);
    if(!(suma>0))return Array(cantidad).fill(1/cantidad);
    for(let i=0;i<ajustados.length;i++)ajustados[i]/=suma;
    const mayor=ajustados.indexOf(Math.max(...ajustados));
    ajustados[mayor]+=1-ajustados.reduce((a,b)=>a+b,0);return ajustados;
  };
  const clave=pesos=>pesos.map(x=>x.toFixed(8)).join(',');
  const mejorQue=(a,b)=>{
    if(!a)return false;if(!b)return true;
    if(a.score===b.score)return a.cagr>b.cagr+1e-12;
    return a.score>b.score+1e-12;
  };
  const evaluar=pesos=>{
    const w=normalizar(pesos),id=clave(w);if(evaluados.has(id))return evaluados.get(id);
    let mejor=null;
    for(const plan of OPT_REBALANCE_PLANS){
      const m=metricOpt(w,returns,days,first,plan);if(mejorQue(m,mejor))mejor=m;
    }
    evaluados.set(id,mejor);return mejor;
  };
  let semilla=2166136261;
  for(const c of keys.join('|')+':'+n)semilla=Math.imul(semilla^c.charCodeAt(0),16777619)>>>0;
  const aleatorio=()=>{semilla=(Math.imul(1664525,semilla)+1013904223)>>>0;return semilla/4294967296;};
  const inicios=[Array(cantidad).fill(1/cantidad)];
  for(let i=0;i<cantidad;i++){const w=Array(cantidad).fill(0);w[i]=1;inicios.push(w);}
  for(let intento=0;intento<12;intento++)inicios.push(normalizar(Array.from({length:cantidad},()=>-Math.log(Math.max(1e-12,aleatorio())))));
  const iniciales=[];for(const inicio of inicios){const m=evaluar(inicio);if(m)iniciales.push(m);}
  if(!iniciales.length)return null;
  iniciales.sort((a,b)=>mejorQue(a,b)?-1:mejorQue(b,a)?1:0);
  for(const seed of iniciales.slice(0,Math.min(6,iniciales.length))){
    let pesos=seed.weights.slice(),actual=seed;
    for(const paso of [.10,.03,.01,.003])for(let intento=0;intento<12;intento++){
      const donantes=pesos.map((x,i)=>x>1e-8?i:-1).filter(i=>i>=0);if(!donantes.length)break;
      const desde=donantes[Math.floor(aleatorio()*donantes.length)];
      let hacia=Math.floor(aleatorio()*(cantidad-1));if(hacia>=desde)hacia++;
      const movimiento=Math.min(pesos[desde],paso*(.35+.65*aleatorio()));if(movimiento<=1e-10)continue;
      const candidata=pesos.slice();candidata[desde]-=movimiento;candidata[hacia]+=movimiento;
      const metrica=evaluar(candidata);if(mejorQue(metrica,actual)){pesos=metrica.weights.slice();actual=metrica;}
    }
  }
  const points=[...evaluados.values()].filter(Boolean),best=points.reduce((a,b)=>mejorQue(b,a)?b:a,null);
  return {keys:keys,basePoints:iniciales,points:points,frontier:fronteraEficiente(points),
    best:best,days:days,n:n,first:first,returns:returns,approximate:true,
    searchMethod:'multi-start',searchStarts:inicios.length,searchEvaluations:evaluados.size};
}
function repartirPorcentaje(pesos){
  const total=pesos.reduce((sum,value)=>sum+Math.max(0,Number(value)||0),0);
  if(total<=0)return pesos.map(()=>0);
  const exactos=pesos.map(value=>Math.max(0,Number(value)||0)*100/total);
  const enteros=exactos.map(Math.floor);
  let faltan=100-enteros.reduce((sum,value)=>sum+value,0);
  const orden=exactos.map((value,i)=>({i,resto:value-enteros[i]})).sort((a,b)=>b.resto-a.resto||a.i-b.i);
  for(let i=0;i<faltan;i++)enteros[orden[i%orden.length].i]++;
  return enteros;
}
function repartirPorcentajeDecimal(pesos){
  const total=pesos.reduce((sum,value)=>sum+Math.max(0,Number(value)||0),0);
  if(total<=0)return pesos.map(()=>0);
  const exactos=pesos.map(value=>Math.max(0,Number(value)||0)*1000/total);
  const decimas=exactos.map(Math.floor);
  let faltan=1000-decimas.reduce((sum,value)=>sum+value,0);
  const orden=exactos.map((value,i)=>({i,resto:value-decimas[i]})).sort((a,b)=>b.resto-a.resto||a.i-b.i);
  for(let i=0;i<faltan;i++)decimas[orden[i%orden.length].i]++;
  return decimas.map(value=>value/10);
}
function renderEstadisticos(result,st){
  const tabla=$('ct');if(!tabla)return;
  const diferencial=!!(C.dA&&C.dB),serieDeltaA=diferencial?get(C.dA):null,serieDeltaB=diferencial?get(C.dB):null;
  const inicioDelta=st&&serieDeltaA&&serieDeltaB?Math.max(st.a2,serieDeltaA.s,serieDeltaB.s):NaN;
  const metricasDeltaA=Number.isFinite(inicioDelta)?metricasSerie(serieDeltaA,inicioDelta,st.end):null;
  const metricasDeltaB=Number.isFinite(inicioDelta)?metricasSerie(serieDeltaB,inicioDelta,st.end):null;
  const base=Number(C.trainPct)===0?['CG','EQ','SPY','QQQ','BRK-A']:['OPT','CG','EQ','SPY','QQQ','BRK-A'];
  const optimizadas=result&&!result.short?result.keys:clavesOptimizacion(ca,cb);
  const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!base.includes(k));
  const columnas=base.concat(extras);
  const activos=C.x==='__TODOS__'?[]:[...new Set(['SPY','QQQ','BRK-A',...optimizadas.filter(k=>!['SPY','QQQ','BRK-A'].includes(k)),...extras])];
  const peso=(tipo,activo)=>{
    if(tipo==='OPT')return result&&!result.short?(result.best.weights[optimizadas.indexOf(activo)]||0):null;
    if(tipo==='CG')return activo==='SPY'?w.S/100:activo==='QQQ'?w.Q/100:activo==='BRK-A'?w.B/100:0;
    if(tipo==='EQ')return optimizadas.length?1/optimizadas.length:0;
    return tipo===activo?1:0;
  };
  const pesos=Object.fromEntries(columnas.map(tipo=>[
    tipo,tipo==='OPT'&&(!result||result.short)?null:
      (tipo==='OPT'?repartirPorcentajeDecimal(activos.map(activo=>peso(tipo,activo)||0)):
        repartirPorcentaje(activos.map(activo=>peso(tipo,activo)||0)))
  ]));
  const nombres={OPT:'Óptimo',CG:'Cartera',EQ:'Equiponderada',SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'};
  let html='<thead><tr><th>Variable</th>'+columnas.map(k=>'<th style="color:'+colK(k)+'">'+(nombres[k]||nmK(k))+'</th>').join('')+(diferencial?'<th class="delta-col">Δ</th>':'')+'</tr></thead><tbody>';
  if(C.x!=='__TODOS__')for(const activo of activos){
    const nombre=OPT_LABELS[activo]||(activo===C.x?'Otro · '+activo:nmK(activo));
    const valores=columnas.map(tipo=>pesos[tipo]===null?'-':
      (tipo==='OPT'?fm(pesos[tipo][activos.indexOf(activo)]||0,1,'%'):(pesos[tipo][activos.indexOf(activo)]||0)+'%'));
    const da=diferencial&&pesos[C.dA]!==null?pesos[C.dA][activos.indexOf(activo)]||0:null;
    const db=diferencial&&pesos[C.dB]!==null?pesos[C.dB][activos.indexOf(activo)]||0:null;
    const delta=da===null||db===null?'-':((da-db)>0?'+':'')+(da-db)+'%';
    html+='<tr><td>'+nombre+'</td>'+valores.map(v=>'<td>'+v+'</td>').join('')+(diferencial?'<td class="delta-col"><b>'+delta+'</b></td>':'')+'</tr>';
  }
  const metricas=[
    ['Retorno total','tot',0,'%'],['Rendimiento anual','ann',1,'%'],['Volatilidad negativa anual','dsd',1,'%'],
    ['Máxima caída del rango','mdd',0,'%'],['Distancia hasta máximo','dist',0,'%'],
    ['Eficiencia (retorno/riesgo)','rr',2,'']
  ];
  metricas.forEach(([label,key,d,u])=>{
    const valores=columnas.map(k=>st&&st.res[k]?st.res[k][key]:NaN);
    html+='<tr'+(key==='rr'?' class="metric-highlight"':'')+'><td>'+label+'</td>'+columnas.map((k,j)=>'<td>'+fm(valores[j],d,u)+'</td>').join('');
    const a=metricasDeltaA?metricasDeltaA[key]:NaN,b=metricasDeltaB?metricasDeltaB[key]:NaN;
    const delta=Number.isFinite(a)&&Number.isFinite(b)?a-b:NaN;
    const estilo=diferencial&&Number.isFinite(delta)?' style="color:'+colorDelta(key,delta,d,a,b)+'"':'';
    html+=(diferencial?'<td class="delta-col"><b'+estilo+'>'+fm(delta,d,u,true)+'</b></td>':'')+'</tr>';
  });
  tabla.innerHTML=html+'</tbody>';
}
function actualizarPanelOptimo(result){
  const panel=$('optWeightsOverlay');if(!panel)return;
  if(C.x!==TODOS_ETF){panel.hidden=true;panel.innerHTML='';return;}
  if(Number(C.trainPct)===0){
    panel.innerHTML='<div class="opt-w-title">Óptimo · Todos</div><div>Entrenamiento 0%: optimización desactivada.</div>';
    panel.hidden=false;return;
  }
  if(!result||result.short||!result.best){
    const mensaje=result&&result.universe&&result.universe.available<2
      ?'No hay suficientes series con historia común completa.'
      :'No disponible: se requieren al menos 2 años de entrenamiento y 6 meses de prueba.';
    panel.innerHTML='<div class="opt-w-title">Óptimo · Todos</div><div>'+mensaje+'</div>';
    panel.hidden=false;return;
  }
  const asignados=result.keys.map((k,i)=>({k,p:result.best.weights[i]*100}))
    .filter(x=>x.p>1e-6).sort((a,b)=>b.p-a.p||a.k.localeCompare(b.k));
  const universo=result.universe||{},omitidos=(universo.excluded||[]).length;
  const lista=asignados.map(x=>'<div class="opt-w-item"><span>'+x.k+'</span><b>'+fm(x.p,1,'%')+'</b></div>').join('');
  const cagr=fm(result.best.cagr*100,1,'%'),riesgo=fm(result.best.downsideVol*100,1,'%');
  const ratio=Number.isNaN(result.best.score)?'—':fm(result.best.score,2,'');
  const nota=omitidos?' · '+omitidos+' sin historia completa':'';
  panel.innerHTML='<div class="opt-w-title"><b>Óptimo · Todos</b><span>'+asignados.length+' posiciones</span></div>'+
    '<div class="opt-w-grid">'+lista+'</div>'+
    '<div class="opt-w-metrics">CAGR '+cagr+' · Vol. negativa '+riesgo+' · Eficiencia '+ratio+'</div>'+
    '<div class="opt-w-foot">'+result.best.plan.label+' · '+(result.searchEvaluations||0).toLocaleString('es-AR')+' evaluaciones'+nota+'</div>';
  panel.hidden=false;
}
function reactOpt(traces,layout,options=cfg){
  const version=++optRenderVersion;
  optRenderQueue=optRenderQueue.catch(()=>{}).then(()=>{
    if(version!==optRenderVersion)return;
    return Plotly.react('opt',traces,layout,options);
  }).catch(()=>{
    if(version===optRenderVersion&&$('optNote'))$('optNote').textContent+=' No se pudo refrescar la frontera.';
  });
}
function drawMarkowitz(a,b){
  const result=(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)?null:resultadoOptimizacion();
  $('opt').style.height='auto';
  const panel=$('opt').parentElement,top=$('opt').getBoundingClientRect().top,bottom=panel.getBoundingClientRect().bottom;
  const h=Math.max(220,Math.floor(bottom-top-10));
  $('opt').style.height=h+'px';
  const trainPct=result&&Number.isFinite(result.trainPct)?result.trainPct:Number(C.trainPct);
  const seriesCorte=clavesOptimizacion(ca,cb).map(ser);
  const ventana=Number(C.trainPct)>0?ventanaOptimizacion(a,b,seriesCorte):null;
  const tramo=ventana?formatoTramoComparativa(ventana.first,ventana.trainLast):'';
  const detalleEntrenamiento='Entrenamiento '+trainPct+'%'+(tramo?': '+tramo:'');
  if(Number(C.trainPct)===0){
    if($('optNote'))$('optNote').textContent='Entrenamiento 0%: optimización desactivada · historia completa, sin tramo de entrenamiento ni frecuencia de rebalanceo.';
    reactOpt([],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}});return;
  }
  if(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion){
    if($('optNote'))$('optNote').textContent=detalleEntrenamiento+' · Óptimo no recalculado al aplicar Portafolio.';
    reactOpt([],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}});return;
  }
  if(!ventana){
    if($('optNote'))$('optNote').textContent=detalleEntrenamiento+' · No fue posible delimitar el tramo con los datos disponibles.';
    reactOpt([],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}});return;
  }
  if(!result||result.short){
    const motivo='requiere al menos 2 años de entrenamiento y 6 meses de prueba.';
    if($('optNote'))$('optNote').textContent=detalleEntrenamiento+' · Óptimo no disponible: '+motivo;
    reactOpt([],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}});return;
  }
  const avisoMuestra=result.shortSample?' · muestra corta; interpretar con cautela.':'';
  if($('optNote'))$('optNote').textContent=detalleEntrenamiento+' · Rebalanceo: '+result.best.plan.label.toLowerCase()+avisoMuestra;
  const punto=(nombre,pesos,color,symbol,position)=>{
    const m=metricOpt(pesos,result.returns,result.days,result.first,result.best.plan);if(!m)return null;
    const codigo=({Cartera:'CG',BRK:'BRK-A'})[nombre]||nombre;
    return {
      x:[m.downsideVol*100],y:[m.cagr*100],name:nombre,showlegend:false,
      text:[nombre],textposition:position||'top center',textfont:{size:12,color:'#F1ECF6'},
      mode:'markers+text',type:'scatter',cliponaxis:false,
      marker:{size:[C.dA,C.dB].includes(codigo)?15:(nombre==='Cartera'?13:10),color:color,symbol:symbol,line:{color:'#FFFFFF',width:1.2}},
      hovertemplate:'<b>'+nombre+'</b><br>CAGR anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<extra></extra>'
    };
  };
  const asignaciones=result.keys.map((k,i)=>(OPT_LABELS[k]||k)+': %{customdata['+i+']}%').join('<br>');
  const carteraPesos=result.keys.map(k=>k==='SPY'?w.S/100:k==='QQQ'?w.Q/100:k==='BRK-A'?w.B/100:0);
  const trazas=[
    {x:result.basePoints.map(p=>p.downsideVol*100),y:result.basePoints.map(p=>p.cagr*100),name:'Carteras factibles',mode:'markers',type:'scatter',marker:{size:4,color:'rgba(154,180,188,.38)'},hoverinfo:'skip',showlegend:true},
    {x:result.frontier.map(p=>p.downsideVol*100),y:result.frontier.map(p=>p.cagr*100),customdata:result.frontier.map(p=>p.weights.map(x=>Number((x*100).toFixed(1))).concat(p.plan.label)),name:'Frontera eficiente',mode:'lines+markers',type:'scatter',line:{color:'#C9A5E8',width:2.2},marker:{size:5,color:'#C9A5E8'},hovertemplate:'<b>Frontera eficiente</b><br>'+asignaciones+'<br>Rebalanceo: %{customdata['+result.keys.length+']}<br>CAGR anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<extra></extra>',showlegend:true}
  ];
  const posiciones={SPY:'top left',QQQ:'bottom left','BRK-A':'top right'};
  result.keys.forEach((k,i)=>{
    if(!['SPY','QQQ','BRK-A'].includes(k))return;
    const pesos=Array(result.keys.length).fill(0);pesos[i]=1;
    const p=punto(OPT_LABELS[k]||k,pesos,colK(k),'circle',posiciones[k]);if(p)trazas.push(p);
  });
  const cartera=punto('Cartera',carteraPesos,colK('CG'),'hexagon','middle right');
  const equiponderada=punto('Equiponderada',Array(result.keys.length).fill(1/result.keys.length),colK('EQ'),'diamond','top center');
  const mejorPesos=result.best.weights.map(x=>Number((x*100).toFixed(1))).concat(result.best.plan.label);
  const mejor={
    x:[result.best.downsideVol*100],y:[result.best.cagr*100],name:'Óptimo',showlegend:false,
    text:['Óptimo'],textposition:'bottom right',textfont:{size:12,color:'#E8C9FF'},
    mode:'markers+text',type:'scatter',cliponaxis:false,
    marker:{size:[C.dA,C.dB].includes('OPT')?18:14,color:'#ff8585',symbol:'star',line:{color:'#FFFFFF',width:1.2}},
    customdata:[mejorPesos],
    hovertemplate:'<b>Óptimo</b><br>'+result.keys.map((k,i)=>(OPT_LABELS[k]||k)+': %{customdata['+i+']}%').join('<br>')+'<br>Rebalanceo: %{customdata['+result.keys.length+']}<br>CAGR anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<extra></extra>'
  };
  if(cartera)trazas.push(cartera);if(equiponderada)trazas.push(equiponderada);trazas.push(mejor);
  reactOpt(trazas,Object.assign({},L0,{
    height:h,showlegend:true,legend:{orientation:'h',x:.985,y:.985,xanchor:'right',yanchor:'top',bgcolor:'rgba(21,17,30,.76)',bordercolor:'#594365',borderwidth:1,font:{size:11,color:'#E8E0EF'}},
    margin:{l:54,r:10,t:8,b:52},
    xaxis:{title:{text:'Volatilidad negativa anual',font:{size:13,color:'#D8CEE1'}},ticksuffix:'%',tickformat:',.1f',gridcolor:'#392F45',zerolinecolor:'#594966',tickfont:{size:12,color:'#BEB4C9'}},
    yaxis:{title:{text:'Rendimiento anual',font:{size:10,color:'#D8CEE1'}},ticksuffix:'%',tickformat:',.1f',gridcolor:'#392F45',zerolinecolor:'#594966',tickfont:{size:9,color:'#BEB4C9'}}
  }),{displayModeBar:false,responsive:true,locale:'en'});
}
function sincronizarAplicarOptimo(){
  const boton=$('applyOpt');if(!boton)return;
  const bloqueado=!!C.x;
  boton.disabled=bloqueado;  boton.title=bloqueado
    ?'La frontera incluye un ETF adicional; seleccioná «Ninguno» para aplicar un Óptimo comparable con la Cartera editable.'
    :'Aplica la mejor combinación histórica para SPY, QQQ y BRK';
}
function initC(){
  cmpOK=true;
  if(!PX||!PX.f){$('cs').innerHTML='<span class="w">Datos de precios no disponibles'+(PX&&PX.err?': '+PX.err:'')+'.</span>';$('cc').style.display='none';$('cmp').style.display='none';return;}
  N=PX.f.length;TS=PX.f.map(s=>Date.parse(s+'T00:00:00Z'));MO=PX.f.map(s=>+s.slice(5,7));YM=PX.f.map(s=>Number(s.slice(0,4))*12+Number(s.slice(5,7))-1);WK=PX.f.map(s=>{const d=new Date(s+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));return Math.floor(d.getTime()/604800000);});
  const sv=LS.get('cg_comp_v1');if(sv&&sv.chk){C=Object.assign(C,sv);lgx=!!sv.lgx;}
  C.chk=Object.assign({CG:1,OPT:1,EQ:1,SPY:1,QQQ:1,'BRK-A':1},C.chk||{});
  if(sv&&sv.chk&&!Object.prototype.hasOwnProperty.call(sv.chk,'OPT'))C.chk.OPT=1;
  if(C.dA==='EQ')C.dA='CG';if(C.dB==='EQ')C.dB='SPY';
  if(sv&&sv.trainPct===undefined&&C.dA==='CG'&&C.dB==='SPY')C.dB='OPT';
  C.trainPct=[0,10,20,30,40,50,60,70,80,90].includes(Number(C.trainPct))?Number(C.trainPct):70;
  C.fee=.1815;delete C.rebalance;delete C.drift;
  C.period=C.period||'all';
  const ex=OTHER_ETFS.filter(k=>Object.prototype.hasOwnProperty.call(PX.a,k)).sort();
  if(C.x!==TODOS_ETF&&!ex.includes(C.x))C.x='';
  if(C.x&&C.x!==TODOS_ETF&&C.chk[C.x]===undefined)C.chk[C.x]=1;
  sincronizarAplicarOptimo();
  const renderSelector=()=>{
    const variables=['CG','OPT','EQ','SPY','QQQ','BRK-A'];if(C.x&&C.x!==TODOS_ETF&&!variables.includes(C.x))variables.push(C.x);
    $('chips').innerHTML=variables.map(k=>'<label class="chip" style="color:'+colK(k)+'"><input type="checkbox" data-k="'+k+'">'+nmK(k)+'</label>').join('');
    document.querySelectorAll('#chips input').forEach(e=>e.onchange=()=>{C.chk[e.dataset.k]=e.checked?1:0;drawC();});
  };
  const actualizarDeltas=()=>{
    const deltaKeys=['OPT'].concat(OB,C.x&&C.x!==TODOS_ETF?[C.x]:[]);
    if(C.dA&&!deltaKeys.includes(C.dA))C.dA='CG';
    if(C.dB&&!deltaKeys.includes(C.dB))C.dB='OPT';
    const opts='<option value="">—</option>'+deltaKeys.map(k=>'<option value="'+k+'">'+(LB[k]||(k===C.x?'Otro · '+k:nmK(k)))+'</option>').join('');
    $('da').innerHTML=opts;$('db').innerHTML=opts;
    $('da').value=C.dA;$('db').value=C.dB;
  };
  renderSelector();
  $('cx').innerHTML='<option value="'+TODOS_ETF+'">Todos</option><option value="">Ninguno</option>'+ex.map(k=>'<option value="'+k+'">'+k+(PX.m[k]?' · '+PX.m[k].n.slice(0,34):'')+'</option>').join('');
  $('cx').value=C.x;
  actualizarDeltas();$('trainPct').value=String(C.trainPct);
  $('cx').onchange=e=>{
    const anterior=C.x;C.x=e.target.value;
    if(C.x&&C.x!==TODOS_ETF)C.chk[C.x]=1;
    if(C.dA===anterior)C.dA='CG';if(C.dB===anterior)C.dB='OPT';
    actualizarDeltas();renderSelector();sincronizarAplicarOptimo();drawC();
  };
  $('da').onchange=e=>{C.dA=e.target.value;drawC();};$('db').onchange=e=>{C.dB=e.target.value;drawC();};
  $('trainPct').onchange=e=>{C.trainPct=Number(e.target.value);delete cache.CG;delete cache.OPT;delete cache.markowitz;drawC();};
  $('lg').onchange=e=>{lgx=e.target.checked;drawC();};
  $('dateFrom').onchange=aplicarFechas;$('dateTo').onchange=aplicarFechas;
  $('dateFromText').onchange=()=>{const iso=fechaDMYtoISO($('dateFromText').value);if(!iso){syncPeriodControls();return;}$('dateFrom').value=iso;aplicarFechas();};
  $('dateToText').onchange=()=>{const iso=fechaDMYtoISO($('dateToText').value);if(!iso){syncPeriodControls();return;}$('dateTo').value=iso;aplicarFechas();};
  document.querySelectorAll('.calendar-button').forEach(btn=>btn.onclick=()=>{const picker=$(btn.dataset.dateTarget);try{if(typeof picker.showPicker==='function')picker.showPicker();else picker.click();}catch(e){picker.click();}});
  $('ce').onclick=function(){const estado=Object.assign({},C,{lgx:lgx});delete estado.fee;aviso(this,LS.set('cg_comp_v1',estado));};
  $('cp').onclick=()=>{const keep={fee:C.fee,period:C.period,from:C.from,to:C.to,trainPct:C.trainPct};omitirOptimizacion=true;try{C=Object.assign({chk:{CG:1,OPT:1,EQ:1,SPY:1,QQQ:1,'BRK-A':1},x:'',dA:'CG',dB:'OPT'},keep);delete cache.CG;renderSelector();drawC();}finally{omitirOptimizacion=false;}};
  $('cv').onclick=()=>{const keep={fee:C.fee,period:C.period,from:C.from,to:C.to,trainPct:C.trainPct};C=Object.assign({chk:{CG:0,OPT:0,EQ:0,SPY:0,QQQ:0,'BRK-A':0},x:'',dA:'CG',dB:'OPT'},keep);renderSelector();drawC();};
  $('rangeControls').querySelectorAll('button').forEach(b=>b.onclick=()=>aplicarPeriodo(b.dataset.period));
  $('cch').style.height='0px';
  const k0=selK();ca=Math.max(0,...k0.map(k=>get(k).s));cb=N-1;
  if(C.period==='custom'&&C.from&&C.to){const r=idx(C.from,C.to);ca=Math.max(r[0],...k0.map(k=>get(k).s));cb=Math.min(r[1],N-1);if(cb-ca<1)C.period='all';}
  if(C.period==='custom'){C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();}else aplicarPeriodo(C.period,false);
  drawC();
}
function fechaDMYtoISO(valor){
  const m=/^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/.exec(String(valor||'').trim());if(!m)return null;
  const d=Number(m[1]),mes=Number(m[2]);let anio=Number(m[3]);
  if(m[3].length===2)anio+=anio>=70?1900:2000;
  const fecha=new Date(Date.UTC(anio,mes-1,d));
  if(fecha.getUTCFullYear()!==anio||fecha.getUTCMonth()!==mes-1||fecha.getUTCDate()!==d)return null;
  return String(anio).padStart(4,'0')+'-'+String(mes).padStart(2,'0')+'-'+String(d).padStart(2,'0');
}
function fechaISOtoDMY(valor){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(String(valor||'')))return '';
  const [anio,mes,dia]=valor.split('-');return dia+'/'+mes+'/'+anio.slice(-2);
}
function syncPeriodControls(){
  if(!N)return;
  const desde=$('dateFrom'),hasta=$('dateTo');
  desde.min=hasta.min=PX.f[0];desde.max=hasta.max=PX.f[N-1];
  desde.value=PX.f[Math.max(0,Math.min(N-1,ca))]||PX.f[0];
  hasta.value=PX.f[Math.max(0,Math.min(N-1,cb))]||PX.f[N-1];
  $('dateFromText').value=fechaISOtoDMY(desde.value);
  $('dateToText').value=fechaISOtoDMY(hasta.value);
  document.querySelectorAll('#rangeControls button').forEach(b=>b.classList.toggle('active',b.dataset.period===C.period));
}
function clavesBaseSeleccionadas(){
  const solicitadas=['CG','OPT','EQ','SPY','QQQ','BRK-A'].filter(k=>C.chk[k]&&(!(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)||k!=='OPT'));
  if(C.x&&C.x!=='__TODOS__'&&C.chk[C.x])solicitadas.push(C.x);
  if(C.x==='__TODOS__')solicitadas.push(...clavesOptimizacion(ca,cb));
  if(C.dA)solicitadas.push(C.dA);if(C.dB)solicitadas.push(C.dB);
  const keys=[];
  solicitadas.forEach(k=>{
    if(k==='CG'||k==='EQ')keys.push(...OPT_BASE);
    else if(k==='OPT')keys.push(...clavesOptimizacion(ca,cb));
    else keys.push(k);
  });
  return [...new Set(keys)].filter(k=>ser(k));
}
function seriesBaseSeleccionadas(){return clavesBaseSeleccionadas().map(ser).filter(Boolean);}
function aplicarPeriodo(periodo,redraw=true){
  if(!cmpOK||!PX||!PX.f||!N)return;
  cb=N-1;
  // Solo limitan el rango los activos elegidos y los componentes necesarios de Cartera.
  const inicios=seriesBaseSeleccionadas().filter(o=>o.s<cb).map(o=>o.s);
  if(periodo==='all')ca=0;
  else if(periodo==='1d')ca=Math.max(0,N-2);
  else{
    const fin=new Date(PX.f[N-1]+'T00:00:00Z'),inicio=new Date(fin);
    if(periodo==='1w')inicio.setUTCDate(inicio.getUTCDate()-7);
    else if(periodo==='ytd')inicio.setUTCMonth(0,1);
    else{
      const meses={'1m':1,'3m':3,'6m':6,'1y':12,'3y':36,'5y':60,'10y':120}[periodo];if(!meses)return;
      const dia=inicio.getUTCDate();inicio.setUTCDate(1);inicio.setUTCMonth(inicio.getUTCMonth()-meses);
      const ultimo=new Date(Date.UTC(inicio.getUTCFullYear(),inicio.getUTCMonth()+1,0)).getUTCDate();
      inicio.setUTCDate(Math.min(dia,ultimo));
    }
    ca=idx(inicio.toISOString().slice(0,10),PX.f[N-1])[0];
  }
  if(inicios.length)ca=Math.max(ca,...inicios);
  ca=Math.max(0,Math.min(N-2,ca));cb=N-1;
  C.period=periodo;C.from=PX.f[ca];C.to=PX.f[cb];
  syncPeriodControls();
  if(redraw)drawC();
}
function aplicarFechas(){
  const desde=$('dateFrom').value,hasta=$('dateTo').value;
  if(!desde||!hasta)return;
  let activos=seriesBaseSeleccionadas();
  if(!activos.length)activos=[ser('SPY')].filter(Boolean);
  if(!activos.length){syncPeriodControls();return;}
  const r=idx(desde,hasta),a=Math.max(r[0],...activos.map(o=>o.s)),b=Math.min(r[1],N-1);
  if(b-a<1){syncPeriodControls();return;}
  ca=a;cb=b;C.period='custom';C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();drawC();
}
function idx(x0,x1){const t0=Date.parse(String(x0).slice(0,19).replace(' ','T')+'Z'),t1=Date.parse(String(x1).slice(0,19).replace(' ','T')+'Z');let a=0,b=N-1;while(a<N-1&&TS[a]<t0)a++;while(b>0&&TS[b]>t1)b--;return [a,b];}
function limpiarGraficoComparativa(){
  const version=++chartRenderVersion;busy=true;
  chartRenderQueue=chartRenderQueue.catch(()=>{}).then(()=>{
    if(version!==chartRenderVersion)return;
    return Plotly.react('cch',[],{...L0,height:$('cch').clientHeight||320,margin:{l:62,r:18,t:12,b:44},
      xaxis:{gridcolor:'#E5E5E5'},yaxis:{gridcolor:'#E5E5E5'}},cfg);
  }).then(()=>{if(version===chartRenderVersion)busy=false;}).catch(()=>{
    if(version===chartRenderVersion)busy=false;
  });
}
function sincronizarOptimo(){
  const desactivado=Number(C.trainPct)===0,check=document.querySelector('#chips input[data-k="OPT"]');
  if(check){check.disabled=desactivado;if(desactivado){check.checked=false;C.chk.OPT=0;}}
  for(const id of ['da','db']){const select=$(id),option=select&&select.querySelector('option[value="OPT"]');if(option)option.disabled=desactivado;}
  if(desactivado){if(C.dA==='OPT')C.dA='CG';if(C.dB==='OPT')C.dB='';}
  if($('da'))$('da').value=C.dA;if($('db'))$('db').value=C.dB;
}
function drawC(){
  if(!cmpOK||!PX||!PX.f)return;
  $('cs').textContent='';
  $('cf').innerHTML='<div class="rebalance-note" id="optNote"></div>';
  sincronizarOptimo();
  sincronizarAplicarOptimo();
  const solicitado=C.from&&C.to?idx(C.from,C.to):[ca,cb];
  const inicioSolicitado=C.period==='all'?0:Math.max(0,Math.min(N-1,solicitado[0]));
  cb=Math.max(inicioSolicitado,Math.min(N-1,solicitado[1]));
  const seriesBase=seriesBaseSeleccionadas();
  const seriesConCierre=seriesBase.filter(x=>x.s<cb&&Number.isFinite(x.p[cb]));
  ca=Math.max(inicioSolicitado,...seriesConCierre.map(x=>x.s));
  if(ca>cb){
    actualizarPanelOptimo(null);
    $('cs').innerHTML='<span class="w">No hay dos cierres comunes para el período seleccionado. Revisar fechas y cobertura de los activos.</span>';
    renderEstadisticos(null,null);drawMarkowitz(ca,cb);
    limpiarGraficoComparativa();
    return;
  }
  if(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion){
    const clave=[ca,cb,C.x,C.fee,C.trainPct].join('|');
    omitirOptimizacion=!(cache.claveOpt===clave&&Object.prototype.hasOwnProperty.call(cache,'markowitz'));
    if(!omitirOptimizacion){
      const seriesConOptimo=seriesBaseSeleccionadas().filter(x=>x.s<cb&&Number.isFinite(x.p[cb]));
      ca=Math.max(inicioSolicitado,...seriesConOptimo.map(x=>x.s));
    }
  }
  // Los campos de fecha reflejan el primer y último cierre realmente graficados.
  C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();
  get('CG');
  const resultado=(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)?null:resultadoOptimizacion(),keys=selK(),ref=C.dB||C.dA||'SPY';
  actualizarPanelOptimo(resultado);
  const seriesCorte=clavesOptimizacion(ca,cb).map(ser);
  const ventanaCorte=ventanaOptimizacion(ca,cb,seriesCorte),splitIdx=ventanaCorte?ventanaCorte.trainLast:null,trainPct=ventanaCorte?ventanaCorte.trainPct:C.trainPct;
  const mostrarCorte=Number(C.trainPct)>0&&Number.isInteger(splitIdx)&&(TS[cb]-TS[ca])/864e5>=365.25;
  $('da').value=C.dA;$('db').value=C.dB;$('cx').value=C.x;$('trainPct').value=String(C.trainPct);$('lg').checked=lgx;
  document.querySelectorAll('#chips input').forEach(e=>e.checked=!!C.chk[e.dataset.k]);
  if(!keys.length){
    $('cs').innerHTML='<span class="w">No hay series disponibles para la selección actual.</span>';
    renderEstadisticos(resultado,null);drawMarkowitz(ca,cb);limpiarGraficoComparativa();return;
  }
  const columnasStats=Number(C.trainPct)===0?['CG','EQ','SPY','QQQ','BRK-A']:['OPT','CG','EQ','SPY','QQQ','BRK-A'];
  const extras=[C.x].filter(k=>k&&k!=='__TODOS__'&&!columnasStats.includes(k));
  const statsKeys=columnasStats.concat(extras).filter(k=>!(typeof omitirOptimizacion!=='undefined'&&omitirOptimizacion)||k!=='OPT'),st=stats(statsKeys,ca,cb,ref,clavesBaseSeleccionadas());
  if(!st){
    $('cs').innerHTML='<span class="w">Rango sin datos comunes suficientes: ampliarlo.</span>';
    renderEstadisticos(resultado,null);drawMarkowitz(ca,cb);limpiarGraficoComparativa();return;
  }
  const a2=st.a2;
  const esPrueba=!!(mostrarCorte&&resultado&&!resultado.short&&!omitirOptimizacion&&Number(C.trainPct)>0);
  $('cs').textContent=st.n<1
    ?'Un solo cierre común: '+fd(a2)+'; métricas de retorno no aplicables.'
    :(esPrueba?'Prueba '+(100-Number(C.trainPct))+'%: ':Number(C.trainPct)===0?'Historia completa: ':'Rango disponible: ')
      +fd(a2)+' a '+fd(cb)+' · '+(st.dias/365.25).toFixed(1)+' años';
  renderEstadisticos(resultado,st);
  $('cf').innerHTML='<div class="rebalance-note" id="optNote"></div>'+
    keys.filter(k=>(PX.m[k]||{}).w&&!['CG','OPT'].includes(k)).map(k=>'<div class="w">Aviso: '+nmK(k)+' es un '+PX.m[k].w+'</div>').join('')
  drawMarkowitz(ca,cb);
  const ys=[];let lo=Infinity,hi=-Infinity;
  keys.forEach(k=>{
    const o=get(k),y=new Array(N).fill(null);
    if(!o){ys.push(y);return;}
    const inicioSerie=Math.max(ca,o.s),baseIdx=mostrarCorte?Math.max(splitIdx,o.s):inicioSerie,b0=o.p[baseIdx];
    if(inicioSerie>cb||baseIdx>cb||!(Number.isFinite(b0)&&b0>0)){ys.push(y);return;}
    for(let i=inicioSerie;i<=cb;i++){
      const actual=o.p[i];if(!(Number.isFinite(actual)&&actual>0)){y[i]=null;continue;}
      const valor=100*actual/b0;y[i]=valor;
      if(i>=ca&&i<=cb){if(valor<lo)lo=valor;if(valor>hi)hi=valor;}
    }
    ys.push(y);
  });
  const baseNivel=100;
  if(!Number.isFinite(lo)||!Number.isFinite(hi)){lo=baseNivel*.96;hi=baseNivel*1.04;}
  lo=Math.min(lo,baseNivel);hi=Math.max(hi,baseNivel);
  const pad=(hi-lo)*.06||1,rg=lgx?[Math.log10(Math.max(Number.MIN_VALUE,lo/1.04)),Math.log10(hi*1.04)]:[lo-pad,hi+pad];
  const tr=keys.map((k,i)=>({
    x:PX.f,y:ys[i],uid:k,name:nmK(k),type:'scatter',mode:cb-ca<2?'lines+markers':'lines',connectgaps:false,
    showlegend:false,visible:true,
    line:{color:colK(k),width:k==='CG'?2.8:k==='OPT'?2.4:1.7},
    hovertemplate:'%{fullData.name}: %{y:,.2f}<extra></extra>'
  }));
  const annotations=[];
  const ax={gridcolor:'#342B40',linecolor:'#5A4B67',zeroline:false,showspikes:true,spikemode:'across',
    spikethickness:1,spikecolor:'#666666',spikedash:'dot',hoverformat:'%d/%m/%y',type:'date',
    minallowed:PX.f[0],maxallowed:PX.f[N-1]};
  const lay=Object.assign({},L0,{
    dragmode:'pan',margin:{l:62,r:14,t:18,b:32},hovermode:'x unified',showlegend:false,
    uirevision:'comparativa-base100-v2',
    xaxis:Object.assign({},ax,{range:[PX.f[ca],PX.f[cb]],automargin:true}),
    yaxis:{
      domain:[0,1],type:lgx?'log':'linear',range:rg,ticksuffix:'',
      tickformat:',.0f',title:{text:'Valor de 100 invertidos',font:{size:11,color:'#D8CEE1'}},
      tickfont:{color:'#C9C0D3',size:10},gridcolor:'#342B40',zeroline:!lgx,zerolinecolor:'#78658A',fixedrange:true,automargin:true
    },
    shapes:[
      ...(mostrarCorte?[{type:'line',xref:'x',yref:'paper',x0:PX.f[splitIdx],x1:PX.f[splitIdx],y0:0,y1:1,line:{color:'#C77C82',width:1.4,dash:'dot'}}]:[]),
      {type:'line',xref:'paper',yref:'y',x0:0,x1:1,y0:baseNivel,y1:baseNivel,line:{color:'#8798a5',width:1,dash:'dot'}}
    ],
    annotations:annotations
  });
  const version=++chartRenderVersion;busy=true;
  chartRenderQueue=chartRenderQueue.catch(()=>{}).then(()=>{
    if(version!==chartRenderVersion)return;
    return Plotly.react('cch',tr,lay,{displayModeBar:false,responsive:true,scrollZoom:true,doubleClick:false});
  }).then(()=>{
    if(version!==chartRenderVersion)return;
    try{Plotly.Plots.resize('cch')}catch(e){}
    busy=false;
    if(!bound){bound=true;$('cch').on('plotly_relayout',e=>{
      if(busy)return;let x0,x1,full=false;
      if(e['xaxis.range[0]']!==undefined){x0=e['xaxis.range[0]'];x1=e['xaxis.range[1]'];}
      else if(e['xaxis.range']){x0=e['xaxis.range'][0];x1=e['xaxis.range'][1];}
      else if(e['xaxis.autorange'])full=true;
      if(x0===undefined&&!full)return;
      const activos=seriesBaseSeleccionadas(),inicio=full?Math.max(0,...activos.map(o=>o.s)):0,r=full?[inicio,N-1]:idx(x0,x1);
      if(r[1]-r[0]<1)return;
      ca=r[0];cb=r[1];C.period=full?'all':'custom';C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();drawC();
    });}
  }).catch(()=>{
    if(version!==chartRenderVersion)return;
    busy=false;
    $('cs').innerHTML='<span class="w">No se pudo refrescar el gráfico. Volvé a elegir el período.</span>';
  });
}
function animarCartera(){/* Sin animación global: los gráficos conservan su geometría al cambiar pesos. */}
const RUTA_BASE='/InversionRacional/',RUTAS={1:'cartera',2:'comparativa',3:'metodologia',4:'privados',5:'resultados',6:'ganancias'};
const rutaPendiente=new URLSearchParams(location.search).get('__ruta');
if(rutaPendiente){const destino=new URL(rutaPendiente,location.origin);history.replaceState(null,'',destino.pathname.startsWith(RUTA_BASE)?destino.pathname+destino.search+destino.hash:RUTA_BASE);}
function rutaNumero(){const p=location.pathname.replace(/\/+$/,'');if(p==='/InversionRacional')return 1;for(const [n,slug] of Object.entries(RUTAS))if(p===RUTA_BASE+slug)return Number(n);history.replaceState(null,'',RUTA_BASE);return 1;}
function actualizarRuta(n,reemplazar=false){const destino=n===1?RUTA_BASE:RUTA_BASE+RUTAS[n];if(location.pathname!==destino)history[reemplazar?'replaceState':'pushState']({seccion:n},'',destino);}
let vistaInicializada=false;
function show(n,actualizarUrl=true){
  if(actualizarUrl)actualizarRuta(n);
  tab=n;
  for(const i of [1,2,3,4,5,6]){
    const activo=i===n,boton=$('nav'+i);
    $('p'+i).style.display=activo?'':'none';
    boton.className=activo?'on':'';
    boton.setAttribute('aria-selected',activo?'true':'false');
    boton.tabIndex=activo?0:-1;
  }
  // Transición breve solo al cambiar de vista mediante navegación explícita.
  const vistaActiva=$('p'+n);
  if(vistaInicializada&&vistaActiva){
    vistaActiva.classList.remove('view-enter');
    void vistaActiva.offsetWidth;
    vistaActiva.classList.add('view-enter');
  }
  vistaInicializada=true;
  if(n===2){if(!cmpOK)initC();else drawC();setTimeout(()=>{try{Plotly.Plots.resize('cch')}catch(e){}},30);}
  else if(n===1){render();animarCartera();setTimeout(()=>['g1','g2','g3'].forEach(i=>{try{Plotly.Plots.resize(i)}catch(e){}}),30);}
  else if(n===3)renderObjetivo();
  else if(n===5)renderBrkFinanzas();
  else if(n===6)renderSPX();
}
window.addEventListener('popstate',()=>show(rutaNumero(),false));
const botonesPestana=Array.from(document.querySelectorAll('.nav [role="tab"]'));
botonesPestana.forEach(boton=>{
  boton.addEventListener('keydown',e=>{
    if(!['ArrowRight','ArrowLeft','Home','End'].includes(e.key))return;
    e.preventDefault();
    const indice=botonesPestana.indexOf(boton);
    const destino=e.key==='Home'?0:e.key==='End'?botonesPestana.length-1:(indice+(e.key==='ArrowRight'?1:botonesPestana.length-1))%botonesPestana.length;
    botonesPestana[destino].focus();botonesPestana[destino].click();
  });
});
function renderObjetivo(){
  const nodo=$('objectiveText');
  if(nodo)nodo.textContent='';
}
function renderBrkFinanzas(){
  const box=$('brkFinNote');
  box.classList.remove('brk-stale');
  if(!BF||BF.err){
    $('brkFinSub').textContent='Datos trimestrales no disponibles.';
    box.textContent='No se pudo validar el informe oficial: '+((BF&&BF.err)||'respuesta vacía');
    Plotly.purge('brkFlow');$('brkFlow').innerHTML='';return;
  }
  $('brkFinSub').textContent=BF.periodo+' versus '+BF.comparacion+' · importes en miles de millones de USD · ';
  const puedeMostrarOperacion=BF.actual.ingresos>=0&&BF.actual.gastos>=0&&BF.operativo>=0;
  let nota=BF.puente_completo
    ?'Ingresos segmentados y resultado consolidado, conciliados con el '
    :!BF.segmentos_no_negativos
      ?'Hay ingresos segmentados negativos; no se representan como flujos positivos. Se conserva el detalle en una tabla. Consulte el '
      :!puedeMostrarOperacion
        ?'El resultado operativo no admite un puente positivo completo; se muestran solo los flujos conciliables. Consulte el '
        :'Hay partidas negativas fuera del tramo operativo; el Sankey se limita a ingresos y resultado operativo, sin flujos inventados. Consulte el ';
  if(BF.actualizacion_error){
    nota='No se pudo actualizar el informe: '+BF.actualizacion_error+'. Se conserva el último trimestre validado. '+nota;
    box.classList.add('brk-stale');
  }
  box.textContent=nota;
  if(/^https:\/\/www\.berkshirehathaway\.com\/[^?#]+\.pdf(?:\?[^#]*)?$/i.test(BF.fuente)){
    const link=document.createElement('a');link.href=BF.fuente;link.target='_blank';link.rel='noopener';link.textContent='informe oficial';
    box.appendChild(link);
    box.appendChild(document.createTextNode('.'));
  }
  const compacto=window.innerWidth<900;
  const operativoAnterior=BF.anterior.ingresos-BF.anterior.gastos;
  const margenActual=BF.actual.ingresos>0?BF.operativo/BF.actual.ingresos*100:null;
  const margenAnterior=BF.anterior.ingresos>0?operativoAnterior/BF.anterior.ingresos*100:null;
  const fmtPct=(c,p)=>{if(p===0)return 's/d';const cambio=(c-p)/Math.abs(p)*100;return (cambio<0?'−':cambio>0?'+':'')+fmtN(Math.abs(cambio),0)+'%';};
  $('brkFinMargin').textContent=': margen operativo (actual '+(margenActual===null?'s/d':fmtN(margenActual,0)+'%')+' versus '+(margenAnterior===null?'s/d':fmtN(margenAnterior,0)+'%')+')';
  const flow=$('brkFlow');
  const height=Math.max(320,flow.clientHeight||Math.max(320,window.innerHeight-180));
  const fmtG=v=>(v<0?'−':'')+fmtN(Math.abs(v/1000),0);
  const fmtPctAnterior=(c,p)=>{
    if(p===0)return 'i.a. s/d';
    const cambio=Math.round((c-p)/Math.abs(p)*100);
    return (cambio<0?'−':cambio>0?'+':'')+fmtN(Math.abs(cambio),0)+'% i.a.';
  };

  if(!BF.segmentos_no_negativos){
    const filas=BF.segmentos.map(x=>[x.nombre,x.actual,x.anterior]);
    [['Ingresos totales','ingresos'],['Costos y gastos','gastos'],['Ganancias de inversión','ganancias_inversion'],
      ['Resultado antes de impuestos','antes_impuestos'],['Impuestos','impuestos'],['Ganancia neta atribuible a BRK','atribuible']]
      .forEach(([nombre,k])=>filas.push([nombre,BF.actual[k],BF.anterior[k]]));
    Plotly.purge('brkFlow');
    $('brkFlow').innerHTML='<div class="brk-fallback"><table><thead><tr><th>Concepto</th><th>Actual</th><th>Anterior</th><th>Variación i.a.</th></tr></thead><tbody>'+
      filas.map(x=>'<tr><td><strong>'+x[0]+'</strong></td><td><strong>'+fmtG(x[1])+'</strong></td><td>'+fmtG(x[2])+'</td><td>'+fmtPctAnterior(x[1],x[2])+'</td></tr>').join('')+'</tbody></table></div>';
    return;
  }
  const nombresGrafico={
    'BNSF':'BNSF','Energía (BHE)':'Energía (BHE)','Manufactura':'Manufactura',
    'Servicios y comercio minorista':'Servicios y comercio minorista','Pilot':'Pilot','McLane':'McLane',
    'Seguros, corporativo y otros':'Seguros, corporativo y otros','Ingresos totales':'Ingresos totales',
    'Costos y gastos':'Costos y gastos','Resultado operativo':'Resultado operativo',
    'Ganancias de inversión':'Ganancias de inversión','Resultado antes de participadas':'Resultado antes de<br>participadas',
    'Método de participación':'Método de participación','Resultado antes de impuestos':'Resultado antes de<br>impuestos',
    'Ganancia neta':'Ganancia neta','No controlantes':'No controlantes',
    'Atribuible a accionistas BRK':'Atribuible a accionistas BRK'
  };
  const labels=[],fullLabels=[],values=[],previous=[],colors=[],nodeX=[],nodeY=[],sources=[],targets=[],flows=[],flowColors=[],flowComparisons=[];
  const addNode=(label,current,prior,color,x,y)=>{
    const i=labels.length;
    labels.push('<b>'+(nombresGrafico[label]||label)+'</b><br>'+fmtG(current)+'<br>'+fmtPct(current,prior));
    fullLabels.push(label);values.push(current);previous.push(prior);colors.push(color);nodeX.push(x);nodeY.push(y);
    return i;
  };
  const addFlow=(from,to,value,prior)=>{
    if(value>0){
      sources.push(from);targets.push(to);flows.push(value);
      const rgb=colors[to].match(/[a-f\d]{2}/gi).map(x=>parseInt(x,16));
      flowColors.push('rgba(161,0,255,.28)');
      flowComparisons.push([fmtG(value),fmtG(prior),fmtPct(value,prior)]);
    }
  };
  const coloresSegmentos=['#3f83ad','#477f9e','#527d99','#598ca4','#648a99','#6b879b','#71889a'];
  const seg=BF.segmentos.map((x,i)=>addNode(x.nombre,x.actual,x.anterior,coloresSegmentos[i]||'#527d99',.015,.045+i*.145));
  const revenue=addNode('Ingresos totales',BF.actual.ingresos,BF.anterior.ingresos,'#397797',.18,.50);
  BF.segmentos.forEach((x,i)=>addFlow(seg[i],revenue,x.actual,x.anterior));
  if(puedeMostrarOperacion){
    const cost=addNode('Costos y gastos',BF.actual.gastos,BF.anterior.gastos,'#c96c70',.36,.26);
    addFlow(revenue,cost,BF.actual.gastos,BF.anterior.gastos);
    const operating=addNode('Resultado operativo',BF.operativo,operativoAnterior,'#27966d',.36,.75);
    addFlow(revenue,operating,BF.operativo,operativoAnterior);
    if(BF.puente_completo){
      const gains=addNode('Ganancias de inversión',BF.actual.ganancias_inversion,BF.anterior.ganancias_inversion,'#5eaa83',.53,.12);
      const beforeEquity=addNode('Resultado antes de participadas',BF.actual.antes_equity,BF.anterior.antes_equity,'#69b68a',.53,.50);
      const equity=addNode('Método de participación',BF.actual.equity,BF.anterior.equity,'#80bd9a',.53,.88);
      const pretax=addNode('Resultado antes de impuestos',BF.actual.antes_impuestos,BF.anterior.antes_impuestos,'#269d70',.70,.50);
      const tax=addNode('Impuestos',BF.actual.impuestos,BF.anterior.impuestos,'#c76b70',.85,.13);
      const net=addNode('Ganancia neta',BF.actual.neto,BF.anterior.neto,'#2da574',.85,.64);
      const noncontrolling=addNode('No controlantes',BF.actual.no_controlantes,BF.anterior.no_controlantes,'#8296a4',.985,.34);
      const attributable=addNode('Atribuible a accionistas BRK',BF.actual.atribuible,BF.anterior.atribuible,'#34a878',.985,.86);
      addFlow(operating,beforeEquity,BF.operativo,BF.anterior.ingresos-BF.anterior.gastos);
      addFlow(gains,beforeEquity,BF.actual.ganancias_inversion,BF.anterior.ganancias_inversion);
      addFlow(beforeEquity,pretax,BF.actual.antes_equity,BF.anterior.antes_equity);
      addFlow(equity,pretax,BF.actual.equity,BF.anterior.equity);
      addFlow(pretax,tax,BF.actual.impuestos,BF.anterior.impuestos);
      addFlow(pretax,net,BF.actual.neto,BF.anterior.neto);
      addFlow(net,noncontrolling,BF.actual.no_controlantes,BF.anterior.no_controlantes);
      addFlow(net,attributable,BF.actual.atribuible,BF.anterior.atribuible);
    }
  }
  const cd=values.map((v,i)=>[fullLabels[i],fmtG(v),fmtG(previous[i]),fmtPct(v,previous[i])]);
  Plotly.react('brkFlow',[{type:'sankey',arrangement:'fixed',textfont:{family:'Inter, ui-sans-serif, system-ui, sans-serif',size:compacto?10:12,color:'#F7F1FC'},
    node:{label:labels,customdata:cd,x:nodeX,y:nodeY,pad:compacto?10:14,thickness:compacto?15:18,line:{color:'rgba(190,211,225,.28)',width:1},color:colors,
      hovertemplate:'<b>%{customdata[0]}</b><br>Actual: <b>%{customdata[1]}</b><br>Anterior: %{customdata[2]}<br>Variación: %{customdata[3]}<extra></extra>'},
    link:{source:sources,target:targets,value:flows,customdata:flowComparisons,color:flowColors,
      hovertemplate:'Actual: %{customdata[0]}<br>Anterior: %{customdata[1]}<br>Variación interanual: %{customdata[2]}<extra></extra>'}
  }],{...L0,height:height,margin:{l:10,r:10,t:8,b:8},font:{family:'Inter, ui-sans-serif, system-ui, sans-serif',size:compacto?11:12,color:'#FFFFFF'},hoverlabel:{bgcolor:'#FFFFFF',bordercolor:'#A100FF',font:{color:'#202020',size:12}}},cfg);
}
const spxPeriod=()=>{const b=document.querySelector('.spx-period button.on');return b?b.dataset.spxPeriod:'all';};
const spxFmt=(v,d=1)=>v===null||v===undefined||!Number.isFinite(Number(v))?'s/d':Number(v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const spxSigned=(v,d=1)=>v===null||v===undefined||!Number.isFinite(Number(v))?'s/d':(Number(v)>0?'+':'')+spxFmt(v,d)+'%';
const spxScale=()=>$('spxLogToggle')&&$('spxLogToggle').getAttribute('aria-pressed')==='true'?'log':'linear';
function renderSPX(){
 const err=$('spxError'),meta=SPX||{},m=meta.metrics||{};
 err.hidden=!meta.error;err.textContent=meta.error||'';
 $('spxSubtitle').textContent=meta.latest?'Último informe de FactSet: '+meta.latest:'Datos no disponibles';
 $('spxCoverage').textContent=meta.count?meta.count.toLocaleString('es-AR')+' observaciones · '+meta.from+'—'+meta.to:'';
 $('spxUpdated').textContent=meta.updated?'Última revisión: '+meta.updated:'';
 $('spxSummary').textContent='S&P '+spxFmt(m.price,0)+' · GPA esperada US$ '+spxFmt(m.eps,2)+' · Precio/ganancias '+spxFmt(m.pe,1)+'x · percentil histórico '+(m.pe_rank==null?'s/d':'P'+spxFmt(m.pe_rank,0));
 const revisions=meta.revisions||[],labels={30:'1 mes',90:'3 meses',180:'6 meses',365:'12 meses'};
 $('spxRevision').innerHTML='Revisión de la GPA esperada a 12 meses: '+revisions.map(r=>'<b>'+labels[r.days]+' '+spxSigned(r.change_pct,1)+'</b> ('+r.elapsed_days+' días)').join(' · ');
 if($('spxNotes'))$('spxNotes').innerHTML=meta.notes||'';
 if(meta.series&&meta.series.length)drawSPX(spxPeriod(),spxScale());
}
function drawSPX(period,scale){
 if(!SPX||!SPX.series||!SPX.series.length||typeof Plotly==='undefined')return;
 const rows=SPX.series,latest=new Date(rows[rows.length-1].date+'T00:00:00Z');
 const cutoff=period==='all'?null:new Date(latest);
 if(cutoff)cutoff.setUTCFullYear(cutoff.getUTCFullYear()-Number(period));
 const inPeriod=r=>!cutoff||new Date(r.date+'T00:00:00Z')>=cutoff;
 const shown=rows.filter(inPeriod),projection=(SPX.projection||[]).filter(inPeriod);
 if(!shown.length)return;
 const xStart=shown[0].date,xEnd=projection.length?projection[projection.length-1].date:rows[rows.length-1].date;
 const xRange=[xStart,xEnd],basePrice=Number(shown[0].price),baseEps=Number(shown[0].eps),last=shown[shown.length-1];
 const growthPrice=(Number(last.price)/basePrice-1)*100,growthEps=(Number(last.eps)/baseEps-1)*100;
 $('spxGrowthStats').textContent='Desde '+xStart+' · Precio '+spxSigned(growthPrice,1)+' · GPA esperada '+spxSigned(growthEps,1)+' · diferencia '+spxSigned(growthPrice-growthEps,1)+' p.p.';
 const priceIndex=shown.map(r=>Number(r.price)/basePrice*100),epsIndex=shown.map(r=>Number(r.eps)/baseEps*100);
 const priceProjection=projection.map(r=>Number(r.price)/basePrice*100),epsProjection=projection.map(r=>Number(r.eps)/baseEps*100);
 const font='Inter,system-ui,sans-serif',cfg={displayModeBar:false,responsive:true,scrollZoom:false,doubleClick:'reset'};
 Plotly.react('spxGrowth',[
  {x:shown.map(r=>r.date),y:priceIndex,customdata:priceIndex.map(v=>v-100),yaxis:'y',name:'Precio S&P 500',type:'scatter',mode:'lines',line:{color:'#A100FF',width:2.2},hovertemplate:'%{x|%d/%m/%Y}<br>Precio · base 100: %{y:.1f}<br>Crecimiento acumulado: %{customdata:.1f}%<extra></extra>'},
  {x:shown.map(r=>r.date),y:epsIndex,customdata:epsIndex.map(v=>v-100),yaxis:'y2',name:'GPA esperada a 12 meses',type:'scatter',mode:'lines',line:{color:'#FF50A0',width:2.2},hovertemplate:'%{x|%d/%m/%Y}<br>GPA esperada · base 100: %{y:.1f}<br>Crecimiento acumulado: %{customdata:.1f}%<extra></extra>'},
  {x:projection.map(r=>r.date),y:priceProjection,customdata:priceProjection.map(v=>v-100),yaxis:'y',name:'Precio proyectado',type:'scatter',mode:'lines',line:{color:'#A100FF',width:1.8,dash:'dot'},hovertemplate:'%{x|%d/%m/%Y}<br>Precio proyectado · base 100: %{y:.1f}<br>Crecimiento desde inicio: %{customdata:.1f}%<extra></extra>'},
  {x:projection.map(r=>r.date),y:epsProjection,customdata:epsProjection.map(v=>v-100),yaxis:'y2',name:'GPA esperada proyectada',type:'scatter',mode:'lines',line:{color:'#FF50A0',width:1.8,dash:'dot'},hovertemplate:'%{x|%d/%m/%Y}<br>GPA proyectada · base 100: %{y:.1f}<br>Crecimiento desde inicio: %{customdata:.1f}%<extra></extra>'}
 ],{
  paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{family:font,color:'#D8CEE1',size:11},
  margin:{l:62,r:66,t:30,b:34},showlegend:true,hovermode:'x unified',legend:{orientation:'h',x:0,y:1.13,font:{size:10,color:'#D8CEE1'}},
  xaxis:{type:'date',range:xRange,gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},hoverformat:'%d/%m/%Y',showgrid:true,automargin:true},
  yaxis:{type:scale,title:{text:'Precio · índice base 100',font:{size:10}},gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  yaxis2:{type:scale,title:{text:'GPA esperada · índice base 100',font:{size:10}},overlaying:'y',side:'right',showgrid:false,linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFF',size:11}},uirevision:'spx-growth-'+period+'-'+scale
 },cfg);

 const annual=SPX.annual_pairs||[],st=SPX.annual_stats||{},ax=annual.map(r=>Number(r.eps_pct)),ay=annual.map(r=>Number(r.price_pct));
 const minX=ax.length?Math.min(...ax):0,maxX=ax.length?Math.max(...ax):1,slope=Number(st.slope),intercept=Number(st.intercept);
 const fitX=ax.length&&Number.isFinite(slope)&&Number.isFinite(intercept)?[minX,maxX]:[],fitY=fitX.map(x=>intercept+slope*x);
 const ci=Number.isFinite(st.ci_low)&&Number.isFinite(st.ci_high)?' · IC95% r ['+spxFmt(st.ci_low,2)+'; '+spxFmt(st.ci_high,2)+']':'';
 $('spxAnnualStats').textContent='n = '+(st.n||ax.length).toLocaleString('es-AR')+' · r = '+spxFmt(st.r,2)+' · R² = '+(st.r2==null?'s/d':spxFmt(st.r2*100,1)+'%')+ci;
 Plotly.react('spxAnnualRelation',[
  {x:ax,y:ay,text:annual.map(r=>r.from+' → '+r.to),name:'Períodos anuales',type:'scatter',mode:'markers',marker:{color:'#FF50A0',size:8,opacity:.82,line:{color:'#F8E9FF',width:.7}},hovertemplate:'Período: %{text}<br>GPA esperada: %{x:.1f}%<br>Precio S&P 500: %{y:.1f}%<extra></extra>'},
  {x:fitX,y:fitY,name:'Regresión lineal',type:'scatter',mode:'lines',line:{color:'#A100FF',width:1.8,dash:'dash'},hoverinfo:'skip'}
 ],{
  paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{family:font,color:'#D8CEE1',size:10},
  margin:{l:57,r:10,t:6,b:45},showlegend:false,hovermode:'closest',
  xaxis:{title:{text:'GPA esperada · variación anual (%)',font:{size:10}},gridcolor:'#342B40',zeroline:true,zerolinecolor:'#78658A',tickfont:{size:10},automargin:true},
  yaxis:{title:{text:'S&P 500 · variación anual (%)',font:{size:10}},gridcolor:'#342B40',zeroline:true,zerolinecolor:'#78658A',tickfont:{size:10},automargin:true},
  hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFF',size:10}}
 },cfg);

 const band=shown.filter(r=>r.p10!==null&&r.p50!==null&&r.p90!==null),peStats=SPX.metrics||{},fmtPe=v=>v==null?'s/d':spxFmt(v,1)+'x';
 $('spxPeStats').textContent='Actual '+fmtPe(peStats.pe)+' · percentil histórico '+(peStats.pe_rank==null?'s/d':'P'+spxFmt(peStats.pe_rank,0))+' · P10/P50/P90 5a '+fmtPe(peStats.pe_p10)+' / '+fmtPe(peStats.pe_p50)+' / '+fmtPe(peStats.pe_p90)+' · 12 meses '+fmtPe(peStats.pe_12m);
 const peTraces=[
  {x:band.map(r=>r.date),y:band.map(r=>r.p90),name:'P90 móvil',type:'scatter',mode:'lines',line:{color:'#8B6AA3',width:1,dash:'dot'}},
  {x:band.map(r=>r.date),y:band.map(r=>r.p10),name:'P10 móvil',type:'scatter',mode:'lines',fill:'tonexty',fillcolor:'rgba(139,106,163,.12)',line:{color:'#8B6AA3',width:1,dash:'dot'}},
  {x:band.map(r=>r.date),y:band.map(r=>r.p50),name:'Mediana móvil',type:'scatter',mode:'lines',line:{color:'#FF50A0',width:1.3,dash:'dash'}},
  {x:shown.map(r=>r.date),y:shown.map(r=>r.pe),name:'Precio/ganancias',type:'scatter',mode:'lines',line:{color:'#C58AFF',width:2},hovertemplate:'%{x|%d/%m/%Y}<br>Precio/ganancias: %{y:.1f}x<extra></extra>'},
  {x:projection.map(r=>r.date),y:projection.map(r=>r.pe),name:'Precio/ganancias proyectado',type:'scatter',mode:'lines',line:{color:'#FF50A0',width:1.8,dash:'dot'},hovertemplate:'%{x|%d/%m/%Y}<br>Múltiplo proyectado: %{y:.1f}x<extra></extra>'}
 ];
 const rangePe=[shown[0].date,projection.length?projection[projection.length-1].date:shown[shown.length-1].date];
 Plotly.react('spxPe',peTraces,{
  paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{family:font,color:'#D8CEE1',size:11},margin:{l:55,r:12,t:5,b:33},
  showlegend:false,hovermode:'x unified',xaxis:{type:'date',range:rangePe,gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  yaxis:{type:'linear',ticksuffix:'x',title:{text:'Precio/ganancias',font:{size:10}},gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFF',size:11}}
 },cfg);

 const values=shown.map(r=>Number(r.pe)).filter(v=>Number.isFinite(v)&&v>0).sort((a,b)=>a-b);
 const quantile=q=>values.length?values[Math.min(values.length-1,Math.max(0,Math.ceil(q*values.length)-1))]:null;
 const p10=quantile(.10),p50=quantile(.50),p90=quantile(.90),shapes=[];
 for(const [value,label,color] of [[p10,'P10','#8B6AA3'],[p50,'Mediana','#FF50A0'],[p90,'P90','#8B6AA3'],[peStats.pe,'Actual','#A100FF'],[peStats.pe_12m,'12 meses','#FFFFFF']]){
  if(value!==null&&value!==undefined&&Number.isFinite(Number(value)))shapes.push({type:'line',xref:'x',yref:'paper',x0:Number(value),x1:Number(value),y0:0,y1:1,line:{color,dash:label==='Actual'?'solid':'dot',width:label==='Actual'?1.7:1}});
 }
 $('spxPeDistRange').textContent=shown[0].date+'—'+shown[shown.length-1].date;
 $('spxPeDistStats').textContent='Muestra '+values.length.toLocaleString('es-AR')+' · P10 '+fmtPe(p10)+' · mediana '+fmtPe(p50)+' · P90 '+fmtPe(p90);
 Plotly.react('spxPeDist',[{x:values,type:'histogram',name:'Precio/ganancias',marker:{color:'#A100FF'},nbinsx:28,hovertemplate:'Precio/ganancias: %{x:.1f}x<br>Frecuencia: %{y}<extra></extra>'}],{
  paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{family:font,color:'#D8CEE1',size:11},margin:{l:42,r:10,t:5,b:37},
  showlegend:false,hovermode:'closest',bargap:.08,xaxis:{title:{text:'Precio/ganancias (veces)',font:{size:10}},gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  yaxis:{title:{text:'Frecuencia',font:{size:10}},gridcolor:'#342B40',linecolor:'#5A4B67',tickfont:{size:10},automargin:true},
  shapes,hoverlabel:{bgcolor:'#21182B',bordercolor:'#C58AFF',font:{color:'#FFF',size:10}}
 },cfg);
}
document.querySelectorAll('[data-spx-period]').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('[data-spx-period]').forEach(x=>{x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b?'true':'false');});
 if(tab===6)drawSPX(b.dataset.spxPeriod,spxScale());
}));
$('spxLogToggle').addEventListener('click',()=>{
 const b=$('spxLogToggle'),on=b.getAttribute('aria-pressed')!=='true';
 b.setAttribute('aria-pressed',on?'true':'false');b.classList.toggle('on',on);b.textContent='Escala log: '+(on?'Sí':'No');
 if(tab===6)drawSPX(spxPeriod(),spxScale());
});
function resizeSPX(){['spxGrowth','spxAnnualRelation','spxPe','spxPeDist'].forEach(id=>{try{Plotly.Plots.resize(id)}catch(e){}});}
// El sonido sintetizado anterior fue retirado; se integrará una grabación real cuando el archivo original esté disponible.
$('nav1').onclick=()=>show(1);$('nav2').onclick=()=>show(2);$('nav3').onclick=()=>show(3);$('nav4').onclick=()=>show(4);$('nav5').onclick=()=>show(5);$('nav6').onclick=()=>show(6);
let resizeFrame=0;
window.addEventListener('resize',()=>{cancelAnimationFrame(resizeFrame);resizeFrame=requestAnimationFrame(()=>{
  ajustarAlturas();
  if(cmpOK&&tab===2)drawC();
  if(tab===1)render();
  if(tab===5&&BF&&!BF.err)renderBrkFinanzas();
  if(tab===6)resizeSPX();
});});

document.querySelector('.brand').addEventListener('click',()=>{if(location.pathname===RUTA_BASE)window.location.reload();else window.location.href=RUTA_BASE;});
// El desbloqueo silencioso y la reproducción audible se serializan sobre un solo Audio.
const sonidoInicio=new Audio('/InversionRacional/sounds/cash-register.mp3');
sonidoInicio.preload='auto';sonidoInicio.volume=.30;sonidoInicio.load();
let sonidoInicioEmitido=false,intentoSonidoInicio=false,sonidoInicioPendiente=false;
let sonidoInicioDesbloqueado=false,sonidoInicioDesbloqueando=false;
let sonidoInicioDesbloqueo=Promise.resolve(false);
function restaurarAudioInicio(volumen){
  sonidoInicio.muted=false;
  sonidoInicio.volume=volumen;
}
function desbloquearSonidoInicio(){
  if(sonidoInicioEmitido||sonidoInicioDesbloqueado||sonidoInicioDesbloqueando||sonidoInicioPendiente)return;
  sonidoInicioDesbloqueando=true;
  const volumen=sonidoInicio.volume;
  try{
    sonidoInicio.pause();
    sonidoInicio.currentTime=0;
    sonidoInicio.muted=true;
    sonidoInicioDesbloqueo=Promise.resolve(sonidoInicio.play()).then(()=>{
      sonidoInicio.pause();
      sonidoInicio.currentTime=0;
      restaurarAudioInicio(volumen);
      sonidoInicioDesbloqueado=true;
      return true;
    }).catch(()=>{
      restaurarAudioInicio(volumen);
      return false;
    }).finally(()=>{sonidoInicioDesbloqueando=false;});
  }catch(e){
    restaurarAudioInicio(volumen);
    sonidoInicioDesbloqueando=false;
    sonidoInicioDesbloqueo=Promise.resolve(false);
  }
}
function reproducirSonidoInicio(){
  if(sonidoInicioEmitido||intentoSonidoInicio)return;
  intentoSonidoInicio=true;
  const iniciarDesdeCero=()=>{
    try{
      sonidoInicio.pause();
      sonidoInicio.muted=false;
      sonidoInicio.volume=.30;
      sonidoInicio.currentTime=0;
      Promise.resolve(sonidoInicio.play()).then(()=>{
        sonidoInicioEmitido=true;
        sonidoInicioPendiente=false;
      }).catch(()=>{
        sonidoInicioPendiente=true;
      }).finally(()=>{intentoSonidoInicio=false;});
    }catch(e){
      sonidoInicioPendiente=true;
      intentoSonidoInicio=false;
    }
  };
  // Si el primer clic está terminando el desbloqueo mudo, esperar a que pause
  // y reinicie el audio antes de iniciar la reproducción audible.
  if(sonidoInicioDesbloqueando){
    sonidoInicioDesbloqueo.then(iniciarDesdeCero,iniciarDesdeCero);
  }else{
    iniciarDesdeCero();
  }
}
function gestionarGestoSonidoInicio(){
  if(sonidoInicioEmitido||intentoSonidoInicio)return;
  if(sonidoInicioPendiente)reproducirSonidoInicio();
  else desbloquearSonidoInicio();
}
window.addEventListener('pointerdown',gestionarGestoSonidoInicio,{passive:true});
window.addEventListener('keydown',gestionarGestoSonidoInicio);
let finSplash=document.getElementById('finSplash');
let finSplashPausado=false,finSplashCerrado=false,finSplashUltimoTick=0,finSplashFrame=0;
const palabrasCitaInicio=(CITA_BUFFETT_ACTUAL?.text||'').trim().split(/\s+/).filter(Boolean).length;
const finSplashDuracion=Math.max(12000,Math.min(24000,Math.round(palabrasCitaInicio/3.3*1000)+6500));
let finSplashRestante=finSplashDuracion;
function pintarCuentaInicio(){
  const segundos=Math.ceil(finSplashRestante/1000);
  const numero=document.getElementById('finSplashSeconds');
  const arco=document.getElementById('finSplashCount');
  const pausa=document.getElementById('finSplashPause');
  const etiqueta=document.getElementById('finSplashPauseLabel');
  if(numero)numero.textContent=String(Math.max(0,segundos));
  if(arco)arco.style.setProperty('--progress',Math.max(0,Math.min(100,finSplashRestante/finSplashDuracion*100))+'%');
  if(etiqueta)etiqueta.textContent=finSplashPausado?'Reanudar lectura':'Pausar lectura';
  if(pausa)pausa.setAttribute('aria-label',finSplashPausado?'Reanudar cuenta regresiva':'Pausar cuenta regresiva');
}
function cerrarBienvenida(){
  if(finSplashCerrado)return;
  finSplashCerrado=true;
  if(finSplashFrame)cancelAnimationFrame(finSplashFrame);
  finSplashPausado=true;
  pintarCuentaInicio();
  reproducirSonidoInicio();
  const nav=document.querySelector('.nav'),paginas=document.querySelector('.pages');
  if(nav)nav.removeAttribute('inert');
  if(paginas)paginas.removeAttribute('inert');
  const pestanaActiva=document.querySelector('.nav [aria-selected="true"]');
  if(pestanaActiva)pestanaActiva.focus({preventScroll:true});
  if(finSplash)finSplash.classList.add('is-hidden');
  window.setTimeout(()=>{if(finSplash&&finSplash.parentNode)finSplash.remove();finSplash=null;},430);
}
function avanzarCuentaInicio(ahora){
  if(finSplashCerrado||finSplashPausado)return;
  if(finSplashUltimoTick)finSplashRestante-=Math.min(250,ahora-finSplashUltimoTick);
  finSplashUltimoTick=ahora;
  if(finSplashRestante<=0){finSplashRestante=0;pintarCuentaInicio();cerrarBienvenida();return;}
  pintarCuentaInicio();
  finSplashFrame=requestAnimationFrame(avanzarCuentaInicio);
}
function iniciarCuentaInicio(){
  finSplashUltimoTick=0;
  finSplashFrame=requestAnimationFrame(avanzarCuentaInicio);
}
const finSplashPause=document.getElementById('finSplashPause');
if(finSplashPause)finSplashPause.addEventListener('click',()=>{
  if(finSplashCerrado)return;
  finSplashPausado=!finSplashPausado;
  finSplashUltimoTick=0;
  pintarCuentaInicio();
  const estado=document.getElementById('finSplashStatus');
  if(estado)estado.textContent=finSplashPausado?'Lectura pausada. Reanudá cuando quieras.':'La página ingresará automáticamente al terminar la cuenta regresiva.';
  if(!finSplashPausado)iniciarCuentaInicio();
  else if(finSplashFrame)cancelAnimationFrame(finSplashFrame);
});
const finSplashEnter=document.getElementById('finSplashEnter');
if(finSplashEnter)finSplashEnter.addEventListener('click',cerrarBienvenida);
pintarCuentaInicio();
window.setTimeout(iniciarCuentaInicio,180);
function actualizarAntiguedad(){
  const partes=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Argentina/Buenos_Aires',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const p=Object.fromEntries(partes.map(x=>[x.type,x.value]));
  const hoy=Date.UTC(Number(p.year),Number(p.month)-1,Number(p.day));
  document.querySelectorAll('[data-age][data-date]').forEach(el=>{
    const [y,m,d]=el.dataset.date.split('-').map(Number);
    const dias=Math.max(0,Math.floor((hoy-Date.UTC(y,m-1,d))/864e5));
    const umbral=Number(el.dataset.threshold||0);
    el.textContent='· '+dias+' d'+(umbral&&dias>umbral?': verificar':'');
    el.classList.toggle('w',!!umbral&&dias>umbral);
  });
}
actualizarAntiguedad();
sync();marcarPreset(presetActivo,false);show(rutaNumero(),false);
})();
</script>
'''


CACHE_DATOS = os.path.join("data", "ultima_publicacion.json")

def _inner_html(nodo):
    from lxml import etree
    partes = [escape(nodo.text or "")]
    for hijo in nodo:
        partes.append(etree.tostring(hijo, encoding="unicode", method="html"))
        if hijo.tail:
            partes.append(escape(hijo.tail))
    return "".join(partes)

def _contenido_despues_del_titulo(nodo):
    from lxml import etree
    partes = []
    titulo = nodo.find("h4")
    if nodo.text:
        partes.append(escape(nodo.text))
    for hijo in nodo:
        if hijo is not titulo:
            partes.append(etree.tostring(hijo, encoding="unicode", method="html"))
        if hijo.tail:
            partes.append(escape(hijo.tail))
    return "".join(partes)

def extraer_cache_pagina(ruta="docs/index.html"):
    if not os.path.exists(ruta):
        raise RuntimeError("No existe una página publicada desde la cual iniciar el caché de datos.")
    with open(ruta, encoding="utf-8") as archivo:
        fuente = archivo.read()
    decodificador = json.JSONDecoder()

    def objeto(nombre, marcador, siguiente):
        inicio = fuente.find(marcador)
        if inicio < 0:
            raise RuntimeError(f"No se encontró el bloque {nombre} en la página publicada.")
        inicio += len(marcador)
        valor, fin = decodificador.raw_decode(fuente[inicio:])
        resto = fuente[inicio + fin:].lstrip()
        if not resto.startswith(siguiente):
            raise RuntimeError(f"El bloque {nombre} de la página no tiene el cierre esperado.")
        return valor

    D = objeto("D", "const D=", ",M=")
    meta = objeto("M", ",M=", ",PX=")
    PX = objeto("PX", ",PX=", ",BF=")
    tiene_spx = ",SPX=" in fuente
    BRK_FIN = objeto("BF", ",BF=", ",SPX=" if tiene_spx else ",$=")
    SPX = objeto("SPX", ",SPX=", ",CITAS_BUFFETT=" if ",CITAS_BUFFETT=" in fuente[fuente.find(",SPX="):] else ",$=") if tiene_spx else {}
    if not isinstance(D, dict) or not all(k in D for k in ("t", "s", "q", "b")):
        raise RuntimeError("La página publicada no contiene una cartera válida.")
    if not isinstance(meta, dict) or not isinstance(PX, dict) or not isinstance(BRK_FIN, dict):
        raise RuntimeError("La página publicada tiene datos embebidos incompletos.")

    from lxml import html as lxml_html
    doc = lxml_html.fromstring(fuente)
    p3, p4 = doc.get_element_by_id("p3"), doc.get_element_by_id("p4")
    bloques = p3.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " mt ")]')

    def bloque_numero(numero):
        # Admite títulos actuales con cero inicial (02) y la estructura previa sin él (2).
        for nodo in bloques:
            titulos = nodo.xpath("./h4")
            if not titulos:
                continue
            m = re.match(r"\\s*0*(\\d+)\\s*[·.-]", titulos[0].text_content())
            if m and int(m.group(1)) == numero:
                return nodo
        return None

    def bloque(prefijo):
        for nodo in bloques:
            titulos = nodo.xpath("./h4")
            if titulos and titulos[0].text_content().strip().startswith(prefijo):
                return nodo
        raise RuntimeError(f"No se encontró en la página publicada la sección «{prefijo}».")

    bloque_fuentes = bloque_numero(2) or bloque("2 · Fuentes y fechas")
    tabla_fechas = bloque_fuentes.xpath("./table")
    if not tabla_fechas:
        raise RuntimeError("La página publicada no contiene la tabla de fechas.")

    # Estructura actual: 03 = comparativa; 04 = GPA forward y controles.
    bloque_comparativa = bloque_numero(3)
    bloque_controles = bloque_numero(4)
    if bloque_comparativa is not None and bloque_controles is not None:
        from lxml import etree
        listas_control = bloque_controles.xpath("./ul")
        if len(listas_control) < 2:
            raise RuntimeError("La metodología publicada no contiene los dos bloques de criterios y salvedades.")
        criterios = etree.tostring(listas_control[0], encoding="unicode", method="html")
        salvedades = etree.tostring(listas_control[1], encoding="unicode", method="html")
        comparativa = _contenido_despues_del_titulo(bloque_comparativa)
    else:
        # Compatibilidad con páginas anteriores que separaban criterios y comparativa.
        criterios = _contenido_despues_del_titulo(bloque("3 · Criterios de cálculo"))
        salvedades = _contenido_despues_del_titulo(bloque("4 · Controles y salvedades"))
        comparativa = _contenido_despues_del_titulo(bloque("5 · Comparativa cuantitativa"))
    directorio = p4.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " sb ")]')
    titulos_privados = p4.xpath('.//*[@id="privadosTitle"]')
    if not directorio or not titulos_privados:
        raise RuntimeError("La página publicada no contiene el directorio de subsidiarias.")
    return {
        "schema": 1, "D": D, "meta": meta, "PX": PX, "BRK_FIN": BRK_FIN, "SPX": SPX,
        "fechas": _inner_html(tabla_fechas[0]), "criterios": criterios,
        "salvedades": salvedades, "comparativa": comparativa,
        "subs": _inner_html(directorio[0]),
        "titulo_privados": titulos_privados[0].text_content().strip(),
    }

def guardar_cache(payload):
    os.makedirs(os.path.dirname(CACHE_DATOS), exist_ok=True)
    temporal = CACHE_DATOS + ".tmp"
    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(payload, archivo, ensure_ascii=False, separators=(",", ":"))
    os.replace(temporal, CACHE_DATOS)

def leer_cache():
    if os.path.exists(CACHE_DATOS):
        with open(CACHE_DATOS, encoding="utf-8") as archivo:
            payload = json.load(archivo)
        if payload.get("schema") != 1 or not all(k in payload for k in (
            "D", "meta", "PX", "BRK_FIN", "fechas", "criterios", "salvedades", "comparativa", "subs", "titulo_privados"
        )):
            raise RuntimeError("El caché de datos existe pero su estructura no es válida; no se sobrescribió.")
        return payload
    payload = extraer_cache_pagina()
    guardar_cache(payload)
    return payload

SP500_CSV = os.path.join("data", "sp500_forward_eps_full.csv")
SP500_CHECKS = os.path.join("data", "sp500_dias_chequeados.csv")
SP500_BASE_URL = "https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
SP500_COLUMNS = [
    "fecha", "sp500_price", "forward_pe", "sp500_fwd_eps", "target_price_12m",
    "ret_12m_price_pct", "g_cy0", "g_cy1", "price_source", "target_source",
    "target_return_gap_pp", "deep_parse", "url",
]
SP500_MESES = "January|February|March|April|May|June|July|August|September|October|November|December"
SP500_NUM = r"[\d,]+(?:\.\d+)?"

def _parsear_informe_sp500(pdf_bytes, url_date):
    import pdfplumber

    fecha_rx = re.compile(rf"\b({SP500_MESES}) (\d{{1,2}}), (\d{{4}})")
    pe_rx = re.compile(
        rf"forward\s*12[\s-]*month\s*P/E\s*ratio\s*for\s*the\s*S&P\s*500(?:\s*index)?\s*is\s*({SP500_NUM})",
        re.I,
    )
    target_rx = re.compile(
        rf"bottom-up\s*target\s*price\s*for\s*the\s*S&P\s*500(?:\s*index)?\s*is\s*\$?({SP500_NUM})"
        rf"\s*,?\s*([\d,]+(?:\.\d+)?)%\s*(above|below)\s*(?:the\s*)?(?:closing\s*)?price\s*of\s*\$?({SP500_NUM})",
        re.I,
    )
    target_only_rx = re.compile(
        rf"bottom-up\s*target\s*price\s*for\s*the\s*S&P\s*500(?:\s*index)?\s*is\s*\$?({SP500_NUM})",
        re.I,
    )
    close_rx = [
        re.compile(rf"closing\s*price\s*of\s*\$?({SP500_NUM})", re.I),
        re.compile(rf"S&P\s*500(?:\s*index)?\s*(?:closed|close[d]?)\s*(?:at|on)\s*\$?({SP500_NUM})", re.I),
        re.compile(rf"S&P\s*500(?:\s*index)?\s*(?:was|stood\s*at)\s*\$?({SP500_NUM})", re.I),
    ]
    growth_rx = re.compile(
        r"For\s*CY\s*(\d{4}),?\s*analysts\s*are\s*(?:projecting|predicting|calling\s*for)[^%]{0,80}?earnings\s*growth\s*of\s*(-?\d+(?:\.\d+)?)%",
        re.I,
    )
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        text = " ".join(page.extract_text() or "" for page in pdf.pages)
    text = re.sub(r"\s+", " ", text)
    match_pe = pe_rx.search(text)
    if not match_pe:
        return None
    match_date = fecha_rx.search(text)
    if match_date:
        try:
            report_date = datetime.strptime(" ".join(match_date.groups()), "%B %d %Y").date()
        except ValueError:
            report_date = url_date
    else:
        report_date = url_date
    if abs((report_date - url_date).days) > 6:
        report_date = url_date
    pe = float(match_pe.group(1).replace(",", ""))
    if not np.isfinite(pe) or pe <= 0:
        return None
    price = target = stated_return = None
    price_source = target_source = ""
    match_target = target_rx.search(text)
    if match_target:
        target = float(match_target.group(1).replace(",", ""))
        stated_return = float(match_target.group(2).replace(",", ""))
        if match_target.group(3).lower() == "below":
            stated_return = -stated_return
        price = float(match_target.group(4).replace(",", ""))
        price_source, target_source = "target_sentence_close", "target_sentence"
    else:
        match_only = target_only_rx.search(text)
        if match_only:
            target = float(match_only.group(1).replace(",", ""))
            target_source = "target_only"
        for close_pattern in close_rx:
            close = close_pattern.search(text)
            if close:
                price = float(close.group(1).replace(",", ""))
                price_source = "closing_price"
                break
        if target is not None and price is not None:
            stated_return = (target / price - 1) * 100
    if price is None and target is not None:
        anchor = text.lower().find("bottom-up target price for the s&p 500")
        context = text[anchor:anchor + 700] if anchor >= 0 else ""
        percent = re.search(rf"({SP500_NUM})%\s*(above|below).*?closing\s*price", context, re.I)
        if percent:
            amount = float(percent.group(1).replace(",", ""))
            price = target / (1 + amount / 100) if percent.group(2).lower() == "above" else target / (1 - amount / 100)
            stated_return = amount if percent.group(2).lower() == "above" else -amount
            price_source, target_source = "derived_target_pct", "target_sentence_derived"
    if price is None:
        anchors = []
        target_anchor = text.lower().find("bottom-up target price for the s&p 500")
        pe_anchor = text.lower().find("forward 12-month p/e ratio")
        if target_anchor >= 0:
            anchors.append(text[target_anchor:target_anchor + 900])
        if pe_anchor >= 0:
            anchors.append(text[pe_anchor:pe_anchor + 1400])
        for context in anchors:
            close = next((match for pattern in close_rx if (match := pattern.search(context))), None)
            if close:
                price = float(close.group(1).replace(",", ""))
                price_source = "local_context_close"
                break
    if price is None or not np.isfinite(price) or price <= 0:
        return None
    if target is not None and abs(price / target - 1) < 0.0005:
        if stated_return is not None and abs(stated_return) > 0.5:
            price = target / (1 + stated_return / 100)
            price_source = "derived_target_pct"
        else:
            return None
    growth = {int(year): float(value) for year, value in growth_rx.findall(text)}
    calc_return = (target / price - 1) * 100 if target is not None else None
    return {
        "fecha": report_date.isoformat(),
        "sp500_price": price,
        "forward_pe": pe,
        "sp500_fwd_eps": round(price / pe, 2),
        "target_price_12m": target,
        "ret_12m_price_pct": round(stated_return, 1) if stated_return is not None else None,
        "g_cy0": growth.get(report_date.year),
        "g_cy1": growth.get(report_date.year + 1),
        "price_source": price_source,
        "target_source": target_source,
        "target_return_gap_pp": round(calc_return - stated_return, 2) if calc_return is not None and stated_return is not None else None,
        "deep_parse": True,
    }

def actualizar_informes_sp500():
    if not os.path.isfile(SP500_CSV):
        return "No se encontró el histórico versionado de FactSet."
    raw = pd.read_csv(SP500_CSV)
    if "fecha" not in raw or raw.empty:
        raise RuntimeError("El histórico de FactSet no contiene fechas.")
    latest = pd.to_datetime(raw["fecha"], errors="coerce").max()
    if pd.isna(latest):
        raise RuntimeError("No hay fechas válidas en el histórico de FactSet.")
    hoy = AHORA.date()
    inicio = max(latest.date() + timedelta(days=1), hoy - timedelta(days=14))
    if os.path.isfile(SP500_CHECKS):
        checks = pd.read_csv(SP500_CHECKS, dtype={"dia": "object", "sufijo": "object"})
    else:
        checks = pd.DataFrame(columns=["dia", "sufijo", "status", "parser_v"])
    for column, default in (("dia", ""), ("sufijo", ""), ("status", ""), ("parser_v", "v6")):
        if column not in checks:
            checks[column] = default
    checks["dia"] = pd.to_datetime(checks["dia"], errors="coerce")
    checks = checks.dropna(subset=["dia"])
    checks["sufijo"] = checks["sufijo"].fillna("").astype(str)
    checks["status"] = checks["status"].fillna("").astype(str)
    prior = {
        (row.dia.date(), str(row.sufijo or "")): str(row.status or "")
        for row in checks.itertuples()
    }
    session = requests.Session()
    session.headers.update({
        "User-Agent": UA,
        "Referer": "https://www.factset.com/earningsinsight",
    })
    new_rows, new_checks, warnings_sp500 = [], [], []
    for day in pd.date_range(inicio, hoy, freq="D"):
        day = day.date()
        status = prior.get((day, ""))
        if status in ("ok", "sin_match"):
            continue
        if status == "404" and (hoy - day).days > 3:
            continue
        url = SP500_BASE_URL.format(day.strftime("%m%d%y"))
        try:
            response = session.get(url, timeout=(8, 25))
        except requests.RequestException as exc:
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": "error", "parser_v": "v6"})
            warnings_sp500.append(f"Error de red FactSet {day:%d/%m/%Y}: {type(exc).__name__}: {exc}")
            continue
        if response.status_code == 404:
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": "404", "parser_v": "v6"})
            continue
        if response.status_code != 200 or not response.content:
            status = f"http_{response.status_code}" if response.status_code != 200 else "empty"
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": status, "parser_v": "v6"})
            warnings_sp500.append(f"FactSet devolvió HTTP {response.status_code} para {day:%d/%m/%Y}; se reintentará en la próxima ejecución.")
            continue
        try:
            row = _parsear_informe_sp500(response.content, day)
        except Exception as exc:
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": "parser_error", "parser_v": "v6"})
            warnings_sp500.append(f"No se pudo procesar el PDF FactSet {day:%d/%m/%Y}: {type(exc).__name__}: {exc}")
            continue
        if row is None:
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": "sin_match", "parser_v": "v6"})
            warnings_sp500.append(f"PDF FactSet no reconocido para {day:%d/%m/%Y}")
        else:
            row["url"] = url
            new_rows.append(row)
            new_checks.append({"dia": day.isoformat(), "sufijo": "", "status": "ok", "parser_v": "v6"})
    if new_rows:
        raw = pd.concat([raw, pd.DataFrame(new_rows)], ignore_index=True)
        temporary = SP500_CSV + ".tmp"
        raw.to_csv(temporary, index=False)
        os.replace(temporary, SP500_CSV)
    if new_checks:
        checks = pd.concat([checks, pd.DataFrame(new_checks)], ignore_index=True)
        checks = checks.drop_duplicates(["dia", "sufijo"], keep="last")
        temporary = SP500_CHECKS + ".tmp"
        checks.to_csv(temporary, index=False)
        os.replace(temporary, SP500_CHECKS)
    return "; ".join(warnings_sp500) or None

def _numero_sp500(value, digits=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number):
        return None
    return round(number, digits) if digits is not None else number


def variaciones_semanales_sp500(weekly):
    """Variaciones t vs. t-1 de informes FactSet en semanas consecutivas; nunca interpola."""
    if weekly.empty or len(weekly) < 2:
        return []
    ordered = weekly.sort_values(["wk_end", "fecha"], kind="stable").reset_index(drop=True)
    dates = pd.to_datetime(ordered["fecha"], errors="coerce")
    weeks = pd.to_datetime(ordered["wk_end"], errors="coerce")
    prices = pd.to_numeric(ordered["price_clean"], errors="coerce").to_numpy(dtype=float)
    eps = pd.to_numeric(ordered["eps"], errors="coerce").to_numpy(dtype=float)
    changes = []
    for i in range(1, len(ordered)):
        if pd.isna(weeks.iloc[i]) or pd.isna(weeks.iloc[i - 1]):
            continue
        if (weeks.iloc[i] - weeks.iloc[i - 1]).days != 7:
            continue
        p0, p1, e0, e1 = prices[i - 1], prices[i], eps[i - 1], eps[i]
        if not all(np.isfinite(v) and v > 0 for v in (p0, p1, e0, e1)):
            continue
        changes.append({
            "date": dates.iloc[i].strftime("%Y-%m-%d"),
            "price_pct": round((p1 / p0 - 1) * 100, 4),
            "eps_pct": round((e1 / e0 - 1) * 100, 4),
        })
    return changes


def ultimo_dia_chequeado_sp500():
    if not os.path.isfile(SP500_CHECKS):
        return None
    try:
        raw_dates = pd.read_csv(SP500_CHECKS, usecols=["dia"], dtype={"dia": "string"})["dia"]
        # El histórico puede mezclar fechas ISO con y sin hora; se normaliza antes de parsear.
        dates = pd.to_datetime(raw_dates.str.slice(0, 10), format="%Y-%m-%d", errors="coerce").dropna()
    except (OSError, ValueError, KeyError, pd.errors.ParserError):
        return None
    return dates.max().strftime("%d/%m/%y") if len(dates) else None


def estadistica_correlacion_sp500(x, y):
    """Pearson, R² y regresión lineal sobre pares válidos; IC de Fisher orientativo."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    valido = np.isfinite(x) & np.isfinite(y)
    x, y = x[valido], y[valido]
    n = len(x)
    if n < 3 or np.std(x) <= 0 or np.std(y) <= 0:
        return {"n": n, "r": None, "r2": None, "slope": None, "intercept": None, "ci_low": None, "ci_high": None}
    r = float(np.corrcoef(x, y)[0, 1])
    slope = float(np.cov(x, y, ddof=0)[0, 1] / np.var(x))
    intercept = float(np.mean(y) - slope * np.mean(x))
    if n > 3:
        z = np.arctanh(np.clip(r, -0.999999, 0.999999))
        error = 1 / np.sqrt(n - 3)
        ci_low, ci_high = float(np.tanh(z - 1.96 * error)), float(np.tanh(z + 1.96 * error))
    else:
        ci_low = ci_high = None
    return {"n": n, "r": r, "r2": r * r, "slope": slope, "intercept": intercept, "ci_low": ci_low, "ci_high": ci_high}


def pares_anuales_no_superpuestos_sp500(weekly, tolerancia_dias=14):
    """Cambios interanuales en tramos consecutivos no superpuestos."""
    if weekly.empty or len(weekly) < 2:
        return []
    ordered = weekly.sort_values("fecha").reset_index(drop=True)
    dates = pd.DatetimeIndex(ordered["fecha"])
    prices = pd.to_numeric(ordered["price_clean"], errors="coerce").to_numpy(dtype=float)
    eps = pd.to_numeric(ordered["eps"], errors="coerce").to_numpy(dtype=float)
    total_years = (dates[-1] - dates[0]).days / 365.2425
    previous, pairs = 0, []
    for year in range(1, int(total_years) + 1):
        target = dates[0] + pd.Timedelta(days=round(year * 365.2425))
        first = previous + 1
        if first >= len(dates):
            break
        distances = np.abs((dates[first:] - target).days.to_numpy())
        offset = int(np.argmin(distances))
        index = first + offset
        if distances[offset] > tolerancia_dias:
            continue
        days = int((dates[index] - dates[previous]).days)
        if 350 <= days <= 380:
            p0, p1, e0, e1 = prices[previous], prices[index], eps[previous], eps[index]
            if all(np.isfinite(v) and v > 0 for v in (p0, p1, e0, e1)):
                pairs.append({"from": dates[previous].strftime("%Y-%m-%d"),
                              "to": dates[index].strftime("%Y-%m-%d"), "days": days,
                              "price_pct": round((p1 / p0 - 1) * 100, 4),
                              "eps_pct": round((e1 / e0 - 1) * 100, 4)})
        previous = index
    return pairs


def procesar_datos_sp500(update_error=None):
    if not os.path.isfile(SP500_CSV):
        return {"error": "No se encontró data/sp500_forward_eps_full.csv.", "metrics": {}, "series": []}
    df = pd.read_csv(SP500_CSV)
    missing = set(SP500_COLUMNS).difference(df.columns)
    if missing:
        raise RuntimeError("El histórico de FactSet no contiene las columnas: " + ", ".join(sorted(missing)))
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce").dt.normalize()
    numeric = ["sp500_price", "forward_pe", "target_price_12m", "ret_12m_price_pct", "g_cy0", "g_cy1", "target_return_gap_pp"]
    for column in numeric:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.dropna(subset=["fecha"]).copy()
    bad_price = (
        df["target_price_12m"].notna()
        & df["sp500_price"].notna()
        & df["ret_12m_price_pct"].notna()
        & ((df["sp500_price"] / df["target_price_12m"] - 1).abs() < 0.0005)
        & (df["ret_12m_price_pct"].abs() > 0.5)
    )
    df.loc[bad_price, "sp500_price"] = df.loc[bad_price, "target_price_12m"] / (1 + df.loc[bad_price, "ret_12m_price_pct"] / 100)
    df["eps"] = df["sp500_price"] / df["forward_pe"]
    implied_return = (df["target_price_12m"] / df["sp500_price"] - 1) * 100
    df["consistent"] = ((implied_return - df["ret_12m_price_pct"]).abs() <= 0.35).fillna(False).astype(int)
    df["completeness"] = df[["sp500_price", "forward_pe", "target_price_12m", "g_cy1"]].notna().sum(axis=1)
    revision = df["url"].astype(str).str.extract(r"_\d{6}([AB]?)\.pdf")[0].fillna("")
    df["revision"] = revision.map({"": 0, "A": 1, "B": 2}).fillna(0)
    df = df.sort_values(["fecha", "consistent", "completeness", "revision"], ascending=[True, False, False, False])
    df = df.drop_duplicates("fecha", keep="first").sort_values("fecha").reset_index(drop=True)
    implied_return = (df["target_price_12m"] / df["sp500_price"] - 1) * 100
    df["verified"] = ((implied_return - df["ret_12m_price_pct"]).abs() <= 0.35).fillna(False)
    implied_eps = df["sp500_price"] / df["forward_pe"]
    verified_eps = implied_eps.where(df["verified"])
    clean_price = df["sp500_price"].copy()
    for index in range(len(df)):
        if bool(df.at[index, "verified"]) or not np.isfinite(implied_eps.iloc[index]):
            continue
        neighbors = pd.concat([verified_eps.iloc[max(0, index - 3):index], verified_eps.iloc[index + 1:index + 4]]).dropna()
        if len(neighbors) >= 2 and abs(np.log(implied_eps.iloc[index] / neighbors.median())) > 0.12:
            clean_price.iloc[index] = np.nan
    df["price_clean"] = clean_price
    df.loc[(df["forward_pe"] <= 0) | (df["forward_pe"] > 100), "forward_pe"] = np.nan
    df["eps"] = df["price_clean"] / df["forward_pe"]
    df["ret_clean"] = df["ret_12m_price_pct"].where(
        df["ret_12m_price_pct"].notna() & df["price_clean"].notna(),
        (df["target_price_12m"] / df["price_clean"] - 1) * 100,
    )
    df.loc[df["price_clean"].isna(), ["eps", "ret_clean"]] = np.nan
    df = df.replace([np.inf, -np.inf], np.nan)
    df.loc[(df["sp500_price"] <= 0) | (df["price_clean"] <= 0), ["sp500_price", "price_clean"]] = np.nan
    df["wk_end"] = df["fecha"].dt.to_period("W-FRI").dt.end_time.dt.normalize()
    weekly = (
        df.dropna(subset=["price_clean", "forward_pe"])
        .sort_values(["wk_end", "fecha"])
        .drop_duplicates("wk_end", keep="last")
        .sort_values("fecha")
        .reset_index(drop=True)
    )
    if weekly.empty:
        return {"error": "No hay observaciones semanales válidas de FactSet.", "metrics": {}, "series": []}
    dates = pd.DatetimeIndex(weekly["fecha"])
    prices = weekly["price_clean"].to_numpy(dtype=float)
    eps = weekly["eps"].to_numpy(dtype=float)
    pes = weekly["forward_pe"].to_numpy(dtype=float)
    forecast = weekly["ret_clean"].to_numpy(dtype=float)
    target = weekly["target_price_12m"].to_numpy(dtype=float)
    back = dates.get_indexer(dates - pd.DateOffset(months=12), method="nearest", tolerance=pd.Timedelta(days=7))
    pairs = []
    for index, base in enumerate(back):
        if base < 0 or not np.isfinite(forecast[base]) or not np.isfinite(prices[index]) or not np.isfinite(prices[base]):
            continue
        pairs.append({
            "date": dates[index].strftime("%Y-%m-%d"),
            "actual": (prices[index] / prices[base] - 1) * 100,
            "forecast": forecast[base],
        })
    series = []
    for index, row in weekly.iterrows():
        start = dates[index] - pd.Timedelta(days=1826)
        sample = pes[(dates > start) & (dates <= dates[index])]
        p10 = float(np.quantile(sample, 0.10)) if len(sample) >= 52 else None
        p50 = float(np.quantile(sample, 0.50)) if len(sample) >= 52 else None
        p90 = float(np.quantile(sample, 0.90)) if len(sample) >= 52 else None
        series.append({
            "date": dates[index].strftime("%Y-%m-%d"),
            "price": _numero_sp500(prices[index], 2),
            "eps": _numero_sp500(eps[index], 2),
            "pe": _numero_sp500(pes[index], 2),
            "p10": _numero_sp500(p10, 2),
            "p50": _numero_sp500(p50, 2),
            "p90": _numero_sp500(p90, 2),
        })
    latest_date = dates[-1]
    latest_row = weekly.iloc[-1]
    current_price, current_eps, current_pe = prices[-1], eps[-1], pes[-1]
    pe_window = pes[np.isfinite(pes)]
    pe_window_5y = pes[dates > latest_date - pd.Timedelta(days=1826)]
    pe_rank = float(np.mean(pe_window <= current_pe) * 100) if len(pe_window) else None
    pe_p10 = float(np.quantile(pe_window_5y, 0.10)) if len(pe_window_5y) >= 52 else None
    pe_p50 = float(np.quantile(pe_window_5y, 0.50)) if len(pe_window_5y) >= 52 else None
    pe_p90 = float(np.quantile(pe_window_5y, 0.90)) if len(pe_window_5y) >= 52 else None
    recent_targets = weekly.dropna(subset=["target_price_12m"])
    if len(recent_targets) and (latest_date - recent_targets.iloc[-1]["fecha"]).days <= 21:
        target_now = float(recent_targets.iloc[-1]["target_price_12m"])
    else:
        target_now = None
    target_return = (target_now / current_price - 1) * 100 if target_now else None
    latest_growth = pd.to_numeric(pd.Series([latest_row["g_cy1"]]), errors="coerce").iloc[0]
    growth_missing = pd.isna(latest_growth)
    g1 = float(latest_growth) if not growth_missing else None
    if g1 is None:
        g1 = (current_eps / eps[-53] - 1) * 100 if len(eps) > 53 else 0.0
    weight = (pd.Timestamp(year=latest_date.year, month=12, day=31) - latest_date).days / 365
    rate_cy1 = 1 + g1 / 100
    rate_cy2 = rate_cy1  # FactSet no publica CY+2; se mantiene el crecimiento de CY+1.
    eps_factor = rate_cy1 * (weight + (1 - weight) * rate_cy2) / (weight + (1 - weight) * rate_cy1)
    eps_future = current_eps * eps_factor
    projection = []
    if target_now:
        end = latest_date + pd.DateOffset(months=12)
        for step in range(13):
            point = latest_date + (end - latest_date) * (step / 12)
            fraction = step / 12
            projected_price = np.exp(np.log(current_price) + fraction * (np.log(target_now) - np.log(current_price)))
            projected_eps = np.exp(np.log(current_eps) + fraction * np.log(eps_factor))
            projection.append({
                "date": point.strftime("%Y-%m-%d"),
                "price": _numero_sp500(projected_price, 2),
                "eps": _numero_sp500(projected_eps, 2),
                "pe": _numero_sp500(projected_price / projected_eps, 2),
            })
    pair_frame = pd.DataFrame(pairs)
    mae = float((pair_frame["actual"] - pair_frame["forecast"]).abs().mean()) if len(pair_frame) else None
    annual_pairs = pares_anuales_no_superpuestos_sp500(weekly)
    annual_stats = estadistica_correlacion_sp500([p["eps_pct"] for p in annual_pairs], [p["price_pct"] for p in annual_pairs])
    annual_lag_stats = estadistica_correlacion_sp500([p["eps_pct"] for p in annual_pairs[:-1]], [p["price_pct"] for p in annual_pairs[1:]])
    checked_date = ultimo_dia_chequeado_sp500()
    source_url = str(latest_row.get("url", ""))
    source_link = ""
    if re.fullmatch(r"https://advantage\.factset\.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_\d{6}[AB]?\.pdf", source_url):
        source_link = f' · <a href="{escape(source_url, quote=True)}" target="_blank" rel="noopener">informe más reciente</a>'
    revisions = []
    for horizon in (30, 90, 180, 365):
        cutoff = latest_date - pd.Timedelta(days=horizon)
        candidates = np.flatnonzero(dates <= cutoff)
        if len(candidates):
            base_index = int(candidates[-1])
            base_eps = eps[base_index]
            if np.isfinite(base_eps) and base_eps > 0:
                revisions.append({"days": horizon, "from": dates[base_index].strftime("%Y-%m-%d"),
                                  "elapsed_days": int((latest_date - dates[base_index]).days),
                                  "base_eps": _numero_sp500(base_eps, 2), "latest_eps": _numero_sp500(current_eps, 2),
                                  "change_pct": _numero_sp500((current_eps / base_eps - 1) * 100, 2)})
    notes = (
        "Fuente: <a href=\"https://www.factset.com/earningsinsight\" target=\"_blank\" rel=\"noopener\">FactSet Earnings Insight</a>"
        + source_link
        + ". La ganancia por acción (GPA) esperada a doce meses se obtiene como precio del índice / múltiplo precio/ganancias informado; refleja expectativas del consenso y no resultados realizados. "
        + ("Al faltar la previsión de crecimiento del siguiente año calendario, se utiliza como aproximación la variación interanual de la GPA esperada. " if growth_missing else "")
        + "El gráfico principal expresa ambas series como índices de crecimiento relativo con base 100 al inicio del período seleccionado; la escala logarítmica facilita comparar variaciones proporcionales y no se usa para inferir correlación. "
        + "La relación estadística se calcula con variaciones porcentuales de tramos anuales consecutivos no superpuestos, emparejando fechas próximas al aniversario (tolerancia de 14 días); no se interpolan semanas faltantes. "
        + "La muestra tiene " + str(annual_stats.get("n", 0)) + " observaciones, con r = " + (f'{annual_stats["r"]:.2f}' if annual_stats.get("r") is not None else "s/d") + " y R² = " + (f'{annual_stats["r2"]*100:.1f}%' if annual_stats.get("r2") is not None else "s/d") + ". "
        + ("El intervalo aproximado de confianza del 95% para r es [" + f'{annual_stats["ci_low"]:.2f}; {annual_stats["ci_high"]:.2f}' + "]. " if annual_stats.get("ci_low") is not None else "")
        + ("Como diagnóstico, la GPA esperada de un tramo anual frente al precio del tramo siguiente da r = " + f'{annual_lag_stats["r"]:.2f}' + ", R² = " + f'{annual_lag_stats["r2"]*100:.1f}%' + " (n = " + str(annual_lag_stats["n"]) + "); la relación es inversa y la muestra es pequeña, por lo que no confirma una explicación positiva ni causal. " if annual_lag_stats.get("r") is not None else "")
        + "Los tramos no superpuestos evitan la duplicación mecánica entre ventanas, pero no garantizan independencia serial ni causalidad. "
        + "Las bandas P10/P50/P90 son móviles de cinco años; el histograma usa toda la historia del período seleccionado. "
        + "El múltiplo a doce meses combina el objetivo de precio vigente (hasta 21 días) con la GPA esperada proyectada. "
        + "Los pares de pronóstico y retorno a doce meses se conservan solo para auditoría; sus ventanas se solapan y no se usan en esta correlación. "
        + "Las proyecciones y estimaciones no garantizan resultados futuros. No es asesoramiento financiero."
    )
    metrics = {
        "price": _numero_sp500(current_price, 2), "eps": _numero_sp500(current_eps, 2),
        "pe": _numero_sp500(current_pe, 2), "pe_rank": _numero_sp500(pe_rank, 1),
        "pe_p10": _numero_sp500(pe_p10, 2), "pe_p50": _numero_sp500(pe_p50, 2),
        "pe_p90": _numero_sp500(pe_p90, 2),
        "target": _numero_sp500(target_now, 2), "target_return": _numero_sp500(target_return, 2),
        "eps_12m": _numero_sp500(eps_future, 2),
        "pe_12m": _numero_sp500(target_now / eps_future, 2) if target_now and eps_future > 0 else None,
        "r2": _numero_sp500(annual_stats.get("r2"), 3),
        "mae": _numero_sp500(mae, 2), "pairs": len(pairs),
    }
    error = update_error or ""
    if checked_date:
        notes += f" Última revisión automática: {checked_date}."
    if error:
        notes += " La actualización diaria no se completó; se conserva el histórico validado."
    return {
        "error": error, "latest": latest_date.strftime("%d/%m/%y"),
        "from": dates[0].strftime("%d/%m/%y"), "to": latest_date.strftime("%d/%m/%y"),
        "count": len(weekly), "updated": checked_date, "metrics": metrics,
        "series": series, "projection": projection, "pairs": pairs,
        "annual_pairs": annual_pairs, "annual_stats": annual_stats,
        "annual_lag_stats": annual_lag_stats, "revisions": revisions,
        "pe_window": [_numero_sp500(value, 3) for value in pe_window],
        "notes": notes,
    }

def preparar_datos_sp500(refrescar=False):
    try:
        error = actualizar_informes_sp500() if refrescar else None
    except requests.RequestException as exc:
        error = f"No se pudo consultar FactSet: {type(exc).__name__}: {exc}"
    return procesar_datos_sp500(error)

def actualizar_fila_fecha_sp500(payload):
    payload["fechas"] = re.sub(
        r"<tr><td>S(?:&amp;|&)P 500 · FactSet</td>.*?</tr>",
        "",
        payload["fechas"],
        flags=re.I,
    )
    spx = payload.get("SPX", {})
    ultima = escape(str(spx.get("latest") or "s/d"))
    chequeo = escape(str(spx.get("updated") or "s/d"))
    payload["fechas"] += (
        f"<tr><td>S&amp;P 500 · FactSet</td><td>{ultima}</td>"
        f"<td>Earnings Insight; verificación diaria, último chequeo {chequeo}</td></tr>"
    )

def resultados_brk_validos(datos):
    if not isinstance(datos, dict) or datos.get("err") or datos.get("unidad") != "US$ millones":
        return False
    periodo = re.fullmatch(r"Q([1-3]) (\d{4})", str(datos.get("periodo", "")))
    if not periodo or datos.get("comparacion") != f"Q{periodo.group(1)} {int(periodo.group(2)) - 1}":
        return False
    trimestre, anio = int(periodo.group(1)), int(periodo.group(2))
    mes, dia = {1: (3, 31), 2: (6, 30), 3: (9, 30)}[trimestre]
    if datos.get("corte") != f"{anio}-{mes:02d}-{dia:02d}":
        return False
    if not re.fullmatch(r"https://www\.berkshirehathaway\.com/[^?#]+\.pdf(?:\?[^#]*)?", str(datos.get("fuente", "")), re.I):
        return False
    actuales, anteriores = datos.get("actual"), datos.get("anterior")
    if not all(
        isinstance(valores, dict)
        and all(
            isinstance(valores.get(clave), (int, float))
            and not isinstance(valores.get(clave), bool)
            and np.isfinite(valores[clave])
            for clave in BRK_FILAS_RESULTADOS
        )
        for valores in (actuales, anteriores)
    ):
        return False
    segmentos = datos.get("segmentos")
    if not isinstance(segmentos, list) or [x.get("nombre") for x in segmentos if isinstance(x, dict)] != list(BRK_SEGMENTOS):
        return False
    if any(
        not isinstance(x, dict)
        or any(
            not isinstance(x.get(campo), (int, float))
            or isinstance(x.get(campo), bool)
            or not np.isfinite(x[campo])
            for campo in ("actual", "anterior")
        )
        for x in segmentos
    ):
        return False
    for valores, campo in ((actuales, "actual"), (anteriores, "anterior")):
        segmentos_periodo = [x[campo] for x in segmentos]
        checks = (
            (sum(segmentos_periodo), valores["ingresos"]),
            (valores["ingresos"] - valores["gastos"] + valores["ganancias_inversion"], valores["antes_equity"]),
            (valores["antes_equity"] + valores["equity"], valores["antes_impuestos"]),
            (valores["antes_impuestos"] - valores["impuestos"], valores["neto"]),
            (valores["neto"] - valores["no_controlantes"], valores["atribuible"]),
        )
        if any(not np.isclose(observado, esperado, atol=1.0, rtol=0) for observado, esperado in checks):
            return False
    operativo = actuales["ingresos"] - actuales["gastos"]
    no_negativos = all(x["actual"] >= 0 for x in segmentos)
    puente = all(actuales[k] >= 0 for k in (
        "ingresos", "gastos", "antes_equity", "ganancias_inversion", "equity",
        "antes_impuestos", "impuestos", "neto", "no_controlantes", "atribuible",
    )) and operativo >= 0 and no_negativos
    return (
        isinstance(datos.get("operativo"), (int, float))
        and np.isfinite(datos["operativo"])
        and np.isclose(datos["operativo"], operativo, atol=1.0, rtol=0)
        and datos.get("segmentos_no_negativos") is no_negativos
        and datos.get("puente_completo") is puente
    )

def resultados_brk_con_respaldo(error):
    mensaje = f"{type(error).__name__}: {error}"[:240]
    if not os.path.exists(CACHE_DATOS):
        return {"err": mensaje}
    previo = leer_cache()["BRK_FIN"]
    if not resultados_brk_validos(previo):
        return {"err": mensaje}
    return {**previo, "actualizacion_error": mensaje}

def normalizar_directorio_html(fragmento):
    # Ordena alfabéticamente también los cachés que ya contienen <li>.
    if not re.search(r"<(?:li|div)\b", fragmento, re.I):
        return fragmento
    from lxml import etree, html as lxml_html
    raiz = lxml_html.fragment_fromstring(fragmento, create_parent="div")
    items = raiz.xpath(".//li[.//a[@href]]")
    if items:
        items.sort(key=lambda nodo: clave_alfabetica_subs(nodo.xpath(".//a[@href]")[0].text_content()))
        return "".join(etree.tostring(item, encoding="unicode", method="html") for item in items)
    enlaces = [(a.text_content().strip(), a.get("href", "")) for a in raiz.xpath(".//a[@href]")]
    if not enlaces:
        return fragmento
    enlaces = sorted(enlaces, key=lambda item: clave_alfabetica_subs(item[0]))
    return "".join(
        f'<li><a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{escape(nombre)}</a></li>'
        for nombre, url in enlaces if nombre and url
    )


def leer_citas_buffett():
    # Solo admite traducciones de fragmentos textuales y enlaces a la fuente primaria.
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "buffett_citas.json")
    with open(ruta, "r", encoding="utf-8") as archivo:
        citas = json.load(archivo)
    if not isinstance(citas, list) or len(citas) < 30:
        raise RuntimeError("El banco de citas directas de Buffett debe contener al menos 30 entradas.")
    ids = [c.get("id") for c in citas if isinstance(c, dict)]
    if len(ids) != len(citas) or len(ids) != len(set(ids)):
        raise RuntimeError("El banco de citas contiene registros inválidos o identificadores repetidos.")
    obligatorios = ("id", "text", "year", "kind", "source", "url")
    dominios_primarios = {
        "berkshirehathaway.com", "www.berkshirehathaway.com",
        "buffett.cnbc.com", "www.nytimes.com",
        "www.hbomax.com", "hbomax.com",
    }
    for cita in citas:
        if any(not cita.get(k) for k in obligatorios):
            raise RuntimeError("Cada cita debe tener texto, año, tipo, fuente y enlace.")
        url = str(cita["url"])
        dominio = url.split("/")[2].lower() if url.startswith("https://") and len(url.split("/")) > 2 else ""
        if cita["kind"] != "traducción" or dominio not in dominios_primarios:
            raise RuntimeError("Solo se admiten traducciones de citas directas con enlaces a fuentes primarias oficiales.")
        if not isinstance(cita["year"], int) or len(str(cita["text"]).split()) > 25:
            raise RuntimeError("El año debe ser numérico y cada fragmento debe respetar el límite de 25 palabras.")
    return citas


def renderizar_payload(payload):
    subs_html = normalizar_directorio_html(payload["subs"])
    meta_ui = dict(payload["meta"])
    if meta_ui.get("consulta"):
        meta_ui["consulta"] = re.sub(
            r"(?<!\d)(\d{2}/\d{2}/)(\d{4})(?!\d)",
            lambda m: m.group(1) + m.group(2)[-2:],
            str(meta_ui["consulta"])
        )
    j = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return (HTML_T.replace("__DATA__", j(payload["D"])).replace("__META__", j(meta_ui))
            .replace("__PX__", j(payload["PX"])).replace("__BRK_FIN__", j(payload["BRK_FIN"]))
            .replace("__SPX__", j(payload.get("SPX", {}))).replace("__BUFFETT_QUOTES__", j(leer_citas_buffett()))
            .replace("__FECHAS__", metodologia_fechas(payload["fechas"])).replace("__CRITERIOS__", metodologia_criterios())
            .replace("__SALVEDADES__", metodologia_salvedades()).replace("__COMPARATIVA__", metodologia_comparativa())
            .replace("__SUBS__", subs_html).replace("__TITULO_PRIVADOS__", payload["titulo_privados"])
             .replace("__OTROS_ETF__", json.dumps(ETFS_EXTRA, ensure_ascii=False, separators=(",", ":"))))


def metodologia_fechas(fragmento):
    # Reduce años visibles, recupera la antigüedad dinámica desde el caché y enlaza cada fuente una sola vez.
    from lxml import etree, html as lxml_html

    fragmento = re.sub(
        r"(?<!\d)(\d{2}/\d{2}/)(\d{4})(?!\d)",
        lambda m: m.group(1) + m.group(2)[-2:],
        fragmento
    )
    raiz = lxml_html.fragment_fromstring(fragmento, create_parent="div")
    enlaces = {
        "SPY · State Street": "https://www.ssga.com/us/en/individual/etfs/state-street-spdr-sp-500-etf-trust-spy",
        "QQQ · Invesco": "https://www.invesco.com/qqq-etf/en/home.html",
        "BRK · acciones": "https://www.cnbc.com/berkshire-hathaway-portfolio/",
        "S&P 500 · FactSet": "https://www.factset.com/earningsinsight",
    }
    for fila in raiz.xpath(".//tr"):
        celdas = fila.xpath("./td")
        if len(celdas) < 3:
            continue
        fuente = celdas[0].text_content().strip()
        if fuente in enlaces:
            celdas[0].clear()
            ancla = etree.SubElement(celdas[0], "a")
            ancla.set("class", "source-link")
            ancla.set("href", enlaces[fuente])
            ancla.set("target", "_blank")
            ancla.set("rel", "noopener")
            ancla.text = fuente

        # El caché conserva el texto pero no los atributos; reconstruir la antigüedad dinámica.
        if fuente in ("SPY · State Street", "QQQ · Invesco"):
            fecha_texto = celdas[1].text_content().strip()
            m_fecha = re.match(r"(\d{2}/\d{2}/\d{2})", fecha_texto)
            if m_fecha:
                fecha = datetime.strptime(m_fecha.group(1), "%d/%m/%y").date()
                fecha_iso = fecha.strftime("%Y-%m-%d")
                dias = max(0, (AHORA.date() - fecha).days)
                umbral = 4
                celdas[1].clear()
                celdas[1].text = m_fecha.group(1)
                edad = etree.SubElement(celdas[1], "span")
                edad.set("class", "w data-age" if dias > umbral else "data-age")
                edad.set("data-date", fecha_iso)
                edad.set("data-threshold", str(umbral))
                edad.text = f" · {dias} d" + (": verificar" if dias > umbral else "")

        if fuente != "BRK · acciones":
            continue
        fecha = celdas[1].text_content().strip()
        m = re.search(
            r"cantidades al (\d{2}/\d{2}/\d{2}) \(13F presentado el (\d{2}/\d{2}/\d{2})\), "
            r"valuadas al cierre del (\d{2}/\d{2}/\d{2})",
            fecha
        )
        if m:
            celdas[1].text = f"13F: {m.group(1)} · presentado {m.group(2)} · valuado {m.group(3)}"
        detalle = celdas[2].text_content().strip()
        m = re.search(r"Excepciones de fecha:\s*(.*)", detalle)
        if m:
            excepciones = [x.strip() for x in m.group(1).split(",") if x.strip()]
            celdas[2].clear()
            desplegable = etree.SubElement(celdas[2], "details")
            resumen = etree.SubElement(desplegable, "summary")
            resumen.text = f"{len(excepciones)} excepciones con fecha propia"
            lista = etree.SubElement(desplegable, "small")
            lista.text = " · ".join(excepciones)
        else:
            celdas[2].text = "Tenencias del último 13F; excepciones con fecha particular."
    return "".join(etree.tostring(nodo, encoding="unicode", method="html") for nodo in raiz)
def metodologia_criterios():
    return ("<ul>"
        "<li><b>Ganancia por acción forward:</b> S&amp;P 500 / P/E de consenso FactSet; es una expectativa, no una ganancia realizada.</li>"
        "<li><b>Valuación:</b> bandas P/E contra cinco años móviles; la proyección a 12 meses pondera el crecimiento del año restante.</li>"
        "<li><b>Control del pronóstico:</b> retorno objetivo frente al observado unos 12 meses después; las ventanas se solapan y no son independientes.</li>"
        "</ul>")


def metodologia_salvedades():
    return ("<ul>"
        "<li>SPY y QQQ se contrastan con las posiciones oficiales; las tenencias públicas de BRK, con CNBC y formularios 13F.</li>"
        "<li>Sin datos inventados ni interpolados: ante una fuente inválida se conserva el último conjunto validado. Se contemplan feriados y cierres anticipados de NYSE; los cierres extraordinarios requieren revisión.</li>"
        "</ul>")


def metodologia_comparativa():
    return ("<ul>"
        "<li><b>Retornos:</b> Yahoo Close ajustado por splits + dividendos; se reinvierte el 65% neto (35% de retención supuesta).</li>"
        "<li><b>Objetivo:</b> maximizar CAGR / volatilidad negativa anualizada sobre retornos diarios inferiores a 0%; cartera long-only.</li>"
        "<li><b>Muestra:</b> entrenamiento configurable de 0% a 90%, en pasos de 10% (70% por defecto). Con 0% no hay optimización ni tramo de prueba.</li>"
        "<li><b>Ejecución:</b> rebalanceo anual y fricción de 0,1815% sobre el volumen transado; sin costo inicial de conformación. Universo de ETF vigentes (sesgo de supervivencia); búsqueda multicomienzo y refinamiento local, sin garantía de óptimo global.</li>"
        "</ul>")



def construir_desde_cache():
    payload = leer_cache()
    payload["SPX"] = preparar_datos_sp500()
    actualizar_fila_fecha_sp500(payload)
    migrar_px_a_retorno_neto(payload.get("PX"))
    guardar_cache(payload)
    payload["comparativa"] = metodologia_comparativa()
    nota_calendario = (
        "<li>El último cierre se determina con los feriados recurrentes y cierres anticipados de NYSE; "
        "los cierres extraordinarios no programados requieren revisión.</li>"
    )
    payload["salvedades"] = payload["salvedades"].replace(
        "<li>El último cierre se determina con feriados recurrentes y cierres anticipados de NYSE; los cierres extraordinarios no programados requieren revisión.</li>", ""
    )
    if nota_calendario not in payload["salvedades"]:
        payload["salvedades"] = payload["salvedades"].replace("</ul>", nota_calendario + "</ul>", 1)
    return renderizar_payload(payload)

async def construir():
    raw = await traer()
    loop = asyncio.get_running_loop()
    tarea_resultados = loop.run_in_executor(None, bajar_resultados_brk)
    tarea_sp500 = loop.run_in_executor(None, preparar_datos_sp500, True)
    S, Q, B = proc_spy(raw["spy"]), proc_qqq(*raw["qqq"]), proc_brk(*raw["brk"])
    sectores = await loop.run_in_executor(None, resolver_sectores, S, Q, B, raw.get("sector_map"))
    D, subs, gap = armar(S, Q, B, raw["subs"], raw["subs_err"], sectores)
    w0 = np.array([Peso_SPY, Peso_QQQ, Peso_BRK], float)
    if w0.sum() <= 0: raise ValueError("La asignación original suma 0%.")
    w = enteros(w0); aviso = "" if abs(w0.sum() - 100) < 1e-9 else f"La asignación ingresada sumaba {w0.sum():.0f}% y se reescaló a 100%. "
    pb = w[2] + w[0] * D["bs"] / 100                                    # control de cierre con la asignación inicial
    tot = w[0] * (sum(D["s"]) + D["cs"]) / 100 + w[1] * (sum(D["q"]) + D["cq"]) / 100 + pb * (sum(D["b"]) + D["cb"] + D["bp"]) / 100
    assert abs(tot - 100) < 1e-4, f"la cartera no cierra en 100% ({tot:.6f}%)"
    # --- precios para la comparativa (si fallan, la cartera igual se publica y la pestaña lo informa) ---
    contrib = np.array(D["s"]) * w[0] / 100 + np.array(D["q"]) * w[1] / 100 + pb * np.array(D["b"]) / 100
    top = [D["t"][i] for i in np.argsort(-contrib) if ":" not in D["t"][i] and not D["t"][i].startswith("__")][:20]
    nombres = dict(zip(D["t"], D["n"])); nombres.update(NOMBRES_ETF); extras = leer_extras()
    tks = list(dict.fromkeys(BASE + top + ETFS_EXTRA + extras))
    try: PX = await asyncio.get_running_loop().run_in_executor(None, bajar_precios, tks, nombres, extras)
    except Exception as e: PX = {"err": str(e)[:160]}
    try: BRK_FIN = await tarea_resultados
    except Exception as e: BRK_FIN = resultados_brk_con_respaldo(e)
    SPX = await tarea_sp500
    cierre = ult_cierre(); fila = lambda a, b, c: f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>"
    exc = ", ".join(f"{n} {dmy(d)}" for n, d in B["exc"])
    fechas = (fila("SPY · State Street", dmy(S["fecha"]) + ant(S["fecha"], 4), "Posiciones diarias oficiales") +
              fila("QQQ · Invesco", dmy(Q["fecha"]) + ant(Q["fecha"], 4), "Fecha efectiva informada por la fuente") +
              fila("BRK · acciones", f'cantidades al {dmy(B["f13"])} (13F presentado el {dmy(B["f13p"])}), valuadas al cierre del {dmy(cierre)}', ("Excepciones de fecha: " + exc) if exc else "Valor de mercado vigente según CNBC") +
              fila("BRK · efectivo bruto", dmy(B["fecha_efectivo"]) + ant(B["fecha_efectivo"]),
                   fmt_mil_millones(B["cash"]) + fmt_variacion(B["cash_cambio"], B["cash_cambio_desde"]) + " · incluye Rail; usado en el desglose") +
              fila("BRK · efectivo neto", dmy(B["fecha_efectivo"]),
                   (fmt_mil_millones(B["cash_neto"]) if B["cash_neto"] is not None else "s/d") +
                   fmt_variacion(B["cash_neto_cambio"], B["cash_neto_cambio_desde"]) + " · excluye Rail y resta T-Bills a pagar") +
              fila("BRK · capitalización", f'{dmy(cierre)} (último cierre hábil)', fmt_mil_millones(B["cap"])) +
              fila("Precios de la comparativa", "Yahoo Finance · ajustados", "Descarga diaria completa; la fecha de consulta figura arriba") +
              fila("S&amp;P 500 · FactSet", SPX.get("latest") or "s/d",
                   f'Earnings Insight; verificación diaria, último chequeo {SPX.get("updated") or "s/d"}'))
    if raw["subs"] is None:
        subs_h = f'<div class="w">No se pudo validar el directorio oficial ({raw["subs_err"] or "respuesta vacía"}).</div>'
        titulo_privados = "Privados: datos no disponibles"
    else:
        subs_h = "".join(
            f'<li><a href="{escape(u, quote=True)}" target="_blank" rel="noopener">{escape(n)}</a></li>'
            for n, u in subs
        )
        negocios = contar_negocios(subs)
        titulo_privados = f"Privados: {negocios} {'negocio privado' if negocios == 1 else 'negocios privados'} de Berkshire Hathaway"
    if B["total_cnbc"] is not None:
        dif = B["dif_total"]
        ctrl = (
            f"<li><b>Control contra CNBC:</b> {B['lineas']} posiciones; "
            f"suma US$ {B['pub']/1e9:.1f} mil millones frente a TOTAL US$ {B['total_cnbc']/1e9:.1f} mil millones; "
            f"diferencia {dif:.2f}% (tolerancia máxima {TOL_TOTAL_BRK:.1f}%).</li>"
        )
    else:
        ctrl = (
            f"<li><b>Control de posiciones CNBC:</b> {B['lineas']} registros; "
            f"valor agregado US$ {B['pub']/1e9:.1f} mil millones. "
            f"Se verificó Holdings × Mkt. price contra Value en cada fila "
            f"(desvío máximo {B['max_error_valor']:.3f}%; tolerancia {TOL_VALOR_BRK:.2f}%). "
            f"CNBC dejó TOTAL sin importe; no se usa su columna Pct of portfolio porque no constituye "
            f"una ponderación válida de la cartera.</li>"
        )
    criterios = ("<ul><li><b>Aporte:</b> peso en la fuente × asignación de esa fuente.</li>"
        "<li><b>BRK en SPY:</b> se sustituye por la composición de BRK y se suma al aporte directo, sin doble conteo.</li>"
        "<li><b>Tickers:</b> clases conocidas se consolidan; sufijos de mercados extranjeros se conservan.</li>"
        "<li><b>QQQ:</b> solo efectivo identificado va a Efectivo; futuros, garantías, colaterales, dividendos pendientes, divisas y desconocidos quedan separados porque no equivalen necesariamente a efectivo disponible.</li>"
        "<li><b>Residual BRK:</b> capitalización − posiciones públicas − efectivo bruto; es implícito, no una valuación de privados.</li>"
        "<li><b>Resultados BRK:</b> último PDF trimestral listado en el índice oficial de Berkshire; compara el mismo trimestre interanual por estacionalidad y reconcilia ingresos segmentados y estado consolidado. El Sankey informa valores actuales, comparativos y variación en nodos y flujos. Si las partidas consolidadas son negativas, se limita al tramo operativo; si un ingreso segmentado es negativo, se omite el Sankey y se muestran las cifras.</li>"
        "<li><b>Sectores:</b> clasificación sectorial GICS en 11 sectores; los Select Sector SPDR de State Street identifican las acciones de cada sector y Yahoo Finance completa nuevas incorporaciones o símbolos externos. Se normalizan las denominaciones en inglés y español para consolidar cada sector en una única categoría. Si una acción no puede verificarse, se detiene la actualización para evitar publicar posiciones sin clasificar. Efectivo y privados de BRK se muestran por separado.</li>"
        "<li><b>Vista:</b> Ponderación ordena los activos por exposición final, permite elegir cuántas posiciones mostrar y agrega el acumulado en un eje secundario; el remanente se resume como resto. Consolidado agrupa por sector, efectivo, otros instrumentos especiales y privados BRK. El detalle de cada sector muestra únicamente los aportes de SPY, QQQ y BRK. Las etiquetas porcentuales del anillo se redondean al entero más cercano; los cálculos conservan la precisión original. Los selectores siempre suman 100.</li></ul>")
    alertas = []
    if gap["S"] > 1e-6: alertas.append(f"<li><b>SPY:</b> {gap['S']:.2f}% quedó explícito como brecha de fuente sin asignar.</li>")
    if gap["Q"] > 1e-6: alertas.append(f"<li><b>QQQ:</b> {gap['Q']:.2f}% quedó explícito como brecha de fuente sin asignar.</li>")
    if gap["raro"] > 0: alertas.append(f"<li><b>SPY:</b> {gap['raro']:.2f}% corresponde a posiciones especiales; se conserva como categoría explícita.</li>")
    if gap["desconocido"] > 0: alertas.append(f"<li><b>QQQ:</b> {gap['desconocido']:.2f}% corresponde a posiciones sin clasificar; se conserva aparte del efectivo.</li>")
    if gap["sin_tna_S"] > 0: alertas.append(f"<li><b>SPY:</b> {gap['sin_tna_S']:.4f}% de efectivo o dividendos pendientes se ponderó desde el valor de mercado porque la fuente no informó %TNA; las demás ponderaciones se ajustaron proporcionalmente.</li>")
    if gap["sin_tna_Q"] > 0: alertas.append(f"<li><b>QQQ:</b> {gap['sin_tna_Q']:.4f}% de dividendos pendientes sin %TNA se ponderó desde el valor de mercado y se mantiene por separado de efectivo y colaterales; las demás ponderaciones se ajustaron proporcionalmente.</li>")
    salvedades = ("<ul><li><b>Efectivo BRK:</b> el desglose usa el bruto consolidado (incluye Rail); el neto sin Rail y menos T-Bills a pagar es informativo.</li>"
        "<li><b>Fechas BRK:</b> efectivo del último balance y acciones al último cierre; el residual absorbe el desfase.</li>"
        "<li>El último cierre se determina con los feriados recurrentes y cierres anticipados de NYSE; los cierres extraordinarios no programados requieren revisión.</li>"
        "<li>Bending Spoons es aproximado según CNBC; posiciones japonesas tienen fecha propia.</li>"
        f"{ctrl}{''.join(alertas)}<li><b>Sin respaldo estático:</b> si una fuente falla, el programa informa cuál; nunca completa con datos inventados.</li></ul>{aviso}")
    comparativa = metodologia_comparativa()
    meta = dict(w=w, consulta=AHORA.strftime("%d/%m/%y %H:%M") + " (hora de Buenos Aires)", otro=(Otro_activo or "").strip().upper())
    payload = dict(schema=1, D=D, meta=meta, PX=PX, BRK_FIN=BRK_FIN, SPX=SPX, fechas=fechas,
                    criterios=criterios, salvedades=salvedades, comparativa=comparativa,
                    subs=subs_h, titulo_privados=titulo_privados)
    guardar_cache(payload)
    return renderizar_payload(payload)

# ---------- EJECUCIÓN ----------
EN_COLAB = "google.colab" in sys.modules

async def principal():  # en Colab muestra la página; en GitHub Actions escribe docs/index.html
    if EN_COLAB:
        display(HTML('<div style="font-family:sans-serif;padding:10px;color:#374151">Consultando SPY (State Street), QQQ (Invesco), BRK (CNBC) y precios (Yahoo Finance)… tarda entre 1 y 2 minutos la primera vez.</div>'))
        try: frag = await construir()
        except Exception as e:
            clear_output(wait=True); display(HTML(f'<div style="font-family:sans-serif;color:#b91c1c;padding:12px;border:1px solid #fecaca;border-radius:8px"><b>Error:</b> {e}</div>')); return
        clear_output(wait=True); display(HTML(frag))
        display(HTML(f'<div style="font:12px sans-serif;color:#6b7280;padding:2px 18px">Versión web (se actualiza sola todos los días a las 18:30): <a href="{URL_WEB}" target="_blank">{URL_WEB}</a></div>'))
    else:
        frag = construir_desde_cache() if "--build-from-cache" in sys.argv else await construir()
        os.makedirs("docs", exist_ok=True)
        open("docs/index.html", "w", encoding="utf-8").write(pagina(frag))
        open("docs/404.html", "w", encoding="utf-8").write(pagina_404())
        modo = "caché validado" if "--build-from-cache" in sys.argv else "datos actualizados"
        print("docs/index.html actualizado desde", modo, AHORA.strftime("%d/%m/%Y %H:%M"))

if __name__ == "__main__": asyncio.run(principal())