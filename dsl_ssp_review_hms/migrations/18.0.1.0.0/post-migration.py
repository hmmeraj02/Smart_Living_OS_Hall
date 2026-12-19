from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Rebuild derived totals after the database's core accounting migration."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['ssp.review.dashboard'].with_context(before_mail=True).generate_summary_data()
