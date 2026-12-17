"""Mapping automatico capitoli Annuario e serie dai CSV di abbinamento.

I CSV prodotti dal portale attuale (METAREPO -> staging) usano l'`identifier`
del package come chiave di abbinamento; qui vivono lettura, validazione e
calcolo del piano di aggiornamento degli extras, senza chiamate CKAN. Il
comando `ckan odf-backfill-mapping` usa questo module e applica il piano in
modalità dry-run di default.

Regole di sicurezza:
- il capitolo deve essere uno dei 13 valori canonici dell'Annuario;
- i campi serie vengono scritti con il titolo in `serie` (letto dal tema,
  ADR 0012) e con i tre campi D07 `serie_identifier`/`serie_name`/`serie_titolo`;
- un valore già presente ma diverso è un conflitto: non viene mai sovrascritto;
- i membri delle serie Annuario senza capitolo sono solo segnalati, non
  aggiornati automaticamente (decisione ancora aperta).
"""

import csv
from collections import OrderedDict
from pathlib import Path

from . import _common
from .backfill import Entry
from .constants import ANNUARIO_CHAPTERS

CHAPTER_FIELD = "capitolo"
SERIES_IDENTIFIER_FIELD = "serie_identifier"
SERIES_NAME_FIELD = "serie_name"
SERIES_TITLE_FIELD = "serie_titolo"
SERIES_LABEL_FIELD = "serie"
SERIES_FIELDS = (
    SERIES_IDENTIFIER_FIELD,
    SERIES_NAME_FIELD,
    SERIES_TITLE_FIELD,
    SERIES_LABEL_FIELD,
)


def _read_csv(path, required):
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in required if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: colonne mancanti: {', '.join(sorted(missing))}")
        return list(reader)


def _clean(value):
    return str(value or "").strip()


def load_mapping(annuario_path, serie_path):
    """Legge i CSV e ritorna i campi desiderati per ogni identifier.

    Ritorna un dict:
    - `fields`: identifier -> {campo_extra: valore_desiderato};
    - `chapters`: identifier -> {staging_name, capitolo} (solo dataset Annuario);
    - `series_members`: identifier -> riga serie normalizzata;
    - `series_parents`: identifier padre serie -> capitolo Annuario.
    """
    chapters = OrderedDict()
    series_parents = OrderedDict()
    for row in _read_csv(
        annuario_path,
        {"identifier", "staging_name", "tipo", "capitolo"},
    ):
        identifier = _clean(row.get("identifier"))
        if not identifier:
            raise ValueError(f"{annuario_path}: riga senza identifier")
        chapter = _clean(row.get("capitolo"))
        if chapter not in ANNUARIO_CHAPTERS:
            raise ValueError(f"{annuario_path}: capitolo non valido per {identifier}: {chapter!r}")
        kind = _clean(row.get("tipo")).lower()
        if kind == "serie":
            series_parents[identifier] = chapter
        elif kind == "dataset":
            chapters[identifier] = {
                "staging_name": _clean(row.get("staging_name")),
                "capitolo": chapter,
            }
        else:
            raise ValueError(f"{annuario_path}: tipo non riconosciuto per {identifier}: {kind!r}")

    series_members = OrderedDict()
    for row in _read_csv(
        serie_path,
        {
            "identifier",
            "staging_name",
            "serie_identifier",
            "serie_name",
            "serie_titolo",
        },
    ):
        identifier = _clean(row.get("identifier"))
        if not identifier:
            raise ValueError(f"{serie_path}: riga senza identifier")
        parent = _clean(row.get("serie_identifier"))
        name = _clean(row.get("serie_name"))
        title = _clean(row.get("serie_titolo"))
        if not parent or not name or not title:
            raise ValueError(f"{serie_path}: metadati serie incompleti per {identifier}")
        series_members[identifier] = {
            "staging_name": _clean(row.get("staging_name")),
            "serie_identifier": parent,
            "serie_name": name,
            "serie_titolo": title,
        }

    fields = OrderedDict()
    for identifier, info in chapters.items():
        fields.setdefault(identifier, {})[CHAPTER_FIELD] = info["capitolo"]
    for identifier, info in series_members.items():
        fields.setdefault(identifier, {}).update(
            {
                SERIES_IDENTIFIER_FIELD: info["serie_identifier"],
                SERIES_NAME_FIELD: info["serie_name"],
                SERIES_TITLE_FIELD: info["serie_titolo"],
                SERIES_LABEL_FIELD: info["serie_titolo"],
            }
        )
    return {
        "fields": fields,
        "chapters": chapters,
        "series_members": series_members,
        "series_parents": series_parents,
    }


def _lookup(extras, key):
    """Valore di un extra con confronto case-insensitive sulla chiave."""
    return _common.extras_lookup(extras, key)


def compute_changes(existing_extras, desired):
    """Confronta extras esistenti e desiderati senza sovrascrivere conflitti."""
    changes = OrderedDict()
    conflicts = {}
    for key, desired_value in desired.items():
        current = _lookup(existing_extras or {}, key)
        if current is None or _clean(current) == "":
            changes[key] = desired_value
            continue
        if _clean(current) == _clean(desired_value):
            continue
        conflicts[key] = (current, desired_value)
    return changes, conflicts


def update_extras(extras, changes):
    """Applica i cambi a una lista extras preservando gli altri campi."""
    if isinstance(extras, dict):
        data = [{"key": key, "value": value} for key, value in extras.items()]
    else:
        data = [dict(item) for item in (extras or []) if isinstance(item, dict)]
    for key, value in changes.items():
        _common.set_extra(data, key, value, create=True)
    return data


def series_chapter_candidates(mapping_data, existing_by_identifier):
    """Membri di serie Annuario senza capitolo, da decidere (non applicati).

    Un membro è candidato se il padre serie è nell'Annuario, il membro non ha
    una riga Annuario propria e il package su staging non ha ancora `capitolo`.
    """
    candidates = OrderedDict()
    for identifier, info in mapping_data["series_members"].items():
        parent = info["serie_identifier"]
        if parent not in mapping_data["series_parents"]:
            continue
        if identifier in mapping_data["chapters"]:
            continue
        existing = existing_by_identifier.get(identifier)
        if existing is None:
            continue
        if _clean(_lookup(existing, CHAPTER_FIELD)):
            continue
        candidates[identifier] = {
            "staging_name": info["staging_name"],
            "serie_titolo": info["serie_titolo"],
            "capitolo": mapping_data["series_parents"][parent],
        }
    return candidates


def conflict_lines(name, conflicts):
    """Righe `conflitto ...` per i campi in conflitto."""
    return "\n".join(
        f"conflitto\t{name}\t{key}\t{old_value!r} != {proposed!r}"
        for key, (old_value, proposed) in conflicts.items()
    )


def package_index(packages):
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


def plan_backfill(mapping_data, index, duplicates, existing_by_identifier):
    """Piano del backfill mapping: ritorna `(entries, tail)`.

    Le `entries` sono le righe da esaminare/applicare; la `tail` raccoglie i
    membri serie senza capitolo da segnalare per la decisione manuale.
    """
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
        changes, conflicts = compute_changes(existing_by_identifier[identifier], desired)
        message = conflict_lines(name, conflicts)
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
    for _identifier, info in series_chapter_candidates(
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


def backfill_summary(counts, apply_):
    verb = "Aggiornati" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già allineati: {counts.get('clean', 0)}; "
        f"conflitti: {counts.get('conflict', 0)}; mancanti: {counts.get('missing', 0)}; "
        f"ambigui: {counts.get('ambiguous', 0)}; da decidere: {counts.get('review', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )
