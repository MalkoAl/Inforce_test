from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestEquipmentAssignment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.employee_1 = cls.env['hr.employee'].create({
            'name': 'Тестовий співробітник 1',
        })

        cls.employee_2 = cls.env['hr.employee'].create({
            'name': 'Тестовий співробітник 2',
        })

        cls.equipment = cls.env['maintenance.equipment'].create({
            'name': 'Тестовий ноутбук',
            'model': 'Test Model',
            'serial_no': 'TEST-001',
        })

    def _issue_equipment(self, employee=None, issue_date=None):
        employee = employee or self.employee_1
        issue_date = issue_date or fields.Date.today()

        wizard = self.env['equipment.issue.wizard'].create({
            'equipment_id': self.equipment.id,
            'employee_id': employee.id,
            'issue_date': issue_date,
        })

        wizard.action_confirm()

    def test_01_issue_equipment(self):
        self._issue_equipment()

        self.assertEqual(
            self.equipment.assignment_state,
            'issued',
        )
        self.assertEqual(
            self.equipment.employee_id,
            self.employee_1,
        )
        self.assertEqual(
            self.equipment.issued_date,
            fields.Date.today(),
        )

        history = self.env[
            'equipment.assignment.history'
        ].search([
            ('equipment_id', '=', self.equipment.id),
            ('state', '=', 'issued'),
        ])

        self.assertEqual(len(history), 1)
        self.assertEqual(history.employee_id, self.employee_1)

    def test_02_cannot_issue_twice(self):
        self._issue_equipment(self.employee_1)

        second_wizard = self.env[
            'equipment.issue.wizard'
        ].create({
            'equipment_id': self.equipment.id,
            'employee_id': self.employee_2.id,
            'issue_date': fields.Date.today(),
        })

        with self.assertRaises(UserError):
            second_wizard.action_confirm()

    def test_03_return_equipment(self):
        self._issue_equipment()

        self.equipment.action_return_equipment()

        self.assertEqual(
            self.equipment.assignment_state,
            'warehouse',
        )
        self.assertFalse(self.equipment.employee_id)
        self.assertFalse(self.equipment.issued_date)

        history = self.env[
            'equipment.assignment.history'
        ].search([
            ('equipment_id', '=', self.equipment.id),
        ], limit=1)

        self.assertEqual(history.state, 'returned')
        self.assertEqual(
            history.return_date,
            fields.Date.today(),
        )

    def test_04_issue_again_after_return(self):
        self._issue_equipment(self.employee_1)
        self.equipment.action_return_equipment()
        self._issue_equipment(self.employee_2)

        self.assertEqual(
            self.equipment.assignment_state,
            'issued',
        )
        self.assertEqual(
            self.equipment.employee_id,
            self.employee_2,
        )

        history_count = self.env[
            'equipment.assignment.history'
        ].search_count([
            ('equipment_id', '=', self.equipment.id),
        ])

        self.assertEqual(history_count, 2)

    def test_05_cannot_return_warehouse_equipment(self):
        with self.assertRaises(UserError):
            self.equipment.action_return_equipment()

    def test_06_invalid_return_date(self):
        issue_date = fields.Date.today()
        return_date = issue_date - timedelta(days=1)

        with self.assertRaises(ValidationError):
            self.env[
                'equipment.assignment.history'
            ].create({
                'equipment_id': self.equipment.id,
                'employee_id': self.employee_1.id,
                'issue_date': issue_date,
                'return_date': return_date,
                'state': 'returned',
            })

    def test_07_only_one_active_assignment(self):
        self.env[
            'equipment.assignment.history'
        ].create({
            'equipment_id': self.equipment.id,
            'employee_id': self.employee_1.id,
            'issue_date': fields.Date.today(),
            'state': 'issued',
        })

        with self.assertRaises(ValidationError):
            self.env[
                'equipment.assignment.history'
            ].create({
                'equipment_id': self.equipment.id,
                'employee_id': self.employee_2.id,
                'issue_date': fields.Date.today(),
                'state': 'issued',
            })

    def test_08_days_count_for_returned_equipment(self):
        issue_date = fields.Date.today() - timedelta(days=5)
        return_date = fields.Date.today()

        history = self.env[
            'equipment.assignment.history'
        ].create({
            'equipment_id': self.equipment.id,
            'employee_id': self.employee_1.id,
            'issue_date': issue_date,
            'return_date': return_date,
            'state': 'returned',
        })

        self.assertEqual(history.days_count, 5)