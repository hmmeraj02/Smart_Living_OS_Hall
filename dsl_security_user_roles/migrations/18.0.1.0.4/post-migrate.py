# -*- coding: utf-8 -*-
"""
Superseded by 18.0.1.0.5 (unified Access Control category with User & Manager levels).
Kept as a safe no-op so upgrades jumping directly from 18.0.1.0.3 -> 18.0.1.0.5
do not strip and re-add groups unnecessarily.
"""


def migrate(cr, version):
    return
