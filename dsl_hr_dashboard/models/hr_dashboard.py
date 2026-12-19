# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import datetime, timedelta
from calendar import monthrange
import pytz


class DslHrDashboard(models.AbstractModel):
    _name = 'dsl.hr.dashboard'
    _description = 'HR Dashboard Backend API'

    @api.model
    def get_dashboard_filters(self):
        departments = self.env['hr.department'].search_read([], ['id', 'name'])
        employees = self.env['hr.employee'].search_read([('company_id', 'in', [self.env.company.id, False])], ['id', 'name'])
        
        # Try to find the logged-in user's employee record to set their department as default
        user_emp = self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
        user_dept_id = user_emp.department_id.id if user_emp and user_emp.department_id else False
        user_emp_id = user_emp.id if user_emp else (employees[0]['id'] if employees else False)
        user_emp_name = user_emp.name if user_emp else (employees[0]['name'] if employees else '')

        today = fields.Date.context_today(self)
        current_year = today.year
        current_month = today.month

        months = [
            {'id': '1', 'name': 'January'},
            {'id': '2', 'name': 'February'},
            {'id': '3', 'name': 'March'},
            {'id': '4', 'name': 'April'},
            {'id': '5', 'name': 'May'},
            {'id': '6', 'name': 'June'},
            {'id': '7', 'name': 'July'},
            {'id': '8', 'name': 'August'},
            {'id': '9', 'name': 'September'},
            {'id': '10', 'name': 'October'},
            {'id': '11', 'name': 'November'},
            {'id': '12', 'name': 'December'},
        ]
        years = [str(y) for y in range(current_year - 3, current_year + 3)]

        return {
            'departments': departments,
            'employees': employees,
            'user_department_id': user_dept_id,
            'user_employee_id': user_emp_id,
            'user_employee_name': user_emp_name,
            'current_month': str(current_month),
            'current_year': str(current_year),
            'months': months,
            'years': years,
        }

    @api.model
    def get_daily_management_data(self, start_date=None, end_date=None, department_id=None, employee_id=None):
        if not start_date:
            start_date = fields.Date.context_today(self)
        if not end_date:
            end_date = fields.Date.context_today(self)
            
        target_start_date = fields.Date.from_string(start_date)
        target_end_date = fields.Date.from_string(end_date)
        
        domain = [('company_id', 'in', [self.env.company.id, False])]
        if department_id:
            domain.append(('department_id', '=', int(department_id)))
        if employee_id:
            domain.append(('id', '=', int(employee_id)))
            
        employees = self.env['hr.employee'].search(domain)
        
        summary = {
            'total_employees': len(employees),
            'present': 0, 'late': 0, 'absent': 0, 
            'on_leave': 0, 'early_departure': 0, 'missing_punch': 0
        }
        details = []
        
        wizard_env = self.env['dsl.hr.attendance.report.wizard'].new({})
        user_tz = self.env.user.tz or 'UTC'
        now_local = datetime.now(pytz.utc).astimezone(pytz.timezone(user_tz))
        today_date = fields.Date.from_string(fields.Date.context_today(self))
        
        for employee in employees:
            daily_rows = wizard_env._get_employee_daily_rows(employee, target_start_date, target_end_date)
            if not daily_rows:
                continue
                
            for i, day_data in enumerate(daily_rows):
                current_day = target_start_date + timedelta(days=i)
                status = 'Present'
                remarks = day_data['remarks']
                is_missing_punch = False
                
                # Determine Status
                if day_data['leave_name'] and not day_data['has_attendance']:
                    status = 'On Leave'
                    summary['on_leave'] += 1
                elif day_data.get('holiday_name') and not day_data['has_attendance']:
                    status = 'Holiday'
                    remarks = day_data['holiday_name']
                elif not day_data['has_attendance'] and day_data['scheduled']:
                    status = 'Absent'
                    summary['absent'] += 1
                    remarks = 'No attendance'
                elif day_data['has_attendance']:
                    if not day_data['scheduled']:
                        status = 'Off Day'
                        if day_data.get('holiday_name'):
                            remarks = f"{day_data['holiday_name']} Duty (OT)"
                        else:
                            remarks = 'Weekend Duty (OT)'
                    else:
                        # Count missing check-out on past days for the Missing Punch card filter,
                        # while keeping the employee's status as Late or Present.
                        is_missing_punch = bool(
                            current_day < today_date
                            and day_data['check_out'] in (False, '-', '')
                            and day_data['check_in'] not in (False, '-', '')
                        )
                        if is_missing_punch:
                            summary['missing_punch'] += 1

                        if day_data['late_minutes'] > 0:
                            status = 'Late'
                            summary['late'] += 1
                            remarks = f"{day_data['late_minutes']} min late"
                        elif day_data['early_exit_minutes'] > 0:
                            status = 'Early Exit'
                            summary['early_departure'] += 1
                            remarks = f"Left {day_data['early_exit_minutes']} min early"
                        else:
                            status = 'Present'
                            summary['present'] += 1
                            remarks = '-'
                else:
                    status = 'Off Day'
                    remarks = 'Weekend/Holiday'
                    
                details.append({
                    'date': day_data['date'],
                    'emp_name': employee.name,
                    'department': employee.department_id.name or '-',
                    'check_in': day_data['check_in'] or '-',
                    'check_out': day_data['check_out'] or '-',
                    'working_hrs': day_data['working_hours'] or '-',
                    'status': status,
                    'remarks': remarks,
                    'is_missing_punch': is_missing_punch,
                })
            
        return {
            'summary': summary,
            'details': details
        }

    @api.model
    def get_leave_summary_data(self, department_id=None):
        domain = [('company_id', 'in', [self.env.company.id, False])]
        if department_id:
            domain.append(('department_id', '=', int(department_id)))
            
        employees = self.env['hr.employee'].search(domain)
        details = []
        
        has_custom_emp_id = 'employee_id' in self.env['hr.employee']._fields
        for employee in employees:
            cl_entitled, cl_taken = 0.0, 0.0
            ml_entitled, ml_taken = 0.0, 0.0
            el_entitled, el_taken = 0.0, 0.0
            
            allocations = self.env['hr.leave.allocation'].search([
                ('employee_id', '=', employee.id),
                ('state', '=', 'validate')
            ])
            leaves = self.env['hr.leave'].search([
                ('employee_id', '=', employee.id),
                ('state', '=', 'validate')
            ])
            
            for alloc in allocations:
                name = (alloc.holiday_status_id.name or '').lower()
                days = alloc.number_of_days
                if 'casual' in name or 'cl' in name:
                    cl_entitled += days
                elif 'sick' in name or 'medical' in name or 'ml' in name:
                    ml_entitled += days
                elif 'earn' in name or 'el' in name:
                    el_entitled += days
                    
            for leave in leaves:
                name = (leave.holiday_status_id.name or '').lower()
                days = leave.number_of_days
                if 'casual' in name or 'cl' in name:
                    cl_taken += days
                elif 'sick' in name or 'medical' in name or 'ml' in name:
                    ml_taken += days
                elif 'earn' in name or 'el' in name:
                    el_taken += days
            
            emp_code = getattr(employee, 'employee_id', False) if has_custom_emp_id else getattr(employee, 'identification_id', False)
            emp_display_id = emp_code or str(employee.id)

            details.append({
                'emp_id': emp_display_id,
                'emp_name': employee.name,
                'department': employee.department_id.name or '-',
                'cl_entitled': cl_entitled,
                'cl_taken': cl_taken,
                'cl_balance': cl_entitled - cl_taken,
                'ml_entitled': ml_entitled,
                'ml_taken': ml_taken,
                'ml_balance': ml_entitled - ml_taken,
                'el_entitled': el_entitled,
                'el_taken': el_taken,
                'el_balance': el_entitled - el_taken,
            })
            
        return {
            'details': details
        }

    @api.model
    def get_employee_leave_lookup(self, search_term=None):
        if not search_term:
            return {}
            
        has_custom_emp_id = 'employee_id' in self.env['hr.employee']._fields
        if has_custom_emp_id:
            domain = [
                '|', 
                ('name', 'ilike', search_term),
                ('employee_id', 'ilike', search_term)
            ]
        else:
            domain = [
                '|', 
                ('name', 'ilike', search_term),
                ('identification_id', 'ilike', search_term)
            ]

        employee = self.env['hr.employee'].search(domain, limit=1)
        if not employee:
            return {'error': 'Employee not found'}
            
        emp_code = getattr(employee, 'employee_id', False) if has_custom_emp_id else getattr(employee, 'identification_id', False)
        emp_info = {
            'name': employee.name,
            'id': emp_code or str(employee.id),
            'department': employee.department_id.name or '-',
            'designation': employee.job_id.name or employee.job_title or '-',
            'status': 'Regular' if getattr(employee, 'contract_id', False) else 'Contract/Other'
        }
        
        leave_types = self.env['hr.leave.type'].search([])
        balance_grid = []
        
        for l_type in leave_types:
            # Query allocations
            allocs = self.env['hr.leave.allocation'].search([
                ('employee_id', '=', employee.id),
                ('holiday_status_id', '=', l_type.id),
                ('state', '=', 'validate')
            ])
            entitled = sum(allocs.mapped('number_of_days'))
            
            # Query taken
            leaves = self.env['hr.leave'].search([
                ('employee_id', '=', employee.id),
                ('holiday_status_id', '=', l_type.id),
                ('state', '=', 'validate')
            ])
            taken = sum(leaves.mapped('number_of_days'))
            
            # Query pending (confirm or validate1)
            pending_leaves = self.env['hr.leave'].search([
                ('employee_id', '=', employee.id),
                ('holiday_status_id', '=', l_type.id),
                ('state', 'in', ['confirm', 'validate1'])
            ])
            pending = sum(pending_leaves.mapped('number_of_days'))
            
            if entitled > 0 or taken > 0 or pending > 0:
                balance_grid.append({
                    'leave_type': l_type.name,
                    'entitled': entitled,
                    'taken': taken,
                    'balance': entitled - taken,
                    'pending': pending
                })
                
        # Leave history
        history = []
        recent_leaves = self.env['hr.leave'].search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ['validate', 'confirm', 'validate1'])
        ], order='request_date_from desc', limit=10)
        
        for rl in recent_leaves:
            status_map = {
                'validate': 'Approved',
                'confirm': 'To Approve (Supervisor)',
                'validate1': 'To Validate (HR)'
            }
            history.append({
                'date': rl.request_date_from.strftime('%d %b %Y') if rl.request_date_from else '-',
                'leave_type': rl.holiday_status_id.name,
                'days': rl.number_of_days,
                'status': status_map.get(rl.state, rl.state)
            })
            
        return {
            'emp_info': emp_info,
            'balance_grid': balance_grid,
            'history': history
        }

    @api.model
    def get_employee_typeahead(self, search_term):
        if not search_term or len(search_term) < 2:
            return []
            
        has_custom_emp_id = 'employee_id' in self.env['hr.employee']._fields
        if has_custom_emp_id:
            domain = [
                ('company_id', 'in', [self.env.company.id, False]),
                '|', 
                ('name', 'ilike', search_term),
                ('employee_id', 'ilike', search_term)
            ]
            fields_to_read = ['id', 'name', 'employee_id', 'department_id']
        else:
            domain = [
                ('company_id', 'in', [self.env.company.id, False]),
                '|', 
                ('name', 'ilike', search_term),
                ('identification_id', 'ilike', search_term)
            ]
            fields_to_read = ['id', 'name', 'identification_id', 'department_id']
        
        employees = self.env['hr.employee'].search_read(domain, fields_to_read, limit=10)
        
        results = []
        for emp in employees:
            dept_name = emp['department_id'][1] if emp.get('department_id') else '-'
            emp_id = emp.get('employee_id') or emp.get('identification_id') or str(emp['id'])
            results.append({
                'id': emp['id'],
                'name': emp['name'],
                'emp_id': emp_id,
                'department': dept_name
            })
            
        return results

    @api.model
    def get_monthly_attendance_data(self, month=None, year=None, department_id=None):
        today = fields.Date.context_today(self)
        month_int = int(month) if month else today.month
        year_int = int(year) if year else today.year
        num_days = monthrange(year_int, month_int)[1]
        date_from = datetime(year_int, month_int, 1).date()
        date_to = datetime(year_int, month_int, num_days).date()

        wizard_env = self.env['dsl.hr.attendance.report.wizard'].new({})
        company = self.env.company
        order = 'employee_id, name' if 'employee_id' in self.env['hr.employee']._fields else 'name'

        domain = [
            '|',
            ('company_id', '=', company.id),
            ('company_id', '=', False),
        ]
        if department_id:
            domain.append(('department_id', '=', int(department_id)))

        employees = self.env['hr.employee'].search(domain, order=order)

        rows = []
        total_present = 0
        total_absent = 0
        total_leave_days = 0
        total_late_days = 0
        total_ot_float = 0.0

        for emp in employees:
            row = wizard_env._prepare_monthly_row(emp, date_from, date_to)
            row['emp_db_id'] = emp.id
            rows.append(row)
            total_present += row['present']
            total_absent += row['absent']
            total_leave_days += row.get('leave', 0)
            total_late_days += row['late_days']
            try:
                total_ot_float += float(row['ot_hours']) if row['ot_hours'] not in ('-', '0', '') else 0.0
            except Exception:
                pass

        total_emp = len(employees)

        summary = {
            'total_employees': total_emp,
            'total_absent_days': total_absent,
            'total_leave_days': total_leave_days,
            'total_late_incidents': total_late_days,
            'total_ot_hours': round(total_ot_float, 1),
            'period_str': date_from.strftime('%B %Y'),
        }

        return {
            'summary': summary,
            'rows': rows,
            'month': str(month_int),
            'year': str(year_int),
            'department_id': int(department_id) if department_id else False,
        }

    @api.model
    def get_individual_attendance_data(self, employee_id=None, from_date=None, to_date=None, search_term=None):
        employee = None
        has_custom_emp_id = 'employee_id' in self.env['hr.employee']._fields
        if search_term:
            if has_custom_emp_id:
                domain = [
                    ('company_id', 'in', [self.env.company.id, False]),
                    '|',
                    ('name', 'ilike', search_term),
                    ('employee_id', 'ilike', search_term),
                ]
            else:
                domain = [
                    ('company_id', 'in', [self.env.company.id, False]),
                    '|',
                    ('name', 'ilike', search_term),
                    ('identification_id', 'ilike', search_term),
                ]
            employee = self.env['hr.employee'].search(domain, limit=1)
        elif employee_id:
            employee = self.env['hr.employee'].browse(int(employee_id))
            if not employee.exists():
                employee = None

        if not employee:
            employee = self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
            if not employee:
                employee = self.env['hr.employee'].search([('company_id', 'in', [self.env.company.id, False])], limit=1)

        if not employee:
            return {'error': 'Employee not found.'}

        today = fields.Date.context_today(self)
        if not from_date:
            target_from = today.replace(day=1)
        else:
            target_from = fields.Date.from_string(from_date)

        if not to_date:
            num_days = monthrange(target_from.year, target_from.month)[1]
            target_to = target_from.replace(day=num_days)
        else:
            target_to = fields.Date.from_string(to_date)

        wizard_env = self.env['dsl.hr.attendance.report.wizard'].new({})
        daily_rows = wizard_env._get_employee_daily_rows(employee, target_from, target_to)

        emp_code = wizard_env._get_employee_code_for(employee) or (getattr(employee, 'employee_id', False) if has_custom_emp_id else getattr(employee, 'identification_id', False)) or '-'
        emp_info = {
            'id': employee.id,
            'name': employee.name,
            'code': emp_code,
            'department': employee.department_id.name or '-',
            'designation': employee.job_id.name or employee.job_title or '-',
        }

        scheduled_rows = [r for r in daily_rows if r['scheduled']]
        present_count = sum(1 for r in scheduled_rows if r['has_attendance'])
        leave_count = sum(1 for r in scheduled_rows if not r['has_attendance'] and r['leave_name'])
        absent_count = sum(1 for r in scheduled_rows if not r['has_attendance'] and not r['leave_name'])
        late_count = sum(1 for r in scheduled_rows if r['late_minutes'] > 0)
        total_late_min = int(sum(r['late_minutes'] for r in scheduled_rows))
        early_exit_count = sum(1 for r in scheduled_rows if r['early_exit_minutes'] > 0)
        total_worked_float = sum(r['working_hours_float'] for r in scheduled_rows)
        total_ot_float = sum(r['overtime_hours_float'] for r in daily_rows)

        for r in daily_rows:
            if r['leave_name'] and not r['has_attendance']:
                r['status'] = 'On Leave'
            elif r.get('holiday_name') and not r['has_attendance']:
                r['status'] = 'Holiday'
            elif not r['has_attendance'] and r['scheduled']:
                r['status'] = 'Absent'
            elif r['has_attendance']:
                if not r['scheduled']:
                    r['status'] = 'Holiday' if r.get('holiday_name') else 'Weekend'
                elif r['late_minutes'] > 0:
                    r['status'] = 'Late'
                elif r['early_exit_minutes'] > 0:
                    r['status'] = 'Early Exit'
                else:
                    r['status'] = 'Present'
            elif r['remarks'] == 'Weekend':
                r['status'] = 'Weekend'
            else:
                r['status'] = '-'

        summary = {
            'total_days': (target_to - target_from).days + 1,
            'present_days': present_count,
            'late_days': late_count,
            'total_late_minutes': total_late_min,
            'early_exit_days': early_exit_count,
            'leave_days': leave_count,
            'absent_days': absent_count,
            'total_worked_hours': wizard_env._format_duration(total_worked_float),
            'total_ot_hours': wizard_env._format_duration(total_ot_float),
            'period_str': f"{target_from.strftime('%d %b %Y')} - {target_to.strftime('%d %b %Y')}",
        }

        return {
            'emp_info': emp_info,
            'summary': summary,
            'rows': daily_rows,
            'from_date': fields.Date.to_string(target_from),
            'to_date': fields.Date.to_string(target_to),
        }

    @api.model
    def print_monthly_attendance_pdf(self, month=None, year=None, department_id=None):
        today = fields.Date.context_today(self)
        vals = {
            'report_type': 'monthly',
            'month': str(month or today.month),
            'year': str(year or today.year),
        }
        if department_id:
            vals['department_ids'] = [(6, 0, [int(department_id)])]
        wizard = self.env['dsl.hr.attendance.report.wizard'].create(vals)
        return wizard.action_generate_pdf()

    @api.model
    def print_individual_attendance_pdf(self, employee_id, from_date=None, to_date=None):
        today = fields.Date.context_today(self)
        if not from_date:
            from_date = today.replace(day=1)
        if not to_date:
            target_from = fields.Date.from_string(from_date) if isinstance(from_date, str) else from_date
            to_date = target_from.replace(day=monthrange(target_from.year, target_from.month)[1])

        wizard = self.env['dsl.hr.attendance.report.wizard'].create({
            'report_type': 'individual',
            'employee_id': int(employee_id),
            'from_date': from_date,
            'to_date': to_date,
        })
        return wizard.action_generate_pdf()
