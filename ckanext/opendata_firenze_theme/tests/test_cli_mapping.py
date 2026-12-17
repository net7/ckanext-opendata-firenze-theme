"""Backfill mapping Annuario/serie (`ckan odf-backfill-mapping`)."""

import uuid

import pytest
from ckan.plugins import toolkit
from ckan.tests import factories
from click.testing import CliRunner

from ckanext.opendata_firenze_theme.cli import backfill_mapping

PLUGIN = "opendata_firenze_theme"


@pytest.fixture
def purge_after():
    """Elimina da DB e indice Solr i dataset creati dal test."""
    ids = []
    yield ids
    purge = toolkit.get_action("dataset_purge")
    for pkg_id in ids:
        try:
            purge({"ignore_auth": True}, {"id": pkg_id})
        except Exception:
            pass


def _extras(pkg_id):
    pkg = toolkit.get_action("package_show")({"ignore_auth": True}, {"id": pkg_id})
    extras = pkg.get("extras") or {}
    if isinstance(extras, dict):
        return extras
    return {e.get("key"): e.get("value") for e in extras if isinstance(e, dict)}


def _csv(tmp_path, tag):
    annuario = tmp_path / "annuario-capitoli.csv"
    annuario.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
c_d612:D.{tag}.1,dataset-uno-{tag},D.1,Dataset uno,dataset,07_Economia_e_lavoro,7,Economia e lavoro,
c_d612:D.{tag}.2,dataset-due-{tag},D.2,Dataset due,dataset,02_Popolazione,2,Popolazione,
c_d612:D.{tag}.3,dataset-tre-{tag},D.3,Dataset tre,dataset,06_Giustizia,6,Giustizia,
c_d612:D.{tag}.SERIE,serie-padre-{tag},D.SERIE,Serie padre,serie,02_Popolazione,2,Popolazione,serie
c_d612:D.{tag}.999,dataset-mancante-{tag},D.999,Mancante,dataset,05_Istruzione_e_cultura,5,Istruzione e cultura,
""",
        encoding="utf-8",
    )
    serie = tmp_path / "serie.csv"
    serie.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
c_d612:D.{tag}.1,dataset-uno-{tag},D.1,Dataset uno,c_d612:D.{tag}.SERIE,serie-padre-{tag},Serie padre,2
c_d612:D.{tag}.4,dataset-quattro-{tag},D.4,Quattro,c_d612:D.{tag}.SERIE,serie-padre-{tag},Serie padre,2
""",
        encoding="utf-8",
    )
    return annuario, serie


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_backfill_mapping_dry_run_then_apply(tmp_path, purge_after):
    tag = uuid.uuid4().hex[:8]
    annuario, serie = _csv(tmp_path, tag)
    uno = factories.Dataset(
        name=f"dataset-uno-{tag}",
        extras=[
            {"key": "identifier", "value": f"c_d612:D.{tag}.1"},
            {"key": "separatore", "value": ";"},
        ],
    )
    due = factories.Dataset(
        name=f"dataset-due-{tag}",
        extras=[
            {"key": "identifier", "value": f"c_d612:D.{tag}.2"},
            {"key": "capitolo", "value": "Popolazione"},
        ],
    )
    tre = factories.Dataset(
        name=f"dataset-tre-{tag}",
        extras=[
            {"key": "identifier", "value": f"c_d612:D.{tag}.3"},
            {"key": "capitolo", "value": "Prezzi"},
        ],
    )
    quattro = factories.Dataset(
        name=f"dataset-quattro-{tag}",
        extras=[{"key": "identifier", "value": f"c_d612:D.{tag}.4"}],
    )
    purge_after.extend([uno["id"], due["id"], tre["id"], quattro["id"]])
    runner = CliRunner()

    dry = runner.invoke(backfill_mapping, ["--annuario", str(annuario), "--serie", str(serie)])
    assert dry.exit_code == 0, dry.output
    assert "Da aggiornare: 2" in dry.output
    assert "già allineati: 1" in dry.output
    assert "conflitti: 1" in dry.output
    assert "mancanti: 1" in dry.output
    assert "da decidere: 1" in dry.output
    assert f"dataset-quattro-{tag}\tcapitolo serie Serie padre -> Popolazione" in dry.output
    # dry-run non modifica nulla
    assert _extras(uno["id"]).get("capitolo") is None
    assert _extras(uno["id"]).get("separatore") == ";"

    applied = runner.invoke(
        backfill_mapping,
        ["--annuario", str(annuario), "--serie", str(serie), "--apply"],
    )
    assert applied.exit_code == 0, applied.output
    assert "Aggiornati: 2" in applied.output
    # capitolo e serie applicati insieme senza perdere l'extra esistente
    extra_uno = _extras(uno["id"])
    assert extra_uno["capitolo"] == "Economia e lavoro"
    assert extra_uno["serie"] == "Serie padre"
    assert extra_uno["serie_identifier"] == f"c_d612:D.{tag}.SERIE"
    assert extra_uno["serie_name"] == f"serie-padre-{tag}"
    assert extra_uno["serie_titolo"] == "Serie padre"
    assert extra_uno["separatore"] == ";"
    # membro serie riceve i campi serie, ma non il capitolo ereditato
    extra_quattro = _extras(quattro["id"])
    assert extra_quattro["serie"] == "Serie padre"
    assert extra_quattro.get("capitolo") is None
    # conflitto mai sovrascritto; dataset già allineato invariato
    assert _extras(tre["id"])["capitolo"] == "Prezzi"
    assert _extras(due["id"])["capitolo"] == "Popolazione"
    assert _extras(due["id"]).get("serie") is None


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_backfill_mapping_includes_revisions(tmp_path, purge_after):
    """Il backfill vede anche i dataset con is_version_of (nascosti in catalogo)."""
    tag = uuid.uuid4().hex[:8]
    ident = f"c_d612:D.REV.{tag}"
    revision = factories.Dataset(
        name=f"dataset-revisione-{tag}",
        extras=[
            {"key": "identifier", "value": ident},
            {"key": "is_version_of", "value": f"https://example.test/dataset/{tag}"},
        ],
    )
    purge_after.append(revision["id"])
    annuario = tmp_path / "annuario-capitoli.csv"
    annuario.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
{ident},dataset-revisione-{tag},D.REV,Dataset revisione,dataset,06_Giustizia,6,Giustizia,
""",
        encoding="utf-8",
    )
    serie = tmp_path / "serie.csv"
    serie.write_text(
        """identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
