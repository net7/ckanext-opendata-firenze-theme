"""Helper della risorsa: link, nome file, separatore, viste.

Un solo punto per la regola di download (upload CKAN oppure URL esterna valida)
e per le proprietà della singola risorsa; la scheda dataset usa questi helper
anche per il menu "Scarica" e il pannello serie.
"""

import re
from urllib.parse import unquote, urlsplit

import ckan.lib.helpers as ckan_h
import ckan.plugins.toolkit as toolkit

from . import separator
from .backfill import Entry
from .constants import VIEW_TITLES
from .format import odf_date, odf_filesize

# Suffisso tecnico harvested nei nomi delle risorse: "(Formato dei dati: X)".
_FORMAT_SUFFIX_RE = re.compile(
    r"\s*\(\s*formato\s+dei\s+dati\s*:\s*([^)]+?)\s*\)\s*$",
    re.IGNORECASE,
)


def odf_resource_format_from_name(name):
    """Formato dichiarato nel suffisso tecnico del nome, o ''."""
    match = _FORMAT_SUFFIX_RE.search(name or "")
    return match.group(1).strip() if match else ""


def odf_resource_display_name(res):
    """Nome leggibile della risorsa, senza il suffisso tecnico del formato."""
    name = (res or {}).get("name") or ""
    cleaned = _FORMAT_SUFFIX_RE.sub("", name).strip()
    return cleaned or (res or {}).get("id") or ""


def odf_normalize_resource(res):
    """Ripulisce in place nome e formato; True se qualcosa è cambiato.

    Il formato esplicito della risorsa vince: dal suffisso si ricava solo se
    `format` è vuoto.
    """
    if not isinstance(res, dict):
        return False
    name = res.get("name") or ""
    if not isinstance(name, str):
        return False
    suffix_format = odf_resource_format_from_name(name)
    cleaned = _FORMAT_SUFFIX_RE.sub("", name).strip()
    changed = False
    if cleaned != name:
        res["name"] = cleaned
        changed = True
    if suffix_format and not str(res.get("format") or "").strip():
        res["format"] = suffix_format
        changed = True
    return changed


def normalize_package_resources(data_dict):
    """Ripulisce le risorse di un package dict (create/update/harvest)."""
    if not isinstance(data_dict, dict):
        return
    for res in data_dict.get("resources") or []:
        odf_normalize_resource(res)


def odf_resource_download_url(pkg, res):
    """URL di download della risorsa.

    Per gli upload si usa la route CKAN (`resource.download`); per le risorse
    esterne solo un URL valido, altrimenti '' (niente link rotti).
    """
    if (res or {}).get("url_type") == "upload":
        try:
            return toolkit.url_for(
                "resource.download", id=pkg.get("name"), resource_id=res.get("id")
            )
        except Exception:
            return res.get("url") or ""
    url = (res or {}).get("url") or ""
    return url if url and ckan_h.is_url(url) else ""


def odf_resource_view_title(view):
    """Titolo del pannello di una vista risorsa (per tipo, o titolo della vista)."""
    view_type = (view.get("view_type") or "").lower()
    if view_type in VIEW_TITLES:
        return toolkit._(VIEW_TITLES[view_type])
    return view.get("title") or toolkit._("Anteprima")


def _resource_views(res):
    res_id = (res or {}).get("id")
    if not res_id:
        return []
    try:
        views = toolkit.get_action("resource_view_list")({"ignore_auth": True}, {"id": res_id})
    except Exception:
        return []
    return views or []


def odf_resource_has_map_view(res, views=None):
    """True se la risorsa ha almeno una vista mappa (geo/geojson/wmts/shp).

    L'implementazione resta qui, accanto a `_resource_views`: `map.py` la
    importa per esporre l'interface completa senza che questo module dipenda
    da `map` a livello di import (ADR 0013).
    """
    from .map import is_map_view

    if views is None:
        views = _resource_views(res)
    return any(is_map_view(view.get("view_type")) for view in views)


def odf_resource_views_by_id(pkg):
    """Viste di ogni risorsa, acquisite una sola volta per la scheda dataset.

    La scheda usa le stesse viste per la riga risorsa e per il pulsante "Vedi
    su mappa": risolverle qui evita una `resource_view_list` per consumer.
    """
    return {
        res["id"]: _resource_views(res) for res in (pkg.get("resources") or []) if res.get("id")
    }


def _is_datatable_view(view):
    return (view.get("view_type") or "").lower() in ("datatables_view", "datastore")


