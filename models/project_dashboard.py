# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    contract_amount_main = fields.Monetary(aggregator='sum')

    # 1. Work In Process (WIP)
    dashboard_executed_amount = fields.Monetary(
        string='Executed Amount',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_contract_amount = fields.Monetary(
        string='Contract Amount',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_wip_pct = fields.Float(
        string='Work In Process (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )

    # 2. Profitability (with Analytic Account)
    dashboard_total_cost = fields.Monetary(
        string='Total Cost (Analytic)',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_total_cost_pct = fields.Float(
        string='Total Cost (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )
    dashboard_profitability_pct = fields.Float(
        string='Profitability (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )

    # 3. To Invoice (Certified IPC except Advance / Executed Amount)
    dashboard_certified_ipc_amount = fields.Monetary(
        string='Certified IPC (Excl. Advance)',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_to_invoice_pct = fields.Float(
        string='To Invoice (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )

    # 4. Schedule & Delay
    dashboard_schedule_status = fields.Selection([
        ('not_set', 'Dates Not Set'),
        ('on_schedule', 'On Schedule'),
        ('delayed', 'Delayed'),
    ], string='Schedule Status', compute='_compute_project_dashboard_kpis')
    dashboard_delay_days = fields.Integer(
        string='Delay (Days)',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_schedule_progress_pct = fields.Float(
        string='Schedule Elapsed (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )

    # 5. Budget vs Actual (ACME Integrated Budget Management)
    dashboard_budget_planned = fields.Monetary(
        string='Planned Budget',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_budget_actual = fields.Monetary(
        string='Actual Budget Spent',
        currency_field='currency_id',
        compute='_compute_project_dashboard_kpis',
    )
    dashboard_budget_pct = fields.Float(
        string='Budget Utilization (%)',
        compute='_compute_project_dashboard_kpis',
        digits=(16, 2),
    )

    def _compute_project_dashboard_kpis(self):
        today = fields.Date.today()
        AnalyticLine = self.env['account.analytic.line'].sudo()
        BudgetLine = self.env['acme.department.budget.line'].sudo() if 'acme.department.budget.line' in self.env else False

        for project in self:
            # 1. WIP = (Executed Amount / Contract Amount) * 100
            executed = sum(project.boq_summary_ids.mapped('executed_amount_etb')) or sum(
                project.tender_boq_ids.mapped('executed_amount_etb')
            )
            contract = getattr(project, 'contract_amount_total', 0.0) or sum(
                project.boq_summary_ids.mapped('contract_amount_etb')
            )
            project.dashboard_executed_amount = executed
            project.dashboard_contract_amount = contract
            project.dashboard_wip_pct = (executed / contract * 100.0) if contract else 0.0

            # 2. Profitability = (Total Cost / Executed Amount) * 100 (using Analytic Account)
            total_cost = 0.0
            if project.account_id:
                lines = AnalyticLine.search([
                    ('account_id', '=', project.account_id.id),
                    ('amount', '<', 0),
                ])
                total_cost = sum(-line.amount for line in lines)
            project.dashboard_total_cost = total_cost
            cost_pct = (total_cost / executed * 100.0) if executed else 0.0
            project.dashboard_total_cost_pct = cost_pct
            project.dashboard_profitability_pct = cost_pct

            # 3. To Invoice = (Certified IPC except Advance / Executed Amount) * 100
            certified_ipc = sum(
                cert.amount_total
                for cert in project.payment_certificate_ids
                if cert.state in ('checked', 'approved') and cert.certificate_type != 'advance'
            )
            project.dashboard_certified_ipc_amount = certified_ipc
            project.dashboard_to_invoice_pct = (certified_ipc / executed * 100.0) if executed else 0.0

            # 4. Schedule & Delay
            if project.date_start and project.date:
                total_days = max((project.date - project.date_start).days, 1)
                elapsed_days = max((today - project.date_start).days, 0)
                project.dashboard_schedule_progress_pct = min((elapsed_days / total_days) * 100.0, 100.0)
                if today > project.date:
                    project.dashboard_schedule_status = 'delayed'
                    project.dashboard_delay_days = (today - project.date).days
                else:
                    project.dashboard_schedule_status = 'on_schedule'
                    project.dashboard_delay_days = 0
            elif project.date:
                project.dashboard_schedule_progress_pct = 100.0 if today > project.date else 0.0
                if today > project.date:
                    project.dashboard_schedule_status = 'delayed'
                    project.dashboard_delay_days = (today - project.date).days
                else:
                    project.dashboard_schedule_status = 'on_schedule'
                    project.dashboard_delay_days = 0
            else:
                project.dashboard_schedule_status = 'not_set'
                project.dashboard_delay_days = 0
                project.dashboard_schedule_progress_pct = 0.0

            # 5. Budget vs Actual (from ACME Integrated Budget Management)
            planned_budget = 0.0
            actual_budget = 0.0
            if BudgetLine and project.account_id:
                domain = [
                    '|',
                    ('project_analytic_account_id', '=', project.account_id.id),
                    ('department_analytic_account_id', '=', project.account_id.id),
                ]
                blines = BudgetLine.search(domain)
                budgets = blines.mapped('budget_id')
                planned_budget = sum(
                    (getattr(bud, 'total_direct_cost', 0.0) + getattr(bud, 'total_operating_expense', 0.0))
                    for bud in budgets
                )
                if not planned_budget:
                    planned_budget = sum(
                        sum(b.month_plan_ids.mapped('planned_amount')) if hasattr(b, 'month_plan_ids') else getattr(b, 'planned_amount', 0.0)
                        for b in blines
                    )
                gl_account_ids = blines.mapped('account_id').ids
                al_domain = [('account_id', '=', project.account_id.id), ('amount', '<', 0)]
                if gl_account_ids and 'general_account_id' in AnalyticLine._fields:
                    al_domain.append(('general_account_id', 'in', gl_account_ids))
                actual_budget = sum(-l.amount for l in AnalyticLine.search(al_domain))

            if not planned_budget and project.account_id and 'budget.line' in self.env:
                std_lines = self.env['budget.line'].sudo().search([
                    ('account_id', '=', project.account_id.id),
                ])
                if std_lines:
                    planned_budget = sum(std_lines.mapped('budget_amount'))
                    actual_budget = sum(std_lines.mapped('achieved_amount'))

            project.dashboard_budget_planned = planned_budget
            project.dashboard_budget_actual = actual_budget
            project.dashboard_budget_pct = (actual_budget / planned_budget * 100.0) if planned_budget else 0.0
