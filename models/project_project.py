from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    dashboard_contract_amount = fields.Monetary(
        string='Contract Amount (ETB)', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_executed_amount = fields.Monetary(
        string='Executed Amount (ETB)', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_wip_percent = fields.Float(
        string='Work in Progress (%)', compute='_compute_project_dashboard')
    dashboard_actual_cost = fields.Monetary(
        string='Actual Cost', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_profitability = fields.Float(
        string='Profitability (%)', compute='_compute_project_dashboard',
        help='Actual project cost divided by executed amount, expressed as a percentage.')
    dashboard_ipc_amount = fields.Monetary(
        string='Certified IPC (excluding advances)', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_to_invoice_percent = fields.Float(
        string='To Invoice (%)', compute='_compute_project_dashboard')
    dashboard_planned_budget = fields.Monetary(
        string='Planned Budget', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_actual_budget = fields.Monetary(
        string='Actual Budget Expenditure', compute='_compute_project_dashboard',
        currency_field='currency_id')
    dashboard_budget_percent = fields.Float(
        string='Budget Utilization (%)', compute='_compute_project_dashboard')
    dashboard_planned_start = fields.Date(
        string='Planned Start', compute='_compute_project_dashboard')
    dashboard_planned_end = fields.Date(
        string='Planned End', compute='_compute_project_dashboard')
    dashboard_schedule_status = fields.Char(
        string='Schedule Status', compute='_compute_project_dashboard')
    dashboard_schedule_elapsed = fields.Float(
        string='Schedule Elapsed (%)', compute='_compute_project_dashboard')
    dashboard_analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='account_id', readonly=False)

    @api.depends(
        'contract_sum', 'boq_summary_ids.contract_amount_etb',
        'boq_summary_ids.executed_amount_etb',
        'tender_boq_ids.contract_amount_etb', 'tender_boq_ids.executed_amount_etb',
        'payment_certificate_ids.state', 'payment_certificate_ids.certificate_type',
        'payment_certificate_ids.amount_untaxed', 'task_ids.planned_start_date',
        'task_ids.planned_end_date', 'account_id')
    def _compute_project_dashboard(self):
        BudgetLine = self.env['acme.department.budget.line'].sudo()
        MonthPlan = self.env['acme.budget.month.plan'].sudo()
        for project in self:
            currency = project.currency_id or project.company_id.currency_id
            # Use summary-sheet totals when available; otherwise roll up BOQ items.
            contract = project.contract_sum
            executed = sum(project.boq_summary_ids.mapped('executed_amount_etb'))
            if not project.boq_summary_ids:
                executed = sum(project.tender_boq_ids.mapped('executed_amount_etb'))

            analytic = project.account_id
            lines = BudgetLine.browse()
            if analytic:
                company = project.company_id or self.env.company
                lines = BudgetLine.search([
                    ('project_analytic_account_id', '=', analytic.id),
                    ('budget_id.company_id', '=', company.id),
                    ('budget_id.state', '=', 'approved'),
                    ('plan_type', '=', 'cost'),
                ])
            # For each department and fiscal year use the newest approved revision.
            budgets = lines.mapped('budget_id')
            latest = {}
            for budget in budgets:
                key = (budget.department_id.id, budget.fiscal_year)
                if key not in latest or budget.version_number > latest[key].version_number:
                    latest[key] = budget
            budget_ids = set(budget.id for budget in latest.values())
            planned = sum(
                line.annual_planned for line in lines
                if line.budget_id.id in budget_ids)
            selected_lines = lines.filtered(lambda line: line.budget_id.id in budget_ids)
            plans = MonthPlan.search([('budget_line_id', 'in', selected_lines.ids)])
            actual = sum(plan.actual_amount + plan.integrated_actual_amount for plan in plans)

            cost_ratio = actual / executed * 100.0 if executed else 0.0
            ipc = sum(
                cert.amount_untaxed for cert in project.payment_certificate_ids
                if cert.certificate_type == 'interim' and cert.state == 'approved')
            tasks = project.task_ids.filtered(lambda task: task.active)
            starts = [d for d in tasks.mapped('planned_start_date') if d]
            ends = [d for d in tasks.mapped('planned_end_date') if d]
            start = min(starts) if starts else False
            end = max(ends) if ends else False
            today = fields.Date.context_today(project)
            if not start or not end:
                schedule_status = 'Dates Not Set'
                elapsed = 0.0
            elif today < start:
                schedule_status = 'Not Started'
                elapsed = 0.0
            elif today > end:
                schedule_status = 'Overdue'
                elapsed = 100.0
            else:
                span = (end - start).days
                elapsed = ((today - start).days / span * 100.0) if span else 100.0
                schedule_status = 'On Schedule'

            project.dashboard_contract_amount = currency.round(contract)
            project.dashboard_executed_amount = currency.round(executed)
            project.dashboard_wip_percent = executed / contract * 100.0 if contract else 0.0
            project.dashboard_actual_cost = currency.round(actual)
            project.dashboard_profitability = cost_ratio
            project.dashboard_ipc_amount = currency.round(ipc)
            project.dashboard_to_invoice_percent = ipc / executed * 100.0 if executed else 0.0
            project.dashboard_planned_budget = currency.round(planned)
            project.dashboard_actual_budget = currency.round(actual)
            project.dashboard_budget_percent = actual / planned * 100.0 if planned else 0.0
            project.dashboard_planned_start = start
            project.dashboard_planned_end = end
            project.dashboard_schedule_status = schedule_status
            project.dashboard_schedule_elapsed = elapsed









