# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class MaintenanceStage(models.Model):
    _inherit = 'maintenance.stage'

    stage_type = fields.Selection([
        ('new', 'New Request'),
        ('progress', 'In Progress'),
        ('pending', 'Pending'),
        ('done', 'Completed')
    ], string="Stage Type")


class MaintenanceTeam(models.Model):
    _inherit = 'maintenance.team'

    member_ids = fields.Many2many(
        'hr.employee',
        'maintenance_team_hr_employee_rel',
        'team_id',
        'employee_id',
        string="Team Members",
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]"
    )


class MaintenanceEquipmentCategory(models.Model):
    _inherit = 'maintenance.equipment.category'

    new_request_count = fields.Integer(compute='_compute_stage_type_counts', string="New Requests")
    in_progress_count = fields.Integer(compute='_compute_stage_type_counts', string="In Progress")
    pending_count = fields.Integer(compute='_compute_stage_type_counts', string="Pending")
    completed_count = fields.Integer(compute='_compute_stage_type_counts', string="Completed")

    @api.depends('maintenance_ids.stage_id', 'maintenance_ids.stage_id.stage_type')
    def _compute_stage_type_counts(self):
        for category in self:
            requests = category.maintenance_ids
            category.new_request_count = len(requests.filtered(lambda r: r.stage_id.stage_type == 'new'))
            category.in_progress_count = len(requests.filtered(lambda r: r.stage_id.stage_type == 'progress'))
            category.pending_count = len(requests.filtered(lambda r: r.stage_id.stage_type == 'pending'))
            category.completed_count = len(requests.filtered(lambda r: r.stage_id.stage_type == 'done'))


