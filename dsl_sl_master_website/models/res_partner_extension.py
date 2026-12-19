# -*- coding: utf-8 -*-
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    slos_facility_type = fields.Selection([
        ('hall',                  'Hall'),
        ('university_residence',  'University Residence'),
        ('hostel_coliving',       'Hostel / Co-living'),
        ('apartment',             'Apartment Complex'),
        ('service_apartment',     'Service Apartment'),
        ('hotel_institutional',   'Hotel & Institutional'),
        ('corporate_housing',     'Corporate Housing'),
        ('residential_township',  'Residential Township'),
        ('faculty_housing',       'Faculty Housing'),
    ], string='Facility Type (SLOS)', tracking=True, index=True)

    slos_enquiry_subject = fields.Char(string='Enquiry Subject')
    slos_enquiry_message = fields.Text(string='Enquiry Message')
    slos_website_lead    = fields.Boolean(string='SLOS Website Lead', default=False,
                                          help='Marked True when contact came from the SLOS website form.')
