# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningSessionActivateWizard(models.TransientModel):
    _name = 'dsl.sl.dining.session.activate.wizard'
    _description = 'Set Cron Execution Date & Time'

    session_id = fields.Many2one(
        'dsl.sl.dining.session',
        string='Session',
        required=True,
        readonly=True,
    )
    next_call = fields.Datetime(
        string='First Execution Date & Time',
        required=True,
        default=lambda self: fields.Datetime.now(),
        help='The cron will execute at this date/time, then every 1 day after that.',
    )

    def action_confirm(self):
        """Activate the session and set/update the cron's next execution time."""
        self.ensure_one()
        session = self.session_id

        session.state = 'active'

        if not session.cron_id:
            cron = self.env['ir.cron'].sudo().create({
                'name': f'Dining Daily Order: {session.name} ({session.code})',
                'model_id': self.env['ir.model']._get_id('dsl.sl.dining.session'),
                'state': 'code',
                'code': (
                    f'env["dsl.sl.dining.session"]'
                    f'.browse({session.id})'
                    f'._create_daily_order_for_session()'
                ),
                'interval_number': 1,
                'interval_type': 'days',
                'nextcall': self.next_call,
                'active': True,
            })
            session.cron_id = cron
        else:
            # Re-activating from hold: update nextcall and re-enable
            session.cron_id.sudo().write({
                'active': True,
                'nextcall': self.next_call,
            })

        return {'type': 'ir.actions.act_window_close'}
