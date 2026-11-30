# SirBrams Campus — redesign changes

## New
- static/asset/css/sb-design.css — design system (navy #000080, gold #FFD700, emerald accents)
- static/asset/js/sb-ui.js, sb-pwa.js — nav, reveal, counters, toasts, SW registration, install banner
- static/pwa/* — app icons (192, 512, maskable, apple-touch)
- templates/manifest.json, service-worker.js, offline.html — PWA (served at /manifest.json, /service-worker.js, /offline/)
- templates/partials/powered_by.html, pwa_head.html
- TechApp/site_content.py — editable learner stories + stat thresholds

## Rewritten
- templates/main-page.html (single nav, footer with "Powered by sirbrams-branding.onrender.com")
- templates/index.html, about.html, services.html, contact.html, login.html

## Edited
- TechApp/views.py: home() now passes live stats/courses; added pwa_manifest, pwa_service_worker, offline_page
- TechApp/urls.py: 3 new routes (no existing route changed)
- templates/base.html (fixed missing vendor CSS paths, footer), student-main.html, admin_main.html (footer + PWA tags)

## Not changed
Models, migrations, existing URL names, payment (Daraja) logic, email functions.
