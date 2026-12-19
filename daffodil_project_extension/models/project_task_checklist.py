# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class CheckList(models.Model):
    _name = 'check.list'
    _description = 'Task Checklist Item'
    _order = 'sequence, id'

    task_id = fields.Many2one(
        'project.task', string="Task", required=True, ondelete='cascade', index=True
    )
    name = fields.Char(string="Work Title", required=True)
    name_work = fields.Char(related='name', readonly=False, string="Name Work")
    description = fields.Text(string="Description")
    sequence = fields.Integer(string="Sequence", default=10)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('progress', 'In Progress'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], string="Status", default='draft')

    def action_done(self):
        self.write({'status': 'done'})

    def action_cancel(self):
        self.write({'status': 'cancel'})

    def action_progress(self):
        self.write({'status': 'progress'})

    def action_reset(self):
        self.write({'status': 'draft'})

    # Compatibility methods for v13 names
    def do_accept(self):
        return self.action_done()

    def do_cancel(self):
        return self.action_cancel()

    def do_progress(self):
        return self.action_progress()

    def do_set_to(self):
        return self.action_reset()


class ProjectTask(models.Model):
    _inherit = 'project.task'

    check_box = fields.Boolean(string="Checklist Enabled", default=False)
    info_checklist = fields.One2many(
        'check.list', 'task_id', string="Checklist Items"
    )
    progress_rate = fields.Integer(
        string="Checklist Progress", compute="_compute_checklist_progress", store=True
    )
    checklist_total = fields.Integer(
        string="Total Checklist Items", compute="_compute_checklist_progress", store=True
    )
    checklist_done = fields.Integer(
        string="Done Checklist Items", compute="_compute_checklist_progress", store=True
    )
    maximum_rate = fields.Integer(string="Maximum Rate", default=100)

    @api.depends('info_checklist.status')
    def _compute_checklist_progress(self):
        for task in self:
            total = len(task.info_checklist)
            done = sum(1 for item in task.info_checklist if item.status == 'done')
            cancel = sum(1 for item in task.info_checklist if item.status == 'cancel')
            task.checklist_total = total
            task.checklist_done = done

            if not total:
                task.progress_rate = 0
                continue

            active_total = total - cancel
            if active_total <= 0:
                task.progress_rate = 100 if done > 0 else 0
            else:
                task.progress_rate = int(round((done / active_total) * 100))
