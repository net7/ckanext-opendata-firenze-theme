"""Dati dei blocchi della home raccolti dal render-plan (`helpers.home_blocks`)."""

import re
from pathlib import Path
from unittest import mock

import pytest

PLUGIN = "opendata_firenze_theme"
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def _payloads(blocks):
    return {block["id"]: block["data"] for block in blocks}


def test_every_block_has_a_builder():
    """Un blocco senza dati romperebbe la home: il test lo blocca prima."""
    from ckanext.opendata_firenze_theme.helpers import home_blocks

    assert all(callable(block.get("builder")) for block in home_blocks.BLOCKS)


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_sections_payload_for_every_block(with_plugins, with_request_context):
    """Chiavi e limiti di ogni blocco: un payload sbagliato svuota la sezione."""
    from ckanext.opendata_firenze_theme.helpers import home, home_blocks

    viewed = {"cards": [{"name": "v"}], "period_label": "periodo"}
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=""),
        mock.patch.object(home, "odf_dataset_count", return_value=7),
        mock.patch.object(home, "odf_home_kpis", return_value=["kpi"]) as kpi,
        mock.patch.object(home, "odf_featured_datasets", return_value=["f"]) as featured,
        mock.patch.object(home, "odf_latest_datasets", return_value=["l"]) as latest,
        mock.patch.object(home, "odf_themes_visible", return_value=["t"]) as themes,
        mock.patch.object(home, "odf_lod_datasets", return_value=["o"]) as lod,
        mock.patch.object(
            home_blocks.most_viewed, "odf_most_viewed_block", return_value=viewed
        ) as viewed_block,
        mock.patch.object(home, "odf_news", return_value=["n"]) as news,
    ):
        got = _payloads(home_blocks.odf_home_render_plan())

    assert got["hero"] == {"count": 7}
    assert got["kpi"] == {"kpis": ["kpi"]}
    assert got["featured"] == {"datasets": ["f"], "facts": {}}
    assert got["latest"] == {"datasets": ["l"], "facts": {}}
    assert got["themes"] == {"themes": ["t"]}
    assert got["lod"] == {"datasets": ["o"], "facts": {}}
    assert got["most_viewed"] == viewed
    assert got["news"] == {"news": ["n"]}
    kpi.assert_called_once_with(total=7)
    featured.assert_called_once_with(7)
    latest.assert_called_once_with(6)
    lod.assert_called_once_with(6)
    viewed_block.assert_called_once_with(limit=4, period="year", facts_cache=mock.ANY)
    news.assert_called_once_with(3)
    themes.assert_called_once_with()


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_most_viewed_period_comes_from_block(with_plugins, with_request_context):
    from ckanext.opendata_firenze_theme.helpers import home_blocks

    raw = '[{"id": "most_viewed", "period": "week"}]'
    viewed = {"cards": [{"name": "v"}], "period_label": "settimana"}
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=raw),
        mock.patch.object(
            home_blocks.most_viewed, "odf_most_viewed_block", return_value=viewed
        ) as viewed_block,
    ):
        got = _payloads(home_blocks.odf_home_render_plan())

    assert got["most_viewed"] == viewed
    assert viewed_block.call_args.kwargs["limit"] == 4
    assert viewed_block.call_args.kwargs["period"] == "week"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_sections_cover_active_blocks_in_order(with_plugins):
    from ckanext.opendata_firenze_theme.helpers import home, home_blocks

    raw = '[{"id": "latest"}, {"id": "news"}]'
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=raw),
        mock.patch.object(home, "odf_latest_datasets", return_value=["a"]) as latest,
        mock.patch.object(home, "odf_news", return_value=["n"]) as news,
    ):
        blocks = home_blocks.odf_home_render_plan()

    assert [block["id"] for block in blocks] == ["latest", "news"]
    got = _payloads(blocks)
    assert got["latest"] == {"datasets": ["a"], "facts": {}}
    assert got["news"] == {"news": ["n"]}
    latest.assert_called_once_with(6)
    news.assert_called_once_with(3)


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_facts_are_shared_between_blocks(with_plugins):
    """Un dataset in due blocchi calcola i fatti una volta per render."""
    from ckanext.opendata_firenze_theme.helpers import dataset, home, home_blocks

    pkg = {"id": "a"}
    calls = []
    raw = '[{"id": "latest"}, {"id": "lod"}]'
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=raw),
        mock.patch.object(
            dataset,
            "odf_dataset_facts",
            side_effect=lambda item: calls.append(item["id"]) or {"id": item["id"]},
        ),
        mock.patch.object(home, "odf_latest_datasets", return_value=[pkg]),
        mock.patch.object(home, "odf_lod_datasets", return_value=[pkg]),
    ):
        got = _payloads(home_blocks.odf_home_render_plan())

    assert calls == ["a"]
    assert got["latest"]["facts"]["a"] is got["lod"]["facts"]["a"]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_sections_share_the_catalog_count(with_plugins):
    """Hero e KPI usano lo stesso conteggio: una sola `package_search`."""
    from ckanext.opendata_firenze_theme.helpers import home, home_blocks

    kpis = [{"value": "10"}]
    raw = '[{"id": "hero"}, {"id": "kpi"}]'
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=raw),
        mock.patch.object(home, "odf_dataset_count", return_value=10) as count,
        mock.patch.object(home, "odf_home_kpis", return_value=kpis) as kpi,
    ):
        got = _payloads(home_blocks.odf_home_render_plan())

    count.assert_called_once()
    kpi.assert_called_once_with(total=10)
    assert got["hero"] == {"count": 10}
    assert got["kpi"] == {"kpis": kpis}


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_sections_skip_inactive_blocks(with_plugins):
    """Un blocco disattivato non deve fare query."""
    from ckanext.opendata_firenze_theme.helpers import home, home_blocks

    raw = '[{"id": "hero"}]'
    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=raw),
        mock.patch.object(home, "odf_news") as news,
        mock.patch.object(home_blocks.most_viewed, "odf_most_viewed_block") as viewed,
        mock.patch.object(home, "odf_dataset_count", return_value=3),
    ):
        got = _payloads(home_blocks.odf_home_render_plan())

    assert got == {"hero": {"count": 3}}
    news.assert_not_called()
    viewed.assert_not_called()


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_block_templates_use_collector_payload(with_plugins):
    """Il join builder → template: ogni chiave letta esiste nel payload."""
    from ckanext.opendata_firenze_theme.helpers import home, home_blocks

    with (
        mock.patch.object(home_blocks, "_raw_value", return_value=""),
        mock.patch.object(home, "odf_dataset_count", return_value=0),
        mock.patch.object(home, "odf_home_kpis", return_value=[]),
        mock.patch.object(home, "odf_featured_datasets", return_value=[]),
        mock.patch.object(home, "odf_latest_datasets", return_value=[]),
        mock.patch.object(home, "odf_themes_visible", return_value=[]),
        mock.patch.object(home, "odf_lod_datasets", return_value=[]),
        mock.patch.object(
            home_blocks.most_viewed,
            "odf_most_viewed_block",
            return_value={"cards": [], "period_label": ""},
        ),
        mock.patch.object(home, "odf_news", return_value=[]),
    ):
        payloads = _payloads(home_blocks.odf_home_render_plan())

    for block in home_blocks.BLOCKS:
        source = (TEMPLATES / block["template"]).read_text()
        used = set(re.findall(r"block_data\.([a-z_]+)", source))
        assert used <= set(payloads[block["id"]]), block["id"]
