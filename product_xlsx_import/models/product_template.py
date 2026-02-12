from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    x_brand = fields.Char(string="Brand")
