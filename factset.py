#!/usr/bin/env python3
# Base histórica de FactSet Earnings Insight para la solapa Ganancias futuras.
# Se ejecuta desde GitHub Actions. Los CSV son la fuente persistente; nunca depende de Drive.

from __future__ import annotations

import argparse
import io
import logging
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import requests

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

BASE_URL = (
    "https://advantage.factset.com/hubfs/Website/Resources%20Section/"
    "Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.factset.com/earningsinsight",
    "Accept": "application/pdf,*/*;q=0.8",
}
PARSER_VERSION = "v7"
FECHA_INICIO = date(2011, 4, 1)
CSV_NAME = "sp500_forward_eps_full.csv"
CACHE_NAME = "sp500_dias_chequeados.csv"
COLS = [
    "fecha", "sp500_price", "forward_pe", "sp500_fwd_eps",
    "target_price_12m", "ret_12m_price_pct", "g_cy0", "g_cy1",
    "price_source", "target_source", "target_return_gap_pp",
    "deep_parse", "url",
]
CACHE_COLS = ["dia", "sufijo", "status", "parser_v"]
TOL_PRECIO_TARGET = 0.0005
TOL_RET_PP = 0.35
INTERVALO_SEG = 0.12
MAX_WORKERS = 6
TIMEOUT = (8, 25)
PAUSA_MAX_SEG = 20
CHECKPOINT_CADA = 30
RECHEQUEO_RECIENTE_DIAS = 21

MESES = (
    "January|February|March|April|May|June|July|August|September|October|"
    "November|December"
)
NUM = r"[\d,]+(?:\.\d+)?"
RE_FECHA = re.compile(rf"\b({MESES})\s+(\d{{1,2}}),\s+(\d{{4}})", re.I)
RE_FPE = re.compile(
    rf"forward\s+12[\s-]+month\s+P/E\s+ratio\s+for\s+the\s+S&P\s+500"
    rf"(?:\s+index)?\s+is\s+\$?({NUM})",
    re.I,
)
RE_TGT_FULL = re.compile(
    rf"bottom[-\u2010\u2011\u2012\u2013\u2014]?up\s+target\s+price\s+for\s+"
    rf"the\s+S&P\s+500(?:\s+index)?\s+is\s+\$?({NUM})"
    rf"\s*,?\s*which\s+is\s+({NUM})\s*%\s*(above|below)\s+"
    rf"(?:the\s+)?(?:closing\s+)?price\s+of\s+\$?({NUM})",
    re.I,
)
RE_TGT_ONLY = re.compile(
    rf"bottom[-\u2010\u2011\u2012\u2013\u2014]?up\s+target\s+price\s+for\s+"
    rf"the\s+S&P\s+500(?:\s+index)?\s+is\s+\$?({NUM})",
    re.I,
)
RE_CLOSE = [
    re.compile(rf"closing\s+price\s+of\s+\$?({NUM})", re.I),
    re.compile(rf"S&P\s+500(?:\s+index)?\s+(?:closed|closes)\s+at\s+\$?({NUM})", re.I),
    re.compile(rf"S&P\s+500(?:\s+index)?\s+(?:was|stood)\s+at\s+\$?({NUM})", re.I),
]
RE_CY = re.compile(
    r"For\s+CY\s+(\d{4}),?\s+(?:analysts\s+)?"
    r"(?:are\s+)?(?:projecting|predicting|expecting|calling\s+for)"
    r"\s+(?:S&P\s+500\s+)?(?:earnings\s+)?growth\s+of\s+(-?\d+(?:\.\d+)?)\s*%",
    re.I,
)

_NET = threading.local()
_THROTTLE_LOCK = threading.Lock()
_NEXT_REQUEST = 0.0
_STATS_LOCK = threading.Lock()
_STATS: dict[str, int] = {}


def _inc(key: str) -> None:
    with _STATS_LOCK:
        _STATS[key] = _STATS.get(key, 0) + 1


def _session() -> requests.Session:
    if not hasattr(_NET, "session"):
        s = requests.Session()
        s.headers.update(HEADERS)
        _NET.session = s
    return _NET.session


