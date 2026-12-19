# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Website',
    'version': '18.0.1.0.0',
    'summary': 'Smart Living Public Website with Left Sidebar Navigation',
    'description': """
        A public-facing website for Smart Living facilities.
        Uses a fully standalone HTML layout — does NOT inject
        anything into web.assets_frontend so other pages are unaffected.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': ['web', 'website'],
    'data': [
        'views/templates.xml',
        'views/home_template.xml',
        'views/about_template.xml',
        'views/hall_template.xml',
        'views/apartment_template.xml',
        'views/coliving_template.xml',
        'views/corporate_template.xml',
        'views/hostel_template.xml',
        'views/hotel_template.xml',
        'views/institutional_template.xml',
        'views/township_template.xml',
        'views/service_apt_template.xml',
        'views/university_template.xml',
        'views/contact_template.xml',
        'views/events_template.xml',
        'views/login_override.xml',
    ],
    # NO global assets — CSS/JS loaded directly inside templates
    # (login.css linked via web.login override, website.css via sl_layout)
    # NO global assets — CSS/JS are loaded directly inside the template
    # so they only apply to /smart-living pages, never to other pages.
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
