import urllib.parse

from odoo import http, _, fields
from odoo.http import request
from odoo.addons.website.controllers.main import Website


PUBLIC_ROUTES = [
    "/about",
    "/how-it-works",
    "/accommodation/facilities",
    "/fees-payments",
    "/dining",
    "/maintenance",
    "/utilities",
    "/security",
    "/student-life",
    "/policies",
    "/support",
    "/complaints",
    "/emergency",
    "/privacy",
    "/terms",
    "/accessibility",
    "/to-buy",
    "/buy",
]


class CreativeInternationalWebsite(Website):
    """Creative International public website and login behavior for Odoo 18."""

    def _company_values(self):
        company = request.env.company.sudo()
        hall_address = ", ".join(filter(None, [company.street, company.street2, company.city, company.state_id.name, company.country_id.name])) or ""
        return {
            "company": company,
            "hall_phone": company.phone or "",
            "hall_email": company.email or "",
            "hall_address": hall_address,
            "emergency_phone": company.phone or "",
            "whatsapp": company.mobile or "",
        }

    def _student_halls(self):
        """Query all dsl.sl records where SL Type is Student Hall (SH)."""
        if "dsl.sl" in request.env:
            domain = [
                "|",
                ("sl_type_id.search_code", "=", "SH"),
                ("sl_type_id.name", "ilike", "Student Hall"),
            ]
            halls = request.env["dsl.sl"].sudo().search(domain, order="name asc")
            if not halls:
                # Fallback to all active dsl.sl if no SH tag configured yet
                halls = request.env["dsl.sl"].sudo().search([], order="name asc")
            return halls
        return request.env["dsl.sl"].sudo().browse()

    def _student_hall_room_types(self):
        """Query all dsl.room.type records for Student Hall where is_venue and event_venue are False."""
        if "dsl.room.type" in request.env:
            domain = [
                "|",
                ("sl_type_id.search_code", "=", "SH"),
                ("sl_type_id.name", "ilike", "Student Hall"),
            ]
            fields_dict = request.env["dsl.room.type"]._fields
            if "is_venue" in fields_dict:
                domain.append(("is_venue", "=", False))
            if "event_venue" in fields_dict:
                domain.append(("event_venue", "=", False))

            room_types = request.env["dsl.room.type"].sudo().search(
                domain,
                order="sequence asc, name asc" if "sequence" in fields_dict else "name asc",
            )
            if not room_types:
                # Fallback if room types have not been specifically tagged
                fallback_domain = []
                if "is_venue" in fields_dict:
                    fallback_domain.append(("is_venue", "=", False))
                if "event_venue" in fields_dict:
                    fallback_domain.append(("event_venue", "=", False))
                room_types = request.env["dsl.room.type"].sudo().search(fallback_domain, order="name asc")
            return room_types
        return request.env["dsl.room.type"].sudo().browse()

    def _visible_notices(self, limit=None):
        if "dsl.sl.core.notice" in request.env:
            domain = [
                ("is_published", "=", True),
                ("target", "=", "public"),
            ]
            return request.env["dsl.sl.core.notice"].sudo().search(
                domain,
                order="from_date desc, id desc",
                limit=limit,
            )
        return request.env["website"].sudo().browse()

    def _normalized_path(self):
        path = request.httprequest.path.rstrip("/") or "/"
        for lang in request.website.language_ids:
            prefix = "/%s" % lang.url_code
            if path == prefix:
                return "/"
            if path.startswith(prefix + "/"):
                return path[len(prefix):]
        return path

    def _page_registry(self):
        return {
            "/about": {
                "title": _("About Creative International"),
                "eyebrow": _("Student Hall & Residence Services"),
                "intro": _("Creative International provides a governed student-hall environment focused on accommodation, resident support, safety, services and accountable operations."),
                "icon": "fa-building",
                "sections": [
                    (_("Our purpose"), _("Make hall life easier to understand and easier to manage, from application and allocation through daily living, support and checkout.")),
                    (_("Who we serve"), _("Students and residents, applicants, authorized guardians, hall operations, house tutors, finance, management and support teams.")),
                    (_("How we operate"), _("Public information remains separate from private resident records. Authenticated services are role-based, auditable and limited to authorized records.")),
                ],
                "cta_label": _("Explore Accommodation"),
                "cta_url": "/accommodation",
            },
            "/how-it-works": {
                "title": _("How Hall Life Works"),
                "eyebrow": _("From application to checkout"),
                "intro": _("A clear student lifecycle keeps every action, status, payment, service request and decision visible at the right stage."),
                "icon": "fa-random",
                "steps": [
                    (_("1. Discover"), _("Review accommodation, facilities, rules, eligibility and costs.")),
                    (_("2. Apply"), _("Submit the hall application and required information.")),
                    (_("3. Review & Offer"), _("Track review, waitlist, offer and allocation status.")),
                    (_("4. Pay & Confirm"), _("Pay approved dues or deposits and receive evidence.")),
                    (_("5. Check In"), _("Complete orientation, room condition and access setup.")),
                    (_("6. Live in Hall"), _("Use dining, maintenance, utilities, notices, community and support services.")),
                    (_("7. Renew / Transfer"), _("Request renewal or room transfer when eligible.")),
                    (_("8. Check Out"), _("Complete clearance, asset return, access revocation and closure.")),
                ],
                "cta_label": _("Start Hall Application"),
                "cta_url": "/my/hall/allocation/new",
            },
            "/accommodation": {
                "title": _("Accommodation"),
                "eyebrow": _("Room & bed journey"),
                "intro": _("Understand the hall accommodation process, including availability, preference, allocation, transfer, renewal and checkout."),
                "icon": "fa-bed",
                "sections": [
                    (_("Availability"), _("Availability is governed by approved hall inventory and eligibility. The website must not promise a room before an authorized allocation.")),
                    (_("Preference & accessibility"), _("Applicants can state a preferred room option and any accessibility or special support need for review.")),
                    (_("Allocation"), _("Sensitive room or bed changes require authorized review, clear status and an auditable decision trail.")),
                    (_("Renewal, transfer & checkout"), _("Resident requests move through eligibility checks, approval, effective dates, clearance and final reconciliation.")),
                ],
                "cta_label": _("Apply for Hall"),
                "cta_url": "/my/hall/allocation/new",
            },
            "/accommodation/facilities": {
                "title": _("Rooms & Facilities"),
                "eyebrow": _("Everyday hall environment"),
                "intro": _("This page is designed for approved room, floor, common-area and amenity information. Exact inventory, capacity and facility claims should be published only after hall approval."),
                "icon": "fa-home",
                "sections": [
                    (_("Room & bed information"), _("Publish approved room categories, occupancy rules, inclusions and accessibility information.")),
                    (_("Common areas"), _("Show approved study, community and shared-space information with any applicable usage rules.")),
                    (_("Amenities"), _("Keep amenity status, availability and operating guidance current so students know what to expect before applying.")),
                    (_("Condition & assets"), _("At check-in, room condition and issued assets can be acknowledged and later verified during checkout.")),
                ],
                "cta_label": _("See Hall Life Journey"),
                "cta_url": "/how-it-works",
            },
            "/fees-payments": {
                "title": _("Fees & Payments"),
                "eyebrow": _("Clear, traceable resident finance"),
                "intro": _("Explain approved hall dues, deposits, payment methods, receipts, installments, refunds and reconciliation without publishing unapproved prices."),
                "icon": "fa-credit-card",
                "sections": [
                    (_("Approved dues"), _("Only current, authorized fee information should be published. Price or waiver claims require an accountable owner and approval.")),
                    (_("Payment evidence"), _("Residents should receive a transaction reference and receipt for approved payments.")),
                    (_("Refunds & waivers"), _("Refund and waiver actions require defined authority, maker-checker control where applicable and an auditable decision.")),
                    (_("Reconciliation"), _("Finance remains authoritative for invoice, payment and reconciliation records.")),
                ],
                "cta_label": _("Sign In to Your Account"),
                "cta_url": "/web/login",
            },
            "/dining": {
                "title": _("Dining & Food"),
                "eyebrow": _("Daily living services"),
                "intro": _("Provide approved dining information, meal service guidance, feedback and issue resolution as part of the resident experience."),
                "icon": "fa-cutlery",
                "sections": [
                    (_("Meal information"), _("Publish approved meal plans, menus, schedules and service guidance when available.")),
                    (_("Service requests"), _("Dining issues can be routed through the same governed support and SLA model as other resident services.")),
                    (_("Feedback"), _("Residents should be able to submit service feedback and receive a visible status or response path.")),
                ],
                "cta_label": _("Get Support"),
                "cta_url": "/support",
            },
            "/maintenance": {
                "title": _("Maintenance & Service Requests"),
                "eyebrow": _("Request to verified closure"),
                "intro": _("Hall service requests move through assignment, SLA tracking, evidence, closure, reopen and escalation."),
                "icon": "fa-wrench",
                "steps": [
                    (_("Request"), _("Describe the issue and relevant room or floor context.")),
                    (_("Assign"), _("Authorized staff receive the work item according to role and scope.")),
                    (_("Attend"), _("Assigned staff can accept, arrive, start, pause and update work.")),
                    (_("Complete"), _("Record materials or evidence and verify closure.")),
                    (_("Reopen / escalate"), _("Residents retain a visible route if the issue is unresolved or needs escalation.")),
                ],
                "cta_label": _("Create Service Request"),
                "cta_url": "/my/creative-hall/service/new",
            },
            "/utilities": {
                "title": _("Utilities & Smart Hall"),
                "eyebrow": _("Responsible visibility, protected data"),
                "intro": _("Explain approved utility visibility, service alerts and responsible usage without exposing private room-level telemetry, device secrets or security configuration."),
                "icon": "fa-bolt",
                "sections": [
                    (_("Utility status"), _("Present approved service status and resident guidance in a clear, accessible format.")),
                    (_("Alerts"), _("Operational anomalies should route to human review and the relevant service workflow.")),
                    (_("Privacy by design"), _("Public pages never expose private telemetry, another resident's usage or device credentials.")),
                ],
                "cta_label": _("View Notices"),
                "cta_url": "/notices",
            },
            "/security": {
                "title": _("Safety & Security"),
                "eyebrow": _("Identity, access and emergency readiness"),
                "intro": _("Publish approved safety, visitor and access guidance while protecting operational security details."),
                "icon": "fa-shield",
                "sections": [
                    (_("Access"), _("Resident and staff access should be identity-based, scoped and revocable.")),
                    (_("Visitors"), _("Visitor processes must follow approved identity, authorization and audit controls.")),
                    (_("Incidents"), _("Safety or security incidents require immediate human routes, evidence preservation and appropriate escalation.")),
                    (_("Protected detail"), _("Credentials, raw security feeds and device secrets are never published to public users.")),
                ],
                "cta_label": _("Emergency Help"),
                "cta_url": "/emergency",
            },
            "/student-life": {
                "title": _("Student Life & Community"),
                "eyebrow": _("Beyond the room"),
                "intro": _("Bring together approved notices, events, amenities, leadership and community engagement without mixing private resident records into public content."),
                "icon": "fa-users",
                "sections": [
                    (_("Events & notices"), _("Publish current, approved activities and time-bound announcements.")),
                    (_("Amenities"), _("Help residents discover shared services and common facilities.")),
                    (_("Community support"), _("Make the route to hall support, grievance and wellbeing contacts clear.")),
                ],
                "cta_label": _("Latest Notices"),
                "cta_url": "/notices",
            },
            "/policies": {
                "title": _("Rules, Policies & Governance"),
                "eyebrow": _("Current rules, clear rights"),
                "intro": _("Publish current approved hall rules, resident responsibilities, grievance routes and appeal information with visible ownership and review dates."),
                "icon": "fa-gavel",
                "sections": [
                    (_("Policy versions"), _("Policies should be versioned so residents can see which rule was effective for a given action or decision.")),
                    (_("Resident responsibilities"), _("Rules should use plain language and identify the applicable scope, effective date and responsible authority.")),
                    (_("Grievance & appeal"), _("Residents must have a visible path to submit concerns, request review and appeal where applicable.")),
                    (_("Human decisions"), _("High-impact welfare, discipline, safety and financial decisions remain under authorized human control.")),
                ],
                "cta_label": _("Complaint & Grievance"),
                "cta_url": "/complaints",
            },
            "/support": {
                "title": _("Help & Support"),
                "eyebrow": _("Find an answer or reach a person"),
                "intro": _("Support combines approved knowledge, service requests, complaint routing, notices, WhatsApp/human handoff and emergency escalation."),
                "icon": "fa-life-ring",
                "sections": [
                    (_("Knowledge & FAQ"), _("Find approved guidance for application, accommodation, fees, dining, services and hall rules.")),
                    (_("Service request"), _("Authenticated residents can submit and track service requests from the portal.")),
                    (_("Complaint"), _("Use the complaint route for service quality, facility, safety, conduct or financial concerns.")),
                    (_("Human support"), _("AI or automation must never block access to a human support or emergency route.")),
                ],
                "cta_label": _("Open My Hall Portal"),
                "cta_url": "/web/login",
            },
            "/complaints": {
                "title": _("Complaint & Grievance"),
                "eyebrow": _("Submit, track, escalate and appeal"),
                "intro": _("Creative International uses a governed complaint journey with identity verification, case status, assignment, resolution, reopen and appeal routes."),
                "icon": "fa-comments",
                "sections": [
                    (_("Confidential handling"), _("Complaint information is limited to authorized users and should not appear in public or unrelated portal contexts.")),
                    (_("Status visibility"), _("A complaint should have a reference, owner, status, timeline and clear next action.")),
                    (_("Escalation"), _("Residents can escalate or reopen unresolved issues through the approved route.")),
                ],
                "cta_label": _("Submit Complaint Securely"),
                "cta_url": "/my/complaint/new",
            },
            "/emergency": {
                "title": _("Emergency Help"),
                "eyebrow": _("Immediate human support"),
                "intro": _("Emergency assistance must be easy to reach and must never depend on AI, a long menu path or a slow workflow."),
                "icon": "fa-exclamation-triangle",
                "sections": [
                    (_("Immediate danger"), _("Contact the configured official emergency route or appropriate public emergency service without waiting for a website response.")),
                    (_("Hall incident"), _("Preserve essential incident information and route it to authorized human responders.")),
                    (_("Privacy"), _("Collect only the information required to provide assistance and preserve appropriate evidence.")),
                ],
                "cta_label": _("Contact Hall Support"),
                "cta_url": "/contact",
            },
            "/faq": {
                "title": _("Frequently Asked Questions"),
                "eyebrow": _("Fast answers for hall users"),
                "intro": _("These answers explain the approved process without inventing room availability, prices or rules that have not been published by Creative International."),
                "icon": "fa-question-circle",
                "faqs": [
                    (_("How do I apply for a hall seat?"), _("Use the Apply page, complete the required fields, accept the privacy/processing consent, and submit. You will receive an application reference.")),
                    (_("Does submitting an application guarantee a room?"), _("No. Allocation depends on approved availability, eligibility and authorized hall decisions.")),
                    (_("Where can I see my application or service status?"), _("After signing in, open My Hall from your portal account to view application and service status.")),
                    (_("How do I request maintenance?"), _("Sign in, open the Creative International Hall portal, and create a service request with the room/floor context and issue details.")),
                    (_("How do I submit a complaint?"), _("Use the authenticated complaint route so the case can be handled with the required privacy and status controls.")),
                    (_("What should I do in an emergency?"), _("Use the Emergency page and the configured verified human contact. Do not wait for AI or automated support.")),
                ],
                "cta_label": _("Still Need Help?"),
                "cta_url": "/contact",
            },
            "/privacy": {
                "title": _("Privacy"),
                "eyebrow": _("Resident and guardian data"),
                "intro": _("The website should publish the institution-approved privacy notice covering purpose, consent, access/correction, retention, deletion or anonymization, legal hold and incident procedures."),
                "icon": "fa-lock",
                "sections": [
                    (_("Data minimization"), _("Collect only information necessary for the stated hall purpose and role.")),
                    (_("Access control"), _("Private resident, complaint, welfare, finance and security records remain access-protected.")),
                    (_("Requests"), _("The approved privacy notice should identify how a user can request access, correction or other applicable data rights.")),
                ],
                "cta_label": _("Contact Us"),
                "cta_url": "/contact",
            },
            "/terms": {
                "title": _("Terms of Use"),
                "eyebrow": _("Website and resident-service access"),
                "intro": _("This route is reserved for the institution-approved website and resident-service terms. Legal text, fees, penalties and cancellation powers must not be invented in code."),
                "icon": "fa-file-text-o",
                "sections": [
                    (_("Approved terms only"), _("Publish the current approved terms with owner, version and effective date.")),
                    (_("Service boundaries"), _("Portal access does not expand a user's authority beyond assigned records and roles.")),
                    (_("Changes"), _("Material legal changes require review, approval, publication and archive controls.")),
                ],
                "cta_label": _("View Policies"),
                "cta_url": "/policies",
            },
            "/accessibility": {
                "title": _("Accessibility"),
                "eyebrow": _("Designed for inclusive use"),
                "intro": _("Creative International's website targets WCAG 2.2 AA with keyboard access, clear focus, readable contrast, zoom/reflow support, accessible forms and screen-reader completion."),
                "icon": "fa-universal-access",
                "sections": [
                    (_("Keyboard & focus"), _("Interactive elements must remain operable and visibly focused without a mouse.")),
                    (_("Readable content"), _("Layouts must support zoom, reflow and English/Bangla text without overlap or clipping.")),
                    (_("Forms & errors"), _("Labels, validation messages and submission status should be programmatically clear and easy to understand.")),
                ],
                "cta_label": _("Report an Accessibility Issue"),
                "cta_url": "/contact",
            },
            "/to-buy": {
                "title": _("Purchase EduVas Smart Hall Software"),
                "eyebrow": _("Smart Campus & Hall Solution"),
                "intro": _("Transform hall and campus accommodation with EduVas - the complete student living management platform for room allocations, services, payments, maintenance, and security."),
                "icon": "fa-shopping-cart",
                "sections": [
                    (_("End-to-End Hall Operations"), _("Automate resident workflows from online applications, eligibility checks, room allocation, and check-in to clear checkout and asset tracking.")),
                    (_("Connected Portals for Students & Staff"), _("Dedicated responsive portals for residents, guardians, house tutors, maintenance engineers, and university administration.")),
                    (_("Integrated Services & Billing"), _("Manage dining, laundry, utility quotas, room transfers, automated invoicing, receipts, and secure online payments.")),
                    (_("Enterprise Security & Support"), _("Role-based access control, incident logging, emergency notifications, and 24/7 technical support from Daffodil Software.")),
                ],
                "cta_label": _("Buy Now on EduVas"),
                "cta_url": "https://eduvas.com/products/hall_management",
            },
            "/buy": {
                "title": _("Purchase EduVas Smart Hall Software"),
                "eyebrow": _("Smart Campus & Hall Solution"),
                "intro": _("Transform hall and campus accommodation with EduVas - the complete student living management platform for room allocations, services, payments, maintenance, and security."),
                "icon": "fa-shopping-cart",
                "sections": [
                    (_("End-to-End Hall Operations"), _("Automate resident workflows from online applications, eligibility checks, room allocation, and check-in to clear checkout and asset tracking.")),
                    (_("Connected Portals for Students & Staff"), _("Dedicated responsive portals for residents, guardians, house tutors, maintenance engineers, and university administration.")),
                    (_("Integrated Services & Billing"), _("Manage dining, laundry, utility quotas, room transfers, automated invoicing, receipts, and secure online payments.")),
                    (_("Enterprise Security & Support"), _("Role-based access control, incident logging, emergency notifications, and 24/7 technical support from Daffodil Software.")),
                ],
                "cta_label": _("Buy Now on EduVas"),
                "cta_url": "https://eduvas.com/products/hall_management",
            },
        }

    def _public_page_values(self, page):
        values = self._company_values()
        values.update({"page": page})
        normalized = self._normalized_path()
        path_to_facility_page = {
            "/accommodation/facilities": "room_facilities",
            "/dining": "dining",
            "/maintenance": "maintenance",
            "/utilities": "utilities",
            "/student-life": "student_life",
        }
        if normalized in path_to_facility_page and "dsl.hall.facility" in request.env:
            target_page_key = path_to_facility_page[normalized]
            domain = [("publish", "=", True), ("active", "=", True)]
            if "page" in request.env["dsl.hall.facility"]._fields:
                domain.append(("page", "=", target_page_key))
            facilities = request.env["dsl.hall.facility"].sudo().search(
                domain,
                order="sequence asc, id desc",
            )
            values.update({"facilities": facilities})
        elif normalized == "/fees-payments":
            room_types = self._student_hall_room_types()
            values.update({"room_types": room_types})
        elif (normalized.rstrip("/") == "/faq" or normalized.endswith("/faq") or (page and page.get("icon") == "fa-question-circle")) and "dsl.hall.faq" in request.env:
            faq_model = request.env["dsl.hall.faq"].sudo()
            fields_dict = faq_model._fields
            order_clause = "sequence asc, id asc" if "sequence" in fields_dict else "id asc"

            domain = [("is_publish", "=", True)]
            if "active" in fields_dict:
                domain.append(("active", "=", True))

            faq_records = faq_model.search(domain, order=order_clause)
            if not faq_records and "active" in fields_dict:
                faq_records = faq_model.search([("active", "=", True)], order=order_clause)
            if not faq_records:
                faq_records = faq_model.search([], order=order_clause)

            values.update({"faq_records": faq_records})
            if faq_records and page:
                page["faqs"] = [(rec.name, rec.answer or "") for rec in faq_records]
        elif normalized == "/security" and "dsl.sl.terms" in request.env:
            sl_terms = request.env["dsl.sl.terms"].sudo().search([], order="id asc")
            values.update({"sl_terms": sl_terms})
        return values

    @http.route()
    def index(self, **kw):
        values = self._company_values()
        values.update({
            "latest_notices": self._visible_notices(limit=3),
        })
        return request.render("dsl_creative_website.homepage", values)

    @http.route(["/faq", "/faq/"], type="http", auth="public", website=True, sitemap=True)
    def faq_page(self, **kw):
        page = self._page_registry().get("/faq", {
            "title": _("Frequently Asked Questions"),
            "eyebrow": _("Fast answers for hall users"),
            "intro": _("These answers explain the approved process without inventing room availability, prices or rules that have not been published by Creative International."),
            "icon": "fa-question-circle",
            "cta_label": _("Still Need Help?"),
            "cta_url": "/contact",
        })
        values = self._company_values()
        faq_records = []
        if "dsl.hall.faq" in request.env:
            faq_model = request.env["dsl.hall.faq"].sudo()
            domain = [("is_publish", "=", True)]
            if "active" in faq_model._fields:
                domain.append(("active", "=", True))
            order_clause = "sequence asc, id asc" if "sequence" in faq_model._fields else "id asc"
            faq_records = faq_model.search(domain, order=order_clause)
            if not faq_records and "active" in faq_model._fields:
                faq_records = faq_model.search([("active", "=", True)], order=order_clause)
            if not faq_records:
                faq_records = faq_model.search([], order=order_clause)

        if faq_records:
            page["faqs"] = [(rec.name, rec.answer or "") for rec in faq_records]
        values["page"] = page
        values["faq_records"] = faq_records
        return request.render("dsl_creative_website.generic_public_page", values)

    @http.route(PUBLIC_ROUTES, type="http", auth="public", website=True, sitemap=True)
    def public_page(self, **kw):
        page = self._page_registry().get(self._normalized_path())
        if not page:
            return request.not_found()
        return request.render("dsl_creative_website.generic_public_page", self._public_page_values(page))

    @http.route("/contact", type="http", auth="public", website=True, sitemap=True, methods=["GET"])
    def contact(self, **kw):
        values = self._company_values()
        values.update({
            "submitted": kw.get("submitted") == "1",
            "reference": kw.get("ref"),
            "errors": [],
            "form": {},
        })
        return request.render("dsl_creative_website.contact_page", values)

    @http.route("/contact/submit", type="http", auth="public", website=True, sitemap=False, methods=["POST"])
    def contact_submit(self, **post):
        if post.get("website_url"):
            return request.redirect("/contact?submitted=1")
        errors = []
        for field in ["name", "email", "subject", "message"]:
            if not (post.get(field) or "").strip():
                errors.append(_("Please complete all required fields."))
                break
        if post.get("consent") != "on":
            errors.append(_("You must accept the privacy and processing consent before submitting."))
        if errors:
            values = self._company_values()
            values.update({"submitted": False, "reference": False, "errors": errors, "form": post})
            return request.render("dsl_creative_website.contact_page", values)

        lead = False
        if "crm.lead" in request.env:
            lead = request.env["crm.lead"].sudo().create({
                "name": post.get("subject", "").strip() or _("Website Contact Enquiry"),
                "contact_name": post.get("name", "").strip(),
                "email_from": post.get("email", "").strip(),
                "phone": post.get("phone", "").strip(),
                "description": post.get("message", "").strip(),
                "type": "lead",
            })
        ref_code = "LEAD-%s" % lead.id if lead else "ENQ"
        query = urllib.parse.urlencode({"submitted": 1, "ref": ref_code})
        return request.redirect("/contact?%s" % query)

    def _is_residential_room(self, room):
        """Returns True if the room is a student residential room, excluding is_venue and event_venue."""
        return not bool(
            getattr(room, "is_venue", False)
            or getattr(room, "event_venue", False)
            or (hasattr(room, "room_type_id") and getattr(room.room_type_id, "is_venue", False))
            or (hasattr(room, "room_type_id") and getattr(room.room_type_id, "event_venue", False))
        )

    def _get_hall_stats(self, hall):
        """Computes capacity and room counts excluding venue rooms."""
        rooms = [r for r in hall.room_ids if self._is_residential_room(r)]
        capacity = sum(r.capacity or 0 for r in rooms)
        room_count = len(rooms)
        available = sum(getattr(r, "available_count", 0) for r in rooms)
        return {
            "rooms": rooms,
            "capacity": capacity,
            "room_count": room_count,
            "available_count": available,
        }

    @http.route(["/accommodation", "/halls"], type="http", auth="public", website=True, sitemap=True)
    def accommodation(self, **kw):
        values = self._company_values()
        halls = self._student_halls()
        hall_stats = {h.id: self._get_hall_stats(h) for h in halls}
        total_capacity = sum(st["capacity"] for st in hall_stats.values())
        total_rooms = sum(st["room_count"] for st in hall_stats.values())
        total_levels = sum(h.level_count for h in halls)
        values.update({
            "halls": halls,
            "hall_stats": hall_stats,
            "total_capacity": total_capacity,
            "total_levels": total_levels,
            "total_rooms": total_rooms,
        })
        return request.render("dsl_creative_website.accommodation_overview", values)

    @http.route(["/accommodation/<int:hall_id>", "/accommodation/hall/<int:hall_id>"], type="http", auth="public", website=True, sitemap=False)
    def hall_detail(self, hall_id, **kw):
        if "dsl.sl" in request.env:
            hall = request.env["dsl.sl"].sudo().browse(hall_id)
            if not hall.exists() or not hall.active:
                return request.not_found()
            stats = self._get_hall_stats(hall)
            level_stats = {}
            for lvl in hall.level_ids:
                lvl_rooms = [r for r in lvl.room_ids if self._is_residential_room(r)]
                level_stats[lvl.id] = {
                    "rooms": lvl_rooms,
                    "room_count": len(lvl_rooms),
                    "capacity": sum(r.capacity or 0 for r in lvl_rooms),
                }
            values = self._company_values()
            values.update({
                "hall": hall,
                "residential_rooms": stats["rooms"],
                "hall_capacity": stats["capacity"],
                "hall_room_count": stats["room_count"],
                "hall_available_count": stats["available_count"],
                "level_stats": level_stats,
            })
            return request.render("dsl_creative_website.hall_detail", values)
        return request.not_found()

    @http.route("/notices", type="http", auth="public", website=True, sitemap=True)
    def notices(self, **kw):
        values = self._company_values()
        values.update({"notices": self._visible_notices()})
        return request.render("dsl_creative_website.notice_list", values)

    @http.route("/notices/<int:notice_id>", type="http", auth="public", website=True, sitemap=False)
    def notice_detail(self, notice_id, **kw):
        if "dsl.sl.core.notice" in request.env:
            notice = request.env["dsl.sl.core.notice"].sudo().browse(notice_id)
            if not notice.exists() or not notice.is_published or notice.target != "public":
                return request.not_found()
            values = self._company_values()
            values.update({"notice": notice})
            return request.render("dsl_creative_website.notice_detail", values)
        return request.not_found()

    @http.route("/search", type="http", auth="public", website=True, sitemap=False)
    def creative_search(self, q=None, **kw):
        q = (q or "").strip()
        registry = self._page_registry()
        pages = [
            {"url": url, **data}
            for url, data in registry.items()
        ]
        pages.extend([
            {"url": "/my/hall/allocation/new", "title": _("Apply for Hall"), "intro": _("Start a Creative International hall allocation application after sign-in."), "eyebrow": _("Application")},
            {"url": "/notices", "title": _("Notices & Updates"), "intro": _("Read current approved hall notices and service updates."), "eyebrow": _("Updates")},
            {"url": "/contact", "title": _("Contact"), "intro": _("Contact Creative International or submit an enquiry."), "eyebrow": _("Contact")},
        ])
        if q:
            needle = q.casefold()
            pages = [p for p in pages if needle in ("%s %s %s" % (p.get("title", ""), p.get("intro", ""), p.get("eyebrow", ""))).casefold()]
        else:
            pages = []
        values = self._company_values()
        values.update({"query": q, "results": pages})
        return request.render("dsl_creative_website.search_results", values)

    def _login_redirect(self, uid, redirect=None):
        if not redirect and request.params.get("login_success"):
            user = request.env["res.users"].sudo().browse(uid)
            return "/web" if user._is_internal() else "/my"
        return super()._login_redirect(uid, redirect=redirect)

    @http.route()
    def web_login(self, *args, **kw):
        # Redirect already-authenticated users.
        if request.httprequest.method == "GET" and request.session.uid:
            user = request.env["res.users"].sudo().browse(request.session.uid)
            if user.exists() and not user._is_public():
                return request.redirect("/web" if user._is_internal() else "/my")

        response = super().web_login(*args, **kw)
        if response.is_qweb and response.template and not response.template.startswith("auth_totp."):
            response.template = "dsl_creative_website.creative_login_layout"
            response.qcontext.setdefault("login", kw.get("login") or request.params.get("login", ""))
            response.qcontext.setdefault("redirect", kw.get("redirect") or request.params.get("redirect", ""))
            response.qcontext.setdefault("error", kw.get("error") or request.params.get("error", ""))
            response.qcontext.setdefault("message", kw.get("message") or request.params.get("message", ""))
            response.qcontext.setdefault(
                "reset_password_enabled",
                request.env["ir.config_parameter"].sudo().get_param(
                    "auth_signup.reset_password", "False"
                ) == "True",
            )
        return response


