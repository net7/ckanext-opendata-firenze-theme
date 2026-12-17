"""Rendering del catalogo e helper del tema per i package."""

import re
import uuid

import pytest
from ckan.tests import factories

PLUGIN = "opendata_firenze_theme"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_renders(app):
    response = app.get("/dataset")
    assert response.status_code == 200
    body = response.body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    assert "rtt-catalog" in body
    assert "rtt-facets" in body
    assert "Catalogo" in body


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_csv_filter_prioritizes_format_and_overflow(app):
    """Il filtro res_format passa dalla pagina alla card: CSV in testa e +N.

    L'ordine degli altri formati per i risultati di ricerca arriva da Solr
    (`res_format` è multivalore): il test verifica il primo chip, il limite a
    tre e l'insieme dei formati finiti in `+N`, non l'ordine interno.
    """
    token = uuid.uuid4().hex
    title_text = f"Formati multipli {token}"
    dataset = factories.Dataset(
        title=title_text,
        resources=[
            {"format": fmt, "url": f"http://example.com/{fmt.lower()}"}
            for fmt in ("WMS", "SHP", "GeoJSON", "GML", "CSV")
        ],
    )
    response = app.get(f"/dataset?q={token}&res_format=CSV")
    assert response.status_code == 200
    body = response.body.decode("utf-8") if isinstance(response.body, bytes) else response.body

    title_id = f"dcard-title-{dataset['id']}"
    position = body.find(title_id)
    assert position != -1, "card del dataset non trovata"
    next_card = body.find('class="rtt-dcard-wrap"', position + len(title_id))
    card = body[position:next_card] if next_card != -1 else body[position:]
    chips = re.findall(
        r'class="rtt-format-chip rtt-format-chip--(?:geo|neutral)"[^>]*>([^<]+)<', card
    )
    assert len(chips) == 3, "la card mostra al massimo 3 formati"
    assert chips[0] == "CSV", "il formato filtrato deve essere il primo"

    hidden_title = re.search(r'title="Altri formati: ([^"]+)"', card)
    assert hidden_title, "manca il chip +N"
    hidden = {item.strip() for item in hidden_title.group(1).split(",")}
    assert hidden == {"WMS", "SHP", "GeoJSON", "GML", "CSV"} - set(chips)
    assert f"+{len(hidden)}" in card


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_no_results(app):
    response = app.get("/dataset?q=zzzznonesistedataset")
    assert response.status_code == 200
    body = response.body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    # lo stato vuoto (noresults.jsx): titolo con la query, azioni (svuota la
    # ricerca quando c'è una q, "chiedi un dato mancante" sempre)
    assert "rtt-noresults" in body
    assert "Nessun dataset per" in body
    assert "Svuota la ricerca" in body
    assert "Chiedi un dato mancante" in body
    # niente suggerimenti sotto il messaggio di "nessun risultato"
    assert "I dataset più richiesti" not in body
    assert "rtt-noresults__top" not in body


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_active_filters_resolve_labels_without_facets(with_plugins, app):
    """Anche senza faccette i chip attivi risolvono frequency, feature e tema."""
    from ckanext.opendata_firenze_theme import helpers

    with app.flask_app.test_request_context(
        "/dataset?frequency=MONTHLY&dcat_theme=TRAN&odf_features=geo"
    ):
        chips = helpers.odf_active_filters()
    by_name = {chip["name"]: chip for chip in chips}
    assert by_name["frequency"]["label"] == "Aggiornamento"
    assert by_name["frequency"]["display"] == "mensile"
    assert by_name["dcat_theme"]["display"] == "Trasporti"
    assert by_name["odf_features"]["display"] == "Geodati"
    assert all(chip["remove_href"] for chip in chips)


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_no_results_shows_active_filters(app):
    """Con filtri attivi e zero risultati compaiono i chip dei filtri rimovibili."""
    response = app.get("/dataset?dcat_theme=TRAN&res_format=ZZZ")
    assert response.status_code == 200
    body = response.body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    assert "Nessun dataset con questi filtri" in body
    assert "rtt-noresults__filters" in body
    assert "Temi: Trasporti" in body  # dcat_theme=TRAN -> etichetta del tema
    assert "Formato dei file: ZZZ" in body
    assert "Azzera i filtri" in body


