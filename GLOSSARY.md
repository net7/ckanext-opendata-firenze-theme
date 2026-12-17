# Glossario

Termini del dominio del tema, come li usano codice, template e documentazione.
Niente dettagli implementativi: per le decisioni tecniche valgono gli ADR in
`docs/adr/`.

**Dataset** — una voce del catalogo CKAN (`package`), con una o più risorse.
Nel codice è il dict che arriva dai template: la sua forma cambia fra
`package_show`, `package_search` e l'indicizzazione (vedi ADR 0009).

**Scheda** — la pagina di un dataset (`templates/package/read.html`), distinta
dal catalogo e dalla scheda risorsa. Il contesto è diviso in `header`,
`resources`, `aside` e `series`.

**Caratteristiche** — la faccetta che classifica un dataset come Geodati,
Alfanumerici, High Value Dataset o Linked Open Data. Nel codice è il campo Solr
`odf_features`.

**Geodato** — dataset con contenuto geografico: una geometria o un'estensione
spaziale dichiarata, oppure almeno una risorsa in un formato con anteprima su
mappa. Regola unica in `odf_dataset_facts` (ADR 0009).

**Vista mappa** — vista risorsa che rappresenta una mappa (`geo_view`,
`geojson_view`, `wmts_view`, `shp_view`, `recline_map_view`). Alimenta il
pulsante “Vedi su mappa”, il titolo “Mappa” dei pannelli e l'ordinamento
mappa-prima.

**Layer WMS** — nome del layer che una risorsa WMS mostra. Si legge dal
fragment `#layer` dell'URL, altrimenti dalla descrizione legacy
(“Il Layer di riferimento è ...”), e il tema lo passa già risolto al viewer
(`odf_wms_layer`, ADR 0018 nel repo config).

**Viewer dedicato / generico** — `geojson_view` è il viewer dedicato ai
GeoJSON (con supporto CRS); `geo_view`, `geoview` e `recline_map_view` sono i
viewer generici, che non vanno mostrati quando il dedicato è presente sulla
stessa risorsa.

**Serie** — insieme di dataset collegati da un indicatore comune, dichiarato
dall'extra `serie` (con `serie_identifier`/`serie_name`/`serie_titolo` per il
mapping dal portale attuale). Scelta provvisoria in attesa di DP07 (ADR 0012
nel repo `opendata-firenze-config`). Nel catalogo è la faccetta “Serie” (campo
`odf_series`). **Per ora anche le annualità sono gestite come serie**: non
vengono convertite automaticamente in revisioni temporali (`is_version_of`).

**Revisione temporale** — edizione precedente di un dataset, collegata al
dataset corrente con `dct:isVersionOf` (`is_version_of`). Le revisioni non
compaiono in catalogo e si raggiungono dal pannello della scheda.

**Panel** — riquadro della scheda dataset (metadati, serie/revisioni, risorse,
API). Il pannello serie/revisioni riceve da `series.odf_series_context` anche i
modelli pronti `badge` e `panel` (titoli, note, voci, link) e si limita a
renderizzarli (ADR 0019).

**Backfill runner** — il module `helpers/backfill.py` che esegue un piano di
backfill con dry-run di default, `--limit`, isolamento degli errori, contatori
e riepilogo. I planner restano nei moduli di dominio; l'adapter CKAN
`helpers/backfill_sources.py` possiede selezione candidati, ricerca con
revisioni incluse e patch semplici; `cli.py` è l'adapter Click (ADR 0019).

**Registro navigazione di shell** — il registro statico in
`helpers/navigation.py` con le voci di header, footer e tab bar (navigazione,
link istituzionali, legali, social). `odf_site_navigation` risolve label e URL;
i template iterano le voci (ADR 0019).

**Adapter extras** — `_common.extras_lookup` e `_common.set_extra`: lettura e
scrittura degli extras con confronto case-insensitive e forma (lista o dict)
preservata. Mapping, separatore e agenti delegano con politiche di creazione
esplicite (ADR 0019).

**I più consultati** — il blocco della home che mostra i dataset più visti nel
periodo scelto. Il module `helpers/most_viewed.py` possiede periodo, sorgente
tracking iniettabile, idratazione Solr, fallback e modello pronto
`{cards, period_label}`; il conteggio è passato esplicitamente al card model.
**Presentazione extras** — `odf_extra_display` è un adapter di presentazione:
delega tema, URI e `themes_aggregate` a `catalog`, il parsing JSON ad
`agents` e le etichette geometria a `constants`, senza copiare vocabolari.
**Blocco della home** — sezione configurabile della homepage (hero, KPI, in
evidenza, temi, LOD, più consultati, news), con id, ordine, stato, testi e
builder dei dati nel registro `home_blocks.BLOCKS`; lo schema dei campi e il
render-plan (`odf_home_render_plan`) vivono nello stesso module (ADR 0008/0010).

