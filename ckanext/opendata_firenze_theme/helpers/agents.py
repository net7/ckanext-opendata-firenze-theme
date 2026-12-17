"""Nomi degli enti: rimozione del prefisso ridondante "Comune di Firenze - ".

I metadati harvested dalle fonti del Comune scrivono il nome dell'ente come
"Comune di Firenze - Direzione Cultura". Il portale è del Comune, quindi il
prefisso è ridondante quando il valore nomina già una direzione/ufficio: va
tolto dai campi che contengono un ente, non dai titoli.

Nelle descrizioni la frase compare in prosa ("Fonte: Comune di Firenze -
Direzione Cultura", "Elaborazioni del Comune di Firenze - Ufficio di
Statistica"): qui si toccano solo le attribuzioni note, per non rompere frasi
come "Beneficiario: Comune di Firenze - Asse V PIUSS".

Il modulo è l'unico punto che conosce prefisso, campi e regole sulle
descrizioni: lo usano il post-processing (package_create/package_update) e il
comando di backfill (`ckan odf-normalize-agents`). Vedi ADR 0016.
"""

import copy
import json
import re

from . import _common
from .backfill import Entry

PREFIX = "Comune di Firenze - "

# Campi stringa che contengono il nome di un ente (in cima al package o negli
# extras, a seconda della forma del dict).
TEXT_FIELDS = ("author", "maintainer", "holder_name", "publisher_name")

# Forma unica del record agente DCAT per ruolo: nome localizzato, identificatore
# e ruolo (`publisher`/`creator`). Normalizzazione, extra leggibili e «Chi
# pubblica» leggono tutti questa descrizione.
AGENT_ROLES = {
    "publisher": {
        "role": "publisher",
        "name_key": "publisher_name",
        "identifier_key": "publisher_identifier",
    },
    "creator": {
        "role": "creator",
        "name_key": "creator_name",
        "identifier_key": "creator_identifier",
    },
}

# Extras che contengono una lista di agenti con nome localizzato:
# extra -> chiave che contiene {"it": ..., "en": ...}.
JSON_FIELDS = {role: spec["name_key"] for role, spec in AGENT_ROLES.items()}

# Unità organizzative che possono seguire il prefisso. "Asse" (es. "Asse V
# PIUSS") è escluso di proposito: non è un ente e togliere il prefisso
# cambierebbe il senso della frase.
_UNIT = r"(?:Direzione|Ufficio|Anagrafe|Comparto)"
_NOTE_RE = re.compile(
    r"(?P<pre>Fonte:\s|del\s|nel\s)Comune di Firenze - (?P<unit>" + _UNIT + r")\b"
)

# Preposizione articolata corretta dopo il taglio del prefisso.
_ARTICLES = {
    ("del", "Direzione"): "della Direzione",
    ("del", "Ufficio"): "dell'Ufficio",
    ("del", "Anagrafe"): "dell'Anagrafe",
    ("del", "Comparto"): "del Comparto",
    ("nel", "Direzione"): "nella Direzione",
    ("nel", "Ufficio"): "nell'Ufficio",
    ("nel", "Anagrafe"): "nell'Anagrafe",
    ("nel", "Comparto"): "nel Comparto",
}


