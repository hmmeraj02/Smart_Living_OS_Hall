console.log("Hi, Farhan Tanvir");

odoo.define('diu_payroll.dashboard', function (require) {
"use strict";
var AbstractAction = require('web.AbstractAction');
var ajax = require('web.ajax');
var core = require('web.core');
var rpc = require('web.rpc');
var session = require('web.session');
var web_client = require('web.web_client');
var _t = core._t;
var QWeb = core.qweb;



var hr_salary = require('hrms_dashboard.Dashboard');

    hr_salary.include({

        events: _.extend({
                'click .hr_salary_request':'hr_salary_request'
        }, hr_salary.prototype.events),

        hr_salary_request: function(e){
            var self = this;
            e.stopPropagation();
            e.preventDefault();
            var options = {
                on_reverse_breadcrumb: this.on_reverse_breadcrumb,
            };
            this.do_action({
                name: _t("Salary Apply and Approve"),
                type: 'ir.actions.act_window',
                res_model: 'diu_payroll.salary_apply_approve',
                view_mode: 'tree,form',
                views: [[false, 'list'], [false, 'form']],
                target: 'current'
            }, options)
        }
    });

});