# -*- coding: utf-8 -*-
{
    'name': 'DSL Employee - Basic User (Own Record Only)',
    'version': '18.0.1.0.0',
    'summary': 'Adds a Basic User security group that only sees its own hr.employee record',
    'description': """
DSL Employee - Basic User
=========================
Adds a new security group **Basic User** under Human Resources / Employees.

A user assigned to this group can only see their own employee record on the
`hr.employee` (and `hr.employee.public`) model; all other employee records
are hidden from them, regardless of the default HR rules.

Implementation:
  * A new `res.groups` record: `dsl_employee_only.group_basic_user`.
  * `ir.model.access` entries granting the group read access to hr.employee.
  * Global `ir.rule` records that, when (and only when) the current user
    is in Basic User, force the domain `[('user_id', '=', user.id)]`.
    """,
    'author': 'Azharul Amin Mulla',
    'category': 'Human Resources/Employees',
    'depends': ['hr'],
    'data': [
        'security/employee_groups.xml',
        'security/ir.model.access.csv',
        'security/employee_rules.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
