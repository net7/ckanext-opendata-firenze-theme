"""Comandi di manutenzione del tema."""

import copy

import click
from ckan import model
from ckan.lib.datapreview import get_view_plugin
from ckan.plugins import toolkit

from ckanext.opendata_firenze_theme.helpers import (
    _common,
    agents,
    backfill,
    mapping,
    resource,
    separator,
)
from ckanext.opendata_firenze_theme.helpers.backfill import Entry, Outcome
from ckanext.opendata_firenze_theme.helpers.map import GENERIC_MAP_VIEW_TYPES


def _duplicate_map_views(resource_id=None):
    """Viste generiche da rimuovere: stessa risorsa con un `geojson_view`.

    La specializzazione evita di crearle sulle risorse nuove (patch a
    ckanext-geoview), ma quelle gia' in DB restano: questo comando le elenca e,
    con `--delete`, elimina quelle auto-create.
    """
    query = model.Session.query(model.ResourceView.resource_id).filter(
        model.ResourceView.view_type == "geojson_view"
    )
    if resource_id:
        query = query.filter(model.ResourceView.resource_id == resource_id)
    resource_ids = [row[0] for row in query.distinct()]
    if not resource_ids:
        return []
    duplicates = model.Session.query(model.ResourceView).filter(
        model.ResourceView.resource_id.in_(resource_ids)
    )
    if resource_id:
        duplicates = duplicates.filter(model.ResourceView.resource_id == resource_id)
    return (
        duplicates.filter(model.ResourceView.view_type.in_(GENERIC_MAP_VIEW_TYPES))
        .order_by(model.ResourceView.resource_id, model.ResourceView.id)
        .all()
    )


def _is_auto_view(view):
    """True se la vista sembra creata automaticamente, senza personalizzazioni."""
    if view.description not in (None, ""):
        return False
    if view.config not in (None, {}):
        return False
    plugin = get_view_plugin(view.view_type)
    if plugin is None:
        return False
    default_title = plugin.info().get("default_title")
    return bool(default_title) and view.title == default_title


@click.command("odf-cleanup-map-views")
@click.option(
    "--delete",
    "delete_",
    is_flag=True,
    help="Elimina le viste auto-create (default: dry-run).",
)
@click.option(
    "--all",
    "delete_all",
    is_flag=True,
    help="Elimina anche le viste personalizzate (implica --delete).",
)
@click.option(
    "--resource-id",
    "resource_id",
    help="Limita il controllo/cleanup a una singola risorsa.",
)
def cleanup_map_views(delete_, delete_all, resource_id):
    """Elimina i geo_view/geoview duplicati sulle risorse con geojson_view.

    Senza flag fa dry-run. `--delete` rimuove solo le viste con titolo,
    descrizione e config di default; `--all` rimuove anche quelle
    personalizzate, quindi va usato come intervento esplicito.
    """
    if get_view_plugin("geojson_view") is None:
        raise click.ClickException(
            "geojson_view non e' abilitato: non elimino le viste generiche, "
            "la risorsa resterebbe senza mappa."
        )

    views = _duplicate_map_views(resource_id)
    if not views:
        click.echo("Nessuna vista mappa duplicata.")
        return

    auto_ids = {view.id for view in views if _is_auto_view(view)}
    for view in views:
        kind = "auto" if view.id in auto_ids else "personalizzata"
        click.echo(f"{view.resource_id}\t{view.view_type}\t{view.id}\t{kind}\t{view.title or ''}")

    if not delete_ and not delete_all:
        click.echo(
            f"{len(views)} viste duplicate; --delete elimina le "
            f"{len(auto_ids)} auto-create, --all anche le personalizzate."
        )
        return

    to_delete = views if delete_all else [view for view in views if view.id in auto_ids]
    delete_view = toolkit.get_action("resource_view_delete")
    for view in to_delete:
        delete_view({"ignore_auth": True}, {"id": view.id})

    skipped = len(views) - len(to_delete)
    if skipped:
        click.echo(f"{skipped} viste personalizzate lasciate (usa --all).")
    click.echo(f"Eliminate {len(to_delete)} viste duplicate.")


def _extra_value(pkg, key):
    return separator.normalize(_common.pkg_field(pkg, key))


def _candidates(context, dataset):
    """Package da esaminare: uno solo, oppure quelli con la frase in descrizione."""
    show = toolkit.get_action("package_show")
    if dataset:
        try:
            yield show(context, {"id": dataset})
        except toolkit.ObjectNotFound as exc:
            raise click.ClickException(f"Dataset non trovato: {dataset}") from exc
        return
    query = (
        model.Session.query(model.Package).filter_by(state="active").order_by(model.Package.name)
    )
    for pkg in query:
        if not separator.from_notes(pkg.notes):
            yield None
            continue
        try:
            yield show(context, {"id": pkg.id})
        except toolkit.ObjectNotFound:
            yield None


