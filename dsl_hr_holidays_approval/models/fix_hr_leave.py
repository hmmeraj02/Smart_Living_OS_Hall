import re

with open('hr_leave.py', 'r') as f:
    content = f.read()

# 1. _check_approvers_configured
content = re.sub(
    r'(employee\s*=\s*holiday\.employee_id\s*\n)',
    r'\1                employee_sudo = employee.sudo()\n',
    content
)
content = content.replace('employee.parent_id', 'employee_sudo.parent_id')
content = content.replace('employee.supervisor_id', 'employee_sudo.supervisor_id')

# 2. action_approve_first
content = content.replace('self.employee_id.supervisor_id.user_id', 'self.employee_id.sudo().supervisor_id.user_id')

# 3. action_approve_all
content = content.replace('hol.employee_id.supervisor_id', 'hol.employee_id.sudo().supervisor_id')

# 4. _check_approval_update
content = content.replace('holiday.employee_id.parent_id.user_id', 'holiday.employee_id.sudo().parent_id.user_id')
content = content.replace('holiday.employee_id.supervisor_id.user_id', 'holiday.employee_id.sudo().supervisor_id.user_id')

# 5. _get_responsible_for_approval
content = content.replace('self.employee_id.parent_id.user_id', 'self.employee_id.sudo().parent_id.user_id')
content = content.replace('self.employee_id.leave_manager_id', 'self.employee_id.sudo().leave_manager_id')

with open('hr_leave.py', 'w') as f:
    f.write(content)

print("Patched hr_leave.py")
