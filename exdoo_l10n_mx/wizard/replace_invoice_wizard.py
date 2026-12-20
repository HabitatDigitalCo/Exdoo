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

from odoo import _, fields, models
from odoo.exceptions import UserError
class ReplaceInvoiceSatWizard(models.TransientModel):
    _name = 'replace.invoice.sat.wizard'

    _description = "Asistente de sustitución de factura"

    invoice_id = fields.Many2one('account.move', 'Factura', required=True, domain=[('move_type','=','out_invoice'),('sign','=',True),('state','=','posted')])
    text_info = fields.Text('Información')

    def action_replace_invoice(self):
        payments = self.env['account.payment']
        # Validamos si existen NC aplicadas a la factura
        payment_move_line_ids = self.invoice_id._get_payment_values()
        for move_line_row in payment_move_line_ids:
            if move_line_row.invoice_id:
                raise UserError(_('Error al sustituir!\nNo se puede sustituir la factura porque tienen NC aplicadas'))
        self.invoice_id.replace_inv = True
        
        if payment_move_line_ids:
            # Buscamos todos los pagos de al factura para cancelarlos y aplicarlos
            for move_line_row in payment_move_line_ids:
                if move_line_row.payment_id:
                    if move_line_row.payment_id.id not in payments.ids:
                        if len(move_line_row.payment_id.invoice_ids) > 1:
                            raise UserError(_('Error al sustituir!\nNo se puede sustituir la factura porque tienen un pago que afecta a otra factura Pago: %s'%(move_line_row.payment_id.name,)))
                        payments += move_line_row.payment_id
        if payments:
            payments.write({'inv_replace_id': self.invoice_id.id})
            payments.cancel()
        self.invoice_id.action_invoice_xml_cancel()
        if self.invoice_id.xml_status == 'pending_cancel_sign':
            self.write({'text_info': 'La factura esta en pediente de cancelacion SAT hasta que la factura sea cancelada se creara la factura sustituto.'})
            return {
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': 'replace.invoice.sat.wizard',
                'res_id': self.id,
                'target': 'new',
            }
        elif self.invoice_id.state == 'cancel':
            new_inv = self.env['account.move'].search([('replace_invoice_id','=', self.invoice_id.id)], limit=1)
            if new_inv:
                action = self.env.ref('account.action_invoice_tree1').read()[0]
                action['views'] = [(self.env.ref('account.invoice_form').id, 'form')]
                action['res_id'] = new_inv.id
                return action
        return True