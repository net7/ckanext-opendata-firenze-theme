"""Costanti del tema: temi DCAT-AP_IT, formati geo, capitoli Annuario, viste."""

# 13 temi DCAT-AP_IT: (codice EU, label italiana, chiave icona). Fonte unica:
# `THEMES` (codice + label) e `THEME_CODES` sono derivate.
THEME_REGISTRY = (
    ("AGRI", "Agricoltura, pesca, silvicoltura e prodotti alimentari", "tema-agricoltura"),
    ("ECON", "Economia e finanze", "tema-economia"),
    ("EDUC", "Istruzione, cultura e sport", "tema-istruzione"),
    ("ENER", "Energia", "tema-energia"),
    ("ENVI", "Ambiente", "tema-ambiente"),
    ("GOVE", "Governo e settore pubblico", "tema-governo"),
    ("HEAL", "Salute", "tema-salute"),
    ("INTR", "Tematiche internazionali", "tema-internazionali"),
    ("JUST", "Giustizia, sistema giuridico e sicurezza pubblica", "tema-giustizia"),
    ("REGI", "Regioni e città", "tema-regioni"),
    ("SOCI", "Popolazione e società", "tema-popolazione"),
    ("TECH", "Scienza e tecnologia", "tema-scienza"),
    ("TRAN", "Trasporti", "tema-trasporti"),
)


THEMES = tuple((code, label) for code, label, _ in THEME_REGISTRY)
THEME_CODES = frozenset(code for code, _, _ in THEME_REGISTRY)


# Formati con anteprima su mappa (per il chip "geo").
GEO_FORMATS = frozenset(("GeoJSON", "GJSON", "SHP", "KML", "WMS", "WFS"))
# Alias che usano il viewer dedicato `geojson_view`.
GEOJSON_FORMATS = frozenset(("GeoJSON", "GJSON"))
# Serializzazioni RDF: un dataset con almeno una risorsa di questo tipo è
# "Linked Open Data" (badge e filtro "Caratteristiche", come nel mockup).
LOD_FORMATS = frozenset(("RDF", "RDF/XML", "TTL", "N3"))


GEO_FORMATS_UPPER = frozenset(fmt.upper() for fmt in GEO_FORMATS)
GEOJSON_FORMATS_UPPER = frozenset(fmt.upper() for fmt in GEOJSON_FORMATS)
LOD_FORMATS_UPPER = frozenset(fmt.upper() for fmt in LOD_FORMATS)


# Tipi di geometria riconosciuti (extra `geometria`).
GEOMETRY_SHAPES = ("punto", "area", "linea")
# Etichette canoniche delle forme interne (usate da scheda e badge).
GEOMETRY_SHAPE_LABELS = {"punto": "Punto", "area": "Area", "linea": "Linea"}
GEOMETRY_BADGE_LABELS = {"punto": "puntuale", "area": "areale", "linea": "lineare"}
# Tipi GeoJSON/WKT (case-insensitive) -> etichetta mostrata negli extras.
GEOMETRY_TYPE_LABELS = {
    "point": "Punto",
    "multipoint": "Punto",
    "linestring": "Linea",
    "multilinestring": "Linea",
    "polygon": "Poligono",
    "multipolygon": "Poligono",
    "geometrycollection": "Collezione di geometrie",
}


# 13 capitoli dell'Annuario Statistico (dal mockup). Il campo `capitolo` non è
# nativo: è un extra custom, che CKAN indicizza in Solr come `extras_capitolo`
# (decisione aperta, vedi docs/adr/0005). Senza l'extra i capitoli sono vuoti.
ANNUARIO_CHAPTERS = (
    "Ambiente e territorio",
    "Popolazione",
    "Sanità",
    "Sicurezza sociale",
    "Istruzione e cultura",
    "Giustizia",
    "Economia e lavoro",
    "Prezzi",
    "Trasporti",
    "Amministrazione comunale",
    "Quartieri",
    "Spettacolo e sport",
    "Le donne a Firenze",
)


# Periodi del blocco "I più consultati": codice -> (giorni, etichetta).
# Il default è 12 mesi; la scala copre 6/3 mesi, 1 mese, 1 settimana e oggi.
MOST_VIEWED_PERIODS = {
    "year": (365, "Ultimi 12 mesi"),
    "half": (180, "Ultimi 6 mesi"),
    "quarter": (90, "Ultimi 3 mesi"),
    "month": (30, "Ultimo mese"),
    "week": (7, "Ultima settimana"),
    "today": (1, "Oggi"),
}
DEFAULT_MOST_VIEWED_PERIOD = "year"


# Titoli dei pannelli della scheda risorsa, per tipo di vista CKAN.
VIEW_TITLES = {
    "datatables_view": "Anteprima dei dati",
    "datastore": "Anteprima dei dati",
    "recline_grid_view": "Anteprima dei dati",
    "recline_graph_view": "Grafico",
    "recline_map_view": "Mappa",
    "geoview": "Mappa",
    "geo_view": "Mappa",
    "geojson_view": "Mappa",
    "wmts_view": "Mappa",
    "shp_view": "Mappa",
    "image_view": "Anteprima",
    "text_view": "Anteprima",
    "pdf_view": "Anteprima",
    "officedocs_view": "Anteprima",
    "html_view": "Anteprima",
    "web_view": "Anteprima",
}


# Tipi di vista che rappresentano una mappa. Elenco esplicito: non derivarlo
# dal titolo di `VIEW_TITLES`, altrimenti rinominare un'etichetta cambierebbe
# in silenzio la semantica di mappa.
MAP_VIEW_TYPES = frozenset(
    (
        "recline_map_view",
        "geoview",
        "geo_view",
        "geojson_view",
        "wmts_view",
        "shp_view",
    )
)
