"""Registro della navigazione di shell (header, footer, tab bar)."""

import pytest

from ckanext.opendata_firenze_theme import helpers

PLUGIN = "opendata_firenze_theme"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_site_navigation_registry_is_consistent(with_plugins, with_request_context):
    shell = helpers.odf_site_navigation()
    assert [item["label"] for item in shell["nav"]] == [
        "Catalogo",
        "Annuario Statistico",
        "Sviluppatori & LOD",
        "Collaborazione",
    ]
    assert [item["match"] for item in shell["nav"]] == [
        "/dataset",
        "/annuario-statistico",
        "/sviluppatori-e-lod",
        "/contact",
    ]
    assert all(item["href"].startswith("/") for item in shell["nav"])
    assert shell["home_url"].startswith("/")
    assert shell["contact_url"].endswith("/contact")

    assert [item["icon"] for item in shell["tabs"]] == [
        "home",
        "catalog",
        "book-open",
        "code",
    ]
    assert shell["external"][0] == {
        "label": "URP",
        "href": "https://www.comune.firenze.it/servizi/salute-benessere-e-assistenza/sportelli-al-cittadino-urp",
    }
    assert any(item["label"] == "Privacy" for item in shell["legal"])
    assert any(item["icon"] == "social-linkedin" for item in shell["social"])
    assert shell["municipality_url"] == "https://www.comune.fi.it/"
    assert shell["phone"] == "055055"

    # Le voci di ogni gruppo non si ripetono.
    for group in ("nav", "tabs", "external", "legal", "social"):
        labels = [item["label"] for item in shell[group]]
        assert len(labels) == len(set(labels)), group
