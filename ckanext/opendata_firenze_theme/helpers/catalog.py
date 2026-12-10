"""Helper del catalogo: tema DCAT-AP_IT di un package e faccette."""

import json
from urllib.parse import urlencode

import ckan.lib.helpers as ckan_h
import ckan.plugins.toolkit as toolkit

from . import _common, query
from .constants import THEME_CODES, THEME_REGISTRY, THEMES
from .format import odf_frequency_label
from .query import FACET_ORDER


def odf_package_theme(pkg):
    """Codice del tema DCAT-AP_IT di un package, o None.

    dcatapit espone il tema in forme diverse a seconda del contesto:
    - campo `theme` (URI o lista JSON) — non valorizzato via `for_view`;
    - extra `theme` (URI o lista JSON) — aggiunto da dcatapit per l'API;
    - extra `Theme` (maiuscolo) — la forma che arriva alle pagine;
    - extra `themes_aggregate` = [{"theme": "TRAN", ...}] — forma grezza.
    La lettura passa da `_common.pkg_field` (unico adattatore delle forme del
    package); si tiene solo un codice fra i 13 temi (dcatapit usa `OP_DATPRO`
    = "Other" come default, che non mostriamo).
    """
    raw = _common.pkg_field(pkg, "theme")
    code = _theme_code(raw)
    if code:
        return code
    return _theme_from_aggregate(_common.pkg_field(pkg, "themes_aggregate"))


def _theme_code(raw):
    """Codice del tema da un URI, una lista JSON o una lista di URI."""
    if not raw:
        return None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = [raw]
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else None
    if not isinstance(raw, str) or not raw:
        return None
    code = raw.rstrip("/").rsplit("/", 1)[-1]
    return code if code in THEME_CODES else None


def odf_theme_meta(tema):
    """Metadati di un tema DCAT-AP_IT, o None se non è uno dei 13.

    Accetta il codice ("ENVI"), la label ("Ambiente") o l'URI
    ("http://.../data-theme/ENVI"). Ritorna `{code, label, icon}`: la chiave
    dell'icona è nello stesso registro (`constants.THEME_REGISTRY`), così
    aggiungere un tema non richiede tre modifiche.
    """
    if not tema:
        return None
    value = str(tema).strip()
    tail = value.rstrip("/").rsplit("/", 1)[-1] if "/" in value else value
    for code, label, icon in THEME_REGISTRY:
        if value in (code, label) or tail == code:
            return {"code": code, "label": label, "icon": icon}
    return None


def _theme_from_aggregate(raw):
    """Codice del tema da `themes_aggregate` ([{"theme": "TRAN", ...}])."""
    if not raw:
        return None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        code = raw[0].get("theme")
        return code if code in THEME_CODES else None
    return None


def odf_facet_all_url(facet, values):
    """URL che seleziona TUTTI i valori di una faccetta.

    Serve al link "Tutti" dei gruppi faccette: mantiene gli altri parametri
    correnti e sostituisce i valori della faccetta con quelli passati (parametri
    ripetuti, come fa CKAN). `h.add_url_param` non gestisce le liste.
    """
    from flask import request

    args = [
        (key, value) for key, value in request.args.items(multi=True) if key not in (facet, "page")
    ]
    args.extend((facet, value) for value in values)
    query = urlencode(args)
    url = toolkit.url_for("dataset.search")
    return f"{url}?{query}" if query else url


def odf_active_filters():
    """Filtri attivi letti dai parametri in URL (chip del "nessun risultato").

    Non usa `search_facets`: quando una ricerca non ha risultati le faccette sono
    vuote, quindi i filtri attivi (e rimovibili) vanno presi dai parametri.
    Ritorna una lista di `{'name', 'label', 'value', 'display'}`.
    """
    from flask import request

    themes = dict(THEMES)
    feature_labels = query.feature_labels()
    skip = {"q", "sort", "page"}
    chips = []
    for name, value in request.args.items(multi=True):
        if name in skip:
            continue
        if name == query.FEATURES:
            display = feature_labels.get(value, value)
        else:
            display = themes.get(value, value) if name in (query.THEME_ALT, query.THEME) else value
        chips.append(
            {
                "name": name,
                "label": query.facet_label(name, name),
                "value": value,
                "display": display,
            }
        )
    return chips


def odf_facet_groups(facets):
    """Gruppi faccetta del catalogo pronti per il template.

    Deduplica i gruppi con la stessa etichetta (`theme`/`dcat_theme`), li ordina
    secondo `FACET_ORDER` (poi gli eventuali altri) e calcola le voci attive.
    Ritorna `{'groups': [...], 'applied': [...], 'active': bool}`.
    """
    if not facets:
        return {"groups": [], "applied": [], "active": False}
    seen = set()
    names = []
    for name in facets:
        label = query.facet_label(name, facets[name]["title"])
        if label not in seen:
            seen.add(label)
            names.append(name)
    ordered = [name for name in FACET_ORDER if name in names]
    ordered += [name for name in names if name not in ordered]
    groups = []
    applied = []
    active = False
    for name in ordered:
        # Il formato è un elenco chiuso e corto: mostra tutti i valori restituiti
        # da Solr, non solo i primi `search.facets.default` (10). Altrimenti
        # formati con pochi dataset (es. RDF) restano fuori dal menu.
        limit = None
        if name in (query.RES_FORMAT, query.PUBLISHER):
            limit = len(facets.get(name, {}).get("items") or [])
        items = ckan_h.get_facet_items_dict(name, facets, limit=limit)
        if not items:
            continue
        label = query.facet_label(name, facets[name]["title"])
        if name == query.FEATURES:
            feature_labels = query.feature_labels()
            for item in items:
                item["display_name"] = feature_labels.get(item["name"], item["display_name"])
        elif name == "frequency":
            for item in items:
                item["display_name"] = odf_frequency_label(item["name"])
        selected = [item for item in items if item.get("active")]
        active = active or bool(selected)
        # I chip dei filtri attivi comprendono anche le faccette nascoste dalla
        # barra (es. "Serie"): il filtro resta visibile e rimovibile.
        applied.extend(
            {
                "facet": name,
                "label": label,
                "value": item["name"],
                "display_name": item["display_name"],
            }
            for item in selected
        )
        if query.hidden_facet(name):
            continue
        groups.append(
            {
                "name": name,
                "label": label,
                "entries": items,
                "selected": len(selected),
            }
        )
    return {"groups": groups, "applied": applied, "active": active}


# Nomi esposti ai template (`h.<nome>`); il registro in __init__ è
# derivato da questi mapping.
HELPERS = {
    "odf_package_theme": odf_package_theme,
    "odf_theme_meta": odf_theme_meta,
    "odf_facet_all_url": odf_facet_all_url,
    "odf_active_filters": odf_active_filters,
    "odf_facet_groups": odf_facet_groups,
}
