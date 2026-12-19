# -*- coding: utf-8 -*-

from . import models


def post_init_hook(env):
    env['hr.attendance']._recompute_all_validated_overtime_hours()