def test_package_theme_helper():
    from ckanext.opendata_firenze_theme import helpers

    base = "http://publications.europa.eu/resource/authority/data-theme/"
    assert helpers.odf_package_theme({}) is None
    assert helpers.odf_package_theme({"theme": base + "ENVI"}) == "ENVI"
    assert (
        helpers.odf_package_theme({"extras": [{"key": "theme", "value": f'["{base}TRAN"]'}]})
        == "TRAN"
    )
    # OP_DATPRO (default dcatapit = "Other") non e' uno dei 13 temi
    assert (
        helpers.odf_package_theme({"extras": [{"key": "theme", "value": f'["{base}OP_DATPRO"]'}]})
        is None
    )
    # dcatapit espone il campo con la MAIUSCOLA nelle pagine for_view (`Theme`)
    assert (
        helpers.odf_package_theme({"extras": [{"key": "Theme", "value": f'["{base}ENVI"]'}]})
        == "ENVI"
    )
    # fallback sulla forma grezza `themes_aggregate`
    aggr = {
        "extras": [{"key": "themes_aggregate", "value": '[{"theme": "SOCI", "subthemes": []}]'}]
    }
    assert helpers.odf_package_theme(aggr) == "SOCI"
    # extras come dict
    assert helpers.odf_package_theme({"extras": {"Theme": f'["{base}TRAN"]'}}) == "TRAN"
    # package_search appiattisce gli extra in `extras_*`: il tema non si perde
    assert helpers.odf_package_theme({"extras_theme": f'["{base}ENVI"]'}) == "ENVI"
    # extra `theme` e campo in cima insieme: vince l'extra, come per ogni altro
    # campo letto da `_common.pkg_field`
    assert (
        helpers.odf_package_theme(
            {"theme": f"{base}AGRI", "extras": [{"key": "theme", "value": f'["{base}ENVI"]'}]}
        )
        == "ENVI"
    )


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_theme_meta_helper(with_plugins, with_request_context):
    """Il registro temi è unico: codice, label, icona e URI risolvono lo stesso tema."""
    from ckanext.opendata_firenze_theme import helpers

    assert helpers.odf_theme_meta("ENVI") == {
        "code": "ENVI",
        "label": "Ambiente",
        "icon": "tema-ambiente",
    }
    assert helpers.odf_theme_meta("Ambiente")["code"] == "ENVI"
    uri = "http://publications.europa.eu/resource/authority/data-theme/TRAN"
    assert helpers.odf_theme_meta(uri)["code"] == "TRAN"
    assert helpers.odf_theme_meta("OP_DATPRO") is None
    assert helpers.odf_theme_meta("") is None


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_facets_active_and_sort(with_plugins, app):
    """Con un filtro in URL il gruppo mostra il chip attivo + "Azzera tutto"."""
    from flask import render_template_string

    facets = {
        "res_format": {
            "title": "res_format",
            "items": [
                {"name": "CSV", "display_name": "CSV", "count": 3},
                {"name": "SHP", "display_name": "SHP", "count": 1},
            ],
        }
    }
    from ckanext.opendata_firenze_theme import helpers

    src = "{% include 'snippets/opendata_firenze_theme/catalog/facets.html' %}"
    with app.flask_app.test_request_context("/dataset?res_format=CSV"):
        model = helpers.odf_catalog_facets(facets, q="", sort_by_selected="")
        html = render_template_string(src, facets=model)
    assert "Formato dei file" in html
    assert "rtt-facets__chip" in html
    assert "rtt-facets__clear" in html
    assert "rtt-sort" in html
    # Il reset della faccetta e' "Azzera", non un link "Tutti" duplicato.
    assert "Tutti" not in html
    assert "Azzera" in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_format_facet_shows_all_values(with_plugins, with_request_context):
    """Il formato mostra tutti i valori, non solo i primi 10 per conteggio."""
    from ckanext.opendata_firenze_theme import helpers

    names = [
        "CSV",
        "PDF",
        "XLS",
        "WMS",
        "SHP",
        "KML",
        "XLSX",
        "GeoJSON",
        "ZIP",
        "HTML",
        "URL",
        "RDF",
    ]
    items = [
        {"name": name, "display_name": name, "count": count} for count, name in enumerate(names, 1)
    ]
    facets = {"res_format": {"title": "res_format", "items": items}}
    groups = helpers.odf_facet_groups(facets)["groups"]
    entries = [group for group in groups if group["name"] == "res_format"][0]["entries"]
    assert len(entries) == len(names)
    assert "RDF" in [entry["name"] for entry in entries]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_format_facet_renders_all_values(with_plugins, app):
    """Il template del facet formato riceve e rende anche i valori oltre il 10."""
    from flask import render_template_string

    names = [
        "CSV",
        "PDF",
        "XLS",
        "WMS",
        "SHP",
        "KML",
        "XLSX",
        "GeoJSON",
        "ZIP",
        "HTML",
        "URL",
        "RDF",
    ]
    facets = {
        "res_format": {
            "title": "res_format",
            "items": [
                {"name": name, "display_name": name, "count": count}
                for count, name in enumerate(names, 1)
            ],
        }
    }
    from ckanext.opendata_firenze_theme import helpers

    src = "{% include 'snippets/opendata_firenze_theme/catalog/facets.html' %}"
    with app.flask_app.test_request_context("/dataset"):
        model = helpers.odf_catalog_facets(facets, q="", sort_by_selected="")
        html = render_template_string(src, facets=model)
    assert "Formato dei file" in html
    assert ">RDF<" in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_facets_dedupe_labels(with_plugins, app):
    """`theme` e `dcat_theme` hanno la stessa etichetta: un solo gruppo."""
    from flask import render_template_string

    items = [{"name": "ENVI", "display_name": "Ambiente", "count": 1}]
    facets = {
        "theme": {"title": "theme", "items": items},
        "dcat_theme": {"title": "dcat_theme", "items": items},
    }
    from ckanext.opendata_firenze_theme import helpers

    src = "{% include 'snippets/opendata_firenze_theme/catalog/facets.html' %}"
    with app.flask_app.test_request_context("/dataset"):
        model = helpers.odf_catalog_facets(facets, q="", sort_by_selected="")
        html = render_template_string(src, facets=model)
    assert html.count("rtt-facet__trigger") == 1


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_facets_without_tutti_and_single_open(with_plugins, app):
    """Niente link "Tutti" duplicato di "Azzera"; i gruppi sono a singola apertura."""
    from flask import render_template_string

    src = "{% include 'snippets/opendata_firenze_theme/catalog/facets.html' %}"
    two = {
        "res_format": {
            "title": "res_format",
            "items": [
                {"name": "CSV", "display_name": "CSV", "count": 2},
                {"name": "SHP", "display_name": "SHP", "count": 1},
            ],
        }
    }
    one = {
        "publisher_name": {
            "title": "publisher_name",
            "items": [
                {"name": "Comune di Firenze", "display_name": "Comune di Firenze", "count": 1}
            ],
        }
    }
    from ckanext.opendata_firenze_theme import helpers

    with app.flask_app.test_request_context("/dataset"):
        html_two = render_template_string(
            src, facets=helpers.odf_catalog_facets(two, q="", sort_by_selected="")
        )
        html_one = render_template_string(
            src, facets=helpers.odf_catalog_facets(one, q="", sort_by_selected="")
        )
    for html in (html_two, html_one):
        head = re.search(r'<div class="rtt-facet__head">(.*?)</div>', html, re.S)
        assert head, "intestazione della faccetta mancante"
        assert "<a" not in head.group(1), "nessun link di reset nell'intestazione"
    assert 'name="rtt-facets"' in html_two


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_no_add_button_anonymous(app):
    """Il pulsante "Aggiungi dataset" non compare agli anonimi (guard check_access).

    Il caso positivo (admin) e' verificato a mano: in questo setup di test
    l'autenticazione via set_session_user/set_remember_user non attecchisce.
    """
    body = app.get("/dataset").body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    assert "rtt-catalog__add" not in body


