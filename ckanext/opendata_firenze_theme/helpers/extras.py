"""Presentazione leggibile degli extras JSON nella scheda dataset.

Il pannello "Extras e interoperabilità" mostra i valori harvested così come
sono: per i campi strutturati (`publisher`, `creator`, `themes_aggregate`,
`theme`, `spatial`) produciamo una stringa leggibile, tenendo il JSON
originale a parte per il dettaglio "Valore originale".
"""

import json

from .constants import THEMES
from .format import odf_frequency_label

_THEME_LABELS = dict(THEMES)

_GEOMETRY_LABELS = {
    "Point": "Punto",
    "MultiPoint": "Punto",
    "LineString": "Linea",
    "MultiLineString": "Linea",
    "Polygon": "Poligono",
    "MultiPolygon": "Poligono",
    "GeometryCollection": "Collezione di geometrie",
    "POINT": "Punto",
    "MULTIPOINT": "Punto",
    "LINESTRING": "Linea",
    "MULTILINESTRING": "Linea",
    "POLYGON": "Poligono",
    "MULTIPOLYGON": "Poligono",
}


def _parse(value):
    """Valore JSON già decodificato (lista/dict) oppure None."""
    if isinstance(value, (list, dict)):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text.startswith(("{", "[")):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _name(value):
    """Nome localizzato {'it': ..., 'en': ...} o stringa."""
    if isinstance(value, dict):
        return value.get("it") or value.get("en") or next(iter(value.values()), "")
    return value if isinstance(value, str) else ""


def _agents(parsed, name_key, id_key):
    """Nomi degli agenti DCAT, con identificatore tra parentesi."""
    if not isinstance(parsed, list):
        return ""
    names = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        name = _name(item.get(name_key))
        ident = item.get(id_key) or ""
        if name:
            names.append(f"{name} ({ident})" if ident else name)
    return "; ".join(names)


def _theme_code(value):
    """Codice tema da un URI o da un codice già breve."""
    text = str(value or "").strip()
    if not text:
        return ""
    return text.rstrip("/").rsplit("/", 1)[-1]


def _themes(values):
    codes = []
    for value in values if isinstance(values, list) else [values]:
        code = _theme_code(value)
        if code:
            codes.append(_THEME_LABELS.get(code, code))
    # dedup mantenendo l'ordine
    return "; ".join(dict.fromkeys(codes))


def _spatial(value):
    if isinstance(value, dict):
        geometry_type = value.get("type")
        if geometry_type:
            return _GEOMETRY_LABELS.get(geometry_type, geometry_type)
        return ""
    if isinstance(value, str):
        first = value.strip().split(None, 1)[0] if value.strip() else ""
        return _GEOMETRY_LABELS.get(first.upper(), value.strip()[:80])
    return ""


def _display(key, parsed):
    if key in ("publisher", "creator"):
        is_publisher = key == "publisher"
        return _agents(
            parsed,
            "publisher_name" if is_publisher else "creator_name",
            "publisher_identifier" if is_publisher else "creator_identifier",
        )
    if key == "themes_aggregate":
        items = parsed if isinstance(parsed, list) else [parsed]
        return _themes([item.get("theme") if isinstance(item, dict) else item for item in items])
    if key == "theme":
        return _themes(parsed)
    if key == "spatial":
        return _spatial(parsed)
    if key == "frequency-of-update-url":
        code = _theme_code(parsed)
        return odf_frequency_label(code) if code else ""
    return ""


def odf_extra_display(key, value):
    """Valore leggibile di un extra e JSON originale da mostrare a parte."""
    lkey = str(key).lower()
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    raw = "" if raw is None else raw
    parsed = _parse(value)
    if (
        parsed is None
        and lkey in ("theme", "spatial", "frequency-of-update-url")
        and isinstance(value, str)
    ):
        parsed = value
    display = _display(lkey, parsed) if parsed is not None else ""
    if not display:
        return {"display": raw, "raw": ""}
    return {"display": display, "raw": raw if raw.strip() != display else ""}


HELPERS = {
    "odf_extra_display": odf_extra_display,
}
