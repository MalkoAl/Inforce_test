import base64
import io
from collections import defaultdict

from openpyxl import load_workbook

from odoo import _, fields, models
from odoo.exceptions import UserError


class ProductXlsxImportWizard(models.TransientModel):
    _name = "product.xlsx.import.wizard"
    _description = "Import products and variants from XLSX"

    file_data = fields.Binary(string="XLSX file",
                              required=True)
    file_name = fields.Char(string="Filename")

    update_existing = fields.Boolean(
        string="Update existing records",
        default=True,
        help="If checked, repeated import "
             "updates templates/variants and prices.",
    )
    create_uom_if_missing = fields.Boolean(
        string="Create UoM if missing",
        default=True,
        help="If checked, "
             "missing units of measure "
             "will be created automatically.",
    )

    result_message = fields.Text(string="Result", readonly=True)

    # Keep mapping in one place (easy to extend with new columns)
    COLUMN_MAP = {
        "Артикул": "sku",
        "Товар": "product_name",
        "Бренд": "brand",
        "Варіант": "variant",
        "Одиниця вимірювання": "uom",
        "Ціна за одиницю": "price",
    }

    def action_import(self):
        """Import products/variants from the
         uploaded XLSX file."""
        self.ensure_one()
        rows = self._read_xlsx_rows()

        grouped = defaultdict(list)
        for r in rows:
            product_name = (r.get("product_name") or "").strip()
            brand = (r.get("brand") or "").strip()

            attr_name, val_name = self._parse_variant(r.get("variant")
                                                      or "")
            r["_attr_name"] = attr_name
            r["_val_name"] = val_name

            # One template per (product, brand, attribute)
            # to avoid attribute combinations
            grouped[(product_name, brand, attr_name)].append(r)

        imported = 0
        updated = 0
        skipped = 0

        for (product_name, brand, attr_name), items in grouped.items():
            template = self._get_or_create_template(product_name,
                                                    brand,
                                                    attr_name,
                                                    items[0])

            # One attribute per template: collect all values
            value_names = {it["_val_name"] for it in items}
            self._ensure_attribute_lines(template, {attr_name: value_names})

            # Base price = min price within this group; extras = row_price - base_price
            prices = [float(i.get("price") or 0.0) for i in items]
            base_price = min(prices) if prices else 0.0

            if self.update_existing or not template.list_price:
                template.list_price = base_price

            value_price_map = {
                (attr_name, it["_val_name"]): float(it.get("price") or 0.0)
                for it in items
            }
            self._apply_price_extras(template, base_price, value_price_map)

            # Ensure variants get proper SKUs
            for it in items:
                sku = (it.get("sku") or "").strip()
                if not sku:
                    skipped += 1
                    continue

                val_name = it["_val_name"]

                variant = self._find_variant_by_sku(sku)
                if variant:
                    if not self.update_existing:
                        skipped += 1
                        continue

                    if variant.product_tmpl_id != template:
                        raise UserError(
                            _("SKU '%s' already exists "
                              "on another product.") % sku)

                    self._update_variant(variant, sku)
                    updated += 1
                    continue

                variant2 = self._find_variant_by_value(template,
                                                       attr_name,
                                                       val_name)
                if not variant2:
                    template._create_variant_ids()
                    template.flush_recordset()
                    variant2 = self._find_variant_by_value(template,
                                                           attr_name,
                                                           val_name)

                if not variant2:
                    skipped += 1
                    continue

                self._update_variant(variant2, sku)
                imported += 1

        self.result_message = _(
            "Import finished.\nImported: %s\nUpdated: %s\nSkipped: %s"
        ) % (imported, updated, skipped)

        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }

    # -----------------------
    # XLSX reading
    # -----------------------
    def _read_xlsx_rows(self):
        try:
            binary = base64.b64decode(self.file_data)
            wb = load_workbook(filename=io.BytesIO(binary),
                               data_only=True)
        except Exception as exc:
            raise UserError(_("Cannot read XLSX file: %s") % exc) from exc

        ws = wb.active
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
        headers = [h.strip() if isinstance(h, str) else h for h in headers]

        unknown = [h for h in headers if h not in self.COLUMN_MAP]
        if unknown:
            raise UserError(_("Unknown columns in file: %s") % ", ".join(map(str, unknown)))

        col_index = {self.COLUMN_MAP[h]: idx + 1 for idx, h in enumerate(headers)}

        rows = []
        for row in range(2, ws.max_row + 1):
            sku = ws.cell(row, col_index["sku"]).value
            product_name = ws.cell(row, col_index["product_name"]).value
            if not sku or not product_name:
                continue

            rows.append(
                {
                    "sku": str(sku).strip(),
                    "product_name": str(product_name).strip(),
                    "brand": (ws.cell(row, col_index["brand"]).value or "").strip()
                    if isinstance(ws.cell(row, col_index["brand"]).value, str)
                    else (ws.cell(row, col_index["brand"]).value or ""),
                    "variant": str(ws.cell(row, col_index["variant"]).value or "").strip(),
                    "uom": str(ws.cell(row, col_index["uom"]).value or "").strip(),
                    "price": ws.cell(row, col_index["price"]).value or 0.0,
                    "_rownum": row,
                }
            )

        if not rows:
            raise UserError(_("Row %s: Invalid variant format: %s") % (row["_rownum"], row["variant"]))
        return rows

    # -----------------------
    # Business logic helpers
    # -----------------------
    def _parse_variant(self, variant_str):
        """
        Expected format: 'Attribute: Value'
        Example: 'Колір: синій'
        """
        if not variant_str or ":" not in variant_str:
            raise UserError(_("Invalid variant format: '%s'") % (variant_str or ""))
        attr, val = variant_str.split(":", 1)
        attr_name = attr.strip()
        val_name = val.strip()
        if not attr_name or not val_name:
            raise UserError(_("Invalid variant format: '%s'") % variant_str)
        return attr_name, val_name

    def _get_or_create_uom(self, name):
        Uom = self.env["uom.uom"]
        Category = self.env["uom.category"]

        uom = Uom.search([("name", "=", name)], limit=1)
        if uom:
            return uom

        if not self.create_uom_if_missing:
            raise UserError(_("UoM '%s' not found.") % name)

        # One common category for imported units
        category = Category.search([("name", "=", "Imported Units")], limit=1)
        if not category:
            category = Category.create({"name": "Imported Units"})

        # Ensure category has exactly one reference UoM
        ref_uom = Uom.search(
            [("category_id", "=", category.id), ("uom_type", "=", "reference")],
            limit=1,
        )
        if not ref_uom:
            ref_uom = Uom.create(
                {
                    "name": "Imported Unit",
                    "category_id": category.id,
                    "uom_type": "reference",
                    "factor_inv": 1.0,
                    "rounding": 0.01,
                }
            )

        # Create new UoM as 'smaller' with 1:1 ratio to reference
        return Uom.create(
            {
                "name": name,
                "category_id": category.id,
                "uom_type": "smaller",
                "factor_inv": 1.0,
                "rounding": 0.01,
            }
        )

    def _get_or_create_template(self, product_name,
                                brand_name, attr_name,
                                first_row):
        uom_name = first_row.get("uom") or ""
        uom = self._get_or_create_uom(uom_name) if uom_name else False

        brand = self._get_or_create_brand(brand_name)

        display_name = f"{product_name} / {brand_name or '-'} / {attr_name}"
        template = (
            self.env["product.template"].search([("name", "=", display_name)],
                                                limit=1))

        vals = {
            "name": display_name,
            "type": "consu",
            "brand_id": brand.id if brand else False,
        }

        type_selection = (
            dict(self.env["product.template"]._fields["type"].selection))
        if "consu" in type_selection:
            vals["type"] = "consu"

        if uom:
            vals["uom_id"] = uom.id
            vals["uom_po_id"] = uom.id

        if template:
            if self.update_existing:
                template.write(vals)
            return template

        return self.env["product.template"].create(vals)

    def _ensure_attribute_lines(self, template, attr_values_map):
        Attribute = self.env["product.attribute"]
        Value = self.env["product.attribute.value"]

        for attr_name, value_names in attr_values_map.items():
            attribute = Attribute.search([("name", "=", attr_name)],
                                         limit=1)
            if not attribute:
                attribute = Attribute.create({"name": attr_name,
                                              "create_variant": "always"})

            values = (
                Value.search([("attribute_id", "=", attribute.id),
                              ("name", "in", list(value_names))]))
            existing_names = set(values.mapped("name"))
            for missing in (set(value_names) - existing_names):
                Value.create({"attribute_id": attribute.id,
                              "name": missing})

            # Ensure line on template
            line = (
                template.attribute_line_ids.filtered(lambda l: l.attribute_id == attribute))
            all_values = Value.search([("attribute_id", "=", attribute.id),
                                       ("name", "in", list(value_names))])
            if line:
                line.write({"value_ids": [(6, 0, all_values.ids)]})
            else:
                template.write({
                    "attribute_line_ids": [(0, 0, {
                        "attribute_id": attribute.id,
                        "value_ids": [(6, 0, all_values.ids)],
                    })]
                })

        # Make sure variants are generated
        template._create_variant_ids()
        template.flush_recordset()

    def _apply_price_extras(self, template,
                            base_price,
                            value_price_map):
        """
        Odoo 18: set price_extra on product.template.attribute.value
        value_price_map: {(attr_name, val_name): absolute_price}
        """
        PTAV = self.env["product.template.attribute.value"]
        Attribute = self.env["product.attribute"]
        Value = self.env["product.attribute.value"]

        for (attr_name, val_name), target in value_price_map.items():
            attribute = Attribute.search([("name", "=", attr_name)], limit=1)
            if not attribute:
                continue

            pav = Value.search(
                [("attribute_id", "=", attribute.id), ("name", "=", val_name)],
                limit=1,
            )
            if not pav:
                continue

            ptav = PTAV.search(
                [
                    ("product_tmpl_id", "=", template.id),
                    ("product_attribute_value_id", "=", pav.id),
                ],
                limit=1,
            )
            if not ptav:
                continue

            ptav.price_extra = float(target) - float(base_price)

    def _update_variant(self, variant, sku):
        # Ensure SKU
        if variant.default_code != sku:
            variant.default_code = sku

    def _find_variant_by_sku(self, sku):
        """Find product.product by default_code (SKU)."""
        return self.env["product.product"].search([("default_code", "=", sku)], limit=1)

    def _find_variant_by_value(self, template, attr_name, val_name):
        """
        Find variant within a template by (attribute name, value name).
        In Odoo 18 variants expose product_template_attribute_value_ids.
        """
        for variant in template.product_variant_ids:
            for ptav in variant.product_template_attribute_value_ids:
                if (
                    ptav.attribute_id.name == attr_name
                    and ptav.product_attribute_value_id.name == val_name
                ):
                    return variant
        return False

    def _get_or_create_brand(self, name):
        """Get or create brand by exact name (safe with unique SQL constraint)."""
        name = (name or "").strip()
        if not name:
            return False

        Brand = self.env["product.brand"]

        brand = Brand.search([("name", "=", name)], limit=1)
        if brand:
            return brand

        try:
            return Brand.create({"name": name})
        except Exception:
            # In case of race condition with unique constraint
            brand = Brand.search([("name", "=", name)], limit=1)
            if brand:
                return brand
            raise

