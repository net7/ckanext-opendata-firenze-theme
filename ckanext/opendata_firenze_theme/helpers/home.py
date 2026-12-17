"""Helper della home: KPI, temi, dataset in evidenza/consultati, news."""

import ckan.plugins.toolkit as toolkit

from . import _common, content, most_viewed, query
from .constants import (
    ANNUARIO_CHAPTERS,
    DEFAULT_MOST_VIEWED_PERIOD,
    THEMES,
)


def odf_theme_counts():
    """{codice_tema: numero_dataset} dai facet tema.

    dcatapit indicizza i temi come `dcat_theme` (dal extra `theme`); `theme` e'
    il nome usato in alcune configurazioni. Si prende il primo facet popolato,
    per non contare due volte lo stesso dataset.
    """
    data = _common._search(
        rows=0, **{"facet.field": [query.THEME, query.THEME_ALT], "facet.limit": 100}
    )
    for field in (query.THEME, query.THEME_ALT):
        items = _common._facet_items(data, field)
        if items:
            return {item["name"]: item["count"] for item in items}
    return {}


def odf_themes():
    """I 13 temi DCAT-AP_IT con il conteggio dataset, ordinati per numero."""
    counts = odf_theme_counts()
    themes = [
        {"code": code, "label": label, "count": counts.get(code, 0)} for code, label in THEMES
    ]
    themes.sort(key=lambda t: (-t["count"], t["label"]))
    return themes


def odf_themes_visible():
    """Temi da mostrare in home: solo quelli con dataset (come il mockup).

    Se però non c'è alcun conteggio (facet non indicizzata / catalogo vuoto) si
    ripiega su tutti e 13, così la sezione "Esplora per tema" non resta vuota.
    """
    themes = odf_themes()
    with_data = [t for t in themes if t["count"]]
    return with_data or themes


def odf_dataset_count():
    """Numero di dataset pubblici nel catalogo."""
    return _common._search(rows=0)["count"]


def _series_count():
    """Numero di serie distinte (un item del facet `odf_series` per serie).

    `query.series_any()` conta i dataset con un extra `serie`: una serie con
    N dataset darebbe N. Il facet restituisce una voce per serie, quindi il
    KPI "organizzati in N serie" usa questo conteggio.
    """
    data = _common._search(
        rows=0,
        fq=query.series_any(),
        **{"facet.field": [query.SERIES], "facet.limit": 1000},
    )
    return len(_common._facet_items(data, query.SERIES))


def _series_delta(count):
    """Etichetta del KPI serie, con il singolare corretto."""
    if count == 1:
        return toolkit._("organizzati in una serie")
    return toolkit._("organizzati in {num} serie").format(num=_common._it(count))


def odf_home_kpis(total=None):
    """Le 4 card KPI della home (set del mockup).

    1) dataset nel catalogo, 2) dataset alfanumerici (non geografici),
    3) dataset geografici, 4) capitoli dell'Annuario Statistico + tavole collegate.

    `total` permette di riusare il conteggio già letto dal collettore della home
    (hero + KPI): senza, si fa una `package_search` in più.
    """
    if total is None:
        total = _common._search(rows=0)["count"]
    # "geografici" = campo Solr `odf_features` (faccetta "Caratteristiche"),
    # scritto da `before_dataset_index` con la stessa regola del badge
    # "Geodati": formati geo oppure extras spatial/geometria. Così conteggio,
    # badge, faccetta e lista usano un'unica definizione.
    geo = _common._search(rows=0, fq=query.features(query.GEO))["count"]
    tavole = _common._search(rows=0, fq=query.chapter_any())["count"]
    serie = _series_count()
    return [
        {
            "value": _common._it(total),
            "label": toolkit._("dataset nel catalogo"),
            "delta": toolkit._("pubblicati dal Comune di Firenze"),
        },
        {
            "value": _common._it(max(total - geo, 0)),
            "label": toolkit._("dataset alfanumerici"),
            "delta": _series_delta(serie),
        },
        {
            "value": _common._it(geo),
            "label": toolkit._("dataset geografici"),
            "delta": toolkit._("con anteprima su mappa"),
        },
        {
            "value": _common._it(len(ANNUARIO_CHAPTERS)),
            "label": toolkit._("capitoli dell'Annuario Statistico"),
            "delta": toolkit.ungettext(
                "{num} tavola statistica", "{num} tavole statistiche", tavole
            ).format(num=_common._it(tavole)),
        },
    ]


def odf_featured_datasets(limit=3):
    """Dataset in evidenza: prima gli HVD (`odf_features`), poi i più recenti.

    Gli HVD hanno la precedenza; se sono meno di `limit` si completa con i
    dataset aggiornati di recente, così il carosello ha sempre abbastanza voci.
    """
    featured = _common._search(
        rows=limit, fq=query.features(query.HVD), sort="metadata_modified desc"
    )["results"]
    if len(featured) >= limit:
        return featured
    recent = _common._search(rows=limit + len(featured), sort="metadata_modified desc")["results"]
    seen = {pkg["id"] for pkg in featured}
    for pkg in recent:
        if pkg["id"] not in seen:
            featured.append(pkg)
            seen.add(pkg["id"])
        if len(featured) >= limit:
            break
    return featured[:limit]


def odf_most_viewed_label(period):
    """Adapter pubblico: etichetta del periodo del blocco."""
    return most_viewed.period_label(period)


def odf_most_viewed(limit=4, period=DEFAULT_MOST_VIEWED_PERIOD):
    """Adapter pubblico: lista `(package, visualizzazioni)` del periodo.

    `None` = tracking non disponibile; `[]` = nessuna vista nel periodo.
    La policy vive in `helpers/most_viewed.py`.
    """
    return most_viewed.ranked(limit, period)


def odf_most_viewed_fallback(limit=4):
    """Adapter pubblico: dataset aggiornati di recente."""
    return most_viewed.fallback_datasets(limit)


def odf_latest_datasets(limit=6):
    """Dataset pubblicati più di recente (blocco "Ultimi pubblicati" della home)."""
    return _common._search(rows=limit, sort="metadata_created desc")["results"]


def odf_lod_datasets(limit=6):
    """Dataset Linked Open Data (campo Solr `odf_features`, blocco della home)."""
    return _common._search(rows=limit, fq=query.features(query.LOD), sort="metadata_modified desc")[
        "results"
    ]


def odf_geo_datasets(limit=12):
    """Dataset con contenuto geografico (campo Solr `odf_features`).

    Usa la stessa definizione di "dati geografici" delle KPI della home, della
    faccetta "Caratteristiche" e del badge "Geodati": così conteggi e liste
    restano coerenti.
    """
    return _common._search(rows=limit, fq=query.features(query.GEO), sort="metadata_modified desc")[
        "results"
    ]


def odf_geo_search_query():
    """Query Solr che filtra il catalogo sui geodati.

    Per il link "Filtra il catalogo per geodati": CKAN non sa fare l'OR tra più
    valori di una faccetta via URL (i parametri ripetuti finiscono in AND nel
    `fq`), quindi si passa la query al campo `q` della ricerca. Il campo
    `odf_features` è già il risultato della regola unica di geodato.
    """
    return query.features(query.GEO)


def odf_news(limit=3):
    """Ultime news dal blog (alias di `content.recent_news`)."""
    return content.recent_news(limit)


# Nomi esposti ai template (`h.<nome>`); il registro in __init__ è
# derivato da questi mapping.
HELPERS = {
    "odf_most_viewed": odf_most_viewed,
    "odf_geo_datasets": odf_geo_datasets,
    "odf_geo_search_query": odf_geo_search_query,
}
