"""Extras JSON: valori leggibili e valore originale nella scheda dataset."""

import json

import pytest
from ckan.tests import factories

from ckanext.opendata_firenze_theme.helpers import extras

PLUGIN = "opendata_firenze_theme"


def test_extra_display_formats_known_json():
    publisher = json.dumps(
        [
            {
                "publisher_identifier": "c_d612",
                "publisher_name": {"it": "Comune di Firenze", "en": "Comune of Florence"},
            }
        ]
    )
    got = extras.odf_extra_display("publisher", publisher)
    assert got["display"] == "Comune di Firenze (c_d612)"
    assert got["raw"] == publisher

    creator = json.dumps(
        [{"creator_identifier": "c_d612", "creator_name": {"it": "Direzione Ambiente"}}]
    )
    assert extras.odf_extra_display("creator", creator)["display"] == "Direzione Ambiente (c_d612)"

    themes = json.dumps([{"theme": "TRAN", "subthemes": []}, {"theme": "ENVI"}])
    assert extras.odf_extra_display("themes_aggregate", themes)["display"] == (
        "Trasporti; Ambiente"
    )

    spatial = json.dumps({"type": "Polygon", "coordinates": []})
    assert extras.odf_extra_display("spatial", spatial)["display"] == "Poligono"

    # chiave con maiuscola (arriva così dal for_view di dcatapit)
    theme = json.dumps(["http://publications.europa.eu/resource/authority/data-theme/ENVI"])
    assert extras.odf_extra_display("Theme", theme)["display"] == "Ambiente"

    # URL del vocabolario frequenza -> etichetta italiana
    assert (
        extras.odf_extra_display(
            "frequency-of-update-url",
            "http://publications.europa.eu/resource/authority/frequency/AS_NEEDED",
        )["display"]
        == "quando necessario"
    )

    # JSON non riconosciuto: valore originale, nessun dettaglio duplicato
    unknown = json.dumps({"foo": "bar"})
    got = extras.odf_extra_display("config", unknown)
    assert got == {"display": unknown, "raw": ""}

    # valore semplice e JSON rotto
    assert extras.odf_extra_display("encoding", "utf8") == {"display": "utf8", "raw": ""}
    broken = "{non-json"
    assert extras.odf_extra_display("publisher", broken) == {"display": broken, "raw": ""}


def test_extras_adapter_lookup_and_set_preserve_shape():
    from ckanext.opendata_firenze_theme.helpers import _common

    data = {"Serie": "S"}
    assert _common.extras_lookup(data, "serie") == "S"
    assert _common.set_extra(data, "serie", "T", create=False) is True
    assert data == {"Serie": "T"}
    assert _common.set_extra(data, "nuovo", "x", create=False) is None
    assert data == {"Serie": "T"}
    assert _common.set_extra(data, "nuovo", "x", create=True) is False
    assert data == {"Serie": "T", "nuovo": "x"}

    items = [{"key": "Serie", "value": "S"}]
    assert _common.extras_lookup(items, "SERIE") == "S"
    assert _common.set_extra(items, "serie", "T", create=True) is True
    assert items == [{"key": "Serie", "value": "T"}]
    assert _common.set_extra(items, "nuovo", "x", create=True) is False
    assert items == [{"key": "Serie", "value": "T"}, {"key": "nuovo", "value": "x"}]


def test_extra_display_delegates_theme_and_geometry_vocabularies():
    from ckanext.opendata_firenze_theme.helpers import catalog

    uri = "http://publications.europa.eu/resource/authority/data-theme/TRAN"
    assert extras.odf_extra_display("theme", json.dumps([uri]))["display"] == catalog.theme_labels(
        [uri]
    )
    assert (
        extras.odf_extra_display(
            "themes_aggregate", json.dumps([{"theme": "ENVI"}, {"theme": "TRAN"}])
        )["display"]
        == "Ambiente; Trasporti"
    )
    assert (
        extras.odf_extra_display(
            "spatial", json.dumps({"type": "MultiPolygon", "coordinates": []})
        )["display"]
        == "Poligono"
    )
    assert extras.odf_extra_display("spatial", "POINT (10 43)")["display"] == "Punto"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_dataset_page_shows_readable_extras_and_raw_details(app):
    publisher = json.dumps(
        [
            {
                "publisher_identifier": "c_d612",
                "publisher_name": {"it": "Comune di Firenze"},
            }
        ]
    )
    pkg = factories.Dataset(
        title="Dataset con editore",
        notes="Descrizione di prova.",
        extras=[{"key": "publisher", "value": publisher}],
    )
    body = app.get(f"/dataset/{pkg['name']}?tab=avanzata").body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    assert "Comune di Firenze (c_d612)" in body
    assert "Valore originale" in body
    assert "publisher_name" in body  # il JSON raw resta consultabile
