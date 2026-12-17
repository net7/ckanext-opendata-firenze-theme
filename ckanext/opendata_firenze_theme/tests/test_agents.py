"""Nomi degli enti: rimozione del prefisso e post-processing dell'harvest."""

import json

import pytest
from ckan.plugins import toolkit
from ckan.tests import factories

from ckanext.opendata_firenze_theme.helpers import agents

PLUGIN = "opendata_firenze_theme"

CREATOR = json.dumps(
    [
        {
            "creator_identifier": "c_d612",
            "creator_name": {
                "it": "Comune di Firenze - Direzione Ambiente",
                "en": "Comune di Firenze - Direzione Ambiente",
            },
        }
    ]
)


def _extras(pkg):
    extras = pkg.get("extras") or {}
    if isinstance(extras, dict):
        return extras
    return {e.get("key"): e.get("value") for e in extras if isinstance(e, dict)}


def test_strip_prefix_only_known_prefix():
    assert agents.strip_prefix("Comune di Firenze - Direzione Cultura") == "Direzione Cultura"
    assert agents.strip_prefix("Comune di Firenze") == "Comune di Firenze"
    assert agents.strip_prefix("Publiacqua S.p.A") == "Publiacqua S.p.A"
    assert agents.strip_prefix("Comune di Firenze - ") == ""
    # I doppi spazi delle due varianti harvested vengono normalizzati.
    assert (
        agents.strip_prefix("Comune di Firenze - Direzione Generale -  Servizio X")
        == "Direzione Generale - Servizio X"
    )


def test_normalize_notes_known_attributions():
    assert (
        agents.normalize_notes("Fonte: Comune di Firenze - Direzione Cultura. Resto.")
        == "Fonte: Direzione Cultura. Resto."
    )
    assert (
        agents.normalize_notes("Elaborazioni del Comune di Firenze - Ufficio di Statistica")
        == "Elaborazioni dell'Ufficio di Statistica"
    )
    assert (
        agents.normalize_notes("personale del Comune di Firenze - Comparto scuola")
        == "personale del Comparto scuola"
    )
    assert (
        agents.normalize_notes("dati nel Comune di Firenze - Comparto scuola")
        == "dati nel Comparto scuola"
    )
    # Preposizioni articolate anche per unità non presenti oggi in catalogo.
    assert (
        agents.normalize_notes("modello del Comune di Firenze - Direzione Cultura")
        == "modello della Direzione Cultura"
    )
    assert (
        agents.normalize_notes("dati nel Comune di Firenze - Ufficio di Statistica")
        == "dati nell'Ufficio di Statistica"
    )
    assert (
        agents.normalize_notes("iscritti del Comune di Firenze - Anagrafe popolazione")
        == "iscritti dell'Anagrafe popolazione"
    )
    # "Asse V PIUSS" non è un ente: il prefisso resta.
    assert (
        agents.normalize_notes("Beneficiario: Comune di Firenze - Asse V PIUSS")
        == "Beneficiario: Comune di Firenze - Asse V PIUSS"
    )


def test_normalize_package_list_extras():
    data = {
        "author": "Comune di Firenze - Direzione Cultura",
        "maintainer": "Comune di Firenze - Direzione Cultura",
        "notes": "Fonte: Comune di Firenze - Direzione Cultura.",
        "extras": [
            {"key": "holder_name", "value": "Comune di Firenze - Direzione Cultura"},
            {"key": "publisher_name", "value": "Comune di Firenze - Direzione Cultura"},
            {"key": "creator", "value": CREATOR},
            {
                "key": "publisher",
                "value": json.dumps(
                    [
                        {
                            "publisher_identifier": "c_d612",
                            "publisher_name": {
                                "it": "Comune di Firenze - Direzione Urbanistica",
                                "en": "Comune di Firenze - Direzione Urbanistica",
                            },
                        }
                    ]
                ),
            },
        ],
    }
    agents.normalize_package(data)

    extras = _extras(data)
    assert extras["holder_name"] == "Direzione Cultura"
    assert extras["publisher_name"] == "Direzione Cultura"
    creator = json.loads(extras["creator"])[0]
    assert creator["creator_name"]["it"] == "Direzione Ambiente"
    assert creator["creator_name"]["en"] == "Direzione Ambiente"
    publisher = json.loads(extras["publisher"])[0]
    assert publisher["publisher_name"]["it"] == "Direzione Urbanistica"
    assert data["author"] == "Direzione Cultura"
    assert data["maintainer"] == "Direzione Cultura"
    assert data["notes"] == "Fonte: Direzione Cultura."


