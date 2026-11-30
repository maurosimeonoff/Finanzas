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
# Números:  asignaciones SPY/QQQ/BRK en enteros (60%); todo lo demás con un decimal (x.x%); punto decimal; nunca mezclar "pp" con "%".
# Valor:    no mostrar lo que no agrega valor ni repetir información (la fecha de consulta aparece una sola vez); sin títulos ni ejes redundantes.
# Selector: se fija SPY (QQQ y BRK se reparten el resto en su proporción); luego QQQ (solo se ajusta BRK; SPY no se toca); si se mueve BRK se ajustan
#           SPY y QQQ. Unidad mínima 1%. Siempre suma 100. Todo se recalcula en el navegador, sin volver a consultar las fuentes.
# Gráficos: Cartera (asignación), Ponderación (10 primeros por fuente, barras apiladas), Consolidado (10 primeros + Resto).
#           Los 10 incluyen siempre "Efectivo" y "Privados BRK". Colores: SPY #6FA3DB, QQQ #F5973A, BRK #6CBF6A. Nada recortado en ningún ancho.
# Cálculo:  aporte = peso en la fuente × asignación de la fuente; BRK dentro de SPY se reemplaza por la composición de BRK (sin doble conteo);
#           doble clase por símbolo canónico; no se reescalan fuentes; diferencias menores se muestran sin asignar; "Residual de BRK" =
#           capitalización − acciones − efectivo bruto (residual, no valuación contable); futuros y colaterales de QQQ no son efectivo.
# Datos:    sin valores estáticos de respaldo: si una fuente falla se informa cuál y por qué (nunca inventar ni aproximar con otra fuente).
#           SPY: archivo diario de State Street; QQQ: endpoint oficial de holdings usado por Portfolio/Export data (CSV y Chrome como respaldo); BRK: CNBC (se reabre la
#           página y se espera a que cargue la tabla). Las tres consultas son independientes: se informa la fecha de dato de cada una.
# Fechas:   acciones de BRK = cantidades del último 13F (más excepciones informadas por CNBC) valuadas a precio de mercado del último cierre
#           hábil de la consulta (si es fin de semana, el viernes); efectivo = último balance trimestral; se verifica contra el TOTAL de CNBC.
# Eficiencia: descargas en paralelo, un solo navegador, sin recálculo en Python al mover selectores, JSON mínimo, tabla completa solo al abrirla.
# Publicación: GitHub Pages desde /docs; los datos se actualizan a las 18:00 y la interfaz puede publicarse por separado desde el último caché validado. Salida siempre en
#           modo nocturno de alto contraste (azul petróleo, tipografía Inter/system-ui, acento oro y verde),
#           legible en pantallas anchas y en celulares, con presentación cuidada para lectores no técnicos.
# Comparativa: SPY, QQQ, BRK (BRK-A en Yahoo: 1 A = 1.500 B; retorno % equivalente, más historia), Cartera global y uno más (catálogo).
#           Cartera = SPY/QQQ/BRK con los pesos del selector, rebalanceo mensual y fricción sobre el monto operado. Siempre precios ajustados (retorno total).
#           Δ por defecto = Cartera menos SPY, pero se elige cualquier par. Incluye retornos, riesgos, correlación, beta y valor negociado en M USD.
#           Rangos: 1 día, 1 semana, 1/3/6 meses, En el año, 1/3/5/10 años y Todo. La optimización de Markowitz, sin posiciones cortas, combina SPY/QQQ/BRK y suma el activo Otro elegido;
#           funciona con una rueda y advierte que anualizar ventanas cortas amplifica el ruido.
#           Botones: Establecer (guarda en el navegador), Portafolio (SPY+QQQ+BRK+Cartera global, Δ vs SPY), Vacío (solo el par del Δ).
#           Los precios se descargan en cada actualización diaria de datos y quedan embebidos; la publicación visual recompone la página desde el último caché validado.
#           (parámetro Otro_activo). Sin recorte de historia para los activos del catálogo. El selector y la comparativa guardan su estado con "Establecer".
# Interfaz: navegación de cinco pantallas: Cartera, Comparativa, Metodología, Privados y Resultados BRK. Gráficos de cartera sin zoom; la comparativa ajusta su rango temporal.
# =====================================================================================================

