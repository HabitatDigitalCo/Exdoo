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
from odoo.fields import Domain

class ClaveProdUom(models.Model):
    _name='clave.prod.uom'

    _description = "Clave unidad de medida SAT"
    
    _rec_name='clave'

    @api.depends('clave', 'name')
    def _compute_display_name(self):
        for clave_uom_row in self:
            clave_uom_row.display_name = f"{clave_uom_row.clave}-{clave_uom_row.name}"
    
    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('clave', '=', name.split(' ')[0]), ('name', operator, name)]
        else:
            domain = ['|', ('clave', '=like', name.split(' ')[0] + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain
    
    clave = fields.Char('Clave', size=3, required=True)
    name = fields.Char('Nombre', size=128, required=True)
    simbol = fields.Char('Simbolo', size=32)
    description = fields.Text('Descripcion')
    date = fields.Date('Fecha inicio de vigencia')
    date_due = fields.Date('Fecha fin de vigencia')
    
    _unique_clave_uom_unique = models.Constraint(
        'UNIQUE (clave)',
        'La clave debe ser unica.',
    )
    
class ClaveProdServ(models.Model):
    _name='clave.prod.serv'

    _description = "Clave de producto SAT"
    
    @api.depends('name', 'description')
    def _compute_display_name(self):
        for clave_prod_row in self:
            clave_prod_row.display_name = f"{clave_prod_row.name}-{clave_prod_row.description}"
    
    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('description', '=', name), ('name', operator, name)]
        else:
            domain = ['|', ('description', '=ilike', name + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain
    
    name = fields.Char('Nombre', size=32, required=True)
    description = fields.Text('Descripcion')
    date = fields.Date('Fecha inicio de vigencia')
    border_stimulus = fields.Boolean('Estimulo Fronterizo', default=False)
    date_due = fields.Date('Fecha fin de vigencia')
    iva_tras = fields.Selection([
        ('si', 'Si'),
        ('no', 'No'),
        ('opcional', 'Opcional') ],
        'Incluir IVA trasladado',default='opcional')
    ieps_tras = fields.Selection([
        ('si', 'Si'),
        ('no', 'No'),
        ('opcional', 'Opcional') ],
        'Incluir IEPS trasladado',default='no')

    _unique_clave_serv_name_unique = models.Constraint(
        'UNIQUE (name)',
        'La clave debe ser unica.',
    )

    tax_transfers = fields.Boolean("Traslados de impuestos en una sola linea facturable") 
    
class ProductProduct(models.Model):
    _inherit = 'product.template'
    
    claveserv_id = fields.Many2one('clave.prod.serv','Clave de servicio SAT')
    
class UomUom(models.Model):
    _inherit = 'uom.uom'
    
    claveuni_id = fields.Many2one('clave.prod.uom','Clave de unidad SAT')
