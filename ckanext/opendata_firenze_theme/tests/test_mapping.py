"""Logica pura del mapping Annuario/serie (senza CKAN)."""

from ckanext.opendata_firenze_theme.helpers import mapping


def _write(path, text):
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def test_load_mapping_and_series_chapter_candidates(tmp_path):
    annuario = _write(
        tmp_path / "annuario.csv",
        """identifier,staging_name,metarepo_name,titolo,tipo,tag_capitolo,capitolo_n,capitolo,nota
c_d612:D.1,dataset-uno,D.1,Dataset uno,dataset,01_Ambiente_e_territorio,1,Ambiente e territorio,
c_d612:D.2,dataset-due,D.2,Serie padre,serie,02_Popolazione,2,Popolazione,serie: non presente
""",
    )
    serie = _write(
        tmp_path / "serie.csv",
        """identifier,staging_name,metarepo_name,titolo,serie_identifier,serie_name,serie_titolo,serie_n_membri
c_d612:D.1,dataset-uno,D.1,Dataset uno,c_d612:D.2,serie-padre,Serie padre,2
c_d612:D.4,dataset-quattro,D.4,Quattro,c_d612:D.2,serie-padre,Serie padre,2
""",
    )
    data = mapping.load_mapping(annuario, serie)
    assert list(data["fields"]) == ["c_d612:D.1", "c_d612:D.4"]
    assert data["fields"]["c_d612:D.1"] == {
        "capitolo": "Ambiente e territorio",
        "serie_identifier": "c_d612:D.2",
        "serie_name": "serie-padre",
        "serie_titolo": "Serie padre",
        "serie": "Serie padre",
    }
    assert data["series_parents"] == {"c_d612:D.2": "Popolazione"}
    # Il membro senza capitolo proprio ha come candidato quello del padre serie
    candidates = mapping.series_chapter_candidates(
        data,
        {
            "c_d612:D.1": {},
            "c_d612:D.4": {"serie": "Serie padre"},
        },
    )
    assert candidates == {
        "c_d612:D.4": {
            "staging_name": "dataset-quattro",
            "serie_titolo": "Serie padre",
            "capitolo": "Popolazione",
        }
    }
    # Se il membro ha già il capitolo non è più da decidere
    assert (
        mapping.series_chapter_candidates(data, {"c_d612:D.4": {"capitolo": "Popolazione"}}) == {}
    )


def test_load_mapping_rejects_unknown_chapter(tmp_path):
    annuario = _write(
        tmp_path / "annuario.csv",
        """identifier,staging_name,tipo,capitolo
c_d612:D.1,x,dataset,Capitolo inesistente
""",
    )
    serie = _write(
        tmp_path / "serie.csv",
        """identifier,staging_name,serie_identifier,serie_name,serie_titolo
""",
    )
    try:
        mapping.load_mapping(annuario, serie)
    except ValueError as exc:
        assert "capitolo non valido" in str(exc)
    else:
        raise AssertionError("capitolo sconosciuto non rilevato")


def test_compute_changes_and_update_extras_do_not_overwrite_conflicts():
    existing = {"Capitolo": "Popolazione", "serie": "Altro", "altro": "x"}
    changes, conflicts = mapping.compute_changes(
        existing,
        {
            "capitolo": "Popolazione",  # uguale (chiave case-insensitive)
            "serie_identifier": "c_d612:D.1",
            "serie": "Serie nuova",
        },
    )
    assert changes == {"serie_identifier": "c_d612:D.1"}
    assert conflicts == {"serie": ("Altro", "Serie nuova")}

    updated = mapping.update_extras(
        [
            {"key": "Capitolo", "value": "Popolazione"},
            {"key": "altro", "value": "x"},
        ],
        {"capitolo": "Ambiente e territorio", "serie": "Serie nuova"},
    )
    assert updated == [
        {"key": "Capitolo", "value": "Ambiente e territorio"},
        {"key": "altro", "value": "x"},
        {"key": "serie", "value": "Serie nuova"},
    ]