def _datastore_available(res):
    """DataStore disponibile per una datatables_view.

    Il flag `datastore_active=True` è il contratto di CKAN e vale come prova:
    non aggiungiamo una query per ogni tabella caricata. Se invece il flag è
    `False` ma esiste una vista tabellare, il flag può essere stantio (es.
    tabella caricata fuori da xloader): in quel caso verifichiamo con
    `datastore_info`.
    """
    res_id = (res or {}).get("id")
    if not res_id:
        return False
    if (res or {}).get("datastore_active"):
        return True
    try:
        toolkit.get_action("datastore_info")(
            {"ignore_auth": True},
            {"id": res_id, "include_meta": False, "include_fields_schema": False},
        )
        return True
    except Exception:
        return False


def odf_resource_views(res, views):
    """Viste utilizzabili nella pagina/modale: scarta le tabelle senza DataStore."""
    usable = []
    datastore_ok = None
    for view in views or []:
        if _is_datatable_view(view):
            if datastore_ok is None:
                datastore_ok = _datastore_available(res)
            if not datastore_ok:
                continue
        usable.append(view)
    return usable


def _resource_preview(pkg, res, views=None, usable=None):
    """Implementazione di `odf_resource_preview` con viste già risolte opzionali."""
    # Import locale: `map` importa `odf_resource_has_map_view` da questo module,
    # quindi un import a livello di module creerebbe un ciclo.
    from .map import preview_format_kind, preview_kind, preview_reason, preview_wide

    if views is None:
        views = _resource_views(res)
    if usable is None:
        usable = odf_resource_views(res, views)

    if not usable:
        if views:
            return {
                "url": "",
                "view_type": "",
                "kind": "table",
                "reason": "datastore",
                "wide": False,
            }
        return {
            "url": "",
            "view_type": "",
            "kind": preview_format_kind(res),
            "reason": preview_reason(res),
            "wide": False,
        }

    view = usable[0]
    view_type = (view.get("view_type") or "").lower()
    try:
        url = toolkit.url_for(
            (pkg.get("type") or "dataset") + "_resource.view",
            id=pkg.get("name"),
            resource_id=res.get("id"),
            view_id=view.get("id"),
        )
    except Exception:
        url = ""
    kind = preview_kind(view_type)
    return {
        "url": url,
        "view_type": view_type,
        "kind": kind,
        "reason": "generic",
        "wide": bool(url) and preview_wide(kind),
    }


def odf_resource_preview(pkg, res, views=None):
    """Anteprima della risorsa: URL, tipo di vista e motivo dello stato vuoto.

    La modale "Vedi anteprima" della scheda dataset incorpora la prima vista
    CKAN utilizzabile (datatables_view/datastore per le tabelle, geoview/
    geojson_view per le mappe): lo stesso widget della scheda risorsa, senza
    cambiare pagina.

    Se non c'è una vista, `reason` dice perché: `datastore` (tabella non
    caricata), `no-view` (dati nel DataStore ma vista non configurata), `geo`
    (nessun visualizzatore geografico), `external` (solo un collegamento) o
    `unsupported` (formato senza visualizzatore). Le viste `datatables_view`
    senza DataStore non vengono incorporate: mostrerebbero un errore CKAN.
    """
    return _resource_preview(pkg, res, views)


def odf_resource_preview_url(pkg, res):
    """URL della prima vista di anteprima della risorsa, o '' se non ce ne sono."""
    return odf_resource_preview(pkg, res)["url"]


# Messaggi dello stato vuoto dell'anteprima, condivisi da modale e scheda
# risorsa. Il motivo (`reason`) è deciso in `odf_resource_preview`; qui c'è il
# testo tradotto corrispondente, con il fallback generico.
PREVIEW_REASONS = (
    "datastore",
    "no-view",
    "geo",
    "external",
    "unsupported",
    "generic",
)

_PREVIEW_REASON_MESSAGES = {
    "datastore": (
        "Questa risorsa tabellare non è stata caricata nel DataStore, "
        "l'archivio che alimenta le tabelle di anteprima. Puoi scaricare il file."
    ),
    "no-view": (
        "Per questa risorsa tabellare non è configurata una vista per l'anteprima. "
        "Puoi scaricare il file."
    ),
    "geo": (
        "Non è configurato un visualizzatore geografico per questa risorsa. Puoi scaricare il file."
    ),
    "external": (
        "È un collegamento esterno: l'anteprima non può essere incorporata. "
        "Puoi raggiungerlo dal link nei dettagli della risorsa."
    ),
    "unsupported": (
        "Questo formato non ha un visualizzatore in anteprima. Puoi scaricare il file."
    ),
    "generic": "Nessuna anteprima disponibile per questa risorsa.",
}


