# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class SlosWebsite(http.Controller):
    """
    SLOS public marketing website controller.
    - / shows the marketing homepage to everyone (public + logged-in).
    - Post-login redirect to /web or /my is handled by Odoo login natively.
    - /odoo/website (website builder) is unsupported for standalone pages.
    """

    # -- Homepage --------------------------------------------------------------
    @http.route("/", type="http", auth="public", website=True, sitemap=False)
    def homepage(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_home", {})

    # -- Nav pages -------------------------------------------------------------
    @http.route("/platform", type="http", auth="public", website=True)
    def platform(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_platform", {})

    @http.route("/modules", type="http", auth="public", website=True)
    def modules(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_modules", {})

    @http.route("/solutions", type="http", auth="public", website=True)
    def solutions(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solutions", {})

    @http.route("/industries", type="http", auth="public", website=True)
    def industries(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industries", {})

    @http.route("/ai", type="http", auth="public", website=True)
    def ai_hub(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_ai", {})

    @http.route("/pricing", type="http", auth="public", website=True)
    def pricing(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_pricing", {})

    @http.route("/resources", type="http", auth="public", website=True)
    def resources(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_resources", {})

    # -- Company pages ---------------------------------------------------------
    @http.route("/about", type="http", auth="public", website=True)
    def about(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_about", {})

    @http.route("/contact", type="http", auth="public", website=True)
    def contact(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_contact", {})

    @http.route("/contact/submit", type="http", auth="public", website=True, methods=["POST"], csrf=True)
    def contact_submit(self, contact_name="", contact_email="", contact_phone="",
                       contact_facility="", contact_subject="", contact_message="", **kwargs):
        # ── Save to res.partner (public-safe via sudo) ──────────────────────
        try:
            Partner = request.env['res.partner'].sudo()
            vals = {
                'slos_facility_type':    contact_facility or False,
                'slos_enquiry_subject':  contact_subject,
                'slos_enquiry_message':  contact_message,
                'slos_website_lead':     True,
            }
            existing = Partner.search([('email', '=', contact_email)], limit=1) if contact_email else None
            if existing:
                if contact_phone and not existing.phone:
                    vals['phone'] = contact_phone
                existing.write(vals)
            else:
                vals.update({
                    'name':    contact_name or 'Website Enquiry',
                    'email':   contact_email,
                    'phone':   contact_phone,
                    'comment': f"Subject: {contact_subject}\n\n{contact_message}",
                    'customer_rank': 1,
                })
                Partner.create(vals)
        except Exception:
            pass  # never block the user

        # ── Also try CRM if installed ────────────────────────────────────────
        try:
            request.env["crm.lead"].sudo().create({
                "name":         contact_subject or f"Enquiry from {contact_name}",
                "contact_name": contact_name,
                "email_from":   contact_email,
                "phone":        contact_phone,
                "description":  f"Facility: {contact_facility}\n\n{contact_message}",
            })
        except Exception:
            pass

        return request.redirect("/contact?submitted=1")


    # -- Legal pages -----------------------------------------------------------
    @http.route("/privacy", type="http", auth="public")
    def privacy(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_privacy", {})

    @http.route("/terms", type="http", auth="public")
    def terms(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_terms", {})

    @http.route("/accessibility", type="http", auth="public")
    def accessibility(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_accessibility", {})

    @http.route("/security", type="http", auth="public")
    def security(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_security", {})

    # -- Industry detail pages ------------------------------------------------
    @http.route("/industries/hall", type="http", auth="public", website=True)
    def industry_hall(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industry_hall", {})

    @http.route("/industries/university-residence", type="http", auth="public", website=True)
    def industry_university(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industry_university", {})

    @http.route("/industries/hostel-coliving", type="http", auth="public", website=True)
    def industry_hostel(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industry_hostel", {})

    @http.route("/industries/apartment", type="http", auth="public", website=True)
    def industry_apartment(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industry_apartment", {})

    @http.route("/industries/hotel-housing", type="http", auth="public", website=True)
    def industry_hotel(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_industry_hotel", {})

    # -- Solution detail pages ------------------------------------------------
    @http.route("/solutions/resident", type="http", auth="public", website=True)
    def solution_resident(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_resident", {})

    @http.route("/solutions/guardian", type="http", auth="public", website=True)
    def solution_guardian(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_guardian", {})

    @http.route("/solutions/operations", type="http", auth="public", website=True)
    def solution_operations(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_operations", {})

    @http.route("/solutions/provost", type="http", auth="public", website=True)
    def solution_provost(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_provost", {})

    @http.route("/solutions/finance", type="http", auth="public", website=True)
    def solution_finance(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_finance", {})

    @http.route("/solutions/management", type="http", auth="public", website=True)
    def solution_management(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_management", {})

    @http.route("/solutions/provider", type="http", auth="public", website=True)
    def solution_provider(self, **kwargs):
        return request.render("dsl_sl_master_website.slos_solution_provider", {})
