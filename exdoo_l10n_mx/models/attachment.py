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
from odoo.exceptions import UserError

class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def unlink(self):
        for atta in self:
            if atta.res_model == 'account.move':
                ext = atta.name.split('.')[-1].lower()
                if 'xml' == ext:
                    move_row = self.env[atta.res_model].browse(atta.res_id)
                    if move_row.sign and not self.env.context.get('cancel_total'):
                        raise UserError(_('Error !\n\n No puedes eliminar el archivo XML si la factura ya esta timbrada.'))
                    xml_attach = False
                    attach_rows = self.search([('res_model','=','account.move'),('res_id','=',atta.res_id),('id','!=',atta.id)])
                    if attach_rows:
                        for attach_row in attach_rows:
                            ext = atta.name.split('.')[-1].lower()
                            if 'xml' == ext:
                                xml_attach = True
                                break
                    if not xml_attach:
                        move_row.write({'xml_file_bool': xml_attach})
            elif atta.res_model == 'account.payment':
                ext = atta.name.split('.')[-1].lower()
                if 'xml' == ext:
                    paymnet_row = self.env[atta.res_model].browse(atta.res_id)
                    if paymnet_row.sign and not self.env.context.get('cancel_total'):
                        raise UserError(_('Error !\n\n No puedes eliminar el archivo XML si el pago ya esta timbrado.'))
        return super(IrAttachment, self).unlink()

    @api.model_create_multi
    def create(self, vals):
        for value in vals:
            if not value.get('type'):
                value.update({'type': 'binary'})
        attach_rows = super(IrAttachment, self).create(vals)
        for attach_row in attach_rows:
            if attach_row.res_model == 'account.move':
                xml_attach = False
                ext = attach_row.name.split('.')[-1].lower()
                if 'xml' == ext:
                    xml_attach = True
                    move_row = self.env[attach_row.res_model].browse(attach_row.res_id)
                    move_row.write({'xml_file_bool': xml_attach})
        return attach_rows