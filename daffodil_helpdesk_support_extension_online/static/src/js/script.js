/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.SupportTicketForm = publicWidget.Widget.extend({
    selector: '.custom-card-support-ticket',
    events: {
        'change #ticket_id': '_onCategoryChange',
        'change #support_team_id': '_onTeamChange',
        'click #refreshFields': '_onRefreshFields',
    },

    _fetchOptions: function (url, params) {
        return $.getJSON(url, params || {}).then(function (items) {
            return Array.isArray(items) ? items : [];
        }, function () {
            return [];
        });
    },

    _fillSelect: function ($select, placeholder, items) {
        $select.empty();
        $select.append($('<option>', {
            value: '',
            text: placeholder,
        }));
        items.forEach(function (item) {
            $select.append($('<option>', {
                value: item.id,
                text: item.name,
            }));
        });
    },

    _onCategoryChange: function () {
        var categoryId = this.$('#ticket_id').val();
        var $team = this.$('#support_team_id');
        if (!categoryId) {
            return;
        }
        return this._fetchOptions('/get/category_wise_helpdesk_team', {types: categoryId})
            .then(this._fillSelect.bind(this, $team, 'Select Support Team...'));
    },

    _onTeamChange: function () {
        var teamId = this.$('#support_team_id').val();
        var $category = this.$('#ticket_id');
        if (!teamId || $category.val()) {
            return;
        }
        return this._fetchOptions('/get/team_wise_category', {types: teamId})
            .then(this._fillSelect.bind(this, $category, 'Select Category...'));
    },

    _onRefreshFields: function () {
        var self = this;
        this._fetchOptions('/get/reload_categories')
            .then(function (items) {
                self._fillSelect(self.$('#ticket_id'), 'Select Category...', items);
            });
        this._fetchOptions('/get/reload_teams')
            .then(function (items) {
                self._fillSelect(self.$('#support_team_id'), 'Select Support Team...', items);
            });
    },
});

export default publicWidget.registry.SupportTicketForm;
