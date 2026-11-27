"""Reporte HTML visual de resoluciones INDECOPI.

Genera un dashboard estático y autocontenido (sin CDN, funciona con file://):
KPIs, distribución por estado, top motivos, top entidades, cronología y una
tabla interactiva con búsqueda, filtros, orden, panel de detalle y export CSV.

API pública (compatible con orquestacion/lote.py y __main__.py):
    generar_reporte(ruta_db: Path, salida_html: Path, entrada: Path | None = None) -> Path
"""
from __future__ import annotations

import html
import json
import math
import os
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import db

# ─────────────────────────────────────────────────────────────────────────────
# Sistema de color "Tinta & sello" — identidad legal/financiera peruana
# ─────────────────────────────────────────────────────────────────────────────
INK        = "#101B3D"   # navy profundo (campos dominantes / header)
PRIMARY    = "#0032A1"   # azul institucional (identidad, títulos, barras)
TEAL       = "#12A594"   # acento 2
AMBER      = "#ED8B00"   # énfasis / alerta
MAGENTA    = "#C2185B"   # acento 3
VIOLET     = "#6D28D9"
SUCCESS    = "#1B7F4B"
DANGER     = "#C62828"
INFO       = "#1D4ED8"
GRAY       = "#5C6270"
REST_BAR   = "#C3CAD9"   # gris para "resto" en rankings

# Paleta categórica (≤7) para motivos — separable por tono y luminosidad
CATEGORICA = [PRIMARY, TEAL, AMBER, MAGENTA, INFO, SUCCESS, VIOLET]

ESTADO_COLOR = {
    "ok":               SUCCESS,
    "extraido":         INFO,
    "cargado":          TEAL,
    "pendiente_ia":     AMBER,
    "sin_antecedentes": MAGENTA,
    "sin_texto":        VIOLET,
    "error_llm":        DANGER,
    "error":            GRAY,
}
ESTADO_LABEL = {
    "ok":               "Clasificado",
    "extraido":         "Extraído",
    "cargado":          "Cargado",
    "pendiente_ia":     "Pendiente IA",
    "sin_antecedentes": "Sin antecedentes",
    "sin_texto":        "Sin texto",
    "error_llm":        "Error LLM",
    "error":            "Error",
}
ESTADO_ORDEN = ["ok", "extraido", "cargado", "pendiente_ia",
                "sin_antecedentes", "sin_texto", "error_llm", "error"]
ERRORES = {"error_llm", "sin_texto", "error"}

# ─────────────────────────────────────────────────────────────────────────────
# Íconos de línea (un solo estilo, grosor 1.8, currentColor)
# ─────────────────────────────────────────────────────────────────────────────
def _ic(paths: str) -> str:
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
            'aria-hidden="true">' + paths + '</svg>')

