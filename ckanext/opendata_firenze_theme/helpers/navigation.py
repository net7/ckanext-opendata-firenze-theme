"""Percorsi di navigazione (breadcrumb) e registro della shell.

Un solo punto per la voce Home, per le sezioni note (Catalogo, Collaborazione)
e per il tema DCAT; i template passano solo la foglia (ed eventualmente il
genitore). Prima ogni pagina ricostruiva la stessa lista.

Lo stesso module possiede anche il registro statico dei link di shell (header,
footer, tab bar): label, URL/route, icona e prefisso di match sono dati, non
configurazione runtime. I template si limitano a iterare le voci risolte.
"""

import ckan.plugins.toolkit as toolkit

from .catalog import odf_theme_meta

# Registro statico della shell. Le label sono msgid traducibili al momento
# della chiamata (non a import-time); gli URL interni sono endpoint CKAN
# risolti a runtime, gli esterni sono già definitivi.
SITE_LINKS = {
    "nav": (
        {"label": "Catalogo", "endpoint": "dataset.search", "match": "/dataset"},
        {
            "label": "Annuario Statistico",
            "endpoint": "odf_pages.annuario",
            "match": "/annuario-statistico",
        },
        {
            "label": "Sviluppatori & LOD",
            "endpoint": "odf_pages.sviluppatori",
            "match": "/sviluppatori-e-lod",
        },
        {"label": "Collaborazione", "endpoint": "/contact", "match": "/contact"},
    ),
    "tabs": (
        {"label": "Home", "endpoint": "home.index", "icon": "home", "match": "/"},
        {"label": "Catalogo", "endpoint": "dataset.search", "icon": "catalog", "match": "/dataset"},
        {
            "label": "Annuario",
            "endpoint": "odf_pages.annuario",
            "icon": "book-open",
            "match": "/annuario-statistico",
        },
        {
            "label": "API",
            "endpoint": "odf_pages.sviluppatori",
            "icon": "code",
            "match": "/sviluppatori-e-lod",
        },
    ),
    "external": (
        {
            "label": "URP",
            "href": (
                "https://www.comune.firenze.it/servizi/salute-benessere-e-assistenza/"
                "sportelli-al-cittadino-urp"
            ),
        },
        {
            "label": "Amministrazione Trasparente",
            "href": "https://www.comune.fi.it/pagina/amministrazione-trasparente",
        },
        {"label": "Albo Pretorio", "href": "https://www.comune.fi.it/pagina/albo-pretorio"},
        {
            "label": "Firenze Patrimonio Mondiale",
            "href": "http://www.firenzepatrimoniomondiale.it/",
        },
        {
            "label": "Posta Elettronica Certificata",
            "href": (
                "https://www.comune.fi.it/pagina/firma-digitale-e-posta-elettronica-certificata-pec"
            ),
        },
    ),
    "legal": (
        {"label": "Redazione web", "href": "https://www.comune.fi.it/pagina/redazione-web"},
        {"label": "Privacy", "href": "https://www.comune.fi.it/pagina/privacy"},
        {"label": "Note legali", "href": "https://www.comune.fi.it/pagina/note-legali"},
        {
            "label": "Dichiarazione di accessibilità",
            "href": "https://form.agid.gov.it/view/c20d41a0-7673-11ef-b27f-2f19d2dc1a81",
        },
        {
            "label": "CC BY 4.0 IT",
            "href": "https://creativecommons.org/licenses/by/4.0/deed.it",
        },
    ),
    "social": (
        {
            "label": "Facebook",
            "icon": "social-facebook",
            "href": "https://www.facebook.com/cittadifirenzeufficiale/",
        },
        {
            "label": "Instagram",
            "icon": "social-instagram",
            "href": "https://www.instagram.com/cittadifirenzeufficiale/",
        },
        {
            "label": "YouTube",
            "icon": "social-youtube",
            "href": "https://www.youtube.com/user/comunefirenze/",
        },
        {
            "label": "Telegram",
            "icon": "social-telegram",
            "href": "https://t.me/cittadifirenzeufficiale",
        },
        {
            "label": "WhatsApp",
            "icon": "social-whatsapp",
            "href": "https://www.whatsapp.com/channel/0029VaA2qAMAzNbpRQP92u3P",
        },
        {"label": "X (Twitter)", "icon": "social-x", "href": "https://twitter.com/comunefi"},
        {
            "label": "LinkedIn",
            "icon": "social-linkedin",
            "href": "https://www.linkedin.com/company/comunefirenze",
        },
    ),
    "home": {"endpoint": "home.index"},
    "contact": {"endpoint": "/contact"},
    "municipality_url": "https://www.comune.fi.it/",
    "phone": "055055",
}


def odf_breadcrumbs(leaf, section=None, parent=None, theme=None):
    """Lista `{label, href}`: Home, sezione, tema, genitore, foglia.

    `section`: "catalog" (Catalogo) o "contact" (Collaborazione).
    `parent`: eventuale voce intermedia, es. il dataset nella scheda risorsa.
    `theme`: codice/label/URI del tema DCAT, se la pagina è filtrata per tema.
    """
    crumbs = [{"label": toolkit._("Home"), "href": toolkit.url_for("home.index")}]
    if section == "catalog":
        crumbs.append({"label": toolkit._("Catalogo"), "href": toolkit.url_for("dataset.search")})
    elif section == "contact":
        crumbs.append({"label": toolkit._("Collaborazione"), "href": toolkit.url_for("/contact")})
    if theme:
        meta = odf_theme_meta(theme)
        crumbs.append(
            {
                "label": meta["label"] if meta else theme,
                "href": toolkit.url_for("dataset.search", dcat_theme=theme),
            }
        )
    if parent:
        crumbs.append(parent)
    crumbs.append({"label": leaf})
    return crumbs


def odf_site_navigation():
    """Link di shell già risolti per header, footer e tab bar.

    Ritorna `{nav, tabs, external, legal, social, home_url, contact_url,
    municipality_url, phone}`. I template iterano le liste; la logica di
    attivazione (match del path corrente) resta nel template perché è resa, non
    dato.
    """
    nav = [
        {
            "label": toolkit._(item["label"]),
            "href": toolkit.url_for(item["endpoint"]),
            "match": item["match"],
        }
        for item in SITE_LINKS["nav"]
    ]
    tabs = [
        {
            "label": toolkit._(item["label"]),
            "href": toolkit.url_for(item["endpoint"]),
            "icon": item["icon"],
            "match": item["match"],
        }
        for item in SITE_LINKS["tabs"]
    ]
    return {
        "nav": nav,
        "tabs": tabs,
        "external": [
            {"label": toolkit._(item["label"]), "href": item["href"]}
            for item in SITE_LINKS["external"]
        ],
        "legal": [
            {"label": toolkit._(item["label"]), "href": item["href"]}
            for item in SITE_LINKS["legal"]
        ],
        "social": [
            {"label": item["label"], "icon": item["icon"], "href": item["href"]}
            for item in SITE_LINKS["social"]
        ],
        "home_url": toolkit.url_for(SITE_LINKS["home"]["endpoint"]),
        "contact_url": toolkit.url_for(SITE_LINKS["contact"]["endpoint"]),
        "municipality_url": SITE_LINKS["municipality_url"],
        "phone": SITE_LINKS["phone"],
    }


# Nomi esposti ai template (`h.<nome>`); il registro in `__init__` è
# derivato da questi mapping.
HELPERS = {
    "odf_breadcrumbs": odf_breadcrumbs,
    "odf_site_navigation": odf_site_navigation,
}
