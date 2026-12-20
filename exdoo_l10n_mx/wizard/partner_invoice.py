# -*- encoding: utf-8 -*-
###########################################################################################
#
#   Author: Exdoo SAS (www.exdoo.mx)

# La presente licencia y derechos de autor aplica todos los módulos desarrollados por Experts
# y Exdoo en las versiones de Openerp v6.1, Openerp 7.0, Odoo v8.0, Odoo v10, Odoo v12, 
# Odoo v13, Odoo v14 y Odoo v15.

# Los módulos que se realizan son creados para las versiones comunidad así como para las 
# versiones Enterprise.

# Todos los derechos están reservados a nombre de Experts SAS, Experts MX, Exdoo o empresas 
# filiales a nosotros, estos derechos incluyen el código fuente así como la propiedad 
# intelectual funcional del módulo a menos que el módulo se haya publicado por Experts en 
# algún canal o repositorio comunitario.

# Los módulos pueden ser utilizados, 
# ejecutados y modificados solo si se tiene una orden de compra válida para los módulos en 
# cuestión.

# Por ningún motivo los módulos pueden ser redistribuidos o revendidos sin consentimiento 
# explícito de Experts SAS, Experts MX, Exdoo o sus empresas filiales.

# Los módulos se entregan "Como están" con ninguna garantía de perpetuidad de funcionamiento 
# a menos que se tenga un contrato de soporte con Experts SAS, Experts MX, Exdoo o cualquiera 
# de sus empresas filiales.

# Si tiene alguna duda o sugerencia puede escribirnos un correo a: info@exdoo.mx

###########################################################################################

from odoo import api, fields, models, _
import time
from odoo.http import request

