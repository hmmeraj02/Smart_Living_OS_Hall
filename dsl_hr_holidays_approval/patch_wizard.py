import re

file_path = 'wizards/leave_approval_wizard.py'
with open(file_path, 'r') as f:
    content = f.read()

content = content.replace("subtype='mt_comment'", "subtype_xmlid='mail.mt_comment'")

with open(file_path, 'w') as f:
    f.write(content)

print("Patched wizard")
