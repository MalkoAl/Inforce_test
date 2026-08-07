from odoo import fields, models, _
from odoo.exceptions import UserError


class EquipmentIssueWizard(models.TransientModel):
    _name = 'equipment.issue.wizard'
    _description = 'Видача основного засобу'

    equipment_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        string='Основний засіб',
        required=True,
        readonly=True,
    )

    employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Співробітник',
        required=True,
    )

    issue_date = fields.Date(
        string='Дата видачі',
        required=True,
        default=fields.Date.context_today,
    )

    note = fields.Text(string='Примітка')

    def action_confirm(self):
        self.ensure_one()

        self.equipment_id.action_issue_equipment(
            employee_id=self.employee_id.id,
            issue_date=self.issue_date,
            note=self.note,
        )

        return {'type': 'ir.actions.act_window_close'}
