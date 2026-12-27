// DEPRECATED no-op shim.
// This file previously contained hardcoded filenames, an undefined
// `replaceSvgLogo` observer callback, and broad logo-hiding rules.
// It has been removed from app_include_js and web_include_js in hooks.py;
// this harmless shim remains so any site with a legacy Extra JS URL entry
// pointing to /assets/white_label/js/fix-spa-logos.js does not throw errors
// before the staging settings cleanup is applied.
(function () {
  'use strict';
  if (typeof console !== 'undefined' && console.warn) {
    console.warn('[white_label] Deprecated /assets/white_label/js/fix-spa-logos.js loaded (no-op). Remove it from White Label Settings > Extra JS URLs.');
  }
})();
