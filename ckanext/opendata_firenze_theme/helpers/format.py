"""Formattazione per la UI: date, dimensioni file, etichette di frequenza."""

# Etichette italiane per i codici frequenza EU (dcatapit usa il vocabolario
# `frequency` di Publications Office: ANNUAL, MONTHLY, IRREG…). I codici sono
# quelli del vocabolario SKOS (`ckan/vocabularies/frequencies-skos.rdf`);
# l'etichetta resta in italiano e ogni codice non mappato ricade su se stesso.
FREQUENCY_LABELS = {
    "10MIN": "ogni dieci minuti",
    "12HRS": "ogni dodici ore",
    "15MIN": "ogni quindici minuti",
    "1MIN": "ogni minuto",
    "30MIN": "ogni trenta minuti",
    "5MIN": "ogni cinque minuti",
    "ANNUAL": "annuale",
    "ANNUAL_2": "semestrale",
    "ANNUAL_3": "tre volte all'anno",
    "AS_NEEDED": "quando necessario",
    "BIDECENNIAL": "bidecennale",
    "BIENNIAL": "biennale",
    "BIHOURLY": "ogni due ore",
    "BIMONTHLY": "bimestrale",
    "BIWEEKLY": "quindicinale",
    "CONT": "continua",
    "DAILY": "giornaliera",
    "DAILY_2": "due volte al giorno",
    "DECENNIAL": "decennale",
    "HOURLY": "oraria",
    "IRREG": "irregolare",
    "MANUAL": "manuale",
    "MONTHLY": "mensile",
    "MONTHLY_2": "bimensile",
    "MONTHLY_3": "tre volte al mese",
    "NEVER": "mai",
    "NOT_PLANNED": "non pianificata",
    "OP_DATPRO": "dati provvisori",
    "OTHER": "altra",
    "QUADRENNIAL": "ogni quattro anni",
    "QUARTERLY": "trimestrale",
    "QUINQUENNIAL": "ogni cinque anni",
    "REALTIME": "in tempo reale",
    "SEMIANNUAL": "semestrale",
    "SEXENNIAL": "sessennale",
    "TRIDECENNIAL": "tridecennale",
    "TRIENNIAL": "triennale",
    "TRIHOURLY": "ogni tre ore",
    "UNKNOWN": "non nota",
    "UPDATE_CONT": "in continuo aggiornamento",
    "WEEKLY": "settimanale",
    "WEEKLY_2": "bisettimanale",
    "WEEKLY_3": "tre volte a settimana",
    "WEEKLY_5": "cinque volte a settimana",
}


def odf_date(value, fmt="%d/%m/%Y"):
    """Data ISO/datetime -> 'gg/mm/aaaa'; stringa vuota se assente."""
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime(fmt)
    text = str(value)
    try:
        from datetime import datetime

        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime(fmt)
    except ValueError:
        return text[:10]


def odf_time_ago(value):
    """Tempo relativo in italiano ('pochi minuti fa', '3 ore fa', '2 giorni fa').

    Usato per i dataset "in aggiornamento continuo" (extra `realtime`), dove il
    mockup mostra "Aggiornato: pochi minuti fa" invece della data assoluta.
    Per valori vecchi (o non parsabili) ricade sulla data assoluta `odf_date`.
    """
    if not value:
        return ""
    from datetime import datetime, timezone

    try:
        if hasattr(value, "timestamp"):
            when = value
        else:
            when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - when
    except (TypeError, ValueError):
        return odf_date(value)

    minutes = max(delta.total_seconds(), 0) / 60
    if minutes < 60:
        return "pochi minuti fa"
    hours = int(minutes // 60)
    if hours < 24:
        return f"{hours} ora fa" if hours == 1 else f"{hours} ore fa"
    days = hours // 24
    if days < 30:
        return f"{days} giorno fa" if days == 1 else f"{days} giorni fa"
    return odf_date(value)


def odf_frequency_label(code):
    """Etichetta italiana di un codice frequenza EU (fallback: codice)."""
    if not code:
        return ""
    return FREQUENCY_LABELS.get(str(code).upper(), str(code))


def odf_filesize(size):
    """Byte -> '1,2 MB' (it-IT); stringa vuota se non disponibile."""
    if not size:
        return ""
    try:
        value = float(size)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f}".replace(".", ",") + f" {unit}"
        value /= 1024
    return ""


# Nomi esposti ai template (`h.<nome>`); il registro in __init__ è
# derivato da questi mapping.
HELPERS = {
    "odf_date": odf_date,
    "odf_time_ago": odf_time_ago,
    "odf_frequency_label": odf_frequency_label,
    "odf_filesize": odf_filesize,
}
