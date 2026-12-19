# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)


class JobSummaryWizard(models.TransientModel):
    _name = 'job.summary.wizard'
    _description = 'Job Summary Wizard'


class JobSummaryItemsWizard(models.TransientModel):
    _name = 'job.summary.items.wizard'
    _description = 'Job Summary Items Wizard'


class JobSummaryApproverWizard(models.TransientModel):
    _name = 'job.summary.approver.wizard'
    _description = 'Job Summary Approver Wizard'


class BillAdjustmentAttachmentWizard(models.TransientModel):
    _name = 'bill.adjustment.attachment.wizard'
    _description = 'Bill Adjustment Attachment Wizard'

    bill_id = fields.Many2one('bill.adjustment', string='Bill Adjustment', required=True)
    file = fields.Binary('File', required=True)
    file_name = fields.Char('File Name')

    def action_upload_file(self):
        """Upload the file as an attachment and log it in the chatter."""
        self.ensure_one()
        if self.file:
            attachment = self.env['ir.attachment'].create({
                'name': self.file_name or 'attachment',
                'datas': self.file,
                'res_model': 'bill.adjustment',
                'res_id': self.bill_id.id,
            })
            self.bill_id.message_post(
                body=_("New attachment added: %s") % (self.file_name or 'attachment'),
                attachment_ids=[attachment.id],
            )
        return {'type': 'ir.actions.act_window_close'}
