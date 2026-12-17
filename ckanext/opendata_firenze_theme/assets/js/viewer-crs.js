/* Registra in proj4 le definizioni CRS risolte dal tema.
 *
 * Il modulo Python `helpers/viewer.py` è l'unico registro CRS: il template
 * le serializza in `preload_resource.proj4_defs` e questo bundle le installa
 * dopo proj4 (caricato dai bundle geoview) e prima che i viewer costruiscano i
 * layer. Una definizione già presente non viene sovrascritta.
 */
(function () {
  'use strict';

  if (typeof proj4 === 'undefined' || !proj4.defs) {
    return;
  }

  var preload = window.preload_resource || {};
  var definitions = preload.proj4_defs || {};

  Object.keys(definitions).forEach(function (code) {
    if (!proj4.defs(code)) {
      proj4.defs(code, definitions[code]);
    }
  });
})();
