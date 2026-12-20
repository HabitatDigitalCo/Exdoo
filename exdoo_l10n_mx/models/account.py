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

class AccountJournal(models.Model):
    _inherit = 'account.journal'

    def _get_address_company(self):
        for journal_row in self:
            address_rows = self.env['res.partner']
            if journal_row.company2_id:
                address_rows |= journal_row.company2_id.partner_id
                res_ids = address_rows.search([('type', '=', 'invoice'),('parent_id','=',journal_row.company2_id.partner_id.id)])
                if res_ids:
                    address_rows |= res_ids
            journal_row.address_allow_invoice_company_ids = address_rows.ids
        return {}

    @api.onchange('company2_id')
    def onchange_company2_id(self):
        self._get_address_company()
        self.address_invoice_company_id = False
        return {}

    address_allow_invoice_company_ids = fields.Many2many('res.partner', string="Direcciones permitidas", compute="_get_address_company")
    address_invoice_company_id = fields.Many2one('res.partner','Dirección')
    company2_id = fields.Many2one("res.company", 'Emisor')
    type_acce = fields.Selection([('inv', 'Facturación'),('adv', 'Anticipo')],'Tipo',default='inv')
    forma_pago_id = fields.Many2one('res.forma.pago', 'Forma de pago')
    serie = fields.Char('Serie de Folios', size=12, required=False)
    sequence_adv_id = fields.Many2one('ir.sequence','Secuencia de anticipo',help="Se usa esta secuencia al confirmar anticipos de cliente.")

class AccountTax(models.Model):
    _inherit = 'account.tax'

    code_sat = fields.Selection([('001','ISR-001'), ('002','IVA-002'),('003','IEPS-003')], 'Codigo SAT')