class MaintenanceEquipmentTeamLine(models.Model):
    _name = "maintenance.equipment.team.line"
    _description = "Equipment Execution Team Line"

    name = fields.Char(string="Team Name")
    equipment_id = fields.Many2one('maintenance.equipment', string="Equipment", ondelete='cascade')
    team_ids = fields.Many2many('maintenance.team', string="Maintenance Teams")
    responsible_employee_id = fields.Many2one('hr.employee', string="Responsible Person")
    member_ids = fields.Many2many('hr.employee', compute='_compute_member_ids', string="Team Members")

    @api.depends('team_ids.member_ids')
    def _compute_member_ids(self):
        for line in self:
            line.member_ids = line.team_ids.mapped('member_ids')

    extra_member_ids = fields.Many2many(
        'hr.employee',
        'equipment_team_line_extra_employee_rel',
        'line_id',
        'employee_id',
        string="Extra Members"
    )

    @api.constrains('extra_member_ids', 'team_ids')
    def _check_extra_member_ids(self):
        for line in self:
            all_team_users = line.team_ids.mapped('member_ids')
            duplicate_users = line.extra_member_ids & all_team_users
            if duplicate_users:
                raise ValidationError(_(
                    "Extra Members must be outside the selected maintenance team: %s"
                    % ", ".join(duplicate_users.mapped('name'))
                ))


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    equipment_team_line_ids = fields.One2many(
        'maintenance.equipment.team.line',
        'equipment_id',
        string="Execution Teams"
    )


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"
    _description = "Maintenance Requests"

    code = fields.Char(string="Ticket Code", readonly=True, copy=False, default=lambda self: _('New'))
    maintenance_team_id = fields.Many2one('maintenance.team', required=False)
    
    custom_employee_name = fields.Char(string='Request By', compute='_compute_custom_names', compute_sudo=True)
    custom_responsible_name = fields.Char(string='Responsible Person', compute='_compute_custom_names', compute_sudo=True)

    @api.depends('employee_id', 'responsible_employee_id')
    def _compute_custom_names(self):
        for request in self:
            req_sudo = request.sudo()
            if req_sudo.employee_id:
                emp = req_sudo.employee_id
                emp_id = str(getattr(emp, 'employee_id', False) or "-")
                if len(emp_id) > 4:
                    emp_id = emp_id[-4:]
                request.custom_employee_name = "(%s) %s" % (emp_id, emp.name)
            else:
                request.custom_employee_name = False
                
            if req_sudo.responsible_employee_id:
                request.custom_responsible_name = req_sudo.responsible_employee_id.name
            else:
                request.custom_responsible_name = False

    category_id = fields.Many2one(
        'maintenance.equipment.category',
        string='Category',
        store=True,
        readonly=False,
        related=False,
        index=True,
    )
    equipment_team_line_id = fields.Many2one(
        'maintenance.equipment.team.line',
        string="Request To",
        domain="[('equipment_id', '!=', False), ('equipment_id', '=', equipment_id)]"
    )
    description_html = fields.Html(
        string="Description",
        compute='_compute_description_html',
        inverse='_inverse_description_html',
        store=True,
    )
    responsible_employee_id = fields.Many2one(
        'hr.employee',
        string="Responsible Person",
        index=True,
    )

    def _compute_description_html(self):
        for req in self:
            req.description_html = req.description

    def _inverse_description_html(self):
        for req in self:
            req.description = req.description_html

    def init(self):
        self.env.cr.execute("""
            UPDATE maintenance_request request
               SET responsible_employee_id = employee.id
              FROM hr_employee employee
             WHERE request.user_id = employee.user_id
               AND request.responsible_employee_id IS NULL
        """)
        super(MaintenanceRequest, self).init()

    @api.model
    def _employee_from_user(self, user):
        if not user:
            return self.env['hr.employee']
        return self.env['hr.employee'].sudo().search([
            ('user_id', '=', user.id),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', self.env.company.id),
        ], limit=1)

    @api.model
    def _prepare_equipment_values(self, equipment, vals=None):
        vals = dict(vals or {})
        if equipment:
            vals.setdefault('category_id', equipment.category_id.id or False)
            vals.setdefault('maintenance_team_id', equipment.maintenance_team_id.id or False)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', _('New')) == _('New'):
                vals['code'] = self.env['ir.sequence'].next_by_code('maintenance.request') or _('New')
            if vals.get('equipment_id'):
                equipment = self.env['maintenance.equipment'].browse(vals['equipment_id'])
                vals.update(self._prepare_equipment_values(equipment, vals))
            if vals.get('responsible_employee_id'):
                employee = self.env['hr.employee'].sudo().browse(vals['responsible_employee_id'])
                vals['user_id'] = employee.user_id.id or False
            elif vals.get('user_id'):
                vals['responsible_employee_id'] = self._employee_from_user(
                    self.env['res.users'].browse(vals['user_id'])
                ).id or False
        requests = super().create(vals_list)
        requests._add_custom_followers()
        return requests

    def write(self, vals):
        vals = dict(vals)
        if vals.get('equipment_id'):
            equipment = self.env['maintenance.equipment'].browse(vals['equipment_id'])
            vals.update(self._prepare_equipment_values(equipment, vals))
        
        if 'responsible_employee_id' in vals:
            if vals['responsible_employee_id']:
                employee = self.env['hr.employee'].sudo().browse(vals['responsible_employee_id'])
                vals['user_id'] = employee.user_id.id or False
            else:
                vals['user_id'] = False
        elif 'user_id' in vals:
            if vals['user_id']:
                vals['responsible_employee_id'] = self._employee_from_user(
                    self.env['res.users'].browse(vals['user_id'])
                ).id or False
            else:
                vals['responsible_employee_id'] = False

        res = super().write(vals)

        if 'category_id' in vals and 'equipment_id' not in vals:
            category_id = vals['category_id']
            for request in self:
                if request.equipment_id and request.equipment_id.category_id.id != category_id:
                    super(MaintenanceRequest, request).write({
                        'equipment_id': False,
                        'maintenance_team_id': False,
                    })

        return res

    @api.onchange('category_id')
    def _onchange_request_category_id(self):
        domain = {'equipment_id': []}
        if self.category_id:
            domain['equipment_id'] = [('category_id', '=', self.category_id.id)]
            if self.equipment_id and self.equipment_id.category_id != self.category_id:
                self.equipment_id = False
                self.maintenance_team_id = False
            elif not self.equipment_id:
                self.maintenance_team_id = False
        else:
            self.equipment_id = False
            self.maintenance_team_id = False
        return {'domain': domain}

    def _add_custom_followers(self):
        for request in self:
            req_sudo = request.sudo()
            partner_ids = set()
            
            # 1. Request By (Creator)
            if req_sudo.employee_id and req_sudo.employee_id.user_id:
                partner_ids.add(req_sudo.employee_id.user_id.partner_id.id)
            elif req_sudo.owner_user_id:
                partner_ids.add(req_sudo.owner_user_id.partner_id.id)
                
            # 2. Responsible Person
            if req_sudo.responsible_employee_id and req_sudo.responsible_employee_id.user_id:
                partner_ids.add(req_sudo.responsible_employee_id.user_id.partner_id.id)
                
            # 3. Execution Team Members (Request To)
            if req_sudo.equipment_team_line_id:
                # Add members from all associated Maintenance Teams
                for team in req_sudo.equipment_team_line_id.team_ids:
                    for member in team.member_ids:
                        if member.user_id:
                            partner_ids.add(member.user_id.partner_id.id)
                # Add extra members
                for member in req_sudo.equipment_team_line_id.extra_member_ids:
                    if member.user_id:
                        partner_ids.add(member.user_id.partner_id.id)
                        
            if partner_ids:
                request.sudo().message_subscribe(partner_ids=list(partner_ids))

    @api.onchange('equipment_id')
    def onchange_equipment_id(self):
        domain = {'equipment_id': []}
        if self.category_id:
            domain['equipment_id'] = [('category_id', '=', self.category_id.id)]
        if self.equipment_id:
            self.category_id = self.equipment_id.category_id
            self.maintenance_team_id = self.equipment_id.maintenance_team_id
        return {'domain': domain}

    @api.onchange('responsible_employee_id')
    def _onchange_responsible_employee_id(self):
        if self.responsible_employee_id:
            self.user_id = self.responsible_employee_id.sudo().user_id
        else:
            self.user_id = False

    @api.onchange('equipment_team_line_id')
    def _onchange_equipment_team_line_id(self):
        if self.equipment_team_line_id:
            if self.equipment_team_line_id.responsible_employee_id:
                self.responsible_employee_id = self.equipment_team_line_id.sudo().responsible_employee_id
            else:
                self.responsible_employee_id = False
        else:
            self.responsible_employee_id = False
