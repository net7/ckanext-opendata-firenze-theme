# 19. Backfill runner, registro navigazione e modelli pronti

## Stato

Accettata

## Contesto

La revisione architetturale ha individuato cinque punti di duplicazione:
l'orchestrazione dei quattro comandi di backfill in `cli.py`, i link statici
ripetuti in header/footer/tab bar, la presentazione di serie/revisioni nei
template, i campi della card "I più consultati" calcolati in Jinja e la
scrittura degli extras duplicata fra mapping, separatore e agenti.

## Decisione

1. **Backfill runner** (`helpers/backfill.py`): un runner generico possiede
   dry-run di default, `--limit`, isolamento degli errori per elemento,
   contatori e riga di riepilogo. I planner restano nei moduli di dominio
   (`mapping`, `separator`, `agents`, `resource`) e `cli.py` resta un adapter
   Click sottile. L'adapter CKAN `helpers/backfill_sources.py` possiede
   selezione dei candidati, ricerca con revisioni incluse (policy esplicita in
   `query.include_revisions`) e patch semplici condivisi. I comandi `odf-extract-separators`,
   `odf-normalize-agents`, `odf-normalize-resource-names` e
   `odf-backfill-mapping` mantengono nomi, opzioni, output ed exit code;
   `odf-cleanup-map-views` ha semantica diversa e resta fuori dal runner.
2. **Registro navigazione di shell** (`helpers/navigation.py`): `SITE_LINKS`
   (navigazione principale, tab, link istituzionali, legali, social) è l'unica
   fonte statica per header, footer e tab bar. Label traducibili e URL/route
   sono risolti a runtime da `odf_site_navigation`; i template iterano le voci.
   Non è configurazione runtime: è contenuto di shell.
3. **Serie e revisioni** (`helpers/series.py`): `odf_series_context` espone
   anche `badge` e `panel` pronti (titoli, note, voci con chip, link al
   catalogo, etichette download). `serie.html` e il badge in `read.html` si
   limitano a renderizzare il modello. Restano invariati helper pubblici,
   precedenza revisioni > serie e la scelta DP07: **per ora le annualità sono
   gestite come serie**.
4. **Card "I più consultati"** (`helpers/catalog.py` e `helpers/most_viewed.py`):
   `odf_consultati_card_model` / `odf_consultati_card_models` producono tutti i
   valori già risolti (tema, aggiornamento, frequenza, visualizzazioni, Geodati,
   separatori della riga meta). Il module `most_viewed` possiede periodo,
   sorgente tracking iniettabile, idratazione Solr, fallback e modello blocco
   `{cards, period_label}`; il conteggio è esplicito e nessun package viene
   mutato, né in normalizzazione né in fallback. `consultati_card(card)` riceve
   solo il modello.
5. **Scrittura degli extras** (`helpers/_common.py`): `extras_lookup` e
   `set_extra` concentrano il confronto case-insensitive e la scrittura che
   preserva forma e ordine (lista o dict). `mapping.update_extras`,
   `separator.ensure_extra` e `agents._set_field` delegano mantenendo politiche
   esplicite: il mapping aggiorna/aggiunge negli extras, il separatore crea
   solo con `create=True` e non tocca un update parziale senza extras, gli
   agenti scrivono in cima al package solo quando il campo non esiste negli
   extras (ADR 0015/0016).

## Conseguenze

- I planner dei backfill sono testabili senza Click e un nuovo backfill non
  ricopia contatori, dry-run o gestione errori.
- Aggiungere una voce di shell costa una modifica al registro; i template non
  duplicano più URL o etichette.
- La presentazione di serie/revisioni e card "I più consultati" è coperta da
  test unitari sul modello, senza dipendere dall'HTML.
- Un extra con maiuscole diverse non viene duplicato dalla scrittura condivisa.