class PartnerInvoiceWizard(models.TransientModel):
    _name = 'partner.invoice.wizard'

    _description = "Asistente timbrado CFDI"
    _rec_name = "partner_id"

    def _compute_uso_cfdi_ids_allowed(self):
        usos_cfdi_rows = self.env['res.uso.cfdi'].search([])
        for wiz_row in self:
            if wiz_row.partner_reg_fis_id:
                usos_cfdi_allow_rows = usos_cfdi_rows.filtered(lambda uso_row: wiz_row.partner_reg_fis_id in uso_row.reg_fiscal_ids)
                if not usos_cfdi_allow_rows:
                    usos_cfdi_allow_rows = usos_cfdi_rows
            else:
                usos_cfdi_allow_rows = usos_cfdi_rows
            wiz_row.uso_cfdi_ids = usos_cfdi_allow_rows
        return {}

    partner_id = fields.Many2one('res.partner', 'Cliente', required=True)
    invoice_id = fields.Many2one('account.move', 'Factura', required=True, ondelete='cascade')
    vat = fields.Char('RFC', size=64, required=True)
    street = fields.Char('Calle')
    street2 = fields.Char('Colonia')
    l10n_mx_street3 = fields.Char('No. Externo', size=128)
    l10n_mx_street4 = fields.Char('No. Interno', size=128)
    l10n_mx_city2 = fields.Char('Localidad', size=128)
    zip = fields.Char('C.P', size=24, change_default=True)
    city = fields.Char('Ciudad')
    state_id = fields.Many2one("res.country.state", 'Estado', ondelete='restrict')
    country_id = fields.Many2one('res.country', 'Pais', ondelete='restrict')
    email = fields.Char('Email')
    pay_forma_id = fields.Many2one('res.forma.pago','Forma de Pago')
    pay_method_id = fields.Many2one('res.met.pago','Método de Pago')
    sign = fields.Boolean('Timbrada',copy=False)
    partner_reg_fis_id = fields.Many2one('res.reg.fiscal','Régimen fiscal del cliente', related="partner_id.reg_fis_id", store=True)
    uso_cfdi_id = fields.Many2one('res.uso.cfdi', 'Uso CFDI', domain="[('id', 'in', allowed_uso_cfdi_partner_ids)]")
    allowed_uso_cfdi_partner_ids = fields.Many2many(
        comodel_name='res.uso.cfdi', compute="_compute_allowed_uso_cfdi_partner_ids"
    )
    ppd_method_payment = fields.Boolean('Metodo de pago PPD', default=False)
    reg_fis_id = fields.Many2one('res.reg.fiscal', 'Régimen Fiscal', help="Regimen fiscal con el que se creara la factura al cliente.")
    show_reg_fis = fields.Boolean('Mostrar Régimen Fiscal', default=False)
    uso_cfdi_ids = fields.Many2many('res.uso.cfdi', string="Uso de CFDI permitido",
        compute='_compute_uso_cfdi_ids_allowed')
    
    @api.depends('partner_reg_fis_id')
    def _compute_allowed_uso_cfdi_partner_ids(self):
        for record in self:
            if record.partner_reg_fis_id:
                domain = [('reg_fiscal_ids', 'in', record.partner_reg_fis_id.ids)]
                record.allowed_uso_cfdi_partner_ids = self.env['res.uso.cfdi'].search(domain) 
            else:
                record.allowed_uso_cfdi_partner_ids = self.env['res.uso.cfdi'].search([])
      
    
    @api.onchange('partner_id')
    def onchange_partner_id(self):
        if not self.partner_id:
            self.vat = False
            self.street = False
            self.street2 = False
            self.l10n_mx_street3 = False
            self.l10n_mx_street4 = False
            self.l10n_mx_city2 = False
            self.zip = False
            self.city = False
            self.state_id = False
            self.country_id = False
            self.uso_cfdi_id = False
            return {}
        partner_row = self.partner_id
        self.vat = partner_row.vat or ''
        self.street = partner_row.street or ''
        self.street2 = partner_row.street2 or ''
        self.l10n_mx_street3 = partner_row.l10n_mx_street3
        self.l10n_mx_street4 = partner_row.l10n_mx_street4
        self.l10n_mx_city2 = partner_row.l10n_mx_city2
        self.zip = partner_row.zip
        self.city = partner_row.city
        self.state_id = partner_row.state_id.id
        self.country_id = partner_row.country_id.id
        self.email = partner_row.email
        self.pay_forma_id = partner_row.forma_pago_id.id
        self.pay_method_id = partner_row.met_pago_id.id
        self.uso_cfdi_id = partner_row.uso_cfdi_id and partner_row.uso_cfdi_id.id or False
        return {}

    def update_partner(self):
        wizard_row = self
        vals = {
            'vat': wizard_row.vat,
            'street': wizard_row.street,
            'street2': wizard_row.street2,
            'l10n_mx_street3': wizard_row.l10n_mx_street3,
            'l10n_mx_street4': wizard_row.l10n_mx_street4,
            'l10n_mx_city2': wizard_row.l10n_mx_city2,
            'zip': wizard_row.zip,
            'city': wizard_row.city,
            'state_id': wizard_row.state_id.id,
            'country_id': wizard_row.country_id.id,
            'email': wizard_row.email,
            'forma_pago_id': wizard_row.pay_forma_id.id,
            'met_pago_id': wizard_row.pay_method_id.id,
            'uso_cfdi_id': wizard_row.uso_cfdi_id.id
        }
        self.partner_id.write(vals)
        return True

    def return_cfdi_report(self, ids):
        return  {
            'type': 'ir.actions.report.xml',
            'report_name': 'exdoo_l10n_mx.invoice_pdf',
            'datas': {'ids': ids},
        }

    def create_cfdi(self):
        # Si se actualizarán los parámetros del cliente
        if self.invoice_id.company_id.update_partner:
            self.update_partner()
        else:
            if self.email:
                if self.email != self.partner_id.email:
                    self.partner_id.email = self.email
        usr_obj = self.env['res.users']
        if self.pay_method_id.name == 'PPD':
            forma_pago_row = self.env['res.forma.pago'].search([('name','=','99')], limit=1)
            if forma_pago_row:
                self.write({'pay_forma_id': forma_pago_row.id})
        res=False
        if self.invoice_id.move_type in ('out_invoice','out_refund'):
            company = usr_obj.browse(self.env.uid).company_id.id
            self.invoice_id.write({'forma_pago_id': self.pay_forma_id.id, 'met_pago_id': self.pay_method_id.id, 'cfdi_partner_id': self.partner_id.id, 'uso_cfdi_id': self.uso_cfdi_id.id, 'reg_fis_id': self.reg_fis_id.id})
            # self.invoice_id.acton_invoice_open()
            self.write({'sign':True})
            self.invoice_id.create_cfdi()
            # ~ return self.return_cfdi_report([self.invoice_id.id])
            # self.invoice_pdf_attach(self.invoice_id.id)
            return self.action_view_invoice()

    def action_view_invoice(self):
        invoices = self.invoice_id
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_out_invoice_type")
       
        form_view = [(self.env.ref('account.view_move_form').id, 'form')]
        if 'views' in action:
            action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
        else:
            action['views'] = form_view
        action['res_id'] = invoices.id
        context = {
            'default_move_type': 'out_invoice',
        }
        action['context'] = context
        return action

    @api.onchange('pay_method_id')
    def onchange_method_id(self):
        if self.pay_method_id:
            if self.pay_method_id.name == 'PPD':
                forma_pago_row = self.env['res.forma.pago'].search([('name','=','99')], limit=1)
                if forma_pago_row:
                    self.pay_forma_id = forma_pago_row.id
                    self.ppd_method_payment = True
                else:
                    self.pay_forma_id = False
                    self.ppd_method_payment = False
            else:
                self.ppd_method_payment = False
        else:
            self.ppd_method_payment = False
        return {}

    def invoice_pdf_attach(self,invoice_id):
        # Se invoca el método get_pdf
        # self.env['account.invoice'].env['report'].get_pdf([invoice_id], 'exdoo_l10n_mx.invoice_pdf')
        return request.env.ref('exdoo_l10n_mx.custom_invoice_pdf').sudo().render_qweb_pdf([invoice_id])

class SignWarningeWizard(models.TransientModel):
    _name = 'sign.warning.wizard'

    _description = "Aviso de timbrado en fecha diferente"

    description = fields.Text('Descriptión', readonly=True, default="AVISO: La factura que quiere timbrar tiene fecha diferente al mes en curso. Esto se verá afectado fiscalmente. ¿Desea continuar?")
    wizard_sign_id = fields.Many2one('partner.invoice.wizard', 'Wizard')

    def action_continue(self):
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'partner.invoice.wizard',
            'res_id': self.wizard_sign_id.id,
            'target': 'new',
        }

