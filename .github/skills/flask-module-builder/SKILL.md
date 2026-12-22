---
name: flask-module-builder
description: Add or update modules, navbar links, page routes, and isolated CSS/JS assets in a multi-module Python Flask application. Use when creating a new navigation tab, module page, or module-specific data view.
---

# Multi-Module Flask + Vanilla JS Builder

When adding a new module or updating an existing module in this multi-page/multi-tab app, follow these steps strictly so modules stay isolated and navigation never breaks:

## 1. Inspect Existing Navigation & Layout Pattern

- Check `templates/` for a base layout (e.g., `base.html`) or shared navbar partial, and see how active nav links are highlighted (server-side Jinja `request.path` vs. client-side JS toggle).
- Check `app.py` (and any `blueprints/` or `routes/` folders) to follow the exact route naming and data-fetching convention used by existing modules.

## 2. Backend Route & Data Isolation (Python / Flask)

- Create a clean route for the module page (e.g., `@app.route('/<module_name>')`) and dedicated JSON API endpoints (e.g., `/api/<module_name>/...`) so data never collides with other modules.
- Pass an `active_page='<module_name>'` variable (or matching context) when rendering templates so the navbar highlights the current module cleanly.
- Keep existing module routes, data schemas, and storage files untouched.

## 3. Navbar & Template Structure (HTML)

- Add the new link to the shared navigation bar (if templates duplicate the navbar instead of extending `base.html`, update every template consistently or suggest consolidating into `base.html`).
- Scope the module's main HTML wrapper with a unique container ID or class (e.g., `<section id="module-<name>">`).

## 4. Scoped Styling & Scripts (CSS / Vanilla JS)

- Keep module-specific styles prefixed (e.g., `.module-<name>-card`) inside `static/style.css` or a dedicated `static/css/<module_name>.css` so global navbar and other module layouts never shift.
- Keep module JS in its own file (`static/js/<module_name>.js`) or guard initialization by checking `if (!document.getElementById('module-<name>')) return;` so scripts never throw null-element errors on other pages.

## 5. Verification Checklist

Before finishing, provide:

1. **Nav & Route Map:** The navbar label, URL route, template file, and API endpoint added/updated.
2. **Isolation Check:** Confirmation that existing module pages and navbar links remain intact.
3. **Quick Test Steps:** Exact URLs to click through in the browser after starting the Flask server.
