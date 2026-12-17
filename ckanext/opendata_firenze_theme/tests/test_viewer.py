"""Modulo preload dei viewer: encoding, CRS, proj4 defs e layer WMS."""

import json
import re

import pytest

from ckanext.opendata_firenze_theme import helpers
from ckanext.opendata_firenze_theme.helpers import viewer

PLUGIN = "opendata_firenze_theme"
URL = "https://tms.comune.fi.it/tiles/service/wms?version=1.3.0"


def test_shp_preload_resolves_encoding_and_crs_from_package():
    resource = {"id": "r1", "url": "https://example.test/a.zip", "format": "SHP"}
    package = {"extras": [{"key": "spatial-reference-system", "value": "ROMA40/OVEST"}]}
    preload = helpers.odf_viewer_preload(resource, package, "shp", config={})
    assert preload["encoding"] == "windows-1252"
    assert preload["resource_crs"] == "3003"
    assert preload["url"] == resource["url"]
    assert preload["proj4_defs"]["EPSG:3003"].startswith("+proj=tmerc")


def test_shp_preload_keeps_explicit_values_and_config_priority():
    resource = {"id": "r1", "encoding": "utf-8", "resource_crs": "EPSG:4326"}
    preload = helpers.odf_viewer_preload(resource, {}, "shp", config={"encoding": "latin-1"})
    assert preload["encoding"] == "utf-8"
    assert preload["resource_crs"] == "EPSG:4326"
    # senza encoding sulla risorsa, la config del viewer vince sul default
    tuned = helpers.odf_viewer_preload({"id": "r1"}, {}, "shp", config={"encoding": "latin-1"})
    assert "encoding" not in tuned
    # il preload è una copia: la risorsa originale non viene modificata
    assert "proj4_defs" not in resource


def test_shp_preload_reads_viewer_encoding_from_ckan_config(monkeypatch):
    monkeypatch.setattr(
        viewer.toolkit, "config", {"ckanext.geoview.shp_viewer.encoding": "latin-1"}
    )
    preload = helpers.odf_viewer_preload({"id": "r1"}, {}, "shp")
    assert "encoding" not in preload


def test_openlayers_preload_resolves_wms_layer():
    resource = {
        "id": "w1",
        "url": URL + "#mobilita:tram",
        "description": "Il Layer di riferimento è pianificazione:vigente",
    }
    preload = helpers.odf_viewer_preload(resource, {}, "openlayers")
    assert preload["wms_layer"] == "mobilita:tram"
    assert preload["proj4_defs"] == viewer.CRS_DEFINITIONS
    assert helpers.odf_viewer_preload({"url": URL}, {}, "openlayers")["wms_layer"] is None


def test_geojson_preload_serializes_crs_definitions_only():
    preload = helpers.odf_viewer_preload({"id": "g1", "url": "https://x/a.geojson"}, {}, "geojson")
    assert "encoding" not in preload
    assert "resource_crs" not in preload
    assert preload["proj4_defs"]["EPSG:7791"].startswith("+proj=utm")
    assert preload["proj4_defs"]["EPSG:4258"].startswith("+proj=longlat")


def test_registry_covers_srs_mappings():
    for srs, epsg in viewer.SRS_EPSG.items():
        if epsg == "4326":
            continue  # proj4 conosce già EPSG:4326
        assert f"EPSG:{epsg}" in viewer.CRS_DEFINITIONS, srs


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_preload_snippet_serializes_preload_and_definitions(with_plugins, with_request_context):
    from flask import render_template_string

    preload = {"id": "r1", "encoding": "windows-1252", "proj4_defs": {"EPSG:3003": "+proj=tmerc"}}
    html = render_template_string(
        "{% snippet 'snippets/opendata_firenze_theme/dataviewer/preload.html', preload=preload %}",
        preload=preload,
    )
    assert "var preload_resource =" in html
    match = re.search(r"var preload_resource = (\{.*\});", html, re.S)
    assert match
    data = json.loads(match.group(1))
    assert data["encoding"] == "windows-1252"
    assert data["proj4_defs"]["EPSG:3003"] == "+proj=tmerc"
