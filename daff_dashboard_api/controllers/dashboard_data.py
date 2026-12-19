import hmac
import logging
from datetime import datetime

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class ConcernAPI(http.Controller):

    # =====================
    # INTERNAL HELPERS
    # =====================
    @staticmethod
    def _extract_payload(kwargs):
        """Safely extract request parameters from both JSON-RPC (params/kwargs) and raw JSON bodies."""
        payload = {}
        try:
            raw = request.httprequest.get_json(silent=True)
        except Exception:
            raw = None

        if isinstance(raw, dict):
            if isinstance(raw.get("params"), dict):
                payload.update(raw["params"])
            else:
                payload.update(raw)

        if isinstance(kwargs, dict):
            payload.update(kwargs)

        return payload

    @staticmethod
    def _verify_api_key(payload):
        """
        Optional API Key verification controlled by ir.config_parameter `daff_dashboard_api.api_key`.
        - If unset/empty: allows requests (100% backward-compatible with existing Central Dashboard).
        - If set: requires matching X-API-Key header, Authorization: Bearer <token>, or payload `api_key`.
        """
        expected_key = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("daff_dashboard_api.api_key", "")
            or ""
        ).strip()
        if not expected_key:
            return True

        provided_key = (request.httprequest.headers.get("X-API-Key") or "").strip()
        if not provided_key:
            auth_header = (request.httprequest.headers.get("Authorization") or "").strip()
            if auth_header.lower().startswith("bearer "):
                provided_key = auth_header[7:].strip()
        if not provided_key:
            provided_key = str(payload.get("api_key") or "").strip()

        if not provided_key:
            return False
        return hmac.compare_digest(provided_key, expected_key)

    @staticmethod
    def _parse_date(value, field_name):
        if not value:
            return None, ""
        val_str = str(value).strip()
        try:
            parsed = datetime.strptime(val_str, "%Y-%m-%d").date()
            return parsed, val_str
        except ValueError:
            raise ValueError(f"Invalid '{field_name}' format '{val_str}'. Expected YYYY-MM-DD.")

    @staticmethod
    def _resolve_company(payload):
        Company = request.env["res.company"].sudo()
        company_id = payload.get("company_id")
        if company_id:
            try:
                company = Company.browse(int(company_id)).exists()
                if company:
                    return company
            except (TypeError, ValueError):
                raise ValueError(f"Invalid 'company_id': {company_id}")

        default_cid = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("daff_dashboard_api.default_company_id", "")
            or ""
        ).strip()
        if default_cid.isdigit():
            company = Company.browse(int(default_cid)).exists()
            if company:
                return company

        return request.env.company

    @staticmethod
    def _extract_live_financials(live_payload):
        """Flatten live get_message() output into the exact 70-field API financial keys."""
        t3a = live_payload.get("table3a_data") or []
        t3b = (live_payload.get("table3b_data") or [{}])[0]
        t3c = (live_payload.get("table3c_data") or [{}])[0]

        t3d_map = {
            row.get("heading"): row
            for row in (live_payload.get("table3d_data") or [])
            if isinstance(row, dict)
        }
        t3e_map = {
            row.get("heading"): row.get("name", "")
            for row in (live_payload.get("table3e_data") or [])
            if isinstance(row, dict)
        }
        t3f_map = {
            row.get("heading"): row.get("name", "")
            for row in (live_payload.get("table3f_data") or [])
            if isinstance(row, dict)
        }

        inc = t3d_map.get("Income") or {}
        exp = t3d_map.get("Expense") or {}
        pnl = t3d_map.get("Net Profit/Loss") or {}

        return {
            # TABLE 3A
            "closing_balance": t3a[0].get("name", "") if t3a else "",
            # TABLE 3B - Invoice & Collection
            "total_invoice": t3b.get("data1", ""),
            "invoice_collection": t3b.get("data2", ""),
            "current_due_invoice": t3b.get("data3", ""),
            "due_collection": t3b.get("data4", ""),
            "total_collection": t3b.get("data5", ""),
            # TABLE 3C - Payment & Payable
            "total_bill": t3c.get("data1", ""),
            "bill_payment": t3c.get("data2", ""),
            "current_due_bill": t3c.get("data3", ""),
            "due_payment": t3c.get("data4", ""),
            "total_payment": t3c.get("data5", ""),
            # TABLE 3D - Monthly Overview (Actuals & Percentages)
            "monthly_actual_income": inc.get("data2", ""),
            "monthly_income_percentage": inc.get("data3", ""),
            "monthly_actual_expense": exp.get("data2", ""),
            "monthly_expense_percentage": exp.get("data3", ""),
            "monthly_actual_net_profit_loss": pnl.get("data2", ""),
            "monthly_net_profit_loss_percentage": pnl.get("data3", ""),
            # FINANCIAL TARGETS
            "monthly_income_target": inc.get("data1", ""),
            "monthly_expense_target": exp.get("data1", ""),
            "monthly_net_profit_loss": pnl.get("data1", ""),
            # TABLE 3E - Finance Summary
            "total_asset": t3e_map.get("Total Asset", ""),
            "total_liability": t3e_map.get("Total Liability", ""),
            "total_equity": t3e_map.get("Total Equity", ""),
            "receivable": t3e_map.get("Receivable", ""),
            "payables": t3e_map.get("Payables", ""),
            "loan_balance": t3e_map.get("Loan (IF) Balance", ""),
            "stock_balance": t3e_map.get("Stock Balance", ""),
            "total_pf": t3e_map.get("Total PF Amount of Current employees", ""),
            "pf_reserve": t3e_map.get("P.F Reserve Fund/Bank balance", ""),
            # TABLE 3F - Operational Payments & Reserves
            "office_rent": t3f_map.get("Office Rent", ""),
            "office_rent_due": t3f_map.get("Office Rent Due", ""),
            "common_fund_payment": t3f_map.get("Common Fund Payment", ""),
            "common_fund_due": t3f_map.get("Common Fund Due", ""),
            "remuneration_payment": t3f_map.get("Remuneration Payment", ""),
            "remuneration_due": t3f_map.get("Remuneration Due Balance", ""),
            "tax_vat_payment": t3f_map.get("Tax & VAT Payment", ""),
            "tax_vat_payable": t3f_map.get("Tax & VAT Payable", ""),
            "gf_reserve": t3f_map.get("G.F Reserve Fund/Bank Balance", ""),
            "advance_employee_loan": t3f_map.get("Advance Payment / Personal Employees Loan", ""),
        }

    @staticmethod
    def _build_record_payload(rec, live_financials, live_t1_map=None, live_t2=None, fallback_date=None):
        """Build a 70-field record dictionary preserving 100% compatibility with Central Dashboard."""
        if rec:
            compliance_visit_val = (
                live_t1_map.get("No. of Compliance Visit")
                if live_t1_map and "No. of Compliance Visit" in live_t1_map
                else rec.compliance_visit
            )
            compliance_remarks_val = (
                live_t2.get("compliance_remarks")
                if live_t2 and live_t2.get("compliance_remarks")
                else (rec.compliance_remarks or "")
            )
            mgmt = {
                "date": str(rec.date) if rec.date else "",
                "year": rec.year or "",
                # TABLE 1
                "leadership_role": rec.leadership_role or "",
                "corporate_coordinator": rec.corporate_coordinator or "",
                "business_dev_coordinator": rec.business_dev_coordinator or "",
                "accounts_support": rec.accounts_support or "",
                "hr_support": rec.hr_support or "",
                "social_media_support": rec.social_media_support or "",
                "website_lookafter": rec.website_lookafter or "",
                "wiki_maintain": rec.wiki_maintain or "",
                "data_backup": rec.data_backup or "",
                "compliance_visit": compliance_visit_val if compliance_visit_val is not None else 0,
                "yearly_audit_status": rec.yearly_audit_status or "",
                "total_students": rec.total_students or "",
                "total_employees": rec.total_employees or "",
                "meeting_held": rec.meeting_held or "",
                "meeting_decision": rec.meeting_decision or "",
                # TABLE 2
                "first_tier_leader": rec.first_tier_leader or "",
                "second_tier_leader": rec.second_tier_leader or "",
                "third_tier_leader": rec.third_tier_leader or "",
                "organizational_sop": rec.organizational_sop or "",
                "report_submission": rec.report_submission or "",
                "website_link": rec.website_link or "",
                "fb_page": rec.fb_page or "",
                "wiki_link": rec.wiki_link or "",
                "erp_link": rec.erp_link or "",
                "compliance_remarks": compliance_remarks_val,
                "concern_head_remarks": rec.concern_head_remarks or "",
                "total_lead": rec.total_lead or "",
                "total_sales": rec.total_sales or "",
                "decision_implemented": rec.decision_implemented or "",
            }
        else:
            ref_date = fallback_date or fields.Date.context_today(request.env["concern.data"])
            mgmt = {
                "date": str(ref_date) if ref_date else "",
                "year": str(ref_date.year) if ref_date else "",
                # TABLE 1
                "leadership_role": "",
                "corporate_coordinator": "",
                "business_dev_coordinator": "",
                "accounts_support": "",
                "hr_support": "",
                "social_media_support": "",
                "website_lookafter": "",
                "wiki_maintain": "",
                "data_backup": "",
                "compliance_visit": 0,
                "yearly_audit_status": "",
                "total_students": "",
                "total_employees": "",
                "meeting_held": "",
                "meeting_decision": "",
                # TABLE 2
                "first_tier_leader": "",
                "second_tier_leader": "",
                "third_tier_leader": "",
                "organizational_sop": "",
                "report_submission": "",
                "website_link": "",
                "fb_page": "",
                "wiki_link": "",
                "erp_link": "",
                "compliance_remarks": "",
                "concern_head_remarks": "",
                "total_lead": "",
                "total_sales": "",
                "decision_implemented": "",
            }

        return {**mgmt, **live_financials}

    # =====================
    # MAIN ENDPOINT
    # =====================
    @http.route(
        '/api/central_dashboard',
        type='json',
        auth='public',
        cors="*",
        csrf=False,
        methods=['POST'],
    )
    def get_dashboard_data(self, **kwargs):
        try:
            payload = self._extract_payload(kwargs)

            if not self._verify_api_key(payload):
                _logger.warning("Unauthorized /api/central_dashboard access attempt from %s", request.httprequest.remote_addr)
                return {
                    "success": False,
                    "error": "Unauthorized: invalid or missing API key.",
                }

            date_from, date_from_str = self._parse_date(payload.get("date_from"), "date_from")
            date_to, date_to_str = self._parse_date(payload.get("date_to"), "date_to")
            if date_from and date_to and date_from > date_to:
                return {
                    "success": False,
                    "error": "'date_to' cannot be earlier than 'date_from'.",
                }

            company = self._resolve_company(payload)
            ConcernData = request.env["concern.data"].sudo().with_company(company)

            # Compute live accounting, budget & compliance metrics for the requested period
            live_payload = ConcernData.get_message(
                date_from=date_from_str or False,
                date_to=date_to_str or False,
            )
            live_financials = self._extract_live_financials(live_payload)
            live_t1_map = {
                row.get("heading"): row.get("name")
                for row in (live_payload.get("table1_data") or [])
                if isinstance(row, dict)
            }
            live_t2 = live_payload.get("table2_data") or {}

            domain = [("active", "=", True)]
            if date_from:
                domain.append(("date", ">=", date_from))
            if date_to:
                domain.append(("date", "<=", date_to))

            records = ConcernData.search(domain, order="date desc, id desc")

            dashboard_data = []
            if records:
                for idx, rec in enumerate(records):
                    dashboard_data.append(
                        self._build_record_payload(
                            rec=rec,
                            live_financials=live_financials,
                            live_t1_map=live_t1_map if idx == 0 else None,
                            live_t2=live_t2 if idx == 0 else None,
                        )
                    )
            else:
                # Even without a concern.data management record, return live financial & budget data
                fallback_date = date_to or date_from or fields.Date.context_today(ConcernData)
                dashboard_data.append(
                    self._build_record_payload(
                        rec=None,
                        live_financials=live_financials,
                        fallback_date=fallback_date,
                    )
                )

            return {
                "success": True,
                "data": {
                    "records": dashboard_data,
                    "meta": {
                        "company_id": company.id,
                        "company_name": company.name or "",
                        "date_from": date_from_str,
                        "date_to": date_to_str,
                        "record_count": len(dashboard_data),
                    },
                },
            }

        except ValueError as val_err:
            return {
                "success": False,
                "error": str(val_err),
            }
        except Exception:
            _logger.exception("Error processing /api/central_dashboard request")
            return {
                "success": False,
                "error": "Internal server error while generating dashboard data.",
            }
