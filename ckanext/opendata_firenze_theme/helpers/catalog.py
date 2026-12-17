"""Helper del catalogo: tema DCAT-AP_IT di un package e faccette."""

import json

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
    code = theme_code(raw)
    if code and code in THEME_CODES:
        return code
    return _theme_from_aggregate(_common.pkg_field(pkg, "themes_aggregate"))


def theme_code(raw):
    """Codice breve da un URI, un codice o una lista JSON di URI/codici."""
    if not raw:
        return ""
    value = raw
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except ValueError:
            decoded = value
        value = decoded
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    if isinstance(value, dict):
        return ""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value.rstrip("/").rsplit("/", 1)[-1] if value else ""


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


def theme_label(value):
    """Etichetta di un codice/URI tema; fallback al codice breve."""
    code = theme_code(value)
    if not code:
        return ""
    meta = odf_theme_meta(code)
    return meta["label"] if meta else code


def theme_labels(values):
    """Etichette distinte (ordine preservato) da temi o `themes_aggregate`."""
    items = values if isinstance(values, list) else [values]
    labels = []
    for item in items:
        if isinstance(item, dict):
            item = item.get("theme")
        if isinstance(item, list):
            label = theme_labels(item)
        else:
            label = theme_label(item)
        if label:
            labels.append(label)
    return "; ".join(dict.fromkeys(labels))


# Etichette dei criteri di ordinamento (msgid traducibili al momento della
# chiamata, non a import-time: il module si importa anche senza request).
SORT_OPTIONS = (
    ("Rilevanza", "score desc, metadata_modified desc"),
    ("Più scaricati", "views_total desc"),
    ("Più visualizzati", "views_recent desc"),
    ("Ordine alfabetico", "title_string asc"),
    ("Data di aggiornamento", "metadata_modified desc"),
)


def _filter_display(name, value, fallback=None):
    """Valore leggibile di un filtro, con la stessa regola in ogni percorso."""
    raw = fallback if fallback is not None else value
    if name == query.FEATURES:
        return query.feature_labels().get(value, raw)
    if name == "frequency":
        return odf_frequency_label(value) or raw
    if name in (query.THEME_ALT, query.THEME):
        meta = odf_theme_meta(value)
        if meta:
            return meta["label"]
        return dict(THEMES).get(value, raw)
    return raw


def _filter_chip(name, value, label_default=None, display=None):
    """Chip di filtro attivo: un'unica forma per faccette e stato vuoto."""
    return {
        "name": name,
        "label": query.facet_label(name, label_default if label_default is not None else name),
        "value": value,
        "display": _filter_display(name, value, display),
    }


