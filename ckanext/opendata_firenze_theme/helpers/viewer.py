"""Preload dei viewer geografici: encoding, CRS, definizioni proj4 e WMS.

I viewer di `ckanext-geoview` leggono una variabile globale `preload_resource`
definita prima dei bundle JS. Il tema la risolve qui, in Python, a partire da
risorsa, package e configurazione: i template la serializzano una sola volta e
nessun viewer modifica il globale da script inline. Le definizioni proj4
viaggiano nello stesso oggetto (`proj4_defs`), quindi c'è un solo registro CRS
in Python e il JS si limita a registrarlo in proj4 (ADR 0018).
"""

import ckan.plugins.toolkit as toolkit

from . import _common

# `spatial-reference-system` del vecchio portale -> EPSG per il viewer SHP.
# I valori sono quelli presenti nei metadati harvestati (ROMA40/OVEST è
# Gauss-Boaga Ovest, Firenze; WGS84/UTM si assume il fuso 32N di Firenze).
SRS_EPSG = {
    "ROMA40/OVEST": "3003",
    "ROMA40/EST": "3004",
    "WGS84": "4326",
    "WGS84/UTM": "32632",
}

# Definizioni proj4 dei CRS incontrati nel catalogo (Gauss-Boaga, UTM italiani,
# RDN2008/ETRS89). Chiave = nome proj4 (`EPSG:<codice>`), valore = stringa
# proj4js. Sono l'unica copia: le usano sia i viewer (via preload_resource) sia
# gli helper Python.
CRS_DEFINITIONS = {
    # Monte Mario / Italy zone 1 e 2 (Roma40)
    "EPSG:3003": (
        "+proj=tmerc +lat_0=0 +lon_0=9 +k=0.9996 +x_0=1500000 +y_0=0 "
        "+ellps=intl +towgs84=-104.1,-49.1,-9.9,0.971,-2.917,0.714,-11.68 "
        "+units=m +no_defs"
    ),
    "EPSG:3004": (
        "+proj=tmerc +lat_0=0 +lon_0=15 +k=0.9996 +x_0=2520000 +y_0=0 "
        "+ellps=intl +towgs84=-104.1,-49.1,-9.9,0.971,-2.917,0.714,-11.68 "
        "+units=m +no_defs"
    ),
    # ETRS89 / UTM 32N-33N
    "EPSG:25832": ("+proj=utm +zone=32 +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs"),
    "EPSG:25833": ("+proj=utm +zone=33 +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs"),
    # WGS 84 / UTM 32N-33N
    "EPSG:32632": "+proj=utm +zone=32 +datum=WGS84 +units=m +no_defs",
    "EPSG:32633": "+proj=utm +zone=33 +datum=WGS84 +units=m +no_defs",
    # RDN2008 / UTM 32N e geographiche ETRS89/RDN2008
    "EPSG:7791": ("+proj=utm +zone=32 +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs"),
    "EPSG:4258": "+proj=longlat +ellps=GRS80 +no_defs",
    "EPSG:6706": "+proj=longlat +ellps=GRS80 +no_defs",
}

# Default DBF degli shapefile del vecchio portale (Windows-1252/Latin-1).
SHP_DEFAULT_ENCODING = "windows-1252"

# Prefisso di configurazione del viewer SHP di ckanext-geoview.
SHP_CONFIG_PREFIX = "ckanext.geoview.shp_viewer."


def shp_crs(pkg):
    """EPSG per il viewer SHP dedotto da `spatial-reference-system`.

    Serve quando lo ZIP non contiene il `.prj` (i file del vecchio portale sono
    in Gauss-Boaga senza `.prj`): il viewer, senza CRS, assume WGS84 e lascia
    la mappa vuota. Ritorna ``''`` se il metadato manca o non è mappato.
    """
    raw = _common.pkg_field(pkg or {}, "spatial-reference-system") or ""
    return SRS_EPSG.get(str(raw).strip().upper(), "")


def _shp_config(config=None):
    """Config `ckanext.geoview.shp_viewer.*` come dict senza prefisso."""
    if config is not None:
        return dict(config)
    try:
        items = toolkit.config.items()
    except Exception:
        return {}
    return {
        key[len(SHP_CONFIG_PREFIX) :]: value
        for key, value in items
        if key.startswith(SHP_CONFIG_PREFIX)
    }


def _with_proj4_defs(data):
    """Aggiunge al preload il registro proj4 completo (copia difensiva)."""
    data["proj4_defs"] = dict(CRS_DEFINITIONS)
    return data


def viewer_preload(resource, package=None, viewer="shp", config=None):
    """Contesto pronto da serializzare in `preload_resource` per un viewer.

    - `shp`: encoding DBF (default Windows-1252, salvo encoding esplicito sulla
      risorsa o nella config del viewer) e CRS (quello esplicito della risorsa,
      altrimenti quello dedotto dal package via `spatial-reference-system`);
    - `openlayers`: layer WMS risolto (`wms_layer`);
    - tutti i viewer: definizioni proj4 del registro del tema.
    """
    data = dict(resource or {})
    viewer = (viewer or "").lower()

    if viewer == "shp":
        if not data.get("encoding") and not _shp_config(config).get("encoding"):
            data["encoding"] = SHP_DEFAULT_ENCODING
        if not data.get("resource_crs"):
            crs = shp_crs(package)
            if crs:
                data["resource_crs"] = crs
    elif viewer == "openlayers":
        # Import tardivo per evitare il ciclo map -> viewer all'import.
        from .map import odf_wms_layer

        data["wms_layer"] = odf_wms_layer(resource)

    return _with_proj4_defs(data)


def odf_viewer_preload(resource, package=None, viewer="shp", config=None):
    """Alias pubblico (helper template) di `viewer_preload`."""
    return viewer_preload(resource, package, viewer=viewer, config=config)


HELPERS = {
    "odf_viewer_preload": odf_viewer_preload,
}