def strip_prefix(value):
    """Nome dell'ente senza il prefisso; invariato se non lo ha."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    # Il nome può arrivare con doppi spazi ("Direzione Generale -  Servizio"):
    # dopo il taglio li normalizziamo, così le due varianti non restano distinte.
    return " ".join(value[len(PREFIX) :].split())


def normalize_notes(notes):
    """Toglie il prefisso dalle attribuzioni nella descrizione.

    Gestisce solo le forme presenti in catalogo e sicure da riscrivere;
    "Fonte: Comune di Firenze - Asse V PIUSS" resta intatto.
    """
    if not isinstance(notes, str):
        return notes

    def _replace(match):
        pre, unit = match.group("pre").strip(), match.group("unit")
        if pre == "Fonte:":
            return f"Fonte: {unit}"
        return _ARTICLES.get((pre, unit), f"{pre} {unit}")

    return _NOTE_RE.sub(_replace, notes)


def _parse_json(value):
    """Valore JSON già decodificato, oppure None se non è un agente."""
    if isinstance(value, (list, dict)):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text.startswith(("{", "[")):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def localized_name(value):
    """Nome da una forma localizzata {"it": ..., "en": ...} o stringa."""
    if isinstance(value, dict):
        return value.get("it") or value.get("en") or next(iter(value.values()), "")
    if isinstance(value, str):
        return value
    return ""


def agent_record(agent, role):
    """Record normalizzato di un agente DCAT per il ruolo dato.

    Ritorna `{role, name, identifier, label}` oppure None se l'elemento non
    dichiara un nome. `label` è la forma leggibile `nome (identificatore)`.
    """
    spec = AGENT_ROLES.get(role)
    if not spec or not isinstance(agent, dict):
        return None
    name = localized_name(agent.get(spec["name_key"]))
    if not name:
        return None
    identifier = agent.get(spec["identifier_key"]) or ""
    label = f"{name} ({identifier})" if identifier else name
    return {
        "role": spec["role"],
        "name": name,
        "identifier": str(identifier),
        "label": label,
        "raw": agent,
    }


def agent_records(value, role):
    """Lista di record agente da un extra JSON (stringa, lista o dict)."""
    parsed = _parse_json(value)
    if parsed is None:
        return []
    items = parsed if isinstance(parsed, list) else [parsed]
    records = []
    for item in items:
        record = agent_record(item, role)
        if record:
            records.append(record)
    return records


def agent_display(value, role):
    """Testo leggibile di un extra agente: `nome (id); nome2`."""
    return "; ".join(record["label"] for record in agent_records(value, role))


def package_agent_name(pkg, role):
    """Nome dell'agente di un package, con la precedenza di ADR 0016.

    Per il publisher vince il campo `publisher_name`; solo se manca si legge
    l'extra JSON `publisher` (stessa forma agente). Non si ricade mai
    sull'`author`, che può essere un ente terzo.
    """
    spec = AGENT_ROLES.get(role)
    if not spec or not isinstance(pkg, dict):
        return ""
    value = _common.pkg_field(pkg, spec["name_key"])
    name = localized_name(value).strip() if value else ""
    if name:
        return name
    records = agent_records(_common.pkg_field(pkg, role), role)
    return records[0]["name"] if records else ""


_MISSING = object()


def _get_field(data_dict, key):
    """Valore del campo nella forma in cui si trova (extras o cima)."""
    extras = data_dict.get("extras")
    if isinstance(extras, (dict, list)):
        value = _common.extras_lookup(extras, key, _MISSING)
        if value is not _MISSING:
            return value
    return data_dict.get(key)


def _set_field(data_dict, key, value):
    """Scrive il campo dove esiste già; altrimenti in cima al package."""
    extras = data_dict.get("extras")
    if isinstance(extras, (dict, list)):
        if _common.set_extra(extras, key, value, create=False) is not None:
            return
    data_dict[key] = value


def _normalize_names(node, name_key):
    """Normalizza i nomi dentro un agente JSON; True se qualcosa è cambiato."""
    changed = False
    if isinstance(node, list):
        for item in node:
            changed = _normalize_names(item, name_key) or changed
    elif isinstance(node, dict):
        for key, value in node.items():
            # dcatapit rifiuta `creator_identifier: null` / `publisher_identifier:
            # null`; i metadati harvestati a volte hanno null invece di ''.
            if key.endswith("_identifier") and value is None:
                node[key] = ""
                changed = True
                continue
            if key != name_key:
                if isinstance(value, (list, dict)):
                    changed = _normalize_names(value, name_key) or changed
                continue
            if isinstance(value, str):
                new = strip_prefix(value)
                if new != value:
                    node[key] = new
                    changed = True
            elif isinstance(value, dict):
                for lang, name in value.items():
                    if isinstance(name, str):
                        new = strip_prefix(name)
                        if new != name:
                            value[lang] = new
                            changed = True
    return changed


def _normalize_json(value, name_key):
    """Riscrive il JSON dell'extra solo se contiene il prefisso."""
    if isinstance(value, (list, dict)):
        if not _normalize_names(value, name_key):
            return value
        return json.dumps(value, ensure_ascii=False)
    if not isinstance(value, str):
        return value
    try:
        data = json.loads(value)
    except ValueError:
        return value
    if not _normalize_names(data, name_key):
        return value
    return json.dumps(data, ensure_ascii=False)


def normalize_package(data_dict):
    """Normalizza in place i campi ente e le attribuzioni nella descrizione."""
    if not isinstance(data_dict, dict):
        return data_dict

    for key in TEXT_FIELDS:
        value = _get_field(data_dict, key)
        new = strip_prefix(value)
        if new != value:
            _set_field(data_dict, key, new)

    for key, name_key in JSON_FIELDS.items():
        value = _get_field(data_dict, key)
        new = _normalize_json(value, name_key)
        if new != value:
            _set_field(data_dict, key, new)

    notes = data_dict.get("notes")
    new_notes = normalize_notes(notes)
    if new_notes != notes:
        data_dict["notes"] = new_notes

    return data_dict


_BACKFILL_FIELDS = (
    "notes",
    "author",
    "maintainer",
    "holder_name",
    "publisher_name",
    "creator",
)


def plan_backfill(packages):
    """Piano del backfill agenti: `Entry` pronti per il runner."""
    for pkg in packages:
        if pkg is None:
            yield Entry("", "error")
            continue
        name = pkg.get("name") or pkg.get("id")
        before = {key: pkg.get(key) for key in _BACKFILL_FIELDS}
        extras_before = copy.deepcopy(pkg.get("extras"))
        normalize_package(pkg)

        data = {"id": pkg["id"]}
        for key in _BACKFILL_FIELDS:
            if pkg.get(key) != before[key]:
                data[key] = pkg.get(key)
        if pkg.get("extras") != extras_before:
            data["extras"] = pkg.get("extras")

        if len(data) == 1:
            yield Entry(name, "clean")
            continue
        changed_keys = ",".join(sorted(set(data) - {"id"}))
        yield Entry(name, "change", payload=data, dry_line=f"{name}\t{changed_keys}")


def backfill_summary(counts, apply_):
    verb = "Aggiornati" if apply_ else "Da aggiornare"
    return (
        f"{verb}: {counts.get('change', 0)}; già puliti: {counts.get('clean', 0)}; "
        f"errori: {counts.get('error', 0)}."
    )