def _esperar_turno() -> None:
    global _NEXT_REQUEST
    with _THROTTLE_LOCK:
        ahora = time.monotonic()
        turno = max(ahora, _NEXT_REQUEST)
        _NEXT_REQUEST = turno + INTERVALO_SEG
    if turno > ahora:
        time.sleep(turno - ahora)


def _numero(token: str | None) -> float | None:
    if token is None:
        return None
    try:
        valor = float(token.replace(",", "").replace("%", "").strip())
        return valor if np.isfinite(valor) else None
    except (TypeError, ValueError):
        return None


def fecha_url(url: str) -> tuple[date | None, str]:
    m = re.search(r"EarningsInsight_(\d{6})([AB]?)\.pdf", str(url), re.I)
    if not m:
        return None, ""
    try:
        return datetime.strptime(m.group(1), "%m%d%y").date(), m.group(2).upper()
    except ValueError:
        return None, ""


def texto_pdf(pdf_bytes: bytes, max_paginas: int | None = 20) -> str:
    if pdfplumber is None:
        raise RuntimeError("Falta pdfplumber; instalarlo en el entorno de ejecución.")
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        paginas = pdf.pages if max_paginas is None else pdf.pages[:max_paginas]
        partes = []
        for pagina in paginas:
            partes.append(pagina.extract_text() or "")
    return re.sub(r"\s+", " ", " ".join(partes)).strip()


def parsear_texto(texto: str, fecha_url_pdf: date | None = None) -> tuple[dict | None, str]:
    """Extrae solamente cifras respaldadas por texto explícito del informe."""
    texto = re.sub(r"\s+", " ", texto or "")
    if not texto:
        return None, "texto_vacio"

    m_fecha = RE_FECHA.search(texto)
    fecha = fecha_url_pdf
    if m_fecha:
        try:
            fecha_texto = datetime.strptime(
                f"{m_fecha.group(1)} {m_fecha.group(2)} {m_fecha.group(3)}",
                "%B %d %Y",
            ).date()
            if fecha_url_pdf is None or abs((fecha_texto - fecha_url_pdf).days) <= 6:
                fecha = fecha_texto
        except ValueError:
            pass
    if fecha is None:
        return None, "sin_fecha"

    m_pe = RE_FPE.search(texto)
    if not m_pe:
        return None, "sin_forward_pe"
    pe = _numero(m_pe.group(1))
    if pe is None or not (0 < pe < 100):
        return None, "forward_pe_invalido"

    target = price = ret12 = None
    price_source = ""
    target_source = ""
    m_full = RE_TGT_FULL.search(texto)
    if m_full:
        target = _numero(m_full.group(1))
        pct = _numero(m_full.group(2))
        price = _numero(m_full.group(4))
        if pct is not None:
            ret12 = pct if m_full.group(3).lower() == "above" else -pct
        price_source = "frase_objetivo_cierre"
        target_source = "frase_objetivo"
    else:
        m_target = RE_TGT_ONLY.search(texto)
        if m_target:
            target = _numero(m_target.group(1))
            target_source = "objetivo_sin_retorno"

        # Busca el cierre en el contexto del objetivo para evitar capturar cifras ajenas.
        pos = texto.lower().find("bottom-up target price for the s&p 500")
        if pos < 0:
            pos = texto.lower().find("bottom up target price for the s&p 500")
        contexto = texto[max(0, pos):pos + 1200] if pos >= 0 else ""
        for patron in RE_CLOSE:
            m_close = patron.search(contexto)
            if m_close:
                price = _numero(m_close.group(1))
                price_source = "cierre_contextual"
                break

        # Algunos PDF separan el porcentaje y el cierre por saltos de maquetación.
        if price is None:
            # Respaldo acotado al párrafo del objetivo o al bloque de valuación.
            ancla_pe = texto.lower().find("forward 12-month p/e ratio")
            bloques = [contexto]
            if ancla_pe >= 0:
                bloques.append(texto[ancla_pe:ancla_pe + 1500])
            for bloque in bloques:
                for patron in RE_CLOSE:
                    m_close = patron.search(bloque)
                    if m_close:
                        price = _numero(m_close.group(1))
                        price_source = "cierre_contextual"
                        break
                if price is not None:
                    break

        if target is not None and price is None:
            m_pct = re.search(
                rf"({NUM})\s*%\s*(above|below).*?(?:closing\s+)?price",
                contexto,
                re.I,
            )
            if m_pct:
                pct = _numero(m_pct.group(1))
                if pct is not None and pct < 100:
                    price = target / (1 + pct / 100) if m_pct.group(2).lower() == "above" else target / (1 - pct / 100)
                    ret12 = pct if m_pct.group(2).lower() == "above" else -pct
                    price_source = "cierre_derivado_objetivo"
                    target_source = "objetivo_y_porcentaje_explicitos"

    if target is not None and (not np.isfinite(target) or target <= 0):
        target = None
    if price is not None and (not np.isfinite(price) or price <= 0):
        price = None

    # Corrige el error conocido del parser antiguo: precio igual al objetivo.
    if price is not None and target is not None and abs(price / target - 1) < TOL_PRECIO_TARGET:
        if ret12 is not None and abs(ret12) > 0.5 and (1 + ret12 / 100) > 0:
            price = target / (1 + ret12 / 100)
            price_source = "precio_reconstruido_objetivo_retorno"
        else:
            price = None

    if price is None:
        return None, "sin_precio_verificable"
    if target is not None and ret12 is None:
        ret12 = (target / price - 1) * 100
        target_source = target_source or "objetivo_y_cierre_explicitos"

    crecimiento = {}
    for anio, tasa in RE_CY.findall(texto):
        valor = _numero(tasa)
        if valor is not None and -100 < valor < 500:
            crecimiento[int(anio)] = valor

    eps = price / pe
    gap = (
        (target / price - 1) * 100 - ret12
        if target is not None and ret12 is not None and price > 0
        else np.nan
    )
    row = {
        "fecha": fecha.isoformat(),
        "sp500_price": round(price, 2),
        "forward_pe": round(pe, 2),
        "sp500_fwd_eps": round(eps, 2),
        "target_price_12m": round(target, 2) if target is not None else np.nan,
        "ret_12m_price_pct": round(ret12, 2) if ret12 is not None else np.nan,
        "g_cy0": crecimiento.get(fecha.year, np.nan),
        "g_cy1": crecimiento.get(fecha.year + 1, np.nan),
        "price_source": price_source,
        "target_source": target_source,
        "target_return_gap_pp": round(gap, 2) if np.isfinite(gap) else np.nan,
        "deep_parse": False,
    }
    return row, "ok"