import asyncio, glob, importlib.util, io, json, os, re, subprocess, sys, time, warnings
from datetime import datetime, timedelta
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
UMBRAL_DESCONOCIDO = 1.0
KT = ["ticker", "symbol", "securityticker", "securitysymbol"]
KP = ["percentageoftotalnetassets", "weight", "weightpct", "percentoffund", "percentage", "percent"]
KN = ["issuername", "securityname", "companyname", "name", "company"]
KY = ["securitytypename", "securitytype", "assettype", "type"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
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

def dmy(s): return "s/d" if not s else datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%Y")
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

def buscar(o):  # elige una tabla de posiciones completa por su estructura y suma, no por longitud
    candidatos, vistos = [], set()

    def recorrer(v):
        if isinstance(v, list):
            if len(v) >= 50 and all(isinstance(x, dict) for x in v):
                df = pd.json_normalize(v)
                ct, cp = col(df, KT), col(df, KP)
                cn, cy = col(df, KN), col(df, KY)
                if ct and cp and (cn or cy):
                    tk = df[ct].fillna("").astype(str).str.strip()
                    peso = pd.to_numeric(df[cp].astype(str).str.replace(r"[%,]", "", regex=True), errors="coerce")
                    validos = peso.notna() & np.isfinite(peso)
                    if validos.sum() >= 50 and validos.all() and peso[validos].ge(0).all():
                        suma = float(peso[validos].sum())
                        if 99.0 <= suma <= 101.0:
                            firma = tuple((str(a).strip().upper(), float(b)) for a, b in zip(tk[validos], peso[validos]))
                            if firma not in vistos:
                                vistos.add(firma)
                                candidatos.append((abs(suma - 100), v))
            for item in v:
                recorrer(item)
        elif isinstance(v, dict):
            for item in v.values():
                recorrer(item)

    recorrer(o)
    if not candidatos:
        return None
    candidatos.sort(key=lambda x: x[0])
    if len(candidatos) > 1 and abs(candidatos[0][0] - candidatos[1][0]) < 1e-9:
        return None
    return candidatos[0][1]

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
    if abs(suma_pesos - 100) > 0.01:
        raise RuntimeError(f"{fuente}: no se recalculan posiciones con una suma original de {suma_pesos:.4f}%; primero debe reconciliarse la fuente.")
    pct_derivado = sin_tna_mv / total_mv * 100
    ajustado = peso.copy()
    ajustado.loc[~faltan] = peso.loc[~faltan] * ((100 - pct_derivado) / suma_pesos)
    ajustado.loc[faltan] = mv.loc[faltan] / total_mv * 100
    return (_pesos_qqq(df.assign(Weight=ajustado), fuente) if qqq else _pesos(ajustado, fuente)), pct_derivado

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

def fasof(txt):  # fechas precedidas por 'as of' en un texto
    return [d for d in (iso(m) for m in re.findall(r"as of[:\s]+" + FMT_ASOF, txt or "", re.I)) if d]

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

def tabla_dom(html):  # respaldo: tabla de posiciones renderizada en la página de Invesco
    candidatos = []
    for t in pd.read_html(StringIO(html)):
        cp, ct, cn = col(t, KP), col(t, KT), col(t, KN)
        if not cp or not (ct or cn):
            continue
        d = pd.DataFrame({"Ticker": t[ct].fillna("").astype(str) if ct else t[cn].astype(str).str.extract(r"\(([A-Z0-9./-]{1,12})\)")[0].fillna(""),
                          "Empresa": t[cn].fillna("").astype(str) if cn else "", "Tipo": "", "Weight": t[cp]})
        d = d[d[["Ticker", "Empresa", "Tipo"]].astype(str).apply(lambda r: any(v.strip() for v in r), axis=1)].copy()
        try:
            _validar_tabla_qqq(d, "QQQ HTML")
        except RuntimeError:
            continue
        candidatos.append((d, None))
    if not candidatos:
        return None
    return _elegir_qqq(candidatos)[0]

async def qqq_web(nav):
    ctx = await contexto(nav); hits = []; errores = []; pg = await ctx.new_page()
    u = "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/46090E103/holdings/fund?idType=cusip&productType=ETF"
    async def on_resp(r):
        try:
            if not _es_api_qqq(r.url): return
            if r.status != 200:
                errores.append(f"holdings oficial: HTTP {r.status}")
                return
            d = await r.json()
            hits.append(_tabla_qqq_oficial(d))
        except Exception as e:
            errores.append(f"holdings oficial: {type(e).__name__}: {e}")
    pg.on("response", on_resp)
    try:
        await pg.goto(LANDINGS[0], wait_until="domcontentloaded", timeout=45000)
        try:
            respuesta = await pg.evaluate(
                """async (url) => {
                    const r = await fetch(url, {headers: {Accept: "application/json"}});
                    return {status: r.status, url: r.url, data: await r.json()};
                }""",
                u,
            )
            if respuesta["status"] != 200:
                raise RuntimeError(f"holdings oficial: HTTP {respuesta['status']}")
            if not _es_api_qqq(respuesta["url"]):
                raise RuntimeError(f"holdings oficial redirigió fuera del endpoint: {respuesta['url']}")
            return _tabla_qqq_oficial(respuesta["data"])
        except Exception as e:
            errores.append(f"consulta completa: {type(e).__name__}: {e}")
        for _ in range(40):
            if hits: return hits[0]
            await pg.wait_for_timeout(500)
        detalle = "; ".join(dict.fromkeys(errores[-8:]))
        raise RuntimeError("Invesco no entregó la tabla oficial completa de QQQ" + (f": {detalle}" if detalle else "."))
    finally: await ctx.close()

async def brk_web(nav):
    err = None
    espera = "() => { const t = document.body.innerText; const rows = [...document.querySelectorAll('table tr')].map(r => r.innerText); return /Berkshire Cash/i.test(t) && /Market Capitali[sz]ation/i.test(t) && rows.length > 25 && rows.some(r => /^\\s*TOTAL\\b/i.test(r)); }"
    ctx = await contexto(nav)
    try:
        pg = await ctx.new_page()
        for i in range(4):                               # carga inicial y hasta tres recargas de CNBC
            try:
                if i == 0:
                    await pg.goto("https://www.cnbc.com/berkshire-hathaway-portfolio/", wait_until="domcontentloaded", timeout=45000)
                else:
                    await pg.reload(wait_until="domcontentloaded", timeout=45000)
                try: await pg.locator("#onetrust-accept-btn-handler").click(timeout=3000)
                except Exception: pass
                await pg.wait_for_selector("table", timeout=25000, state="attached")
                for _ in range(4): await pg.mouse.wheel(0, 1200); await pg.wait_for_timeout(600)
                async def leer(): return await pg.locator("table").evaluate_all("t => t.map(x => x.outerHTML)"), await pg.locator("body").inner_text() + "\n" + (await pg.evaluate("document.body.textContent") or "")
                await pg.wait_for_function(espera, timeout=30000)   # tabla completa y líneas de balance cargadas
                tablas, cuerpo = await leer()
                proc_brk(tablas, cuerpo)
                return tablas, cuerpo
            except Exception as e:
                err = e
                if i < 3: await pg.wait_for_timeout(2000 * (i + 1))
    finally:
        await ctx.close()
    raise RuntimeError(f"CNBC no entregó la tabla de Berkshire: {err}")

URL_SUBS = "https://www.berkshirehathaway.com/subs/sublinks.html"
SUBS_MIN_ENLACES = 20
SUBS_INTENTOS = 3
SUBS_ENLACES_GENERICOS = {
    "click here", "click here to find out more", "open a support ticket",
    "privacy policy", "terms of use", "terms and conditions",
}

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
    return resultado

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

LANDINGS = ("https://www.invesco.com/us/en/financial-products/etfs/invesco-qqq-trust-series-1.html",)

def hold_df(h):  # lista JSON de posiciones -> tabla estándar
    df = pd.json_normalize(h); ct, cp, cn, cy = col(df, KT), col(df, KP), col(df, KN), col(df, KY)
    if not (ct and cp): raise RuntimeError(f"JSON sin columnas de símbolo/peso: {list(df.columns)}")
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
        headers={"User-Agent": UA, "Accept": "application/json", "Origin": "https://www.invesco.com",
                 "Referer": LANDINGS[0]},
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
            r = requests.get(u, headers={"User-Agent": UA, "Referer": LANDINGS[0]}, timeout=20)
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

def qqq_selenium():  # último respaldo: Chrome real + respuestas JSON de red
    chrome_listo()
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    o = Options(); o.binary_location = "/usr/bin/google-chrome"
    for a in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--disable-extensions", "--window-size=1920,1080", "--lang=en-US", "--user-data-dir=/tmp/selenium-qqq-profile"): o.add_argument(a)
    o.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    d = webdriver.Chrome(service=Service(), options=o); errs = []
    try:
        d.execute_cdp_cmd("Network.enable", {})
        for url in LANDINGS:
            try:
                d.get_log("performance")
                d.get(url); time.sleep(10); hits = []
                for e in d.get_log("performance"):
                    try: m = json.loads(e["message"])["message"]
                    except Exception: continue
                    if m.get("method") != "Network.responseReceived": continue
                    p = m["params"]; r = p.get("response", {}); u = r.get("url", "")
                    if not _es_api_qqq(u): continue
                    if r.get("status") != 200:
                        errs.append(f"{url}: holdings oficial HTTP {r.get('status')}")
                        continue
                    try:
                        dj = json.loads(d.execute_cdp_cmd("Network.getResponseBody", {"requestId": p["requestId"]}).get("body", ""))
                        hits.append(_tabla_qqq_oficial(dj))
                    except Exception as e: errs.append(f"{url}: {type(e).__name__}: {e}")
                if hits: return hits[0]
                errs.append(f"{url}: no se recibió la tabla oficial de posiciones")
            except Exception as e: errs.append(f"{url}: {type(e).__name__}")
        raise RuntimeError("; ".join(errs))
    finally: d.quit()

async def qqq_total(nav, loop):
    errs = []
    try: return await qqq_web(nav)
    except Exception as e: errs.append(f"API oficial en navegador: {e}")
    try: return await loop.run_in_executor(None, qqq_api)
    except Exception as e: errs.append(f"API oficial directa: {e}")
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
        try: r = await asyncio.gather(loop.run_in_executor(None, spy_bytes), qqq_total(nav, loop), brk_web(nav), subs_web(nav), return_exceptions=True)
        finally: await nav.close()
    for n, x in zip(("SPY (State Street)", "QQQ (Invesco)", "BRK (CNBC)"), r[:3]):
        if isinstance(x, Exception): raise RuntimeError(f"{n}: {x}")
    return dict(spy=r[0], qqq=r[1], brk=r[2], subs=None if isinstance(r[3], Exception) else r[3], subs_err=str(r[3]) if isinstance(r[3], Exception) else "")

# ---------- procesamiento puro (sin red) ----------
def proc_spy(b):
    raw = pd.read_excel(io.BytesIO(b), header=None)
    fecha = next((iso(m.group(1)) for v in raw.head(12).to_numpy().ravel() for m in [re.search(r"As\s+of\s+(\d{1,2}-[A-Za-z]{3}-\d{2,4})", str(v), re.I)] if m), None)
    if not fecha: raise RuntimeError("SPY: el archivo de State Street no informa una fecha de posiciones.")
    h = next((i for i in range(min(20, len(raw))) if "Ticker" in set(raw.iloc[i].astype(str).str.strip())), None)
    if h is None: raise RuntimeError("SPY: no se encontró el encabezado oficial de posiciones.")
    df = raw.iloc[h + 1:].copy(); df.columns = raw.iloc[h].astype(str).str.strip()
    requeridas = {"Ticker", "Name", "Weight"}
    if not requeridas.issubset(df.columns): raise RuntimeError(f"SPY: faltan columnas oficiales: {sorted(requeridas - set(df.columns))}.")
    filas_vacias = df.apply(lambda c: c.isna() | c.astype(str).str.strip().eq("")).all(axis=1)
    if filas_vacias.any():
        df = df.iloc[:int(np.flatnonzero(filas_vacias.to_numpy())[0])].copy()
    cv = col(df, ["marketvaluebase", "marketvalue"])
    df = df[["Ticker", "Name", "Weight"] + ([cv] if cv else [])].copy()
    if cv: df = df.rename(columns={cv: "Valor mercado"})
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
    return dict(w=w, n=n, ef=float(df.loc[cash, "Weight"].sum()), raro=raro, peso_sin_tna_derivado=peso_sin_tna,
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

    tablas, errores = [], []
    for tabla in dfs:
        tabla = tabla.copy()
        tabla.columns = [str(c).strip() for c in tabla.columns]
        if not {"Company", "Symbol", "Value"} <= set(tabla.columns): continue
        tabla["Company"] = tabla["Company"].fillna("").astype(str).str.strip()
        tabla["Symbol"] = tabla["Symbol"].fillna("").astype(str).str.strip()
        tabla.loc[tabla["Symbol"].str.lower().isin(("nan", "none", "n/a", "-")), "Symbol"] = ""
        tabla["Value"] = tabla["Value"].map(monto)
        tr = tabla[tabla["Company"].str.upper().eq("TOTAL")]
        if len(tr) != 1 or pd.isna(tr["Value"].iloc[0]) or float(tr["Value"].iloc[0]) <= 0:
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
            continue
        tablas.append((tabla, holdings, total_cnbc, pub, dif))
    if not tablas:
        detalle = (" " + " ".join(errores)) if errores else ""
        raise RuntimeError(f"CNBC: tabla incompleta o posiciones fuera de tolerancia frente a TOTAL (máximo {TOL_TOTAL_BRK:.1f}%).{detalle}")
    firmas = {tuple((r["Company"], r["Symbol"], float(r["Value"])) for _, r in h.iterrows()) for _, h, _, _, _ in tablas}
    if len(firmas) > 1:
        raise RuntimeError("CNBC: se encontraron varias tablas completas de posiciones; la fuente es ambigua.")
    df, emp, total_cnbc, pub, dif_total = tablas[0]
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
                total_cnbc=total_cnbc, dif_total=dif_total, lineas=len(emp))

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

def armar(S, Q, B, subs, subs_err):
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
    D = dict(t=T, n=[str(nom.get(t, t)) for t in T], s=[r6(sw.get(t, 0)) for t in T], q=[r6(qw.get(t, 0)) for t in T], b=[r6(bw.get(t, 0)) for t in T],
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

GITHUB_OWNER, GITHUB_REPO = "maurosimeonoff", "Finanzas"
URL_WEB = f"https://{GITHUB_OWNER}.github.io/{GITHUB_REPO}/"

def feriados_bolsa_eeuu(anio):
    """Feriados regulares de NYSE; fechas observadas cuando caen sábado o domingo."""
    def observado(fecha):
        return fecha - timedelta(days=1) if fecha.weekday() == 5 else fecha + timedelta(days=1) if fecha.weekday() == 6 else fecha

    def lunes_n(anio, mes, n):
        primero = datetime(anio, mes, 1).date()
        return primero + timedelta(days=(7 - primero.weekday()) % 7 + 7 * (n - 1))

    def jueves_n(anio, mes, n):
        primero = datetime(anio, mes, 1).date()
        return primero + timedelta(days=(3 - primero.weekday()) % 7 + 7 * (n - 1))

    def ultimo_lunes(anio, mes):
        siguiente = datetime(anio + (mes == 12), (mes % 12) + 1, 1).date()
        ultimo = siguiente - timedelta(days=1)
        return ultimo - timedelta(days=ultimo.weekday())

    # Domingo de Pascua: algoritmo gregoriano de Meeus/Jones/Butcher.
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f, g = (b + 8) // 25, (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    pascua = datetime(anio, mes, dia).date()

    feriados = {
        observado(datetime(anio, 1, 1).date()),
        lunes_n(anio, 2, 3),                         # Día de los Presidentes
        pascua - timedelta(days=2),                 # Viernes Santo
        ultimo_lunes(anio, 5),                      # Memorial Day
        observado(datetime(anio, 7, 4).date()),
        lunes_n(anio, 9, 1),                         # Labor Day
        jueves_n(anio, 11, 4),                      # Acción de Gracias: cuarto jueves
        observado(datetime(anio, 12, 25).date()),
    }
    if anio >= 1998:
        feriados.add(lunes_n(anio, 1, 3))             # Martin Luther King Jr. Day
    if anio >= 2022:
        feriados.add(observado(datetime(anio, 6, 19).date()))  # Juneteenth
    return feriados


def feriados_entre(desde, hasta):
    return sorted({f for anio in range(desde.year - 1, hasta.year + 2) for f in feriados_bolsa_eeuu(anio)
                   if desde <= f <= hasta})


def dias_habiles_eeuu(desde, hasta):
    """Cuenta ruedas regulares posteriores a desde y hasta inclusive, sin fines de semana ni feriados NYSE."""
    if hasta <= desde:
        return 0
    feriados = [f.isoformat() for f in feriados_entre(desde, hasta)]
    inicio = desde + timedelta(days=1)  # la fecha del dato no se cuenta como antigüedad
    return int(np.busday_count(inicio.isoformat(), (hasta + timedelta(days=1)).isoformat(), holidays=feriados))


def ult_cierre():
    """Última fecha de rueda regular de NYSE, sin contar cierres de fin de semana ni feriados."""
    d = AHORA.date()
    while d.weekday() >= 5 or d in feriados_entre(d, d):
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def ant(dato, umbral=None):
    if not dato:
        return ""
    desde = datetime.strptime(dato, "%Y-%m-%d").date()
    hasta = datetime.strptime(ult_cierre(), "%Y-%m-%d").date()
    n = dias_habiles_eeuu(desde, hasta)
    alerta = f' <span class="w">· {n} ruedas hábiles: verificar</span>' if umbral and n > umbral else f" · {n} ruedas hábiles"
    return alerta

def enteros(v):  # reparte 100 en enteros (método del mayor resto)
    v = np.array(v, float); v = v / v.sum() * 100; f = np.floor(v)
    for i in np.argsort(-(v - f))[:int(round(100 - f.sum()))]: f[i] += 1
    return [int(x) for x in f]

def pagina(frag):  # envoltorio para publicar como página web independiente
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Cartera: SPY + QQQ + BRK</title>'
            '<style>html,body{height:100%;margin:0;overflow:hidden}body{background:#0b1116;padding:0}</style></head><body>'
            + frag + '</body></html>')

BASE = ["SPY", "QQQ", "BRK-A", "BRK-B"]
ETFS_EXTRA = ["IWM", "EFA", "EEM", "TLT", "GLD", "VNQ"]
NOMBRES_ETF = {"SPY": "State Street SPDR S&P 500 ETF Trust", "QQQ": "Invesco QQQ Trust, Series 1", "BRK-A": "Berkshire Hathaway Inc. (Clase A)",
               "BRK-B": "Berkshire Hathaway Inc. (Clase B)",
               "IWM": "iShares Russell 2000 ETF", "EFA": "iShares MSCI EAFE ETF", "EEM": "iShares MSCI Emerging Markets ETF",
               "TLT": "iShares 20+ Year Treasury Bond ETF", "GLD": "SPDR Gold Shares", "VNQ": "Vanguard Real Estate ETF"}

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

def bajar_precios(tks, nombres, extras):  # cierre ajustado por splits y dividendos diarios, alineados al calendario de SPY
    yf = _yf()
    df = yf.download(tks, period="max", interval="1d", auto_adjust=False, actions=True,
                     group_by="ticker", progress=False, threads=True)
    cols = set(df.columns.get_level_values(0))
    if "SPY" not in cols: raise RuntimeError("Yahoo Finance no entregó datos de SPY")
    def serie(t):
        x = df[t]
        p = (x["Adj Close"] if "Adj Close" in x else x["Close"]).dropna()
        c = x["Close"].dropna()
        d = x["Dividends"] if "Dividends" in x.columns else pd.Series(0.0, index=c.index)
        p.index = pd.to_datetime(p.index).tz_localize(None).normalize()
        c.index = pd.to_datetime(c.index).tz_localize(None).normalize()
        d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
        p = p[~p.index.duplicated(keep="last")]
        c = c[~c.index.duplicated(keep="last")]
        d = d[~d.index.duplicated(keep="last")]
        return x, p[p > 0], c[c > 0], pd.to_numeric(d, errors="coerce").fillna(0)
    cal = serie("SPY")[1].index
    A, M, DV = {}, {}, {}
    for t in tks:
        if t not in cols: continue
        x, p, c, d = serie(t)
        if len(p) < 30: continue
        pcal = p.reindex(p.index.union(cal)).ffill().reindex(cal)
        ccal = c.reindex(c.index.union(cal)).ffill().reindex(cal)
        dcal = d.reindex(d.index.union(cal)).reindex(cal).fillna(0)
        valid = pcal.notna() & ccal.notna()
        indices = np.flatnonzero(valid.to_numpy())
        if not len(indices): continue
        i0 = int(indices[0])
        v = pcal.iloc[i0:].to_numpy()
        cierre = ccal.iloc[i0:].to_numpy()
        dividendos = dcal.iloc[i0:].to_numpy()
        dv = (x["Close"] * x["Volume"]).dropna().tail(60).mean() / 1e6 if "Volume" in x else np.nan
        DV[t] = float(dv) if np.isfinite(dv) else None
        nom, mon = nombres.get(t), "USD"
        if t in extras:                                           # símbolos agregados por el usuario: mejor esfuerzo para nombre y moneda
            try:
                tk = yf.Ticker(t); mon = tk.fast_info["currency"] or "s/d"; nom = nom or tk.info.get("longName") or tk.info.get("shortName")
            except Exception: mon = "s/d"
        if t != "BRK-B" or t in extras:                           # BRK-B puede ser auxiliar para sumar el volumen de BRK-A
            dividendos_disp = [[int(i), round(float(valor), 8)] for i, valor in enumerate(dividendos) if float(valor) != 0]
            A[t] = {
                "s": i0,
                "c": np.round(cierre, 4).tolist(),                # Cierre ajustado por splits; no incluye dividendos
                "d": dividendos_disp,                             # Pares [índice relativo, distribución] en fecha ex-dividendo
            }
        M[t] = {"n": nom or t, "c": mon, "v": None if not np.isfinite(dv) else round(float(dv), 0), "w": "índice de precios: no incluye dividendos" if t.startswith("^") else ""}
    if "BRK-A" in M:
        va, vb = DV.get("BRK-A"), DV.get("BRK-B")
        M["BRK-A"]["v"] = round(va + vb, 0) if va is not None and vb is not None else None
    return {"f": [d.strftime("%Y-%m-%d") for d in cal], "a": A, "m": M}

# ---------- salida ----------
HTML_T = r'''
<style>
#w{--bg:#0b1116;--sf:#111a20;--bd:#293841;--tx:#f3f7f8;--t2:#d0dbe0;--t3:#a5b4bc;--ac:#e5b940;--active:#80e28e;color-scheme:dark;font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-size:14px;color:var(--tx);background:var(--bg);padding:8px;box-sizing:border-box;width:100%;height:100vh;min-height:0;overflow:hidden;margin:0;display:grid;grid-template-columns:148px minmax(0,1fr);gap:8px}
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
.ctl input[type=number]{width:58px;padding:4px 6px;border:1px solid var(--bd);border-radius:7px;font-size:14px;background:#0b1116!important;color:var(--tx)!important}
.ctl button{font-size:13px;border:1px solid var(--bd);background:var(--bg)!important;color:var(--t2)!important;border-radius:7px;padding:5px 11px;cursor:pointer}
.ctl button:hover{border-color:var(--ac);color:var(--tx)!important}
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

.ctl select{background:#0b1116!important;color:var(--tx)!important;border:1px solid var(--bd);border-radius:7px;padding:4px 6px;font-size:13px;max-width:190px}
.ctl label.it{font-weight:600;color:var(--t2)}
.chip{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:650;padding:4px 9px;border:1px solid var(--bd);border-radius:999px;cursor:pointer;margin-right:5px}
.chip input{accent-color:var(--ac)}
.cmp{display:grid;grid-template-columns:minmax(300px,.8fr) minmax(0,1.45fr);gap:8px;margin-top:8px;height:calc(100vh - 245px);min-height:0}
.cmp>div{min-width:0;min-height:0;background:var(--sf);border:1px solid var(--bd);border-radius:10px;padding:6px 7px;overflow:hidden}
.cmp>div:first-child{display:flex;flex-direction:column;overflow:hidden}
#ct{flex:0 0 auto}
.cmp>div:first-child>h2{flex:0 0 auto;margin:2px 0 4px!important}
#ct{table-layout:fixed}#ct th:first-child,#ct td:first-child{width:40%;white-space:normal;text-align:left;overflow-wrap:anywhere}#ct th:not(:first-child){text-align:center}
.delta-help{display:inline-flex;align-items:center;justify-content:center;width:14px;height:14px;margin-left:3px;border:1px solid #718596;border-radius:50%;font-size:9px;line-height:1;font-weight:750;color:#dce5ec;vertical-align:1px;cursor:help}

#w .cmp th,#w .cmp td{white-space:nowrap;padding:2px 3px;font-size:11.5px;line-height:1.22}#w .cmp td:first-child,#w .cmp th:first-child{white-space:normal}
#w .cmp h2{margin-bottom:4px}#w #cd{font-size:11px;line-height:1.25;color:var(--t2)}
#opt{width:100%;height:0;min-height:120px;flex:1 1 auto;min-width:0}
#optNote{flex:0 0 auto;min-height:26px;max-height:38px;overflow:hidden}
#optNote{font-size:11.5px;line-height:1.25;margin:2px 0 0;color:var(--t2)}
#cch{width:100%}
.method-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.mt{min-width:0;border:1px solid var(--bd);border-radius:10px;padding:8px 10px;background:var(--sf);font-size:13px;line-height:1.35;color:var(--t2)}.mt p{margin:0}
.mt h4{margin:0 0 5px;font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:var(--ac);font-weight:700}
.mt ol,.mt ul{margin:0;padding-left:17px}.mt li{margin:2px 0}.mt b{color:var(--tx)}
.mt td,.mt th{padding:3px 5px!important;font-size:12px}#w .mt th{position:static}
#brkFlow{width:100%;height:calc(100vh - 220px);min-height:320px}
#brkSummary{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:7px;margin-top:8px}
#brkSummary>div{background:var(--sf);border:1px solid var(--bd);border-radius:8px;padding:8px 10px;color:var(--t2);font-size:12px;line-height:1.35}
#brkSummary b{display:block;color:var(--tx);font-size:14px;margin-bottom:3px}
.flow-note{font-size:12px;color:var(--t3);line-height:1.4;margin-top:6px}
@media(max-width:900px){#brkSummary>div{padding:5px 7px;font-size:11px}#brkSummary b{font-size:12px;margin-bottom:1px}}
@media(max-width:900px){.cmp{grid-template-columns:1fr;height:auto}.cmp>div{overflow:visible}.cmp>div:last-child{min-height:420px}}
@media(max-width:1180px){.gr{grid-template-columns:minmax(160px,.8fr) minmax(0,1.4fr)}.gr>div:nth-child(3){grid-column:1/-1}}
@media(max-width:900px){#w{grid-template-columns:120px minmax(0,1fr);gap:6px;padding:6px}.method-grid{grid-template-columns:1fr}}
@media(max-width:680px){#w{grid-template-columns:104px minmax(0,1fr);gap:6px;padding:6px}#w .nav{padding:6px;gap:4px}#w .brand{font-size:17px;padding:5px 4px 10px}#w .nav button{font-size:12px;padding:8px 6px}.gr{grid-template-columns:1fr}.gr>div:nth-child(3){grid-column:auto}.ctl{gap:7px;padding:8px}.ctl input[type=range]{width:90px}}
@media(max-width:680px){#w #p1>.ctl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;padding:5px}#w #p1>.ctl .it{min-width:0;gap:3px;font-size:12px}#w #p1>.ctl input[type=range]{width:55px}#w #p1>.ctl input[type=number]{width:42px;padding:3px 4px}#w #p1>.ctl>button{font-size:11px;padding:4px 6px}}

/* Identidad visual: terminal financiero independiente, con jerarquía y contraste más claros */
#w{
  --bg:#09131c;--sf:#111e29;--bd:#2a3d4d;--tx:#f4f7fa;--t2:#cbd7e1;--t3:#94a8b8;
  --ac:#efbd4e;--active:#b7e58c;--glow:rgba(239,189,78,.10);
  font-size:15px;grid-template-columns:168px minmax(0,1fr);gap:10px;padding:10px;
  background:radial-gradient(ellipse at 85% 0%,rgba(47,81,104,.18),transparent 38%),var(--bg)
}
#w .nav{
  top:10px;height:calc(100vh - 20px);padding:10px 8px;gap:6px;border-radius:14px;
  background:linear-gradient(180deg,#142431 0%,#101c26 100%);
  border-color:#2c4252;box-shadow:0 12px 34px rgba(0,0,0,.22),inset 0 1px rgba(255,255,255,.025)
}
#w .brand{display:block;padding:9px 8px 17px;color:#f4f7fa;font-size:22px;font-weight:750;letter-spacing:-.5px}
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
.gr{display:grid;grid-template-columns:minmax(170px,.82fr) minmax(300px,1.45fr) minmax(230px,1fr);gap:9px;margin-top:10px;background:transparent;border:0;padding:0}
.gr>div{min-width:0;padding:10px 10px 6px;border:1px solid #2b4152;border-radius:13px;background:linear-gradient(150deg,rgba(22,38,50,.98),rgba(14,26,36,.98));box-shadow:0 10px 26px rgba(0,0,0,.15);transition:border-color .18s,transform .18s,box-shadow .18s}
.gr>div:hover{border-color:#476174;transform:translateY(-2px);box-shadow:0 14px 30px rgba(0,0,0,.22)}
.gr h3{font-size:16px;font-weight:700;letter-spacing:.01em}
.gr p{font-size:13px;color:#aebfcb;margin:4px 0 0}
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
.cmp>div{padding:9px 10px;border-radius:12px;border-color:#2c4354;background:linear-gradient(150deg,#14232e,#101c26);box-shadow:0 9px 24px rgba(0,0,0,.16)}
.cmp>div:first-child>h2{font-size:14px;letter-spacing:.07em;color:#d2dde5!important}
#ct th,#ct td{font-size:12.5px;line-height:1.25;padding:4px 3px}
#ct th:not(:first-child){text-align:center}
#w .cmp th,#w .cmp td{font-size:12.5px;line-height:1.28;padding:3px 3px}


#optNote{font-size:11.5px;line-height:1.3;color:#aebfcb}
#p2{display:flex;flex-direction:column;overflow:hidden}
#p2>h1,#p2>.sub,#p2>.ctl,#p2>.nt{flex:0 0 auto}
#p2>.sub{margin-bottom:6px}
#p2>.ctl{padding:6px 8px;gap:7px}
#p2 .cmp{flex:1 1 auto;height:auto;min-height:0}
#p2>.nt{margin-top:5px;padding-top:4px;max-height:38px;overflow:hidden;font-size:11.5px}
.cmp>div:last-child{display:flex;flex-direction:column;min-height:0}
.range-controls{display:flex;flex:0 0 auto;justify-content:flex-end;align-items:center;gap:4px;overflow-x:auto;white-space:nowrap;padding:0 0 7px;scrollbar-width:none}
.range-controls::-webkit-scrollbar{display:none}
.range-controls button{flex:0 0 auto;border:1px solid #304657;border-radius:6px;background:#0e1a24;color:#adbdca;font:650 11.5px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;padding:5px 7px;cursor:pointer;transition:all .14s}
.range-controls button:hover{border-color:#6c8192;color:#f1f5f8;transform:translateY(-1px)}
.range-controls button.active{border-color:var(--ac);color:#ffe4a3;background:rgba(239,189,78,.12);box-shadow:0 0 0 1px rgba(239,189,78,.08)}
#cch{width:100%;height:0;min-height:0;flex:2 1 0}
#ddChart{width:100%;height:165px;min-height:145px;flex:0 0 165px;border-top:1px solid #2b4050;margin-top:3px}
#opt{width:100%;height:0;min-height:120px;flex:1 1 auto;min-width:0}
#optNote{flex:0 0 auto;min-height:26px;max-height:38px;overflow:hidden}
#brkFinSub{font-size:14px;color:#c4d2dd}
#brkFinNote{font-size:13px;line-height:1.45;color:#aebfcb;margin:5px 0 9px}
#brkFlow{width:100%;height:calc(100vh - 410px);min-height:320px;border:1px solid #2b4253;border-radius:13px;background:linear-gradient(145deg,#13232e,#0e1a24);box-shadow:0 10px 28px rgba(0,0,0,.16);overflow:hidden}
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
  #p2 #cch{height:340px;min-height:340px;flex:0 0 auto}
  #p2 #ddChart{height:185px;min-height:185px;flex:0 0 185px}
  #opt{height:260px;min-height:260px;flex:0 0 auto}
  #p2>.nt{max-height:none}
  #brkFlow{height:420px;min-height:360px}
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
.nav-bottom{margin-top:auto;padding-top:10px;border-top:1px solid rgba(142,165,182,.18)}



.chart-tools{display:flex;justify-content:space-between;align-items:center;gap:5px;flex-wrap:nowrap;padding:0 0 7px;min-width:0}
.date-controls{display:flex;align-items:center;gap:5px;white-space:nowrap;flex:0 0 auto}
.date-controls label{display:flex;align-items:center;gap:3px;color:#aebfcb;font-size:10px;font-weight:650}
.date-controls input{width:94px;min-width:0;padding:4px 5px;border:1px solid #304657;border-radius:6px;background:#0e1a24;color:#eaf0f4;font:600 10px Inter,system-ui,sans-serif;color-scheme:dark}
#fee{width:64px;max-width:64px!important;padding:3px 4px}#retention{width:48px;max-width:48px!important;padding:3px 4px}#drift{width:42px;max-width:42px!important;padding:3px 4px}#rebalance{max-width:132px!important}
#optControls{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:5px;padding:4px 6px;margin:0 0 4px;box-shadow:none}
#optControls .it{font-size:10.5px!important;gap:3px}
#optControls select{max-width:132px!important;font-size:10.5px;padding:3px 4px}
#optControls input{font-size:10.5px}
#optControls label{white-space:nowrap}
.range-controls{display:flex;flex:1 1 auto;min-width:0;justify-content:flex-end;align-items:center;gap:2px;overflow:hidden;white-space:nowrap;padding:0;scrollbar-width:none}
.range-controls button{flex:0 0 auto;border:1px solid #304657;border-radius:6px;background:#0e1a24;color:#adbdca;font:650 10.5px/1.2 Inter,ui-sans-serif,system-ui,sans-serif;padding:4px 5px;cursor:pointer;transition:all .14s}
#optNote{flex:0 0 auto;min-height:30px;max-height:none;overflow:visible;white-space:normal;font-size:10.8px;line-height:1.28;margin:4px 0 0;color:#aebfcb}
.opt-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:5px}
.opt-head>h2{margin:2px 0 4px!important}
@media(max-width:1180px){.chart-tools{gap:3px}.date-controls input{width:88px}.range-controls button{padding:4px 4px;font-size:10px}}
@media(max-width:900px){.chart-tools{overflow-x:auto;justify-content:flex-start}.range-controls{flex:0 0 auto;overflow:visible}.date-controls{flex:0 0 auto}}
#brkFlow{height:calc(100vh - 175px);min-height:420px}
.brk-fallback{height:100%;overflow:auto;border:1px solid #2b4253;border-radius:12px;background:rgba(13,25,35,.55);padding:12px}
.brk-fallback table{width:100%;border-collapse:collapse}
.brk-fallback th,.brk-fallback td{padding:7px 9px;border-bottom:1px solid #2a3d4d;text-align:right}
.brk-fallback th:first-child,.brk-fallback td:first-child{text-align:left}
.brk-fallback td strong{color:#f4f7fa}
#p3 .method-grid .mt{border-left:2px solid rgba(239,189,78,.38);position:relative}
#p3 .method-grid .mt:hover{border-left-color:var(--ac);box-shadow:0 10px 26px rgba(0,0,0,.18)}
.gr>div:hover{transform:none!important}
.gr>div{transition:border-color .18s,box-shadow .18s}
.gr .color-load{animation:cartera-color-load .72s ease-out both}
@keyframes cartera-color-load{0%{filter:saturate(.08);opacity:.58}65%{filter:saturate(.72);opacity:.9}100%{filter:saturate(1);opacity:1}}
@media(max-width:680px){#w .brand{font-size:18px;padding:6px 3px 12px}.nav-heading{font-size:8px;letter-spacing:.06em;padding:7px 4px 2px}.date-controls{width:100%;justify-content:flex-start}.date-controls input{width:108px}}

/* Ganancias futuras: paneles interactivos */
#p6{padding-bottom:14px}
#p6 .fs-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:9px 0}
#p6 .fs-kpi{min-width:0;border:1px solid #2b4050;border-radius:11px;padding:10px 12px;background:linear-gradient(150deg,#152430,#111d27)}
#p6 .fs-kpi .k{font-size:10px;text-transform:uppercase;letter-spacing:.07em;color:#9fb2c1;font-weight:750}
#p6 .fs-kpi .v{font-size:22px;line-height:1.2;font-weight:750;color:#f3f7fa;font-variant-numeric:tabular-nums;margin-top:4px;overflow-wrap:anywhere}
#p6 .fs-kpi .d{font-size:11px;color:#aebfcb;line-height:1.3;margin-top:3px}
#p6 .fs-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:7px 0}
#p6 .fs-controls select{background:#0b151e;color:#eaf0f4;border:1px solid #304657;border-radius:7px;padding:6px 8px}
#p6 .fs-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
#p6 .fs-panel{min-width:0;border:1px solid #2b4050;border-radius:12px;padding:9px;background:linear-gradient(150deg,#14232e,#101c26)}
#p6 .fs-panel h2{margin:2px 0 5px!important;font-size:12px!important;color:#cbd7e1!important}
#p6 .fs-chart{width:100%;height:310px;min-width:0}
#p6 .fs-table-wrap{max-height:480px;overflow:auto;border:1px solid #2b4050;border-radius:10px;margin-top:7px}
#p6 .fs-table{min-width:850px}
#p6 .fs-table th{position:sticky;top:0;z-index:2;background:#13212c;text-align:right;white-space:nowrap}
#p6 .fs-table td{white-space:nowrap}
#p6 .fs-table td:first-child,#p6 .fs-table th:first-child{text-align:left}
#p6 .fs-table a{color:#efbd4e;text-decoration:none}
#p6 .fs-table a:hover{text-decoration:underline}
#p6 .fs-note{font-size:11.5px;color:#9fb2c1;line-height:1.45;margin-top:7px}
@media(max-width:900px){#p6 .fs-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}#p6 .fs-grid{grid-template-columns:1fr}#p6 .fs-chart{height:285px}}
@media(max-width:680px){#p6 .fs-kpi{padding:8px}#p6 .fs-kpi .v{font-size:18px}#p6 .fs-chart{height:260px}#p6 .fs-panel{padding:6px}}

/* Navegación inferior y distribuciones para pantallas móviles */
#p6 .fs-dist-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin-bottom:12px}
#p6 .fs-dist-panel{min-width:0;border:1px solid #2b4050;border-radius:11px;padding:8px;background:linear-gradient(150deg,#14232e,#101c26)}
#p6 .fs-dist-panel h2{margin:1px 0 4px!important;font-size:11px!important}
#p6 .fs-dist-chart{height:220px;width:100%}
@media(max-width:900px){#p6 .fs-dist-grid{grid-template-columns:1fr 1fr}#p6 .fs-dist-panel:last-child{grid-column:1/-1}}
@media(max-width:680px){
 #w{display:block!important;position:relative;height:100vh;height:100dvh;padding:6px!important;overflow:hidden}
 #w .nav{position:fixed!important;left:6px!important;right:6px!important;top:auto!important;bottom:6px!important;width:auto!important;height:56px!important;
  display:flex!important;flex-direction:row!important;align-items:stretch!important;justify-content:space-around!important;gap:1px!important;
  padding:4px!important;z-index:50;background:rgba(16,29,39,.98)!important;backdrop-filter:blur(12px);border-color:#40586a!important}
 #w .brand{display:none!important}
 #w .nav-group,#w .nav-bottom{display:contents!important}
 #w .nav-heading{display:none!important}
 #w .nav button{flex:1 1 0!important;min-width:0!important;width:auto!important;height:100%!important;padding:4px 2px!important;
  font-size:9px!important;line-height:1.12!important;text-align:center!important;white-space:normal!important;
  display:flex!important;align-items:center!important;justify-content:center!important;overflow-wrap:anywhere}
 #w .nav button.on::after{display:none!important}
 #w .pages{height:calc(100dvh - 68px)!important;height:calc(100vh - 68px)!important;padding:0!important;overflow:hidden!important}
 #w .view{height:100%!important;overflow-x:hidden!important;overflow-y:auto!important;padding-bottom:8px}
 #p6 .fs-dist-grid{grid-template-columns:1fr}
 #p6 .fs-dist-panel:last-child{grid-column:auto}
 #p6 .fs-dist-chart{height:210px}
}

/* Ranking visible de las quince reglas y espacio reservado para no recortar el optimizador */
.rebalance-ranking-title{flex:0 0 auto;font-size:10px;line-height:1.2;color:#b9c8d4;margin:4px 0 1px;font-weight:700;letter-spacing:.035em}
.rebalance-ranking-title span{color:#efbd4e;font-weight:500}
#rebalanceRanking{width:100%;height:154px;min-height:154px;flex:0 0 154px}
@media(max-width:900px){
 #opt{height:230px!important;min-height:230px!important;flex:0 0 230px!important}
 #rebalanceRanking{height:180px;min-height:180px;flex:0 0 180px}
 #optNote{max-height:none;overflow:visible}
}
</style>
<div id="w">
<aside class="nav" aria-label="Secciones de la cartera">
 <div class="brand">Finanzas</div>
 <div class="nav-group"><div class="nav-heading">Global</div>
  <button id="nav1" class="on" data-purpose="ajustar la mezcla SPY/QQQ/BRK y ver su exposición consolidada">Cartera</button>
  <button id="nav2" data-purpose="comparar retorno, riesgo y liquidez; explorar combinaciones históricas sin ventas cortas">Comparativa</button>
 </div>
 <div class="nav-group"><div class="nav-heading">Berkshire Hathaway</div>
  <button id="nav4" data-purpose="ver las empresas enlazadas en el directorio oficial de Berkshire Hathaway">Privados</button>
  <button id="nav5" data-purpose="explorar ingresos, gastos y resultados trimestrales publicados por Berkshire">Resultados</button>
 </div>
 <div class="nav-group"><div class="nav-heading">S&P 500</div>
  <button id="nav6" data-purpose="analizar ganancias futuras, valuación y pronósticos de FactSet para el S&amp;P 500">Ganancias futuras</button>
 </div>
 <div class="nav-bottom"><button id="nav3" data-purpose="consultar fuentes, fechas, cálculos y controles">Metodología</button></div>
</aside>
<main class="pages">
<section id="p1" class="view">
<h1 id="tt"></h1><div class="sub" id="st"></div>
<div class="ctl">
 <div class="it S">SPY <input id="rS" type="range" min="0" max="100" step="1"><input id="nS" type="number" min="0" max="100" step="1">%</div>
 <div class="it Q">QQQ <input id="rQ" type="range" min="0" max="100" step="1"><input id="nQ" type="number" min="0" max="100" step="1">%</div>
 <div class="it B">BRK <input id="rB" type="range" min="0" max="100" step="1"><input id="nB" type="number" min="0" max="100" step="1">%</div>
 <button id="es" title="Guarda esta ponderación como base para las próximas consultas en este navegador">Establecer</button><button id="restore" title="Recupera la ponderación guardada con Establecer">Cartera</button><button id="eq">Equiponderar</button>
</div>
<div class="gr">
 <div><h3>Cartera</h3><p id="s1"></p><div id="g1"></div></div>
 <div><h3>Ponderación</h3><p id="s2"></p><div id="g2"></div></div>
 <div><h3>Consolidado</h3><p id="s3"></p><div id="g3"></div></div>
</div>
<h2 id="tableTitle">Tabla completa de la cartera global</h2><div class="sc"><table class="tf" id="tf"></table></div>
</section>
<section id="p2" class="view" style="display:none">
<h1>Comparativa</h1><div class="sub" id="cs"></div>
<div class="ctl" id="cc">
 <span id="chips"></span>
 <label class="it">Otro <select id="cx"></select></label>
 <label class="it">Δ <select id="da"></select> menos <select id="db"></select></label>
 <label class="it"><input type="checkbox" id="lg" style="accent-color:#e5b940"> Log · base 100</label>
  <button id="ce" title="Guarda esta comparativa como base para las próximas consultas en este navegador">Establecer</button><button id="cp">Portafolio</button><button id="cv">Vacío</button>
</div>
<div class="cmp" id="cmp"><div><h2>Estadísticos</h2><table id="ct"></table><div class="opt-head"><h2>Optimización histórica</h2><div class="ctl opt-controls" id="optControls">
 <label class="it" title="El sistema compara reglas históricas y elige la de mejor resultado dentro de la muestra; no predice la frecuencia futura.">Rebalanceo <select id="rebalance"><option value="auto">Mejor resultado histórico</option><option value="none">Sin rebalanceo</option><option value="daily">Diario</option><option value="weekly">Semanal</option><option value="monthly">Mensual</option><option value="2m">Cada 2 meses</option><option value="3m">Trimestral</option><option value="4m">Cada 4 meses</option><option value="6m">Semestral</option><option value="12m">Anual</option><option value="drift">Por desvío</option></select></label>
 <label class="it" id="driftWrap" title="Activa el rebalanceo cuando el volumen de compras (o ventas) necesario para volver al objetivo alcanza este porcentaje del patrimonio">Desvío <input id="drift" type="number" min="0.5" max="30" step="0.5" value="5">%</label>
 <label class="it" title="Costo total aplicado al volumen bruto de compras más ventas en cada rebalanceo; incluye comisión, derechos, impuestos y diferencial de compra y venta">Fricción <input id="fee" type="number" min="0" max="5" step="0.0001" value="0.1815">%</label>
 <label class="it" title="Porcentaje del dividendo bruto que se reinvierte; el resto se considera retenido">Reinversión de dividendos <input id="retention" type="number" min="0" max="100" step="0.5" value="65">%</label>
</div></div><div id="opt"></div><div class="rebalance-ranking-title">Ranking histórico de las 15 reglas <span>· dorado = regla aplicada</span></div><div id="rebalanceRanking"></div><div class="sub" id="optNote"></div></div><div><div class="chart-tools"><div class="date-controls"><label>Desde <input type="date" id="dateFrom"></label><label>Hasta <input type="date" id="dateTo"></label></div><div id="rangeControls" class="range-controls" aria-label="Período analizado"><button type="button" data-period="1d">1d</button><button type="button" data-period="1w">1s</button><button type="button" data-period="1m">1m</button><button type="button" data-period="3m">3m</button><button type="button" data-period="6m">6m</button><button type="button" data-period="ytd">YTD</button><button type="button" data-period="1y">1a</button><button type="button" data-period="3y">3a</button><button type="button" data-period="5y">5a</button><button type="button" data-period="10y">10a</button><button type="button" data-period="all">Todo</button></div></div><div id="cch"></div><div id="ddChart"></div></div></div>
<div class="nt" id="cf"></div>
</section>
<section id="p3" class="view" style="display:none">
<h1>Metodología</h1>
<div class="method-grid">
 <div class="mt"><h4>Objetivo</h4><p id="objectiveText" aria-live="polite"></p></div>
 <div class="mt"><h4>1 · Reconciliación</h4><table class="kp" id="kp"></table></div>
 <div class="mt"><h4>2 · Fuentes y fechas</h4><table class="kp">__FECHAS__</table></div>
 <div class="mt"><h4>3 · Criterios de cálculo</h4>__CRITERIOS__</div>
 <div class="mt"><h4>4 · Controles y salvedades</h4>__SALVEDADES__</div>
 <div class="mt"><h4>5 · Comparativa cuantitativa</h4>__COMPARATIVA__</div>
</div>
</section>
<section id="p4" class="view" style="display:none">
<h1 id="privadosTitle">__TITULO_PRIVADOS__</h1>
<div class="sub">Directorio del sitio oficial; conteo por nombre enlazado único, no por entidad legal. <a href="https://www.berkshirehathaway.com/" target="_blank" rel="noopener">Sitio oficial de Berkshire Hathaway</a>.</div>
<div class="sb">__SUBS__</div>
</section>
<section id="p5" class="view" style="display:none">
<h1 id="brkFinTitle">Resultados BRK</h1>
<div class="sub" id="brkFinSub"></div>
<div class="flow-note" id="brkFinNote"></div>
<div id="brkFlow"></div>
</section>
<section id="p6" class="view" style="display:none">
<h1>Ganancias futuras del S&amp;P 500</h1>
<div class="sub" id="fsSub">Histórico semanal de FactSet Earnings Insight. La serie se reconstruye desde el primer archivo disponible en el repositorio.</div>
<div class="ctl fs-controls">
 <label class="it">Período
  <select id="fsRange">
   <option value="1y">1 año</option><option value="3y">3 años</option>
   <option value="5y">5 años</option><option value="10y">10 años</option>
   <option value="all" selected>Todo el histórico</option>
  </select>
 </label>
 <span class="sub" id="fsStatus" style="margin:0"></span>
</div>
<div class="fs-kpis" id="fsKpis"></div>
<div class="fs-grid">
 <div class="fs-panel"><h2>Precio del índice y EPS forward a 12 meses</h2><div id="fsPriceEps" class="fs-chart"></div></div>
 <div class="fs-panel"><h2>Valuación: Forward P/E</h2><div id="fsPe" class="fs-chart"></div></div>
 <div class="fs-panel"><h2>Precio objetivo y retorno implícito a 12 meses</h2><div id="fsTarget" class="fs-chart"></div></div>
 <div class="fs-panel"><h2>Pronóstico vs. retorno realizado a 12 meses</h2><div id="fsForecast" class="fs-chart"></div></div>
</div>
<h2>Distribuciones históricas</h2>
<div class="fs-dist-grid">
 <div class="fs-dist-panel"><h2>R² precio / EPS</h2><div id="fsR2Hist" class="fs-dist-chart"></div></div>
 <div class="fs-dist-panel"><h2>Forward P/E</h2><div id="fsPEHist" class="fs-dist-chart"></div></div>
 <div class="fs-dist-panel"><h2>Retorno a 12 meses: realizado vs. pronosticado</h2><div id="fsReturnHist" class="fs-dist-chart"></div></div>
</div>
<h2>Histórico extraído de los informes</h2>
<div class="fs-table-wrap"><table id="fsTable" class="fs-table"></table></div>
<div class="fs-note" id="fsMethod">Fuente: FactSet Earnings Insight. Los puntos se muestran con su fecha de publicación real; no se rellenan huecos para los cálculos. Los precios no verificables se excluyen de las métricas de EPS y retornos. El retorno realizado se calcula únicamente cuando existen informes genuinos a ambos lados de una ventana aproximada de 12 meses.</div>
</section>
</main>
</div>

<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
(function(){
const D=__DATA__,M=__META__,PX=__PX__,BF=__BRK_FIN__,F=__FACTSET__||{rows:[]},$=id=>document.getElementById(id);
const errorVisible=e=>{const target=$('st')||$('cs');if(target)target.textContent='Error al inicializar la vista: '+((e&&e.message)||String(e||'desconocido'))+'. Revisá la consola del navegador.';};
window.addEventListener('error',e=>errorVisible(e.error||e.message));
window.addEventListener('unhandledrejection',e=>errorVisible(e.reason));
if(typeof Plotly==='undefined'){$('g2').innerHTML='<p class="w">No se pudo cargar Plotly (requiere acceso a cdn.plot.ly).</p>';return;}
const LS={get:k=>{try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}},set:(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v));return true}catch(e){return false}}};
const CS={S:'#6FA3DB',Q:'#F5973A',B:'#6CBF6A'},BG='#111a20',PAL=['#6FA3DB','#F5973A','#6CBF6A','#E8706A','#6CC4BE','#C08BC4','#F2A7B8','#B08968','#E6C84F','#9C86D0','#8FD18F','#5CCBD8'],COL={'Efectivo':'#54cf7c','Privados BRK':'#a5b4bc','Resto':'#52636b'};
let w=(()=>{const s=LS.get('cg_pesos_v1');return s&&[s.S,s.Q,s.B].every(x=>Number.isInteger(x)&&x>=0)&&s.S+s.Q+s.B===100?{S:s.S,Q:s.Q,B:s.B}:{S:M.w[0],Q:M.w[1],B:M.w[2]};})(),cn=0;
const col=l=>COL[l]||(COL[l]=PAL[cn++%PAL.length]);
const fmtN=(v,d=0)=>Number(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const p1=v=>fmtN(Math.abs(v)<5e-10?0:v,1)+'%',p2=v=>v>1e-10?fmtN(v,2)+'%':'—';
function ajustarAlturas(){
  const filas=window.innerWidth<=680?3:window.innerWidth<=1180?2:1;
  const factor=filas===1?.58:filas===2?.44:.34;
  const h=Math.max(filas===1?180:50,Math.min(480,Math.round((window.innerHeight-200)*factor/filas)));
  ['g1','g2','g3'].forEach(i=>$(i).style.height=h+'px');
}
ajustarAlturas();
function calc(){
  const pb=w.B+w.S*D.bs/100,R=[];
  for(let i=0;i<D.t.length;i++){const S=w.S*D.s[i]/100,Q=w.Q*D.q[i]/100,B=pb*D.b[i]/100,T=S+Q+B;if(T>1e-10)R.push({t:D.t[i],l:D.t[i],n:D.n[i],S:S,Q:Q,B:B,T:T});}
  const E={t:'Efectivo',l:'Efectivo',n:'Efectivo y equivalentes',S:w.S*D.cs/100,Q:w.Q*D.cq/100,B:pb*D.cb/100},P={t:'Privados BRK',l:'Privados BRK',n:'Residual de mercado implícito de Berkshire: capitalización − acciones − efectivo (no es una valuación de negocios)',S:0,Q:0,B:pb*D.bp/100};
  const acc=R.slice().sort((a,b)=>b.T-a.T),sp=[E,P];sp.forEach(x=>x.T=x.S+x.Q+x.B);
  const all=R.concat(sp.filter(x=>x.T>1e-10));all.sort((a,b)=>b.T-a.T||a.l.localeCompare(b.l));
  all.forEach(r=>r.k=(r.S>1e-10)+(r.Q>1e-10)+(r.B>1e-10));
  const on=sp.filter(x=>x.T>1e-10),sel=acc.slice(0,10-on.length).concat(on).sort((a,b)=>b.T-a.T);
  const tot=all.reduce((s,r)=>s+r.T,0),rest=tot-sel.reduce((s,r)=>s+r.T,0);
  return {pb,all,sel,tot,rest,nres:all.length-sel.length};
}
const cfg={displayModeBar:false,responsive:true,scrollZoom:false,doubleClick:false,showAxisDragHandles:false},L0={margin:{l:8,r:8,t:8,b:8},paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',showlegend:false,dragmode:false,font:{size:14,color:'#d0dbe0'},hoverlabel:{bgcolor:'#111a20',bordercolor:'#e5b940',font:{color:'#f3f7f8',size:13}}};
const pie=(lb,vl,cl,t,rot,dom)=>({type:'pie',hole:.58,rotation:rot||0,pull:0,domain:dom||{x:[0,1],y:[0,1]},labels:lb,values:vl,marker:{colors:cl,line:{color:BG,width:2}},sort:false,direction:'clockwise',automargin:true,
  texttemplate:'%{label}<br>%{value:.'+t+'f}%',textposition:'outside',hovertemplate:'%{label}: %{value:.1f}%<extra></extra>'});
function render(){
  const c=calc(),ov=c.all.filter(r=>r.k>1).length,n=[w.S,w.Q,w.B].filter(x=>x>0).length;
  $('tt').innerHTML='Cartera: <span class="S">SPY '+w.S+'%</span> + <span class="Q">QQQ '+w.Q+'%</span> + <span class="B">BRK '+w.B+'%</span>';
  $('st').textContent=c.all.length+' activos · '+ov+' con solapamiento · consulta: '+M.consulta;
  $('s1').textContent=n+(n>1?' asignaciones':' asignación');
  $('s2').textContent=c.sel.length+' primeros activos';
  $('s3').textContent=c.nres?c.sel.length+' primeros y '+c.nres+' en resto':'todos los activos';
  const ks=['S','Q','B'].filter(k=>w[k]>0);
  Plotly.react('g1',[pie(ks.map(k=>({S:'SPY',Q:'QQQ',B:'BRK'}[k])),ks.map(k=>w[k]),ks.map(k=>CS[k]),0,0,{x:[.04,.96],y:[.04,.96]})],L0,cfg);
  const ys=c.sel.map(r=>r.l==='Privados BRK'?'Privados de BRK':r.l),mx=Math.max(...c.sel.map(r=>r.T)),tr=[];
  for(const k of ['S','Q','B'])tr.push({type:'bar',orientation:'h',name:{S:'SPY',Q:'QQQ',B:'BRK'}[k],x:c.sel.map(r=>r[k]),y:ys,marker:{color:CS[k]},customdata:c.sel.map(r=>r.n),
    hovertemplate:'%{customdata}<br>'+{S:'Vía SPY',Q:'Vía QQQ',B:'Vía BRK'}[k]+': %{x:.1f}%<extra></extra>'});
  tr.push({type:'scatter',mode:'text',x:c.sel.map(r=>r.T+mx*.015),y:ys,text:c.sel.map(r=>p1(r.T)),textposition:'middle right',textfont:{color:'#d0dbe0',size:13},showlegend:false,hoverinfo:'skip',cliponaxis:false});
  Plotly.react('g2',tr,Object.assign({},L0,{barmode:'stack',margin:{l:8,r:36,t:8,b:28},
    xaxis:{ticksuffix:'%',gridcolor:'#293841',linecolor:'#293841',zeroline:false,range:[0,mx*1.16],fixedrange:true},
    yaxis:{autorange:'reversed',automargin:true,type:'category',ticks:'outside',ticklen:8,tickcolor:'rgba(0,0,0,0)',fixedrange:true}}),cfg);
  const lb=c.sel.map(r=>r.l).concat(c.rest>1e-9?['Resto']:[]),vl=c.sel.map(r=>r.T).concat(c.rest>1e-9?[c.rest]:[]);
  Plotly.react('g3',[pie(lb,vl,lb.map(col),1,75,{x:[.16,.84],y:[.1,.9]})],L0,cfg);
  const sum=k=>c.all.reduce((s,r)=>s+r[k],0),eff=c.all.find(r=>r.l==='Efectivo'),prv=c.all.find(r=>r.l==='Privados BRK');
  $('kp').innerHTML='<tr><td>Asignación SPY / QQQ / BRK</td><td>'+w.S+'% / '+w.Q+'% / '+w.B+'%</td></tr><tr><td>BRK recibido vía SPY</td><td>'+p1(w.S*D.bs/100)+'</td></tr><tr><td>BRK descompuesto (directo + vía SPY)</td><td>'+p1(c.pb)+'</td></tr>'+
   '<tr><td>Aporte final de SPY / QQQ / BRK</td><td>'+p1(sum('S'))+' / '+p1(sum('Q'))+' / '+p1(sum('B'))+'</td></tr>'+
   '<tr><td>Efectivo / Privados BRK</td><td>'+p1(eff?eff.T:0)+' / '+p1(prv?prv.T:0)+'</td></tr><tr><td><b>Total</b></td><td><b>'+p1(c.tot)+'</b></td></tr>';
  $('tableTitle').textContent='Tabla completa de la cartera global';
  $('tf').innerHTML='<tr><th>N.º</th><th>Símbolo</th><th>Empresa</th><th>SPY</th><th>QQQ</th><th>BRK</th><th>Final</th><th>Fuentes</th></tr>'+
   c.all.map((r,i)=>'<tr><td>'+(i+1)+'</td><td>'+r.t+'</td><td>'+r.n+'</td><td>'+p2(r.S)+'</td><td>'+p2(r.Q)+'</td><td>'+p2(r.B)+'</td><td><b>'+p2(r.T)+'</b></td><td>'+
   [r.S>1e-10?'SPY':'',r.Q>1e-10?'QQQ':'',r.B>1e-10?'BRK':''].filter(Boolean).join(' + ')+'</td></tr>').join('');
  delete cache.CG; if(tab==2&&cmpOK)drawC();
}
let q=0;const go=()=>{cancelAnimationFrame(q);q=requestAnimationFrame(render);};
function sync(){for(const k of ['S','Q','B']){$('r'+k).value=w[k];$('n'+k).value=w[k];}}
function set(k,v){  // enteros que siempre suman 100: SPY reparte entre QQQ y BRK; QQQ solo mueve a BRK; BRK reparte entre SPY y QQQ
  v=Math.max(0,Math.min(100,Math.round(+v||0)));
  if(k==='Q'){v=Math.min(v,100-w.S);w.Q=v;w.B=100-w.S-v;}
  else{const o=k==='S'?['Q','B']:['S','Q'],r=100-v,so=w[o[0]]+w[o[1]],a=so<1?Math.round(r/2):Math.round(r*w[o[0]]/so);w[o[0]]=a;w[o[1]]=r-a;w[k]=v;}
  sync();go();
}
for(const k of ['S','Q','B']){$('r'+k).oninput=e=>set(k,e.target.value);$('n'+k).onchange=e=>set(k,e.target.value);}
const aviso=(b,ok)=>{const t=b.dataset.t||(b.dataset.t=b.textContent);b.textContent=ok?'Guardado ✓':'No se pudo guardar';setTimeout(()=>b.textContent=t,1600);};
$('es').onclick=function(){aviso(this,LS.set('cg_pesos_v1',w));};
$('restore').onclick=()=>{const saved=LS.get('cg_pesos_v1');w=saved&&[saved.S,saved.Q,saved.B].every(x=>Number.isInteger(x)&&x>=0)&&saved.S+saved.Q+saved.B===100?{S:saved.S,Q:saved.Q,B:saved.B}:{S:M.w[0],Q:M.w[1],B:M.w[2]};sync();go();};
$('eq').onclick=()=>{w={S:34,Q:33,B:33};sync();go();};
// ---------------- comparativa cuantitativa ----------------
const CP={CG:'#e5b940',SPY:'#6FA3DB',QQQ:'#F5973A','BRK-A':'#6CBF6A'},LB={CG:'Cartera',SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'},OB=['CG','SPY','QQQ','BRK-A'];
const DIRECCION_DELTA={tot:1,ann:1,dsd:-1,mdd:1,dist:1,rr:1};
const DIRECCION_VALOR={tot:1,ann:1,dsd:-1,mdd:1,dist:1,rr:1,vm:1};
const TONO_RANK={mejor:'rgba(112,220,139,.24)',medio:'rgba(229,185,64,.2)',peor:'rgba(255,117,117,.24)'};
let tab=1,cmpOK=false,C={chk:{CG:1,SPY:1,QQQ:1,'BRK-A':1},x:M.otro||'',dA:'CG',dB:'SPY',period:'all',fee:.1815,retention:65,rebalance:'auto',drift:5,from:'',to:''},lgx=false,ca=0,cb=0,busy=false,bound=false,boundDD=false,N=0,TS=[],MO=[],YM=[],WK=[],REBALANCE_PLAN={kind:'months',months:1,label:'Mensual'};const cache={};
window.addEventListener('resize',()=>{ajustarAlturas();if(tab===1)['g1','g2','g3'].forEach(i=>{try{Plotly.Plots.resize(i)}catch(e){}});else if(tab===2&&cmpOK)drawC();});
const colK=k=>CP[k]||'#B79CED',nmK=k=>LB[k]||k;
const colorDelta=(k,delta,d,a,b)=>{
  if(k==='cor'||k==='beta')return '#a5b4bc';
  const visible=Number(delta.toFixed(d))*DIRECCION_DELTA[k];
  return visible>1e-10?'#6CBF6A':visible< -1e-10?'#ff8585':'#a5b4bc';
};
function puntajeFila(k,v){
  return DIRECCION_VALOR[k]===undefined?NaN:v*DIRECCION_VALOR[k];
}
function coloresFila(k,valores,d){
  const puntos=valores.map(v=>v===null||v===undefined||!Number.isFinite(Number(v))?NaN:puntajeFila(k,Number(Number(v).toFixed(d))));
  const validos=puntos.filter(Number.isFinite),mejor=Math.max(...validos),peor=Math.min(...validos);
  if(validos.length<2||mejor===peor)return puntos.map(()=>'');
  return puntos.map(v=>!Number.isFinite(v)?'':v===mejor?TONO_RANK.mejor:v===peor?TONO_RANK.peor:TONO_RANK.medio);
}
function fin(o){return o;}
function indiceNeto(close,dividendos,retencion=.65){
  if(!Array.isArray(close)||!Array.isArray(dividendos)||close.length<1)return null;
  const dispersos=dividendos.length===0||Array.isArray(dividendos[0]);
  if(!dispersos&&close.length!==dividendos.length)return null;
  const mapa=dispersos?new Map():null;
  if(dispersos){
    let ultimo=-1;
    for(const par of dividendos){
      if(!Array.isArray(par)||par.length!==2)return null;
      const indice=Number(par[0]),importe=Number(par[1]);
      if(!Number.isInteger(indice)||indice<=ultimo||indice<0||indice>=close.length||!Number.isFinite(importe))return null;
      mapa.set(indice,importe);ultimo=indice;
    }
  }
  const p=new Float64Array(close.length);p[0]=100;
  for(let i=1;i<close.length;i++){
    const previo=Number(close[i-1]),cierre=Number(close[i]);
    const dividendo=dispersos?(mapa.get(i)||0):Number(dividendos[i]||0);
    const factor=(cierre+dividendo*retencion)/previo;
    if(!(previo>0&&cierre>0&&Number.isFinite(dividendo)&&factor>0&&Number.isFinite(factor)))return null;
    p[i]=p[i-1]*factor;
  }
  return p;
}
function ser(k){
  if(cache[k])return cache[k];const o=PX.a[k];if(!o)return null;
  const retencion=Number.isFinite(Number(C.retention))?Math.max(0,Math.min(100,Number(C.retention)))/100:.65;
  const neto=Array.isArray(o.c)&&Array.isArray(o.d)?indiceNeto(o.c,o.d,retencion):null;
  const valores=neto||o.v;if(!valores||typeof valores.length!=='number')return null;
  const p=new Float64Array(N).fill(NaN);
  for(let i=0;i<valores.length;i++)p[o.s+i]=valores[i];
  return cache[k]=fin({s:o.s,p:p,netDividend:!!neto});
}
function planManual(){
  const r=C.rebalance;
  if(r==='none')return {kind:'none',label:'Sin rebalanceo'};
  if(r==='daily')return {kind:'daily',label:'Diario'};
  if(r==='weekly')return {kind:'weekly',label:'Semanal'};
  if(r==='monthly')return {kind:'months',months:1,label:'Mensual'};
  if(r==='2m')return {kind:'months',months:2,label:'Cada 2 meses'};
  if(r==='3m')return {kind:'months',months:3,label:'Trimestral'};
  if(r==='4m')return {kind:'months',months:4,label:'Cada 4 meses'};
  if(r==='6m')return {kind:'months',months:6,label:'Semestral'};
  if(r==='12m')return {kind:'months',months:12,label:'Anual'};
  if(r==='drift')return {kind:'drift',drift:Math.max(.5,Math.min(30,Number(C.drift)||5)),label:'Desvío '+(Number(C.drift)||5)+'%'};
  return {kind:'months',months:1,label:'Mensual'};
}
function evaluarFrecuencias(W,returns,days,first){
  if(days<365.25)return [];
  const candidatos=[
    {kind:'none',label:'Sin rebalanceo'},
    {kind:'months',months:12,label:'Anual'},
    {kind:'months',months:6,label:'Semestral'},
    {kind:'months',months:4,label:'Cada 4 meses'},
    {kind:'months',months:3,label:'Trimestral'},
    {kind:'months',months:2,label:'Cada 2 meses'},
    {kind:'months',months:1,label:'Mensual'},
    {kind:'weekly',label:'Semanal'},
    {kind:'daily',label:'Diario'},
    {kind:'drift',drift:20,label:'Desvío 20%'},
    {kind:'drift',drift:15,label:'Desvío 15%'},
    {kind:'drift',drift:10,label:'Desvío 10%'},
    {kind:'drift',drift:7.5,label:'Desvío 7.5%'},
    {kind:'drift',drift:5,label:'Desvío 5%'},
    {kind:'drift',drift:2,label:'Desvío 2%'}
  ];
  const evaluados=[];
  for(const plan of candidatos){
    const m=metricOpt(W,returns,days,first,plan);if(!m)continue;
    const score=m.downsideVol>1e-10?m.cagr/m.downsideVol:(m.cagr>0?Infinity:-Infinity);
    evaluados.push(Object.assign({},plan,{score:score,cagr:m.cagr,downsideVol:m.downsideVol,
      transactionCostInitialPct:m.transactionCostInitialPct,grossTradedInitial:m.grossTradedInitial,
      rebalanceCount:m.rebalanceCount}));
  }
  return evaluados.sort((a,b)=>b.score-a.score||a.rebalanceCount-b.rebalanceCount);
}
function elegirFrecuenciaOptima(W,returns,days,first,evaluados){
  evaluados=evaluados||evaluarFrecuencias(W,returns,days,first);
  if(!evaluados.length)return {kind:'none',label:'Sin rebalanceo',ranking:[]};
  const mejorPuntaje=evaluados[0].score;
  const comparables=evaluados.filter(p=>Number.isFinite(mejorPuntaje)
    ?mejorPuntaje-p.score<=.02:p.score===mejorPuntaje);
  comparables.sort((a,b)=>a.rebalanceCount-b.rebalanceCount||b.score-a.score);
  const mejor=comparables[0];
  const ranking=evaluados.map(p=>({label:p.label,score:p.score,cagr:p.cagr,downsideVol:p.downsideVol,
    rebalanceCount:p.rebalanceCount,transactionCostInitialPct:p.transactionCostInitialPct}));
  return Object.assign({},mejor,{ranking:ranking});
}
function cart(){  // aplica la regla manual o histórica elegida y su costo sobre compras y ventas
  const A=['SPY','QQQ','BRK-A'].map(ser);if(A.some(x=>!x))return null;
  const s=Math.max(...A.map(x=>x.s)),W=[w.S,w.Q,w.B].map(x=>x/100),p=new Float64Array(N).fill(NaN),v=W.slice(),fee=Math.max(0,Math.min(5,Number(C.fee)||0))/100;
  const returns=A.map(o=>{const r=[];for(let i=s+1;i<N;i++)r.push(o.p[i]/o.p[i-1]-1);return r;});
  const days=(TS[N-1]-TS[s])/864e5;
  const ranking=evaluarFrecuencias(W,returns,days,s);
  const planElegido=C.rebalance==='auto'?elegirFrecuenciaOptima(W,returns,days,s,ranking):planManual();
  const metricCartera=metricOpt(W,returns,days,s,planElegido);
  REBALANCE_PLAN=Object.assign({},planElegido,{ranking:ranking.map(p=>({
    label:p.label,score:p.score,cagr:p.cagr,downsideVol:p.downsideVol,
    rebalanceCount:p.rebalanceCount,transactionCostInitialPct:p.transactionCostInitialPct
  }))},metricCartera?{
    transactionCostInitialPct:metricCartera.transactionCostInitialPct,
    grossTradedInitial:metricCartera.grossTradedInitial,
    rebalanceCount:metricCartera.rebalanceCount
  }:{});
  p[s]=100;
  for(let i=s+1;i<N;i++){
    let t=0;for(let k=0;k<3;k++){v[k]*=A[k].p[i]/A[k].p[i-1];t+=v[k];}
    const drift=v.map(value=>value/t);let rebalancear=false,plan=REBALANCE_PLAN;
    if(plan.kind==='daily')rebalancear=true;
    else if(plan.kind==='weekly')rebalancear=WK.length>i&&WK[i]!==WK[i-1];
    else if(plan.kind==='months'){
      const n=Math.max(1,Number(plan.months)||1);
      rebalancear=YM.length>i?Math.floor(YM[i]/n)!==Math.floor(YM[i-1]/n):(n===1&&MO[i]!==MO[i-1]);
    }else if(plan.kind==='drift'){
      const desvio=drift.reduce((sum,value,k)=>sum+Math.abs(value-W[k]),0)/2;
      rebalancear=desvio+1e-12>=Math.max(.5,Number(plan.drift)||5)/100;
    }
    if(rebalancear){const turnover=v.reduce((sum,value,k)=>sum+Math.abs(value/t-W[k]),0);t*=Math.max(0,1-fee*turnover);for(let k=0;k<3;k++)v[k]=t*W[k];}
    p[i]=100*t;
  }
  return fin({s:s,p:p,rebalance:REBALANCE_PLAN,netDividends:A.every(x=>x.netDividend)});
}
const get=k=>k==='CG'?(cache.CG||(cache.CG=cart())):ser(k);
const mean=x=>x.reduce((s,v)=>s+v,0)/x.length,sd=x=>{const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)*(v-m),0)/(x.length-1));};
const fd=i=>{const z=PX.f[i].split('-');return z[2]+'/'+z[1]+'/'+z[0];};
function fm(v,d,u,sg){if(v===null||v===undefined||!isFinite(v))return 'n/d';const n=Number(v.toFixed(d));return (n<0?'−':(sg&&n>0?'+':''))+fmtN(Math.abs(n),d)+(u||'');}
function selK(){
  const s=new Set();OB.forEach(k=>C.chk[k]&&s.add(k));if(C.x)s.add(C.x);s.add(C.dA);s.add(C.dB);
  const o=OB.concat(C.x?[C.x]:[]);
  const a=[...s].filter(k=>get(k)).sort((x,y)=>{const i=o.indexOf(x),j=o.indexOf(y);return (i<0?99:i)-(j<0?99:j);});
  OB.forEach(k=>{if(a.includes(k))C.chk[k]=1;});return a;
}
function stats(keys,a,b,ref){
  const S=keys.map(get),a2=Math.max(a,...S.map(x=>x.s));if(b-a2<1)return null;
  const R=k=>{const p=get(k).p,r=[];for(let i=a2+1;i<=b;i++)r.push(p[i]/p[i-1]-1);return r;};
  const dias=(TS[b]-TS[a2])/864e5,rr=R(ref),mR=mean(rr),res={};let vR=0;rr.forEach(x=>vR+=(x-mR)*(x-mR));
  keys.forEach(k=>{
    const o=get(k),p=o.p,r=R(k),F=r.length/(dias/365.25),tot=p[b]/p[a2]-1;
    const ann=dias>=365.25?Math.pow(1+tot,365.25/dias)-1:NaN,vol=r.length>1?sd(r)*Math.sqrt(F):NaN;
    const riesgoDisponible=r.length>=20;
    const dsd=riesgoDisponible?Math.sqrt(r.reduce((s,x)=>s+(x<0?x*x:0),0)/r.length)*Math.sqrt(F):NaN;
    let mdd=0,pk=-Infinity,ddb=0;for(let i=a2;i<=b;i++){const v=p[i];if(v>pk)pk=v;ddb=(v/pk-1)*100;if(ddb<mdd)mdd=ddb;}
    const mk=mean(r);let cv=0,vk=0;for(let i=0;i<r.length;i++){cv+=(r[i]-mk)*(rr[i]-mR);vk+=(r[i]-mk)*(r[i]-mk);}
    const vmAssets=[['SPY',w.S],['QQQ',w.Q],['BRK-A',w.B]],vmTeorico=vmAssets.every(([ticker,peso])=>peso===0||Number.isFinite((PX.m[ticker]||{}).v))?vmAssets.reduce((sum,[ticker,peso])=>sum+peso*((PX.m[ticker]||{}).v||0)/100,0):null;
    const correlacion=riesgoDisponible&&vk>0&&vR>0?cv/Math.sqrt(vk*vR):NaN;
    const beta=riesgoDisponible&&vR>0?cv/vR:NaN;
    res[k]={tot:tot*100,ann:ann*100,vol:vol*100,dsd:dsd*100,mdd:mdd,dist:ddb,
      rr:Number.isFinite(ann)&&Number.isFinite(dsd)&&dsd>1e-12?ann/dsd:NaN,
      cor:correlacion,beta:beta,vm:k==='CG'?vmTeorico:(PX.m[k]||{}).v};
  });
  return {a2:a2,res:res,dias:dias,n:b-a2};
}
const OPT_BASE=['SPY','QQQ','BRK-A'],OPT_LABELS={SPY:'SPY',QQQ:'QQQ','BRK-A':'BRK'};
function metricOpt(weights,returns,dias,first,planOverride){
  const n=returns[0].length,anios=dias/365.25;if(!n||anios<1)return null;
  const target=weights.slice(),current=weights.slice();
  const plan=planOverride||(typeof REBALANCE_PLAN!=='undefined'&&REBALANCE_PLAN?REBALANCE_PLAN:{kind:'months',months:1,label:'Mensual'});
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
      const volumen=nav*growth*turnover,costo=volumen*fee;
      volumenOperado+=volumen;costoAcumulado+=costo;rebalanceos++;
      r=growth*(1-fee*turnover)-1;
      for(let k=0;k<current.length;k++)current[k]=target[k];
    }else{
      for(let k=0;k<current.length;k++)current[k]=drift[k];
    }
    if(r<=-1)return null;
    nav*=1+r;log+=Math.log1p(r);if(r<0)negativos2+=r*r;
  }
  const downsideVol=Math.sqrt(negativos2/anios),cagr=Math.expm1(log/anios);
  const score=downsideVol>1e-12?cagr/downsideVol:(cagr>0?Infinity:cagr<0?-Infinity:0);
  return Number.isFinite(cagr)&&Number.isFinite(downsideVol)?{
    weights:weights,cagr:cagr,downsideVol:downsideVol,score:score,feeRate:fee*100,
    rebalanceCount:rebalanceos,grossTradedInitial:volumenOperado,
    transactionCostInitialPct:costoAcumulado*100
  }:null;
}
function fronteraEficiente(points){
  const ordenados=points.slice().sort((x,y)=>x.downsideVol-y.downsideVol||y.cagr-x.cagr),frontera=[];
  let mayor=-Infinity;
  for(const p of ordenados)if(p.cagr>mayor+1e-9){frontera.push(p);mayor=p.cagr;}
  return frontera;
}
function markowitz(a,b){
  const keys=OPT_BASE.concat(C.x&&!OPT_BASE.includes(C.x)?[C.x]:[]);
  const series=keys.map(get);if(series.some(x=>!x))return null;
  const first=Math.max(a,...series.map(x=>x.s)),n=b-first;if(n<1)return {short:true,first:first};
  const returns=series.map(x=>{const r=[];for(let i=first+1;i<=b;i++)r.push(x.p[i]/x.p[i-1]-1);return r;});
  const days=(TS[b]-TS[first])/864e5;
  if(days<=0||days<365.25||n<20)return {short:true,first:first,n:n,days:days,keys:keys};
  const points=[],units=20;
  function explorar(pesos,restantes,indice){
    if(indice===keys.length-1){
      const m=metricOpt(pesos.concat(restantes/units),returns,days,first);
      if(m)points.push(m);
      return;
    }
    for(let i=0;i<=restantes;i++)explorar(pesos.concat(i/units),restantes-i,indice+1);
  }
  explorar([],units,0);
  if(!points.length)return null;
  const mejores=points.slice().sort((x,y)=>y.score>x.score?1:y.score<x.score?-1:y.cagr-x.cagr).slice(0,8);
  let best=null;
  for(const inicio of mejores){
    let actual=inicio;
    for(let pass=0;pass<40;pass++){
      let siguiente=actual;
      for(let i=0;i<keys.length;i++)for(let j=0;j<keys.length;j++)if(i!==j&&actual.weights[i]>=.01-1e-9){
        const w=actual.weights.slice();
        w[i]=Math.round((w[i]-.01)*100)/100;w[j]=Math.round((w[j]+.01)*100)/100;
        const m=metricOpt(w,returns,days,first);
        if(m&&m.score>siguiente.score+1e-12)siguiente=m;
      }
      if(siguiente===actual)break;
      actual=siguiente;
    }
    if(!best||actual.score>best.score+1e-12)best=actual;
  }
  const expanded=new Map();
  const agregar=p=>expanded.set(p.weights.map(w=>Math.round(w*100)).join(','),p);
  points.forEach(agregar);
  const semillas=fronteraEficiente(points).concat(best);
  for(const seed of semillas)for(let i=0;i<keys.length;i++)for(let j=0;j<keys.length;j++){
    if(i===j||seed.weights[i]<.01-1e-9)continue;
    const w=seed.weights.slice();
    w[i]=Math.round((w[i]-.01)*100)/100;w[j]=Math.round((w[j]+.01)*100)/100;
    const p=metricOpt(w,returns,days,first);if(p)agregar(p);
  }
  agregar(best);
  const refined=[...expanded.values()];
  return {keys:keys,basePoints:points,points:refined,frontier:fronteraEficiente(refined),
    best:best,days:days,n:n,first:first,returns:returns};
}
function dibujarRankingRebalanceo(){
  const datos=Array.isArray(REBALANCE_PLAN.ranking)?REBALANCE_PLAN.ranking:[];
  const validos=datos.filter(p=>Number.isFinite(p.score));
  if(!validos.length){
    Plotly.purge('rebalanceRanking');
    $('rebalanceRanking').innerHTML='<div style="font-size:10px;color:#9fb2c1;padding:8px 4px">El ranking requiere al menos un año de historia disponible.</div>';
    return;
  }
  $('rebalanceRanking').innerHTML='';
  const activo=REBALANCE_PLAN.label||'';
  const colores=validos.map(p=>p.label===activo?'#efbd4e':'#6f9fca');
  const datosExtra=validos.map(p=>[
    p.cagr*100,p.downsideVol*100,p.rebalanceCount,p.transactionCostInitialPct
  ]);
  const altura=Math.max(140,$('rebalanceRanking').clientHeight||154);
  Plotly.react('rebalanceRanking',[{
    type:'bar',orientation:'h',x:validos.map(p=>p.score),y:validos.map(p=>p.label),
    marker:{color:colores,line:{color:'#0b151e',width:.6}},
    customdata:datosExtra,
    hovertemplate:'<b>%{y}</b><br>Puntaje: %{x:.3f}<br>Rendimiento anual: %{customdata[0]:.2f}%<br>'+
      'Volatilidad negativa: %{customdata[1]:.2f}%<br>Rebalanceos: %{customdata[2]}<br>'+
      'Costo acumulado: %{customdata[3]:.3f}% del capital inicial<extra></extra>'
  }],{
    ...L0,height:altura,showlegend:false,bargap:.18,margin:{l:94,r:10,t:3,b:25},
    xaxis:{title:{text:'Puntaje',font:{size:9}},gridcolor:'#293841',zeroline:true,
      tickformat:'.2f',tickfont:{size:8},fixedrange:true},
    yaxis:{autorange:'reversed',automargin:true,tickfont:{size:9},fixedrange:true}
  },{displayModeBar:false,responsive:true});
}
function drawMarkowitz(a,b){
  get('CG');
  dibujarRankingRebalanceo();
  const result=markowitz(a,b);
  if(!result){
    $('optNote').textContent='Faltan datos de precios para la optimización.';
    const panel=$('opt').parentElement,top=$('opt').getBoundingClientRect().top,bottom=panel.getBoundingClientRect().bottom;
    const noteH=Math.max(30,$('optNote').scrollHeight||$('optNote').offsetHeight);
    const rankH=Math.max(120,$('rebalanceRanking').getBoundingClientRect().height||154);
    const h=Math.max(140,Math.min(420,Math.floor(bottom-top-noteH-rankH-26)));
    $('opt').style.height=h+'px';Plotly.react('opt',[],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}},cfg);return;
  }
  if(result.short){
    $('optNote').textContent='La optimización requiere al menos 1 año de historia y 20 ruedas de datos.';
    const panel=$('opt').parentElement,top=$('opt').getBoundingClientRect().top,bottom=panel.getBoundingClientRect().bottom;
    const noteH=Math.max(30,$('optNote').scrollHeight||$('optNote').offsetHeight);
    const rankH=Math.max(120,$('rebalanceRanking').getBoundingClientRect().height||154);
    const h=Math.max(140,Math.min(420,Math.floor(bottom-top-noteH-rankH-26)));
    $('opt').style.height=h+'px';Plotly.react('opt',[],{...L0,height:h,margin:{l:42,r:8,t:8,b:42}},cfg);return;
  }
  const costo=fmtN(REBALANCE_PLAN.transactionCostInitialPct||0,3);
  const eventos=Number(REBALANCE_PLAN.rebalanceCount)||0;
  $('optNote').textContent='Regla: '+(REBALANCE_PLAN.label||'sin definir')+' · Rebalanceos: '+eventos+
    ' · Fricción: '+fmtN(C.fee,4)+'% por USD operado · Costo acumulado de la regla: '+costo+'% del capital inicial.'
    +(result.n===1?' Muestra de una rueda: resultado orientativo.'
      :result.n<20?' Muestra corta ('+fmtN(result.n,0)+' ruedas): riesgo ruidoso.':'');
  const panel=$('opt').parentElement,top=$('opt').getBoundingClientRect().top,bottom=panel.getBoundingClientRect().bottom;
  const noteH=Math.max(30,$('optNote').scrollHeight||$('optNote').offsetHeight);
  const rankH=Math.max(120,$('rebalanceRanking').getBoundingClientRect().height||154);
  const h=Math.max(140,Math.min(420,Math.floor(bottom-top-noteH-rankH-26)));
  $('opt').style.height=h+'px';
  const punto=(nombre,pesos,color,symbol,position)=>{
    const m=metricOpt(pesos,result.returns,result.days,result.first);if(!m)return null;
    return {
      x:[m.downsideVol*100],y:[m.cagr*100],name:nombre,showlegend:false,
      text:[nombre],textposition:position||'top center',textfont:{size:10,color:'#e4edf3'},
      mode:'markers+text',type:'scatter',cliponaxis:false,
      marker:{size:nombre==='Cartera'?13:10,color:color,symbol:symbol,line:{color:'#0b1116',width:1.2}},
      customdata:[m.transactionCostInitialPct],
      hovertemplate:'<b>'+nombre+'</b><br>Retorno anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<br>Costo acumulado: %{customdata:,.3f}% del capital inicial<extra></extra>'
    };
  };
  const asignaciones=result.keys.map((k,i)=>(OPT_LABELS[k]||k)+': %{customdata['+i+']}%').join('<br>');
  const carteraPesos=result.keys.map(k=>k==='SPY'?w.S/100:k==='QQQ'?w.Q/100:k==='BRK-A'?w.B/100:0);
  const trazas=[
    {x:result.basePoints.map(p=>p.downsideVol*100),y:result.basePoints.map(p=>p.cagr*100),name:'Carteras factibles',mode:'markers',type:'scatter',marker:{size:4,color:'rgba(154,180,188,.38)'},hoverinfo:'skip',showlegend:true},
    {x:result.frontier.map(p=>p.downsideVol*100),y:result.frontier.map(p=>p.cagr*100),customdata:result.frontier.map(p=>p.weights.map(x=>Math.round(x*100))),name:'Frontera eficiente',mode:'lines+markers',type:'scatter',line:{color:'#d0dbe0',width:2.5},marker:{size:5,color:'#d0dbe0'},hovertemplate:'<b>Frontera eficiente</b><br>'+asignaciones+'<br>Retorno anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<extra></extra>',showlegend:true}
  ];
  const posiciones={SPY:'top left',QQQ:'bottom left','BRK-A':'top right'};
  result.keys.forEach((k,i)=>{
    if(!['SPY','QQQ','BRK-A'].includes(k))return;
    const pesos=Array(result.keys.length).fill(0);pesos[i]=1;
    const p=punto(OPT_LABELS[k]||k,pesos,colK(k),'circle',posiciones[k]);if(p)trazas.push(p);
  });
  const eq=punto('Equiponderado',Array(result.keys.length).fill(1/result.keys.length),'#B79CED','diamond','bottom center');
  const cartera=punto('Cartera',carteraPesos,colK('CG'),'hexagon','middle right');
  const mejorPesos=result.best.weights.map(x=>Math.round(x*100)).concat(result.best.transactionCostInitialPct);
  const mejor={
    x:[result.best.downsideVol*100],y:[result.best.cagr*100],name:'Óptimo',showlegend:false,
    text:['Óptimo'],textposition:'top center',textfont:{size:10,color:'#ffb3b3'},
    mode:'markers+text',type:'scatter',cliponaxis:false,
    marker:{size:14,color:'#ff8585',symbol:'star',line:{color:'#0b1116',width:1.2}},
    customdata:[mejorPesos],
    hovertemplate:'<b>Óptimo</b><br>'+result.keys.map((k,i)=>(OPT_LABELS[k]||k)+': %{customdata['+i+']}%').join('<br>')+'<br>Retorno anual: %{y:,.2f}%<br>Volatilidad negativa anual: %{x:,.2f}%<br>Costo acumulado: %{customdata['+result.keys.length+']:,.3f}% del capital inicial<extra></extra>'
  };
  if(eq)trazas.push(eq);if(cartera)trazas.push(cartera);trazas.push(mejor);
  Plotly.react('opt',trazas,Object.assign({},L0,{
    height:h,showlegend:true,legend:{orientation:'h',x:0,y:1.08,xanchor:'left',font:{size:9}},
    margin:{l:44,r:12,t:30,b:48},
    xaxis:{title:{text:'Volatilidad negativa anual',font:{size:11}},ticksuffix:'%',tickformat:',.1f',gridcolor:'#293841',tickfont:{size:10}},
    yaxis:{title:{text:'Retorno anual',font:{size:11}},ticksuffix:'%',tickformat:',.1f',gridcolor:'#293841',tickfont:{size:10}}
  }),{displayModeBar:false,responsive:true});
}
function initC(){
  cmpOK=true;
  if(!PX||!PX.f){$('cs').innerHTML='<span class="w">Datos de precios no disponibles'+(PX&&PX.err?': '+PX.err:'')+'.</span>';$('cc').style.display='none';$('cmp').style.display='none';return;}
  N=PX.f.length;TS=PX.f.map(s=>Date.parse(s+'T00:00:00Z'));MO=PX.f.map(s=>+s.slice(5,7));YM=PX.f.map(s=>Number(s.slice(0,4))*12+Number(s.slice(5,7))-1);WK=PX.f.map(s=>{const d=new Date(s+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));return Math.floor(d.getTime()/604800000);});
  const sv=LS.get('cg_comp_v1');if(sv&&sv.chk&&sv.dA&&sv.dB){C=Object.assign(C,sv);lgx=!!sv.lgx;}
  C.fee=Number.isFinite(Number(C.fee))?Math.max(0,Math.min(5,Number(C.fee))):.1815;
  C.retention=Number.isFinite(Number(C.retention))?Math.max(0,Math.min(100,Number(C.retention))):65;
  if(!['auto','none','daily','weekly','monthly','2m','3m','4m','6m','12m','drift'].includes(C.rebalance))C.rebalance='auto';
  C.drift=Number.isFinite(Number(C.drift))?Math.max(.5,Math.min(30,Number(C.drift))):5;
  C.period=C.period||'all';$('fee').value=C.fee;$('retention').value=C.retention;$('rebalance').value=C.rebalance;$('drift').value=C.drift;$('driftWrap').style.display=C.rebalance==='drift'?'inline-flex':'none';
  if(C.x&&!PX.a[C.x])C.x='';
  const ex=Object.keys(PX.a).filter(k=>!OB.includes(k)).sort(),opts=OB.concat(ex).map(k=>'<option value="'+k+'">'+nmK(k)+'</option>').join('');
  $('chips').innerHTML=OB.map(k=>'<label class="chip" style="color:'+colK(k)+'"><input type="checkbox" data-k="'+k+'">'+nmK(k)+'</label>').join('');
  $('cx').innerHTML='<option value="">ninguno</option>'+ex.map(k=>'<option value="'+k+'">'+k+(PX.m[k]?' · '+PX.m[k].n.slice(0,26):'')+'</option>').join('');
  $('da').innerHTML=opts;$('db').innerHTML=opts;
  document.querySelectorAll('#chips input').forEach(e=>e.onchange=()=>{C.chk[e.dataset.k]=e.checked?1:0;drawC();});
  $('cx').onchange=e=>{C.x=e.target.value;drawC();};$('da').onchange=e=>{C.dA=e.target.value;drawC();};$('db').onchange=e=>{C.dB=e.target.value;drawC();};
  $('lg').onchange=e=>{lgx=e.target.checked;drawC();};
  const actualizarFriccion=()=>{const valor=Number($('fee').value);if(!Number.isFinite(valor))return;C.fee=Math.max(0,Math.min(5,valor));$('fee').value=C.fee;delete cache.CG;drawC();};
  $('fee').oninput=actualizarFriccion;$('fee').onchange=actualizarFriccion;
  $('retention').onchange=()=>{
    const valor=Number($('retention').value);
    if(!Number.isFinite(valor))return;
    C.retention=Math.max(0,Math.min(100,valor));$('retention').value=C.retention;
    Object.keys(cache).forEach(k=>delete cache[k]);drawC();
  };
  $('rebalance').onchange=()=>{C.rebalance=$('rebalance').value;$('driftWrap').style.display=C.rebalance==='drift'?'inline-flex':'none';delete cache.CG;drawC();};
  $('drift').onchange=()=>{C.drift=Math.max(.5,Math.min(30,Number($('drift').value)||5));$('drift').value=C.drift;delete cache.CG;drawC();};
  $('dateFrom').onchange=aplicarFechas;$('dateTo').onchange=aplicarFechas;
  $('ce').onclick=function(){aviso(this,LS.set('cg_comp_v1',Object.assign({},C,{lgx:lgx,fee:C.fee})));};
  $('cp').onclick=()=>{const keep={fee:C.fee,retention:C.retention,rebalance:C.rebalance,drift:C.drift,period:C.period,from:C.from,to:C.to};C=Object.assign({chk:{CG:1,SPY:1,QQQ:1,'BRK-A':1},x:'',dA:'CG',dB:'SPY'},keep);delete cache.CG;drawC();};
  $('cv').onclick=()=>{const keep={fee:C.fee,retention:C.retention,rebalance:C.rebalance,drift:C.drift,period:C.period,from:C.from,to:C.to};C=Object.assign({chk:{CG:0,SPY:0,QQQ:0,'BRK-A':0},x:'',dA:'CG',dB:'SPY'},keep);drawC();};
  $('rangeControls').querySelectorAll('button').forEach(b=>b.onclick=()=>aplicarPeriodo(b.dataset.period));
  $('cch').style.height='0px';
  const k0=selK();ca=Math.max(0,...k0.map(k=>get(k).s));cb=N-1;
  if(C.period==='custom'&&C.from&&C.to){const r=idx(C.from,C.to);ca=Math.max(r[0],...k0.map(k=>get(k).s));cb=Math.min(r[1],N-1);if(cb-ca<1)C.period='all';}
  if(C.period==='custom'){C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();}else aplicarPeriodo(C.period,false);
  drawC();
}
function syncPeriodControls(){
  if(!N)return;
  const desde=$('dateFrom'),hasta=$('dateTo');
  desde.min=hasta.min=PX.f[0];desde.max=hasta.max=PX.f[N-1];
  desde.value=PX.f[Math.max(0,Math.min(N-1,ca))]||PX.f[0];
  hasta.value=PX.f[Math.max(0,Math.min(N-1,cb))]||PX.f[N-1];
  document.querySelectorAll('#rangeControls button').forEach(b=>b.classList.toggle('active',b.dataset.period===C.period));
}
function aplicarPeriodo(periodo,redraw=true){
  const activos=selK();if(!activos.length)return;
  if(periodo==='all')ca=Math.max(0,...activos.map(k=>get(k).s));
  else if(periodo==='1d')ca=Math.max(cb-1,...activos.map(k=>get(k).s));
  else{
    const fin=new Date(PX.f[cb]+'T00:00:00Z'),inicio=new Date(fin);
    if(periodo==='1w')inicio.setUTCDate(inicio.getUTCDate()-7);
    else if(periodo==='ytd')inicio.setUTCMonth(0,1);
    else{
      const meses={'1m':1,'3m':3,'6m':6,'1y':12,'3y':36,'5y':60,'10y':120}[periodo];if(!meses)return;
      const dia=inicio.getUTCDate();inicio.setUTCDate(1);inicio.setUTCMonth(inicio.getUTCMonth()-meses);
      const ultimo=new Date(Date.UTC(inicio.getUTCFullYear(),inicio.getUTCMonth()+1,0)).getUTCDate();
      inicio.setUTCDate(Math.min(dia,ultimo));
    }
    ca=Math.max(idx(inicio.toISOString().slice(0,10),PX.f[cb])[0],...activos.map(k=>get(k).s));
  }
  if(cb-ca<1)return;
  C.period=periodo;C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();
  if(redraw)drawC();
}
function aplicarFechas(){
  const desde=$('dateFrom').value,hasta=$('dateTo').value,activos=selK();
  if(!desde||!hasta||!activos.length)return;
  const r=idx(desde,hasta),a=Math.max(r[0],...activos.map(k=>get(k).s)),b=Math.min(r[1],N-1);
  if(b-a<1){syncPeriodControls();return;}
  ca=a;cb=b;C.period='custom';C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();drawC();
}
function idx(x0,x1){const t0=Date.parse(String(x0).slice(0,19).replace(' ','T')+'Z'),t1=Date.parse(String(x1).slice(0,19).replace(' ','T')+'Z');let a=0,b=N-1;while(a<N-1&&TS[a]<t0)a++;while(b>0&&TS[b]>t1)b--;return [a,b];}
function drawC(){
  if(!cmpOK||!PX||!PX.f)return;
  const keys=selK(),ref=C.dB;
  $('da').value=C.dA;$('db').value=C.dB;$('cx').value=C.x;$('lg').checked=lgx;$('rebalance').value=C.rebalance;$('drift').value=C.drift;$('driftWrap').style.display=C.rebalance==='drift'?'inline-flex':'none';
  document.querySelectorAll('#chips input').forEach(e=>e.checked=!!C.chk[e.dataset.k]);
  if(keys.length<2||!get(ref)||!get(C.dA)){$('cs').innerHTML='<span class="w">Faltan datos de precios para los activos elegidos.</span>';drawMarkowitz(ca,cb);return;}
  const st=stats(keys,ca,cb,ref);if(!st){$('cs').innerHTML='<span class="w">Rango sin datos comunes suficientes: ampliarlo.</span>';drawMarkowitz(ca,cb);return;}
  const a2=st.a2,res=st.res;ca=a2;syncPeriodControls();
  $('cs').textContent='Rango analizado: '+fd(a2)+' a '+fd(cb)+' · '+(st.dias/365.25).toFixed(1)+' años · '+st.n+' ruedas';
  const R=[['Retorno total','tot',0,'%',1],['Rendimiento anual','ann',1,'%',1],['Volatilidad negativa anual','dsd',1,'%',1],
    ['Máxima caída del rango','mdd',0,'%',1],['Distancia al máximo','dist',1,'%',1],['Rendimiento/Volatilidad negativa','rr',2,'',1],
    ['Correlación vs. '+nmK(ref),'cor',2,'',1],['Beta vs. '+nmK(ref),'beta',2,'',1]];
  const ayudaDelta='Δ = '+nmK(C.dA)+' − '+nmK(C.dB);
  let h='<tr><th></th>'+keys.map(k=>'<th style="color:'+colK(k)+'">'+nmK(k)+'</th>').join('')+
    '<th title="'+ayudaDelta+'" aria-label="'+ayudaDelta+'">Δ <span class="delta-help" aria-hidden="true">?</span></th></tr>';
  for(const [l,k,d,u,dl] of R){
    const valores=keys.map(x=>res[x][k]);
    const neutral=k==='cor'||k==='beta';
    const colores=neutral?keys.map(()=>''):coloresFila(k,valores,d);
    h+='<tr><td>'+l+'</td>'+keys.map((x,i)=>{const v=valores[i],estilo=colores[i]?' style="background-color:'+colores[i]+'"':'';return '<td'+estilo+'>'+fm(v,d,u)+'</td>';}).join('');
    const delta=res[C.dA][k]-res[C.dB][k],deltaEstilo=neutral?' style="color:#a5b4bc"':
      (dl?' style="color:'+colorDelta(k,delta,d,res[C.dA][k],res[C.dB][k])+'"':'');
    const deltaFmt=dl?fm(delta,d,u,true):'';
    h+='<td><b'+deltaEstilo+'>'+deltaFmt+'</b></td></tr>';
  }
    $('ct').innerHTML=h;

  const faltanDividendos=[...new Set(['SPY','QQQ','BRK-A',...keys.filter(k=>k!=='CG')].filter(t=>!PX.a[t]||!Array.isArray(PX.a[t].c)||!Array.isArray(PX.a[t].d)))];
  const notaDividendos=faltanDividendos.length
    ?'<div class="w">Retención de dividendos todavía no aplicada a '+faltanDividendos.join(', ')+': el caché de precios vigente no trae cierre y dividendos. Hasta la próxima extracción se conserva el retorno total bruto; no se presenta como neto.</div>'
    :'<div>Dividendos: se reinvierte el '+fmtN(C.retention,1)+'% de cada distribución; '+fmtN(100-C.retention,1)+'% es la retención efectiva asumida.</div>';
  $('cf').innerHTML='<div>'+keys.map(k=>'<b style="color:'+colK(k)+'">'+nmK(k)+'</b>: '+(k==='CG'?'SPY '+w.S+'% · QQQ '+w.Q+'% · BRK '+w.B+'%, rebalanceo '+(REBALANCE_PLAN.label||'según regla')+' · fricción '+Number(C.fee).toFixed(4)+'% sobre compras + ventas':((PX.m[k]||{}).n||k)+' · '+((PX.m[k]||{}).c||'s/d'))).join(' &nbsp;|&nbsp; ')+'</div>'+
    '<div>Frecuencia aplicada: '+(REBALANCE_PLAN.label||'sin definir')+'. Fricción total sobre el monto bruto operado (compras y ventas): '+Number(C.fee).toFixed(4)+'% por cada USD negociado. Fuente de precios: Yahoo Finance.</div>'+
    notaDividendos+
    '<div>Retorno anual compuesto por días corridos. Volatilidad negativa anualizada: raíz de la suma de cuadrados de retornos diarios negativos dividida por años observados. Negociado: cierre × volumen, promedio de 60 ruedas; Cartera usa el promedio ponderado teórico.</div>'+
    keys.filter(k=>(PX.m[k]||{}).w).map(k=>'<div class="w">Aviso: '+nmK(k)+' es un '+PX.m[k].w+'</div>').join('')+
    (new Set(keys.filter(k=>k!=='CG').map(k=>(PX.m[k]||{}).c)).size>1?'<div class="w">Aviso: monedas distintas entre los activos elegidos; la comparación mezcla efecto cambiario.</div>':'');
  drawMarkowitz(ca,cb);
  const ys=[];let lo=Infinity,hi=-Infinity;
  keys.forEach(k=>{
    const o=get(k),y=new Array(N).fill(null),b0=o.p[a2];
    for(let i=a2;i<N;i++){
      const valor=lgx?100*o.p[i]/b0:(o.p[i]/b0-1)*100;y[i]=valor;
      if(i<=cb){if(valor<lo)lo=valor;if(valor>hi)hi=valor;}
    }
    ys.push(y);
  });
  const pad=(hi-lo)*.06||1,rg=lgx?[Math.log10(lo/1.04),Math.log10(hi*1.04)]:[lo-pad,hi+pad];
  const tr=keys.map((k,i)=>({
    x:PX.f,y:ys[i],name:nmK(k),type:'scatter',mode:'lines',connectgaps:false,
    line:{color:colK(k),width:k==='CG'?2.8:1.7},
    hovertemplate:'%{fullData.name}: %{y:,.1f}'+(lgx?'':'%')+'<extra></extra>'
  }));
  // Marca del último valor dentro del rango: además del cursor unificado, permite leer cada cierre de un vistazo.
  keys.forEach((k,i)=>{
    const v=ys[i][cb];
    if(v===null||v===undefined||!Number.isFinite(v))return;
    tr.push({x:[PX.f[cb]],y:[v],name:nmK(k)+' · último',type:'scatter',mode:'markers+text',
      text:[fmtN(v,1)+(lgx?'':'%')],textposition:'middle right',showlegend:false,
      marker:{size:6,color:colK(k),line:{color:'#09131c',width:1}},
      textfont:{size:9,color:colK(k)},hovertemplate:'<b>'+nmK(k)+'</b><br>Último: %{y:,.2f}'+(lgx?'':'%')+'<extra></extra>'});
  });
  // Caída desde máximo, reiniciada en el mismo comienzo del rango analizado.
  const trDD=keys.map(k=>{
    const serie=get(k).p,dd=new Array(N).fill(null);let pico=-Infinity;
    for(let i=a2;i<N;i++){if(!Number.isFinite(serie[i]))continue;pico=Math.max(pico,serie[i]);dd[i]=(serie[i]/pico-1)*100;}
    return {x:PX.f,y:dd,name:nmK(k),type:'scatter',mode:'lines',connectgaps:false,
      line:{color:colK(k),width:k==='CG'?2.4:1.5},
      hovertemplate:'%{fullData.name}: %{y:.1f}%<extra></extra>'};
  });
  const ax={gridcolor:'#293841',linecolor:'#293841',zeroline:false,showspikes:true,spikemode:'across',
    spikethickness:1,spikecolor:'#a5b4bc',spikedash:'dot',hoverformat:'%d/%m/%Y',type:'date',
    minallowed:PX.f[0],maxallowed:PX.f[N-1]};
  const lay=Object.assign({},L0,{
    dragmode:'pan',margin:{l:62,r:18,t:12,b:44},hovermode:'x unified',
    xaxis:Object.assign({},ax,{range:[PX.f[ca],PX.f[cb]],automargin:true}),
    yaxis:{
      domain:[0,1],type:lgx?'log':'linear',range:rg,ticksuffix:lgx?'':'%',
      tickformat:',.1f',title:{text:lgx?'Valor de 100 invertidos':'Retorno total acumulado (%)',font:{size:12}},
      gridcolor:'#293841',zeroline:!lgx,zerolinecolor:'#52636b',fixedrange:true,automargin:true
    }
  });
  const drawLayout={...L0,height:Math.max(145,$('ddChart').clientHeight||165),margin:{l:62,r:18,t:4,b:34},
    hovermode:'x unified',showlegend:false,
    xaxis:Object.assign({},ax,{range:[PX.f[ca],PX.f[cb]],automargin:true,showticklabels:true}),
    yaxis:{title:{text:'Caída desde máximo',font:{size:10}},ticksuffix:'%',tickformat:',.1f',
      gridcolor:'#293841',zeroline:true,zerolinecolor:'#52636b',fixedrange:true,automargin:true}};
  busy=true;
  Promise.all([
    Plotly.react('cch',tr,lay,{displayModeBar:false,responsive:true,scrollZoom:true,doubleClick:false}),
    Plotly.react('ddChart',trDD,drawLayout,{displayModeBar:false,responsive:true,scrollZoom:true,doubleClick:false})
  ]).then(()=>{
    busy=false;
    const syncRange=e=>{
      if(busy)return;let x0,x1,full=false;
      if(e['xaxis.range[0]']!==undefined){x0=e['xaxis.range[0]'];x1=e['xaxis.range[1]'];}
      else if(e['xaxis.range']){x0=e['xaxis.range'][0];x1=e['xaxis.range'][1];}
      else if(e['xaxis.autorange'])full=true;
      if(x0===undefined&&!full)return;
      const activos=selK(),inicio=full?Math.max(0,...activos.map(k=>get(k).s)):0,r=full?[inicio,N-1]:idx(x0,x1);
      if(r[1]-r[0]<1)return;
      ca=r[0];cb=r[1];C.period=full?'all':'custom';C.from=PX.f[ca];C.to=PX.f[cb];syncPeriodControls();drawC();
    };
    if(!bound){bound=true;$('cch').on('plotly_relayout',syncRange);}
    if(!boundDD){boundDD=true;$('ddChart').on('plotly_relayout',syncRange);}
  });
}
function animarCartera(){['g1','g2','g3'].forEach(id=>{const el=$(id);el.classList.remove('color-load');void el.offsetWidth;el.classList.add('color-load');el.addEventListener('animationend',()=>el.classList.remove('color-load'),{once:true});});}
function show(n){
  tab=n;for(let i=1;i<=6;i++){$('p'+i).style.display=i===n?'':'none';$('nav'+i).className=i===n?'on':'';}
  if(n===2){if(!cmpOK)initC();else drawC();setTimeout(()=>{try{Plotly.Plots.resize('cch');Plotly.Plots.resize('ddChart')}catch(e){}},30);}
  else if(n===1){render();animarCartera();setTimeout(()=>['g1','g2','g3'].forEach(i=>{try{Plotly.Plots.resize(i)}catch(e){}}),30);}
  else if(n===3)renderObjetivo();
  else if(n===5)renderBrkFinanzas();
  else if(n===6)renderGanancias();
}
function renderObjetivo(){
  const areas=[...document.querySelectorAll('.nav button[data-purpose]')]
    .map(b=>{const p=b.dataset.purpose.trim();return p?b.textContent.trim()+': '+p:'';}).filter(Boolean);
  $('objectiveText').textContent=areas.length?'Esta herramienta permite '+areas.join('; ')+'.':'No hay secciones disponibles para describir.';
}
function renderBrkFinanzas(){
  const box=$('brkFinNote');
  if(!BF||BF.err){
    $('brkFinSub').textContent='Datos trimestrales no disponibles.';
    box.textContent='No se pudo validar el informe oficial: '+((BF&&BF.err)||'respuesta vacía');
    Plotly.purge('brkFlow');$('brkFlow').innerHTML='';return;
  }
  const [anio,mes,dia]=BF.corte.split('-');
  $('brkFinSub').textContent=BF.periodo+' · cierre '+dia+'/'+mes+'/'+anio+' · comparación '+BF.comparacion+' · importes en miles de millones de USD';
  const puedeMostrarOperacion=BF.actual.ingresos>=0&&BF.actual.gastos>=0&&BF.operativo>=0;
  box.textContent=BF.puente_completo
    ?'Ingresos segmentados y resultado consolidado, conciliados con el informe oficial.'
    :!BF.segmentos_no_negativos
      ?'Hay ingresos segmentados negativos; no se representan como flujos positivos. Se conserva el detalle en una tabla.'
      :!puedeMostrarOperacion
        ?'El resultado operativo no admite un puente positivo completo; se muestran solo los flujos conciliables.'
        :'Hay partidas negativas fuera del tramo operativo; el Sankey se limita a ingresos y resultado operativo, sin flujos inventados.';
  if(/^https:\/\/www\.berkshirehathaway\.com\/[^?#]+\.pdf(?:\?[^#]*)?$/i.test(BF.fuente)){
    const link=document.createElement('a');link.href=BF.fuente;link.target='_blank';link.rel='noopener';link.textContent='Abrir informe oficial';
    box.appendChild(document.createTextNode(' '));box.appendChild(link);
  }
  const compacto=window.innerWidth<900,height=Math.max(420,window.innerHeight-(compacto?210:165));
  const fmtG=v=>(v<0?'−':'')+fmtN(Math.abs(v/1000),1);
  const fmtPct=(c,p)=>{
    if(p===0)return 'interanual s/d';
    const cambio=Number(((c-p)/Math.abs(p)*100).toFixed(1));
    return (cambio>0?'+':cambio<0?'−':'')+fmtN(Math.abs(cambio),1)+'% interanual';
  };
  $('brkFlow').style.height=height+'px';
  if(!BF.segmentos_no_negativos){
    const filas=BF.segmentos.map(x=>[x.nombre,x.actual,x.anterior]);
    [['Ingresos totales','ingresos'],['Costos y gastos','gastos'],['Ganancias de inversión','ganancias_inversion'],
      ['Resultado antes de impuestos','antes_impuestos'],['Impuestos','impuestos'],['Ganancia neta atribuible a BRK','atribuible']]
      .forEach(([nombre,k])=>filas.push([nombre,BF.actual[k],BF.anterior[k]]));
    Plotly.purge('brkFlow');
    $('brkFlow').innerHTML='<div class="brk-fallback"><table><thead><tr><th>Concepto</th><th>Actual</th><th>Anterior</th><th>Variación interanual</th></tr></thead><tbody>'+
      filas.map(x=>'<tr><td><strong>'+x[0]+'</strong></td><td><strong>'+fmtG(x[1])+'</strong></td><td>'+fmtG(x[2])+'</td><td>'+fmtPct(x[1],x[2])+'</td></tr>').join('')+'</tbody></table></div>';
    return;
  }
  const nombresGrafico={
    'Energía (BHE)':'BHE','Manufactura':'Manufactura','Servicios y comercio minorista':'Servicios / retail',
    'Seguros, corporativo y otros':'Seguros y otros','Ingresos totales':'Ingresos totales',
    'Costos y gastos':'Costos y gastos','Ingresos menos gastos':'Resultado operativo',
    'Ganancias de inversión':'Ganancias de inversión','Resultado antes de participadas':'Antes de participadas',
    'Método de participación':'Participadas','Resultado antes de impuestos':'Antes de impuestos',
    'Ganancia neta':'Ganancia neta','No controlantes':'No controlantes',
    'Atribuible a accionistas BRK':'Atribuible a BRK'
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
      flowColors.push('rgba('+rgb.join(',')+',.40)');
      flowComparisons.push([fmtG(value),fmtG(prior),fmtPct(value,prior)]);
    }
  };
  const seg=BF.segmentos.map((x,i)=>addNode(x.nombre,x.actual,x.anterior,'#2637a5',.015,.055+i*.135));
  const revenue=addNode('Ingresos totales',BF.actual.ingresos,BF.anterior.ingresos,'#172a9b',.20,.48);
  BF.segmentos.forEach((x,i)=>addFlow(seg[i],revenue,x.actual,x.anterior));
  if(puedeMostrarOperacion){
    const cost=addNode('Costos y gastos',BF.actual.gastos,BF.anterior.gastos,'#cc3037',.40,.22);
    addFlow(revenue,cost,BF.actual.gastos,BF.anterior.gastos);
    const operating=addNode('Ingresos menos gastos',BF.operativo,BF.anterior.ingresos-BF.anterior.gastos,'#159b58',.40,.73);
    addFlow(revenue,operating,BF.operativo,BF.anterior.ingresos-BF.anterior.gastos);
    if(BF.puente_completo){
      const gains=addNode('Ganancias de inversión',BF.actual.ganancias_inversion,BF.anterior.ganancias_inversion,'#5cb77b',.59,.10);
      const beforeEquity=addNode('Resultado antes de participadas',BF.actual.antes_equity,BF.anterior.antes_equity,'#71bd8b',.59,.50);
      const equity=addNode('Método de participación',BF.actual.equity,BF.anterior.equity,'#87c89b',.59,.90);
      const pretax=addNode('Resultado antes de impuestos',BF.actual.antes_impuestos,BF.anterior.antes_impuestos,'#149b50',.77,.50);
      const tax=addNode('Impuestos',BF.actual.impuestos,BF.anterior.impuestos,'#d31d27',.91,.20);
      const net=addNode('Ganancia neta',BF.actual.neto,BF.anterior.neto,'#22a24e',.91,.73);
      const noncontrolling=addNode('No controlantes',BF.actual.no_controlantes,BF.anterior.no_controlantes,'#98a8b4',.985,.34);
      const attributable=addNode('Atribuible a accionistas BRK',BF.actual.atribuible,BF.anterior.atribuible,'#27a54f',.985,.80);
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
  Plotly.react('brkFlow',[{type:'sankey',arrangement:'fixed',
    node:{label:labels,customdata:cd,x:nodeX,y:nodeY,pad:compacto?24:34,thickness:compacto?16:21,line:{color:'#344e5e',width:1.2},color:colors,
      hovertemplate:'<b>%{customdata[0]}</b><br>Actual: <b>%{customdata[1]}</b><br>Anterior: %{customdata[2]}<br>Variación: %{customdata[3]}<extra></extra>'},
    link:{source:sources,target:targets,value:flows,customdata:flowComparisons,color:flowColors,
      hovertemplate:'Actual: %{customdata[0]}<br>Anterior: %{customdata[1]}<br>Variación interanual: %{customdata[2]}<extra></extra>'}
  }],{...L0,height:height,margin:{l:14,r:compacto?20:205,t:18,b:16},font:{size:compacto?11:14,color:'#e4edf3'},hoverlabel:{bgcolor:'#142330',bordercolor:'#efbd4e',font:{color:'#f4f7fa',size:13}}},cfg);
}

let fsRango='all';
const fsEsc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fsFecha=s=>new Date(String(s)+'T00:00:00Z');
const fsNum=(v,d=1,suf='')=>v===null||v===undefined||!Number.isFinite(Number(v))?'n/d':fmtN(Number(v),d)+suf;
const fsPct=(v,d=1)=>v===null||v===undefined||!Number.isFinite(Number(v))?'n/d':(Number(v)>0?'+':'')+fmtN(Number(v),d)+'%';
const fsCuantil=(a,q)=>{if(!a.length)return NaN;const x=a.slice().sort((u,v)=>u-v),z=(x.length-1)*q,i=Math.floor(z),f=z-i;return x[i]*(1-f)+(x[Math.min(i+1,x.length-1)]||0)*f;};
const fsMedia=a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:NaN;
const fsCorr=(a,b)=>{
 if(a.length<4||a.length!==b.length)return NaN;
 const ma=fsMedia(a),mb=fsMedia(b);let xy=0,xx=0,yy=0;
 for(let i=0;i<a.length;i++){const x=a[i]-ma,y=b[i]-mb;xy+=x*y;xx+=x*x;yy+=y*y;}
 return xx>0&&yy>0?xy/Math.sqrt(xx*yy):NaN;
};
function fsForecastPairs(rows){
 const pares=[];
 for(let i=0;i<rows.length;i++){
  const a=rows[i];if(a.p===null||a.r===null)continue;
  const objetivo=new Date(fsFecha(a.d));objetivo.setUTCDate(objetivo.getUTCDate()+365);
  let mejor=-1,diff=Infinity;
  for(let j=i+1;j<rows.length;j++){
   const b=rows[j];if(b.p===null)continue;
   const delta=Math.abs(fsFecha(b.d)-objetivo)/864e5;
   if(delta<diff){diff=delta;mejor=j;}
   if(fsFecha(b.d)>objetivo&&delta>diff)break;
  }
  if(mejor>=0&&diff<=10){
   const b=rows[mejor],real=(b.p/a.p-1)*100;
   if(Number.isFinite(real))pares.push({d:a.d,f:a.r,a:real,fechaReal:b.d});
  }
 }
 return pares;
}
function fsR2NoSolapado(rows,ventana=5){
 const idx=rows.map(r=>r.d),bp=new Array(rows.length).fill(-1),dp=new Array(rows.length).fill(NaN),de=new Array(rows.length).fill(NaN);
 for(let i=0;i<rows.length;i++){
  const r=rows[i];if(r.p===null||r.eps===null)continue;
  const objetivo=new Date(fsFecha(r.d));objetivo.setUTCDate(objetivo.getUTCDate()-365);
  let mejor=-1,diff=Infinity;
  for(let j=i-1;j>=0;j--){
   const p=rows[j];if(p.p===null||p.eps===null)continue;
   const delta=Math.abs(fsFecha(p.d)-objetivo)/864e5;
   if(delta<diff){diff=delta;mejor=j;}
   if(fsFecha(p.d)<objetivo&&delta>diff)break;
  }
  if(mejor>=0&&diff<=10){
   bp[i]=mejor;dp[i]=Math.log(r.p/rows[mejor].p);de[i]=Math.log(r.eps/rows[mejor].eps);
  }
 }
 const valores=[];
 const desde=Math.max(0,rows.length-52);
 for(let i=desde;i<rows.length;i++){
  const x=[],y=[];let j=i;
  while(j>=0&&x.length<ventana&&bp[j]>=0&&Number.isFinite(dp[j])&&Number.isFinite(de[j])){
   x.push(dp[j]);y.push(de[j]);j=bp[j];
  }
  if(x.length>=4){const c=fsCorr(x,y);if(Number.isFinite(c))valores.push(c*c);}
 }
 return {actual:valores.length?valores[valores.length-1]:NaN,mediana:fsCuantil(valores,.5),n:valores.length,serie:valores};
}
function fsKpi(etiqueta,valor,detalle){
 return '<div class="fs-kpi"><div class="k">'+etiqueta+'</div><div class="v">'+valor+'</div><div class="d">'+(detalle||'')+'</div></div>';
}
function renderGanancias(){
 const filas=Array.isArray(F.rows)?F.rows:[];
 if(!filas.length){
  $('fsSub').textContent='No hay una base histórica de FactSet disponible todavía.';
  $('fsStatus').textContent='La extracción se genera desde factset.py y se persiste en data/.';
  $('fsKpis').innerHTML=fsKpi('Estado','Sin datos','La base se completa en las corridas diarias de GitHub Actions.');
  ['fsPriceEps','fsPe','fsTarget','fsForecast','fsR2Hist','fsPEHist','fsReturnHist'].forEach(id=>Plotly.react(id,[],Object.assign({},L0,{height:260}),{responsive:true,displayModeBar:false}));
  $('fsTable').innerHTML='<tr><td>La serie todavía no está disponible.</td></tr>';return;
 }
 const ultimo=filas[filas.length-1],fin=fsFecha(ultimo.d);
 const meses={'1y':12,'3y':36,'5y':60,'10y':120};
 let inicio=new Date(fin);
 if(fsRango!=='all')inicio.setUTCMonth(inicio.getUTCMonth()-meses[fsRango]);
 const datos=filas.filter(r=>fsFecha(r.d)>=inicio);
 const peDatos=datos.filter(r=>r.pe!==null&&r.pe>0);
 const pDatos=datos.filter(r=>r.p!==null&&r.eps!==null);
 const actualPE=peDatos.length?peDatos[peDatos.length-1].pe:null;
 const peValores=peDatos.map(r=>r.pe);
 const p10=fsCuantil(peValores,.10),p50=fsCuantil(peValores,.50),p90=fsCuantil(peValores,.90);
 const ranking=actualPE===null||!peValores.length?NaN:100*peValores.filter(x=>x<=actualPE).length/peValores.length;
 const ultimaEPS=pDatos.length?pDatos[pDatos.length-1]:null;
 let epsYoY=null;
 if(ultimaEPS){
  const objetivo=new Date(fsFecha(ultimaEPS.d));objetivo.setUTCDate(objetivo.getUTCDate()-365);
  let previo=null,diff=Infinity;
  for(const r of pDatos){if(fsFecha(r.d)>=fsFecha(ultimaEPS.d))break;const z=Math.abs(fsFecha(r.d)-objetivo)/864e5;if(z<diff){diff=z;previo=r;}}
  if(previo&&diff<=14&&previo.eps>0)epsYoY=(ultimaEPS.eps/previo.eps-1)*100;
 }
 const ultimoObjetivo=filas.slice().reverse().find(r=>r.p!==null&&r.eps!==null&&r.t!==null);
 const retornoActual=ultimoObjetivo?(ultimoObjetivo.t/ultimoObjetivo.p-1)*100:null;
 const g0=filas.slice().reverse().find(r=>r.g0!==null);
 const g1=filas.slice().reverse().find(r=>r.g1!==null&&fsFecha(r.d).getUTCFullYear()===fin.getUTCFullYear());
 const pares=fsForecastPairs(filas).filter(x=>fsFecha(x.d)>=inicio);
 const bias=pares.length?fsMedia(pares.map(x=>x.a-x.f)):NaN;
 const mae=pares.length?fsMedia(pares.map(x=>Math.abs(x.a-x.f))):NaN;
 const corr=fsCorr(pares.map(x=>x.f),pares.map(x=>x.a));
 const maePlano=pares.length?fsMedia(pares.map(x=>Math.abs(x.a-fsMedia(pares.map(y=>y.f))))):NaN;
 const r2=fsR2NoSolapado(filas,5);
 const nAnios=pares.length>1?(fsFecha(pares[pares.length-1].fechaReal)-fsFecha(pares[0].d))/864e5/365.25:NaN;
 let tasaCY1=g1?g1.g1:null,fuenteTasa=g1?'FactSet CY siguiente ('+g1.d+')':'';
 if(tasaCY1===null&&epsYoY!==null){tasaCY1=epsYoY;fuenteTasa='variación interanual del EPS forward';}
 const fechaBaseEPS=fsFecha(ultimoObjetivo?ultimoObjetivo.d:(ultimaEPS?ultimaEPS.d:ultimo.d));
 const finAnio=Date.UTC(fechaBaseEPS.getUTCFullYear(),11,31),pesoAnio=Math.max(0,Math.min(1,(finAnio-fechaBaseEPS.getTime())/(365.25*864e5)));
 const factorEPS=tasaCY1!==null&&tasaCY1>-100
   ?(1+tasaCY1/100)*(pesoAnio+(1-pesoAnio)*(1+tasaCY1/100))/(pesoAnio+(1-pesoAnio)*(1+tasaCY1/100))
   :NaN;
 const epsBase=ultimoObjetivo?ultimoObjetivo.eps:(ultimaEPS?ultimaEPS.eps:null);
 const eps12m=epsBase!==null&&Number.isFinite(factorEPS)?epsBase*factorEPS:null;
 const pe12m=ultimoObjetivo&&eps12m>0?ultimoObjetivo.t/eps12m:null;
 const fechaReporte=fsFecha(ultimo.d);
 $('fsSub').textContent='FactSet Earnings Insight · '+F.count+' informes únicos · '+filas[0].d+' a '+ultimo.d+' · última observación '+ultimo.d;
 $('fsStatus').textContent='Vista: '+(fsRango==='all'?'historia completa':fsRango.replace('y',' años'))+' · '+datos.length+' informes';
 $('fsKpis').innerHTML=[
  fsKpi('Forward P/E',actualPE===null?'n/d':fsNum(actualPE,1)+'x','Percentil '+fsNum(ranking,0)+' · mediana '+fsNum(p50,1)+'x'),
  fsKpi('Forward EPS',ultimaEPS?fsNum(ultimaEPS.eps,2):'n/d','Variación interanual '+fsPct(epsYoY)),
  fsKpi('Objetivo a 12 meses',ultimoObjetivo?fsNum(ultimoObjetivo.t,0):'n/d',ultimoObjetivo?fsPct(retornoActual)+' implícito · informe '+ultimoObjetivo.d:'Sin objetivo válido'),
  fsKpi('EPS forward proyectado',eps12m===null?'n/d':fsNum(eps12m,2),'Escenario a 12m · '+(fuenteTasa||'crecimiento no disponible')+' · supuesto CY siguiente = CY+2'),
  fsKpi('P/E implícito a 12m',pe12m===null?'n/d':fsNum(pe12m,1)+'x','Objetivo FactSet / EPS forward proyectado'),
  fsKpi('Crecimiento CY',g0?fsPct(g0.g0)+' / '+(g1?fsPct(g1.g1):'n/d'):'n/d','CY actual / siguiente · último dato disponible'),
  fsKpi('Forward P/E · rango',fsNum(p10,1)+'–'+fsNum(p90,1)+'x','P10–P90 del período elegido'),
  fsKpi('Sesgo del objetivo',fsPct(bias),'Realizado − pronosticado · '+pares.length+' pares'),
  fsKpi('Error absoluto medio',fsNum(mae,1)+' pp','Pronóstico plano: '+fsNum(maePlano,1)+' pp'),
  fsKpi('Correlación pronóstico/real',fsNum(corr,2),'Pares de objetivos y retornos realizados'),
  fsKpi('R² precio vs. EPS',fsNum(r2.actual,2),'Cambios logarítmicos no solapados a 12 meses · '+r2.n+' ventanas')
 ].join('');
 const leyenda={font:{size:10,color:'#cbd7e1'},bgcolor:'rgba(0,0,0,0)'};
 const baseLayout={...L0,margin:{l:55,r:55,t:12,b:45},legend:{orientation:'h',y:1.12,x:0,font:{size:10}},hovermode:'x unified',xaxis:{type:'date',gridcolor:'#293841',linecolor:'#293841',hoverformat:'%d/%m/%Y'},font:leyenda};
 const fechas=pDatos.map(r=>r.d),trPrecio=[
  {x:fechas,y:pDatos.map(r=>r.p),name:'Cierre S&P 500',mode:'lines',type:'scatter',line:{color:'#36b9e9',width:2},yaxis:'y',hovertemplate:'Precio: %{y:,.2f}<extra></extra>'},
  {x:fechas,y:pDatos.map(r=>r.eps),name:'EPS forward 12m',mode:'lines',type:'scatter',line:{color:'#d6aa4c',width:2},yaxis:'y2',hovertemplate:'EPS: %{y:,.2f}<extra></extra>'}
 ];
 let fechasProy=[],precioProy=[],epsProy=[],peProy=[];
 if(ultimoObjetivo&&eps12m!==null&&eps12m>0&&ultimoObjetivo.eps>0&&ultimoObjetivo.p>0&&ultimoObjetivo.t>0){
  const baseFecha=fsFecha(ultimoObjetivo.d),basePrecio=ultimoObjetivo.p,objetivoPrecio=ultimoObjetivo.t,baseEPS=ultimoObjetivo.eps;
  for(let k=0;k<=12;k++){
   const d=new Date(baseFecha);d.setUTCMonth(d.getUTCMonth()+k);
   const f=k/12,pv=Math.exp(Math.log(basePrecio)+f*Math.log(objetivoPrecio/basePrecio));
   const ev=Math.exp(Math.log(baseEPS)+f*Math.log(eps12m/baseEPS));
   fechasProy.push(d.toISOString().slice(0,10));precioProy.push(pv);epsProy.push(ev);peProy.push(pv/ev);
  }
  trPrecio.push({x:fechasProy,y:precioProy,name:'Escenario: objetivo FactSet',mode:'lines',type:'scatter',line:{color:'#36b9e9',width:2,dash:'dot'},yaxis:'y',hovertemplate:'Objetivo: %{y:,.0f}<extra></extra>'});
  trPrecio.push({x:fechasProy,y:epsProy,name:'Escenario: EPS forward',mode:'lines',type:'scatter',line:{color:'#d6aa4c',width:2,dash:'dot'},yaxis:'y2',hovertemplate:'EPS proyectado: %{y:,.2f}<extra></extra>'});
 }
 Plotly.react('fsPriceEps',trPrecio,{...baseLayout,yaxis:{title:'Puntos del índice',gridcolor:'#293841',tickformat:',.0f'},yaxis2:{title:'EPS (USD)',overlaying:'y',side:'right',showgrid:false,tickformat:',.1f'}},{responsive:true,displayModeBar:true,scrollZoom:true});
 const xPE=peDatos.map(r=>r.d);
 const bandas=peDatos.map(()=>p10);
 const alto=peDatos.map(()=>p90);
 const trazasPE=[
  {x:xPE,y:alto,name:'P90',mode:'lines',line:{width:0,color:'rgba(0,0,0,0)'},hoverinfo:'skip',showlegend:false},
  {x:xPE,y:bandas,name:'P10–P90',mode:'lines',line:{width:0,color:'rgba(0,0,0,0)'},fill:'tonexty',fillcolor:'rgba(239,189,78,.11)',hoverinfo:'skip'},
  {x:xPE,y:peValores,name:'Forward P/E',mode:'lines',line:{color:'#bba0ef',width:1.8},hovertemplate:'Forward P/E: %{y:.1f}x<extra></extra>'},
  {x:xPE,y:peDatos.map(()=>p50),name:'Mediana',mode:'lines',line:{color:'#cbd7e1',width:1,dash:'dash'},hoverinfo:'skip'}
 ];
 if(peProy.length)trazasPE.push({x:fechasProy,y:peProy,name:'P/E implícito al objetivo',mode:'lines',line:{color:'#efbd4e',width:2,dash:'dot'},hovertemplate:'P/E proyectado: %{y:.1f}x<extra></extra>'});
 Plotly.react('fsPe',trazasPE,{...baseLayout,margin:{l:45,r:12,t:12,b:45},yaxis:{title:'Múltiplo',ticksuffix:'x',gridcolor:'#293841',tickformat:'.1f'}},{responsive:true,displayModeBar:true,scrollZoom:true});
 const objetivos=datos.filter(r=>r.p!==null&&r.t!==null);
 Plotly.react('fsTarget',[
  {x:objetivos.map(r=>r.d),y:objetivos.map(r=>r.t),name:'Objetivo 12m',mode:'lines+markers',type:'scatter',line:{color:'#efbd4e',width:1.6},marker:{size:4},hovertemplate:'Objetivo: %{y:,.0f}<extra></extra>',yaxis:'y'},
  {x:objetivos.map(r=>r.d),y:objetivos.map(r=>(r.t/r.p-1)*100),name:'Retorno implícito',mode:'lines',type:'scatter',line:{color:'#75c99b',width:1.6},hovertemplate:'Retorno: %{y:.1f}%<extra></extra>',yaxis:'y2'}
 ],{...baseLayout,yaxis:{title:'Puntos objetivo',gridcolor:'#293841',tickformat:',.0f'},yaxis2:{title:'Retorno implícito',overlaying:'y',side:'right',showgrid:false,ticksuffix:'%'}},{responsive:true,displayModeBar:true,scrollZoom:true});
 Plotly.react('fsForecast',[
  {x:pares.map(x=>x.d),y:pares.map(x=>x.f),name:'Pronóstico FactSet',mode:'lines+markers',type:'scatter',line:{color:'#36b9e9',width:1.5,dash:'dash'},marker:{size:4},hovertemplate:'Pronóstico: %{y:.1f}%<extra></extra>'},
  {x:pares.map(x=>x.d),y:pares.map(x=>x.a),name:'Retorno realizado',mode:'lines+markers',type:'scatter',line:{color:'#d6aa4c',width:1.7},marker:{size:4},hovertemplate:'Realizado: %{y:.1f}%<extra></extra>'}
 ],{...baseLayout,margin:{l:55,r:12,t:12,b:45},yaxis:{title:'Retorno de precio a 12 meses',ticksuffix:'%',gridcolor:'#293841',zeroline:true,zerolinecolor:'#7e8c97'}},{responsive:true,displayModeBar:true,scrollZoom:true});
 const histLayout={...baseLayout,margin:{l:38,r:8,t:8,b:40},showlegend:false,xaxis:{gridcolor:'#293841'},yaxis:{title:'Frecuencia',gridcolor:'#293841'},bargap:.06};
 Plotly.react('fsR2Hist',[{x:r2.serie,type:'histogram',name:'R² móvil',nbinsx:14,marker:{color:'#8e83c5'},hovertemplate:'R²: %{x:.2f}<br>Frecuencia: %{y}<extra></extra>'}],{...histLayout,xaxis:{...histLayout.xaxis,title:'R²',range:[0,1]}},{responsive:true,displayModeBar:true});
 Plotly.react('fsPEHist',[{x:peValores,type:'histogram',name:'Forward P/E',nbinsx:18,marker:{color:'#bba0ef'},hovertemplate:'Forward P/E: %{x:.1f}x<br>Frecuencia: %{y}<extra></extra>'}],{...histLayout,xaxis:{...histLayout.xaxis,title:'Forward P/E'}},{responsive:true,displayModeBar:true});
 Plotly.react('fsReturnHist',[
  {x:pares.map(x=>x.f),type:'histogram',name:'Pronosticado',nbinsx:16,opacity:.55,marker:{color:'#36b9e9'}},
  {x:pares.map(x=>x.a),type:'histogram',name:'Realizado',nbinsx:16,opacity:.55,marker:{color:'#d6aa4c'}}
 ],{...histLayout,barmode:'overlay',showlegend:true,legend:{orientation:'h',y:1.15,x:0,font:{size:9}},xaxis:{...histLayout.xaxis,title:'Retorno a 12 meses (%)'}},{responsive:true,displayModeBar:true});
 const filasTabla=datos.slice().reverse();
 const escURL=u=>/^https:\/\/(?:advantage|insight)\.factset\.com\//i.test(String(u||''))?String(u):'';
 $('fsTable').innerHTML='<thead><tr><th>Fecha</th><th>Precio</th><th>EPS forward</th><th>Forward P/E</th><th>Objetivo 12m</th><th>Retorno implícito</th><th>Brecha vs. informe (pp)</th><th>CY actual</th><th>CY siguiente</th><th>Control</th><th>Informe</th></tr></thead><tbody>'+
  filasTabla.map(r=>{
   const retorno=r.p!==null&&r.t!==null?(r.t/r.p-1)*100:r.r;
   const control=r.flag?'Excluido: precio inconsistente':r.ok?'Consistente con objetivo':'Sin contraste directo';
   const u=escURL(r.u);
   return '<tr><td>'+r.d+'</td><td>'+(r.p===null?'—':fmtN(r.p,2))+'</td><td>'+(r.eps===null?'—':fmtN(r.eps,2))+'</td><td>'+(r.pe===null?'—':fmtN(r.pe,1)+'x')+'</td><td>'+(r.t===null?'—':fmtN(r.t,0))+'</td><td>'+(retorno===null?'—':fsPct(retorno))+'</td><td>'+(r.gap===null?'—':fsNum(r.gap,2))+'</td><td>'+(r.g0===null?'—':fsPct(r.g0))+'</td><td>'+(r.g1===null?'—':fsPct(r.g1))+'</td><td>'+control+'</td><td>'+(u?'<a href="'+fsEsc(u)+'" target="_blank" rel="noopener">PDF</a>':'—')+'</td></tr>';
  }).join('')+'</tbody>';
 $('fsMethod').textContent='Fuente: FactSet Earnings Insight. '+F.count+' informes únicos desde '+F.from+'. Las métricas de valuación usan solamente el período elegido. Los percentiles P10/P50/P90 describen la distribución histórica; no son pronósticos. La auditoría a 12 meses compara cada objetivo con el primer informe disponible dentro de ±10 días de la fecha objetivo. Bias = retorno realizado − retorno pronosticado; un valor negativo implica sobreestimación promedio. MAE en puntos porcentuales. R² se calcula sobre cambios logarítmicos interanuales encadenados en tramos no solapados; no se informa R² en niveles porque la tendencia común domina esa relación. Los huecos de informes no se interpolan.';
}

$('fsRange').onchange=e=>{fsRango=e.target.value;renderGanancias();};
$('nav1').onclick=()=>show(1);$('nav2').onclick=()=>show(2);$('nav3').onclick=()=>show(3);$('nav4').onclick=()=>show(4);$('nav5').onclick=()=>show(5);$('nav6').onclick=()=>show(6);
let resizeFrame=0;
window.addEventListener('resize',()=>{cancelAnimationFrame(resizeFrame);resizeFrame=requestAnimationFrame(()=>{
  ajustarAlturas();
  if(cmpOK&&tab===2)drawC();
  if(tab===1)render();
  if(tab===5&&BF&&!BF.err)renderBrkFinanzas();
  if(tab===6&&F.rows&&F.rows.length)['fsPriceEps','fsPe','fsTarget','fsForecast','fsR2Hist','fsPEHist','fsReturnHist'].forEach(id=>{try{Plotly.Plots.resize(id)}catch(e){}});
});});
sync();render();animarCartera();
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
    BRK_FIN = objeto("BF", ",BF=", ",$=")
    if not isinstance(D, dict) or not all(k in D for k in ("t", "s", "q", "b")):
        raise RuntimeError("La página publicada no contiene una cartera válida.")
    if not isinstance(meta, dict) or not isinstance(PX, dict) or not isinstance(BRK_FIN, dict):
        raise RuntimeError("La página publicada tiene datos embebidos incompletos.")

    from lxml import html as lxml_html
    doc = lxml_html.fromstring(fuente)
    p3, p4 = doc.get_element_by_id("p3"), doc.get_element_by_id("p4")
    bloques = p3.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " mt ")]')

    def bloque(prefijo):
        for nodo in bloques:
            titulos = nodo.xpath("./h4")
            if titulos and titulos[0].text_content().strip().startswith(prefijo):
                return nodo
        raise RuntimeError(f"No se encontró en la página publicada la sección «{prefijo}».")

    tabla_fechas = bloque("2 · Fuentes y fechas").xpath("./table")
    if not tabla_fechas:
        raise RuntimeError("La página publicada no contiene la tabla de fechas.")
    criterios = _contenido_despues_del_titulo(bloque("3 · Criterios de cálculo"))
    salvedades = _contenido_despues_del_titulo(bloque("4 · Controles y salvedades"))
    comparativa = _contenido_despues_del_titulo(bloque("5 · Comparativa cuantitativa"))
    directorio = p4.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " sb ")]')
    titulos_privados = p4.xpath('.//*[@id="privadosTitle"]')
    if not directorio or not titulos_privados:
        raise RuntimeError("La página publicada no contiene el directorio de subsidiarias.")
    return {
        "schema": 1, "D": D, "meta": meta, "PX": PX, "BRK_FIN": BRK_FIN,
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

def renderizar_payload(payload):
    j = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    try:
        from factset import cargar_payload
        factset_payload = cargar_payload()
    except Exception as exc:
        factset_payload = {"rows": [], "count": 0, "status": "error", "error": str(exc)[:180]}
    return (HTML_T.replace("__DATA__", j(payload["D"])).replace("__META__", j(payload["meta"]))
            .replace("__PX__", j(payload["PX"])).replace("__BRK_FIN__", j(payload["BRK_FIN"]))
            .replace("__FACTSET__", j(factset_payload))
            .replace("__FECHAS__", payload["fechas"]).replace("__CRITERIOS__", payload["criterios"])
            .replace("__SALVEDADES__", payload["salvedades"]).replace("__COMPARATIVA__", payload["comparativa"])
            .replace("__SUBS__", payload["subs"]).replace("__TITULO_PRIVADOS__", payload["titulo_privados"]))

def metodologia_comparativa():
    return ("<ul><li><b>Precios y dividendos:</b> la comparativa usa cierres ajustados por divisiones de acciones, no por dividendos. En cada fecha ex-dividendo suma al cierre el porcentaje del dividendo bruto que se reinvierte (65% inicial, editable) y calcula el rendimiento del activo; el resto es una retención efectiva supuesta, no una afirmación sobre la carga fiscal de cada inversor. Si el caché todavía no contiene cierres y dividendos, utiliza la serie de precios ajustada por dividendos de Yahoo Finance como rendimiento total bruto y lo advierte: no la presenta como rendimiento neto.</li>"
        "<li><b>Rebalanceo:</b> se comparan 15 reglas históricas: sin rebalanceo, diaria, semanal, mensual, cada 2, 3, 4, 6 y 12 meses, y seis umbrales de desvío (2%, 5%, 7.5%, 10%, 15% y 20%). Se maximiza el rendimiento anual compuesto / volatilidad negativa anualizada, después de costos, sobre toda la historia común y con los pesos elegidos. Si varias reglas quedan a menos de 0.02 unidades del mejor puntaje, se elige la que realiza menos rebalanceos; si empatan también en cantidad, gana la de mayor puntaje. Es una selección dentro de muestra: puede sobreajustarse y no predice la frecuencia futura. El usuario también puede fijar una frecuencia o umbral manualmente.</li>"
        "<li><b>Umbral de desvío:</b> mide la mitad de la suma de diferencias absolutas entre pesos actuales y objetivo. Un umbral de 5% equivale al volumen de compras (o ventas) necesario para volver a los pesos objetivo como porcentaje del patrimonio; no es una banda individual de ±5 puntos porcentuales por activo.</li>"
        "<li><b>Fricción:</b> se aplica al monto bruto negociado, sumando compras y ventas de cada rebalanceo. El valor inicial es 0.1815% por cada USD operado, editable y aplicado en cada rebalanceo; el costo acumulado se mide dentro de la simulación histórica. Es un supuesto integral del modelo, no una tarifa verificada; debe contemplar comisiones, derechos, impuestos y diferencial de compra y venta.</li>"
        "<li><b>Riesgo y rendimiento:</b> el rendimiento anual compuesto se muestra solo con al menos un año de datos. La volatilidad negativa anualizada, la correlación y la beta requieren al menos 20 rendimientos diarios; debajo de ese mínimo se informa «n/d». Volatilidad negativa = raíz de la suma de cuadrados de rendimientos diarios inferiores a 0% dividida por años observados. El cociente es rendimiento anual / volatilidad negativa (umbral 0%; no se resta tasa libre de riesgo).</li>"
        "<li><b>Caídas y comparación:</b> caída máxima y distancia al máximo se miden dentro del período elegido. Correlación y beta se calculan contra el segundo activo elegido en el par Δ, pero se muestran en neutro: no son medidas de mejor o peor. Δ compara primer activo menos segundo; por defecto, Cartera − SPY. Se quitaron las filas Asignación y Negociado porque no aportaban una comparación financiera válida.</li>"
        "<li><b>Gráfico de caídas:</b> la serie de rendimiento se rebasa al primer día del rango. El panel inferior calcula cada caída contra el máximo acumulado desde ese mismo comienzo y sincroniza el zoom y las fechas con el gráfico principal. El cursor unificado muestra fecha y valor; se rotula el último dato de cada activo.</li>"
        "<li><b>Escala:</b> el modo lineal muestra retorno acumulado porcentual. El modo «Log · base 100» representa el valor de 100 invertidos sobre eje logarítmico; no debe leerse como porcentaje de retorno.</li>"
        "<li><b>Ranking de rebalanceo:</b> muestra las 15 reglas evaluadas con los pesos y la fricción vigentes. Se recalcula al cambiar costos o ponderaciones; resalta la regla efectivamente aplicada. La regla histórica elegida no es una predicción.</li>"
        "<li><b>Valor negociado:</b> cierre × volumen, promedio de 60 ruedas; USD para SPY/QQQ/BRK y suma A + B para BRK.</li>"
        "<li><b>Optimización de ponderaciones:</b> combina SPY, QQQ y BRK; suma el activo elegido en Otro y excluye Cartera para no usarla como componente de sí misma. Sin posiciones cortas; nube factible en malla de 5%, refinamiento local a 1% y mejor resultado por rendimiento anual / volatilidad negativa. Usa la misma regla de rebalanceo seleccionada para la cartera y la misma fricción. Requiere al menos un año y 20 ruedas de datos.</li>"
        "<li>La página usa precios descargados una vez al día; otros símbolos se agregan en Colab mediante Otro_activo.</li>"
        "<li>Una acción BRK-A equivale a 1.500 BRK-B; la cartera consolida por valor económico. La comparativa usa BRK-A y su rendimiento porcentual representa al de BRK-B.</li></ul>")
def construir_desde_cache():
    payload = leer_cache()
    payload["comparativa"] = metodologia_comparativa()
    payload["salvedades"] = payload["salvedades"].replace(
        "<li>En fin de semana se usa el viernes; no se ajustan feriados de EE.UU.</li>",
        "<li>La antigüedad de las fuentes se calcula en ruedas regulares de NYSE e incluye sus feriados ordinarios; no contempla cierres extraordinarios ni sesiones abreviadas.</li>",
    )
    return renderizar_payload(payload)

async def construir():
    raw = await traer()
    loop = asyncio.get_running_loop()
    tarea_resultados = loop.run_in_executor(None, bajar_resultados_brk)
    S, Q, B = proc_spy(raw["spy"]), proc_qqq(*raw["qqq"]), proc_brk(*raw["brk"])
    D, subs, gap = armar(S, Q, B, raw["subs"], raw["subs_err"])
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
    except Exception as e: BRK_FIN = {"err": f"{type(e).__name__}: {e}"[:240]}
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
              fila("Precios de la comparativa", "Yahoo Finance · ajustados", "Descarga diaria completa; la fecha de consulta figura arriba"))
    if raw["subs"] is None:
        subs_h = f'<div class="w">No se pudo validar el directorio oficial ({raw["subs_err"] or "respuesta vacía"}).</div>'
        titulo_privados = "Privados: datos no disponibles"
    else:
        subs_h = "".join(
            f'<div>{i+1}. <a href="{escape(u, quote=True)}" target="_blank" rel="noopener">{escape(n)}</a></div>'
            for i, (n, u) in enumerate(subs)
        )
        negocios = contar_negocios(subs)
        titulo_privados = f"Privados: {negocios} {'negocio' if negocios == 1 else 'negocios'}"
    dif = B["dif_total"]
    ctrl = f"<li><b>Control contra CNBC:</b> posiciones capturadas US$ {B['pub']/1e9:.1f} mil millones; TOTAL US$ {B['total_cnbc']/1e9:.1f} mil millones; diferencia {dif:.2f}% (tolerancia máxima {TOL_TOTAL_BRK:.1f}%).</li>"
    criterios = ("<ul><li><b>Aporte:</b> peso en la fuente × asignación de esa fuente.</li>"
        "<li><b>BRK en SPY:</b> se sustituye por la composición de BRK y se suma al aporte directo, sin doble conteo.</li>"
        "<li><b>Tickers:</b> clases conocidas se consolidan; sufijos de mercados extranjeros se conservan.</li>"
        "<li><b>QQQ:</b> solo efectivo identificado va a Efectivo; futuros, garantías, colaterales, dividendos pendientes, divisas y desconocidos quedan separados.</li>"
        "<li><b>Residual BRK:</b> capitalización − posiciones públicas − efectivo bruto; es implícito, no una valuación de privados.</li>"
        "<li><b>Resultados BRK:</b> último PDF trimestral listado en el índice oficial de Berkshire; compara el mismo trimestre interanual por estacionalidad y reconcilia ingresos segmentados y estado consolidado. El Sankey informa valores actuales, comparativos y variación en nodos y flujos. Si las partidas consolidadas son negativas, se limita al tramo operativo; si un ingreso segmentado es negativo, se omite el Sankey y se muestran las cifras.</li>"
        "<li><b>Vista:</b> gráficos muestran los 10 principales e incluyen Efectivo y Residual; los selectores siempre suman 100.</li></ul>")
    alertas = []
    if gap["S"] > 1e-6: alertas.append(f"<li><b>SPY:</b> {gap['S']:.2f}% quedó explícito como brecha de fuente sin asignar.</li>")
    if gap["Q"] > 1e-6: alertas.append(f"<li><b>QQQ:</b> {gap['Q']:.2f}% quedó explícito como brecha de fuente sin asignar.</li>")
    if gap["raro"] > 0: alertas.append(f"<li><b>SPY:</b> {gap['raro']:.2f}% corresponde a posiciones especiales; se conserva como categoría explícita.</li>")
    if gap["desconocido"] > 0: alertas.append(f"<li><b>QQQ:</b> {gap['desconocido']:.2f}% corresponde a posiciones sin clasificar; se conserva aparte del efectivo.</li>")
    if gap["sin_tna_S"] > 0: alertas.append(f"<li><b>SPY:</b> {gap['sin_tna_S']:.4f}% de efectivo o dividendos pendientes se ponderó desde el valor de mercado porque la fuente no informó %TNA; las demás ponderaciones se ajustaron proporcionalmente.</li>")
    if gap["sin_tna_Q"] > 0: alertas.append(f"<li><b>QQQ:</b> {gap['sin_tna_Q']:.4f}% de dividendos pendientes sin %TNA se ponderó desde el valor de mercado y se mantiene por separado de efectivo y colaterales; las demás ponderaciones se ajustaron proporcionalmente.</li>")
    salvedades = ("<ul><li><b>Efectivo BRK:</b> el desglose usa el bruto consolidado (incluye Rail); el neto sin Rail y menos T-Bills a pagar es informativo.</li>"
        "<li><b>Fechas BRK:</b> efectivo del último balance y acciones al último cierre; el residual absorbe el desfase.</li>"
        "<li>La antigüedad de las fuentes se calcula en ruedas regulares de NYSE e incluye sus feriados ordinarios; no contempla cierres extraordinarios ni sesiones abreviadas.</li>"
        "<li>Bending Spoons es aproximado según CNBC; posiciones japonesas tienen fecha propia.</li>"
        f"{ctrl}{''.join(alertas)}<li><b>Sin respaldo estático:</b> si una fuente falla, el programa informa cuál; nunca completa con datos inventados.</li></ul>{aviso}")
    comparativa = metodologia_comparativa()
    meta = dict(w=w, consulta=AHORA.strftime("%d/%m/%Y %H:%M") + " (hora de Buenos Aires)", otro=(Otro_activo or "").strip().upper())
    payload = dict(schema=1, D=D, meta=meta, PX=PX, BRK_FIN=BRK_FIN, fechas=fechas,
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
        display(HTML(f'<div style="font:12px sans-serif;color:#6b7280;padding:2px 18px">Versión web (se actualiza sola todos los días a las 18:00): <a href="{URL_WEB}" target="_blank">{URL_WEB}</a></div>'))
    else:
        frag = construir_desde_cache() if "--build-from-cache" in sys.argv else await construir()
        os.makedirs("docs", exist_ok=True)
        open("docs/index.html", "w", encoding="utf-8").write(pagina(frag))
        modo = "caché validado" if "--build-from-cache" in sys.argv else "datos actualizados"
        print("docs/index.html actualizado desde", modo, AHORA.strftime("%d/%m/%Y %H:%M"))

if __name__ == "__main__": asyncio.run(principal())
