/** @odoo-module **/

import { xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { RadioField, radioField } from "@web/views/fields/radio/radio_field";

/**
 * A radio field used strictly as a UI view filter (such as Given / All on
 * Access Rights). Switching it updates the record's reactive data and
 * evalContext so `invisible` expressions re-evaluate immediately, WITHOUT
 * marking the record dirty or triggering Save / Discard indicators.
 */
export class DisplayOnlyRadioField extends RadioField {
    static template = xml`
        <div role="radiogroup" t-attf-class="o_{{ props.orientation }}" t-att-aria-label="props.label">
            <t t-foreach="items" t-as="item" t-key="item[0]">
                <div class="form-check o_radio_item" aria-atomic="true">
                    <input
                        type="radio"
                        class="form-check-input o_radio_input"
                        t-att-checked="item[0] === value"
                        t-att-name="id"
                        t-att-data-value="item[0]"
                        t-att-data-index="item_index"
                        t-att-id="id + '_' + item[0]"
                        t-on-change="() => this.onChange(item)"
                    />
                    <label class="form-check-label o_form_label" t-att-for="id + '_' + item[0]" t-esc="item[1]" />
                </div>
            </t>
        </div>
    `;

    onChange(item) {
        const record = this.props.record;
        const name = this.props.name;
        const next = item[0];
        if (record.data[name] === next) {
            return;
        }
        if (record._values) {
            record._values[name] = next;
        }
        if (record._initialChanges && name in record._initialChanges) {
            record._initialChanges[name] = next;
        }
        if (record._savePoint && record._savePoint.changes && name in record._savePoint.changes) {
            record._savePoint.changes[name] = next;
        }
        record.data[name] = next;
        if (record.evalContext) {
            record.evalContext[name] = next;
        }
        if (record.evalContextWithVirtualIds) {
            record.evalContextWithVirtualIds[name] = next;
        }
    }
}

export const displayOnlyRadioField = {
    ...radioField,
    component: DisplayOnlyRadioField,
    additionalClasses: ["o_field_radio"],
};

registry.category("fields").add("dsl_display_radio", displayOnlyRadioField);
