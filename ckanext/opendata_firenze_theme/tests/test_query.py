"""Query per intento e policy di visibilità del catalogo (`helpers.query`)."""

import pytest

PLUGIN = "opendata_firenze_theme"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_hide_revisions_adds_filter(with_plugins):
    """La ricerca normale esclude le revisioni, mantenendo gli altri filtri."""
    from ckanext.opendata_firenze_theme.helpers import query

    params = {"q": "aria", "fq": "capacity:public"}
    assert query.hide_revisions(params) == {
        "q": "aria",
        "fq": "capacity:public -extras_is_version_of:[* TO *]",
    }
    # un fq già presente come lista viene appiattito, non perso
    assert query.hide_revisions({"fq": ["a:1", "b:2"]})["fq"] == (
        "a:1 b:2 -extras_is_version_of:[* TO *]"
    )


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_hide_revisions_bypass_when_explicit(with_plugins):
    """Chi cerca esplicitamente `is_version_of` deve vedere le revisioni."""
    from ckanext.opendata_firenze_theme.helpers import query

    explicit = {"fq": 'extras_is_version_of:"https://example.test/dataset/x"'}
    assert query.hide_revisions(dict(explicit)) == explicit
    # anche una query libera che nomina il campo non viene filtrata
    assert query.hide_revisions({"q": "extras_is_version_of:y"}) == {"q": "extras_is_version_of:y"}


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_include_revisions_is_explicit_policy(with_plugins):
    """L'inclusione delle revisioni viaggia come opzione di query, non come fq."""
    from ckanext.opendata_firenze_theme.helpers import query

    params = query.include_revisions({"fq": "capacity:public"})
    assert query.INCLUDE_REVISIONS in params
    assert query.hide_revisions(params) == {"fq": "capacity:public"}
    assert query.INCLUDE_REVISIONS not in params


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_dataset_facets_use_publisher_for_chi_pubblica(with_plugins, with_request_context):
    """Le faccette del tema stanno subito dopo l'editore DCAT "Chi pubblica"."""
    from ckanext.opendata_firenze_theme.helpers import query

    got = query.dataset_facets({"theme": "Temi", "organization": "Organizzazioni", "tags": "Tags"})
    assert list(got) == [
        "theme",
        "organization",
        "publisher_name",
        "odf_features",
        "odf_series",
        "tags",
    ]
    assert got["publisher_name"] == "Chi pubblica"
    assert got["odf_features"] == "Caratteristiche"
    assert got["odf_series"] == "Serie"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_dataset_facets_without_anchor(with_plugins, with_request_context):
    """Senza la faccetta di ancoraggio i gruppi del tema ci sono comunque."""
    from ckanext.opendata_firenze_theme.helpers import query

    got = query.dataset_facets({"tags": "Tags"})
    assert list(got) == ["tags", "publisher_name", "odf_features", "odf_series"]
    assert got["publisher_name"] == "Chi pubblica"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_query_strings(with_plugins):
    """Forma delle query: un solo posto per i nomi dei campi Solr."""
    from ckanext.opendata_firenze_theme.helpers import query

    assert query.features(query.GEO) == "odf_features:geo"
    assert query.features(query.LOD) == "odf_features:lod"
    assert query.features(query.HVD) == "odf_features:hvd"
    assert query.series_member("Open Firenze") == 'extras_serie:"Open Firenze"'
    assert query.series_any() == "extras_serie:[* TO *]"
    assert query.revision("https://x/dataset/a") == 'extras_is_version_of:"https://x/dataset/a"'
    assert query.chapter("Popolazione") == 'extras_capitolo:"Popolazione"'
    assert query.chapter_any() == "extras_capitolo:[* TO *]"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_facet_table_is_the_single_source(with_plugins):
    """Ordine, etichette e valori derivano dalla stessa tabella."""
    from ckanext.opendata_firenze_theme.helpers import query

    assert set(query.FACET_ORDER) == {facet["name"] for facet in query.FACET_TABLE}
    assert len(query.FACET_ORDER) == len(query.FACET_TABLE)
    assert set(query.feature_labels()) == {
        query.GEO,
        query.ALPHANUMERIC,
        query.HVD,
        query.LOD,
    }
    assert query.FACET_ORDER.index(query.FEATURES) < query.FACET_ORDER.index(query.SERIES)
    assert query.FACET_ANCHOR == query.PUBLISHER
    assert query.FACET_LABELS[query.PUBLISHER] == "Chi pubblica"
    assert "organization" not in query.FACET_ORDER


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_hidden_facets(with_plugins):
    """Serie, Parole chiave e licenze risorse non si mostrano in catalogo."""
    from ckanext.opendata_firenze_theme.helpers import query

    assert query.hidden_facet(query.SERIES)
    assert query.hidden_facet("tags")
    assert query.hidden_facet("organization")
    assert query.hidden_facet("resource_license_it")
    assert query.hidden_facet("resource_license_en")
    assert not query.hidden_facet(query.PUBLISHER)
    assert not query.hidden_facet(query.RES_FORMAT)
    assert not query.hidden_facet(query.FEATURES)


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_facet_label_for_dynamic_families(with_plugins, with_request_context):
    """Le licenze delle risorse hanno un'etichetta italiana, non il nome tecnico."""
    from ckanext.opendata_firenze_theme.helpers import query

    assert query.facet_label("resource_license_it") == "Licenza della risorsa"
    assert query.facet_label("resource_license_en") == "Licenza della risorsa"
    assert query.facet_label("tags") == "Parole chiave"
    assert query.facet_label("sconosciuta", "Fallback") == "Fallback"
