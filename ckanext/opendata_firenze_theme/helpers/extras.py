"""Presentazione leggibile degli extras JSON nella scheda dataset.

Il pannello "Extras e interoperabilità" mostra i valori harvested così come
sono: per i campi strutturati (`publisher`, `creator`, `themes_aggregate`,
`theme`, `spatial`) produciamo una stringa leggibile, tenendo il JSON
originale a parte per il dettaglio "Valore originale".
"""

import json

from . import agents, catalog
from .constants import GEOMETRY_TYPE_LABELS
from .format import odf_frequency_label


def _spatial(value):
    if isinstance(value, dict):
        geometry_type = value.get("type")
        if geometry_type:
            return GEOMETRY_TYPE_LABELS.get(str(geometry_type).lower(), geometry_type)
        return ""
    if isinstance(value, str):
        first = value.strip().split(None, 1)[0] if value.strip() else ""
        return GEOMETRY_TYPE_LABELS.get(first.lower(), value.strip()[:80])
    return ""


def _display(key, parsed):
    if key in agents.AGENT_ROLES:
        return agents.agent_display(parsed, key)
    if key == "themes_aggregate":
        return catalog.theme_labels(parsed)
    if key == "theme":
        return catalog.theme_labels(parsed)
    if key == "spatial":
        return _spatial(parsed)
    if key == "frequency-of-update-url":
        code = catalog.theme_code(parsed)
        return odf_frequency_label(code) if code else ""
    return ""


def odf_extra_display(key, value):
    """Valore leggibile di un extra e JSON originale da mostrare a parte."""
    lkey = str(key).lower()
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    raw = "" if raw is None else raw
    parsed = agents.parse_json(value)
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