PAGER_SRC = (
    "{% from 'snippets/opendata_firenze_theme/catalog/pager.html' import pager %}{{ pager(page) }}"
)


def _render_pager(app, current, pages, url="/dataset?q=aria"):
    import types

    from flask import render_template_string

    page = types.SimpleNamespace(page=current, page_count=pages)
    with app.flask_app.test_request_context(url):
        return render_template_string(PAGER_SRC, page=page)


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_pager_window_and_ellipsis(with_plugins, app):
    """Pagina 5 di 10: finestra 3..7, ellissi su entrambi i lati (come il mockup)."""
    html = _render_pager(app, 5, 10)
    assert 'class="rtt-pager"' in html
    assert 'aria-label="Paginazione"' in html
    assert html.count("rtt-pager__ellipsis") == 2
    for n in (3, 4, 6, 7):
        assert f'href="/dataset/?q=aria&amp;page={n}"' in html
    # la pagina corrente e' uno span, non un link
    assert 'class="rtt-pager__cell is-active" aria-current="page">5<' in html
    # prima/ultima e precedente/successiva presenti e attive
    assert html.count("is-disabled") == 0
    for label in ("Prima pagina", "Pagina precedente", "Pagina successiva", "Ultima pagina"):
        assert label in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_pager_first_page_disables_prev(with_plugins, app):
    """Pagina 1 di 10: niente ellissi iniziale, prima/precedente disattivate."""
    html = _render_pager(app, 1, 10)
    assert html.count("rtt-pager__ellipsis") == 1
    assert html.count("is-disabled") == 2
    assert 'href="/dataset/?q=aria&amp;page=5"' in html  # finestra 1..5
    assert 'href="/dataset/?q=aria&amp;page=6"' not in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_pager_single_page_hidden(with_plugins, app):
    """Con una sola pagina il paginatore non viene renderizzato."""
    assert _render_pager(app, 1, 1).strip() == ""


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_pager_reads_real_ckan_page(with_plugins, app):
    """La macro legge `page`/`page_count` dalla vera `Page` di CKAN.

    Gli altri test usano un oggetto minimo: qui si usa la classe reale, così un
    cambio di attributi in CKAN non passa inosservato (in produzione il pager
    sparirebbe o andrebbe in errore).
    """
    from ckan.lib.pagination import Page
    from flask import render_template_string

    page = Page([], page=2, items_per_page=20, item_count=50)  # 3 pagine
    with app.flask_app.test_request_context("/dataset?q=aria"):
        html = render_template_string(PAGER_SRC, page=page)
    assert 'class="rtt-pager"' in html
    assert 'aria-current="page">2<' in html  # finestra 1..3, nessuna ellissi
    assert html.count("rtt-pager__ellipsis") == 0
    assert 'href="/dataset/?q=aria&amp;page=3"' in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_hides_series_tags_and_resource_license_facets(with_plugins, with_request_context):
    """Serie, Parole chiave e licenze risorse non compaiono nella barra."""
    from ckanext.opendata_firenze_theme import helpers

    facets = {
        "odf_series": {
            "title": "odf_series",
            "items": [{"name": "S1", "display_name": "S1", "count": 2}],
        },
        "tags": {
            "title": "tags",
            "items": [{"name": "aria", "display_name": "aria", "count": 1}],
        },
        "resource_license_it": {
            "title": "resource_license_it",
            "items": [{"name": "CC-BY", "display_name": "CC-BY", "count": 1}],
        },
        "res_format": {
            "title": "res_format",
            "items": [{"name": "CSV", "display_name": "CSV", "count": 5}],
        },
    }
    groups = helpers.odf_facet_groups(facets)["groups"]
    assert [group["name"] for group in groups] == ["res_format"]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_hidden_facet_active_stays_in_applied(with_plugins, app):
    """Una faccetta nascosta ma attiva resta nei filtri attivi rimovibili."""
    from ckanext.opendata_firenze_theme import helpers

    facets = {
        "odf_series": {
            "title": "odf_series",
            "items": [{"name": "S1", "display_name": "S1", "count": 2}],
        },
        "res_format": {
            "title": "res_format",
            "items": [{"name": "CSV", "display_name": "CSV", "count": 5}],
        },
    }
    with app.flask_app.test_request_context("/dataset?odf_series=S1"):
        data = helpers.odf_facet_groups(facets)
    assert [group["name"] for group in data["groups"]] == ["res_format"]
    assert data["active"] is True
    assert data["applied"] == [
        {"name": "odf_series", "label": "Serie", "value": "S1", "display": "S1"}
    ]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_hidden_facet_active_renders_chip(with_plugins, app):
    """Il template mostra chip e "Cancella tutto" anche per la serie filtrata."""
    from flask import render_template_string

    facets = {
        "odf_series": {
            "title": "odf_series",
            "items": [{"name": "S1", "display_name": "S1", "count": 2}],
        }
    }
    from ckanext.opendata_firenze_theme import helpers

    src = "{% include 'snippets/opendata_firenze_theme/catalog/facets.html' %}"
    with app.flask_app.test_request_context("/dataset?odf_series=S1"):
        model = helpers.odf_catalog_facets(facets, q="", sort_by_selected="")
        html = render_template_string(src, facets=model)
    assert "Serie: S1" in html
    assert "rtt-facets__chip" in html
    assert "rtt-facets__clear" in html
    # La faccetta non ha il trigger nella barra.
    assert "rtt-facet__trigger" not in html


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_hidden_resource_license_chip_label(with_plugins, app):
    """Il chip di una licenza risorsa attiva usa un'etichetta italiana."""
    from ckanext.opendata_firenze_theme import helpers

    facets = {
        "resource_license_it": {
            "title": "resource_license_it",
            "items": [{"name": "CC-BY", "display_name": "CC-BY", "count": 3}],
        }
    }
    with app.flask_app.test_request_context("/dataset?resource_license_it=CC-BY"):
        data = helpers.odf_facet_groups(facets)
    assert data["applied"] == [
        {
            "name": "resource_license_it",
            "label": "Licenza della risorsa",
            "value": "CC-BY",
            "display": "CC-BY",
        }
    ]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_frequency_facet_labels(with_plugins, with_request_context):
    """La faccetta frequenza mostra le etichette italiane, non i codici EU."""
    from ckanext.opendata_firenze_theme import helpers

    facets = {
        "frequency": {
            "title": "frequency",
            "items": [
                {"name": "NOT_PLANNED", "display_name": "NOT_PLANNED", "count": 5},
                {"name": "AS_NEEDED", "display_name": "AS_NEEDED", "count": 2},
            ],
        }
    }
    groups = helpers.odf_facet_groups(facets)["groups"]
    group = [g for g in groups if g["name"] == "frequency"][0]
    assert sorted(entry["display_name"] for entry in group["entries"]) == [
        "non pianificata",
        "quando necessario",
    ]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_feature_facet_labels(with_plugins, with_request_context):
    """La faccetta `odf_features` si mostra come "Caratteristiche", con etichette italiane."""
    from ckanext.opendata_firenze_theme import helpers

    facets = {
        "odf_features": {
            "title": "odf_features",
            "items": [
                {"name": "geo", "display_name": "geo", "count": 5},
                {"name": "lod", "display_name": "lod", "count": 2},
            ],
        }
    }
    groups = helpers.odf_facet_groups(facets)["groups"]
    group = [g for g in groups if g["name"] == "odf_features"][0]
    assert group["label"] == "Caratteristiche"
    assert sorted(entry["display_name"] for entry in group["entries"]) == [
        "Geodati",
        "Linked Open Data",
    ]


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_breadcrumbs_helper(with_plugins, with_request_context):
    """Home, sezione, tema, genitore e foglia in una sola lista."""
    from ckanext.opendata_firenze_theme import helpers

    crumbs = helpers.odf_breadcrumbs("Scheda", section="catalog", theme="ENVI")
    assert [crumb["label"] for crumb in crumbs] == ["Home", "Catalogo", "Ambiente", "Scheda"]
    assert crumbs[-1] == {"label": "Scheda"}
    assert crumbs[1]["href"].startswith("/dataset")

    contact = helpers.odf_breadcrumbs("Richiesta inviata", section="contact")
    assert [crumb["label"] for crumb in contact] == ["Home", "Collaborazione", "Richiesta inviata"]
    assert contact[1]["href"] == "/contact"


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
@pytest.mark.usefixtures("with_plugins")
def test_catalog_breadcrumb_is_not_duplicated(app):
    response = app.get("/dataset")
    body = response.body.decode("utf-8") if isinstance(response.body, bytes) else response.body
    start = body.index('class="rtt-breadcrumbs"')
    nav = body[start : body.index("</nav>", start)]
    assert nav.count("Catalogo") == 1
    assert "rtt-breadcrumbs__current" in nav


