{
    'name': 'DSL Biometric Device Integration',
    'version': '18.0.1.0.0',
    'author': 'Ibrahim Khalil Ullah',
    'summary': """Biometric Device Integration With HR Attendance (Face + Thumb). """,
    'description': 'This module integrates Odoo HR Attendance with the ZK biometric devices. It allowes first punch check-in and all other punches of a day is check-out. Also have day end auto check-out system and error device mailing notification system.',
    'category': 'Human Resources',
    'company': 'DSL',
    'website': "https://daffodilsoft.com",
    'depends': ['base', 'base_setup', 'hr', 'hr_attendance', 'mail'],
    'external_dependencies': {
        'python': ['pyzk'],
    },
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/zk_machine_view.xml',
        'views/zk_machine_attendance_view.xml',
        'views/hr_employee_fingerprint_views.xml',
        'data/download_data.xml'
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
    'contributors': [
        'Rasel Ali', 'Imran Chowdhury', 'Meraj Sarker'
    ]
}
