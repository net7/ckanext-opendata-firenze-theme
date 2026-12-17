"""Module "I più consultati": periodo, sorgente iniettabile, blocco e fallback."""

from unittest import mock

import pytest

PLUGIN = "opendata_firenze_theme"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_period_normalization_and_label(with_plugins):
    from ckanext.opendata_firenze_theme.helpers import most_viewed

    assert most_viewed.normalize_period("week") == "week"
    assert most_viewed.normalize_period("bogus") == "year"
    assert most_viewed.period_label("month") == "Ultimo mese"
    assert most_viewed.period_label("bogus") == "Ultimi 12 mesi"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_block_uses_injected_source_and_explicit_views(with_plugins, with_request_context):
    """La sorgente si inietta e il conteggio arriva esplicito al card model."""
    from ckanext.opendata_firenze_theme.helpers import most_viewed

    pkg = {"id": "a", "name": "a", "title": "Dataset A"}
    calls = []

    def source(period, limit):
        calls.append((period, limit))
        return [("a", 7)]

    with mock.patch.object(most_viewed._common, "_search", return_value={"results": [pkg]}):
        model = most_viewed.odf_most_viewed_block(
            limit=4, period="week", source=source, facts_cache={}
        )

    assert calls == [("week", 20)]
    assert model["period_label"] == "Ultima settimana"
    assert model["cards"][0]["views"] == 7
    assert model["cards"][0]["views_text"] == "7 visualizzazioni"
    assert "views_period" not in pkg


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_block_falls_back_without_mutating_and_without_label(with_plugins, with_request_context):
    """Tracking assente: recenti con conteggio esplicito 0 e niente etichetta."""
    from ckanext.opendata_firenze_theme.helpers import most_viewed

    recent = {"id": "recent", "name": "recent", "title": "Recente"}

    with mock.patch.object(most_viewed._common, "_search", return_value={"results": [recent]}):
        model = most_viewed.odf_most_viewed_block(
            limit=4, source=lambda period, limit: None, facts_cache={}
        )

    assert model["period_label"] == ""
    card = model["cards"][0]
    assert card["name"] == "recent"
    assert card["views"] == 0
    assert card["views_text"] == ""
    assert "views_period" not in recent


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_block_hides_without_views(with_plugins, with_request_context):
    from ckanext.opendata_firenze_theme.helpers import most_viewed

    model = most_viewed.odf_most_viewed_block(
        limit=4, period="today", source=lambda period, limit: [], facts_cache={}
    )
    assert model == {"cards": [], "period_label": "Oggi"}


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_block_reuses_facts_cache(with_plugins, with_request_context):
    from ckanext.opendata_firenze_theme.helpers import dataset, most_viewed

    pkg = {"id": "a", "name": "a", "title": "Dataset A"}
    cache = {}
    calls = []

    with (
        mock.patch.object(
            dataset,
            "odf_dataset_facts",
            side_effect=lambda item: calls.append(item["id"]) or {"theme": "TRAN"},
        ),
        mock.patch.object(most_viewed._common, "_search", return_value={"results": [pkg]}),
    ):
        most_viewed.odf_most_viewed_block(
            limit=1,
            source=lambda period, limit: [("a", 3)],
            facts_cache=cache,
        )

    assert calls == ["a"]
    assert "a" in cache
