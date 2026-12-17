# 18. Moduli approfonditi: catalogo, viewer, scheda/risorsa e agenti DCAT

## Stato

Accettata

## Contesto

La revisione architetturale ha individuato cinque punti in cui una regola del
dominio era duplicata fra helper, template e JS: il modello delle card e delle
faccette del catalogo, il preload dei viewer geografici (encoding, CRS,
definizioni proj4, layer WMS), la forma degli agenti DCAT, il collector di
scheda/risorsa e il tooling dei pin Dockerfile/worktree. Il lavoro è un
deepening interno: helper pubblici e comportamento visibile restano invariati.

## Decisione

1. **Catalog view** (`helpers/catalog.py`): `odf_catalog_view`,
   `odf_catalog_facets`, `odf_card_model` e `odf_card_models` compongono in
   Python card (formati attivi + `+N`, chip geo, serie), faccette con URL
   risolti, filtri attivi e criteri di ordinamento. `package/search.html`,
   `search/index.html`, `annuario/index.html` e il carosello home passano alla
   card il modello pronto; `dataset-card.html` e `facets.html` non leggono più
   `request.args` né i dict del package.
2. **Viewer preload** (`helpers/viewer.py`): un solo registro CRS
   (`SRS_EPSG`, `CRS_DEFINITIONS`) e `viewer_preload` risolvono encoding DBF,
   CRS della risorsa/package, layer WMS e `proj4_defs`. Un unico snippet
   (`snippets/.../dataviewer/preload.html`) serializza `preload_resource` per
   SHP, OpenLayers e GeoJSON; `assets/js/viewer-crs.js` registra le definizioni
   in proj4. La patch geoview `0014` perde la tabella `EPSG_DEFS` e salta
   epsg.io solo se l'EPSG è già definito. `odf_shp_crs` e `odf_wms_layer`
   restano adapter pubblici.
3. **Agenti DCAT** (`helpers/agents.py`): `AGENT_ROLES`, `agent_record`,
   `agent_records`, `agent_display` e `package_agent_name` possiedono nome
   localizzato, identificatore e ruolo (`publisher`/`creator`). `extras.py`
   rende gli extra leggibili e `dataset.odf_dataset_contact` costruisce «Chi
   pubblica» dallo stesso record; resta la precedenza di ADR 0016
   (`publisher_name` prima, poi l'extra JSON `publisher`, mai `author`).
4. **Collector scheda e risorsa**: `odf_dataset_page` aggiunge `details`
   (note, tag, extras leggibili, righe DCAT, id DataStore), il modello
   dell'aside (`dataset_aside_model`) e le righe risorsa pronte.
   `resource.odf_resource_row` e `resource.odf_resource_page` risolvono campi
   visivi, viste utilizzabili (iframe/HTML), motivo dell'anteprima e dettagli.
   `odf_preview_reason_text`/`odf_preview_reasons` sono l'unica fonte dei testi
   dello stato vuoto, condivisa da modale e scheda risorsa. I template
   `package/read.html`, `resource_read.html`, `aside.html`,
   `resource_row.html` e `preview_modal.html` leggono valori già risolti.
5. **Tooling**: la libreria condivisa vive nel repo config
   (`bin/lib/extensions.sh`, ADR 0026) e i comandi mantengono output ed exit
   code.

## Conseguenze

- Aggiungere un campo alla scheda o una variante di card costa una voce nel
  modello, non un ramo in più nei template.
- Le regole di formato/anteprima e di agente sono verificabili con test unitari
  senza HTML; i test esistenti degli helper pubblici restano validi.
- `preload_resource` incorpora `proj4_defs`: un viewer nuovo che usa lo snippet
  eredita definizioni e priorità senza duplicare tabelle JS.
- I vecchi helper pubblici (`odf_*`) restano come adapter sottili.
