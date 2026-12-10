# 17. Nomi risorse senza il suffisso "(Formato dei dati: X)"

## Stato

Accettata

## Contesto

Nel catalogo **4.400 risorse attive** hanno il nome harvested con il suffisso
tecnico `(Formato dei dati: XLS)`, `(Formato dei dati: kml)`, ecc. Il formato
è già un campo della risorsa (`resource.format`), quindi nel titolo è
ridondante. Il suffisso non è una stringa del tema: sta in `resource.name` e
viene mostrato dalla riga risorsa e dalla scheda risorsa.

## Decisione

- `helpers/resource.py` possiede la regex del suffisso, il nome leggibile
  (`odf_resource_display_name`) e la normalizzazione (`odf_normalize_resource`).
- I template usano `h.odf_resource_display_name`, così il suffisso non compare
  mai nella UI anche prima del backfill.
- `package_create`/`package_update` normalizzano la lista `resources` prima del
  salvataggio: è il post-processing dell'harvest e del form, senza un secondo
  update.
- `ckan odf-normalize-resource-names` fa il backfill delle risorse esistenti,
  con dry-run di default, `--apply`, `--dataset` e `--limit`. È un comando
  separato da `odf-extract-separators`: quello lavora sulle note/extra del
  dataset, questo sul nome/formato delle risorse; condividono il pattern, non
  il comando.
- Il formato esplicito vince: dal suffisso si ricava solo se `format` è vuoto.

## Conseguenze

- La UI non mostra più il suffisso, anche prima del backfill.
- Dopo il backfill anche API ed export hanno il nome pulito; il formato resta
  disponibile in `resource.format`.
- Un re-harvest che reintroduce il suffisso viene normalizzato dal chained
  action `package_update`.
