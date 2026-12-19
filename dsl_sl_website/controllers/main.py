# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class SmartLivingWebsite(http.Controller):

    def _get_user_data(self):
        user = request.env.user
        is_public = user._is_public()
        return {
            'sl_user_name': '' if is_public else user.name,
            'sl_is_logged_in': not is_public,
        }


    @http.route('/', type='http', auth='public', website=True, sitemap=False)
    def root(self, **kwargs):
        return request.render('dsl_sl_website.sl_home', self._get_user_data())

    @http.route('/smart-living', type='http', auth='public', website=True)
    def smart_living(self, **kwargs):
        return request.render('dsl_sl_website.sl_home', self._get_user_data())

    @http.route('/smart-living/about', type='http', auth='public', website=True)
    def about(self, **kwargs):
        return request.render('dsl_sl_website.sl_about', self._get_user_data())

    @http.route('/contactus', type='http', auth='public', website=True, csrf=False)
    def contactus(self, **kwargs):
        return request.render('dsl_sl_website.sl_contact', self._get_user_data())

    @http.route('/events', type='http', auth='public', website=True)
    def events(self, **kwargs):
        return request.render('dsl_sl_website.sl_events', self._get_user_data())

    @http.route('/smart-living/hall', type='http', auth='public', website=True)
    def hall(self, **kwargs):
        return request.render('dsl_sl_website.sl_hall', self._get_user_data())

    @http.route('/smart-living/apartment', type='http', auth='public', website=True)
    def apartment(self, **kwargs):
        return request.render('dsl_sl_website.sl_apartment', self._get_user_data())

    @http.route('/smart-living/co-living', type='http', auth='public', website=True)
    def co_living(self, **kwargs):
        return request.render('dsl_sl_website.sl_coliving', self._get_user_data())

    @http.route('/smart-living/corporate-housing', type='http', auth='public', website=True)
    def corporate_housing(self, **kwargs):
        return request.render('dsl_sl_website.sl_corporate', self._get_user_data())

    @http.route('/smart-living/hostel', type='http', auth='public', website=True)
    def hostel(self, **kwargs):
        return request.render('dsl_sl_website.sl_hostel', self._get_user_data())

    @http.route('/smart-living/hotel', type='http', auth='public', website=True)
    def hotel(self, **kwargs):
        return request.render('dsl_sl_website.sl_hotel', self._get_user_data())

    @http.route('/smart-living/institutional-housing', type='http', auth='public', website=True)
    def institutional_housing(self, **kwargs):
        return request.render('dsl_sl_website.sl_institutional', self._get_user_data())

    @http.route('/smart-living/residential-township', type='http', auth='public', website=True)
    def residential_township(self, **kwargs):
        return request.render('dsl_sl_website.sl_township', self._get_user_data())

    @http.route('/smart-living/service-apartment', type='http', auth='public', website=True)
    def service_apartment(self, **kwargs):
        return request.render('dsl_sl_website.sl_service_apt', self._get_user_data())



    @http.route('/smart-living/university-residence', type='http', auth='public', website=True)
    def university_residence(self, **kwargs):
        return request.render('dsl_sl_website.sl_university', self._get_user_data())
