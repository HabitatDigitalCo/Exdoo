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

from openerp.osv import osv,fields
from openerp.tools.translate import _
from openerp.tools import DEFAULT_SERVER_DATE_FORMAT, DEFAULT_SERVER_DATETIME_FORMAT
import time

class account_change_currency(osv.osv_memory):
    _inherit = 'account.change.currency'
    
    def change_currency(self, cr, uid, ids, context=None):
        obj_inv = self.pool.get('account.invoice')
        obj_inv_line = self.pool.get('account.invoice.line')
        obj_currency = self.pool.get('res.currency')
        if context is None:
            context = {}
        data = self.browse(cr, uid, ids, context=context)[0]
        new_currency = data.currency_id.id

        invoice = obj_inv.browse(cr, uid, context['active_id'], context=context)
        if invoice.currency_id.id == new_currency:
            return {}
        rate = obj_currency.browse(cr, uid, new_currency, context=context).rate
        for line in invoice.invoice_line:
            new_price = 0
            if invoice.company_id.currency_id.id == invoice.currency_id.id:
                new_price = line.price_unit * rate
                #~ if new_price <= 0:
                    #~ raise osv.except_osv(_('Error!'), _('New currency is not configured properly.'))

            if invoice.company_id.currency_id.id != invoice.currency_id.id and invoice.company_id.currency_id.id == new_currency:
                old_rate = invoice.currency_id.rate
                if old_rate <= 0:
                    raise osv.except_osv(_('Error!'), _('Current currency is not configured properly.'))
                new_price = line.price_unit / old_rate

            if invoice.company_id.currency_id.id != invoice.currency_id.id and invoice.company_id.currency_id.id != new_currency:
                old_rate = invoice.currency_id.rate
                if old_rate <= 0:
                    raise osv.except_osv(_('Error!'), _('Current currency is not configured properly.'))
                new_price = (line.price_unit / old_rate ) * rate
            obj_inv_line.write(cr, uid, [line.id], {'price_unit': new_price})
        obj_inv.write(cr, uid, [invoice.id], {'currency_id': new_currency}, context=context)
        return {'type': 'ir.actions.act_window_close'}