@pytest.mark.ckan_config("ckan.plugins", PLUGIN)
def test_catalog_view_resolves_cards_facets_and_urls(with_plugins, app):
    """Il modello del catalogo risolve card, faccette e href senza template."""
    from ckanext.opendata_firenze_theme import helpers

    pkg = {
        "id": "p1",
        "name": "dataset-prova",
        "title": "Dataset di prova",
        "resources": [
            {"format": fmt, "url": f"http://example.com/{fmt.lower()}"}
            for fmt in ("WMS", "SHP", "GeoJSON", "GML", "CSV")
        ],
        "extras": [{"key": "serie", "value": "S1"}],
    }
    facets = {
        "res_format": {
            "title": "res_format",
            "items": [
                {"name": "CSV", "display_name": "CSV", "count": 3},
                {"name": "SHP", "display_name": "SHP", "count": 1},
            ],
        },
        "odf_series": {
            "title": "odf_series",
            "items": [{"name": "S1", "display_name": "S1", "count": 2}],
        },
    }
    with app.flask_app.test_request_context("/dataset?res_format=CSV"):
        view = helpers.odf_catalog_view([pkg], facets, q="", sort_by_selected="title_string asc")
    assert view["active_formats"] == ["CSV"]
    card = view["cards"][0]
    assert card["name"] == "dataset-prova"
    assert [f["label"] for f in card["formats"]] == ["CSV", "WMS", "SHP"]
    assert card["overflow"] == ["GeoJSON", "GML"]
    assert card["overflow_n"] == 2
    assert card["serie_badge"] is True and card["serie_n"] == 2
    assert card["href"].endswith("/dataset/dataset-prova")

    facets_model = view["facets"]
    group = facets_model["groups"][0]
    csv = [item for item in group["entries"] if item["name"] == "CSV"][0]
    assert csv["active"] is True
    assert "res_format=CSV" not in csv["href"]
    shp = [item for item in group["entries"] if item["name"] == "SHP"][0]
    assert "res_format=SHP" in shp["href"]
    assert any(chip["name"] == "res_format" for chip in facets_model["applied"])
    assert all("remove_href" in chip for chip in facets_model["applied"])
    assert facets_model["current_sort"] == "Ordine alfabetico"
    assert all(sorting["href"] for sorting in facets_model["sortings"])
    # Anche il ramo "nessun risultato" riceve i filtri con il link di rimozione.
    assert all(chip["remove_href"] for chip in view["active_filters"])
