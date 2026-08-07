{
    "name": "Maintenance Test",
    "version": "18.0.1.0.1",
    "category": "Inventory/Inventory",
    "summary": "",
    'depends': [
        'maintenance',
        'hr',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',

        'data/equipment_assignment_sequence.xml',

         'wizard/equipment_issue_wizard_views.xml',

         'views/maintenance_equipment_views.xml',
        'views/equipment_assignment_history_views.xml',
        'views/hr_employee_views.xml',
        'views/equipment_assignment_menus.xml',

        'report/equipment_issue_templates.xml',
        'report/equipment_issue_report.xml',
    ],
    'installable': True,
    'application': True,
}
