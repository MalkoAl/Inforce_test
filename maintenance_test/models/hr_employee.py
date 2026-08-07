from odoo import api, fields, models, _


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    equipment_assignment_history_ids = fields.One2many(
        comodel_name='equipment.assignment.history',
        inverse_name='employee_id',
        string='Історія видачі ОЗ',
    )

    equipment_assignment_count = fields.Integer(
        string='Кількість видач',
        compute='_compute_equipment_assignment_count',
    )

    @api.depends('equipment_assignment_history_ids')
    def _compute_equipment_assignment_count(self):
        for employee in self:
            employee.equipment_assignment_count = len(
                employee.equipment_assignment_history_ids
            )

    def action_open_equipment_assignment_history(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Історія видачі ОЗ'),
            'res_model': 'equipment.assignment.history',
            'view_mode': 'kanban,list,form',
            'domain': [
                ('employee_id', '=', self.id),
            ],
            'context': {
                'default_employee_id': self.id,
            },
        }