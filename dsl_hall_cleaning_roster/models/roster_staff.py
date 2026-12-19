# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from .roster_constants import (
    DAY_BN,
    DAY_ORDER,
    DAY_SHORT_BN,
    WEEKDAYS,
    floor_bn_label,
    to_bn_num,
)
from .roster_post import REGULAR_POST_TYPES


class DslHallCleaningStaff(models.Model):
    _name = 'dsl.hall.cleaning.staff'
    _description = 'Hall Cleaning Staff Assignment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'hall_id, sl asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall / Building', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', related='hall_id.company_id', store=True, readonly=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='HR Employee (No Login Needed)',
        ondelete='set null',
        tracking=True,
        help="Optional link to HR Employee record. Cleaners do not require Odoo user accounts.",
    )
    sl = fields.Integer(string='SL', required=True, default=1)
    name = fields.Char(string='Name (English)', required=True, tracking=True)
    name_bn = fields.Char(string='Name (Bangla)', required=True, tracking=True)
    employee_id_code = fields.Char(string='Employee ID', required=True, tracking=True, index=True)
    post_id = fields.Many2one(
        'dsl.hall.cleaning.post',
        string='Assigned Post / Zone',
        domain="[('hall_id', '=', hall_id)]",
        ondelete='restrict',
        tracking=True,
    )
    floor_key = fields.Char(string='Post Key', required=True, index=True, tracking=True)
    assigned_role = fields.Char(string='Assigned Role (EN)')
    assigned_role_bn = fields.Char(string='Assigned Role (BN)', tracking=True)
    weekly_off = fields.Selection(
        WEEKDAYS,
        string='Permanent Weekly Off',
        required=True,
        default='Friday',
        tracking=True,
        help="Permanent weekly off-day; preserved across monthly post rotations.",
    )
    weekly_off_bn = fields.Char(string='Weekly Off (BN)', compute='_compute_weekly_off_bn', store=True)
    designated_substitute = fields.Char(string='Substitute (EN)')
    designated_substitute_bn = fields.Char(string='Substitute (BN)')
    substitute_id_code = fields.Char(string='Substitute ID')
    duty_category = fields.Char(string='Duty Category (EN)')
    duty_category_bn = fields.Char(string='Duty Category (BN)')
    auxiliary_responsibility = fields.Text(string='Auxiliary Responsibility (EN)')
    auxiliary_responsibility_bn = fields.Text(string='Auxiliary Responsibility (BN)')
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hall_emp_code_unique', 'unique(hall_id, employee_id_code)', 'Employee ID must be unique per Hall!'),
    ]

    @api.depends('weekly_off')
    def _compute_weekly_off_bn(self):
        for rec in self:
            rec.weekly_off_bn = DAY_BN.get(rec.weekly_off, '')

    @api.depends('name', 'name_bn', 'employee_id_code')
    def _compute_display_name(self):
        for rec in self:
            nm = rec.name or rec.name_bn or ''
            rec.display_name = f"{nm} ({rec.employee_id_code or ''})"

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.employee_id:
            self.name = self.employee_id.name
            if self.employee_id.name_bn:
                self.name_bn = self.employee_id.name_bn
            elif not self.name_bn:
                self.name_bn = self.employee_id.name
            if self.employee_id.cleaner_id_code:
                self.employee_id_code = self.employee_id.cleaner_id_code
            if self.employee_id.cleaner_weekly_off:
                self.weekly_off = self.employee_id.cleaner_weekly_off

    @api.onchange('post_id')
    def _onchange_post_id(self):
        if self.post_id:
            self.floor_key = self.post_id.code
            self.assigned_role = self.post_id.name
            self.assigned_role_bn = self.post_id.name_bn or self.post_id.name

    @api.model_create_multi
    def create(self, vals_list):
        Post = self.env['dsl.hall.cleaning.post']
        for vals in vals_list:
            if vals.get('post_id') and not vals.get('floor_key'):
                post = Post.browse(vals['post_id'])
                if post.exists():
                    vals['floor_key'] = post.code
            elif vals.get('floor_key') and vals.get('hall_id') and not vals.get('post_id'):
                post = Post.search([('hall_id', '=', vals['hall_id']), ('code', '=', vals['floor_key'])], limit=1)
                if post:
                    vals['post_id'] = post.id
        records = super().create(vals_list)
        records._ensure_hr_employees()
        return records

    def write(self, vals):
        Post = self.env['dsl.hall.cleaning.post']
        if vals.get('post_id') and 'floor_key' not in vals:
            post = Post.browse(vals['post_id'])
            if post.exists():
                vals['floor_key'] = post.code
        res = super().write(vals)
        if any(k in vals for k in ('name', 'name_bn', 'weekly_off', 'employee_id_code')):
            self._sync_hr_employees()
        return res

    def _ensure_hr_employees(self):
        """Auto-link or create an HR employee record (without res.users) for cleaners."""
        Employee = self.env['hr.employee'].sudo()
        for rec in self:
            if rec.employee_id:
                continue
            emp = False
            if rec.employee_id_code:
                emp = Employee.search([
                    '|',
                    ('cleaner_id_code', '=', rec.employee_id_code),
                    ('barcode', '=', rec.employee_id_code),
                ], limit=1)
            if not emp:
                emp = Employee.create({
                    'name': rec.name,
                    'name_bn': rec.name_bn,
                    'is_hall_cleaner': True,
                    'cleaner_id_code': rec.employee_id_code,
                    'cleaner_weekly_off': rec.weekly_off,
                    'hall_sl_id': rec.hall_id.id,
                    'company_id': rec.company_id.id or self.env.company.id,
                })
            else:
                emp.write({
                    'is_hall_cleaner': True,
                    'name_bn': rec.name_bn or emp.name_bn,
                    'cleaner_weekly_off': rec.weekly_off,
                    'hall_sl_id': rec.hall_id.id,
                })
            rec.with_context(skip_emp_sync=True).write({'employee_id': emp.id})

    def _sync_hr_employees(self):
        if self.env.context.get('skip_emp_sync'):
            return
        for rec in self:
            if rec.employee_id:
                rec.employee_id.sudo().write({
                    'name': rec.name,
                    'name_bn': rec.name_bn,
                    'cleaner_id_code': rec.employee_id_code,
                    'cleaner_weekly_off': rec.weekly_off,
                    'hall_sl_id': rec.hall_id.id,
                    'is_hall_cleaner': True,
                })

    @staticmethod
    def _is_regular_staff(staff):
        if staff.post_id:
            return staff.post_id.post_type in REGULAR_POST_TYPES
        fk = staff.floor_key or ''
        return not (fk.startswith('REL_') or fk.startswith('SQUAD_'))

    @staticmethod
    def _match_cost(candidate, target_staff):
        fk = candidate.floor_key or ''
        target_post = target_staff.post_id
        if fk.startswith('REL_') or (candidate.post_id and candidate.post_id.post_type == 'reliever'):
            if candidate.post_id and target_post and candidate.post_id.preferred_post_ids:
                return 0 if target_post in candidate.post_id.preferred_post_ids else 1
            return 0
        if fk.startswith('SQUAD_') or (candidate.post_id and candidate.post_id.post_type == 'squad'):
            if candidate.post_id and target_post:
                prefs = candidate.post_id.preferred_post_ids or candidate.post_id.squad_zone_post_ids
                if prefs:
                    return 10 if target_post in prefs else 11
            return 10
        return 100

    @api.model
    def recompute_all_substitutes(self, hall=None):
        """Per-hall optimal minimum-cost bipartite substitute matcher for weekly off-days."""
        if hall is None:
            halls = self.search([('active', '=', True)]).mapped('hall_id')
            result = {}
            for h in halls:
                result[h.id] = self.recompute_all_substitutes(hall=h)
            return result

        staff_list = self.search([('hall_id', '=', hall.id), ('active', '=', True)], order='sl asc')
        if not staff_list:
            return {}

        by_floor = {s.floor_key: s for s in staff_list}
        day_assignments = {}

        for day in DAY_ORDER:
            off_staff = [s for s in staff_list if self._is_regular_staff(s) and s.weekly_off == day]
            candidates = [
                s for s in staff_list
                if not self._is_regular_staff(s) and s.weekly_off != day
            ]
            best_assignment = None
            best_cost = float('inf')
            used = set()
            current = []

            def backtrack(idx, cost):
                nonlocal best_assignment, best_cost
                if cost >= best_cost:
                    return
                if idx == len(off_staff):
                    best_cost = cost
                    best_assignment = list(current)
                    return
                for c_idx, cand in enumerate(candidates):
                    if c_idx not in used:
                        used.add(c_idx)
                        current.append(cand.floor_key)
                        backtrack(idx + 1, cost + self._match_cost(cand, off_staff[idx]))
                        current.pop()
                        used.remove(c_idx)

            backtrack(0, 0)
            mapping = {}
            if best_assignment:
                for st, rel_fk in zip(off_staff, best_assignment):
                    mapping[st.floor_key] = rel_fk
            day_assignments[day] = mapping

        for staff in staff_list:
            fk = staff.floor_key or ''
            day_bn = DAY_BN.get(staff.weekly_off, '')
            if self._is_regular_staff(staff):
                sub_fk = day_assignments.get(staff.weekly_off, {}).get(fk)
                sub = by_floor.get(sub_fk) if sub_fk else False
                if sub:
                    if sub.floor_key.startswith('REL_'):
                        role_tag = f"রিলিভার-{to_bn_num(sub.floor_key[4:])}"
                        role_en = f"Reliever-{sub.floor_key[4:]}"
                    else:
                        role_tag = f"সহায়ক কর্মী-{to_bn_num(sub.floor_key[6:])}"
                        role_en = f"Squad-{sub.floor_key[6:]}"
                    staff.write({
                        'designated_substitute': f"{sub.name} ({role_en})",
                        'designated_substitute_bn': f"{sub.name_bn} ({role_tag})",
                        'substitute_id_code': sub.employee_id_code,
                    })
                else:
                    staff.write({
                        'designated_substitute': 'Unassigned',
                        'designated_substitute_bn': 'বদলি নির্ধারিত হয়নি',
                        'substitute_id_code': '',
                    })
            else:
                cover_bn = []
                cover_en = []
                for d in DAY_ORDER:
                    for reg_fk, rel_fk in day_assignments.get(d, {}).items():
                        if rel_fk == fk:
                            cover_bn.append(f"{DAY_SHORT_BN[d]}: {floor_bn_label(reg_fk)}")
                            reg_st = by_floor.get(reg_fk)
                            reg_en = reg_st.post_id.name if reg_st and reg_st.post_id else reg_fk
                            cover_en.append(f"{d[:3]}: {reg_en}")
                off_regular_count = len([
                    s for s in staff_list if self._is_regular_staff(s) and s.weekly_off == staff.weekly_off
                ])
                sub_bn = (
                    f"{day_bn} সাপ্তাহিক ছুটি"
                    if off_regular_count
                    else f"{day_bn} সাপ্তাহিক ছুটি (সেদিন সকল তলার নিয়মিত কর্মী কর্মরত থাকেন)"
                )
                vals = {
                    'designated_substitute': f"{staff.weekly_off} Weekly Off",
                    'designated_substitute_bn': sub_bn,
                    'substitute_id_code': 'ALL_REGULAR' if fk.startswith('REL_') else 'SQUAD_ROTATION',
                }
                if fk.startswith('REL_'):
                    rel_num = fk[4:]
                    vals['assigned_role'] = f"Reliever {rel_num} ({', '.join(cover_en) or 'Emergency Relief'})"
                    vals['assigned_role_bn'] = f"রিলিভার-{to_bn_num(rel_num)} ({', '.join(cover_bn) or 'জরুরি বদলি'})"
                    vals['auxiliary_responsibility'] = (
                        f"Full daily relief duty — {', '.join(cover_en)}; emergency backup on other days"
                        if cover_en else 'Emergency relief & support'
                    )
                    vals['auxiliary_responsibility_bn'] = (
                        f"ছুটিতে থাকা কর্মীর পূর্ণাঙ্গ প্রাত্যহিক দায়িত্ব পালন — {', '.join(cover_bn)}; অন্যদিন জরুরি বদলি ও সহায়তা"
                        if cover_bn else 'জরুরি বদলি ও সহায়তা'
                    )
                elif fk.startswith('SQUAD_'):
                    base_aux_bn = (staff.auxiliary_responsibility_bn or '').split('; বদলি দায়িত্ব:')[0]
                    base_aux_en = (staff.auxiliary_responsibility or '').split('; Relief duty:')[0]
                    vals['auxiliary_responsibility_bn'] = (
                        f"{base_aux_bn}; বদলি দায়িত্ব: {', '.join(cover_bn)}" if cover_bn else base_aux_bn
                    )
                    vals['auxiliary_responsibility'] = (
                        f"{base_aux_en}; Relief duty: {', '.join(cover_en)}" if cover_en else base_aux_en
                    )
                staff.write(vals)
        return day_assignments
