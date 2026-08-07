from psycopg2 import IntegrityError

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class EquipmentAssignmentHistory(models.Model):
    _name = 'equipment.assignment.history'
    _description = 'Історія видачі основних засобів'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'issue_date desc, id desc'

    name = fields.Char(
        string='Номер',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('Нове'),
    )

    equipment_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        string='Основний засіб',
        required=True,
        index=True,
        tracking=True,
        ondelete='restrict',
    )

    employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Співробітник',
        required=True,
        index=True,
        tracking=True,
        ondelete='restrict',
    )

    issue_date = fields.Date(
        string='Дата видачі',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )

    return_date = fields.Date(
        string='Дата повернення',
        readonly=True,
        tracking=True,
    )

    state = fields.Selection(
        selection=[
            ('issued', 'Видано'),
            ('returned', 'Повернено'),
        ],
        string='Статус',
        required=True,
        default='issued',
        tracking=True,
        index=True,
    )

    days_count = fields.Integer(
        string='Кількість днів',
        compute='_compute_days_count',
    )

    company_id = fields.Many2one(
        comodel_name='res.company',
        related='equipment_id.company_id',
        store=True,
        index=True,
    )

    note = fields.Text(
        string='Примітка',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            equipment_id = vals.get('equipment_id')
            state = vals.get('state', 'issued')

            if equipment_id and state == 'issued':
                active_assignment = self.search([
                    ('equipment_id', '=', equipment_id),
                    ('state', '=', 'issued'),
                ], limit=1)

                if active_assignment:
                    equipment = self.env[
                        'maintenance.equipment'
                    ].browse(equipment_id)

                    raise ValidationError(
                        _(
                            'Основний засіб "%s" уже виданий '
                            'співробітнику "%s". Спочатку поверніть його.'
                        ) % (
                            equipment.display_name,
                            active_assignment.employee_id.display_name,
                        )
                    )

        try:
            with self.env.cr.savepoint():
                return super().create(vals_list)

        except IntegrityError as error:
            constraint_name = getattr(
                error.diag,
                'constraint_name',
                None,
            )

            if constraint_name == 'equipment_assignment_one_active_uniq':
                raise ValidationError(
                    _(
                        'Цей основний засіб уже має активну видачу. '
                        'Одночасно його можна видати лише одному співробітнику.'
                    )
                ) from error

            raise

    @api.depends('issue_date', 'return_date')
    def _compute_days_count(self):
        today = fields.Date.context_today(self)

        for record in self:
            end_date = record.return_date or today

            if (
                record.issue_date
                and end_date >= record.issue_date
            ):
                record.days_count = (
                    end_date - record.issue_date
                ).days
            else:
                record.days_count = 0

    @api.constrains('issue_date', 'return_date')
    def _check_dates(self):
        for record in self:
            if (
                record.issue_date
                and record.return_date
                and record.return_date < record.issue_date
            ):
                raise ValidationError(
                    _(
                        'Дата повернення не може бути '
                        'раніше дати видачі.'
                    )
                )

    @api.constrains('equipment_id', 'state')
    def _check_single_active_assignment(self):
        for record in self.filtered(
            lambda rec: rec.state == 'issued'
        ):
            duplicate_count = self.search_count([
                ('equipment_id', '=', record.equipment_id.id),
                ('state', '=', 'issued'),
                ('id', '!=', record.id),
            ])

            if duplicate_count:
                raise ValidationError(
                    _(
                        'Основний засіб "%s" уже виданий.'
                    ) % record.equipment_id.display_name
                )

    def init(self):
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            equipment_assignment_one_active_uniq
            ON equipment_assignment_history (equipment_id)
            WHERE state = 'issued'
        """)