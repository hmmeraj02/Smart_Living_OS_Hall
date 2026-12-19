# -*- coding: utf-8 -*-
from . import models
from . import controllers


def post_init_hook(env):
    """Map accounts to the seeded layers and tag existing entries with their hall."""
    env['account.journal'].search([('type', '=', 'general'), '|', ('code', '=', 'OPEJ'),
                                   ('name', 'ilike', 'opening')]).write({'dsl_is_opening': True})
    env['account.account'].action_dsl_remap_layers()
    env['account.move']._dsl_backfill_halls()
