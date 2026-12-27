// Fix white-label logo replacement on SPA pages (Helpdesk, CRM, etc.)
// Replaces inline SVG logos with the BizSmith custom logo.
(function() {
  'use strict';

  var logo = '/files/App iconb408c5.png'; // Helpdesk custom logo
  var globalLogo = '/files/App icon.png'; // Global BizSmith logo

  function getLogo() {
    // Try to read from white_label config if available
    var config = window.frappe?.boot?.white_label || window.white_label || null;
    if (config && config.apps) {
      for (var appName in config.apps) {
        var cfg = config.apps[appName];
        if (cfg && cfg.is_active && cfg.custom_logo) {
          return cfg.custom_logo;
        }
      }
    }
    return globalLogo;
  }

  function replaceSvgLogo() {
    var logoUrl = getLogo();
    if (!logoUrl) return;

    // Replace Helpdesk logo SVG (viewBox="0 0 118 118")
    document.querySelectorAll('svg[viewBox="0 0 118 118"]').forEach(function(svg) {
      var img = document.createElement('img');
      img.src = logoUrl;
      img.alt = 'Logo';
      img.style.display = 'inline-block';
      img.style.width = '100%';
      img.style.height = '100%';
      try {
        svg.parentNode.replaceChild(img, svg);
      } catch (e) {}
    });

    // Replace CRM logo SVG (viewBox="0 0 300 300")
    document.querySelectorAll('svg[viewBox="0 0 300 300"]').forEach(function(svg) {
      var img = document.createElement('img');
      img.src = logoUrl;
      img.alt = 'Logo';
      img.style.display = 'inline-block';
      img.style.width = '100%';
      img.style.height = '100%';
      try {
        svg.parentNode.replaceChild(img, svg);
      } catch (e) {}
    });

    // Hide any remaining default Frappe/ERP logo images
    document.querySelectorAll('img[src*="frappe-framework-logo.svg"], img[src*="/frappe/images/"], img[src*="/erpnext/images/"]').forEach(function(img) {
      img.style.display = 'none';
    });
  }

  // Run immediately
  replaceSvgLogo();

  // Re-apply on route changes (SPA navigation)
  if (window.frappe && frappe.router) {
    frappe.router.on('change', replaceSvgLogo);
  }

  // Also watch for DOM mutations (Vue re-renders)
  try {
    var obs = new MutationObserver(replaceSvgLogo);
    obs.observe(document.body, { childList: true, subtree: true });
  } catch (e) {}
})();