**Ricerca del catalogo** — la policy di ricerca dei dataset: query esatta di
CKAN e, solo per le viste web, fallback fuzzy. Vive in
`helpers/catalog_search.py`; `plugin.odf_package_search` è l'adapter CKAN e
l'API pubblica resta esatta (ADR 0014).

**Ricerca site-wide** — la pagina `/search` e il valore `{q, groups}` che
aggrega dataset (evidenze), news e pagine; gli enti restano nel catalogo.
Ogni gruppo ha la stessa forma e il template si limita a iterarlo
(ADR 0014).

**Fatti del dataset** — il dict con formati, tema, geometria e flag
(geo/LOD/HVD/realtime/serie) calcolato da `odf_dataset_facts`.
`odf_dataset_views` lo calcola una volta per una lista e le card lo ricevono
già pronto (`facts`) invece di ricalcolarlo per ogni predicato.

**Fuzzy** — fallback di ricerca per i refusi: la query esatta resta la prima;
se è vuota, i termini di 4-5 caratteri tollerano una modifica e quelli di 6+
due (Damerau-Levenshtein). L'apostrofo separa i termini come nel tokenizer.
La policy vive in `helpers/fuzzy.py` ed è usata da `query.fuzzy_query` per
Solr e da `content.matches` per news e pagine (ADR 0014).

**Contenuto editoriale** — news e pagine gestite da `ckanext-pages`. Vivono
dietro `ContentSource` in `helpers/content.py`: l'adapter di produzione usa il
plugin, quello dei test è in-memory.

**Qualità interna** — punteggio QA del metadato e regola di visibilità
(sysadmin o editor dell'organizzazione). Vive in `helpers/quality.py` e il
plugin la usa come adapter CKAN.

**Separatore CSV** — campo `separatore` negli extras del dataset (`;`, `,`,
TAB, `|`), mostrato sulle risorse CSV come nel mockup. Se l'extra manca si legge
la descrizione (`Il separatore delle risorse CSV è ...`); se nessuno dei due lo
dichiara, il campo non viene mostrato. L'estrazione vive in
`helpers/separator.py`; il post-processing dell'harvest la persiste (ADR 0015).

**Catalog view** — il modello pronto della pagina catalogo (`odf_catalog_view`):
faccette con URL risolti, filtri attivi rimovibili con una forma unica per
faccette e stato vuoto, criteri di ordinamento, conteggi serie e card già
composte. I template del catalogo non leggono più direttamente `request.args`
o i dict del package.

**Card model** — il dict che rappresenta una card dataset (`odf_card_model` /
`odf_card_models`): formati visibili con overflow `+N`, tono geo, badge serie,
data e link pronti. È condiviso da catalogo, home, annuario e ricerca.

**Viewer preload** — il contesto risolto dal module `viewer` e serializzato
una sola volta in `preload_resource` per i viewer SHP, OpenLayers e GeoJSON:
encoding DBF, CRS, layer WMS e definizioni proj4. Il JS si limita a registrare
le definizioni.

**Registro CRS** — l'unica tabella Python di mapping tra
`spatial-reference-system` del vecchio portale, codici EPSG e definizioni
proj4 (`helpers/viewer.py`). Alimenta sia gli helper Python sia il preload dei
viewer.

**Agente DCAT** — il record `{role, name, identifier, label}` di un publisher o
creator DCAT, con nome localizzato e identificatore opzionale. Nasce in
`helpers/agents.py` e viene usato da normalizzazione, extra leggibili e «Chi
pubblica» con la precedenza di ADR 0016.

**Collector scheda/risorsa** — i modelli pronti di `odf_dataset_page` e
`odf_resource_page`: lì vivono note, tag, righe dei metadati, riepilogo
dell'aside, righe risorsa, viste e motivo dell'anteprima; i template rendono
soltanto i valori.

**Motivo anteprima** — codice che spiega perché una risorsa non ha anteprima
(`datastore`, `no-view`, `geo`, `external`, `unsupported`, `generic`). La
decisione, il testo tradotto e il fatto `wide` del dialogo vivono in
`helpers/resource.py`/`helpers/map.py` e sono condivisi da modale e scheda
risorsa; il JS applica il modello già risolto.

**Pin e worktree** — le estensioni CKAN sono fissate in `ckan/Dockerfile` e
lette dalla libreria bash `bin/lib/extensions.sh`; gli script di verifica
creano worktree temporanei con le stesse primitive (ADR 0026 nel repo config).