def parsear_pdf(pdf_bytes: bytes, fecha_url_pdf: date | None = None) -> tuple[dict | None, str]:
    texto = texto_pdf(pdf_bytes, max_paginas=20)
    row, motivo = parsear_texto(texto, fecha_url_pdf)
    if row is not None and pd.notna(row.get("target_price_12m")) and pd.notna(row.get("g_cy1")):
        return row, "ok"

    # Profundiza si faltan datos que suelen estar en el bloque de valuación/crecimiento.
    texto_completo = texto_pdf(pdf_bytes, max_paginas=None)
    row2, motivo2 = parsear_texto(texto_completo, fecha_url_pdf)
    if row2 is not None:
        row2["deep_parse"] = True
        return row2, "ok"
    return None, motivo2 or motivo


def descargar(dia: date, sufijo: str = "") -> tuple[str, dict | None]:
    url = BASE_URL.format(dia.strftime("%m%d%y") + sufijo)
    for intento in range(2):
        _esperar_turno()
        try:
            respuesta = _session().get(url, timeout=TIMEOUT)
        except requests.RequestException as exc:
            _inc("error_red")
            return f"error_red:{type(exc).__name__}", None

        if respuesta.status_code == 404:
            _inc("404")
            return "404", None
        if respuesta.status_code == 200 and respuesta.content:
            if not respuesta.content.startswith(b"%PDF"):
                # Una página HTML de bloqueo servida con HTTP 200 no prueba que el PDF no exista.
                _inc("200_sin_pdf")
                return "ambiguous_200_sin_pdf", None
            try:
                row, motivo = parsear_pdf(respuesta.content, dia)
            except Exception as exc:
                _inc("error_parser")
                return f"error_parser:{type(exc).__name__}", None
            if row:
                _inc("ok")
                row["url"] = url
                return "ok", row
            # Un PDF válido sin campos reconocibles es un miss definitivo para esta versión.
            # El motivo detallado queda en el diagnóstico; la caché evita volver a descargarlo mañana.
            _inc("sin_match")
            _inc(f"parser_{motivo}")
            return "sin_match", None
        if respuesta.status_code in (429, 503):
            _inc(f"http_{respuesta.status_code}")
            espera = respuesta.headers.get("Retry-After", "").strip()
            try:
                pausa = min(PAUSA_MAX_SEG, max(1.0, float(espera)))
            except ValueError:
                pausa = random.uniform(3.0, 8.0)
            time.sleep(pausa)
            continue
        _inc(f"http_{respuesta.status_code}")
        return f"ambiguous_{respuesta.status_code}", None

    _inc("ambiguous_429")
    return "ambiguous_429", None