def test_normalize_package_top_level_and_dict_extras():
    data = {
        "creator": CREATOR,
        "holder_name": "Comune di Firenze - Direzione Ambiente",
        "publisher_name": "Comune di Firenze - Direzione Ambiente",
        "extras": {"serie": "Open SDIAF"},
    }
    agents.normalize_package(data)

    assert data["holder_name"] == "Direzione Ambiente"
    assert data["publisher_name"] == "Direzione Ambiente"
    assert json.loads(data["creator"])[0]["creator_name"]["it"] == "Direzione Ambiente"
    assert data["extras"] == {"serie": "Open SDIAF"}


def test_normalize_package_updates_extras_case_insensitive():
    data = {
        "extras": [
            {"key": "Holder_Name", "value": "Comune di Firenze - Direzione Cultura"},
            {"key": "creator", "value": CREATOR},
        ]
    }
    agents.normalize_package(data)
    extras = _extras(data)
    assert extras["Holder_Name"] == "Direzione Cultura"
    assert json.loads(extras["creator"])[0]["creator_name"]["it"] == "Direzione Ambiente"
    # chiave e posizione originali preservate
    assert [item["key"] for item in data["extras"]] == ["Holder_Name", "creator"]


def test_normalize_package_is_idempotent():
    data = {
        "author": "Direzione Cultura",
        "notes": "Fonte: Direzione Cultura.",
        "extras": [{"key": "holder_name", "value": "Direzione Cultura"}],
    }
    before = json.dumps(data, sort_keys=True)
    agents.normalize_package(data)
    assert json.dumps(data, sort_keys=True) == before


def test_normalize_package_fixes_null_agent_identifier():
    """dcatapit rifiuta `creator_identifier: null`: lo si normalizza a ''."""
    data = {
        "extras": [
            {
                "key": "creator",
                "value": json.dumps(
                    [
                        {
                            "creator_identifier": None,
                            "creator_name": {"it": "Direzione Ambiente"},
                        }
                    ]
                ),
            }
        ]
    }
    agents.normalize_package(data)
    creator = json.loads(_extras(data)["creator"])[0]
    assert creator["creator_identifier"] == ""
    assert creator["creator_name"]["it"] == "Direzione Ambiente"


def test_normalize_package_survives_broken_json():
    data = {"extras": [{"key": "creator", "value": "{non-json"}]}
    agents.normalize_package(data)
    assert _extras(data)["creator"] == "{non-json"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_package_create_removes_prefix():
    """Il create passa dal chained action, come l'import dell'harvest."""
    pkg = factories.Dataset(
        author="Comune di Firenze - Direzione Cultura",
        maintainer="Comune di Firenze - Direzione Cultura",
        notes="Fonte: Comune di Firenze - Direzione Cultura.",
        extras=[
            {"key": "holder_name", "value": "Comune di Firenze - Direzione Cultura"},
            {"key": "creator", "value": CREATOR},
        ],
    )
    data = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})
    assert data["author"] == "Direzione Cultura"
    assert data["maintainer"] == "Direzione Cultura"
    assert data["notes"] == "Fonte: Direzione Cultura."
    extras = _extras(data)
    assert extras["holder_name"] == "Direzione Cultura"
    assert json.loads(extras["creator"])[0]["creator_name"]["it"] == "Direzione Ambiente"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_package_update_removes_prefix():
    """L'update (harvest compreso) normalizza i campi ente."""
    pkg = factories.Dataset(author="Direzione Cultura", notes="Nessun prefisso.")
    toolkit.get_action("package_update")(
        {"ignore_auth": True},
        {
            "id": pkg["id"],
            "author": "Comune di Firenze - Direzione Cultura",
            "notes": "Fonte: Comune di Firenze - Direzione Cultura.",
            "extras": [],
        },
    )
    data = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg["id"]})
    assert data["author"] == "Direzione Cultura"
    assert data["notes"] == "Fonte: Direzione Cultura."