def odf_active_filters():
    """Filtri attivi letti dai parametri in URL (chip del "nessun risultato").

    Non usa `search_facets`: quando una ricerca non ha risultati le faccette sono
    vuote, quindi i filtri attivi (e rimovibili) vanno presi dai parametri.
    Ritorna una lista di `{'name', 'label', 'value', 'display', 'remove_href'}`.
    """
    from flask import request

    skip = {"q", "sort", "page"}
    chips = []
    for name, value in request.args.items(multi=True):
        if name in skip:
            continue
        chip = _filter_chip(name, value)
        chip["remove_href"] = ckan_h.remove_url_param(name, value)
        chips.append(chip)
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
        for item in items:
            item["display_name"] = _filter_display(name, item["name"], item.get("display_name"))
        selected = [item for item in items if item.get("active")]
        active = active or bool(selected)
        # I chip dei filtri attivi comprendono anche le faccette nascoste dalla
        # barra (es. "Serie"): il filtro resta visibile e rimovibile.
        applied.extend(
            _filter_chip(name, item["name"], label, item["display_name"]) for item in selected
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


def odf_catalog_facets(search_facets, q=None, sort_by_selected=None):
    """Modello pronto per il pannello faccette del catalogo.

    Completa `odf_facet_groups` con gli href già risolti (toggle voce, azzera
    faccetta, rimozione chip, sort, cancella tutto), così il template non
    costruisce URL né conosce i parametri della richiesta.
    """
    facet_data = odf_facet_groups(search_facets or {})
    groups = []
    for group in facet_data["groups"]:
        entries = []
        for item in group["entries"]:
            entry = dict(item)
            entry["href"] = (
                ckan_h.remove_url_param(group["name"], item["name"])
                if item.get("active")
                else ckan_h.add_url_param(new_params={group["name"]: item["name"]})
            )
            entries.append(entry)
        groups.append(
            {
                **group,
                "entries": entries,
                "clear_href": ckan_h.remove_url_param(group["name"]),
            }
        )
    applied = []
    for item in facet_data["applied"]:
        chip = dict(item)
        chip["remove_href"] = ckan_h.remove_url_param(item["name"], item["value"])
        applied.append(chip)
    sortings = []
    current_sort = toolkit._(SORT_OPTIONS[0][0])
    for label, value in SORT_OPTIONS:
        translated = toolkit._(label)
        if sort_by_selected == value:
            current_sort = translated
        sortings.append(
            {
                "label": translated,
                "value": value,
                "active": sort_by_selected == value,
                "href": ckan_h.add_url_param(new_params={"sort": value}),
            }
        )
    clear_href = ckan_h.url_for("dataset.search", q=q) if q else ckan_h.url_for("dataset.search")
    return {
        "groups": groups,
        "applied": applied,
        "active": facet_data["active"],
        "clear_href": clear_href,
        "sortings": sortings,
        "current_sort": current_sort,
    }


def odf_card_model(
    pkg,
    compact=False,
    show_hvd=False,
    show_realtime=False,
    show_serie=False,
    date_field="metadata_modified",
    date_prefix=None,
    series_counts=None,
    facts=None,
    active_formats=None,
    show_format_overflow=False,
):
    """Modello pronto di una card dataset (un solo posto per le regole dei chip).

    Il template `dataset-card.html` riceve questo dict e rende soltanto:
    formati visibili/nascosti (`+N`), tono geo, badge serie, data e link sono
    già risolti qui. `facts` può arrivare dal chiamante per evitare ricalcoli.
    """
    from . import dataset as dataset_helpers
    from .map import odf_format_is_geo

    pkg = pkg or {}
    if facts is None:
        facts = dataset_helpers.odf_dataset_facts(pkg)
    card_formats = dataset_helpers.odf_card_formats(facts.get("formats") or [], active_formats)
    visible = [
        {"label": fmt, "tone": "geo" if odf_format_is_geo(fmt) else "neutral"}
        for fmt in card_formats["visible"]
    ]
    hidden = card_formats["hidden"] if show_format_overflow else []
    series = facts.get("series") or ""
    serie_n = (series_counts or {}).get(series, 0) if series else 0
    date_value = pkg.get(date_field) or pkg.get("metadata_modified")
    return {
        "name": pkg.get("name"),
        "title": pkg.get("title") or pkg.get("name") or "",
        "href": ckan_h.url_for("dataset.read", id=pkg.get("name")),
        "title_id": "dcard-title-" + str(pkg.get("id") or pkg.get("name") or "dataset"),
        "variant": "compact" if compact else "default",
        "compact": bool(compact),
        "theme": facts.get("theme"),
        "is_hvd": bool(facts.get("is_hvd")),
        "is_lod": bool(facts.get("is_lod")),
        "is_rt": bool(show_realtime and facts.get("is_realtime")),
        "serie_badge": bool(show_serie and series),
        "serie_n": serie_n,
        "notes": pkg.get("notes"),
        "show_desc": (not compact) and bool(pkg.get("notes")),
        "formats": visible,
        "overflow": hidden,
        "overflow_n": len(hidden),
        "overflow_text": ", ".join(hidden),
        "has_meta": bool(facts.get("is_hvd") or facts.get("is_lod") or visible),
        "show_hvd_chip": bool(show_hvd and facts.get("is_hvd")),
        "show_date": (not compact) and bool(date_value),
        "date_value": date_value,
        "date_prefix": (
            date_prefix if date_prefix is not None else toolkit._("Ultimo aggiornamento:")
        ),
    }


def odf_card_models(pkgs, facts_map=None, **options):
    """Modelli card per una lista di dataset (catalogo, home, annuario, ricerca)."""
    from . import dataset as dataset_helpers

    items = list(pkgs or [])
    if facts_map is None:
        facts_map = dataset_helpers.odf_dataset_views(items)
    cards = []
    for pkg in items:
        facts = facts_map.get(pkg.get("id")) if isinstance(facts_map, dict) else None
        cards.append(odf_card_model(pkg, facts=facts, **options))
    return cards


def odf_consultati_card_model(pkg, facts=None, views_period=None):
    """Modello pronto della card "I più consultati".

    Tutto ciò che il template mostra (tema, tempo di aggiornamento, frequenza,
    visualizzazioni, chip Geodati) è calcolato qui. `views_period` è il
    conteggio del periodo scelto (dal DB di tracking): se assente si legge da
    `pkg["views_period"]`, altrimenti si ricade su `tracking_summary`.
    """
    from . import dataset as dataset_helpers

    pkg = pkg or {}
    if facts is None:
        facts = dataset_helpers.odf_dataset_facts(pkg)
    period_views = pkg.get("views_period") if views_period is None else views_period
    tracking = pkg.get("tracking_summary") or {}
    views = (
        period_views
        if period_views is not None
        else (tracking.get("total") or tracking.get("recent"))
    )
    freq_code = _common.pkg_field(pkg, "frequency") or pkg.get("frequency")
    freq = odf_frequency_label(freq_code)
    is_rt = bool(facts.get("is_realtime"))
    modified = pkg.get("metadata_modified")
    if is_rt:
        updated = toolkit._("Aggiornato pochi minuti fa")
    elif modified:
        updated = toolkit._("Aggiornato il {date}").format(
            date=ckan_h.render_datetime(modified, date_format="%d/%m/%Y")
        )
    else:
        updated = ""
    views_text = ""
    if views:
        views_text = f"{_common.odf_number(views)} {toolkit._('visualizzazioni')}"
    meta = []
    for text in (updated, freq, views_text):
        if not text:
            continue
        if meta:
            meta.append({"separator": True, "text": ""})
        meta.append({"separator": False, "text": text})
    is_geo = bool(facts.get("is_geo"))
    return {
        "name": pkg.get("name"),
        "title": pkg.get("title") or pkg.get("name") or "",
        "href": ckan_h.url_for("dataset.read", id=pkg.get("name")),
        "title_id": "consultati-title-" + str(pkg.get("id") or pkg.get("name") or "dataset"),
        "theme": facts.get("theme"),
        "is_rt": is_rt,
        "updated": updated,
        "freq": freq,
        "views": views,
        "views_text": views_text,
        "is_geo": is_geo,
        "meta": meta,
        "has_meta": bool(meta or is_geo),
    }


def odf_consultati_card_models(pkgs, facts_map=None, views_period=None):
    """Modelli delle card "I più consultati" per una lista di dataset."""
    from . import dataset as dataset_helpers

    items = list(pkgs or [])
    if facts_map is None:
        facts_map = dataset_helpers.odf_dataset_views(items)
    cards = []
    for pkg in items:
        facts = facts_map.get(pkg.get("id")) if isinstance(facts_map, dict) else None
        cards.append(odf_consultati_card_model(pkg, facts=facts, views_period=views_period))
    return cards


def odf_catalog_view(items, search_facets, q=None, sort_by_selected=None):
    """Modello completo della pagina catalogo: faccette, card e filtri attivi.

    Unico punto che legge `request.args` per il catalogo (`res_format` attivo
    e filtri rimovibili); i template ricevono valori già pronti.
    """
    from flask import has_request_context, request

    from . import dataset as dataset_helpers

    active_formats = request.args.getlist(query.RES_FORMAT) if has_request_context() else []
    series_counts = {}
    for item in (search_facets or {}).get(query.SERIES, {}).get("items", []) or []:
        series_counts[item.get("name")] = item.get("count", 0)
    facts_map = dataset_helpers.odf_dataset_views(items or [])
    cards = odf_card_models(
        items or [],
        facts_map=facts_map,
        show_realtime=True,
        show_serie=True,
        series_counts=series_counts,
        active_formats=active_formats,
        show_format_overflow=True,
    )
    active_filters = odf_active_filters() if has_request_context() else []
    return {
        "facets": odf_catalog_facets(search_facets, q=q, sort_by_selected=sort_by_selected),
        "cards": cards,
        "active_filters": active_filters,
        "series_counts": series_counts,
        "active_formats": active_formats,
    }


# Nomi esposti ai template (`h.<nome>`); il registro in __init__ è
# derivato da questi mapping.
HELPERS = {
    "odf_package_theme": odf_package_theme,
    "odf_theme_meta": odf_theme_meta,
    "odf_active_filters": odf_active_filters,
    "odf_facet_groups": odf_facet_groups,
    "odf_catalog_facets": odf_catalog_facets,
    "odf_catalog_view": odf_catalog_view,
    "odf_card_model": odf_card_model,
    "odf_card_models": odf_card_models,
    "odf_consultati_card_model": odf_consultati_card_model,
    "odf_consultati_card_models": odf_consultati_card_models,
}
