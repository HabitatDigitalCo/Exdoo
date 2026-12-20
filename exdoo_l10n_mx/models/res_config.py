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

import odoo
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'
    
    account_customer_bridge_advanced_id = fields.Many2one('account.account', string="Cuenta anticipo puente a Clientes", related='company_id.account_customer_bridge_advanced_id', readonly=False)
    print_narration = fields.Boolean(related='company_id.print_narration', readonly=False)
    print_line_notes = fields.Boolean(related='company_id.print_line_notes', readonly=False)
    promisory = fields.Boolean(u'Mostrar pagaré', help="""Utilice el editor para especificar el texto y formato a mostrar en el pagaré; puede utilizar los siguientes campos para mostrar información de la factura:

            - Escriba: [emisor] para mostrar el nombre de la empresa emisora.
            - Escriba: [receptor] para mostrar el nombre del cliente al cual le generó la factura.
            - Escriba: [factura] para mostrar el número de factura.
            - Escriba: [total] para mostrar el total del monto facturado.
            - Escriba: [vence] para mostrar la fecha en la que vence la factura.
            - Escriba: [fecha] para mostrar la fecha en que se generó la factura.
            - Escriba: [plazo] para mostrar el plazo de pago de la factura.

            No olvide utilizar los corchetes y el nombre correcto de los campos para vizualiar la información de manera correcta.
            """, related='company_id.promisory', readonly=False)
    promisory_text  = fields.Html(u'Pagaré', related='company_id.promisory_text', readonly=False)
    tax_invoice_advanced = fields.Boolean('Agregar impuestos a anticipos', help='Indica que se agregarán impuestos a anticipos', related='company_id.tax_invoice_advanced', readonly=False)
    tax_invoice_advanced_id = fields.Many2one('account.tax','Impuestos de anticipos', domain=[('type_tax_use','=','sale')],related='company_id.tax_invoice_advanced_id', readonly=False)
    show_date_due = fields.Boolean("Fecha de vencimiento en PDF", related='company_id.show_date_due', readonly=False)
    show_brand = fields.Boolean("Mostrar marca del producto en PDF", related='company_id.show_brand', readonly=False)
    demo = fields. Boolean('Timbrar en demo', related='company_id.demo', readonly=False)
    update_partner = fields.Boolean("Actualizar datos del cliente", help='Si está seleccionado y se cambian los parámetros en el asistente de facturación como método y forma de pago se actualizarán en el cliente.', related='company_id.update_partner', readonly=False)
    company_border_stimulus = fields.Boolean('Estimulo fronterizo', help="Indica que la empresa cumple con todos los requisitos del SAT para otorgar el 50% de descuento en IVA.", related='company_id.company_border_stimulus', readonly=False)
    sale_tax_border_stimulus = fields.Many2one('account.tax','Impuesto de venta', domain=[('type_tax_use','=','sale')], related='company_id.sale_tax_border_stimulus', readonly=False)
    purchase_tax_border_stimulus = fields.Many2one('account.tax','Impuesto de compra', domain=[('type_tax_use','=','purchase')], related='company_id.purchase_tax_border_stimulus', readonly=False)
    company_bank_text = fields.Text('Mostrar cuentas para depósito en el PDF', related='company_id.company_bank_text', readonly=False)
    time_zone = fields.Selection(string= u'Zona horaria', related='company_id.time_zone', readonly=False)
    email_date_due_csd = fields.Char('Correo para aviso de caducidad de Certificados', related='company_id.email_date_due_csd', readonly=False)
    sign_inv_out_time = fields.Boolean('Timbrado después de 72hrs', help="Indica que si ya pasaron 72 hrs y se intenta timbrar la factura la fecha de factura cambia para poder ser timbrada.", related='company_id.sign_inv_out_time', readonly=False)
    select_reg_fis = fields.Boolean('Usa diferentes regímenes fiscales', related='company_id.select_reg_fis', readonly=False)
    certificate_ids = fields.Many2many('res.company.facturae.certificate', 'company_id', 'Certificados',help='Certificados de sello digital para esta compañie',related='company_id.certificate_ids', readonly=False)
    add_discount_in_xml = fields.Boolean('Agregar descuentos en XML de facturas y notas de crédito', readonly=False, related='company_id.add_discount_in_xml')