def odf_preview_reasons():
    """Elenco ordinato dei motivi dello stato vuoto (per la modale)."""
    return list(PREVIEW_REASONS)


def odf_preview_reason_text(reason):
    """Testo del motivo di anteprima vuota (fallback: messaggio generico)."""
    key = str(reason or "generic").lower()
    message = _PREVIEW_REASON_MESSAGES.get(key, _PREVIEW_REASON_MESSAGES["generic"])
    return toolkit._(message)


def _resource_url_for(pkg, res):
    try:
        return toolkit.url_for(
            "resource.read", id=(pkg or {}).get("name"), resource_id=(res or {}).get("id")
        )
    except Exception:
        return ""


def odf_resource_display(pkg, res, views=None, preview=None):
    """Campi di visualizzazione risolti di una risorsa (riga e scheda)."""
    from .map import odf_format_is_geo

    pkg = pkg or {}
    res = res or {}
    fmt = (res.get("format") or "").strip().upper()
    if preview is None:
        preview = odf_resource_preview(pkg, res, views)
    size = odf_filesize(res.get("size"))
    filename = odf_resource_filename(res)
    separator = odf_resource_separator(pkg, res)
    return {
        "id": res.get("id") or "",
        "href": _resource_url_for(pkg, res),
        "display_name": odf_resource_display_name(res),
        "format": fmt,
        "format_label": fmt or toolkit._("n.d."),
        "geo": odf_format_is_geo(fmt),
        "download_url": odf_resource_download_url(pkg, res),
        "size": size,
        "filename": filename,
        "separator": separator,
        "preview": preview,
        "preview_reason": preview.get("reason") or "generic",
        "has_meta": bool(size or filename or separator),
    }


def odf_resource_row(pkg, res, views=None):
    """Modello pronto della riga risorsa (niente rami sui dict nel template)."""
    return odf_resource_display(pkg, res, views)


def _resource_view_is_iframed(view):
    try:
        return bool(ckan_h.resource_view_is_iframed(view))
    except Exception:
        return True


def odf_resource_page(pkg, res, resource_views=None):
    """Contesto pronto della scheda risorsa.

    Risolve una volta i campi di visualizzazione, le viste utilizzabili (con
    titolo deduplicato, iframe/HTML renderizzato), la decisione di anteprima e
    le righe dei dettagli. Il template si limita a iterare valori già pronti.
    """
    from .map import odf_views_map_first

    pkg = pkg or {}
    res = res or {}
    raw_views = list(resource_views or [])
    usable = odf_resource_views(res, raw_views)
    preview = _resource_preview(pkg, res, raw_views, usable=usable)
    display = odf_resource_display(pkg, res, raw_views, preview=preview)

    panels = []
    used_titles = []
    for view in odf_views_map_first(usable):
        label = odf_resource_view_title(view)
        if label in used_titles and view.get("title"):
            label = label + " · " + view.get("title")
        used_titles.append(label)
        iframed = _resource_view_is_iframed(view)
        iframe_url = ""
        rendered = None
        if iframed:
            try:
                iframe_url = toolkit.url_for(
                    (pkg.get("type") or "dataset") + "_resource.view",
                    id=pkg.get("name"),
                    resource_id=res.get("id"),
                    view_id=view.get("id"),
                    qualified=True,
                )
            except Exception:
                iframe_url = ""
        else:
            try:
                rendered = ckan_h.rendered_resource_view(view, res, pkg)
            except Exception:
                rendered = ""
        panels.append({"label": label, "iframe_url": iframe_url, "rendered": rendered})

    dataset_title = ckan_h.dataset_display_name(pkg)
    try:
        dataset_url = toolkit.url_for("dataset.read", id=pkg.get("name"))
    except Exception:
        dataset_url = ""
    try:
        can_edit = bool(toolkit.check_access("package_update", {"id": pkg.get("id")}))
    except Exception:
        can_edit = False
    edit_url = ""
    views_url = ""
    if can_edit:
        try:
            edit_url = toolkit.url_for(
                (pkg.get("type") or "dataset") + "_resource.edit",
                id=pkg.get("name"),
                resource_id=res.get("id"),
            )
            views_url = toolkit.url_for(
                (pkg.get("type") or "dataset") + "_resource.views",
                id=pkg.get("name"),
                resource_id=res.get("id"),
            )
        except Exception:
            edit_url = views_url = ""

    description = res.get("description") or ""
    description_html = (
        ckan_h.markdown_extract(description, extract_length=400) if description else ""
    )
    url = res.get("url") or ""
    url_value = {"label": url, "href": url} if url and ckan_h.is_url(url) else url
    details_rows = [
        (
            toolkit._("Formato"),
            display["format"] or res.get("mimetype") or res.get("mimetype_inner") or "",
        ),
        (toolkit._("Nome file"), display["filename"]),
        (toolkit._("Separatore di campo"), display["separator"]),
        (toolkit._("Dimensione"), display["size"]),
        (
            toolkit._("Ultima modifica"),
            odf_date(res.get("last_modified") or res.get("created")),
        ),
        (toolkit._("Creato"), odf_date(res.get("created"))),
        (toolkit._("Licenza"), pkg.get("license_title") or ""),
        (toolkit._("URL"), url_value),
    ]

    return {
        **display,
        "dataset_title": dataset_title,
        "dataset_url": dataset_url,
        "can_edit": can_edit,
        "edit_url": edit_url,
        "views_url": views_url,
        "description": description,
        "description_html": description_html,
        "views": panels,
        "preview": display["preview"],
        "details_rows": details_rows,
    }


