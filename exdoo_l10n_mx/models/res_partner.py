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

from odoo import api, fields, models, tools, SUPERUSER_ID, _
from lxml import etree
from odoo.fields import Domain

class ResUsoCFDI(models.Model):
    _name='res.uso.cfdi'

    _description = "Uso de CFDI"
    
    @api.depends('name', 'description')
    def _compute_display_name(self):
        for uso_cfdi_row in self:
            uso_cfdi_row.display_name = f"{uso_cfdi_row.name}-{uso_cfdi_row.description}"

    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('description', '=', name.split(' ')[0]), ('name', operator, name)]
        else:
            domain = ['|', ('description', '=ilike', name.split(' ')[0] + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain
        
    name = fields.Char('Codigo', size=4, required=True)
    description = fields.Char('Descripcion', size=256)
    fisica = fields.Boolean('Fisica')
    moral = fields.Boolean('Moral')
    date = fields.Date('Fecha inicio de vigencia')
    date_due = fields.Date('Fecha fin de vigencia')
    reg_fiscal_ids = fields.Many2many('res.reg.fiscal',string='Régimen fiscal')
    
    _unique_uso_name_unique = models.Constraint(
        'UNIQUE (name)',
        'La clave debe ser unica.',
    )

    def action_read_cfdi(self):
        self.ensure_one()
        return {
            'name': self.display_name,
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'res.uso.cfdi',
            'res_id': self.id,
        }
        
    def auto_filler(self):
        for cfdi in self:
            if not cfdi.reg_fiscal_ids:
                all_reg_fis_ids = self.env['res.reg.fiscal'].search([('id','!=',0)])
                cfdi.reg_fiscal_ids = all_reg_fis_ids
    
class ResRegFiscal(models.Model):
    _name='res.reg.fiscal'

    _description = "Regimen fiscal"
    
    @api.depends('name', 'description')
    def _compute_display_name(self):
        for reg_fiscal_row in self:
            reg_fiscal_row.display_name = f"{reg_fiscal_row.name}-{reg_fiscal_row.description}"

    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('description', '=', name.split(' ')[0]), ('name', operator, name)]
        else:
            domain = ['|', ('description', '=ilike', name.split(' ')[0] + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain
    
    name = fields.Char('Codigo', size=3, required=True)
    description = fields.Char('Descripcion', size=256)
    fisica = fields.Boolean('Fisica')
    moral = fields.Boolean('Moral')
    date = fields.Date('Fecha inicio de vigencia')
    date_due = fields.Date('Fecha fin de vigencia')
    
    _unique_ref_fis_name_unique = models.Constraint(
        'UNIQUE (name)',
        'El código debe ser único.',
    )
    
class ResFormaPago(models.Model):
    _name='res.forma.pago'

    _description = "Forma de pago"
    
    @api.depends('name', 'description')
    def _compute_display_name(self):
        for forma_pago_row in self:
            forma_pago_row.display_name = f"{forma_pago_row.name}-{forma_pago_row.description}"
    
    name = fields.Char('Código', size=3, required=True)
    description = fields.Char('Descripción', size=256)
    bancarizado = fields.Boolean('Bancarizado')
    required_bank_account = fields.Boolean('Cuenta bancaria obligatoria')

    _unique_forma_pago_name_unique = models.Constraint(
        'UNIQUE (name)',
        'El código debe ser único.',
    )

    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('description', '=', name.split(' ')[0]), ('name', operator, name)]
        else:
            domain = ['|', ('description', '=ilike', name.split(' ')[0] + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain
    
class ResMetPago(models.Model):
    _name='res.met.pago'

    _description = "Método de pago"
    
    @api.depends('name', 'description')
    def _compute_display_name(self):
        for met_pago_row in self:
            met_pago_row.display_name = f"{met_pago_row.name}-{met_pago_row.description}"

    name = fields.Char('Codigo', size=3, required=True)
    description = fields.Char('Descripción', size=256)    
    
    _unique_met_pago_name_unique = models.Constraint(
        'UNIQUE (name)',
        'El código debe ser único.',
    )

    @api.model
    def _search_display_name(self, operator, value):
        name = value or ''
        if operator in ('=', '!='):
            domain = ['|', ('description', '=', name.split(' ')[0]), ('name', operator, name)]
        else:
            domain = ['|', ('description', '=ilike', name.split(' ')[0] + '%'), ('name', operator, name)]
        if operator in Domain.NEGATIVE_OPERATORS:
            domain = ['&', '!'] + domain[1:]
        return domain

class ZipCode(models.Model):
    _name='zip.code'

    _description = "Código postal"
    
    name = fields.Char('Código', size=5, required=True)
    border_stimulus = fields.Boolean('Estimulo fronterizo', default=False)

    _unique_zip_code_unique = models.Constraint(
        'UNIQUE (name)',
        'El código debe ser único.',
    )

class ResBank(models.Model):
    _inherit='res.bank'

    fax = fields.Char()

# class ResPartner(FormatAddress,models.Model):
class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _get_base_vat_split(self):
        res = {}
        for partner in self:
            if partner.vat:
                vat_country, vat_number = partner.vat[:2].upper(), partner.vat[2:].replace(' ', '')
                if vat_country == 'MX':
                    partner.vat_split = partner.vat and partner.vat[2:] or False
                else:
                    partner.vat_split = partner.vat or False
            else:
                partner.vat_split = ''
        return res

    l10n_mx_street3 =fields.Char('No. Exterior', size=128, help="No. Exterior")
    l10n_mx_street4 = fields.Char('No. Interior', size=128, help="No. Interior")
    l10n_mx_city2 = fields.Char('Localidad', size=128)
    vat_split = fields.Char(compute="_get_base_vat_split", size=64, string='VAT Split', store=False, help='Remove the prefix of the country of the VAT')
    reg_fis_id = fields.Many2one('res.reg.fiscal', 'Régimen fiscal SAT')
    uso_cfdi_id = fields.Many2one('res.uso.cfdi', 'Uso CFDI', domain="[('reg_fiscal_ids', 'in', reg_fis_id)]")
    forma_pago_id = fields.Many2one('res.forma.pago', 'Forma de pago')
    met_pago_id = fields.Many2one('res.met.pago', 'Método de pago')
    border_stimulus = fields.Boolean('Estimulo fronterizo', default=False)
    account_customer_advanced_id = fields.Many2one('account.account', string="Cuenta anticipo a Clientes", company_dependent=True, domain="[('account_type','in',('asset_receivable','income_other'))]")
    account_supplier_advanced_id = fields.Many2one('account.account', string="Cuenta anticipo a Proveedores", company_dependent=True, domain="[('account_type','in',('liability_payable','income_other'))]")

    @api.model
    def _address_fields(self):
        "Returns the list of the address fields that synchronizes \
        from the parent when the flag is set use_parent_address."
        res = super(ResPartner, self)._address_fields()
        res.extend(['l10n_mx_street3', 'l10n_mx_street4', 'l10n_mx_city2'])
        for name in self._fields:
            if name == 'city_id':
                res.extend(['l10n_mx_street3', 'l10n_mx_street4',
                            'l10n_mx_city2', 'city_id'])
        return res

    @api.model
    def _get_default_address_format(self):
        return "%(street)s\n%(street2)s\n%(l10n_mx_street3)s - %(l10n_mx_street4)s\n%(city)s %(state_code)s %(zip)s\n%(country_name)s"

    @api.model
    def _get_address_format(self):
        return self._get_default_address_format()

    def _display_address(self, without_company=False):
        address_format = self._get_address_format()
        args = {
            'state_code': self.state_id.code or '',
            'state_name': self.state_id.name or '',
            'country_code': self.country_id.code or '',
            'country_name': self._get_country_name(),
            'company_name': self.commercial_company_name or '',
            'l10n_mx_street3': self.l10n_mx_street3 or '',
            'l10n_mx_street4': self.l10n_mx_street4 or '',
        }
        for field in self._formatting_address_fields():
            args[field] = getattr(self, field) or ''
        if without_company:
            args['company_name'] = ''
        elif self.commercial_company_name:
            address_format = '%(company_name)s\n' + address_format
        return address_format % args

    @api.model
    def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
        if (not view_id) and (view_type == 'form') and self.env.context.get('force_email'):
            view_id = self.env.ref('base.view_partner_simple_form').id
        res = super(ResPartner, self).fields_view_get(view_id, view_type, toolbar=toolbar,submenu=submenu)
        if view_type == 'form':
            fields_get = self.fields_get(['l10n_mx_street3', 'l10n_mx_street4', 'l10n_mx_city2'])
            res['fields'].update(fields_get)
        return res

    @api.model
    def _commercial_fields(self):
        return super(ResPartner, self)._commercial_fields() + \
            ['reg_fis_id','uso_cfdi_id','forma_pago_id','met_pago_id']

