from odoo import models, fields, api, tools

class ApprovalDashboardUnified(models.Model):
    _name = 'approval.dashboard.unified'
    _description = 'Unified Approval Dashboard'
    _auto = False

    name = fields.Char('Bill / Budget / Advance')
    cost_center = fields.Char('Cost Center')
    job_center = fields.Char('Job Center')
    record_type = fields.Char('Type')
    status = fields.Char('Status')
    assign_to_name = fields.Char('Assign To')
    supervisor_name = fields.Char('Forward By')
    proposed_amount = fields.Float('Proposed')
    approved_amount = fields.Float('Approved')
    res_model = fields.Char('Model Name')
    res_id = fields.Integer('Record ID')
    user_id = fields.Many2one('res.users', 'Assign To User')
    forward_to_user_id = fields.Many2one('res.users', 'Forwarded To User')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            DELETE FROM bill_adjustment_approver WHERE ba_note = 'Sent to Accounts for payment processing';
            DELETE FROM cost_advance_approver WHERE note = 'Sent to Accounts for payment processing';
        """)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT 
                    10000000 + js.id AS id,
                    'job.summary' AS res_model,
                    js.id AS res_id,
                    COALESCE(NULLIF(js.name, ''), jc.name, 'Budget Summary') AS name,
                    cost_center.name AS cost_center,
                    jc.name AS job_center,
                    'Budget' AS record_type,
                    CASE WHEN js.state = 'approved' THEN 'Approved' WHEN js.state = 'rejected' THEN 'Rejected' WHEN js.state = 'forwarded' OR js.forward_to_user_id IS NOT NULL THEN 'Forwarded' ELSE 'Draft' END AS status,
                    u1.name AS assign_to_name,
                    (SELECT rp.name FROM job_summary_approver a JOIN res_users ru ON a.user_id = ru.id JOIN res_partner rp ON ru.partner_id = rp.id WHERE a.approver_id = js.id ORDER BY a.id DESC LIMIT 1) AS supervisor_name,
                    js.subtotal AS proposed_amount,
                    js.app_total AS approved_amount,
                    js.user_id AS user_id,
                    js.forward_to_user_id AS forward_to_user_id
                FROM job_summary js
                LEFT JOIN job_create jc ON js.job_create_id = jc.id
                LEFT JOIN job_center cost_center ON js.cost_center_id = cost_center.id
                LEFT JOIN res_users ru1 ON js.user_id = ru1.id
                LEFT JOIN res_partner u1 ON ru1.partner_id = u1.id
                                                
                UNION ALL
                
                SELECT 
                    20000000 + ca.id AS id,
                    'cost.advance' AS res_model,
                    ca.id AS res_id,
                    COALESCE(NULLIF(ca.advance_display_name, ''), jc.name, 'Advance Request') AS name,
                    cost_center.name AS cost_center,
                    jc.name AS job_center,
                    'Advance' AS record_type,
                    CASE WHEN ca.state = 'accounts' THEN 'Accounts' WHEN ca.state = 'payment_ready' THEN 'Payment Ready' WHEN ca.state = 'approved' THEN 'Approved' WHEN ca.state = 'paid' THEN 'Paid' WHEN ca.state = 'rejected' THEN 'Rejected' WHEN ca.state = 'forwarded' OR ca.forward_to_user_id IS NOT NULL THEN 'Forwarded' ELSE 'Draft' END AS status,
                    u1.name AS assign_to_name,
                    (SELECT rp.name FROM cost_advance_approver a JOIN res_users ru ON a.user_id = ru.id JOIN res_partner rp ON ru.partner_id = rp.id WHERE a.approver_id = ca.id ORDER BY a.id DESC LIMIT 1) AS supervisor_name,
                    COALESCE(NULLIF(ca.advance_amount, 0), ca.subtotal, 0) AS proposed_amount,
                    ca.advance_approve AS approved_amount,
                    ca.user_id AS user_id,
                    ca.forward_to_user_id AS forward_to_user_id
                FROM cost_advance ca
                LEFT JOIN job_create jc ON ca.name_job_create = jc.id
                LEFT JOIN job_center cost_center ON ca.name_job_center = cost_center.id
                LEFT JOIN res_users ru1 ON ca.user_id = ru1.id
                LEFT JOIN res_partner u1 ON ru1.partner_id = u1.id
                                                
                UNION ALL
                
                SELECT 
                    30000000 + ba.id AS id,
                    'bill.adjustment' AS res_model,
                    ba.id AS res_id,
                    COALESCE(NULLIF(ba.name, ''), ba.ref_no, jc.name, 'Bill / Adjustment') AS name,
                    cost_center.name AS cost_center,
                    jc.name AS job_center,
                    CASE WHEN ba.bill_type = 'adjustment' THEN 'Adjustment' ELSE 'Bill' END AS record_type,
                    CASE WHEN ba.state = 'accounts' THEN 'Accounts' WHEN ba.state = 'payment_ready' THEN 'Payment Ready' WHEN ba.state = 'approved' THEN 'Approved' WHEN ba.state = 'paid' THEN 'Paid' WHEN ba.state = 'rejected' THEN 'Rejected' WHEN ba.state = 'forwarded' OR ba.forward_to_user_id IS NOT NULL THEN 'Forwarded' ELSE 'Draft' END AS status,
                    u1.name AS assign_to_name,
                    (SELECT rp.name FROM bill_adjustment_approver a JOIN res_users ru ON a.user_id = ru.id JOIN res_partner rp ON ru.partner_id = rp.id WHERE a.approver_id = ba.id ORDER BY a.id DESC LIMIT 1) AS supervisor_name,
                    COALESCE(NULLIF(ba.payable_amount, 0), ba.subtotal, 0) AS proposed_amount,
                    COALESCE(NULLIF(ba.approved_amount, 0), ba.payable_amount) AS approved_amount,
                    ba.user_id AS user_id,
                    ba.forward_to_user_id AS forward_to_user_id
                FROM bill_adjustment ba
                LEFT JOIN job_create jc ON ba.job_id = jc.id
                LEFT JOIN job_center cost_center ON ba.job_center_id = cost_center.id
                LEFT JOIN res_users ru1 ON ba.user_id = ru1.id
                LEFT JOIN res_partner u1 ON ru1.partner_id = u1.id
            )
        """ % self._table)
        
    def action_open_record(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.res_model,
            'res_id': self.res_id,
            'view_mode': 'form',
            'target': 'current',
        }