def _separator_entries(context, dataset):
    """Planner del backfill separatori: solo dati, nessuna scrittura."""
    for pkg in _candidates(context, dataset):
        if pkg is None:
            yield Entry("", "no_note")
            continue
        name = pkg.get("name") or pkg.get("id")
        sep = separator.from_notes(pkg.get("notes"))
        if not sep:
            yield Entry(name, "no_note")
            continue
        if _extra_value(pkg, "separatore"):
            yield Entry(name, "present")
            continue
        yield Entry(
            name,
            "change",
            payload=(pkg, sep),
            dry_line=f"{name}\t{sep}",
        )


def _separator_summary(counts, apply_):
    verb = "Aggiornati" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già presenti: {counts.get('present', 0)}; "
        f"senza nota: {counts.get('no_note', 0)}; errori: {counts.get('error', 0)}."
    )


@click.command("odf-extract-separators")
@click.option(
    "--apply",
    "apply_",
    is_flag=True,
    help="Scrive l'extra (default: dry-run).",
)
@click.option(
    "--dataset",
    "dataset",
    help="Limita a un dataset (nome o id).",
)
@click.option(
    "--limit",
    type=int,
    default=0,
    help="Limita il numero di dataset aggiornati (0 = tutti).",
)
def extract_separators(apply_, dataset, limit):
    """Estrae il separatore CSV dalla descrizione e lo salva in `extras.separatore`.

    Il post-processing dell'harvest lo fa già per i dataset nuovi/aggiornati
    (package_create/package_update); questo comando serve per il backfill dei
    dataset già in catalogo. Senza `--apply` è un dry-run.
    """
    context = {"ignore_auth": True}
    patch = toolkit.get_action("package_patch")

    def apply_entry(entry):
        pkg, _sep = entry.payload
        data = {"notes": pkg.get("notes"), "extras": pkg.get("extras") or []}
        separator.ensure_extra(data, create=True)
        patch(context, {"id": pkg["id"], "extras": data["extras"]})
        return Outcome("change")

    backfill.execute(
        _separator_entries(context, dataset),
        apply=apply_,
        limit=limit,
        apply_entry=apply_entry,
        echo=click.echo,
        error_echo=lambda message: click.echo(message, err=True),
        summary=_separator_summary,
    )


def _package_candidates(context, dataset):
    """Package da esaminare: uno solo, oppure tutti gli attivi."""
    show = toolkit.get_action("package_show")
    if dataset:
        try:
            yield show(context, {"id": dataset})
        except toolkit.ObjectNotFound as exc:
            raise click.ClickException(f"Dataset non trovato: {dataset}") from exc
        return
    query = (
        model.Session.query(model.Package.id).filter_by(state="active").order_by(model.Package.name)
    )
    for (pkg_id,) in query:
        try:
            yield show(context, {"id": pkg_id})
        except toolkit.ObjectNotFound:
            yield None


def _agent_entries(context, dataset):
    """Planner del backfill agenti."""
    keys = ("notes", "author", "maintainer", "holder_name", "publisher_name", "creator")
    for pkg in _package_candidates(context, dataset):
        if pkg is None:
            yield Entry("", "error")
            continue
        name = pkg.get("name") or pkg.get("id")
        before = {key: pkg.get(key) for key in keys}
        extras_before = copy.deepcopy(pkg.get("extras"))
        agents.normalize_package(pkg)

        data = {"id": pkg["id"]}
        for key in keys:
            if pkg.get(key) != before[key]:
                data[key] = pkg.get(key)
        if pkg.get("extras") != extras_before:
            data["extras"] = pkg.get("extras")

        if len(data) == 1:
            yield Entry(name, "clean")
            continue
        changed_keys = ",".join(sorted(set(data) - {"id"}))
        yield Entry(
            name,
            "change",
            payload=data,
            dry_line=f"{name}\t{changed_keys}",
        )


