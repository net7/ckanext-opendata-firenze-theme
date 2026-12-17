"""Adapter CKAN per i backfill: selezione candidati e scrittura semplice."""

import click
from ckan import model
from ckan.plugins import toolkit

from . import query, separator
from .backfill import Outcome


def _show_package(context, dataset):
    show = toolkit.get_action("package_show")
    try:
        return show(context, {"id": dataset})
    except toolkit.ObjectNotFound as exc:
        raise click.ClickException(f"Dataset non trovato: {dataset}") from exc


def separator_candidates(context, dataset=None):
    """Package da esaminare per il separatore: uno o quelli con la nota."""
    show = toolkit.get_action("package_show")
    if dataset:
        yield _show_package(context, dataset)
        return
    rows = model.Session.query(model.Package).filter_by(state="active").order_by(model.Package.name)
    for pkg in rows:
        if not separator.from_notes(pkg.notes):
            yield None
            continue
        try:
            yield show(context, {"id": pkg.id})
        except toolkit.ObjectNotFound:
            yield None


def package_candidates(context, dataset=None):
    """Package da esaminare per gli agenti: uno o tutti gli attivi."""
    show = toolkit.get_action("package_show")
    if dataset:
        yield _show_package(context, dataset)
        return
    rows = (
        model.Session.query(model.Package.id).filter_by(state="active").order_by(model.Package.name)
    )
    for (pkg_id,) in rows:
        try:
            yield show(context, {"id": pkg_id})
        except toolkit.ObjectNotFound:
            yield None


def resource_candidates(dataset=None):
    """Risorse attive da esaminare: tutte o quelle di un dataset."""
    rows = model.Session.query(model.Resource).filter_by(state="active")
    if dataset:
        pkg = model.Package.get(dataset)
        if pkg is None:
            raise click.ClickException(f"Dataset non trovato: {dataset}")
        rows = rows.filter(model.Resource.package_id == pkg.id)
    return rows.order_by(model.Resource.package_id, model.Resource.position)


def all_packages(context, rows=1000):
    """Package attivi via package_search paginato, revisioni incluse.

    L'inclusione delle revisioni è una policy esplicita di `query`, non una
    stringa Solr replicata qui: il filtro di visibilità del catalogo non
    tocca questa ricerca.
    """
    search = toolkit.get_action("package_search")
    packages = []
    start = 0
    while True:
        params = query.include_revisions(
            {
                "q": "*:*",
                "rows": rows,
                "start": start,
                "include_private": True,
                "include_drafts": True,
            }
        )
        data = search(context, params)
        batch = data.get("results") or []
        packages.extend(batch)
        start += len(batch)
        if len(batch) < rows:
            break
    return packages


def apply_patch(context, action_name):
    """Adapter di scrittura per gli apply semplici: `Entry.payload` -> patch."""
    patch = toolkit.get_action(action_name)

    def apply_entry(entry):
        patch(context, entry.payload)
        return Outcome("change")

    return apply_entry
