$(document).ready(function () {
    $('.custom_student_accounts_dashboard').css({'width': '300px', 'border': '1px solid #000'});
});


odoo.define('daffodil_student_accounts.Dashboard', function (require) {
    "use strict";

    var AbstractAction = require('web.AbstractAction');
    var ajax = require('web.ajax');
    var core = require('web.core');
    var rpc = require('web.rpc');
    var session = require('web.session');
    var web_client = require('web.web_client');
    var _t = core._t;
    var QWeb = core.qweb;

    var students_accounts_dashboard = AbstractAction.extend({
        template: 'StudentAccountsDashboardMain',
        cssLibs: [
            '/daffodil_student_accounts/static/src/css/lib/nv.d3.css'
        ],
        jsLibs: [
            '/daffodil_student_accounts/static/src/js/lib/d3.min.js'
        ],
        // events: {
        //     'click .hall_count': 'hall_count',
        // },

        init: function (parent, context) {
            this._super(parent, context);
            this.dashboards_templates = ['student_accounts_information'];
        },

        willStart: function () {
            var self = this;
            return self.fetch_data();
        },

        start: function () {
            var self = this;
            this.set("title", 'Dashboard');
            return this._super().then(function () {
                // self.update_cp();
                self.render_dashboards();
                self.$el.parent().addClass('oe_background_grey');
            });
        },

        fetch_data: function () {
            var self = this;
            var def0 = self._rpc({
                model: 'dsl.student.accounts.dashboard',
                method: 'student_accounts_check_user_group'
            }).then(function (result) {
                if(result === true) {
                    self.is_manager = true;
                } else {
                    self.is_manager = false;
                }
            });
            var total_information = this._rpc({
                model: 'dsl.student.accounts.dashboard',
                method: 'get_total_information'
            }).then(function (result) {
                self.total_collection = result['total_collection'];
                self.total_collection_amount = parseFloat(result['total_collection_amount']).toFixed(2);
                self.total_clearance_given = result['total_clearance_given'];
                self.total_cash_collection = result['by_cash'];
                self.total_bank_collection = result['by_bank'];
                self.total_cash_collection_amount = parseFloat(result['by_cash_amount']).toFixed(2);
                self.total_bank_collection_amount = parseFloat(result['by_bank_amount']).toFixed(2);
                self.total_collection_monthly = result['total_collection_monthly'];
                self.total_collection_amount_monthly = parseFloat(result['total_collection_amount_monthly']).toFixed(2);
                self.total_clearance_given_monthly = result['total_clearance_given_monthly'];
                self.ledger_histories = result['ledger_histories'];
                self.clearance = result['clearance'];
            });

            return $.when(def0, total_information);
        },

        render_dashboards: function () {
            var self = this;
            if (this.total_collection || this.total_collection === 0) {
                var templates = []
                if (self.is_manager === true) {
                    templates = ['student_accounts_information'];
                } else {
                    templates = ['student_accounts_information'];
                }
                _.each(templates, function (template) {
                    self.$('.o_student_accounts_dashboard').append(QWeb.render(template, {widget: self}));
                });
            } else {
                self.$('.o_student_accounts_dashboard').append(QWeb.render('EmployeeWarning', {widget: self}));
            }
        },


        on_reverse_breadcrumb: function () {
            var self = this;
            web_client.do_push_state({});
            // this.update_cp();
            this.fetch_data().then(function () {
                self.$('.o_student_accounts_dashboard').empty();
                self.render_dashboards();
            });
        },

//         update_cp: function () {
//             var self = this;
//             console.log("UPDATE_CP")
// //        this.update_control_panel(
// //            {breadcrumbs: self.breadcrumbs}, {clear: true}
// //        );
//         },

        // hall_count: function (e) {
        //     var self = this;
        //     e.stopPropagation();
        //     e.preventDefault();
        //     var options = {
        //         on_reverse_breadcrumb: this.on_reverse_breadcrumb,
        //     };
        //     this.do_action({
        //         name: _t("Total Hall"),
        //         type: 'ir.actions.act_window',
        //         res_model: 'op.campus.facility',
        //         view_mode: 'tree,form',
        //         views: [[false, 'list'], [false, 'form']],
        //         context: {
        //             'search_default_month': true,
        //         },
        //         domain: [['is_hall_management', '=', true], ['facility_category', '=', 'hall']],
        //         target: 'current'
        //     }, options)
        // },

    });

    core.action_registry.add('students_accounts_dashboard', students_accounts_dashboard);

    return students_accounts_dashboard;

});
