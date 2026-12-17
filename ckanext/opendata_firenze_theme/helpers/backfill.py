"""Runner condiviso dei comandi di backfill.

I comandi di manutenzione hanno tutti lo stesso contratto: dry-run di default,
`--limit`, isolamento degli errori per elemento, contatori e riga di riepilogo.
Questo module possiede quel contratto; i planner dei singoli domini restano nei
loro module (`mapping`, `separator`, `agents`, `resource`) e forniscono una
sequenza di `Entry`. L'adapter di scrittura CKAN viene iniettato dal comando.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any


@dataclass
class Entry:
    """Un elemento del piano di backfill.

    - `status`: esito previsto in dry-run (es. `change`, `clean`, `conflict`);
    - `key`: nome/id mostrato negli errori;
    - `message`: riga sempre stampata (es. conflitto, mancante, revisione);
    - `dry_line`: riga stampata solo in dry-run quando l'esito è `change`;
    - `payload`: dati opachi per l'adapter di scrittura;
    - `recheck`: in apply l'adapter deve ricalcolare l'esito sullo stato
      corrente, non fidarsi dello snapshot della ricerca;
    - `extra_statuses`: contatori aggiuntivi (es. un cambio con conflitto);
      in apply l'adapter può aggiornarli prima di una scrittura che può fallire,
      così restano conteggiati anche se l'eccezione interrompe l'elemento.
    """

    key: str
    status: str
    payload: Any = None
    message: str = ""
    dry_line: str = ""
    recheck: bool = False
    extra_statuses: tuple[str, ...] = ()


@dataclass
class Outcome:
    """Esito restituito dall'adapter di scrittura in modalità apply."""

    status: str
    message: str = ""
    extra_statuses: tuple[str, ...] = ()


def execute(
    entries: Iterable[Entry],
    *,
    apply: bool,
    limit: int = 0,
    apply_entry: Callable[[Entry], Outcome | None] | None = None,
    echo: Callable[[str], None] = print,
    error_echo: Callable[[str], None] | None = None,
    summary: Callable[[dict[str, int], bool], str] | None = None,
    tail: Iterable[Entry] = (),
    error_prefix: str = "Errore su",
) -> dict[str, int]:
    """Esegue un piano di backfill e ritorna i contatori raccolti.

    In dry-run gli entry `change` stampano `dry_line`; in apply viene chiamato
    `apply_entry` (per gli entry `change`, oppure per tutti quelli con
    `recheck=True`, così il piano viene rivalidato sullo stato corrente).
    `tail` contiene entry di sola segnalazione (es. “da decidere”) da emettere
    anche se il limite interrompe il piano principale.
    """
    if apply and apply_entry is None:
        raise ValueError("apply_entry richiesto in modalità apply")
    if error_echo is None:
        error_echo = echo

    counts: dict[str, int] = {}

    def bump(status: str) -> None:
        counts[status] = counts.get(status, 0) + 1

    def emit(message: str) -> None:
        if message:
            echo(message)

    for entry in entries:
        if apply and entry.recheck:
            message = ""
        else:
            message = entry.message
        emit(message)
        if apply and (entry.recheck or entry.status == "change"):
            try:
                outcome = apply_entry(entry)
            except Exception as exc:  # noqa: BLE001 - un elemento rotto non ferma il backfill
                bump("error")
                for extra_status in entry.extra_statuses:
                    bump(extra_status)
                error_echo(f"{error_prefix} {entry.key}: {exc}")
                continue
            if outcome is None:
                outcome = Outcome("change")
            emit(outcome.message)
            bump(outcome.status)
            for extra_status in outcome.extra_statuses:
                bump(extra_status)
            if outcome.status == "change" and limit and counts.get("change", 0) >= limit:
                break
            continue

        bump(entry.status)
        for extra_status in entry.extra_statuses:
            bump(extra_status)
        if not apply and entry.status == "change":
            emit(entry.dry_line)
            if limit and counts.get("change", 0) >= limit:
                break

    for entry in tail:
        emit(entry.message)
        bump(entry.status)
        for extra_status in entry.extra_statuses:
            bump(extra_status)

    if summary is not None:
        echo(summary(counts, apply))
    return counts