""",
        encoding="utf-8",
    )
    runner = CliRunner()
    result = runner.invoke(
        backfill_mapping,
        ["--annuario", str(annuario), "--serie", str(serie), "--apply"],
    )
    assert result.exit_code == 0, result.output
    assert "Aggiornati: 1" in result.output
    assert "mancanti: 0" in result.output
    assert _extras(revision["id"])["capitolo"] == "Giustizia"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_backfill_mapping_apply_uses_real_extras_from_package_show(
    tmp_path, purge_after, monkeypatch
):
    """Il patch non riusa gli extras appiattiti di package_search."""
    from ckanext.opendata_firenze_theme.helpers import backfill_sources

    tag = uuid.uuid4().hex[:8]
    ident = f"c_d612:D.PATCH.{tag}"
    pkg = factories.Dataset(
        name=f"dataset-patch-{tag}",
        extras=[{"key": "identifier", "value": ident}],
    )
    purge_after.append(pkg["id"])
    annuario = tmp_path / "annuario-capitoli.csv"
    annuario.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
{ident},dataset-patch-{tag},D.PATCH,Dataset patch,dataset,06_Giustizia,6,Giustizia,
""",
        encoding="utf-8",
    )
    serie = tmp_path / "serie.csv"
    serie.write_text(
        """identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
""",
        encoding="utf-8",
    )
    # Simula il risultato di package_search, che mette negli extras anche i
    # campi dello schema (qui `name`): il patch deve usare package_show.
    fake_search = {
        "id": pkg["id"],
        "name": pkg["name"],
        "extras": [
            {"key": "identifier", "value": ident},
            {"key": "name", "value": pkg["name"]},
        ],
    }
    monkeypatch.setattr(backfill_sources, "all_packages", lambda context: [fake_search])
    result = CliRunner().invoke(
        backfill_mapping,
        ["--annuario", str(annuario), "--serie", str(serie), "--apply"],
    )
    assert result.exit_code == 0, result.output
    assert "Aggiornati: 1" in result.output
    assert "errori: 0" in result.output
    assert _extras(pkg["id"])["capitolo"] == "Giustizia"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_backfill_mapping_rechecks_conflicts_before_apply(tmp_path, purge_after, monkeypatch):
    """Un conflitto emerso tra search e apply non viene sovrascritto."""
    from ckanext.opendata_firenze_theme.helpers import backfill_sources

    tag = uuid.uuid4().hex[:8]
    ident = f"c_d612:D.STALE.{tag}"
    pkg = factories.Dataset(
        name=f"dataset-stale-{tag}",
        extras=[
            {"key": "identifier", "value": ident},
            {"key": "capitolo", "value": "Prezzi"},
        ],
    )
    purge_after.append(pkg["id"])
    annuario = tmp_path / "annuario-capitoli.csv"
    annuario.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
{ident},dataset-stale-{tag},D.STALE,Dataset stale,dataset,06_Giustizia,6,Giustizia,
""",
        encoding="utf-8",
    )
    serie = tmp_path / "serie.csv"
    serie.write_text(
        """identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