# Estensioni di script lato server: un URL che termina cosi' non e' un nome di
# file da mostrare (es. `download.php?id=…` del vecchio portale).
_NON_FILE_EXTENSIONS = frozenset(("php", "asp", "aspx", "jsp", "cgi", "pl", "do"))


def odf_resource_filename(res):
    """Nome file della risorsa (basename dell'URL) se ne ha uno, altrimenti ''.

    Si mostra solo quando l'URL termina con un nome di file vero (estensione,
    esclusi gli script lato server): per i link generici (WMS, pagine web,
    `download.php`) il nome non esiste e non va inventato.
    """
    path = urlsplit((res or {}).get("url") or "").path
    name = unquote(path.rsplit("/", 1)[-1]) if path else ""
    if "." not in name:
        return ""
    return "" if name.rsplit(".", 1)[-1].lower() in _NON_FILE_EXTENSIONS else name


def odf_resource_separator(pkg, res):
    """Separatore di campo di una risorsa CSV: extra o descrizione.

    La policy vive in `helpers/separator.py`: il render usa l'extra e, se
    manca, la descrizione. Senza dichiarazione non si inventa un valore. Solo
    le risorse CSV mostrano il campo; gli altri formati non hanno un separatore
    di campo.
    """
    if ((res or {}).get("format") or "").strip().upper() != "CSV":
        return ""
    sep = separator.value(pkg)
    if not sep:
        return ""
    return toolkit._("Separatore di campo: «{sep}» ({label})").format(
        sep="TAB" if sep == "\t" else sep, label=separator.label(sep)
    )


def plan_backfill(resources):
    """Piano del backfill nomi risorse: `Entry` pronti per il runner."""
    for res in resources:
        before = {"name": res.name, "format": res.format}
        data = dict(before)
        if not odf_normalize_resource(data):
            yield Entry(res.id, "clean")
            continue
        changed = {key: value for key, value in data.items() if value != before[key]}
        yield Entry(
            res.id,
            "change",
            payload={"id": res.id, **changed},
            dry_line=f"{res.id}\t{','.join(sorted(changed))}",
        )


def backfill_summary(counts, apply_):
    verb = "Aggiornate" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già pulite: {counts.get('clean', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )


# Nomi esposti ai template (`h.<nome>`); il registro in __init__ è
# derivato da questi mapping.
HELPERS = {
    "odf_resource_download_url": odf_resource_download_url,
    "odf_resource_view_title": odf_resource_view_title,
    "odf_resource_preview": odf_resource_preview,
    "odf_resource_views": odf_resource_views,
    "odf_resource_filename": odf_resource_filename,
    "odf_resource_separator": odf_resource_separator,
    "odf_resource_display_name": odf_resource_display_name,
    "odf_resource_row": odf_resource_row,
    "odf_resource_page": odf_resource_page,
    "odf_preview_reason_text": odf_preview_reason_text,
    "odf_preview_reasons": odf_preview_reasons,
}