def _leer_csv(ruta: Path, columnas: list[str]) -> pd.DataFrame:
    if not ruta.exists():
        return pd.DataFrame(columns=columnas)
    try:
        df = pd.read_csv(ruta)
    except Exception as exc:
        raise RuntimeError(f"No se pudo leer {ruta}: {exc}") from exc
    for c in columnas:
        if c not in df:
            df[c] = np.nan
    return df[columnas].copy()


def leer_base(ruta: Path) -> pd.DataFrame:
    df = _leer_csv(ruta, COLS)
    if df.empty:
        return df
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df = df.dropna(subset=["fecha"]).copy()
    numericas = COLS[1:8] + ["target_return_gap_pp"]
    for c in numericas:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["url"] = df["url"].fillna("").astype(str)
    df["price_source"] = df["price_source"].fillna("").astype(str)
    df["target_source"] = df["target_source"].fillna("").astype(str)
    return df[COLS]


def leer_cache(ruta: Path) -> pd.DataFrame:
    cache = _leer_csv(ruta, CACHE_COLS)
    if cache.empty:
        return cache
    cache["dia"] = pd.to_datetime(cache["dia"], errors="coerce")
    cache = cache.dropna(subset=["dia"]).copy()
    for c in ("sufijo", "status", "parser_v"):
        cache[c] = cache[c].fillna("").astype(str)
    # Los fallos de parser de una versión anterior vuelven a ser elegibles.
    obsoletos = cache["status"].isin(["sin_match", "200_sin_match"]) & (cache["parser_v"] != PARSER_VERSION)
    cache = cache.loc[~obsoletos].copy()
    return cache.drop_duplicates(["dia", "sufijo"], keep="last")[CACHE_COLS]


def reparar_precios(df: pd.DataFrame) -> pd.DataFrame:
    """Reconstruye solo errores inequívocos: precio guardado igual al objetivo."""
    if df.empty:
        return df
    d = df.copy()
    # Una base semanal puede contener columnas inferidas como int si sus valores actuales son enteros.
    # Se fuerza float antes de reconstruir precios decimales, evitando asignaciones incompatibles.
    for columna in ("sp500_price", "sp500_fwd_eps", "target_price_12m", "ret_12m_price_pct"):
        d[columna] = pd.to_numeric(d[columna], errors="coerce").astype(float)
    t = d["target_price_12m"]
    p = d["sp500_price"]
    r = d["ret_12m_price_pct"]
    mask = t.notna() & p.notna() & r.notna() & ((p / t - 1).abs() < TOL_PRECIO_TARGET) & (r.abs() > 0.5)
    if mask.any():
        d.loc[mask, "sp500_price"] = t[mask] / (1 + r[mask] / 100)
        pe = pd.to_numeric(d.loc[mask, "forward_pe"], errors="coerce")
        d.loc[mask, "sp500_fwd_eps"] = d.loc[mask, "sp500_price"] / pe
        d.loc[mask, "price_source"] = "precio_reconstruido_objetivo_retorno"
        d.loc[mask, "target_return_gap_pp"] = 0.0
    return d


