# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import AccessError


class DslHallOfficerWriteGuard(models.AbstractModel):
    """Hall Officers can read every record but may only update records of
    halls they are responsible for (enforced here instead of an ir.rule)."""
    _name = 'dsl.hall.officer.write.guard'
    _description = 'Hall Officer Own-Hall Write Guard'

    def _hall_guard_halls(self, vals=None):
        """Halls the current user must be responsible for to update this record."""
        self.ensure_one()
        return self.sl_id

    def _check_hall_officer_own_hall(self, vals=None):
        user = self.env.user
        if self.env.su or not user.has_group('dsl_hall_core.group_hall_officer'):
            return
        if any(user.has_group('dsl_hall_core.' + g) for g in (
                'group_hall_admin', 'group_accounts_officer', 'group_hall_provost')):
            return
        for rec in self:
            for hall in rec._hall_guard_halls(vals):
                if user not in hall.responsible_sl_officer_ids:
                    raise AccessError(_(
                        "You can only update records of the hall you are responsible for."))

    def write(self, vals):
        self._check_hall_officer_own_hall(vals)
        return super().write(vals)