def _agent_summary(counts, apply_):
    verb = "Aggiornati" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già puliti: {counts.get('clean', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )


@click.command("odf-normalize-agents")
@click.option(
    "--apply",
    "apply_",
    is_flag=True,
    help="Scrive le modifiche (default: dry-run).",
)
@click.option(
    "--dataset",
    "dataset",
    help="Limita a un dataset (nome o id).",
)
@click.option(
    "--limit",
    type=int,
    default=0,
    help="Limita il numero di dataset aggiornati (0 = tutti).",
)
def normalize_agents(apply_, dataset, limit):
    """Toglie "Comune di Firenze - " dai nomi di ente (backfill).

    Il post-processing dell'harvest lo fa già per i dataset nuovi/aggiornati
    (package_create/package_update); questo comando serve per i dataset già in
    catalogo. Senza `--apply` è un dry-run.
    """
    context = {"ignore_auth": True}
    patch = toolkit.get_action("package_patch")

    def apply_entry(entry):
        patch(context, entry.payload)
        return Outcome("change")

    backfill.execute(
        _agent_entries(context, dataset),
        apply=apply_,
        limit=limit,
        apply_entry=apply_entry,
        echo=click.echo,
        error_echo=lambda message: click.echo(message, err=True),
        summary=_agent_summary,
    )


def _resource_name_entries(context, dataset):
    """Planner del backfill nomi risorse."""
    query = model.Session.query(model.Resource).filter_by(state="active")
    if dataset:
        pkg = model.Package.get(dataset)
        if pkg is None:
            raise click.ClickException(f"Dataset non trovato: {dataset}")
        query = query.filter(model.Resource.package_id == pkg.id)
    query = query.order_by(model.Resource.package_id, model.Resource.position)

    for res in query:
        before = {"name": res.name, "format": res.format}
        data = dict(before)
        if not resource.odf_normalize_resource(data):
            yield Entry(res.id, "clean")
            continue
        changed = {key: value for key, value in data.items() if value != before[key]}
        yield Entry(
            res.id,
            "change",
            payload={"id": res.id, **changed},
            dry_line=f"{res.id}\t{','.join(sorted(changed))}",
        )


def _resource_name_summary(counts, apply_):
    verb = "Aggiornate" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già pulite: {counts.get('clean', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )


@click.command("odf-normalize-resource-names")
@click.option(
    "--apply",
    "apply_",
    is_flag=True,
    help="Scrive le modifiche (default: dry-run).",
)
@click.option(
    "--dataset",
    "dataset",
    help="Limita a un dataset (nome o id).",
)
@click.option(
    "--limit",
    type=int,
    default=0,
    help="Limita il numero di risorse aggiornate (0 = tutte).",
)
def normalize_resource_names(apply_, dataset, limit):
    """Toglie "(Formato dei dati: X)" dai nomi delle risorse (backfill).

    Il post-processing dell'harvest lo fa già per i package nuovi/aggiornati
    (package_create/package_update); questo comando serve per le risorse già
    in catalogo. Il formato esplicito resta la fonte di verità: dal suffisso
    viene ricavato solo se `format` è vuoto. Senza `--apply` è un dry-run.
    """
    context = {"ignore_auth": True}
    patch = toolkit.get_action("resource_patch")

    def apply_entry(entry):
        patch(context, entry.payload)
        return Outcome("change")

    backfill.execute(
        _resource_name_entries(context, dataset),
        apply=apply_,
        limit=limit,
        apply_entry=apply_entry,
        echo=click.echo,
        error_echo=lambda message: click.echo(message, err=True),
        summary=_resource_name_summary,
    )


def _all_packages(context, rows=1000):
    """Package attivi (con extras) via package_search paginato.

    Include anche le revisioni temporali: il plugin del tema le nasconde dal
    catalogo con `hide_revisions`, che lascia passare il filtro solo quando il
    campo `extras_is_version_of` compare esplicitamente nella query. Il backfill
    deve vederle per non classificarle come mancanti.
    """
    search = toolkit.get_action("package_search")
    packages = []
    start = 0
    while True:
        data = search(
            context,
            {
                "q": "*:*",
                "fq": "*:* OR extras_is_version_of:*",
                "rows": rows,
                "start": start,
                "include_private": True,
                "include_drafts": True,
            },
        )
        batch = data.get("results") or []
        packages.extend(batch)
        start += len(batch)
        if len(batch) < rows:
            break
    return packages


def _package_index(packages):
    """identifier -> package; restituisce anche gli identifier duplicati."""
    index = {}
    duplicates = set()
    for pkg in packages:
        identifier = _common.pkg_field(pkg, "identifier")
        identifier = str(identifier or "").strip()
        if not identifier:
            continue
        if identifier in index:
            duplicates.add(identifier)
            index.pop(identifier, None)
            continue
        if identifier not in duplicates:
            index[identifier] = pkg
    return index, duplicates


def _mapping_conflict_lines(name, conflicts):
    return "\n".join(
        f"conflitto\t{name}\t{key}\t{old_value!r} != {proposed!r}"
        for key, (old_value, proposed) in conflicts.items()
    )


def _mapping_plan(mapping_data, index, duplicates, existing_by_identifier):
    """Planner del backfill mapping: ritorna (entries, tail)."""
    entries = []
    for identifier, desired in mapping_data["fields"].items():
        if identifier in duplicates:
            entries.append(Entry(identifier, "ambiguous", message=f"ambiguo\t{identifier}"))
            continue
        pkg = index.get(identifier)
        if pkg is None:
            staging_name = (
                mapping_data["chapters"].get(identifier, {})
                or mapping_data["series_members"].get(identifier, {})
            ).get("staging_name", "")
            entries.append(
                Entry(
                    identifier,
                    "missing",
                    message=f"mancante\t{identifier}\t{staging_name}",
                )
            )
            continue
        name = pkg.get("name") or identifier
        changes, conflicts = mapping.compute_changes(existing_by_identifier[identifier], desired)
        message = _mapping_conflict_lines(name, conflicts)
        if changes:
            status = "change"
            extra = ("conflict",) if conflicts else ()
            dry_line = f"{name}\t{','.join(changes)}"
        elif conflicts:
            status, extra, dry_line = "conflict", (), ""
        else:
            status, extra, dry_line = "clean", (), ""
        entries.append(
            Entry(
                name,
                status,
                payload={"pkg": pkg, "desired": desired},
                message=message,
                dry_line=dry_line,
                recheck=True,
                extra_statuses=extra,
            )
        )

    tail = []
    for _identifier, info in mapping.series_chapter_candidates(
        mapping_data, existing_by_identifier
    ).items():
        tail.append(
            Entry(
                info["staging_name"],
                "review",
                message=(
                    f"da_decidere\t{info['staging_name']}\t"
                    f"capitolo serie {info['serie_titolo']} -> {info['capitolo']}"
                ),
            )
        )
    return entries, tail


def _mapping_summary(counts, apply_):
    verb = "Aggiornati" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già allineati: {counts.get('clean', 0)}; "
        f"conflitti: {counts.get('conflict', 0)}; mancanti: {counts.get('missing', 0)}; "
        f"ambigui: {counts.get('ambiguous', 0)}; da decidere: {counts.get('review', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )


@click.command("odf-backfill-mapping")
@click.option(
    "--annuario",
    "annuario_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False),
    help="CSV annuario-capitoli.csv (dataset -> capitolo).",
)
@click.option(
    "--serie",
    "serie_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False),
    help="CSV serie.csv (membro -> serie).",
)
@click.option(
    "--apply",
    "apply_",
    is_flag=True,
    help="Scrive gli extras (default: dry-run).",
)
@click.option(
    "--limit",
    type=int,
    default=0,
    help="Limita il numero di dataset aggiornati (0 = tutti).",
)
def backfill_mapping(annuario_path, serie_path, apply_, limit):
    """Backfill di capitolo Annuario e serie dai CSV di abbinamento.

    L'abbinamento usa l'`identifier` del package (non il nome). Scrive solo i
    campi mancanti o già uguali; i valori diversi vengono segnalati come
    conflitto e mai sovrascritti. I membri delle serie Annuario senza capitolo
    vengono solo segnalati per la decisione manuale. Senza `--apply` è dry-run.
    """
    try:
        mapping_data = mapping.load_mapping(annuario_path, serie_path)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    context = {"ignore_auth": True}
    packages = _all_packages(context)
    index, duplicates = _package_index(packages)
    existing_by_identifier = {
        identifier: _common._pkg_extras(pkg) for identifier, pkg in index.items()
    }
    entries, tail = _mapping_plan(mapping_data, index, duplicates, existing_by_identifier)

    patch = toolkit.get_action("package_patch")
    show = toolkit.get_action("package_show")

    def apply_entry(entry):
        pkg = entry.payload["pkg"]
        desired = entry.payload["desired"]
        name = entry.key
        # Rileggere il package ricalcola i conflitti sullo stato corrente, non
        # su uno snapshot della ricerca potenzialmente vecchio. package_show
        # restituisce anche gli extras veri (senza i campi schema appiattiti).
        current = show(context, {"id": pkg["id"]})
        existing = _common._pkg_extras(current)
        changes, conflicts = mapping.compute_changes(existing, desired)
        message = _mapping_conflict_lines(name, conflicts)
        if not changes:
            if conflicts:
                return Outcome("conflict", message=message)
            return Outcome("clean")
        new_extras = mapping.update_extras(current.get("extras") or [], changes)
        patch(context, {"id": pkg["id"], "extras": new_extras})
        return Outcome(
            "change",
            message=message,
            extra_statuses=("conflict",) if conflicts else (),
        )

    backfill.execute(
        entries,
        apply=apply_,
        limit=limit,
        apply_entry=apply_entry,
        echo=click.echo,
        error_echo=lambda message: click.echo(message, err=True),
        summary=_mapping_summary,
        tail=tail,
    )