def normalizar_base(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLS)
    d = reparar_precios(df.copy())
    d["fecha"] = pd.to_datetime(d["fecha"], errors="coerce")
    d = d.dropna(subset=["fecha"]).copy()
    for c in COLS[1:8] + ["target_return_gap_pp"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["completitud"] = d[["sp500_price", "forward_pe", "target_price_12m", "g_cy1"]].notna().sum(axis=1)
    calc = (d["target_price_12m"] / d["sp500_price"] - 1) * 100
    d["consistente"] = ((calc - d["ret_12m_price_pct"]).abs() <= TOL_RET_PP).fillna(False).astype(int)
    sufijos = d["url"].astype(str).str.extract(r"EarningsInsight_\d{6}([AB]?)\.pdf", flags=re.I)[0].fillna("").str.upper()
    d["revision"] = sufijos.map({"": 0, "A": 1, "B": 2}).fillna(0)
    d["profundo"] = d["deep_parse"].fillna(False).astype(str).str.lower().isin(["true", "1"])
    d = d.sort_values(
        ["fecha", "consistente", "completitud", "profundo", "revision", "url"],
        ascending=[True, False, False, False, False, False],
        kind="stable",
    )
    d = d.drop_duplicates("fecha", keep="first").sort_values("fecha")
    d = d[COLS].copy()
    d["fecha"] = pd.to_datetime(d["fecha"]).dt.strftime("%Y-%m-%d")
    return d.reset_index(drop=True)


def guardar(df: pd.DataFrame, cache: pd.DataFrame, dir_data: Path) -> None:
    dir_data.mkdir(parents=True, exist_ok=True)
    base_tmp = dir_data / (CSV_NAME + ".tmp")
    cache_tmp = dir_data / (CACHE_NAME + ".tmp")
    base_out = normalizar_base(df)
    base_out.to_csv(base_tmp, index=False, float_format="%.6f")
    c = cache.copy()
    if not c.empty:
        c["dia"] = pd.to_datetime(c["dia"], errors="coerce").dt.strftime("%Y-%m-%d")
        c = c.drop_duplicates(["dia", "sufijo"], keep="last")
    c[CACHE_COLS].to_csv(cache_tmp, index=False)
    os.replace(base_tmp, dir_data / CSV_NAME)
    os.replace(cache_tmp, dir_data / CACHE_NAME)


def _hechos(cache: pd.DataFrame) -> set[tuple[date, str]]:
    if cache.empty:
        return set()
    c = cache.copy()
    c["dia"] = pd.to_datetime(c["dia"], errors="coerce")
    c = c.loc[c["parser_v"].eq(PARSER_VERSION)]
    c = c.loc[c["status"].isin(["ok", "404", "sin_match"])]
    return {(r.dia.date(), str(r.sufijo or "")) for r in c.itertuples() if pd.notna(r.dia)}


def reconstruir(
    dir_data: Path,
    fecha_inicio: date = FECHA_INICIO,
    max_minutos: float = 50,
    forzar: bool = False,
) -> dict:
    if pdfplumber is None:
        raise RuntimeError("Falta pdfplumber. Instalar con: pip install pdfplumber")
    base_path, cache_path = dir_data / CSV_NAME, dir_data / CACHE_NAME
    if forzar:
        df = pd.DataFrame(columns=COLS)
        cache = pd.DataFrame(columns=CACHE_COLS)
    else:
        df, cache = leer_base(base_path), leer_cache(cache_path)

    hoy = datetime.now().date()
    hechos = _hechos(cache)
    fechas = pd.date_range(fecha_inicio, hoy, freq="D")
    candidatos = [(x.date(), "") for x in fechas if (x.date(), "") not in hechos]

    # Se vuelven a comprobar las publicaciones recientes para capturar una corrección/sufijo.
    if not cache.empty:
        c = cache.copy()
        c["dia"] = pd.to_datetime(c["dia"], errors="coerce")
        recientes = c[
            c["sufijo"].eq("")
            & c["status"].isin(["ok", "404"])
            & c["dia"].notna()
            & ((pd.Timestamp(hoy) - c["dia"]).dt.days <= RECHEQUEO_RECIENTE_DIAS)
        ]
        candidatos.extend((x.date(), "") for x in recientes["dia"])
    candidatos = sorted(set(candidatos))

    if not candidatos:
        return {
            "revisados": 0, "informes_nuevos": 0, "base": len(df),
            "cache": len(cache), "pendientes": 0, "estadisticas": {},
        }

    limite = time.monotonic() + max(1.0, max_minutos) * 60
    nuevos: list[dict] = []
    entradas_cache: list[dict] = []
    revisados = 0
    procesados = 0
    pendientes = 0
    n0 = len(df)
    print(
        f"FactSet: {fecha_inicio:%d/%m/%Y} a {hoy:%d/%m/%Y} | "
        f"{len(candidatos):,} fechas por comprobar | "
        f"{len(df):,} informes históricos existentes"
    )

    # Lotes acotados para persistir el avance incluso si vence el tiempo del runner.
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for inicio in range(0, len(candidatos), 150):
            if time.monotonic() >= limite:
                pendientes = len(candidatos) - inicio
                break
            lote = candidatos[inicio:inicio + 150]
            futuros = {pool.submit(descargar, dia, sufijo): (dia, sufijo) for dia, sufijo in lote}
            for futuro in as_completed(futuros):
                dia, sufijo = futuros[futuro]
                revisados += 1
                try:
                    status, row = futuro.result()
                except Exception as exc:
                    status, row = f"error_worker:{type(exc).__name__}", None
                if status in {"ok", "404", "sin_match"}:
                    entradas_cache.append({
                        "dia": dia.isoformat(), "sufijo": sufijo,
                        "status": status, "parser_v": PARSER_VERSION,
                    })
                if row:
                    nuevos.append(row)
                if revisados % CHECKPOINT_CADA == 0:
                    if nuevos:
                        df = pd.concat([df, pd.DataFrame(nuevos)], ignore_index=True)
                        nuevos = []
                    if entradas_cache:
                        cache = pd.concat([cache, pd.DataFrame(entradas_cache)], ignore_index=True)
                        entradas_cache = []
                    df = leer_base_esquema(df)
                    cache = cache.drop_duplicates(["dia", "sufijo"], keep="last")
                    guardar(df, cache, dir_data)
                if time.monotonic() >= limite:
                    pendientes = len(candidatos) - inicio - revisados % 150
                    for pendiente in futuros:
                        pendiente.cancel()
                    break
            if nuevos:
                df = pd.concat([df, pd.DataFrame(nuevos)], ignore_index=True)
                nuevos = []
            if entradas_cache:
                cache = pd.concat([cache, pd.DataFrame(entradas_cache)], ignore_index=True)
                entradas_cache = []
            df = leer_base_esquema(df)
            cache = cache.drop_duplicates(["dia", "sufijo"], keep="last")
            guardar(df, cache, dir_data)
            procesados = min(inicio + len(lote), len(candidatos))
            print(
                f"FactSet: {procesados:,}/{len(candidatos):,} | "
                f"informes: {len(df):,} | chequeos persistidos: {len(cache):,}"
            )
            if time.monotonic() >= limite:
                if pendientes == 0:
                    pendientes = len(candidatos) - procesados
                break

    # Normalización y deduplicación final, con escritura atómica.
    df = leer_base_esquema(df)
    cache = cache.drop_duplicates(["dia", "sufijo"], keep="last")
    guardar(df, cache, dir_data)
    return {
        "revisados": revisados,
        "informes_nuevos": len(df) - n0,
        "base": len(normalizar_base(df)),
        "cache": len(cache),
        "pendientes": max(0, pendientes),
        "estadisticas": dict(_STATS),
    }


def leer_base_esquema(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza un DataFrame en memoria conservando el esquema completo."""
    d = df.copy()
    for c in COLS:
        if c not in d:
            d[c] = np.nan
    d["fecha"] = pd.to_datetime(d["fecha"], errors="coerce")
    d = d.dropna(subset=["fecha"]).copy()
    for c in COLS[1:8] + ["target_return_gap_pp"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    for c in ("price_source", "target_source", "url"):
        d[c] = d[c].fillna("").astype(str)
    return d[COLS]


def _numero_json(x):
    try:
        v = float(x)
        return round(v, 4) if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def cargar_payload(ruta: str | Path = Path("data") / CSV_NAME) -> dict:
    """Serie compacta para la interfaz; los CSV permanecen como fuente de verdad."""
    path = Path(ruta)
    if not path.exists():
        return {"rows": [], "count": 0, "source": "FactSet Earnings Insight", "status": "sin_base"}
    df = normalizar_base(leer_base(path))
    if df.empty:
        return {"rows": [], "count": 0, "source": "FactSet Earnings Insight", "status": "base_vacia"}

    # Auditoría de precios: conserva crashes verificados; excluye errores no verificables.
    d = df.copy()
    d["fecha"] = pd.to_datetime(d["fecha"], errors="coerce")
    for c in ("sp500_price", "forward_pe", "sp500_fwd_eps", "target_price_12m", "ret_12m_price_pct"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    calc = (d["target_price_12m"] / d["sp500_price"] - 1) * 100
    d["verificado"] = ((calc - d["ret_12m_price_pct"]).abs() <= TOL_RET_PP).fillna(False)
    eps_raw = d["sp500_price"] / d["forward_pe"]
    referencia = eps_raw.where(d["verificado"])
    price_clean = d["sp500_price"].copy()
    flags = pd.Series("", index=d.index, dtype=object)
    for k, idx in enumerate(d.index):
        if bool(d.at[idx, "verificado"]) or pd.isna(eps_raw.loc[idx]):
            continue
        vecinos = pd.concat([
            referencia.iloc[max(0, k - 3):k],
            referencia.iloc[k + 1:k + 4],
        ]).dropna()
        if len(vecinos) >= 2 and eps_raw.loc[idx] > 0:
            desviacion = abs(np.log(eps_raw.loc[idx] / vecinos.median()))
            if desviacion > 0.12:
                price_clean.loc[idx] = np.nan
                flags.loc[idx] = "precio_no_verificado"
    d["precio_limpio"] = price_clean
    d["eps_limpio"] = d["precio_limpio"] / d["forward_pe"]
    d["retorno_objetivo"] = d["ret_12m_price_pct"].where(
        d["ret_12m_price_pct"].notna() & d["precio_limpio"].notna(),
        (d["target_price_12m"] / d["precio_limpio"] - 1) * 100,
    )
    rows = []
    for _, r in d.iterrows():
        url = str(r.get("url") or "")
        if url and urlparse(url).scheme not in ("https", "http"):
            url = ""
        rows.append({
            "d": pd.Timestamp(r["fecha"]).strftime("%Y-%m-%d"),
            "p": _numero_json(r["precio_limpio"]),
            "pr": _numero_json(r["sp500_price"]),
            "pe": _numero_json(r["forward_pe"]),
            "eps": _numero_json(r["eps_limpio"]),
            "t": _numero_json(r["target_price_12m"]),
            "r": _numero_json(r["retorno_objetivo"]),
            "gap": _numero_json(r["target_return_gap_pp"]),
            "g0": _numero_json(r["g_cy0"]),
            "g1": _numero_json(r["g_cy1"]),
            "ok": bool(r["verificado"]),
            "flag": str(flags.loc[r.name]),
            "ps": str(r["price_source"] or ""),
            "ts": str(r["target_source"] or ""),
            "u": url,
        })
    return {
        "rows": rows,
        "count": len(rows),
        "from": rows[0]["d"],
        "to": rows[-1]["d"],
        "source": "FactSet Earnings Insight",
        "parser": PARSER_VERSION,
        "status": "ok",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Reconstrucción incremental de FactSet Earnings Insight.")
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--start-date", default=FECHA_INICIO.isoformat())
    ap.add_argument("--max-minutes", type=float, default=50)
    ap.add_argument("--rebuild", action="store_true", help="Recrea CSV y caché desde la fecha inicial.")
    args = ap.parse_args()
    inicio = datetime.strptime(args.start_date, "%Y-%m-%d").date()
    resumen = reconstruir(
        Path(args.data_dir),
        fecha_inicio=inicio,
        max_minutos=args.max_minutes,
        forzar=args.rebuild,
    )
    print(
        "FactSet final: "
        f"{resumen['base']:,} informes | {resumen['cache']:,} chequeos | "
        f"{resumen['revisados']:,} solicitudes esta corrida | "
        f"{resumen['pendientes']:,} pendientes"
    )
    print("Diagnóstico:", resumen["estadisticas"])
    return 0 if resumen["pendientes"] == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
