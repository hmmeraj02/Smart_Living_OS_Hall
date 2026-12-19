{
    'name': 'AI Assistant for Discuss',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Discuss',
    'summary': 'AI-powered assistant integrated with Odoo Discuss for '
               'residence-hall & HR insights',
    'description': """
        AI Assistant Module for Daffodil Hall (Odoo 18)
        ===============================================

        A generative AI assistant in Odoo Discuss that answers natural-language
        questions grounded in the live residence-hall database (students, halls,
        rooms, allocations, complaints, requisitions, venue reservations,
        university-residence allocations) plus staff HR (attendance, leaves,
        employees) and generic sales/invoices.

        Architecture:
        -------------
        * Grounded LLM tool-calling (OpenAI / Google Gemini / local) over safe,
          read-only ORM tools — no hallucination, state-aware.
        * Keyword-router fallback when no API key is configured.
    """,
    'author': 'MD Azharul Amin Mulla',
    'depends': [
        'base',
        'mail',
        'crm',
        'sale_management',
        'account',
        'hr',
        'hr_attendance',
        'hr_holidays',
        # Residence-hall domain (dsl.student / dsl.sl / dsl.room come via
        # dsl_hall_core -> dsl_sl_core / dsl_student / dsl_semester).
        'dsl_hall_core',
        'dsl_student',
        'dsl_semester',
        'dsl_sl_guardian',
        'dsl_sl_core_complain',
        'dsl_sl_core_complain_hall',
        'dsl_sl_core_requisition',
        'dsl_sl_core_requisition_hall',
        'dsl_sl_core',
    ],
    'external_dependencies': {
        'python': ['openai', 'google-generativeai'],
    },
    'data': [
        'security/ir.model.access.csv',
        'security/ai_assistant_security.xml',
        'data/ai_bot_data.xml',
        'views/ai_config_views.xml',
        'views/res_config_settings_views.xml',
        'views/ai_test_wizard_views.xml',
    ],
    # NOTE: the legacy static/src/models/ai_service.js targets the Odoo-16
    # `@mail/model` messaging framework which was removed in Odoo 17+. It is
    # intentionally NOT bundled here — the @AI interception is handled server
    # side in models/mail_message.py. Re-add an OWL-based asset if a client
    # widget is needed.
    'assets': {},
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
    'contributor': [
        'MD Azharul Amin Mulla<https://github.com/azharul77>',
    ],
}
