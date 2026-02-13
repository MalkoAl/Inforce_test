from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProductBrand(models.Model):
    _name = "product.brand"
    _description = "Product Brand"
    _order = "name"

    name = fields.Char(required=True, index=True)
    active = fields.Boolean(default=True)
    product_tmpl_count = fields.Integer(
        string="Products",
        compute="_compute_product_tmpl_count",
    )

    _sql_constraints = [
        ("product_brand_name_uniq", "unique(name)",
         "Brand name must be unique."),
    ]

    @api.constrains("name")
    def _check_name_not_empty(self):
        for rec in self:
            if rec.name and not rec.name.strip():
                raise ValidationError(_("Brand name cannot be empty."))

    def _compute_product_tmpl_count(self):
        ProductTemplate = self.env["product.template"]
        for brand in self:
            brand.product_tmpl_count = ProductTemplate.search_count(
                [("brand_id", "=", brand.id)]
            )