def test_agent_records_share_one_shape_for_publisher_and_creator():
    """Il record agente è unico: nome localizzato, identificatore, ruolo, label."""
    publisher = json.dumps(
        [
            {
                "publisher_identifier": "c_d612",
                "publisher_name": {"it": "Direzione Cultura", "en": "Culture Dept"},
            }
        ]
    )
    records = agents.agent_records(publisher, "publisher")
    assert records == [
        {
            "role": "publisher",
            "name": "Direzione Cultura",
            "identifier": "c_d612",
            "label": "Direzione Cultura (c_d612)",
            "raw": json.loads(publisher)[0],
        }
    ]
    # fallback en quando it manca, e nome senza identificatore
    record = agents.agent_record({"creator_name": {"en": "Environment Dept"}}, "creator")
    assert record["name"] == "Environment Dept"
    assert record["identifier"] == ""
    assert record["label"] == "Environment Dept"
    # ruolo sbagliato / agente senza nome / JSON rotto non producono record
    assert agents.agent_record({"publisher_name": "X"}, "creator") is None
    assert agents.agent_record({"publisher_identifier": "id"}, "publisher") is None
    assert (
        agents.agent_records(
            [{"publisher_name": "A"}, {"publisher_name": "B", "publisher_identifier": "2"}],
            "publisher",
        )[1]["label"]
        == "B (2)"
    )
    assert (
        agents.agent_display([{"publisher_name": "A"}, {"publisher_name": "B"}], "publisher")
        == "A; B"
    )
    assert agents.agent_display("{non-json", "publisher") == ""
    # anche un singolo oggetto (non lista) ha la stessa forma
    assert agents.agent_display({"creator_name": {"it": "Ufficio"}}, "creator") == "Ufficio"


def test_package_agent_name_precedence():
    publisher = json.dumps(
        [{"publisher_name": {"it": "Direzione dal JSON"}, "publisher_identifier": "ID"}]
    )
    # publisher_name vince sull'extra JSON
    assert (
        agents.package_agent_name(
            {
                "publisher_name": "Direzione dal campo",
                "extras": [{"key": "publisher", "value": publisher}],
            },
            "publisher",
        )
        == "Direzione dal campo"
    )
    # senza publisher_name si legge l'extra JSON
    assert (
        agents.package_agent_name(
            {"extras": [{"key": "publisher", "value": publisher}]}, "publisher"
        )
        == "Direzione dal JSON"
    )
    # l'author non è mai un fallback del publisher (ADR 0016)
    assert agents.package_agent_name({"author": "Ente terzo"}, "publisher") == ""


def test_agent_normalization_display_and_contact_agree():
    from ckanext.opendata_firenze_theme import helpers

    publisher = json.dumps(
        [
            {
                "publisher_identifier": "c_d612",
                "publisher_name": {"it": "Comune di Firenze - Direzione Cultura"},
            }
        ]
    )
    data = {
        "author": "Comune di Firenze - Direzione Cultura",
        "extras": [{"key": "publisher", "value": publisher}],
    }
    agents.normalize_package(data)
    # normalizzazione, extra leggibile e «Chi pubblica» leggono lo stesso record
    cleaned = data["extras"][0]["value"]
    assert json.loads(cleaned)[0]["publisher_name"]["it"] == "Direzione Cultura"
    assert helpers.odf_extra_display("publisher", cleaned)["display"] == (
        "Direzione Cultura (c_d612)"
    )
    contact = helpers.odf_dataset_contact(data)
    assert contact["publisher"] == "Direzione Cultura"
    assert contact["structure"] == "Direzione Cultura"
