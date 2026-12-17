"""Contesto della scheda dataset: un solo punto che compone i dati della pagina.

La scheda (`templates/package/read.html`) riceve un valore con i sotto-contesti
`header`, `resources`, `aside`, `series` e `details`: template e snippet leggono
solo valori già risolti, senza destrutturare il dict del package né costruire
etichette/URL. Le regole di dominio restano negli helper d'area (`dataset`,
`resource`, `catalog`, `extras`, `series`); qui si compongono una volta sola.
"""

import ckan.lib.helpers as ckan_h
import ckan.plugins.toolkit as toolkit

from . import _common, catalog, dataset, extras, resource, series
from . import format as format_helpers
from . import map as map_helpers

_GEOMETRY_LABELS = (
    ("punto", "Punto"),
    ("area", "Area"),
    ("linea", "Linea"),
)


def _theme_label(theme):
    meta = catalog.odf_theme_meta(theme)
    return meta["label"] if meta else (theme or "")


def _safe_url_for(endpoint, **kwargs):
    try:
        return toolkit.url_for(endpoint, **kwargs)
    except Exception:
        return ""


def _can_edit(pkg):
    try:
        return bool(toolkit.check_access("package_update", {"id": pkg.get("id")}))
    except Exception:
        return False


def _summary_rows(pkg, theme, is_realtime):
    license_text = pkg.get("license_title") or (
        pkg.get("license_id").upper() if pkg.get("license_id") else ""
    )
    tracking = pkg.get("tracking_summary") or {}
    views = tracking.get("total") if tracking else None
    capitolo = _common.pkg_field(pkg, "capitolo")
    theme_href = _safe_url_for("dataset.search", dcat_theme=theme) if theme else ""
    rows = [
        (toolkit._("Licenza"), license_text),
        (
            toolkit._("Frequenza"),
            format_helpers.odf_frequency_label(pkg.get("frequency")),
        ),
        (
            toolkit._("Pubblicato il"),
            format_helpers.odf_date(pkg.get("metadata_created")),
        ),
    ]
    if is_realtime:
        rows.append(
            (
                toolkit._("Aggiornato"),
                format_helpers.odf_time_ago(pkg.get("metadata_modified")),
            )
        )
    else:
        rows.append(
            (
                toolkit._("Ultima modifica"),
                format_helpers.odf_date(pkg.get("metadata_modified")),
            )
        )
    rows.extend(
        [
            (
                toolkit._("Tema DCAT-AP_IT"),
                {"label": _theme_label(theme), "href": theme_href} if theme else None,
            ),
            (
                toolkit._("Annuario Statistico"),
                {
                    "label": capitolo,
                    "href": _safe_url_for("odf_pages.annuario", capitolo=capitolo),
                }
                if capitolo
                else None,
            ),
            (toolkit._("Visualizzazioni"), _common.odf_number(views)),
        ]
    )
    return rows


def dataset_aside_model(pkg, facts=None, related=None, contact=None, is_realtime=None, theme=None):
    """Modello pronto della colonna laterale della scheda."""
    pkg = pkg or {}
    facts = facts or dataset.odf_dataset_facts(pkg)
    if is_realtime is None:
        is_realtime = bool(facts.get("is_realtime"))
    theme = theme if theme is not None else facts.get("theme")
    related_raw = list(related or [])
    contact = contact or {}
    related_items = [
        {
            "href": _safe_url_for("dataset.read", id=item.get("name")),
            "label": item.get("title") or item.get("name") or "",
        }
        for item in related_raw
    ]
    theme_href = _safe_url_for("dataset.search", dcat_theme=theme) if theme else ""
    return {
        "summary_rows": _summary_rows(pkg, theme, bool(is_realtime)),
        "license_url": pkg.get("license_url") or "",
        "license_link_label": pkg.get("license_title") or pkg.get("license_id") or "",
        "related": related_raw,
        "related_items": related_items,
        "related_theme_href": theme_href if related_items else "",
        "has_related": bool(related_items),
        "contact": contact,
        "has_contact": bool(
            contact.get("holder") or contact.get("structure") or contact.get("email")
        ),
    }


