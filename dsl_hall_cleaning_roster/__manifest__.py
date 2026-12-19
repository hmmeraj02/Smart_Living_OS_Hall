# -*- coding: utf-8 -*-
{
    'name': 'Hall Cleaning Roster & Operations Management',
    'version': '18.0.2.0.0',
    'summary': 'Multi-Hall Cleaning Roster, Floor Rotation, Door Cards, Supervisor Plan & Daily Operations',
    'description': """
Multi-Hall Cleaning Roster & Operations Management
==================================================
Production-ready Odoo 18 Hall Cleaning Roster system integrated with Smart Living Hall Core & HR:

* Multi-Hall Support: Dynamically binds to dsl.sl (Halls), dsl.level (Floors), dsl.room (Rooms) and hr.employee (No cleaner login required)
* Optimal Off-Day Substitute Matching: Minimum-cost bipartite matching across Relievers & Deep Clean Squads
* Fair Monthly Room Scheduler: Bipartite augmenting-path scheduling (3 regular + 1 ★ deep-clean per room, max 1 ★/day per floor)
* Hungarian Algorithm Post Rotation: History-aware monthly post rotation preserving permanent weekly off-days + strict validation
* Role & Weekday Overrides: Ground Floor Sun/Wed dustbin shift, Floor 1 office slots, Exterior zones, Squad stairs/roof/canteen & Reliever sheets
* Supervisor Plan & Daily Operation Board: Seeded shuffled 3-group inspection, morning roll call, emergency Squad dispatch & room exception log
* Server-Side QWeb A4 PDF Reports: Master Matrix (Landscape), 2-Sided Worker Schedules, Room Door Cards & Supervisor Checklist
* Role-Based Security: Hall Provost (read), Cleaning Supervisor (daily logs), Hall Officer (manage), Hall Admin (full control)
    """,
    'author': 'Daffodil Software Limited',
    'category': 'Smart Living/Operations',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail', 'hr', 'dsl_sl_core', 'dsl_hall_core'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'reports/roster_reports.xml',
        'reports/roster_report_templates.xml',
        'views/roster_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_hall_cleaning_roster/static/src/roster_app/roster_app.css',
            'dsl_hall_cleaning_roster/static/src/roster_app/roster_app.js',
            'dsl_hall_cleaning_roster/static/src/roster_app/roster_app.xml',
        ],
    },
    'post_init_hook': 'post_init_seed_roster',
    'installable': True,
    'application': True,
    'auto_install': False,
}
