from odoo import api, fields, models, tools, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

import logging
_logger = logging.getLogger(__name__)

class task_wizard(models.Model):
    _name= 'dsl.task.wizard'
    _description = "Task Wizard"

    name = fields.Char('Task Name')
    project_id = fields.Many2one('project.project','Project')
    user_id = fields.Many2one('res.users','Assigned To')
    planned_hours = fields.Float('Planned Hours')
    description = fields.Html('Description')
    tag_ids = fields.Many2many('project.tags')
    deadline_date = fields.Date('Deadline Date')

    general_task = fields.Selection([('general','General'),('project','Project')],string="Task Type",default="general")

    @api.onchange('general_task')
    def onchange_general_task(self):
        if self.general_task == 'general':
            project_id = self.env.ref('dsl_task_timesheet.default_General_project_task')
            self.project_id = project_id.id
        else:
            self.project_id = False

    @api.model 
    def default_get(self, flds): 
        result = super(task_wizard, self).default_get(flds)
        suport_ticket_id = self.env['support.ticket'].browse(self._context.get('active_id'))
        result['name'] = suport_ticket_id.name
        result['description'] = suport_ticket_id.description
        result['deadline_date'] = datetime.now()
        if suport_ticket_id.project_id:
            result['project_id'] = suport_ticket_id.project_id.id
        if suport_ticket_id.user_id:
            result['user_id'] = suport_ticket_id.user_id.id
        return result
    
    def create_task(self):
        support_ticket_id = self.env['support.ticket'].browse(self._context.get('active_id'))
        project_task_obj  = self.env['project.task']
        list_of_tag = []
        for tag in self.tag_ids:
            list_of_tag.append(tag.id)
        vals = {
            'name': self.name,
            'general_task': self.general_task,
            'project_id': self.project_id.id if self.project_id else False,
            'user_ids': [(6, 0, [self.user_id.id])] if self.user_id else False,
            'tag_ids': [(6, 0, list_of_tag)],
            'ticket_id': support_ticket_id.id,
            'description': self.description,
            'allocated_hours': self.planned_hours,
            'date_deadline': self.deadline_date
        }
        project_task = project_task_obj.create(vals)
        return project_task
    