def _details_model(pkg, facts, contact, theme, serie=""):
    extras_map = _common._pkg_extras(pkg or {})
    extra_rows = []
    for key, value in extras_map.items():
        extra = extras.odf_extra_display(key, value)
        extra_rows.append((key, extra["display"], extra["raw"]))

    notes = ckan_h.get_translated(pkg, "notes") if pkg else ""
    tags = ", ".join(
        tag.get("display_name") or tag.get("name") or ""
        for tag in (pkg.get("tags") or [])
        if isinstance(tag, dict)
    )
    geometry = facts.get("geometry")
    is_geo = bool(facts.get("is_geo"))
    shape_labels = {key: toolkit._(label) for key, label in _GEOMETRY_LABELS}
    has_hvd = any(badge.get("kind") == "hvd" for badge in facts.get("badges") or [])

    meta_rows = [
        (toolkit._("Identificatore"), pkg.get("identifier") or pkg.get("name") or ""),
        (toolkit._("Titolo"), pkg.get("title") or ""),
        (toolkit._("Descrizione"), notes),
        (toolkit._("Tema DCAT-AP_IT"), _theme_label(theme) if theme else ""),
        (toolkit._("Titolare del dato"), contact.get("holder") or ""),
        (toolkit._("Editore"), contact.get("publisher") or ""),
        (toolkit._("Punto di contatto"), contact.get("email") or ""),
        (toolkit._("Licenza"), pkg.get("license_title") or ""),
        (
            toolkit._("Frequenza di aggiornamento"),
            format_helpers.odf_frequency_label(pkg.get("frequency")),
        ),
        (
            toolkit._("Data di pubblicazione"),
            format_helpers.odf_date(pkg.get("metadata_created")),
        ),
        (
            toolkit._("Data di ultima modifica"),
            format_helpers.odf_date(pkg.get("metadata_modified")),
        ),
        (toolkit._("Lingua"), toolkit._("Italiano (ITA)")),
        (toolkit._("Parole chiave"), tags),
        (
            toolkit._("Tipo di geometria"),
            shape_labels.get(geometry, toolkit._("Non dichiarato")) if is_geo else "",
        ),
        (
            toolkit._("Estensione spaziale"),
            toolkit._("Comune di Firenze · WGS84 / EPSG:4326") if is_geo else "",
        ),
        (
            toolkit._("High Value Dataset"),
            toolkit._("Sì") if has_hvd else toolkit._("No"),
        ),
        (
            toolkit._("Serie di appartenenza"),
            {
                "label": serie,
                "href": _safe_url_for("dataset.search", odf_series=serie) if serie else "",
            }
            if serie
            else None,
        ),
    ]
    return {
        "notes": notes,
        "tags": tags,
        "extra_rows": extra_rows,
        "meta_rows": meta_rows,
        "datastore_resource_id": dataset.odf_datastore_resource_id(pkg),
    }


def odf_dataset_page(pkg, tab="essenziale"):
    """Dati della scheda dataset per la vista `tab` ("essenziale"/"avanzata")."""
    pkg = pkg or {}
    facts = dataset.odf_dataset_facts(pkg)
    badges = dataset.odf_dataset_badges(pkg, facts=facts)
    info = series.odf_series_info(pkg)
    # Il pannello serie/revisioni esiste solo nella vista essenziale: sulla
    # tab avanzata non si pagano le ricerche delle revisioni.
    context = series.odf_series_context(pkg, info=info) if tab != "avanzata" else None
    # Le viste servono sia alle righe risorsa sia al pulsante mappa. Sulla tab
    # essenziale le righe ci sono: una sola acquisizione per tutte le risorse
    # (ADR 0012). Sulla tab avanzata le righe non esistono e il pulsante mappa
    # ha bisogno delle viste dei soli geodati: si usa il percorso senza snapshot.
    if tab == "avanzata":
        views_by_resource = {}
        map_resource = map_helpers.odf_dataset_map_resource(pkg)
        resource_rows = []
    else:
        views_by_resource = resource.odf_resource_views_by_id(pkg)
        map_resource = map_helpers.odf_dataset_map_resource(pkg, views_by_resource)
        resource_rows = [
            resource.odf_resource_row(pkg, res, views_by_resource.get(res.get("id")))
            for res in (pkg.get("resources") or [])
        ]

    contact = dataset.odf_dataset_contact(pkg)
    related = dataset.odf_dataset_related(pkg, theme=facts["theme"])
    aside = dataset_aside_model(
        pkg,
        facts=facts,
        related=related,
        contact=contact,
        is_realtime=facts["is_realtime"],
        theme=facts["theme"],
    )
    aside["quality"] = dataset.odf_dataset_openness(pkg)
    details = _details_model(
        pkg, {**facts, "badges": badges}, contact, facts["theme"], serie=info["serie"]
    )
    map_href = (
        _safe_url_for("resource.read", id=pkg.get("name"), resource_id=map_resource.get("id"))
        if map_resource
        else ""
    )
    return {
        "header": {
            "id": pkg.get("id") or "",
            "name": pkg.get("name") or "",
            "display_name": ckan_h.dataset_display_name(pkg),
            "theme": facts["theme"],
            "badges": badges,
            "is_realtime": facts["is_realtime"],
            "is_geo": facts["is_geo"],
            "serie": info["serie"],
            "serie_total": info["count"],
            "serie_badge": series.odf_series_badge(info["count"]),
            "geometry": facts["geometry"],
            "uso": dataset.odf_pkg_extra(pkg, "uso"),
            "can_edit": _can_edit(pkg),
            "has_groups": bool(pkg.get("groups")),
        },
        "resources": {
            "downloads": dataset.odf_dataset_downloads(pkg),
            "map_resource": map_resource,
            "map_href": map_href,
            "views_by_resource": views_by_resource,
            "rows": resource_rows,
        },
        "aside": aside,
        "series": context,
        "details": details,
        "tab": tab,
        "advanced": tab == "avanzata",
    }


# Nomi esposti ai template (`h.<nome>`); il registro in `__init__` è
# derivato da questi mapping.
HELPERS = {
    "odf_dataset_page": odf_dataset_page,
}
