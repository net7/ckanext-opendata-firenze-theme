"""Nomi risorsa: suffisso "(Formato dei dati: X)", hook e backfill."""

from types import SimpleNamespace

import pytest
from ckan.plugins import toolkit
from ckan.tests import factories
from click.testing import CliRunner

import ckanext.opendata_firenze_theme.plugin as theme_plugin
from ckanext.opendata_firenze_theme.cli import normalize_resource_names
from ckanext.opendata_firenze_theme.helpers import resource

PLUGIN = "opendata_firenze_theme"


def test_resource_display_name_strips_format_suffix():
    assert (
        resource.odf_resource_display_name(
            {"name": "Aree verdi sportive (Formato dei dati: SHP)", "id": "r1"}
        )
        == "Aree verdi sportive"
    )
    assert resource.odf_resource_display_name({"name": "", "id": "r1"}) == "r1"
    assert resource.odf_resource_display_name({"name": "Senza suffisso"}) == "Senza suffisso"
    # varianti di maiuscolo/spaziatura
    assert (
        resource.odf_resource_display_name({"name": "Titolo ( formato dei dati : csv ) "})
        == "Titolo"
    )


def test_normalize_resource_fills_format_only_when_missing():
    with_format = {
        "name": "Dati (Formato dei dati: XLS)",
        "format": "CSV",
    }
    assert resource.odf_normalize_resource(with_format) is True
    assert with_format["name"] == "Dati"
    assert with_format["format"] == "CSV"

    without_format = {"name": "Dati (Formato dei dati: XLS)", "format": ""}
    assert resource.odf_normalize_resource(without_format) is True
    assert without_format["format"] == "XLS"


def test_normalize_resource_is_idempotent():
    data = {"name": "Dati", "format": "CSV"}
    assert resource.odf_normalize_resource(data) is False
    assert data == {"name": "Dati", "format": "CSV"}


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_package_create_cleans_resource_names():
    """Il chained action pulisce le risorse create dall'harvest/form."""
    pkg = factories.Dataset(
        resources=[
            {
                "name": "Dati (Formato dei dati: XLS)",
                "format": "",
                "url": "http://example.com/dati.xls",
            }
        ]
    )
    data = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})
    res = data["resources"][0]
    assert res["name"] == "Dati"
    assert res["format"] == "XLS"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_resource_create_and_update_clean_names():
    """Le action resource dirette passano dal chained action del tema."""
    pkg = factories.Dataset()
    res = factories.Resource(
        package_id=pkg["id"],
        name="Dati (Formato dei dati: CSV)",
        format="",
        url="http://example.com/dati.csv",
    )
    data = toolkit.get_action("resource_show")({"ignore_auth": True}, {"id": res["id"]})
    assert data["name"] == "Dati"
    assert data["format"] == "CSV"

    toolkit.get_action("resource_update")(
        {"ignore_auth": True},
        {
            "id": res["id"],
            "name": "Altri dati (Formato dei dati: XLS)",
            "url": "http://example.com/dati.csv",
        },
    )
    data = toolkit.get_action("resource_show")({"ignore_auth": True}, {"id": res["id"]})
    assert data["name"] == "Altri dati"


def test_dataset_downloads_use_readable_name():
    from ckanext.opendata_firenze_theme import helpers

    downloads = helpers.odf_dataset_downloads(
        {
            "resources": [
                {
                    "id": "r1",
                    "name": "Dati (Formato dei dati: XLS)",
                    "format": "XLS",
                }
            ]
        }
    )
    assert downloads[0]["name"] == "Dati"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_normalize_resource_names_dry_run_then_apply(monkeypatch):
    # Crea la risorsa senza far scattare il chained action.
    with monkeypatch.context() as patch:
        patch.setattr(
            theme_plugin,
            "resource",
            SimpleNamespace(normalize_package_resources=lambda data: None),
        )
        pkg = factories.Dataset(
            resources=[
                {
                    "name": "Dati (Formato dei dati: XLS)",
                    "format": "",
                    "url": "http://example.com/dati.xls",
                }
            ]
        )
    res_id = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})[
        "resources"
    ][0]["id"]

    runner = CliRunner()
    result = runner.invoke(normalize_resource_names, ["--dataset", pkg["id"]])
    assert result.exit_code == 0, result.output
    assert "Da aggiornare: 1" in result.output
    data = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})
    assert data["resources"][0]["name"] == "Dati (Formato dei dati: XLS)"

    result = runner.invoke(normalize_resource_names, ["--dataset", pkg["id"], "--apply"])
    assert result.exit_code == 0, result.output
    assert "Aggiornate: 1" in result.output
    data = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})
    res = data["resources"][0]
    assert res["id"] == res_id
    assert res["name"] == "Dati"
    assert res["format"] == "XLS"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_normalize_resource_names_missing_dataset():
    result = CliRunner().invoke(normalize_resource_names, ["--dataset", "non-esiste"])
    assert result.exit_code != 0
    assert "Dataset non trovato" in result.output
