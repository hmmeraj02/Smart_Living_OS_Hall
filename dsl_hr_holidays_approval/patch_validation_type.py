import re

file_path = 'models/hr_leave.py'
with open(file_path, 'r') as f:
    content = f.read()

old_field = "], string='Validation Type', compute='_compute_validation_type', store=True, readonly=False, precompute=True)"
new_field = "], string='Validation Type', compute='_compute_validation_type', store=True, readonly=False, precompute=True, related=False)"

content = content.replace(old_field, new_field)

with open(file_path, 'w') as f:
    f.write(content)

print("Patched validation_type")
