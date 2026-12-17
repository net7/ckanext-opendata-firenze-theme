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
    if key in extras:
        return extras[key]
    target = str(key).lower()
    for name, value in extras.items():
        if str(name).lower() == target:
            return value
    return None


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
        target = str(key).lower()
        found = None
        for item in data:
            if str(item.get("key") or "").lower() == target:
                found = item
                break
        if found is None:
            data.append({"key": key, "value": value})
        else:
            found["value"] = value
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
