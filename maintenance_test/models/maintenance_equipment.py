from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.exceptions import ValidationError


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    assignment_state = fields.Selection(
        selection=[
            ('warehouse', 'In warehouse'),
            ('issued', 'Issued'),
        ],
        string='Status issued',
        default='warehouse',
        required=True,
        tracking=True,
    )

    issued_date = fields.Date(
        string='Date issued',
        readonly=True,
        tracking=True,
    )

    issued_days = fields.Integer(
        string='Quantity days issued',
        compute='_compute_issued_days',
    )

    assignment_history_ids = fields.One2many(
        comodel_name='equipment.assignment.history',
        inverse_name='equipment_id',
        string='Історія видачі',
    )

    assignment_count = fields.Integer(
        string='Кількість видач',
        compute='_compute_assignment_count',
    )

    @api.depends('issued_date', 'assignment_state')
    def _compute_issued_days(self):
        today = fields.Date.context_today(self)
        for equipment in self:
            if (
                    equipment.assignment_state == 'issued'
                    and equipment.issued_date
            ):
                equipment.issued_days = (
                        today - equipment.issued_date
                ).days
            else:
                equipment.issued_days = 0

    @api.depends('assignment_history_ids')
    def _compute_assignment_count(self):
        for equipment in self:
            equipment.assignment_count = len(
                equipment.assignment_history_ids
            )

    def action_open_issue_wizard(self):
        self.ensure_one()

        if self.assignment_state == 'issued':
            raise UserError(
                _('Основний засіб уже виданий.')
            )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Видача основного засобу'),
            'res_model': 'equipment.issue.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_equipment_id': self.id,
            },
        }

    def action_return_equipment(self):
        self.ensure_one()

        if self.assignment_state != 'issued':
            raise UserError(
                _('Основний засіб не виданий співробітнику.')
            )

        active_history = self.env[
            'equipment.assignment.history'
        ].search([
            ('equipment_id', '=', self.id),
            ('state', '=', 'issued'),
        ], limit=1)

        if not active_history:
            raise UserError(
                _('Не знайдено активного запису видачі.')
            )

        return_date = fields.Date.context_today(self)

        active_history.write({
            'return_date': return_date,
            'state': 'returned',
        })

        self.write({
            'employee_id': False,
            'assignment_state': 'warehouse',
            'issued_date': False,
        })

        return True

    @api.constrains('equipment_id', 'state')
    def _check_single_active_assignment(self):
        for record in self.filtered(
                lambda item: item.state == 'issued'
        ):
            duplicate = self.search_count([
                ('equipment_id', '=', record.equipment_id.id),
                ('state', '=', 'issued'),
                ('id', '!=', record.id),
            ])

            if duplicate:
                raise ValidationError(
                    _(
                        'Основний засіб "%s" уже виданий.'
                    ) % record.equipment_id.display_name
                )

    def action_issue_equipment(
            self,
            employee_id,
            issue_date=None,
            note=None,
    ):
        self.ensure_one()

        active_assignment = self.env[
            'equipment.assignment.history'
        ].search([
            ('equipment_id', '=', self.id),
            ('state', '=', 'issued'),
        ], limit=1)

        if self.assignment_state == 'issued' or active_assignment:
            employee_name = (
                active_assignment.employee_id.display_name
                if active_assignment
                else self.employee_id.display_name
            )

            raise ValidationError(
                _(
                    'Основний засіб "%s" уже виданий '
                    'співробітнику "%s".'
                ) % (
                    self.display_name,
                    employee_name,
                )
            )

        issue_date = issue_date or fields.Date.context_today(self)

        history = self.env[
            'equipment.assignment.history'
        ].create({
            'equipment_id': self.id,
            'employee_id': employee_id,
            'issue_date': issue_date,
            'note': note,
            'state': 'issued',
        })

        self.write({
            'employee_id': employee_id,
            'assignment_state': 'issued',
            'issued_date': issue_date,
        })

        return history
