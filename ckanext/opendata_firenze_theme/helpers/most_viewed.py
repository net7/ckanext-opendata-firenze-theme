"""Blocco "I più consultati": periodo, tracking, idratazione e fallback.

Il module possiede la policy del periodo, la sorgente dei conteggi (adapter
DB in produzione, iniettabile nei test), l'idratazione con Solr, il fallback
sui più aggiornati e il modello pronto del blocco (`card` già composte +
etichetta periodo). Il conteggio viaggia esplicitamente verso il card model:
non si muta il dict del package con chiavi di trasporto.
"""

import logging
from datetime import date, timedelta

import ckan.plugins.toolkit as toolkit
from sqlalchemy import func

from . import _common, catalog, dataset
from .constants import DEFAULT_MOST_VIEWED_PERIOD, MOST_VIEWED_PERIODS

log = logging.getLogger(__name__)


def normalize_period(period):
    """Periodo valido: fallback al default del blocco."""
    return period if period in MOST_VIEWED_PERIODS else DEFAULT_MOST_VIEWED_PERIOD


def period_label(period):
    """Etichetta traducibile del periodo del blocco."""
    period = normalize_period(period)
    return toolkit._(MOST_VIEWED_PERIODS[period][1])


def load_views(period, limit):
    """`(package_id, visualizzazioni)` del periodo, dal DB di tracking.

    CKAN espone in Solr solo il totale e i 14 giorni: per gli altri periodi
    si sommano i conteggi giornalieri di `tracking_summary` (solo page view,
    non le risorse). None = tracking non disponibile; [] = nessuna vista.
    È la sorgente di produzione, sostituibile via `source=` negli altri
    punti di questo module.
    """
    period = normalize_period(period)
    days = MOST_VIEWED_PERIODS[period][0]
    cutoff = date.today() - timedelta(days=days - 1)
    from ckan import model

    try:
        from ckanext.tracking.model import TrackingSummary

        rows = (
            model.Session.query(
                TrackingSummary.package_id,
                func.sum(TrackingSummary.count).label("views"),
            )
            .filter(TrackingSummary.tracking_date >= cutoff)
            .filter(TrackingSummary.tracking_type == "page")
            .filter(TrackingSummary.package_id.isnot(None))
            .filter(TrackingSummary.package_id != "~~not~found~~")
            .group_by(TrackingSummary.package_id)
            .order_by(func.sum(TrackingSummary.count).desc(), TrackingSummary.package_id)
            .limit(limit)
            .all()
        )
        return [(row[0], int(row[1] or 0)) for row in rows]
    except Exception:
        log.warning("tracking non disponibile per I più consultati", exc_info=True)
        # Un errore DB lascia la sessione in una transazione fallita: senza
        # rollback il fallback sui recenti farebbe fallire il resto della home.
        try:
            model.Session.rollback()
        except Exception:
            log.warning("rollback tracking fallito", exc_info=True)
        return None


def fallback_datasets(limit=4):
    """Dataset aggiornati di recente, se il tracking non è disponibile."""
    return _common._search(rows=limit, sort="metadata_modified desc")["results"]


def _hydrate(limit, ranked):
    """Idrata la classifica con i package di Solr, senza mutarli."""
    results = []
    # Si interroga Solr a blocchi di `limit`: nel caso normale basta una sola
    # ricerca da `limit` risultati; se qualcuno è stato cancellato/privato si
    # passa al blocco successivo invece di mostrare un blocco incompleto.
    for start in range(0, len(ranked), limit):
        chunk = ranked[start : start + limit]
        fq = "id:(" + " OR ".join(f'"{pkg_id}"' for pkg_id, _ in chunk) + ")"
        found = _common._search(rows=len(chunk), fq=fq)["results"]
        by_id = {pkg["id"]: pkg for pkg in found}
        for pkg_id, count in chunk:
            pkg = by_id.get(pkg_id)
            if pkg is None:
                continue
            results.append((pkg, count))
            if len(results) >= limit:
                return results
    return results


def ranked(limit=4, period=DEFAULT_MOST_VIEWED_PERIOD, source=None):
    """Lista `[(package, visualizzazioni)]` per il periodo scelto.

    `None` = tracking non disponibile (il blocco ripiega sui più aggiornati);
    `[]` = nessuna vista nel periodo (il blocco si nasconde). `source` è la
    sorgente dei conteggi: default `load_views`, iniettabile nei test.
    """
    period = normalize_period(period)
    if limit <= 0:
        return []
    source = source or load_views
    candidate_limit = max(limit * 5, limit)
    rows = source(period, candidate_limit)
    if rows is None:
        return None
    if not rows:
        return []
    return _hydrate(limit, rows)


def odf_most_viewed_block(
    limit=4,
    period=DEFAULT_MOST_VIEWED_PERIOD,
    source=None,
    facts_cache=None,
):
    """Modello pronto del blocco: `{cards, period_label}`.

    In caso di tracking non disponibile usa i più aggiornati con conteggio 0
    e nessuna etichetta di periodo; il conteggio viene sempre passato
    esplicitamente al card model.
    """
    period = normalize_period(period)
    rows = ranked(limit, period, source=source)
    if rows is None:
        items = [(pkg, 0) for pkg in fallback_datasets(limit) or []]
        label = ""
    else:
        items = rows
        label = period_label(period)

    cards = []
    for pkg, views in items:
        if not isinstance(pkg, dict):
            continue
        facts = None
        if facts_cache is not None:
            pkg_id = pkg.get("id")
            if pkg_id:
                if pkg_id not in facts_cache:
                    facts_cache[pkg_id] = dataset.odf_dataset_facts(pkg)
                facts = facts_cache[pkg_id]
        cards.append(catalog.odf_consultati_card_model(pkg, facts=facts, views_period=views))
    return {"cards": cards, "period_label": label}
