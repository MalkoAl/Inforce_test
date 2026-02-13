from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    x_brand = fields.Char(string="Brand")
    brand_id = fields.Many2one(
        "product.brand",
        string="Brand",
        index=True,
        ondelete="set null",
    )