""",
        encoding="utf-8",
    )
    # Snapshot di ricerca senza capitolo: l'apply deve rileggere package_show
    # e accorgersi del conflitto invece di sovrascrivere.
    fake_search = {
        "id": pkg["id"],
        "name": pkg["name"],
        "extras": [{"key": "identifier", "value": ident}],
    }
    monkeypatch.setattr(backfill_sources, "all_packages", lambda context: [fake_search])
    result = CliRunner().invoke(
        backfill_mapping,
        ["--annuario", str(annuario), "--serie", str(serie), "--apply"],
    )
    assert result.exit_code == 0, result.output
    assert "conflitti: 1" in result.output
    assert "Aggiornati: 0" in result.output
    assert _extras(pkg["id"])["capitolo"] == "Prezzi"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_backfill_mapping_emits_conflicts_before_write_error(tmp_path, purge_after, monkeypatch):
    """I conflitti restano visibili anche se la scrittura fallisce."""
    from ckanext.opendata_firenze_theme.helpers import mapping

    tag = uuid.uuid4().hex[:8]
    ident = f"c_d612:D.CONFLICT.{tag}"
    pkg = factories.Dataset(
        name=f"dataset-conflitto-{tag}",
        extras=[
            {"key": "identifier", "value": ident},
            {"key": "capitolo", "value": "Prezzi"},
        ],
    )
    purge_after.append(pkg["id"])
    annuario = tmp_path / "annuario-capitoli.csv"
    annuario.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
{ident},dataset-conflitto-{tag},D.CONFLICT,Dataset conflitto,dataset,06_Giustizia,6,Giustizia,
""",
        encoding="utf-8",
    )
    serie = tmp_path / "serie.csv"
    serie.write_text(
        f"""identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
{ident},dataset-conflitto-{tag},D.CONFLICT,Dataset conflitto,c_d612:D.SERIE,serie-padre,Serie padre,1
""",
        encoding="utf-8",
    )

    def fail_write(extras, changes):
        raise RuntimeError("scrittura rotta")

    monkeypatch.setattr(mapping, "update_extras", fail_write)
    result = CliRunner().invoke(
        backfill_mapping,
        ["--annuario", str(annuario), "--serie", str(serie), "--apply"],
    )
    assert result.exit_code == 0, result.output
    assert "conflitto\tdataset-conflitto-" in result.output
    assert "Prezzi" in result.output
    assert "Errore su dataset-conflitto-" in result.output
    assert "conflitti: 1" in result.output
    assert "errori: 1" in result.output
