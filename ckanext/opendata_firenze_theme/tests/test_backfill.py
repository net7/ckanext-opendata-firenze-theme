"""Runner condiviso dei backfill (`helpers.backfill`)."""

import pytest

from ckanext.opendata_firenze_theme.helpers import backfill
from ckanext.opendata_firenze_theme.helpers.backfill import Entry, Outcome


def test_dry_run_stops_at_limit_and_emits_tail_and_summary():
    entries = [
        Entry("a", "clean"),
        Entry("b", "change", dry_line="b\tx"),
        Entry("c", "change", dry_line="c\ty"),
    ]
    tail = [Entry("t", "review", message="da_decidere\tt")]
    out = []

    counts = backfill.execute(
        entries,
        apply=False,
        limit=1,
        echo=out.append,
        tail=tail,
        summary=lambda c, apply_: f"riepilogo={c.get('change', 0)} apply={apply_}",
    )

    assert out == ["b\tx", "da_decidere\tt", "riepilogo=1 apply=False"]
    assert counts == {"clean": 1, "change": 1, "review": 1}


def test_apply_rechecks_entries_isolates_errors_and_uses_outcome():
    entries = [
        Entry("recheck_clean", "change", recheck=True, message="stale"),
        Entry("boom", "change"),
        Entry("recheck_conflict", "clean", recheck=True, message="stale"),
        Entry("change", "change"),
    ]
    tail = [Entry("t", "review", message="da_decidere\tt")]
    out, err = [], []

    def apply_entry(entry):
        if entry.key == "boom":
            raise RuntimeError("scrittura rotta")
        if entry.key == "recheck_clean":
            return Outcome("clean")
        if entry.key == "recheck_conflict":
            return Outcome("conflict", message="conflitto\tx")
        return Outcome("change")

    counts = backfill.execute(
        entries,
        apply=True,
        apply_entry=apply_entry,
        echo=out.append,
        error_echo=err.append,
        tail=tail,
        summary=lambda c, apply_: (
            f"change={c.get('change', 0)} clean={c.get('clean', 0)} "
            f"conflict={c.get('conflict', 0)} error={c.get('error', 0)} "
            f"review={c.get('review', 0)}"
        ),
    )

    assert err == ["Errore su boom: scrittura rotta"]
    assert out == [
        "conflitto\tx",
        "da_decidere\tt",
        "change=1 clean=1 conflict=1 error=1 review=1",
    ]
    assert counts == {"clean": 1, "error": 1, "conflict": 1, "change": 1, "review": 1}


def test_apply_limit_counts_changes_and_recheck_outcomes():
    entries = [
        Entry("conflict", "change", recheck=True),
        Entry("first", "conflict", recheck=True),
        Entry("second", "change"),
    ]
    called = []

    def apply_entry(entry):
        called.append(entry.key)
        if entry.key == "conflict":
            return Outcome("conflict")
        return Outcome("change")

    counts = backfill.execute(
        entries,
        apply=True,
        limit=1,
        apply_entry=apply_entry,
        echo=lambda message: None,
    )

    assert called == ["conflict", "first"]
    assert counts == {"conflict": 1, "change": 1}


def test_apply_exception_counts_extra_statuses_set_before_failure():
    entry = Entry("x", "change", recheck=True, extra_statuses=("conflict",))

    def apply_entry(item):
        item.extra_statuses = ("conflict",)
        raise RuntimeError("scrittura rotta")

    counts = backfill.execute(
        [entry],
        apply=True,
        apply_entry=apply_entry,
        echo=lambda message: None,
        error_echo=lambda message: None,
    )
    assert counts == {"error": 1, "conflict": 1}


def test_apply_requires_adapter():
    with pytest.raises(ValueError):
        backfill.execute([Entry("a", "change")], apply=True)


def test_apply_none_outcome_is_treated_as_change():
    out = []
    counts = backfill.execute(
        [Entry("a", "change")],
        apply=True,
        apply_entry=lambda entry: None,
        echo=out.append,
        summary=lambda c, apply_: f"change={c.get('change', 0)}",
    )
    assert counts == {"change": 1}
    assert out == ["change=1"]
