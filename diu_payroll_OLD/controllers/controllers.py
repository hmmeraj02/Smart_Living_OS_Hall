# -*- coding: utf-8 -*-
# from odoo import http


# class DiuSalaryApplyApprove(http.Controller):
#     @http.route('/diu_salary_apply_approve/diu_salary_apply_approve/', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/diu_salary_apply_approve/diu_salary_apply_approve/objects/', auth='public')
#     def list(self, **kw):
#         return http.request.render('diu_salary_apply_approve.listing', {
#             'root': '/diu_salary_apply_approve/diu_salary_apply_approve',
#             'objects': http.request.env['diu_salary_apply_approve.diu_salary_apply_approve'].search([]),
#         })

#     @http.route('/diu_salary_apply_approve/diu_salary_apply_approve/objects/<model("diu_salary_apply_approve.diu_salary_apply_approve"):obj>/', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('diu_salary_apply_approve.object', {
#             'object': obj
#         })