ICONS = {
    "doc":      _ic('<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/><path d="M10 13h6M10 17h6"/>'),
    "spark":    _ic('<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z"/>'),
    "layers":   _ic('<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>'),
    "alert":    _ic('<path d="M12 3l10 18H2z"/><path d="M12 10v5"/><path d="M12 18h.01"/>'),
    "building": _ic('<path d="M4 21V5l8-2v18"/><path d="M12 9l8 2v10"/><path d="M7 9h2M7 13h2M7 17h2M15 13h2M15 17h2"/>'),
    "calendar": _ic('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
    "search":   _ic('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>'),
    "download": _ic('<path d="M12 3v12"/><path d="M7 11l5 5 5-5"/><path d="M4 21h16"/>'),
    "sun":      _ic('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    "moon":     _ic('<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>'),
    "close":    _ic('<path d="M6 6l12 12M18 6L6 18"/>'),
    "chevron":  _ic('<path d="M9 6l6 6-6 6"/>'),
    "external": _ic('<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v6H5V6h6"/>'),
    "copy":     _ic('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'),
    "reset":    _ic('<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>'),
    "rows":     _ic('<path d="M4 6h16M4 12h16M4 18h16"/>'),
    "stamp":    _ic('<path d="M9 3h6v5l2 3H7l2-3z"/><path d="M5 14h14v4H5z"/><path d="M4 21h16"/>'),
    "filter":   _ic('<path d="M3 5h18l-7 8v6l-4 2v-8z"/>'),
}

# ─────────────────────────────────────────────────────────────────────────────
# Utilidades
# ─────────────────────────────────────────────────────────────────────────────
def _esc(x) -> str:
    return html.escape("" if x is None else str(x))

def _norm(s) -> str:
    s = "" if s is None else str(s)
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.lower().strip()

def _truncate(s, n: int) -> str:
    s = "" if s is None else str(s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"

def _href(ubi: str, entrada: Path | None, salida_dir: Path) -> str:
    if entrada is None:
        return _esc(ubi)
    try:
        rel = os.path.relpath(entrada / ubi, salida_dir).replace(os.sep, "/")
        return _esc(rel)
    except ValueError:
        return _esc(ubi)

def _empty_chart(msg: str) -> str:
    return ('<div class="chart-empty">' + ICONS["layers"] +
            '<p>' + _esc(msg) + '</p></div>')

# ─────────────────────────────────────────────────────────────────────────────
# Gráficos SVG (server-side: visibles incluso sin JavaScript)
# ─────────────────────────────────────────────────────────────────────────────
def _donut_svg(items: list[tuple[str, int, str]]) -> str:
    total = sum(v for _, v, _ in items)
    if total <= 0:
        return _empty_chart("Aún no hay resoluciones")
    r = 54.0
    C = 2 * math.pi * r
    off = 0.0
    segs = []
    for label, v, color in items:
        if v <= 0:
            continue
        frac = v / total
        dash = frac * C
        segs.append(
            f'<circle cx="80" cy="80" r="{r}" fill="none" stroke="{color}" '
            f'stroke-width="22" stroke-dasharray="{dash:.3f} {C - dash:.3f}" '
            f'stroke-dashoffset="{-off:.3f}" transform="rotate(-90 80 80)">'
            f'<title>{_esc(label)}: {v} ({frac * 100:.1f}%)</title></circle>'
        )
        off += dash
    return (
        '<svg viewBox="0 0 160 160" class="donut" role="img" '
        'aria-label="Distribución por estado del pipeline">'
        + "".join(segs)
        + f'<text x="80" y="76" text-anchor="middle" class="donut-num">{total}</text>'
        + '<text x="80" y="94" text-anchor="middle" class="donut-cap">resoluciones</text>'
        + '</svg>'
    )

def _hbar_svg(items: list[tuple[str, int]], colors: list[str],
              emphasis_top: bool = False) -> str:
    items = [(l, v) for l, v in items if v > 0]
    if not items:
        return _empty_chart("Sin datos para graficar")
    items.sort(key=lambda x: -x[1])
    top = items[:7]
    rest = items[7:]
    if rest:
        top.append((f"Otros ({len(rest)})", sum(v for _, v in rest)))
    maxv = max(v for _, v in top) or 1
    label_w, bar_x, bar_w, row_h, pad = 232, 244, 400, 40, 8
    h = pad * 2 + row_h * len(top)
    parts = [f'<svg viewBox="0 0 720 {h}" class="hbar" role="img">']
    for i, (label, v) in enumerate(top):
        y = pad + i * row_h
        bw = max(2.0, bar_w * v / maxv)
        if emphasis_top:
            color = AMBER if i == 0 else REST_BAR
        else:
            color = REST_BAR if (rest and i == len(top) - 1) else colors[i % len(colors)]
        disp = _truncate(label, 32)
        parts.append(
            f'<g class="bar-g"><title>{_esc(label)}: {v}</title>'
            f'<text x="{label_w}" y="{y + 24}" text-anchor="end" class="bar-label">{_esc(disp)}</text>'
            f'<rect x="{bar_x}" y="{y + 8}" width="{bw:.1f}" height="22" rx="4" fill="{color}"/>'
            f'<text x="{bar_x + bw + 8:.1f}" y="{y + 24}" class="bar-val">{v}</text>'
            f'</g>'
        )
    parts.append('</svg>')
    return "".join(parts)

def _year_svg(years: dict[str, int]) -> str:
    if not years:
        return _empty_chart("Sin fechas de resolución registradas")
    ys = sorted(years.items())
    maxv = max(v for _, v in ys) or 1
    n = len(ys)
    W, H, base, left, right = 720, 232, 186, 44, 20
    avail = W - left - right
    step = avail / n
    bw = min(64.0, step * 0.6)
    parts = [f'<svg viewBox="0 0 {W} {H}" class="vbar" role="img">']
    parts.append(f'<line x1="{left}" y1="{base}" x2="{W - right}" y2="{base}" class="axis"/>')
    for i, (yr, v) in enumerate(ys):
        x = left + step * i + (step - bw) / 2
        bh = max(2.0, (base - 34) * v / maxv)
        y = base - bh
        color = AMBER if v == maxv else PRIMARY
        parts.append(
            f'<g class="bar-g"><title>{yr}: {v} resoluciones</title>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" fill="{color}"/>'
            f'<text x="{x + bw / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" class="bar-val">{v}</text>'
            f'<text x="{x + bw / 2:.1f}" y="{base + 20}" text-anchor="middle" class="bar-label">{yr}</text>'
            f'</g>'
        )
    parts.append('</svg>')
    return "".join(parts)

def _kpi(icon: str, label: str, value, sub: str, color: str) -> str:
    return (
        f'<article class="kpi reveal" style="--kpi:{color}">'
        f'<div class="kpi-ic">{ICONS[icon]}</div>'
        f'<div class="kpi-body"><div class="kpi-val">{_esc(value)}</div>'
        f'<div class="kpi-label">{_esc(label)}</div>'
        f'<div class="kpi-sub">{_esc(sub)}</div></div></article>'
    )

def _estado_badge(estado: str) -> str:
    color = ESTADO_COLOR.get(estado, GRAY)
    label = ESTADO_LABEL.get(estado, estado or "—")
    return f'<span class="badge" style="--b:{color}"><i></i>{_esc(label)}</span>'

# ─────────────────────────────────────────────────────────────────────────────
# Plantilla HTML (tokens %%...%%; sin dependencias externas)
# ─────────────────────────────────────────────────────────────────────────────
_HTML = r"""<!doctype html>
<html lang="es" data-theme="light" data-density="comodo">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Resoluciones INDECOPI · Reporte del pipeline</title>
<style>
:root{
  --ink:#101B3D; --primary:#0032A1; --teal:#12A594; --amber:#ED8B00; --magenta:#C2185B;
  --violet:#6D28D9; --success:#1B7F4B; --danger:#C62828; --info:#1D4ED8;
  --text:#23262F; --mid:#5C6270; --faint:#8A90A0; --line:#E3E6EE;
  --bg:#F4F6FB; --surface:#FFFFFF; --surface2:#F8FAFF; --scrim:rgba(16,27,61,.46);
  --radius:10px; --shadow:0 10px 30px rgba(16,27,61,.10); --header-h:64px;
  --grad-hero:linear-gradient(120deg,#101B3D 0%,#0032A1 46%,#0E6E66 100%);
}
[data-theme="dark"]{
  --text:#E8ECF8; --mid:#A7AEC4; --faint:#7C849C; --line:#26304F;
  --bg:#0C1226; --surface:#131B36; --surface2:#0F1730; --scrim:rgba(4,8,20,.62);
  --shadow:0 12px 34px rgba(0,0,0,.42);
  --grad-hero:linear-gradient(120deg,#0A1130 0%,#12308F 48%,#0B5E57 100%);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:var(--bg); color:var(--text);
  font-family:"Inter","Segoe UI",system-ui,-apple-system,"Source Sans Pro",Calibri,sans-serif;
  font-size:16px; line-height:1.5; -webkit-font-smoothing:antialiased;
}
/* scrollbars con el lenguaje visual propio */
*{scrollbar-width:thin; scrollbar-color:var(--primary) var(--surface2)}
*::-webkit-scrollbar{width:11px;height:11px}
*::-webkit-scrollbar-track{background:var(--surface2)}
*::-webkit-scrollbar-thumb{background:linear-gradient(var(--primary),var(--teal));border-radius:8px;border:2px solid var(--surface2)}
*::-webkit-scrollbar-thumb:hover{background:linear-gradient(var(--teal),var(--amber))}

/* fondo en capas: aurora + grano */
.bg-aurora{position:fixed;inset:0;z-index:-2;pointer-events:none;
  background:
   radial-gradient(620px 420px at 12% -6%, color-mix(in srgb,var(--primary) 16%, transparent), transparent 70%),
   radial-gradient(560px 420px at 92% 4%, color-mix(in srgb,var(--teal) 14%, transparent), transparent 70%),
   radial-gradient(700px 520px at 70% 108%, color-mix(in srgb,var(--magenta) 9%, transparent), transparent 72%);}
.bg-grain{position:fixed;inset:0;z-index:-1;pointer-events:none;opacity:.05;mix-blend-mode:multiply;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");}
[data-theme="dark"] .bg-grain{opacity:.07;mix-blend-mode:screen}

/* header fijo */
header{position:fixed;top:0;left:0;right:0;height:var(--header-h);z-index:50;
  display:flex;align-items:center;gap:16px;padding:0 24px;
  background:color-mix(in srgb,var(--surface) 86%, transparent);
  backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:12px;min-width:0}
.brand .seal{width:38px;height:38px;border-radius:10px;display:grid;place-items:center;color:#fff;
  background:var(--grad-hero);box-shadow:0 6px 16px rgba(0,50,161,.35);flex:0 0 auto}
.brand .seal svg{width:21px;height:21px}
.brand h1{font-size:16px;margin:0;font-weight:700;letter-spacing:.2px;white-space:nowrap}
.brand small{display:block;color:var(--mid);font-size:11.5px;font-weight:500;white-space:nowrap}
nav{display:flex;gap:4px;margin-left:8px;overflow-x:auto;scrollbar-width:none}
nav::-webkit-scrollbar{display:none}
nav a{color:var(--mid);text-decoration:none;font-size:13px;font-weight:600;padding:7px 12px;border-radius:999px;white-space:nowrap;transition:.18s}
nav a:hover{color:var(--primary);background:color-mix(in srgb,var(--primary) 9%, transparent)}
nav a.active{color:#fff;background:var(--primary)}
.hactions{margin-left:auto;display:flex;gap:8px;align-items:center}
.gen{color:var(--faint);font-size:11.5px;white-space:nowrap}

/* botones */
.btn{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);background:var(--surface);
  color:var(--text);font:inherit;font-size:13px;font-weight:600;padding:8px 14px;border-radius:9px;cursor:pointer;
  transition:.16s;white-space:nowrap}
.btn svg{width:16px;height:16px}
.btn:hover{border-color:var(--primary);color:var(--primary);transform:translateY(-1px);box-shadow:0 6px 16px rgba(0,50,161,.14)}
.btn:active{transform:translateY(0)}
.btn.primary{background:var(--primary);border-color:var(--primary);color:#fff}
.btn.primary:hover{background:color-mix(in srgb,var(--primary) 86%, #000);color:#fff}
.btn.icon{padding:8px 10px}
.btn[aria-pressed="true"]{background:color-mix(in srgb,var(--primary) 12%, var(--surface));border-color:var(--primary);color:var(--primary)}

main{max-width:1240px;margin:0 auto;padding:calc(var(--header-h) + 28px) 24px 64px}
section{scroll-margin-top:calc(var(--header-h) + 20px);margin-bottom:56px}
.sec-head{display:flex;align-items:baseline;gap:14px;margin:0 0 18px;flex-wrap:wrap}
.sec-tag{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--teal);
  background:color-mix(in srgb,var(--teal) 12%, var(--surface));padding:4px 10px;border-radius:999px}
.sec-head h2{margin:0;font-size:22px;font-weight:700;color:var(--text)}
.sec-head .unit{color:var(--faint);font-size:13px;font-weight:500}

/* hero */
.hero{position:relative;overflow:hidden;border-radius:16px;color:#fff;padding:40px 40px 34px;margin-bottom:28px;
  background:var(--grad-hero);box-shadow:var(--shadow)}
.hero::before{content:"";position:absolute;inset:0;opacity:.16;mix-blend-mode:overlay;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")}
.hero::after{content:"";position:absolute;width:520px;height:520px;border-radius:50%;top:-260px;right:-140px;
  background:radial-gradient(circle,rgba(255,255,255,.22),transparent 65%);animation:drift 14s ease-in-out infinite alternate}
@keyframes drift{from{transform:translate(0,0)}to{transform:translate(-70px,60px)}}
.hero .eyebrow{position:relative;font-size:12px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#9FE8E0;margin:0 0 10px}
.hero h2{position:relative;margin:0 0 10px;font-size:32px;line-height:1.18;font-weight:800;max-width:820px}
.hero p{position:relative;margin:0;color:#D7E0F5;font-size:15px;max-width:760px}
.hero .hero-meta{position:relative;display:flex;gap:22px;margin-top:20px;flex-wrap:wrap;font-size:13px;color:#BCC9EA}
.hero .hero-meta b{color:#fff}

/* KPIs */
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:16px;margin-bottom:28px}
.kpi{position:relative;background:var(--surface);border-radius:var(--radius);padding:18px 18px 16px;
  box-shadow:var(--shadow);overflow:hidden;border:1px solid var(--line)}
.kpi::before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--kpi)}
.kpi-ic{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:var(--kpi);
  background:color-mix(in srgb,var(--kpi) 13%, var(--surface));margin-bottom:12px}
.kpi-ic svg{width:21px;height:21px}
.kpi-val{font-size:32px;font-weight:800;line-height:1.05;color:var(--text);letter-spacing:-.5px}
.kpi-label{font-size:13px;font-weight:600;color:var(--mid);margin-top:4px}
.kpi-sub{font-size:11.5px;color:var(--faint);margin-top:2px}

/* tarjetas / paneles */
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:22px}
.grid-2{display:grid;grid-template-columns:340px 1fr;gap:20px}
.grid-2b{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.panel h3{margin:0 0 4px;font-size:15px;font-weight:700}
.panel .lead{margin:0 0 16px;color:var(--mid);font-size:13px}
.panel .lead b{color:var(--text)}

/* donut + leyenda */
.donut-wrap{display:flex;flex-direction:column;align-items:center;gap:14px}
.donut{width:190px;height:190px}
.donut-num{font-size:30px;font-weight:800;fill:var(--text)}
.donut-cap{font-size:10.5px;fill:var(--faint);letter-spacing:.06em}
.legend{list-style:none;margin:0;padding:0;width:100%;display:flex;flex-direction:column;gap:7px}
.legend li{display:flex;align-items:center;gap:9px;font-size:12.5px;color:var(--mid)}
.legend .dot{width:11px;height:11px;border-radius:3px;flex:0 0 auto}
.legend .lg-label{flex:1;color:var(--text);font-weight:600}
.legend .lg-val{font-weight:700;color:var(--text)}
.legend .lg-pct{color:var(--faint);font-size:11.5px;width:46px;text-align:right}

/* barra de pipeline */
.pipe{display:flex;height:16px;border-radius:999px;overflow:hidden;background:var(--surface2);margin:6px 0 12px}
.pipe span{height:100%;transition:width .6s ease}
.pipe-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:var(--mid)}
.pipe-legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}

/* gráficos */
.chart svg{width:100%;height:auto;display:block}
.bar-label{font-size:12.5px;fill:var(--mid);font-weight:600}
.bar-val{font-size:12.5px;fill:var(--text);font-weight:700}
.axis{stroke:var(--line);stroke-width:1.5}
.bar-g rect{transition:filter .15s, opacity .15s}
.bar-g:hover rect{filter:brightness(1.12)}
.chart-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;
  min-height:180px;color:var(--faint);border:1.5px dashed var(--line);border-radius:var(--radius)}
.chart-empty svg{width:30px;height:30px}
.chart-empty p{margin:0;font-size:13px}

/* toolbar de detalle (controles vivos, siempre visibles) */
.toolbar{position:sticky;top:var(--header-h);z-index:20;background:color-mix(in srgb,var(--surface) 92%, transparent);
  backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px;margin-bottom:16px;
  display:flex;flex-direction:column;gap:12px;box-shadow:var(--shadow)}
.tb-row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.search{position:relative;flex:1;min-width:220px}
.search svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);width:16px;height:16px;color:var(--faint)}
.search input{width:100%;padding:10px 34px 10px 38px;border:1px solid var(--line);border-radius:9px;background:var(--surface2);
  color:var(--text);font:inherit;font-size:14px;transition:.16s}
.search input:focus{outline:none;border-color:var(--primary);box-shadow:0 0 0 3px color-mix(in srgb,var(--primary) 18%, transparent)}
.search .clear{position:absolute;right:8px;top:50%;transform:translateY(-50%);border:none;background:none;color:var(--faint);
  cursor:pointer;font-size:16px;line-height:1;padding:4px;display:none}
select{padding:9px 12px;border:1px solid var(--line);border-radius:9px;background:var(--surface2);color:var(--text);
  font:inherit;font-size:13px;font-weight:600;cursor:pointer;max-width:230px}
select:focus{outline:none;border-color:var(--primary)}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{border:1px solid var(--line);background:var(--surface2);color:var(--mid);font:inherit;font-size:12.5px;font-weight:600;
  padding:6px 12px;border-radius:999px;cursor:pointer;transition:.15s;display:inline-flex;align-items:center;gap:7px}
.chip i{width:9px;height:9px;border-radius:50%;background:var(--c,var(--faint))}
.chip .n{color:var(--faint);font-weight:700}
.chip:hover{border-color:var(--c,var(--primary));color:var(--text)}
.chip[aria-pressed="true"]{background:color-mix(in srgb,var(--c,var(--primary)) 15%, var(--surface));
  border-color:var(--c,var(--primary));color:var(--text)}
.count{margin-left:auto;color:var(--mid);font-size:13px;font-weight:600;white-space:nowrap}
.count b{color:var(--primary)}

/* tabla */
.table-wrap{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);overflow:auto}
table{width:100%;border-collapse:collapse;font-size:13.5px;min-width:900px}
thead th{position:sticky;top:0;background:var(--surface2);z-index:5;text-align:left;padding:0;border-bottom:2px solid var(--line)}
thead th button{width:100%;text-align:left;background:none;border:none;font:inherit;font-size:11.5px;font-weight:700;
  letter-spacing:.06em;text-transform:uppercase;color:var(--mid);padding:13px 14px;cursor:pointer;display:flex;align-items:center;gap:6px}
thead th button:hover{color:var(--primary)}
thead th .arr{opacity:.35;font-size:10px}
thead th.sorted .arr{opacity:1;color:var(--primary)}
tbody td{padding:13px 14px;border-bottom:1px solid var(--line);vertical-align:middle;color:var(--text)}
[data-density="compact"] tbody td{padding:7px 14px;font-size:12.5px}
tbody tr{cursor:pointer;transition:background .13s}
tbody tr:hover{background:color-mix(in srgb,var(--primary) 6%, var(--surface))}
tbody tr:last-child td{border-bottom:none}
.c-nro{font-weight:700;white-space:nowrap}
.c-nro .rowbtn{border:none;background:color-mix(in srgb,var(--primary) 10%, var(--surface));color:var(--primary);
  width:24px;height:24px;border-radius:7px;cursor:pointer;display:inline-grid;place-items:center;margin-right:9px;vertical-align:middle;transition:.15s}
.c-nro .rowbtn svg{width:14px;height:14px}
tbody tr:hover .rowbtn{background:var(--primary);color:#fff}
.c-fecha{white-space:nowrap;color:var(--mid);font-variant-numeric:tabular-nums}
.c-pdf{text-align:center}
.pdflink{color:var(--primary);display:inline-grid;place-items:center;width:30px;height:30px;border-radius:8px;transition:.15s}
.pdflink svg{width:16px;height:16px}
.pdflink:hover{background:color-mix(in srgb,var(--primary) 12%, var(--surface))}
.badge{display:inline-flex;align-items:center;gap:7px;font-size:11.5px;font-weight:700;padding:4px 10px;border-radius:999px;
  background:color-mix(in srgb,var(--b) 15%, var(--surface));color:color-mix(in srgb,var(--b) 76%, #141414);white-space:nowrap}
[data-theme="dark"] .badge{color:color-mix(in srgb,var(--b) 72%, #ffffff)}
.badge i{width:8px;height:8px;border-radius:50%;background:var(--b)}
.motivo-pill{display:inline-block;max-width:230px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:12px;font-weight:600;color:var(--text);background:var(--surface2);border:1px solid var(--line);
  padding:3px 10px;border-radius:999px;vertical-align:middle}
.empty-filter{padding:40px;text-align:center;color:var(--faint);font-size:14px;display:none}

/* drawer de detalle */
.scrim{position:fixed;inset:0;background:var(--scrim);opacity:0;pointer-events:none;transition:opacity .25s;z-index:80}
.scrim.show{opacity:1;pointer-events:auto}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(560px,100vw);background:var(--surface);z-index:90;
  transform:translateX(102%);transition:transform .3s cubic-bezier(.22,.9,.3,1);box-shadow:-16px 0 48px rgba(16,27,61,.28);
  display:flex;flex-direction:column}
.drawer.open{transform:translateX(0)}
.drawer-head{display:flex;align-items:flex-start;gap:12px;padding:20px 22px;border-bottom:1px solid var(--line)}
.drawer-head .t{flex:1;min-width:0}
.drawer-head h3{margin:0 0 6px;font-size:18px;font-weight:800}
.drawer-head .x{border:1px solid var(--line);background:var(--surface2);color:var(--mid);width:34px;height:34px;border-radius:9px;
  cursor:pointer;display:grid;place-items:center;flex:0 0 auto;transition:.15s}
.drawer-head .x:hover{color:var(--danger);border-color:var(--danger)}
.drawer-head .x svg{width:16px;height:16px}
.drawer-body{padding:20px 22px;overflow-y:auto;flex:1}
.dgrid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:18px}
.dfield{background:var(--surface2);border:1px solid var(--line);border-radius:9px;padding:10px 12px}
.dfield .k{font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--faint)}
.dfield .v{font-size:13.5px;font-weight:600;color:var(--text);margin-top:3px;word-break:break-word}
.dfield.wide{grid-column:1/-1}
.callout{display:flex;gap:10px;border-radius:9px;padding:12px 14px;margin-bottom:16px;font-size:13px;
  background:color-mix(in srgb,var(--danger) 11%, var(--surface));border:1px solid color-mix(in srgb,var(--danger) 40%, var(--line));
  color:color-mix(in srgb,var(--danger) 80%, #141414)}
[data-theme="dark"] .callout{color:color-mix(in srgb,var(--danger) 70%, #fff)}
.callout svg{width:18px;height:18px;flex:0 0 auto;color:var(--danger)}
.dsec-title{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--teal);margin:0 0 8px}
.ant-box{background:var(--surface2);border:1px solid var(--line);border-radius:9px;padding:14px 16px;max-height:340px;overflow:auto;
  font-size:13px;line-height:1.6;white-space:pre-wrap;color:var(--text);font-family:inherit}
.drawer-foot{padding:14px 22px;border-top:1px solid var(--line);display:flex;gap:10px;flex-wrap:wrap}

/* toast */
.toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%) translateY(20px);background:var(--ink);color:#fff;
  padding:11px 20px;border-radius:999px;font-size:13px;font-weight:600;opacity:0;pointer-events:none;transition:.28s;z-index:120;
  box-shadow:0 10px 30px rgba(16,27,61,.4)}
.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}

footer{max-width:1240px;margin:0 auto;padding:0 24px 48px;color:var(--faint);font-size:12px;line-height:1.6}
footer b{color:var(--mid)}

/* reveal / entrada */
.reveal{opacity:0;transform:translateY(16px);transition:opacity .55s ease,transform .55s ease}
.reveal.in{opacity:1;transform:none}
.hero .eyebrow,.hero h2,.hero p,.hero .hero-meta{opacity:0;animation:rise .7s ease forwards}
.hero h2{animation-delay:.12s}.hero p{animation-delay:.24s}.hero .hero-meta{animation-delay:.36s}
@keyframes rise{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}

@media (max-width:1080px){.kpis{grid-template-columns:repeat(3,1fr)}.grid-2{grid-template-columns:1fr}.grid-2b{grid-template-columns:1fr}}
@media (max-width:720px){
  header{padding:0 14px;gap:10px}.brand small,.gen{display:none}nav{display:none}
  main{padding:calc(var(--header-h) + 18px) 14px 48px}.hero{padding:28px 22px}.hero h2{font-size:24px}
  .kpis{grid-template-columns:repeat(2,1fr)}.dgrid{grid-template-columns:1fr}.count{margin-left:0;width:100%}
}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}
  .reveal{opacity:1;transform:none}.hero .eyebrow,.hero h2,.hero p,.hero .hero-meta{opacity:1}
}
</style>
</head>
<body>
<div class="bg-aurora"></div><div class="bg-grain"></div>

<header>
  <div class="brand">
    <span class="seal">%%ICON_STAMP%%</span>
    <div><h1>Resoluciones INDECOPI</h1><small>Extracción · clasificación IA · control</small></div>
  </div>
  <nav id="nav">
    <a href="#resumen" class="active">Resumen</a>
    <a href="#motivos">Motivos</a>
    <a href="#entidades">Entidades</a>
    <a href="#cronologia">Cronología</a>
    <a href="#detalle">Detalle</a>
  </nav>
  <div class="hactions">
    <span class="gen">Generado %%GENERADO%%</span>
    <button class="btn icon" id="theme-btn" title="Cambiar tema" aria-label="Cambiar tema">
      <span class="ic-moon">%%ICON_MOON%%</span><span class="ic-sun" style="display:none">%%ICON_SUN%%</span>
    </button>
  </div>
</header>

<main>
  <!-- RESUMEN -->
  <section id="resumen">
    <div class="hero">
      <p class="eyebrow">Pipeline de extracción documental</p>
      <h2>%%HEADLINE%%</h2>
      <p>%%SUBTITLE%%</p>
      <div class="hero-meta">
        <span><b>%%TOTAL%%</b> resoluciones</span>
        <span><b>%%CON_MOTIVO%%</b> clasificadas por IA</span>
        <span><b>%%ENTIDADES_N%%</b> entidades denunciadas</span>
        <span>Periodo <b>%%PERIODO%%</b></span>
      </div>
    </div>

    <div class="kpis">%%KPIS%%</div>

    <div class="grid-2">
      <div class="panel reveal">
        <h3>Estados del pipeline</h3>
        <p class="lead">Distribución de las <b>%%TOTAL%%</b> resoluciones por estado de procesamiento.</p>
        <div class="donut-wrap">%%DONUT%%<ul class="legend">%%DONUT_LEGEND%%</ul></div>
      </div>
      <div class="panel reveal">
        <h3>Avance de procesamiento</h3>
        <p class="lead">De la carga del PDF a la clasificación del motivo por IA.</p>
        <div class="pipe">%%PIPE_BAR%%</div>
        <div class="pipe-legend">%%PIPE_LEGEND%%</div>
        <div style="margin-top:22px">
          <h3>Cobertura de extracción</h3>
          <p class="lead">Sección de antecedentes detectada y motivo clasificado.</p>
          %%COVERAGE%%
        </div>
      </div>
    </div>
  </section>

  <!-- MOTIVOS -->
  <section id="motivos">
    <div class="sec-head"><span class="sec-tag">1 · Hallazgo</span><h2>%%MOTIVOS_TITLE%%</h2><span class="unit">N.º de resoluciones</span></div>
    <div class="panel reveal"><p class="lead">%%MOTIVOS_LEAD%%</p><div class="chart">%%MOTIVOS_CHART%%</div></div>
  </section>

  <!-- ENTIDADES -->
  <section id="entidades">
    <div class="sec-head"><span class="sec-tag">2 · Concentración</span><h2>%%ENTIDADES_TITLE%%</h2><span class="unit">N.º de resoluciones</span></div>
    <div class="panel reveal"><p class="lead">%%ENTIDADES_LEAD%%</p><div class="chart">%%ENTIDADES_CHART%%</div></div>
  </section>

  <!-- CRONOLOGÍA -->
  <section id="cronologia">
    <div class="sec-head"><span class="sec-tag">3 · Evolución</span><h2>Resoluciones por año</h2><span class="unit">N.º según fecha de resolución</span></div>
    <div class="panel reveal"><p class="lead">%%CRONO_LEAD%%</p><div class="chart">%%CRONO_CHART%%</div></div>
  </section>

  <!-- DETALLE -->
  <section id="detalle">
    <div class="sec-head"><span class="sec-tag">4 · Detalle</span><h2>Resoluciones procesadas</h2><span class="unit">clic en una fila para ver el expediente</span></div>

    <div class="toolbar">
      <div class="tb-row">
        <div class="search">%%ICON_SEARCH%%<input id="q" type="search" placeholder="Buscar por N°, denunciante, entidad o motivo…" autocomplete="off"><button class="clear" id="q-clear" aria-label="Limpiar">×</button></div>
        <select id="f-motivo" title="Filtrar por motivo"><option value="">Todos los motivos</option>%%MOTIVO_OPTIONS%%</select>
        <select id="f-entidad" title="Filtrar por entidad"><option value="">Todas las entidades</option>%%ENTIDAD_OPTIONS%%</select>
        <select id="f-sort" title="Ordenar">
          <option value="fecha_desc">Fecha ↓ (reciente)</option>
          <option value="fecha_asc">Fecha ↑ (antigua)</option>
          <option value="nro_asc">N° resolución A–Z</option>
          <option value="denunciante_asc">Denunciante A–Z</option>
          <option value="denunciado_asc">Entidad A–Z</option>
          <option value="motivo_asc">Motivo A–Z</option>
        </select>
        <button class="btn" id="density-btn" aria-pressed="false" title="Alternar densidad">%%ICON_ROWS%%<span>Compacto</span></button>
        <button class="btn" id="reset-btn" title="Restablecer filtros">%%ICON_RESET%%<span>Limpiar</span></button>
        <button class="btn primary" id="export-btn" title="Exportar filas visibles a CSV">%%ICON_DOWNLOAD%%<span>Exportar CSV</span></button>
      </div>
      <div class="tb-row">
        <div class="chips" id="chips">%%ESTADO_CHIPS%%</div>
        <span class="count" id="count"></span>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead><tr>
          <th data-k="nro"><button data-key="nro">N° resolución <span class="arr">↕</span></button></th>
          <th data-k="fecha"><button data-key="fecha">Fecha <span class="arr">↕</span></button></th>
          <th data-k="denunciante"><button data-key="denunciante">Denunciante <span class="arr">↕</span></button></th>
          <th data-k="denunciado"><button data-key="denunciado">Denunciado (entidad) <span class="arr">↕</span></button></th>
          <th data-k="motivo"><button data-key="motivo">Motivo del reclamo <span class="arr">↕</span></button></th>
          <th data-k="estado"><button data-key="estado">Estado <span class="arr">↕</span></button></th>
          <th>PDF</th>
        </tr></thead>
        <tbody id="tbody">%%TABLE_ROWS%%</tbody>
      </table>
      <div class="empty-filter" id="empty-filter">Ninguna resolución coincide con los filtros actuales.</div>
    </div>
    <noscript><p style="color:var(--mid);font-size:13px;margin-top:12px">El reporte es completamente legible sin JavaScript; la búsqueda, los filtros y el panel de detalle requieren JavaScript.</p></noscript>
  </section>
</main>

<footer>
  <p><b>Fuente:</b> base SQLite del pipeline (<code>resoluciones.sqlite</code>) · <b>%%TOTAL%%</b> resoluciones · generado %%GENERADO%%.</p>
  <p>Los motivos son clasificados por un modelo de IA (NVIDIA) a partir de la sección de antecedentes; los casos marcados requieren revisión humana. Los enlaces PDF apuntan a la carpeta de insumos relativa a este archivo.</p>
</footer>

<div class="scrim" id="scrim"></div>
<aside class="drawer" id="drawer" aria-label="Detalle de resolución" aria-hidden="true">
  <div class="drawer-head">
    <div class="t"><h3 id="drawer-title">Detalle</h3><div id="drawer-badge"></div></div>
    <button class="x" id="drawer-close" aria-label="Cerrar">%%ICON_CLOSE%%</button>
  </div>
  <div class="drawer-body" id="drawer-body"></div>
  <div class="drawer-foot">
    <a class="btn primary" id="drawer-pdf" href="#" target="_blank" rel="noopener">%%ICON_EXTERNAL%%<span>Abrir PDF</span></a>
    <button class="btn" id="drawer-copy">%%ICON_COPY%%<span>Copiar JSON</span></button>
  </div>
</aside>
<div class="toast" id="toast"></div>

<script>
(function(){
  "use strict";
  var DATA = %%DATA_JSON%%;
  var BY = {}; DATA.forEach(function(d){ BY[d.ubi]=d; });
  function $(s){ return document.querySelector(s); }
  function $all(s){ return Array.prototype.slice.call(document.querySelectorAll(s)); }
  function esc(s){ return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];}); }
  function norm(s){ return String(s==null?"":s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,""); }
  function toast(msg){ var t=$("#toast"); if(!t)return; t.textContent=msg; t.classList.add("show"); clearTimeout(t._h); t._h=setTimeout(function(){t.classList.remove("show");},2200); }

  try{
    var root=document.documentElement;
    var tbody=$("#tbody"), rows=$all("#tbody tr");
    var state={q:"",estado:"todos",motivo:"",entidad:"",sort:"fecha_desc"};

    /* ---- tema ---- */
    function setTheme(t){ root.setAttribute("data-theme",t); try{localStorage.setItem("rep-theme",t);}catch(e){}
      var moon=$(".ic-moon"),sun=$(".ic-sun"); if(moon&&sun){moon.style.display=t==="dark"?"none":"";sun.style.display=t==="dark"?"":"none";} }
    var saved=null; try{saved=localStorage.getItem("rep-theme");}catch(e){}
    setTheme(saved||(window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"));
    $("#theme-btn").addEventListener("click",function(){ setTheme(root.getAttribute("data-theme")==="dark"?"light":"dark"); });

    /* ---- densidad ---- */
    var dBtn=$("#density-btn");
    function setDensity(d){ root.setAttribute("data-density",d); try{localStorage.setItem("rep-density",d);}catch(e){}
      dBtn.setAttribute("aria-pressed",d==="compact"?"true":"false"); dBtn.querySelector("span").textContent=d==="compact"?"Cómodo":"Compacto"; }
    var sd=null; try{sd=localStorage.getItem("rep-density");}catch(e){} setDensity(sd||"comodo");
    dBtn.addEventListener("click",function(){ setDensity(root.getAttribute("data-density")==="compact"?"comodo":"compact"); });

    /* ---- filtros + orden ---- */
    function sortRows(){
      var p=state.sort.split("_"), key=p[0], dir=p[1];
      var arr=rows.slice();
      arr.sort(function(a,b){
        var va=a.getAttribute("data-"+key)||"", vb=b.getAttribute("data-"+key)||"";
        if(key==="fecha"){ va=va||"0000"; vb=vb||"0000"; }
        var c=va.localeCompare(vb,"es",{numeric:true,sensitivity:"base"});
        return dir==="asc"?c:-c;
      });
      arr.forEach(function(tr){ tbody.appendChild(tr); });
      $all("thead th").forEach(function(th){
        var k=th.getAttribute("data-k"), arrEl=th.querySelector(".arr");
        th.classList.toggle("sorted",k===key);
        if(arrEl) arrEl.textContent = k===key ? (dir==="asc"?"↑":"↓") : "↕";
      });
    }
    function apply(){
      var vis=0;
      rows.forEach(function(tr){
        var ok = (!state.q || tr.getAttribute("data-search").indexOf(state.q)>=0)
          && (state.estado==="todos" || tr.getAttribute("data-estado")===state.estado)
          && (!state.motivo || tr.getAttribute("data-motivo")===state.motivo)
          && (!state.entidad || tr.getAttribute("data-entidad")===state.entidad);
        tr.style.display=ok?"":"none"; if(ok)vis++;
      });
      $("#count").innerHTML="Mostrando <b>"+vis+"</b> de "+rows.length;
      $("#empty-filter").style.display=vis?"none":"block";
      sortRows();
    }
    var q=$("#q"), qc=$("#q-clear");
    q.addEventListener("input",function(){ state.q=norm(q.value); qc.style.display=q.value?"block":"none"; apply(); });
    qc.addEventListener("click",function(){ q.value=""; state.q=""; qc.style.display="none"; apply(); q.focus(); });
    $("#f-motivo").addEventListener("change",function(e){ state.motivo=e.target.value; apply(); });
    $("#f-entidad").addEventListener("change",function(e){ state.entidad=e.target.value; apply(); });
    $("#f-sort").addEventListener("change",function(e){ state.sort=e.target.value; apply(); });
    $all("#chips .chip").forEach(function(ch){
      ch.addEventListener("click",function(){
        state.estado=ch.getAttribute("data-estado");
        $all("#chips .chip").forEach(function(c){ c.setAttribute("aria-pressed", c===ch?"true":"false"); });
        apply();
      });
    });
    $all("thead th button").forEach(function(b){
      b.addEventListener("click",function(){
        var k=b.getAttribute("data-key");
        var cur=state.sort.split("_");
        state.sort = (cur[0]===k && cur[1]==="asc") ? k+"_desc" : k+"_asc";
        $("#f-sort").value=state.sort; apply();
      });
    });
    $("#reset-btn").addEventListener("click",function(){
      state={q:"",estado:"todos",motivo:"",entidad:"",sort:"fecha_desc"};
      q.value=""; qc.style.display="none"; $("#f-motivo").value=""; $("#f-entidad").value=""; $("#f-sort").value="fecha_desc";
      $all("#chips .chip").forEach(function(c){ c.setAttribute("aria-pressed", c.getAttribute("data-estado")==="todos"?"true":"false"); });
      apply(); toast("Filtros restablecidos");
    });

    /* ---- export CSV ---- */
    $("#export-btn").addEventListener("click",function(){
      var cols=["nro_resolucion","fecha_resolucion","denunciante","denunciado","motivo_reclamo","estado","ubicacion_relativa"];
      var lines=[cols.join(",")];
      $all("#tbody tr").forEach(function(tr){
        if(tr.style.display==="none")return;
        var d=BY[tr.getAttribute("data-ubi")]; if(!d)return;
        var vals=[d.nro,d.fecha,d.denunciante,d.denunciado,d.motivo,d.estado,d.ubi];
        lines.push(vals.map(function(v){ v=String(v==null?"":v); return '"'+v.replace(/"/g,'""')+'"'; }).join(","));
      });
      var blob=new Blob(["\ufeff"+lines.join("\r\n")],{type:"text/csv;charset=utf-8"});
      var a=document.createElement("a"); a.href=URL.createObjectURL(blob); a.download="resoluciones_filtradas.csv";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(function(){URL.revokeObjectURL(a.href);},1000);
      toast("CSV exportado ("+(lines.length-1)+" filas)");
    });

    /* ---- drawer ---- */
    var drawer=$("#drawer"), scrim=$("#scrim"), current=null;
    function field(k,v,wide){ return '<div class="dfield'+(wide?" wide":"")+'"><div class="k">'+esc(k)+'</div><div class="v">'+esc(v||"—")+'</div></div>'; }
    function openDrawer(ubi){
      var d=BY[ubi]; if(!d)return; current=d;
      $("#drawer-title").textContent=d.nro||d.ubi;
      $("#drawer-badge").innerHTML='<span class="badge" style="--b:'+d.color+'"><i></i>'+esc(d.estado_label)+'</span>';
      var h='<div class="dgrid">'
        + field("Fecha de resolución",d.fecha)
        + field("Motivo (IA)",d.motivo)
        + field("Denunciante",d.denunciante)
        + field("Denunciado / entidad",d.denunciado)
        + field("Ubicación",d.ubi,true)
        + field("Creado",d.creacion)
        + field("Actualizado",d.actualizacion)
        + '</div>';
      if(d.error){ h+='<div class="callout">'+%%ICON_ALERT_JS%%+'<div><b>Detalle del error:</b> '+esc(d.error)+'</div></div>'; }
      h+='<p class="dsec-title">Sección de antecedentes</p><div class="ant-box">'+esc(d.antecedentes||"(sin antecedentes extraídos)")+'</div>';
      $("#drawer-body").innerHTML=h;
      $("#drawer-pdf").href=d.pdf||"#";
      drawer.classList.add("open"); drawer.setAttribute("aria-hidden","false"); scrim.classList.add("show");
      document.body.style.overflow="hidden";
    }
    function closeDrawer(){ drawer.classList.remove("open"); drawer.setAttribute("aria-hidden","true"); scrim.classList.remove("show"); document.body.style.overflow=""; current=null; }
    rows.forEach(function(tr){
      tr.addEventListener("click",function(e){ if(e.target.closest("a"))return; openDrawer(tr.getAttribute("data-ubi")); });
    });
    $("#drawer-close").addEventListener("click",closeDrawer);
    scrim.addEventListener("click",closeDrawer);
    document.addEventListener("keydown",function(e){ if(e.key==="Escape")closeDrawer(); });
    $("#drawer-copy").addEventListener("click",function(){
      if(!current)return; var txt=JSON.stringify(current,null,2);
      function ok(){ toast("JSON copiado al portapapeles"); }
      if(navigator.clipboard&&navigator.clipboard.writeText){ navigator.clipboard.writeText(txt).then(ok,function(){fallback();}); } else fallback();
      function fallback(){ var ta=document.createElement("textarea"); ta.value=txt; document.body.appendChild(ta); ta.select(); try{document.execCommand("copy");ok();}catch(e){toast("No se pudo copiar");} ta.remove(); }
    });

    /* ---- scrollspy + reveal ---- */
    var links=$all("#nav a");
    if("IntersectionObserver" in window){
      var spy=new IntersectionObserver(function(es){
        es.forEach(function(en){ if(en.isIntersecting){ links.forEach(function(l){ l.classList.toggle("active", l.getAttribute("href")==="#"+en.target.id); }); } });
      },{rootMargin:"-40% 0px -55% 0px"});
      $all("main section").forEach(function(s){ spy.observe(s); });
      var rev=new IntersectionObserver(function(es){
        es.forEach(function(en){ if(en.isIntersecting){ en.target.classList.add("in"); rev.unobserve(en.target); } });
      },{threshold:.12});
      $all(".reveal").forEach(function(el,i){ el.style.transitionDelay=(Math.min(i,8)*60)+"ms"; rev.observe(el); });
    } else { $all(".reveal").forEach(function(el){ el.classList.add("in"); }); }

    apply();
  }catch(err){
    $all(".reveal").forEach(function(el){ el.classList.add("in"); });
    if(window.console) console.error("Reporte:",err);
  }
})();
</script>
</body>
</html>
"""

# ─────────────────────────────────────────────────────────────────────────────
# Generación
# ─────────────────────────────────────────────────────────────────────────────
def generar_reporte(ruta_db: Path, salida_html: Path, entrada: Path | None = None) -> Path:
    filas = db.leer_todos(ruta_db)
    salida_html.parent.mkdir(parents=True, exist_ok=True)
    salida_dir = salida_html.parent
    generado = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")

    total = len(filas)
    con_motivo = sum(1 for f in filas if f.get("motivo_reclamo"))
    con_ant = sum(1 for f in filas if f.get("antecedentes"))
    errores = sum(1 for f in filas if f.get("estado") in ERRORES)

    estado_counts = Counter(f.get("estado") or "error" for f in filas)
    motivo_counts = Counter(f["motivo_reclamo"] for f in filas if f.get("motivo_reclamo"))
    entidad_counts = Counter(f["denunciado"] for f in filas if f.get("denunciado"))
    year_counts: Counter = Counter()
    for f in filas:
        fe = f.get("fecha_resolucion") or ""
        if len(fe) >= 4 and fe[:4].isdigit():
            year_counts[fe[:4]] += 1
    years = sorted(year_counts)
    periodo = f"{years[0]}–{years[-1]}" if years else "—"
    entidades_n = len(entidad_counts)

    # Titular-afirmación del hero
    if motivo_counts:
        top_m, top_n = motivo_counts.most_common(1)[0]
        pct = round(100 * top_n / con_motivo) if con_motivo else 0
        headline = f"«{_truncate(top_m, 46)}» concentra el {pct}% de los reclamos clasificados"
        subtitle = (f"{con_motivo} de {total} resoluciones tienen motivo identificado por IA; "
                    f"{errores} requieren atención y {entidades_n} entidades aparecen como denunciadas.")
    elif total:
        headline = f"{total} resoluciones cargadas, pendientes de clasificación"
        subtitle = "Ejecuta la etapa de clasificación con IA para identificar el motivo de cada reclamo."
    else:
        headline = "Aún no hay resoluciones cargadas"
        subtitle = "Coloca PDFs en la carpeta de insumos y ejecuta: python -m mi_pipeline cargar --entrada insumos --salida resultados"

    # KPIs
    pct_mot = f"{round(100 * con_motivo / total)}% del total" if total else "sin datos"
    pct_ant = f"{round(100 * con_ant / total)}% del total" if total else "sin datos"
    kpis = "".join([
        _kpi("doc", "Resoluciones", total, "documentos en la base", PRIMARY),
        _kpi("spark", "Clasificadas por IA", con_motivo, pct_mot, SUCCESS),
        _kpi("layers", "Con antecedentes", con_ant, pct_ant, TEAL),
        _kpi("alert", "Con error", errores, "revisar mensaje de error", DANGER),
        _kpi("building", "Entidades", entidades_n, "denunciados distintos", MAGENTA),
        _kpi("calendar", "Periodo", periodo, "años con resoluciones", AMBER),
    ])

    # Donut + leyenda
    donut_items = [(ESTADO_LABEL.get(e, e), estado_counts.get(e, 0), ESTADO_COLOR.get(e, GRAY))
                   for e in ESTADO_ORDEN if estado_counts.get(e, 0) > 0]
    donut = _donut_svg(donut_items)
    legend = "".join(
        f'<li><span class="dot" style="background:{c}"></span>'
        f'<span class="lg-label">{_esc(l)}</span><span class="lg-val">{v}</span>'
        f'<span class="lg-pct">{round(100 * v / total) if total else 0}%</span></li>'
        for l, v, c in donut_items
    ) or '<li><span class="lg-label">Sin datos</span></li>'

    # Barra de pipeline + leyenda
    pipe_segs, pipe_leg = [], []
    for e in ESTADO_ORDEN:
        v = estado_counts.get(e, 0)
        if v <= 0:
            continue
        w = 100 * v / total if total else 0
        c = ESTADO_COLOR.get(e, GRAY)
        pipe_segs.append(f'<span style="width:{w:.2f}%;background:{c}" title="{_esc(ESTADO_LABEL.get(e, e))}: {v}"></span>')
        pipe_leg.append(f'<span><i style="background:{c}"></i>{_esc(ESTADO_LABEL.get(e, e))} · <b>{v}</b></span>')
    pipe_bar = "".join(pipe_segs) or '<span style="width:100%;background:var(--line)"></span>'
    pipe_legend = "".join(pipe_leg) or "<span>Sin datos</span>"

    # Cobertura (barras de progreso simples)
    def _cov(label: str, val: int, color: str) -> str:
        w = round(100 * val / total) if total else 0
        return (f'<div style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;'
                f'font-size:12.5px;font-weight:600;color:var(--mid);margin-bottom:5px">'
                f'<span>{_esc(label)}</span><span style="color:var(--text)">{val} · {w}%</span></div>'
                f'<div style="height:10px;border-radius:999px;background:var(--surface2);overflow:hidden">'
                f'<div style="height:100%;width:{w}%;background:{color};border-radius:999px"></div></div></div>')
    coverage = _cov("Antecedentes detectados", con_ant, TEAL) + _cov("Motivo clasificado", con_motivo, SUCCESS)

    # Gráficos de ranking
    if motivo_counts:
        tm, tn = motivo_counts.most_common(1)[0]
        motivos_title = f"«{_truncate(tm, 40)}» es el motivo más frecuente"
        motivos_lead = (f"Top motivos sobre <b>{con_motivo}</b> resoluciones clasificadas. "
                        f"El primero suma <b>{tn}</b> casos.")
    else:
        motivos_title = "Motivo del reclamo"
        motivos_lead = "Aún no hay motivos clasificados por IA."
    motivos_chart = _hbar_svg(list(motivo_counts.items()), CATEGORICA)

    if entidad_counts:
        te, ten = entidad_counts.most_common(1)[0]
        entidades_title = f"{_truncate(te, 38)} lidera las denuncias"
        entidades_lead = (f"Entidades denunciadas en <b>{total}</b> resoluciones. "
                          f"La primera concentra <b>{ten}</b> casos.")
    else:
        entidades_title = "Entidades denunciadas"
        entidades_lead = "No se extrajo el denunciado del encabezado."
    entidades_chart = _hbar_svg(list(entidad_counts.items()), [PRIMARY], emphasis_top=True)

    if year_counts:
        py = max(year_counts, key=year_counts.get)
        crono_lead = f"Año con más resoluciones: <b>{py}</b> ({year_counts[py]} casos)."
    else:
        crono_lead = "No se extrajo la fecha de resolución del encabezado."
    crono_chart = _year_svg(dict(year_counts))

    # Opciones de selects
    motivo_options = "".join(f'<option value="{_esc(m)}">{_esc(_truncate(m, 44))}</option>'
                             for m in sorted(motivo_counts))
    entidad_options = "".join(f'<option value="{_esc(e)}">{_esc(_truncate(e, 44))}</option>'
                              for e in sorted(entidad_counts))

    # Chips de estado
    chips = [f'<button class="chip" data-estado="todos" aria-pressed="true" style="--c:{PRIMARY}">'
             f'Todos <span class="n">{total}</span></button>']
    for e in ESTADO_ORDEN:
        v = estado_counts.get(e, 0)
        if v <= 0:
            continue
        chips.append(f'<button class="chip" data-estado="{_esc(e)}" aria-pressed="false" '
                     f'style="--c:{ESTADO_COLOR.get(e, GRAY)}"><i></i>{_esc(ESTADO_LABEL.get(e, e))}'
                     f' <span class="n">{v}</span></button>')
    estado_chips = "".join(chips)

    # Filas de tabla + dataset para el drawer
    table_rows, dataset = [], []
    for f in filas:
        ubi = f.get("ubicacion_relativa") or ""
        nro = f.get("nro_resolucion") or ""
        fecha = f.get("fecha_resolucion") or ""
        denunciante = f.get("denunciante") or ""
        denunciado = f.get("denunciado") or ""
        motivo = f.get("motivo_reclamo") or ""
        estado = f.get("estado") or "error"
        error = f.get("mensaje_error") or ""
        href = _href(ubi, entrada, salida_dir)
        search = _norm(" ".join([nro, denunciante, denunciado, motivo, estado, ubi]))
        table_rows.append(
            f'<tr data-ubi="{_esc(ubi)}" data-estado="{_esc(estado)}" data-motivo="{_esc(motivo)}" '
            f'data-entidad="{_esc(denunciado)}" data-fecha="{_esc(fecha)}" data-nro="{_esc(nro)}" '
            f'data-denunciante="{_esc(denunciante)}" data-denunciado="{_esc(denunciado)}" data-search="{_esc(search)}">'
            f'<td class="c-nro"><button class="rowbtn" aria-label="Ver detalle">{ICONS["chevron"]}</button>{_esc(nro or "—")}</td>'
            f'<td class="c-fecha">{_esc(fecha or "—")}</td>'
            f'<td>{_esc(denunciante or "—")}</td>'
            f'<td>{_esc(denunciado or "—")}</td>'
            f'<td><span class="motivo-pill" title="{_esc(motivo)}">{_esc(_truncate(motivo, 30) or "—")}</span></td>'
            f'<td>{_estado_badge(estado)}</td>'
            f'<td class="c-pdf"><a class="pdflink" href="{href}" target="_blank" rel="noopener" title="Abrir PDF">{ICONS["external"]}</a></td>'
            f'</tr>'
        )
        dataset.append({
            "ubi": ubi, "nro": nro, "fecha": fecha, "denunciante": denunciante,
            "denunciado": denunciado, "motivo": motivo, "estado": estado,
            "estado_label": ESTADO_LABEL.get(estado, estado),
            "color": ESTADO_COLOR.get(estado, GRAY), "error": error,
            "antecedentes": f.get("antecedentes") or "",
            "creacion": f.get("fecha_creacion") or "", "actualizacion": f.get("fecha_actualizacion") or "",
            "pdf": href,
        })
    if not table_rows:
        table_rows.append('<tr><td colspan="7" style="text-align:center;color:var(--faint);padding:36px">'
                          'No hay resoluciones en la base. Ejecuta la etapa de carga.</td></tr>')
    data_json = json.dumps(dataset, ensure_ascii=False).replace("</", "<\\/")

    # Reemplazo de tokens
    repl = {
        "%%ICON_STAMP%%": ICONS["stamp"], "%%ICON_MOON%%": ICONS["moon"], "%%ICON_SUN%%": ICONS["sun"],
        "%%ICON_SEARCH%%": ICONS["search"], "%%ICON_ROWS%%": ICONS["rows"], "%%ICON_RESET%%": ICONS["reset"],
        "%%ICON_DOWNLOAD%%": ICONS["download"], "%%ICON_CLOSE%%": ICONS["close"],
        "%%ICON_EXTERNAL%%": ICONS["external"], "%%ICON_COPY%%": ICONS["copy"],
        "%%ICON_ALERT_JS%%": json.dumps(ICONS["alert"]),
        "%%GENERADO%%": _esc(generado), "%%HEADLINE%%": _esc(headline), "%%SUBTITLE%%": _esc(subtitle),
        "%%TOTAL%%": str(total), "%%CON_MOTIVO%%": str(con_motivo), "%%ENTIDADES_N%%": str(entidades_n),
        "%%PERIODO%%": _esc(periodo), "%%KPIS%%": kpis,
        "%%DONUT%%": donut, "%%DONUT_LEGEND%%": legend,
        "%%PIPE_BAR%%": pipe_bar, "%%PIPE_LEGEND%%": pipe_legend, "%%COVERAGE%%": coverage,
        "%%MOTIVOS_TITLE%%": _esc(motivos_title), "%%MOTIVOS_LEAD%%": motivos_lead, "%%MOTIVOS_CHART%%": motivos_chart,
        "%%ENTIDADES_TITLE%%": _esc(entidades_title), "%%ENTIDADES_LEAD%%": entidades_lead, "%%ENTIDADES_CHART%%": entidades_chart,
        "%%CRONO_LEAD%%": crono_lead, "%%CRONO_CHART%%": crono_chart,
        "%%MOTIVO_OPTIONS%%": motivo_options, "%%ENTIDAD_OPTIONS%%": entidad_options,
        "%%ESTADO_CHIPS%%": estado_chips, "%%TABLE_ROWS%%": "".join(table_rows),
        "%%DATA_JSON%%": data_json,
    }
    out = _HTML
    for token, value in repl.items():
        out = out.replace(token, value)

    salida_html.write_text(out, encoding="utf-8")
    return salida_html