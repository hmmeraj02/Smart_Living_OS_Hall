import re

with open('hr_leave.py', 'r') as f:
    content = f.read()

# Replace the validation_type definition
old_field = "], string='Validation Type', compute='_compute_validation_type', store=True, readonly=True)"
new_field = "], string='Validation Type', compute='_compute_validation_type', store=True, readonly=False, precompute=True)"

content = content.replace(old_field, new_field)

# Replace create method to ensure validation_type is populated in vals_list
create_method_old = """    @api.model_create_multi
    def create(self, vals_list):
        records = super(HrLeave, self).create(vals_list)
        records._compute_validation_type()
        return records"""

create_method_new = """    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            emp_id = vals.get('employee_id')
            if not emp_id:
                emp_id = self.env.user.employee_id.id
            if emp_id:
                emp = self.env['hr.employee'].browse(emp_id)
                level = emp.leave_validation_level
                if level == '2_layer':
                    vals['validation_type'] = 'both'
                elif level == '1_layer':
                    vals['validation_type'] = 'manager'
                else:
                    vals['validation_type'] = 'no_validation'
        records = super(HrLeave, self).create(vals_list)
        return records"""

content = content.replace(create_method_old, create_method_new)

with open('hr_leave.py', 'w') as f:
    f.write(content)

print("Patched validation_type and create method")
