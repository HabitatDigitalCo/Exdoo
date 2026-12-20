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

from odoo import api, fields, models, tools, _
from odoo.tools import float_is_zero, float_compare
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang, format_date, get_lang
from contextlib import ExitStack, contextmanager
import os
import tempfile
import time
from datetime import datetime, timedelta
import base64
import re
import json
from pytz import timezone
import pytz
import requests
import logging
from odoo.fields import Command
_logger = logging.getLogger(__name__)
import time
try:
    import unidecode
except ImportError:
    _logger.debug('No se puede importar la librería unidecode.')
try:
    import xmltodict
except ImportError:
    _logger.debug('No se puede importar la librería xmltodict.')

URL_service = "https://cfdi.exdoo.mx"
PORT = "443"

class InvoiceManualRel(models.Model):
    _name = 'invoice.manual.rel'
    _description = "Relacion anticipos manuales"

    invoice_id = fields.Many2one('account.move','Factura', copy=False, required=True)
    uuid = fields.Char('UUID', required=True)

    @api.model_create_multi
    def create(self, vals):
        for value in vals:
            if value.get('invoice_id'):
                inv_row = self.env['account.move'].browse(value.get('invoice_id'))
            uuid = value.get('uuid')
            value.update({'uuid':uuid.strip()})
        return super(InvoiceManualRel, self).create(vals)

    def write(self, vals):
        if vals.get('uuid'):
            uuid = vals.get('uuid')
            vals.update({'uuid':uuid.strip()})
        return super(InvoiceManualRel, self).write(vals)

class InvoiceCfdiRel(models.Model):
    _name = 'invoice.cfdi.rel'
    _description = "Relaciones factura CFDI"

    invoice_rel_id = fields.Many2one('account.move','Factura o NC', domain="[('sign','=',True),('state','=', 'posted')]", copy=False, required=True)
    uuid_rel_inv = fields.Char('UUID relacionado', related="invoice_rel_id.cfdi_folio_fiscal",help="Se ingresa el folio fiscal UUID de la factura a la que se quiere relacionar este comprobante. Esto sera usado mayormente con saldos iniciales o facturas manuales", copy=False)
    invoice_id = fields.Many2one('account.move','Factura', copy=False)

class AccountMove(models.Model):
    _inherit = "account.move"
    
    # Evita que se regrese a borrador una factura timbrada
    def button_draft(self):
        for invoice in self:
            if invoice.xml_status == 'signed':
                raise UserError(_('No puedes regresar esta factura a borrador porque ya ha sido timbrada.'))
        return super(AccountMove, self).button_draft()

    # NOTE: Este campo fue comentado para prevenir el error 'TypeError: (intermediate value) is not iterable',
    # aparentemente causado por el decorador.
    #@api.returns('self', lambda value: value.id)
    def copy(self, default=None):
        res = super(AccountMove,self).copy(default=default)
        res.xml_file_bool = False
        return res

    def _get_address_issued_invoice(self):
        # Se obtiene la direccion de facturacion del diario si la tiene configurada
        res = {}
        journal_obj = self.env['account.journal']
        for data in self:
            journal_id = data.journal_id.id
            address = data.journal_id.address_invoice_company_id and \
                data.journal_id.address_invoice_company_id.id or False
            address_invoice = address or False
            data.address_issued_id = address_invoice
        return res

    def _get_company_emitter_invoice(self):
        res = {}
        journal_obj = self.env['account.journal']
        for data in self:
            journal_id = data.journal_id
            company_invoice = data.journal_id.company2_id and \
                data.journal_id.company2_id.id or data.company_id and \
                data.company_id.id or False
            data.company_emitter_id = company_invoice
        return res

    address_issued_id = fields.Many2one('res.partner',string='Dirección', compute='_get_address_issued_invoice')
    company_emitter_id = fields.Many2one('res.company',string='Emisor', compute='_get_company_emitter_invoice', search=True)
    cfdi_partner_id = fields.Many2one('res.partner', 'Facturado a', readonly=True, copy=False)
    sign = fields.Boolean('Timbrada', copy=False, readonly=True)
    cancel_sign = fields.Boolean('Timbre cancelado', copy=False, readonly=True, default=False)
    demo = fields.Boolean('Timbrada en demo', copy=False, readonly=True)
    # type_acce = fields.Selection(related = 'journal_id.type_acce', string='CFDI', copy=False, store=True)
    cfdi_folio_fiscal = fields.Char('Folio fiscal (UUID)', size=256, help="Es el folio fiscal (UUID) que el SAT otorga al realizar el timbrado", copy=False)
    forma_pago_id = fields.Many2one('res.forma.pago', 'Forma de pago', copy=False)
    met_pago_id = fields.Many2one('res.met.pago', 'Método de pago', copy=False)
    cfdi_fecha_cancelacion = fields.Datetime('Fecha cancelación', copy=False)
    cfdi_cadena_original = fields.Text('Cadena original', copy=False)
    note_rel_id = fields.Many2one('account.move','Nota crédito aplicada a factura por anticipo', copy=False)
    partner_reg_fis_id = fields.Many2one('res.reg.fiscal','Régimen fiscal del cliente', related="partner_id.reg_fis_id", store=True)
    uso_cfdi_id = fields.Many2one('res.uso.cfdi', 'Uso CFDI', domain="[('id', 'in', allowed_uso_cfdi_ids)]")
    allowed_uso_cfdi_ids = fields.Many2many(
        comodel_name="res.uso.cfdi",
        compute="_compute_allowed_uso_cfdi_ids"
    )
    uuid_rel_inv = fields.Char('UUID relacionado', size=256, help="Se ingresa el folio fiscal UUID de la factura a la que se quiere relacionar este comprobante. Esto sera usado mayormente con saldos iniciales o facturas manuales", copy=False)
    cfdi_type_rel = fields.Selection([('01','01 - Nota de crédito de los documentos relacionados'),
                                    ('02', '02 - Nota de débito de los documentos relacionados'),
                                    ('03', '03 - Devolución de mercancía sobre facturas o traslados previos'),
                                    ('04', '04 - Sustitución de los CFDI previos'),
                                    ('05', '05 - Traslados de mercancías facturados previamente'),
                                    ('06', '06 - Factura generada por los traslados previos'),
                                    ('07', '07 - CFDI por aplicación de anticipo')], 'Tipo de Relacion', copy=False)
    cfdi_version = fields.Selection([('3.3', 'XML - 3.3'),('4.0','XML - 4.0')], 'Versión de factura', copy=False, default='4.0', required=True)
    cfdi_export = fields.Selection([('01','01-No aplica'),('02', '02-Definitiva'),('03','03-Temporal')], 'Exportación', required=True, copy=False, default='01')
    transfer_inv = fields.Boolean('Traslado', default=False, copy=True)
    xml_file_bool = fields.Boolean('XMLs', default=False)
    applied_amount_adv = fields.Float('Monto aplicado de anticipo', default = 0.0, copy=False)
    replace_inv = fields.Boolean('Factura a sustituir', default=False, copy=False)
    replace_invoice_id = fields.Many2one('account.move', 'Factura que remplaza', copy=False)
    status_cfdi = fields.Text('Estatus CFDI')
    payment_advance_id = fields.Many2one('account.payment', 'Pago de anticipo')
    invoice_datetime = fields.Datetime('Fecha y hora de factura', copy=False)
    date_invoice_tz = fields.Datetime(string='Fecha de factura TZ', copy=False)
    date_invoice_sign = fields.Datetime(string='Fecha de timbrado', copy=False)
    date_invoice_sign_tz = fields.Datetime(string='Fecha de timbrado TZ', copy=False)
    xml_status = fields.Selection(
        selection=[
            ('not_apply', 'No aplica'),
            ('not_sign', 'Sin timbrar'),
            ('to_sign', 'Para timbrar'),
            ('signed', 'Timbrada'),
            ('to_cancel', 'Para cancelar'),
            ('pending_cancel_sign', 'Pendiente de cancelación'),
            ('cancelled', 'Cancelado')
        ],
        string='Estado del timbre',
        help='Estado del timbre fiscal SAT.',
        readonly=True,
        default='not_apply',
        copy=False)
    factoring_id = fields.Many2one('res.partner', 'Factoraje', copy=False)
    adv_payment_id = fields.Many2one('account.payment', 'Anticipo')
    invoice_manual_rel_ids = fields.One2many('invoice.manual.rel', 'invoice_id' ,'Manual', copy=False)
    select_reg_fis = fields.Boolean('Permitir seleccionar régimen fiscal', related='company_emitter_id.select_reg_fis')
    reg_fis_id = fields.Many2one('res.reg.fiscal', 'Régimen Fiscal')
    inv_cfdi_global = fields.Boolean('Factura Global', default=False, copy=True)
    inv_global_year = fields.Char('Año', help="Año al que corresponde la información de la factura global.")
    inv_global_periodicity = fields.Selection([
        ('01', '01-Diario'),
        ('02','02-Semanal'),
        ('03','03-Quincenal'),
        ('04','04-Mensual'),
        ('05','05-Bimestral')],
         'Periodo', copy=True, default='04', help="Expresa el período al que corresponde la información de la factura global")
    inv_global_month= fields.Selection([
        ('01', '01-Enero'),
        ('02','02-Febrero'),
        ('03','03-Marzo'),
        ('04','04-Abril'),
        ('05','05-Mayo'),
        ('06','06-Junio'),
        ('07','07-Julio'),
        ('08','08-Agosto'),
        ('09','09-Septiembre'),
        ('10','10-Octubre'),
        ('11','11-Noviembre'),
        ('12','12-Diciembre'),
        ('13','13-Enero-Febrero'),
        ('14','14-Marzo-Abril'),
        ('15','15-Mayo-Junio'),
        ('16','16-Julio-Agosto'),
        ('17','17-Septiembre-Octubre'),
        ('18','18-Noviembre-Diciembre')],
         'Mes', copy=True, default='01', help="Mes o los meses al que corresponde la información de la factura global.")
    reason_cancel_uuid = fields.Selection([
        ('01', '01-Comprobante emitido con errores con relación'),
        ('02','02-Comprobante emitido con errores sin relación'),
        ('03','03-No se llevo acabo la operación'),
        ('04','04-Operacion nominativa relacionada en una factura global')],
         u'Motivo de cancelación', copy=True, help="Expresa el motivo por el cual se cancela el documento.")
    inv_cancel_rel_id = fields.Many2one('account.move', 'Factura que sustituye', domain="[('move_type', 'in', ('out_invoice','out_refund')),('state','=', 'posted'), ('sign','=', True)]")
    uuid_cancel_rel = fields.Char('Folio fiscal que sustituye al cancelado.')
    inv_cfdi_rel_ids = fields.One2many('invoice.cfdi.rel', 'invoice_id', 'Facturas relacionadas')
    auto_invoice_cfdi = fields.Boolean('Fatura creada por WEB', default=False)
    xml_type_doc = fields.Selection([
        ('I', 'I-Ingreso'),
        ('E','E-Egreso'),
        ('N','N-Nómina'),
        ('P','P-Pago'),
        ('T','T-Traslado')],
         u'Tipo de comprobante XML', copy=False, readonly=True)
    xml_SAT_certificate = fields.Char('Certificado SAT XML', readonly=True, copy=False)
    xml_company_certificate = fields.Char('Certificado emisor XML', readonly=True, copy=False)
    xml_digital_stamp_SAT = fields.Char('Sello digital SAT XML', readonly=True, copy=False)
    xml_digital_stamp = fields.Char('Sello digital XML', readonly=True, copy=False)
    xml_qr = fields.Char('XML QR', readonly=True, copy=False)
    exdoo_xml_attachment_id = fields.Many2one('ir.attachment', 'XML Timbrado', copy=False)

    def get_xml_sign_data(self):
        attach_obj = self.env['ir.attachment']
        attach_row = attach_obj.search([('res_id','=',self.id),('res_model','=','account.move')])
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext:
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {}))
                try:
                    if dict_data.get('@TipoDeComprobante') in ('I', 'E'):
                        break
                except:
                     dict_data = {}
        if dict_data:
            qr_code = self.create_qrcode_link()
            inv_vals = {
                'xml_type_doc': dict_data.get('@TipoDeComprobante',''),
                'xml_SAT_certificate': dict_data.get('cfdi:Complemento',{}).get('tfd:TimbreFiscalDigital',{}).get('@NoCertificadoSAT', ''),
                'xml_company_certificate': dict_data.get('@NoCertificado',''),
                'xml_digital_stamp_SAT': dict_data.get('cfdi:Complemento',{}).get('tfd:TimbreFiscalDigital',{}).get('@SelloSAT', ''),
                'xml_digital_stamp': dict_data.get('cfdi:Complemento',{}).get('tfd:TimbreFiscalDigital',{}).get('@SelloCFD', ''),
                'xml_qr': qr_code,
            }
            self.write(inv_vals)
        return True

    @api.depends('partner_reg_fis_id')
    def _compute_allowed_uso_cfdi_ids(self):
        for record in self:
            if record.partner_reg_fis_id:
                domain = [('reg_fiscal_ids', 'in', record.partner_reg_fis_id.ids)]
                record.allowed_uso_cfdi_ids = self.env['res.uso.cfdi'].search(domain)
            else:
                record.allowed_uso_cfdi_ids = self.env['res.uso.cfdi'].search([])
      
    def _get_l10n_mx_edi_signed_edi_document(self):
        self.ensure_one()
        attach_row = False
        attach_rows = self.env['ir.attachment'].search([('res_id','=',self.id),('res_model','=','account.move')])
        for attach in attach_rows:
            ext = attach.name.split('.')[-1].lower()
            if 'xml' == ext and not attach.name.count('Acuse_Cancelacion') and attach.name.count(self.name):
                attach_row = attach
                break
        return attach_row
        
    @api.onchange('inv_cfdi_global')
    def onchange_inv_cfdi_global(self):
        if self.inv_cfdi_global:
            uso_cfdi_row = self.env['res.uso.cfdi'].search([('name','=', 'S01')],limit=1)
            if uso_cfdi_row:
                self.uso_cfdi_id = uso_cfdi_row
        else:
            self.uso_cfdi_id = self.partner_id.uso_cfdi_id and self.partner_id.uso_cfdi_id.id or False
        return {}

    def get_invoice_global_period(self):
        period=""
        global_period = {
            '01': 'Diario',
            '02':'Semanal',
            '03':'Quincenal',
            '04':'Mensual',
            '05':'Bimestral'
        }
        global_month = {
            '01':'Enero',
            '02':'Febrero',
            '03':'Marzo',
            '04':'Abril',
            '05':'Mayo',
            '06':'Junio',
            '07':'Julio',
            '08':'Agosto',
            '09':'Septiembre',
            '10':'Octubre',
            '11':'Noviembre',
            '12':'Diciembre',
            '13':'Enero-Febrero',
            '14':'Marzo-Abril',
            '15':'Mayo-Junio',
            '16':'Julio-Agosto',
            '17':'Septiembre-Octubre',
            '18':'Noviembre-Diciembre'
        }
        if self.inv_cfdi_global:
            period = global_period.get(self.inv_global_periodicity) + '-' + global_month.get(self.inv_global_month) + '-' + str(self.inv_global_year)
        return period

    @api.onchange('inv_cancel_rel_id')
    def onchange_inv_cancel_rel_id(self):
        if self.inv_cancel_rel_id and self.inv_cancel_rel_id.cfdi_folio_fiscal:
            self.uuid_cancel_rel = self.inv_cancel_rel_id.cfdi_folio_fiscal
        else:
            self.uuid_cancel_rel = ""
        return {}
        
    def get_xml_sat(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Importar XML',
            'res_model': 'exdoo.read.xml.sat',
            'view_mode': 'form',
            'target': 'new',
            }

    def _compute_invoice_taxes_by_tax(self):
        ''' 
        Metodo para obtener monto de impuestos agrupados por impuesto
        '''
        move = self
        inv_rate = move.amount_total / abs(move.amount_total_signed)
        lang_env = move.with_context(lang=move.partner_id.lang).env
        tax_lines = move.line_ids.filtered(lambda line: line.tax_line_id)
        tax_balance_multiplicator = -1 if move.is_inbound(True) else 1
        res = {}
        # There are as many tax line as there are repartition lines
        done_taxes = set()
        for line in tax_lines:
            res.setdefault(line.tax_line_id, {'base': 0.0, 'amount': 0.0})
            res[line.tax_line_id]['amount'] += tax_balance_multiplicator * (line.amount_currency if line.currency_id else line.balance)
            tax_key_add_base = tuple([line.tax_line_id.id])
            if tax_key_add_base not in done_taxes:
                if line.currency_id and line.company_currency_id and line.currency_id != line.company_currency_id:
                    # Calculamos el monto con el tipo de cambio de la factura calcualdo no con el del sistema
                    amount = round(line.tax_base_amount*inv_rate,2)
                    # amount = line.company_currency_id._convert(line.tax_base_amount, line.currency_id, line.company_id, line.date or fields.Date.context_today(self))
                else:
                    amount = line.tax_base_amount
                res[line.tax_line_id]['base'] += amount
                # The base should be added ONCE
                done_taxes.add(tax_key_add_base)
        # At this point we only want to keep the taxes with a zero amount since they do not
        # generate a tax line.
        zero_taxes = set()
        for line in move.line_ids:
            for tax in line.tax_ids.flatten_taxes_hierarchy():
                if tax not in res or tax in zero_taxes:
                    res.setdefault(tax, {'base': 0.0, 'amount': 0.0})
                    res[tax]['base'] += tax_balance_multiplicator * (line.amount_currency if line.currency_id else line.balance)
                    zero_taxes.add(tax)

        res = sorted(res.items(), key=lambda l: l[0].sequence)
        tax_group =  [(
            group.name, amounts['amount'],
            amounts['base'],
            formatLang(lang_env, amounts['amount'], currency_obj=move.currency_id),
            formatLang(lang_env, amounts['base'], currency_obj=move.currency_id),
            len(res),
            group.id
        ) for group, amounts in res]
        return tax_group

    @api.onchange('journal_id')
    def onchange_journal_id_reg_fis(self):
        if self.journal_id:
            company_invoice = self.journal_id.company2_id or self.company_id
            if company_invoice:
                self.reg_fis_id = company_invoice.partner_id.reg_fis_id.id
        return {}

    def conv_ascii(self, text):
        # Sustituye los caracteres no-ascii por su equivalente ascii
        formated_text = ''
        for character in text:
            unicharacter = unidecode.unidecode(character)
            if unicharacter.isalpha() or unicharacter.isnumeric() or unicharacter.isspace():
                formated_text += unicharacter
            elif character.isascii():
                formated_text += ''
        return formated_text

    def _get_datetime_with_user_tz(self, datetime_invoice=False):
        datetime_inv_tz = False
        if datetime_invoice:
            # Se obtiene la fecha con la zona horaria de la compañia
            hours_tz = int(self.company_id.time_zone)
            datetime_inv_tz = (datetime_invoice - timedelta(hours=hours_tz)).strftime('%Y-%m-%d %H:%M:%S')
        return datetime_inv_tz

    def _get_time_zone(self):
        res_users_obj = self.env['res.users']
        userstz = res_users_obj.browse(self.env.uid).partner_id.tz
        result = 0
        if userstz:
            hours = timezone(userstz)
            fmt = '%Y-%m-%d %H:%M:%S %Z%z'
            now = datetime.now()
            loc_dt = hours.localize(datetime(now.year, now.month, now.day, now.hour, now.minute, now.second))
            timezone_loc = (loc_dt.strftime(fmt))
            diff_timezone_original = timezone_loc[-5:-2]
            timezone_original = int(diff_timezone_original)
            str_datetime = str(datetime.now(pytz.timezone(userstz)))
            str_datetime = str_datetime[-6:-3]
            timezone_present = int(str_datetime) * -1
            result = timezone_original + ((timezone_present + timezone_original) * -1)
        return result

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if self.env.context.get('date_invoice_replace'):
                vals.update({'date':  self.env.context.get('date_invoice_replace')})
            if 'invoice_datetime' in vals.keys() and 'date_invoice_tz' not in vals.keys():
                try:
                    datetime_inv = vals.get("invoice_datetime") and \
                        datetime.strptime(
                            vals.get("invoice_datetime"), "%Y-%m-%d %H:%M:%S") or False
                except:
                    datetime_inv = vals.get("invoice_datetime")
                if datetime_inv:
                    vals.update({'date_invoice_tz': self._get_datetime_with_user_tz(datetime_inv)})
        return super(AccountMove, self).create(vals_list)

    def write(self, vals):
        for invoice in self:
            if invoice.invoice_datetime and not invoice.date_invoice_tz:
                vals.update({'date_invoice_tz': self._get_datetime_with_user_tz(invoice.invoice_datetime)})
        return super(AccountMove, self).write(vals)

    @api.onchange('partner_id', 'company_id')
    def _onchange_partner_id(self):
        """ Al cambiar el cliente se obtienen Foram de pago, Metodo de pago y uso de CFDI establesitos en el cliente """
        res = super(AccountMove, self)._onchange_partner_id()
        self.forma_pago_id = self.partner_id.forma_pago_id
        self.met_pago_id = self.partner_id.met_pago_id
        self.uso_cfdi_id = self.partner_id.uso_cfdi_id
        return res

    @api.onchange('invoice_datetime')
    def _onchange_invoice_datetime(self):
        """ Al cambiar la fecha de facura se cambia la fecha de la poliza """
        user_hour = self._get_time_zone()
        if not self.invoice_datetime:
            self.invoice_date = False
            return {}
        date_inv = self.invoice_datetime + timedelta(hours=user_hour)
        self.invoice_date = date_inv.date()
        self.date = date_inv.date()
        return {}

    def assigned_datetime_33(self, values):
        res = {}
        if values.get('invoice_date', False) and not values.get('invoice_datetime', False):
            time_invoice = datetime.utcnow().time()

            try:
                date_invoice = datetime.strptime(values['invoice_date'], '%Y-%m-%d').date()
            except:
                date_invoice = values['invoice_date']

            dt_invoice = datetime.combine(date_invoice, time_invoice).strftime('%Y-%m-%d %H:%M:%S')

            # res['invoice_datetime'] = dt_invoice
            res['invoice_datetime'] = datetime.strptime(dt_invoice, '%Y-%m-%d %H:%M:%S')
            res['invoice_date'] = values['invoice_date']
            res['date'] = values['invoice_date']

        if values.get('invoice_datetime', False) and not values.get('invoice_date', False):
            date_invoice = values['invoice_datetime'].strftime(tools.DEFAULT_SERVER_DATETIME_FORMAT)
            res['invoice_date'] = date_invoice
            res['date'] = date_invoice
            res['invoice_datetime'] = values['invoice_datetime']

        if 'invoice_datetime' in values and 'invoice_date' in values:
            if values['invoice_datetime'] and values['invoice_date']:
                date_invoice = values['invoice_datetime'].date().strftime('%Y-%m-%d')
                if date_invoice != values['invoice_date']:
                    date_invoice = values['invoice_datetime'].strftime(tools.DEFAULT_SERVER_DATETIME_FORMAT)
                    res['invoice_date'] = date_invoice
                    res['date'] = date_invoice
                    res['invoice_datetime'] = values['invoice_datetime']
                else:
                    raise UserError(_('Warning! Invoice dates should be equal'))

        if not values.get('invoice_datetime', False) and not values.get('invoice_date', False):
            res['invoice_date'] = fields.Date.context_today(self)
            res['date'] = fields.Date.context_today(self)
            res['invoice_datetime'] = datetime.now()
        if res.get('invoice_datetime'):
            # Se obtiene la fecha con la zona horaria de la compañia
            hours_tz = int(self.company_id.time_zone)
            datetime_inv_tz = res['invoice_datetime'] - timedelta(hours=hours_tz)
            datetime_inv_tz_str = datetime_inv_tz.strftime('%Y-%m-%d %H:%M:%S')
            res['date_invoice_tz'] = datetime_inv_tz
            res['date'] = datetime_inv_tz.date()
            res['invoice_date'] = datetime_inv_tz.date()
        return res

    def _post(self, soft=True):
        for inv in self:
            if inv.move_type in ('out_invoice', 'out_refund'):
                for line_row in inv.invoice_line_ids.filtered(lambda l: l.display_type not in ('line_section','line_note')):
                    if not line_row.quantity:
                        raise UserError (_('Error!\n\nLas líneas de la factura no puenden tener cantidad 0. Línea: %s'%(line_row.name,)))

                vals_date = self.assigned_datetime_33(
                    values={'invoice_datetime': inv.invoice_datetime,
                            'invoice_date': inv.invoice_date},
                    )
                if inv.journal_id.type_acce == 'inv':
                    vals_date.update({'xml_status': 'not_sign'})
                # Se actualiza la fecha de la factura con TZ
                inv.write(vals_date)
                # Se actualixa precios descuentos eh impuestos cuado la factura es de traslado
                if inv.transfer_inv:
                    if inv._fields.get('waybill_inv',False):
                        if inv.waybill_inv:
                            pass
                        else:
                            line_rows = inv.invoice_line_ids
                            line_partner = inv.line_ids.filtered(lambda l: l.account_id in (inv.partner_id.property_account_receivable_id,inv.partner_id.property_account_payable_id))
                            line_rows |= line_partner
                            line_unlink = inv.line_ids.filtered(lambda l: l.id not in  line_rows.ids)
                            line_rows.with_context(update_inv_lines_exp=True).write({'price_unit':0.0,'discount': 0.0,'tax_ids': [(6,0,[])],'debit':0.0,'credit':0.0})
                            inv.with_context(update_inv_lines_exp=True)._recompute_tax_lines()
                            inv._recompute_dynamic_lines(True, True)
                    else:
                        # inv.line_ids.unlink()
                        line_rows = inv.invoice_line_ids
                        line_partner = inv.line_ids.filtered(lambda l: l.account_id in (inv.partner_id.property_account_receivable_id,inv.partner_id.property_account_payable_id))
                        line_rows |= line_partner
                        line_unlink = inv.line_ids.filtered(lambda l: l.id not in  line_rows.ids)
                        line_rows.with_context(update_inv_lines_exp=True).write({'price_unit':0.0,'discount': 0.0,'tax_ids': [(6,0,[])],'debit':0.0,'credit':0.0})
                        inv.with_context(update_inv_lines_exp=True)._recompute_tax_lines()
                        inv._recompute_dynamic_lines(True, True)
        return super(AccountMove,self)._post(soft)

    def _check_balanced(self, container):
        if self.env.context.get('update_inv_lines_exp'):
            return True
        else:
            return super(AccountMove, self)._check_balanced(container)

    @api.onchange('partner_id', 'company_id')
    def _onchange_partner_id(self):
        """ Al cambiar el cliente se obtienen Foram de pago, Metodo de pago y uso de CFDI establecidos en el cliente """
        res = super(AccountMove, self)._onchange_partner_id()
        self.forma_pago_id = self.partner_id.forma_pago_id
        self.met_pago_id = self.partner_id.met_pago_id
        self.uso_cfdi_id = self.partner_id.uso_cfdi_id
        return res

    #validaciones para que en las facturas globales no se puedan seleccionar meses del 1 al 12 y solo lo pueda usar la empresa con regimen 621    
    @api.onchange('inv_global_periodicity')
    def _onchange_inv_global_periodicity(self):
        if self.inv_global_periodicity == '05':
            self.inv_global_month = '13'
            company_id = self.env.company.partner_id
            if company_id.reg_fis_id.name != "621":
                raise UserError (_('La empresa emisora no tiene régimen fiscal correcto.\n\nPor disposición fiscal, la empresa emisora debe tener el régimen fiscal 621 - Incorporación Fiscal para poder hacer una factura global en período bimestral. Para configurarlo edite el contacto de la compañía, podrá seleccionar este valor en un campo llamado "Regimen fiscal SAT".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        else:
            self.inv_global_month = datetime.now().strftime('%m')
    @api.onchange('inv_global_month')
    def _onchange_inv_global_month(self):
        if self.inv_global_periodicity != '05':
            if self.inv_global_month in ['13','14','15','16','17','18']:
                raise UserError (_('Solo puede seleccionar los meses “01”, “02”, “03”, “04”, “05”, “06”, “07”, “08”, “09”, “10”, “11” o “12”, al menos que el período sea bimestral.'))
        else:
            if self.inv_global_month in ['01','02','03','04','05','06','07','08','09','10','11','12']:
                raise UserError (_('Si el período es bimestral, solo puede seleccionar los meses “13”, “14”, “15”, “16”, “17” o “18”.'))



    def create_cfdi_quick(self):
        self.ensure_one()
        # Verifica que si esta en estado borrador la factura no se puede timbrar
        if self.state == 'draft':
            raise UserError(_('No puedes timbrar una factura en estado borrador. Tiene que confirmar la factura antes de timbrarla.'))
        date_now = datetime.now()
        date_sign = self._get_datetime_with_user_tz(date_now)
        if self.date_invoice_tz:
            datetime_inv_tz = self.date_invoice_tz
        else:
            datetime_inv_tz = self._get_datetime_with_user_tz(self.invoice_datetime)
            self.date_invoice_tz = datetime_inv_tz
        date_sign = datetime.strptime( date_sign, '%Y-%m-%d %H:%M:%S')
        if self.forma_pago_id:
            forma_pago_id = self.forma_pago_id.id
        elif self.partner_id.forma_pago_id:
            forma_pago_id = self.partner_id.forma_pago_id.id
        else:
            forma_pago_id = False
        if self.met_pago_id:
            met_pago_id = self.met_pago_id.id
        elif self.partner_id.met_pago_id:
            met_pago_id = self.partner_id.met_pago_id.id
        else:
            met_pago_id = False
        met_pago_ppd = self.env['res.met.pago'].search([('name','=','PPD')],limit=1)
        if met_pago_ppd and self.cfdi_type_rel == '07':
            met_pago_id = met_pago_ppd.id
        if self.inv_cfdi_global:
            uso_cfdi_row = self.env['res.uso.cfdi'].search([('name','=', 'S01')],limit=1)
            if uso_cfdi_row:
                uso_cfdi_id = uso_cfdi_row.id
            else:
                uso_cfdi_id = False
        else:
            if self.uso_cfdi_id:
                uso_cfdi_id = self.uso_cfdi_id.id
            elif self.partner_id.uso_cfdi_id:
                uso_cfdi_id = self.partner_id.uso_cfdi_id.id
            else:
                uso_cfdi_id = False
        if self.reg_fis_id:
            reg_fis_id = self.reg_fis_id.id
        else:
            reg_fis_id = self.company_emitter_id.partner_id.reg_fis_id.id
        if not reg_fis_id:
            raise UserError (_('La Compañia no tiene definido el régimen fiscal!\n\nEl régimen fiscal en la compañia es obligatorio en la nueva disposición del SAT, para configurarlo edite el contacto de la compañia, podrá seleccionar este valor en un campo llamado "Regimen fiscal SAT".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        vals = {
            'invoice_id':self.id,
            'partner_id':self.partner_id.id,
            'vat':self.partner_id.vat or '',
            'zip':self.partner_id.zip,
            'street2': self.partner_id.street2 or '',
            'street': self.partner_id.street or '',
            'l10n_mx_street3': self.partner_id.l10n_mx_street3,
            'l10n_mx_street4': self.partner_id.l10n_mx_street4,
            'l10n_mx_city2': self.partner_id.l10n_mx_city2,
            'city': self.partner_id.city,
            'state_id': self.partner_id.state_id.id,
            'country_id': self.partner_id.country_id.id,
            'email': self.partner_id.email,
            'pay_forma_id': forma_pago_id,
            'pay_method_id': met_pago_id,
            'uso_cfdi_id': uso_cfdi_id,
            'show_reg_fis': self.select_reg_fis,
            'reg_fis_id': reg_fis_id,
        }
        wizard_id = self.env['partner.invoice.wizard'].create(vals)
        if date_sign.month != datetime_inv_tz.month:
            wizard_warning_id = self.env['sign.warning.wizard'].create({'wizard_sign_id': wizard_id.id})
            return {
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': 'sign.warning.wizard',
                'res_id': wizard_warning_id.id,
                'target': 'new',
            }
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'partner.invoice.wizard',
            'res_id': wizard_id.id,
            'target': 'new',
            }

    def validate_date(self):
        if self.company_emitter_id.sign_inv_out_time:
            date_now = datetime.now()
            date_diff = date_now - self.invoice_datetime
            if date_diff.days >= 3:
                date_invoice_tz = self._get_datetime_with_user_tz(date_now)
                self.invoice_datetime = date_now
                self.invoice_date = date_now.strftime('%Y-%m-%d')
                # Se obtiene la fecha con la zona horaria de la compañia
                hours = int(self.company_id.time_zone)
                date_tz =  self.invoice_datetime - timedelta(hours=hours)
                # Actualizamos la fecha de la factura
                self.date_invoice_tz = date_tz
                self.date = date_now.strftime('%Y-%m-%d')
        return True

    def get_name_partner_upper(self, name):
        name = name.replace('á', 'a')
        name = name.replace('é', 'e')
        name = name.replace('í', 'i')
        name = name.replace('ó', 'o')
        name = name.replace('ú', 'u')
        name = name.replace('Á', 'A')
        name = name.replace('É', 'E')
        name = name.replace('Í', 'I')
        name = name.replace('Ó', 'o')
        name = name.replace('Ú', 'U')
        name = name.replace('*', '')
        name = name.upper()
        name = name.replace('"', '&quot;')
        # name = name.replace('&', '&amp;')
        return name

    def get_partner_inv_data(self):
        self.ensure_one()
        if self.cfdi_partner_id:
            partner_inv_row = self.cfdi_partner_id
        else:
            partner_inv_row = self.partner_id
            self.cfdi_partner_id = self.partner_id
        partner_zip = partner_inv_row.zip or False
        if partner_inv_row.type == 'invoice':
            if partner_inv_row.parent_id:
                partner_name = partner_inv_row.parent_id.name
                partner_vat = partner_inv_row.parent_id.vat
                partner_reg_fis = partner_inv_row.parent_id.reg_fis_id.name or ''
            else:
                partner_name = partner_inv_row.name
                partner_vat = partner_inv_row.vat
                partner_reg_fis = partner_inv_row.reg_fis_id.name or ''
        else:
            partner_name = partner_inv_row.name
            partner_vat = partner_inv_row.vat
            partner_reg_fis = partner_inv_row.reg_fis_id.name or ''
        if partner_vat in ('XEXX010101000', 'XAXX010101000'):
            partner_zip = self.address_issued_id.zip and self.address_issued_id.zip or ''
        return {'partner_name': partner_name,'partner_vat': partner_vat,'partner_zip': partner_zip,'partner_reg_fis': partner_reg_fis}


    def get_sat_general_invoice_data(self, data = {}):
        invoice = self
        forma_pago = False
        met_pago = False
        type_invoice='I'
        if 'Atributos' in data:
            data_atrubutes = data.get('Atributos', {})
        else:
            data['Atributos'] = {}
            data_atrubutes = data.get('Atributos', {})
        # Siempre que el metodo de pago ea PPD la forma de pago debe ser 99
        # Si es diferente buscamos la forma de pago 99 y e la asignamos a la factura
        if invoice.met_pago_id.name == 'PPD' and invoice.forma_pago_id.name != '99':
            forma_pago_row = self.env['res.forma.pago'].search([('name','=','99')], limit=1)
            if forma_pago_row:
                invoice.write({'forma_pago_id': forma_pago_row.id})
                forma_pago = forma_pago_row.name
        else:
            forma_pago = invoice.forma_pago_id and invoice.forma_pago_id.name or False
        met_pago = invoice.met_pago_id and invoice.met_pago_id.name or False
        # if not invoice.partner_id.reg_fis_id:
        #     raise UserError (_('El cliente no tiene definido el régimen fiscal!\n\nEl régimen fiscal en el cliente es obligatorio en la nueva disposición del SAT, para configurarlo edite el cliente y en la pestaña contabilidad podrá seleccionar este valor en un campo llamado "Regimen fiscal SAT".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        if not invoice.journal_id.company2_id:
            raise UserError (_('El diario de facturación no tiene seleccionada la compañía emisora!\n\nLos diarios de facturación deben tener definida la compañia emisora que es de donde se toman los datos fiscales para timbrar la factura, para configurarlo vaya a Contabilidad -> Configuración -> Diarios -> Diarios y edite el diario de facturación de esta factura en la pestaña "ajustes avanzados", allí encontrará el campo "Compañía Emisora" donde podrá elegir la compañia con la cual quiere timbrar la factura.\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        if not invoice.journal_id.address_invoice_company_id:
            raise UserError (_('El diario de facturación no tiene seleccionada la dirección de facturación!\n\nLos diarios de facturación deben tener definida la dirección de emisión que es de donde se toma la dirección de datos fiscales para timbrar la factura, para configurarlo vaya a Contabilidad -> Configuración -> Diarios -> Diarios y edite el diario de facturación de esta factura en la pestaña "ajustes avanzados", allí encontrará el campo "Dirección de factura" donde podrá elegir la dirección con la cual quiere timbrar la factura.\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        if not met_pago:
            raise UserError (_('No ha seleccionado ningún forma de pago!\n\nLa forma de pago es obligatoria para el timbrado, puede eligirlo en la factura, en este asistente o predefinirlo en el cliente para que se ahorre capturas posteriores como esta.\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        if not forma_pago:
            raise UserError (_('No ha seleccionado ninguna método de pago!\n\nel método de pago es obligatorio para el timbrado, puede eligirla en la factura, en este asistente o predefinirla en el cliente para que se ahorre capturas posteriores como esta.\n\nSi tiene dudas contáctenos a info@exdoo.mx'))

        # Obtenemos el formato crrecto de la fecha de factura
        invoice_datetime_inv=invoice.date_invoice_tz and invoice.date_invoice_tz.strftime('%Y-%m-%d %H:%M:%S')
        invoice_datetime=invoice.date_invoice_tz and invoice.date_invoice_tz.strftime('%Y-%m-%dT%H:%M:%S')
        # Obtenemo la moneda y si la moneda es diferente de MXN obtenemos el tipo de cambio de la factura
        rate='1'
        currency_name= invoice.currency_id and invoice.currency_id.name or False
        if str(currency_name) != 'MXN':
            if invoice.company_id.currency_id.name == 'MXN':
                rate=str("%.4f"%(1 / invoice.currency_id.rate))
            else:
                currency_mxn_row = self.env['res.currency'].search([('name','=','MXN')],limit=1)
                if currency_mxn_row:
                    rate=str("%.4f"%(currency_mxn_row.with_context(date=invoice.invoice_date).rate))
        # invoice_datetime = time.strftime('%Y-%m-%dT%H:%M:%S',time.strptime( invoice_datetime, '%Y-%m-%d %H:%M:%S'))
        # Obtenemos el tipo de comprobante
        if invoice.move_type=='out_invoice':
            if invoice.transfer_inv:
                if invoice._fields.get('waybill_inv_incoming',False):
                    if not invoice.waybill_inv_incoming:
                        type_invoice = 'T'
                        currency_name = "XXX"
                    else:
                        type_invoice = 'I'
                else:
                    type_invoice = 'T'
            else:
                type_invoice='I'
        if invoice.move_type=='out_refund':
            type_invoice='E'
        data_atrubutes.update({
            'serie': invoice.journal_id.serie and invoice.journal_id.serie or False,
            'folio': invoice.name,
            'fecha': invoice_datetime,
            'sello': '',
            'formaDePago': forma_pago,
            'noCertificado': '',
            'certificado': '',
            'condicionesDePago': '',
            'motivoDescuento': '',
            'TipoCambio': rate,
            'Moneda': currency_name,
            'tipoDeComprobante': type_invoice,
            'Exportacion': invoice.cfdi_export,
            'metodoDePago': met_pago,
            'LugarExpedicion': invoice.address_issued_id.zip and invoice.address_issued_id.zip or '',
            'Version': invoice.cfdi_version,
        })
        if type_invoice == 'T':
            data['Atributos'].pop('metodoDePago')
            data['Atributos'].pop('formaDePago')
            data['Atributos'].pop('motivoDescuento')
            data['Atributos'].pop('TipoCambio')
        return data

    def get_sat_issuer_data(self, data):
        rfc_emisor = ''
        regimen_fiscal_emisor = ''
        if 'Emisor' in data:
            data_atrubutes = data.get('Emisor', {})
        else:
            data['Emisor'] = {}
            data_atrubutes = data.get('Emisor', {})
        if self.company_emitter_id._fields.get('fiscal_name',False):
            if self.company_emitter_id.fiscal_name:
                name_company= self.company_emitter_id.fiscal_name
            else:
                name_company=self.company_emitter_id.partner_id.name
        else:
            name_company=self.company_emitter_id.partner_id.name
        if self.company_emitter_id.demo:
            rfc_emisor = 'IIA040805DZ4'
            regimen_fiscal_emisor = '601'
            nombre_emisor = "INDISTRIA ILUMINADORA DE ALMACENES"
        else:
            nombre_emisor = name_company
            rfc_emisor = self.company_emitter_id.partner_id.vat
            if self.reg_fis_id:
                regimen_fiscal_emisor = self.reg_fis_id.name
            else:
                regimen_fiscal_emisor = self.company_emitter_id.partner_id.reg_fis_id.name
        if not rfc_emisor:
            raise UserError (_('El emisor no tiene definido RFC!\n\nDebe configurar el RFC en la compañia emisora, para hacerlo diríjase a Ventas -> Clientes y quite el filtro [Clientes], allí encuentre el nombre de su empresa, dentro de esta dé clic en la pestaña de contabilidad y edite el campo "RFC" o "NIF".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        if not regimen_fiscal_emisor:
            raise UserError (_('El emisor no tiene definido el régimen fiscal!\n\nDebe configurar el régimen fiscal en la compañia emisora, para hacerlo diríjase a Ventas -> Clientes y quite el filtro [Clientes], allí encuentre el nombre de su empresa, dentro de esta dé clic en la pestaña de contabilidad y edite el campo "régimen fiscal".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        data_atrubutes.update({
            'rfc': rfc_emisor,
            'nombre': self.get_name_partner_upper(nombre_emisor),
            'regimenFiscal': regimen_fiscal_emisor,
        })
        return data

    def get_sat_receiver_data(self, data):
        invoice = self
        uso_cfdi =False
        ctx = self.env.context.copy()
        if 'Receptor' in data:
            data_atrubutes = data.get('Receptor', {})
        else:
            data['Receptor'] = {}
            data_atrubutes = data.get('Receptor', {})
        # Uso de CFDI, si no tiene tomamos el del cliente
        uso_cfdi = invoice and invoice.uso_cfdi_id.name or False
        if not uso_cfdi:
            # Si es una factura global el uso de CFDO debe ser S01
            if invoice.inv_cfdi_global:
                uso_cfdi_row = self.env['res.uso.cfdi'].search([('name','=', 'S01')],limit=1)
                if uso_cfdi_row:
                    uso_cfdi = uso_cfdi_row.name
                else:
                    uso_cfdi = invoice.partner_id.uso_cfdi_id.name
            else:
                uso_cfdi = invoice.partner_id.uso_cfdi_id.name
        if not uso_cfdi:
            raise UserError (_('El cliente no tiene definido el uso de CFDI\n\nPor disposición fiscal se debe agregar un nuevo dato en el cliente y consiste en indicar el uso que el receptor de la factura dará al comprobante, es decir, el contribuyente emisor del CFDI deberá indicar cuál es el uso que el receptor del comprobante dará al mismo, para configurarlo edite el cliente y en la pestaña contabilidad podrá seleccionar este valor en un campo llamado "Uso de CFDI".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        # Obtenemos los datos de facturacion del Cliente
        partner_inv_vals = self.get_partner_inv_data()
        partner_name = partner_inv_vals.get('partner_name', '')
        partner_vat = partner_inv_vals.get('partner_vat', '')
        partner_zip = partner_inv_vals.get('partner_zip', '')
        partner_reg_fis = partner_inv_vals.get('partner_reg_fis', '')
        partner_data_inv_auto = ctx.get('partner_data_inv_auto', False)

        if not partner_data_inv_auto:
            if not partner_vat:
                raise UserError (_('El receptor no tiene establecido RFC!\n\nDebe asignarle RFC al cliente seleccionado en la factura para poder generar un XML.'))
            if partner_vat in ('XEXX010101000', 'XAXX010101000'):
                partner_zip = self.address_issued_id.zip and self.address_issued_id.zip or ''
            if self.cfdi_partner_id.type == 'invoice':
                partner_name = self.cfdi_partner_id.parent_id.name
            else:
                partner_name = self.cfdi_partner_id.name
            if not partner_name:
                partner_name = self.partner_id.name
            if not self.cfdi_partner_id.reg_fis_id and self.cfdi_version == '4.0' and not partner_data_inv_auto:
                raise UserError (_('El receptor no tiene definido el régimen fiscal!\n\nDebe configurar el régimen fiscal al cliente que se le factura, para hacerlo diríjase a Ventas -> Clientes, allí encuentre el nombre de su cliente, dentro de esta dé clic en la pestaña de contabilidad y edite el campo "régimen fiscal".\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
            if not self.cfdi_partner_id.zip and self.cfdi_version == '4.0' and not partner_data_inv_auto:
                raise UserError (_('El receptor no tiene definido Codigo postal!\n\nDebe agregar el codigo postal al cliente que se le factura, para hacerlo diríjase a Ventas -> Clientes, allí encuentre el nombre de su cliente, dentro de esta la dirección del cliente y edite el campo .\n\nSi tiene dudas contáctenos a info@exdoo.mx'))
        # Actualizamos los datos de facturacion es de la facturación automatica
        elif partner_data_inv_auto:
            partner_name = ctx.get('partner_name')
            partner_vat = ctx.get('partner_vat')
            partner_zip = ctx.get('partner_zip')
            partner_reg_fis = ctx.get('partner_reg_fis')

        data_atrubutes.update({
            'rfc': partner_vat,
            'nombre': self.get_name_partner_upper(partner_name),  # Optional
            'UsoCFDI': uso_cfdi,
            'DomicilioFiscalReceptor': partner_zip,
            'RegimenFiscalReceptor': partner_reg_fis,
        })
        return data

    def get_sat_invoice_line(self, data):
        if 'Atributos' in data:
            data_atrubutes_attr = data.get('Atributos', {})
        else:
            data['Atributos'] = {}
            data_atrubutes_attr = data.get('Atributos', {})
        if 'Impuestos' in data:
            data_atrubutes_tax = data.get('Impuestos', {})
        else:
            data['Impuestos'] = {}
            data_atrubutes_tax = data.get('Impuestos', {})
        lines=[]
        tax_trasladados=False
        tax_retencion=False
        total_tax_tras=0
        total_tax_ret=0
        tax_traslados_list=[]
        tax_ret_list= []
        parte=[]
        drop_tax=False
        total_discount = 0
        subtotal = 0
        total_tax=0
        tax_traslados_list=[]
        invoice = self
        TotaldeRetenciones_local = data.get('TotaldeRetenciones_local', 0.0)
        if TotaldeRetenciones_local and isinstance(TotaldeRetenciones_local, str):
            TotaldeRetenciones_local = float(TotaldeRetenciones_local)
        prod_obj=self.env['product.template']
        for line in invoice.invoice_line_ids.filtered(lambda l: l.display_type not in ('line_section','line_note')):
            discount = 0
            claveserv_id = line.claveserv_id or line.product_id and line.product_id.claveserv_id
            if not claveserv_id:
                raise UserError (_(u'El producto %s no tiene clave de servicio SAT !\n\nPor disposición fiscal todos los productos con los que comercie deben tener asociadas una clave del catalogo proporcionado por el SAT, para empatar su producto con el catalogo del SAT editelo y seleccionelo en el campo "Clave de servicio SAT"'%line.name))

            drop_tax=True
            if not line.product_uom_id.claveuni_id.clave:
                nom_uom='Pieza'
            else:
                nom_uom=line.product_uom_id.name

            # Si se configura para que se muestren los descuentos en el XML
            if invoice.company_id.add_discount_in_xml:
                line_subtotal = round(line.price_subtotal * 100  / (100 - line.discount),2)
                if line.discount:
                    discount = round(line.discount / 100 * line_subtotal,2)
            else:
                line_subtotal = round(line.price_subtotal ,2)
            
            if len(line.name) > 1000:
                # Error si el texto de la descripción de la linea es muy extensa 
                if line.product_id:
                    raise UserError(u"La descripción del producto [%s] es muy extensa, no debe de exceder los 1000 caracteres"%line.product_id.name)
                else:
                    raise UserError(u"La descripción de la linea de factura con id=%s es muy extensa, no debe de exceder los 1000 caracteres"%(line.id))
            line_dic={
                    'cantidad': "%.4f" % (line.quantity),
                    'unidad': nom_uom,
                    'noIdentificacion': re.sub('"', "'", self.conv_ascii(line.get_noIdentificacion(line.product_id and line.product_id or False))),  # Reference or serial no. Optional
                    'descripcion': re.sub('"', "'", self.conv_ascii(line.name)),
                    'valorUnitario': "%.4f" % round(line_subtotal/line.quantity,4),
                    'importe': "%.4f" % (line_subtotal),
                    'descuento': "%.4f" % (discount),
                    'ClaveUnidad':line.product_uom_id.claveuni_id.clave or 'H87',
                    'ClaveProdServ':claveserv_id.name,
                    'ObjetoImp': line.tax_target,
                    'Parte': [],
                    'Impuestos': {
                        'Traslados': [],
                        'Retenciones': [],
                    },
                }

            # Validamos si existen paquetes en el sistema
            if prod_obj._fields.get('is_product_pack',False):
                # Si el porducto es in paquete se agregan su contenido en el XML
                if line.product_id.is_product_pack:
                    parte=[]
                    for p in line.product_id.product_pack_line_ids:
                        if not p.product_id.claveserv_id:
                            raise UserError(u'El producto %s, del Paquete " %s ". No tiene clave de servicio SAT ! \n\nPor disposición fiscal todos los productos con los que comercíe deben tener asociadas una clave del catálogo proporcionado por el SAT, para empatar su producto con el catalogo del SAT editelo y seleccionelo en el campo "Clave de servicio SAT" o en su defecto Edite la categoria interna del producto del paquete en el campo "Clave de servicio SAT.'%(p.product_id.partner_ref,line.product_id.partner_ref))
                        item_qty_total = p.qty *  line.quantity
                        line_dic['Parte'].append({
                            'cantidad':"%.4f" % (item_qty_total),
                            'unidad': p.product_id.uom_id.name or 'Unidad',
                            'noIdentificacion': self.conv_ascii(p.product_id.default_code),
                            'descripcion': re.sub('"',"'",p.product_id.name),
                            'valorUnitario':"%.2f" %(p.product_id.list_price),
                            'importe': "%.2f" % (item_qty_total * p.product_id.list_price),
                            'claveprodserv':p.product_id.claveserv_id.name,
                        })

            if not discount:
                line_dic.pop('descuento')
            total_discount += discount
            subtotal += line_subtotal
            price_unit = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            for tax_vals in line.tax_ids._origin.compute_all(price_unit=price_unit, currency=line.move_id.currency_id, quantity=line.quantity, product=line.product_id, partner=line.move_id.partner_id)['taxes']:
                tax = self.env['account.tax'].browse(tax_vals.get('id'))
                if tax.code_sat:
                    total_tax+=1
                    drop_tax=False
                    add=True
                    # tax_amount = line.price_subtotal*(tax.amount/100)
                    if tax.amount >=0:
                        tax_trasladados=True
                        line_dic['Impuestos']['Traslados'].append({
                                                'impuesto': tax.code_sat,
                                                'tasaocuota': "%.6f" % (tax.amount/100),
                                                'tipofactor': 'Tasa',
                                                'importe': "%.2f" % (tax_vals.get('amount')),
                                                'base':"%.2f" % (tax_vals.get('base')),
                                                    })
                        if not tax_traslados_list:
                            tax_traslados_list.append({
                                            'impuesto': tax.code_sat,
                                            'tasaocuota': "%.6f" % (tax.amount/100),
                                            'importe': "%.2f" % (tax_vals.get('amount')),
                                            'tipofactor': 'Tasa',
                                            'base': "%.2f" % (tax_vals.get('base')),
                                            })
                        else:
                            for t in tax_traslados_list:
                                if t['impuesto']==tax.code_sat and "%.6f" %float(t['tasaocuota'])== "%.6f"%float(tax.amount/100):
                                    add=False
                            if add:
                                tax_traslados_list.append({
                                        'impuesto': tax.code_sat,
                                        'tasaocuota': "%.6f" % (tax.amount/100),
                                        'importe': "%.2f" % (tax_vals.get('amount')),
                                        'tipofactor': 'Tasa',
                                        'base': "%.2f" % (tax_vals.get('base')),
                                        })
                            else:
                                for t in tax_traslados_list:
                                    if t['impuesto']==tax.code_sat and "%.6f" %float(t['tasaocuota'])== "%.6f"%float(tax.amount/100):
                                        before=t['importe']
                                        t['importe']= "%.2f" % (float(before)+ tax_vals.get('amount'))
                                        before=t['base']
                                        t['base']= "%.2f" % (float(before)+ round(tax_vals.get('base'),2))

                        total_tax_tras += round(tax_vals.get('amount'),2)
                    if tax.amount <0:
                        tax_retencion=True
                        line_dic['Impuestos']['Retenciones'].append({
                                                'impuesto': tax.code_sat,
                                                'tasaocuota': "%.6f" % (abs(tax.amount/100)),
                                                'tipofactor': 'Tasa',
                                                'importe': "%.2f" % (abs(tax_vals.get('amount'))),
                                                'base':"%.2f" % (tax_vals.get('base')),
                                                    })
                        if not tax_ret_list:
                            tax_ret_list.append({
                                'impuesto': tax.code_sat,
                                'tasaocuota': "%.6f" % (abs(tax.amount/100)),
                                'importe': "%.2f" % (abs(tax_vals.get('amount'))),
                                'tipofactor': 'Tasa',
                                'base':"%.2f" % (tax_vals.get('base')),
                                })
                        else:
                            for t in tax_ret_list:
                                if t['impuesto']==tax.code_sat and "%.6f" %float(t['tasaocuota'])== "%.6f"%float(abs(tax.amount/100)):
                                    add=False
                            if add:
                                tax_ret_list.append({
                                'impuesto': tax.code_sat,
                                'tasaocuota': "%.6f" % (abs(tax.amount/100)),
                                'importe': "%.2f" % (abs(tax_vals.get('amount'))),
                                'tipofactor': 'Tasa',
                                'base':"%.2f" % (tax_vals.get('base')),
                                })
                            else:
                                for t in tax_ret_list:
                                    if t['impuesto']==tax.code_sat and "%.6f" %float(t['tasaocuota'])== "%.6f"%float(abs(tax.amount/100)):
                                        before=t['importe']
                                        t['importe']="%.2f" % (float(before)+ abs(tax_vals.get('amount')))
                                        before=t['base']
                                        t['base']="%.2f" % (float(before)+ abs(round(tax_vals.get('base'),2)))
                        total_tax_ret+=(abs(tax_vals.get('amount')))
                else:
                    raise UserError (_(u'El impuesto %s no tiene clave del SAT !\n\nPor disposición del SAT los impuestos deben de catalogarse en ISR, IVA y IEPS, para ligar su tipo de impuesto configure estos en: Contabilidad -> Configuracion -> Impuestos -> Impuestos, edite el impuesto y escoja el tipo en el campo llamado "Codigo SAT"'%tax.name))
            if not tax_trasladados:
                line_dic['Impuestos'].pop('Traslados')
            if not tax_retencion:
                line_dic['Impuestos'].pop('Retenciones')
            if drop_tax:
                line_dic.pop('Impuestos')
            if line.num_pedimento:
                line_dic.update({'InformacionAduanera': {'numero': line.num_pedimento}})
            if line.account_predial:
                    line_dic.update({'cuentaPredial': {'numero': line.account_predial}})
            lines.append(line_dic)
        if invoice._fields.get('waybill_inv',False):
            if invoice.waybill_inv:
                subtotal_str = "0.0"
                total_str = "0.0"
                if invoice._fields.get('waybill_inv_incoming',False):
                    if not invoice.waybill_inv_incoming:
                        subtotal = 0.0
                        total_discount = 0.0
                        total_tax_tras = 0.0
                        TotaldeRetenciones_local = 0.0
                        total_tax_ret = 0.0
                        subtotal_str = "0"
                        total_str = "0"
                    else:
                        subtotal_str = "%.2f" % (subtotal)
                        total_str = "%.2f" % (subtotal - total_discount + total_tax_tras - TotaldeRetenciones_local - total_tax_ret )
            else:
                subtotal_str = "%.2f" % (subtotal)
                total_str = "%.2f" % (subtotal - total_discount + total_tax_tras - TotaldeRetenciones_local - total_tax_ret )
        else:
            subtotal_str = "%.2f" % (subtotal)
            total_str = "%.2f" % (subtotal - total_discount + total_tax_tras - TotaldeRetenciones_local - total_tax_ret )

        if total_tax > 0:
            if tax_traslados_list:
                data_atrubutes_tax.update({'totalImpuestosTrasladados': "%.2f" %(total_tax_tras)})
                # tax_traslados_list[0]['importe']="%.2f" %(total_tax_tras)
                data_atrubutes_tax.update({'Traslados':tax_traslados_list})
            if tax_ret_list:
                data_atrubutes_tax.update({'totalImpuestosRetenidos': "%.2f" %(total_tax_ret)})
                # tax_ret_list[0]['importe']="%.2f" %(total_tax_ret)
                data_atrubutes_tax.update({'Retenciones':tax_ret_list})
        else:
            data.pop('Impuestos')
        # Actualizamos DATA
        data_atrubutes_attr.update({        
            'subTotal': subtotal_str,
            'total': total_str,
        })
        if total_discount:
            data_atrubutes_attr.update({        
                'descuento': "%.2f" % (total_discount),
            })
        data.update({'Conceptos': lines})
        return data

    def get_sat_invoice_global(self, data):
        data['InformacionGlobal'] = {'Periodicidad':self.inv_global_periodicity,'Meses':self.inv_global_month, 'Anio': self.inv_global_year}
        return data

    def get_sat_cfdi_rel(self, data):
        invoice =self
        uuids_rel = []
        if invoice.invoice_manual_rel_ids:
            for uuids_rel_row in invoice.invoice_manual_rel_ids:
                uuids_rel.append({'uuid': uuids_rel_row.uuid})
        if invoice.inv_cfdi_rel_ids:
            for uuids_rel_row in invoice.inv_cfdi_rel_ids:
                uuids_rel.append({'uuid': uuids_rel_row.uuid_rel_inv})
        if uuids_rel and not invoice.cfdi_type_rel:
            raise UserError (_('Debe seleccionar el tipo de relación al agregar UUID a relacionar.'))
        if uuids_rel:
            # Se agrega el tipo de relacion y los uuids relacionados
            data['CfdiRelacionados']={'tiporelacion':invoice.cfdi_type_rel,'CfdiRelacionado':uuids_rel}
        return data

    def create_cfdi(self):
        # Inicializamo variables
        ctx = self.env.context.copy()
        data= self.env.context.get('data',{})
        attach_obj = self.env['ir.attachment']
        prod_obj=self.env['product.template']
        invoice = self
        invoice.validate_date()
        if not self.env.context.get('only_xml'):
            # Validamos si tiene instalado tiendas para cambiar el folio
            if invoice._fields.get('shop_id', False):
                if invoice.shop_id:
                    if not invoice.shop_invoice:
                        invoice.action_invoice_remission()
        if self.env.context.get('only_xml'):
            # Asignamos el mismo cliente seleccionado en la factura como el cliente a facturar para obtener solo el XML
            if not invoice.cfdi_partner_id:
                invoice.cfdi_partner_id = invoice.partner_id
        if invoice.sign:
            return False
        # Obtenemos los dato generales de la factura
        data = invoice.get_sat_general_invoice_data(data)
        # Obtenemos los datos del emisor
        data = invoice.get_sat_issuer_data(data)
        # Obtenemos los datos del Receptor
        data = invoice.get_sat_receiver_data(data)
        # Obtenemos las lineas de Factura
        data = invoice.get_sat_invoice_line(data)
        # Agregamos datos de factura Global
        if invoice.inv_cfdi_global:
            data = invoice.get_sat_invoice_global(data)
        # Agregamos CFDI relacionados
        data = invoice.get_sat_cfdi_rel(data)
        rfc_emisor = data.get('Emisor').get('rfc')
        # Timbramo la Factura
        certificate_obj = self.env['res.company.facturae.certificate']
        company = invoice.company_emitter_id
        if invoice.company_emitter_id.demo:
            values={'data':data,'demo':invoice.company_emitter_id.demo,'context':ctx}
        else:
            certificate_id = invoice.company_emitter_id.get_certificate_date()
            if certificate_id:
                if not certificate_id.certificate_file and not certificate_id.certificate_key_file:
                    raise UserError (_('No se han configurado los CSD para esta compañia !\n\nSi usted quiere timbrar con validez fiscal debe de introducir los certifidaos de sello digital en Configuración -> Emrpesas -> Certificados CSD. En caso de que usted quiera solamente timbrar en modo demo sin validez fiscal configure esta opción desde Configuración -> Empresas y edite su empresa dando clic en el campo "Timbrar en modo demo"'))       
                cer = certificate_id.certificate_file.decode("utf-8")
                key = certificate_id.certificate_key_file.decode("utf-8")
                pass_key = certificate_id.certificate_password
                # Obtenemos los certidficados parra usarlos con control service 
                cer64 = base64.encodebytes(certificate_id.certificate_file).decode("utf-8")
                key64 = base64.encodebytes(certificate_id.certificate_key_file).decode("utf-8")
            else:
                raise UserError (_('No se han configurado los CSD para esta compañia !\n\nSi usted quiere timbrar con validez fiscal debe de introducir los certifidaos de sello digital en Configuración -> Emrpesas -> Certificados CSD. En caso de que usted quiera solamente timbrar en modo demo sin validez fiscal configure esta opción desde Configuración -> Empresas y edite su empresa dando clic en el campo "Timbrar en modo demo"'))
            values={'data': data,'cer': cer,'key': key,'cer64': cer64,'key64': key64,'pass_key': pass_key,'demo':invoice.demo,'context':ctx}
        values.update({'customer_exdoo': True})
        # Timbramos factura Con servicio Odoo
        headers = {
            'Content-Type': "application/json"
        }
        vals = {'rfc': rfc_emisor, 'data': values}
        ####################################################################################################################
        # Se valida si solo queremos el XML sin timbrar
        if not self.env.context.get('only_xml'):
            # Se obtiene el XML timbrado
            result = requests.post(URL_service+":"+PORT+"/sign_invoice_all", json = vals, headers=headers)
            # result = requests.post(URL_service+":"+PORT+"/sign_invoice", json = vals, headers=headers)
            resultado = json.loads(result.text)
        else:
            # Se obtiene el XML sin timbrar
            result = requests.post(URL_service+":"+PORT+"/get_xml", json = vals, headers=headers)
            resultado = json.loads(result.text)
            cfdi_xml = resultado.get('xml','')
            cfdi_xml = cfdi_xml.replace('AÃ±o', 'Año')
            cfdi_xml = cfdi_xml.encode('utf-8')
            # cfdi_xml = resultado.get('xml','').encode('ascii', 'xmlcharrefreplace') or ''
            fname = rfc_emisor + '_' + str(invoice.name) +  '_test.xml' or ''
            attach_xml_rows = attach_obj.search([('res_model','=', 'account.move'),('res_id', '=', self.id),('name','=',fname)])
            if attach_xml_rows:
                attach_xml_rows.with_context(cancel_total=True).unlink()
            attach_obj.env.context = {}
            attach_obj.create({
                'name': fname,
                'res_name': fname,
                'datas': base64.encodebytes(cfdi_xml),
                'res_model': 'account.move',
                'res_id': self.id,
                'type': 'binary',
            })
            return True
        fname_test = rfc_emisor + '_' + str(invoice.name) +  '_test.xml' or ''
        attach_xml_rows = attach_obj.search([('res_model','=', 'account.move'),('res_id', '=', self.id),('name','=',fname_test)])
        if attach_xml_rows:
            attach_xml_rows.with_context(cancel_total=True).unlink()
        if resultado.get('incidencia',False):
           raise UserError (_('Error al timbrar factura!\n\n' + resultado.get('incidencia','')))
        xml_attach_row = False
        if not resultado.get('incidencia',False):
            folio_fiscal = resultado.get('uuid', '')
            original_string = self._create_original_str_33(resultado)
            # cfdi_xml = resultado.get('xml','').encode('ascii', 'xmlcharrefreplace') or ''
            cfdi_xml = resultado.get('xml','')
            cfdi_xml = cfdi_xml.replace('AÃ±o', 'Año')
            cfdi_xml = cfdi_xml.encode('utf-8')

            fname = rfc_emisor + '_' + str(invoice.name) +  '.xml' or ''
            xml_attach_row = attach_obj.with_context({}).create({
                'name': fname,
                'res_name': fname,
                'datas': base64.encodebytes(cfdi_xml),
                'res_model': 'account.move',
                'res_id': self.id,
                'type': 'binary',
            })
            if resultado.get('cfdi_fecha_timbrado'):
                try:
                    date_sign = resultado.get('cfdi_fecha_timbrado')
                    date_sign = date_sign.replace('T', ' ')
                    date_sign = datetime.strptime(date_sign, '%Y-%m-%d %H:%M:%S')
                    hours_tz = int(invoice.company_id.time_zone)
                    date_sign = date_sign + timedelta(hours=hours_tz)
                except:
                    date_sign = datetime.now()
            else:
                date_sign = datetime.now()

            try:
                invoice.get_xml_sign_data()
            except:
                pass
            # invoice.write({'sign':True,'cfdi_folio_fiscal':folio_fiscal,'cfdi_cadena_original':original_string, 'demo': invoice.company_emitter_id.demo,'cfdi_version':'3.3','date_invoice_sign':invoice_datetime_inv,'xml_status':'signed'})
            invoice.write({'sign':True,'cfdi_folio_fiscal':folio_fiscal,'cfdi_cadena_original':original_string, 'demo': invoice.company_emitter_id.demo,'date_invoice_sign':date_sign,'xml_status':'signed', 'cfdi_version': '4.0', 'exdoo_xml_attachment_id': xml_attach_row.id})
            datas = {
                'ids': [invoice.id]
            }
        return True

    def _reverse_moves(self, default_values_list=None, cancel=False):
        if self.env.context.get('no_reversal'):
            return self.env['account.move']
        else:
            return super(AccountMove, self)._reverse_moves(default_values_list, cancel)

    def get_price_unit_refund(self, pu, tax_ids):
        tax_obj = self.env['account.tax']
        price_unit = 0.0
        tax_rows = tax_obj.browse(tax_ids)
        percent = 100
        for tax_row in tax_rows:
            if not tax_row.price_include:
                percent += tax_row.amount
        price_unit = (pu * 100.0)/percent
        return price_unit

    def get_line_adv_refund(self, amount_unit, tax_ids, currency_id):
        journal_row = self.env['account.journal'].search([('type_acce','=','adv')], limit=1)
        account_row = journal_row.default_account_id
        clav_prod_row = self.env['clave.prod.serv'].search([('name','=','84111506')],limit=1)
        clave_prod_row = self.env['clave.prod.uom'].search([('clave','=','ACT')], limit=1)
        uom_row = self.env['uom.uom'].search([('claveuni_id','=',clave_prod_row.id)], limit=1)
        line_vals = {
            'name': 'APLICACION DE ANTICIPO.',
            'account_id': account_row and account_row.id or False,
            'product_uom_id': uom_row[0].id,
            'quantity': 1,
            'discount': 0.0,
            'price_unit': amount_unit,
            'claveserv_id': clav_prod_row.id,
            'tax_ids': [(6, 0, tax_ids)],
            'currency_id': currency_id,
            'display_type': 'product',
        }
        return line_vals

    def _create_original_str_33(self, result):
        cfdi_folio_fiscal = result.get('uuid', '')
        cfdi_fecha_timbrado = result.get('cfdi_fecha_timbrado', '')
        sello = result.get('satseal', '')
        cfdi_no_certificado = result.get('cfdi_no_certificado', '')
        original_string = '||1.1|' + cfdi_folio_fiscal + '|' + str(
            cfdi_fecha_timbrado) + '|' + sello + '|' \
            + cfdi_no_certificado + '||'
        return original_string

    def button_cancel(self):
        res = super(AccountMove, self).button_cancel()
        for inv_row in self:
            if inv_row.sign and inv_row.xml_status == 'signed':
                if inv_row.note_rel_id:
                    if inv_row.note_rel_id.xml_status == 'signed':
                        inv.note_rel_id.write({'reason_cancel_uuid': '03'})
                        inv_row.note_rel_id.with_context(cancel_refund_advanced=True).action_invoice_xml_cancel()
                    else:
                        if inv_row.note_rel_id.xml_status in ('cancelled','not_apply', 'not_sign') and inv_row.note_rel_id.state == 'posted':
                            inv_row.note_rel_id.button_draft()
                            inv_row.note_rel_id.with_context(cancel_refund_advanced=True).button_cancel()
                    
                inv_row.action_invoice_xml_cancel()
        return res

    def action_invoice_xml_cancel(self):
        if self.filtered(lambda inv: inv.xml_status not in ['signed', 'signed']):
            raise UserError(_("La factura debe estar timbrada para cancelar el timbre."))
        for inv in self:
            if inv.note_rel_id:
                if inv.note_rel_id.xml_status == 'signed':
                    inv.note_rel_id.write({'reason_cancel_uuid': '03'})
                    inv.note_rel_id.with_context(cancel_refund_advanced=True).action_invoice_xml_cancel()
                    inv.note_rel_id.line_ids.remove_move_reconcile()
                if inv.note_rel_id.state == 'posted':
                    inv.note_rel_id.with_context(cancel_refund_advanced=True).button_cancel()
            if inv.xml_status == 'cancelled':
                continue
            if inv.sign and inv.xml_status == 'signed':
                if not inv.reason_cancel_uuid:
                    raise UserError (_(u'Primero debes seleccionar un motivo de cancelación. Esto es un campo requerido por el SAT a partir del 01 de Enero del 2022.'))
                if inv.demo:
                    inv.action_cancel_xml()
                    if inv.xml_status == 'cancelled':
                        inv.button_draft()
                        inv.button_cancel()
                else:
                    cancel_vals = inv.action_get_status_xml()
                    if cancel_vals.get('state') == 'No Encontrado' and cancel_vals.get('code_status') == '708 - No se pudo conectar con el SAT':
                        raise UserError (_(u'%s'%(cancel_vals.get('code_status'),)))
                    if cancel_vals.get('state') == 'Vigente' and cancel_vals.get('estatus_cancelable').count('Cancelable con '):
                        inv.action_cancel_xml()
                        inv.write({'xml_status': 'pending_cancel_sign', 'cancel_sign': False})
                        res = True
                    elif cancel_vals.get('state') == 'Vigente' and cancel_vals.get('estatus_cancelable').count('Cancelable sin '):
                        inv.action_cancel_xml()
                        if inv.xml_status == 'cancelled':
                            inv.button_draft()
                            inv.button_cancel()
                        if inv.replace_inv:
                            inv.action_create_replace_invoice()
                    elif cancel_vals.get('state') == 'Vigente' and cancel_vals.get('status_cancel') == 'En proceso':
                        inv.action_cancel_xml()
                        inv.write({'xml_status': 'pending_cancel_sign', 'cancel_sign': False})
                    elif cancel_vals.get('state') == 'Vigente' and cancel_vals.get('estatus_cancelable') in ('No cancelable', 'No Cancelable'):
                        inv.action_cancel_xml()
                        inv.write({'xml_status': 'pending_cancel_sign', 'cancel_sign': False})
                        # raise UserError (_(u'El comprobante no puede cancelarse debido a que su condición actual es: No Cancelable.\nSi ya había emitido una solicitud de cancelación previa probablemente el receptor rechazo la solcitud de cancelación.'))
                    elif cancel_vals.get('state') == 'Cancelado' or inv.demo:
                        inv.action_cancel_xml()
                        inv.write({'xml_status': 'cancelled','cancel_sign': True})
                        inv.button_draft()
                        inv.button_cancel()
                        if inv.replace_inv:
                            inv.action_create_replace_invoice()
                    elif cancel_vals.get('state') == 'No Encontrado':
                        raise UserError (_(u'El comprobante no ha sido encontrado con los parámetros especificados, por favor revise el RFC emisor, RFC receptor, folio fiscal y monto.'))

                    email_from = ""
                    reason_cancel_text = {'01': '01-Comprobante emitido con errores con relación','02': '02-Comprobante emitido con errores sin relación','03': '03-No se llevo acabo la operación','04': '04-Operacion nominativa relacionada en una factura global',}
                    message = self.env['mail.message'].create({
                        'subject': _('Cancelación de timbre %s') % (inv.name,),
                        'body': "<b>Datos de cancelación de timbre:</b><br/><b>Factura: </b> %s <br/><b>Usuario: </b> %s <br/><b>Motivo de cancelación: </b> %s <br/><b>Fecha: </b> %s"%(inv.name, self.env.user.name, reason_cancel_text.get(inv.reason_cancel_uuid), datetime.now()),
                        'record_name': inv.name,
                        'email_from': email_from,
                        'reply_to': email_from,
                        'model': 'account.move',
                        'res_id': inv.id,
                    })
            else:
                inv.button_draft()
                inv.button_cancel()
        return True

    def action_get_status_xml(self):
        msg = ''
        folio_cancel = ''
        uuids = ''
        values={}
        status = False
        inv = self
        resultado = {}
        if inv.sign:
            attach_row = False
            attach_rows = self.env['ir.attachment'].search([('res_id','=',inv.id),('res_model','=','account.move')])
            for attach in attach_rows:
                ext = attach.name.split('.')[-1].lower()
                if 'xml' == ext and not attach.name.count('Acuse_Cancelacion') and attach.name.count(inv.name):
                    attach_row = attach
                    break
            if not attach_row:
                raise UserError (_('Error !\n\nLa factura no tiene xml adjunto!'))
            else:
                if not attach_row.datas:
                    resultado = {'state': '', 'code_status': '', 'estatus_cancelable': '', 'status_cancel': ''}
                    return resultado
                attachment = attach_row
                xml=xmltodict.parse(base64.decodebytes(attachment.datas))
                rfc_pac=xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@RfcProvCertif', '')
                total=xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('@Total', '0.0')
                rtaxpayer_id = xml.get('cfdi:Comprobante', {}).get('cfdi:Receptor', {}).get('@Rfc', '')

            if not inv.demo:
                taxpayer_id = xml.get('cfdi:Comprobante', {}).get('cfdi:Emisor', {}).get('@Rfc', '')
                rfc_emisor = inv.company_emitter_id.partner_id.vat
            else:
                values.update({'demo':True})
                taxpayer_id = 'IIA040805DZ4'
                rfc_emisor = 'IIA040805DZ4'
            uuid = inv.cfdi_folio_fiscal
            values['taxpayer_id'] = taxpayer_id
            values['uuid'] = uuid
            values['rtaxpayer_id'] = rtaxpayer_id
            values['total'] = total
            values['rfc_pac'] = rfc_pac
            # Obtenemos el estatus
            values = {'rfc': taxpayer_id, 'data':{'demo': inv.demo, 'taxpayer_id': taxpayer_id, 'uuid': uuid, 'rtaxpayer_id': inv.cfdi_partner_id.vat, 'total': total, 'rfc_pac': rfc_pac} }
            headers = {
                'Content-Type': "application/json"
            }
            result = requests.post(URL_service+":"+PORT+"/get_status_cfdi", json = values, headers=headers)
            result = json.loads(result.text)
            # Obtenemos los valores correctos
            if not inv.demo:
                if result.get('status', '') == 'ERROR':
                    resultado = {'state': result.get('status', ''), 'code_status': result.get('msg', ''), 'estatus_cancelable': '', 'status_cancel': ''}
                else:
                    resultado = {'state': result.get('estado', ''), 'code_status': result.get('codigo_estatus', ''), 'estatus_cancelable': result.get('es_cancelable', ''), 'status_cancel': result.get('estado_cancel', '')}
            else:
                resultado = result
        return resultado

    def get_real_date_sign(self):
        self.ensure_one()
        attach_obj = self.env['ir.attachment']
        attachment = False
        attach_rows = attach_obj.search([('res_id','=',self.id),('res_model','=','account.move')])
        for attach in attach_rows:
            ext = attach.name.split('.')[-1].lower()
            if 'xml' == ext and not attach.name.count('Acuse_Cancelacion') and attach.name.count(self.name):
                attachment = attach
                break
        xml64 = ''
        if not attachment:
            raise UserError (_('Error !\n\nLa factura no tiene xml adjunto!'))
        else:
            try:
                date_sign = xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@FechaTimbrado', '')
                date_sign = datetime.strptime(date_sign, '%Y-%m-%dT%H:%M:%S')
            except:
                raise UserError (_('Error !\n\nEl Archivo XML %s no tiene el formato correcto!'%(attachment.name,)))
            return date_sign.date()

    def action_cancel_xml(self):
        attach_obj = self.env['ir.attachment']
        msg = ''
        folio_cancel = ''
        uuids = []
        values={}
        status = False
        msg_cancel_code = {
            '201': 'Solicitud de cancelación recibida.',
            '202': 'Folio Fiscal Previamente Cancelado',
            '203': 'Folio Fiscal No Correspondiente al Emisor.',
            '204': 'Folio Fiscal No Aplicable a Cancelación.',
            '205': 'Folio Fiscal No Existente.',
            '206': 'UUID no corresponde a un CFDI del Sector Primario.',
            '207': 'Folio sustitución Inválido.',
            '208': 'La Fecha de Solicitud de Cancelación es mayor a la fecha de declaración.',
            '209': 'La Fecha de Solicitud de Cancelación límite para factura global.',
            '310': 'CSD Inválido.',
            '311': 'Clave de motivo de cancelación no válida.',
            '312': 'UUID no relacionado de acuerdo a la clave de motivo de cancelación.',
        }
        for inv in self:
            xml_status = "cancelled"
            cancel_sign = True
            if inv.sign and inv.xml_status == 'signed':
                if inv.cancel_sign:
                    inv.write({'xml_status': 'cancelled'})
                    continue
                if not inv.reason_cancel_uuid:
                    raise UserError (_(u'Primero debes seleccionar un motivo de cancelación. Esto es un campo requerido por el SAT a partir del 01 de Enero del 2022.'))
                if not inv.demo:
                    rfc_emisor=inv.company_emitter_id.partner_id.vat
                    certificate_obj = self.env['res.company.facturae.certificate']
                    company = inv.company_emitter_id
                    # Obtenemos la fecha de timbrado del XML
                    date_sign = inv.get_real_date_sign()
                    certificate_id = inv.company_emitter_id.get_certificate_date()
                    if certificate_id:
                        cer_no_pem=certificate_id.certificate_file_pem
                        key_no_pem=base64.decodebytes(certificate_id.certificate_key_file_pem)
                        pass_cer=certificate_id.certificate_password
                        # Para SMARTWEB
                        cer = certificate_id.certificate_file
                        key = certificate_id.certificate_key_file
                        cer64 = base64.encodebytes(cer).decode("utf-8")
                        key64 = base64.encodebytes(key).decode("utf-8")
                        values={'pass_cer':pass_cer, 'cer64': cer64,'key64':key64}
                    else:
                        raise UserError (_('Error !\n\nNo tienes definido certificado para esta compañia !'))
                    taxpayer_id=inv.company_emitter_id.partner_id.vat
                else:
                    values.update({'demo':True})
                    rfc_emisor = 'IIA040805DZ4'
                    taxpayer_id = 'IIA040805DZ4'
                folio_cancel = inv.cfdi_folio_fiscal
                uuids.append(folio_cancel)
                values['taxpayer_id']=taxpayer_id
                values['uuid'] = inv.cfdi_folio_fiscal
                values['reason'] = inv.reason_cancel_uuid
                values['uuid_rel'] = inv.uuid_cancel_rel or False
                attach_row =False
                attach_rows = attach_obj.search([('res_id','=',inv.id),('res_model','=','account.move')])
                for attach in attach_rows:
                    ext = attach.name.split('.')[-1].lower()
                    if 'xml' == ext and not attach.name.count('Acuse_Cancelacion') and attach.name.count(inv.name):
                        attach_row = attach
                        break
                if not attach_row:
                    raise UserError (_('Error !\n\nLa factura no tiene xml adjunto!'))
                else:
                    attachment = attach_row
                    try:
                        rfc_pac=xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@RfcProvCertif', '')
                        values['rfc_pac']=rfc_pac
                        rfc_emisor= xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Emisor', {}).get('@Rfc', '')
                        values['xml' ]= base64.decodebytes(attachment.datas).decode("utf-8")
                        xml64 = base64.encodebytes(attachment.datas).decode("utf-8")
                    except:
                        raise UserError (_('Error !\n\nEl Archivo XML %s no tiene el formato correcto!'%(attachment.name,)))

                # Servicio de cancelacion de control Servicio
                # Eliminamos lo datos que no se necesitan enviar
                del values['xml']
                headers = {
                    'Content-Type': "application/json"
                }
                values.update({'customer_exdoo': True})
                vals = {'rfc': rfc_emisor, 'data': values,'xml': xml64}
                result = requests.post(URL_service+":"+PORT+"/cancel_sign", json = vals, headers=headers)

                resultado = json.loads(result.text)
                time.sleep(1)
                if resultado.get('incidencia',False):
                    email_from = ""
                    message = self.env['mail.message'].create({
                        'subject': _('Error al cancelar timbre %s') % (inv.name,),
                        'body': resultado.get('incidencia',''),
                        'record_name': inv.name,
                        'email_from': email_from,
                        'reply_to': email_from,
                        'model': 'account.move',
                        'res_id': inv.id,
                    })
                    xml_status = 'pending_cancel_sign'
                    cancel_sign = False
                if resultado.get('acuse_cancel',False):
                    try:
                        datas = base64.encodebytes(resultado.get('acuse_cancel',''))
                    except:
                        datas =  base64.encodebytes(resultado.get('acuse_cancel','').encode('utf-8'))
                    try:
                        acuse_dict = xmltodict.parse(base64.decodebytes(datas)).get('Acuse', {}).get('Folios')
                        if acuse_dict.get('EstatusUUID') not in ('202','201'):
                            xml_status = "pending_cancel_sign"
                            cancel_sign = False
                        elif acuse_dict.get('EstatusUUID') == '201':
                            if inv.demo:
                                xml_status = "cancelled"
                                cancel_sign = True
                            else:
                                cancel_vals = inv.action_get_status_xml()
                                if cancel_vals.get('state', '') == 'Cancelado':
                                    xml_status = "cancelled"
                                    cancel_sign = True
                                else:
                                    xml_status = "pending_cancel_sign"
                                    cancel_sign = False
                        email_from = ""
                        msg = "Codigo Acuse: %s - %s"%(acuse_dict.get('EstatusUUID'), msg_cancel_code.get(acuse_dict.get('EstatusUUID')))
                        message = self.env['mail.message'].create({
                            'subject': _('Error al cancelar timbre %s') % (inv.name,),
                            'body': msg,
                            'record_name': inv.name,
                            'email_from': email_from,
                            'reply_to': email_from,
                            'model': 'account.move',
                            'res_id': inv.id,
                        })
                    except:
                        if not inv.demo:
                            cancel_vals = inv.action_get_status_xml()
                            if cancel_vals.get('state', '') == 'Cancelado':
                                xml_status = "cancelled"
                                cancel_sign = True
                            else:
                                xml_status = "pending_cancel_sign"
                                cancel_sign = False
                        else:
                            xml_status = "cancelled"
                            cancel_sign = True
                        pass
                    self.env['ir.attachment'].create({
                    'name': 'Acuse_Cancelacion_' + inv.name +'.xml',
                    'res_name':  'Acuse_Cancelacion_' + inv.name +'.xml',
                    'datas': datas,
                    'res_model': 'account.move',
                    'res_id': inv.id,
                    'type': 'binary'})

                    # PDF Acuse de cancelación
                    report_action = self.env.ref('exdoo_l10n_mx.account_move_cancellation_action')
                    result, format = report_action._render_qweb_pdf(res_ids=[inv.id], report_ref='exdoo_l10n_mx.account_move_cancellation_pdf')
                    pdf_base64 = base64.b64encode(result)
                    self.env['ir.attachment'].create({
                        'name': 'Acuse_Cancelacion_%s.pdf' % inv.name,
                        'res_name': 'Acuse_Cancelacion_%s.pdf' % inv.name,
                        'datas': pdf_base64,
                        'res_model': 'account.move',
                        'res_id': inv.id,
                        'mimetype': 'application/pdf',
                    })
                if cancel_sign:
                    inv.write({'cfdi_fecha_cancelacion': time.strftime('%Y-%m-%d %H:%M:%S'), 'xml_status': xml_status, 'cancel_sign': cancel_sign })
                else:
                    inv.write({'xml_status': xml_status, 'cancel_sign': cancel_sign})
        return True

    def action_create_replace_invoice(self):
        new_payments = self.env['account.payment']
        new_invoice = self.copy({'replace_invoice_id': self.id, 'cfdi_type_rel': '04', 'uuid_rel_inv': self.cfdi_folio_fiscal, 'forma_pago_id': self.forma_pago_id.id,'met_pago_id':self.met_pago_id.id,'cfdi_partner_id': self.cfdi_partner_id.id})
        self.env['invoice.cfdi.rel'].create({'invoice_id': new_invoice.id, 'uuid_rel_inv': self.cfdi_folio_fiscal})
        new_invoice.with_context(date_invoice_replace=self.invoice_date).action_post()
        new_invoice.create_cfdi()
        for payment_row in self.payments_replace_ids:
            new_payment = payment_row.copy({'invoice_ids': [(6, 0, [new_invoice.id])], 'payment_datetime': payment_row.payment_datetime, 'payment_date': payment_row.payment_date})
            if new_payment.id not in new_payments.ids:
                new_payments += new_payment
            new_payment.with_context(date_invoice_replace=payment_row.payment_date).post()
            if payment_row.sign:
                new_payment.create_xml()
        self.replace_inv = False
        return True

    def get_amount_applied_cfdi_rel(self, adv_row, amount_residual):
        if self.state == 'posted':
            inv_residual = self.currency_id.with_context(date=self.invoice_date).compute(self.amount_residual, adv_row.currency_id)
            if amount_residual >= inv_residual:
                amount = inv_residual
            else:
                amount = amount_residual
        elif self.state == 'draft':
            inv_residual = self.currency_id.compute(self.amount_total, adv_row.currency_id)
            if amount_residual >= inv_residual:
                amount = inv_residual
            else:
                amount = amount_residual
        else:
            amount = 0.0
        return amount

    def _get_payment_values(self):
        self.ensure_one()
        foreign_currency = self.currency_id if self.currency_id != self.company_id.currency_id else False
        reconciled_vals = []
        pay_term_line_ids = self.line_ids.filtered(lambda line: line.account_id.user_type_id.type in ('asset_receivable', 'payable'))
        partials = pay_term_line_ids.mapped('matched_debit_ids') + pay_term_line_ids.mapped('matched_credit_ids')
        payment_rows = self.env['account.move.line']
        for partial in partials:
            counterpart_lines = partial.debit_move_id + partial.credit_move_id
            counterpart_line = counterpart_lines.filtered(lambda line: line not in self.line_ids)

            if foreign_currency and partial.debit_currency_id == foreign_currency:
                amount = partial.debit_amount_currency
            else:
                amount = partial.company_id.currency_id._convert(partial.amount, self.currency_id, self.company_id, self.date)

            if float_is_zero(amount, precision_rounding=self.currency_id.rounding):
                continue
            payment_rows |= counterpart_line
        return payment_rows

    def action_invoice_print(self):
        # self.ensure_one()
        return self.env.ref('exdoo_l10n_mx.custom_invoice_pdf').report_action(self)

    def action_invoice_sent_now(self):
        self.ensure_one()
        template = self.env.ref('account.email_template_edi_invoice', False)
        template.with_context(active_id=self.id,active_model='account.move', active_ids=self.ids).send_mail(self.id)
        return True

    def create_message_note(self, msj):
        # author_id, email_from = self.env['mail.thread']._message_compute_author(self.env.user.id, email_from=None, raise_exception=False)
        message = self.env['mail.message'].create({
            'subject': _('Error al timbrar %s') % (self.name,),
            'body': msj,
            'record_name': self.name,
            'email_from': self.env.user.company_id.email,
            'reply_to': self.env.user.company_id.email,
            'model': 'account.move',
            'res_id': self.id,
        })
        return message

    @api.model
    def cron_invoice_to_cancel(self):
        logging.info(u"Cron invoice check to cancel")
        inv_rows = self.search([('xml_status','=','pending_cancel_sign'), ('sign','=', True)])
        for inv_row in inv_rows:
            inv_row.action_check_xml_cancel()

    def action_check_xml_cancel(self):
        inv = self
        cancel_vals = inv.action_get_status_xml()
        if cancel_vals.get('state') == 'Vigente' and cancel_vals.get('status_cancel') == 'En proceso':
            email_from = ""
            message = self.env['mail.message'].create({
                'subject': _('Timbre sin cancelar %s') % (inv.name,),
                'body': "La factura no ha sido cancelada aun.<br/> <b>Estado SAT:</b> %s <br/><b>Estatus cancelacion :</b> %s "%(cancel_vals.get('state'), cancel_vals.get('status_cancel' or '') or ''),
                'record_name': inv.name,
                'email_from': email_from,
                'reply_to': email_from,
                'model': 'account.move',
                'res_id': inv.id,
            })
        elif cancel_vals.get('state') == 'Cancelado':
            email_from = ""
            message = self.env['mail.message'].create({
                'subject': _('Timbre cancelado %s') % (inv.name,),
                'body': "La factura se cancelo.<br/> <b>Estado SAT:</b> %s <br/><b>Estatus cancelacion :</b> %s "%(cancel_vals.get('state'), cancel_vals.get('status_cancel' or '') or ''),
                'record_name': inv.name,
                'email_from': email_from,
                'reply_to': email_from,
                'model': 'account.move',
                'res_id': inv.id,
            })
            inv.write({'xml_status': 'cancelled', 'cancel_sign': True})
            inv.button_draft()
            inv.button_cancel()
            if inv.replace_inv:
                inv.action_create_replace_invoice()
        elif cancel_vals.get('state') == 'Vigente' and cancel_vals.get('estatus_cancelable').count('No Cancelable'):
            email_from = ""
            message = self.env['mail.message'].create({
                'subject': _('Timbre sin cancelar %s') % (inv.name,),
                'body': "La factura no ha sido cancelada aun.<br/> <b>Estado SAT:</b> %s <br/><b>Estatus cancelacion :</b> %s <br/><b>Cancelable :</b> %s"%(cancel_vals.get('state'), cancel_vals.get('status_cancel', '') , cancel_vals.get('estatus_cancelable', '')),
                'record_name': inv.name,
                'email_from': email_from,
                'reply_to': email_from,
                'model': 'account.move',
                'res_id': inv.id,
            })
        elif cancel_vals.get('state') == 'Vigente' and cancel_vals.get('status_cancel') in ('Vigente', 'Solicitud rechazada'):
            email_from = ""
            message = self.env['mail.message'].create({
                'subject': _('Cancelacion Rechazada %s') % (inv.name,),
                'body': "La cancelacion de factura fue rechazada.<br/> <b>Estado SAT:</b> %s <br/><b>Estatus cancelacion :</b> %s "%(cancel_vals.get('state'), cancel_vals.get('status_cancel' or '') or ''),
                'record_name': inv.name,
                'email_from': email_from,
                'reply_to': email_from,
                'model': 'account.move',
                'res_id': inv.id,
            })
            inv.write({'xml_status': 'signed'})
        return {}

    def action_status_xml(self):
        self.ensure_one()
        result = self.action_get_status_xml()
        status = "Estado de factura en el SAT: %s \nCodigo: %s \nCancelable: %s \nEstado de cancelacion: %s"%(result.get('state',' '),result.get('code_status',' '),result.get('estatus_cancelable',' '),result.get('status_cancel',' '))
        self.write({'status_cfdi': status})
        return True
    
    def get_account_move_cancelation_data(self):
        self.ensure_one()
        
        data = dict()
        dict_data = False
        AttachObjt = self.env['ir.attachment']
        attach_ids = AttachObjt.search([('res_id', '=', self.id), ('res_model', '=', 'account.move')])

        for attach in attach_ids.filtered(lambda attach: attach.name.split('.')[-1].lower() == 'xml'):
            if attach.name.count('Acuse_Cancelacion') and attach.name.count(self.name):
                try:
                    dict_data = xmltodict.parse(base64.decodebytes(attach.datas)).get('Acuse', {})
                    break
                except Exception as e:
                    return []

        if dict_data:
            # Fecha
            cancelled_date = dict_data.get('@Fecha', '')
            if cancelled_date != '':
                split_date = cancelled_date.split('T')
                cancelled_date = datetime.strptime(str(split_date[0])+' '+str(split_date[1]).split('.')[0], '%Y-%m-%d %H:%M:%S')

            # UUID
            uuid = dict_data.get('Folios',{}).get('UUID','')

            # Sello
            sello_sat = dict_data.get('Signature',{}).get('KeyInfo',{}).get('KeyValue',{}).get('RSAKeyValue',{}).get('Modulus','')
            if not sello_sat or sello_sat == '':
                sello_sat = dict_data.get('Signature',{}).get('KeyInfo',{}).get('X509Data',{}).get('X509Certificate','')

            # RfcEmisor
            rfc_emisor = dict_data.get('@RfcEmisor', False)
            if not rfc_emisor:
                rfc_emisor = self.company_id.partner_id.vat

            data.update({
                'cancelled_date': cancelled_date,
                'uuid': uuid,
                'sello_sat': sello_sat,
                'rfc_emisor': rfc_emisor,
                'rfc_receptor': self.partner_id.vat if not self.factoring_id else self.factoring_id.partner_id.vat,
            })

            status_data = self.action_get_status_xml()
            data['status_cfdi'] = status_data.get('state',' ')
            data['status_cancel'] = status_data.get('status_cancel',' ')
        return data
    
class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_clave_noexiste(self):
        clave_row = self.env['clave.prod.serv'].search([('name','=','01010101')],limit=1)
        return clave_row and clave_row.id or False

    def _get_tax_target(self):
        for line in self:
            if line.tax_ids:
                line.tax_target = '02'
            else:
                line.tax_target = '01'
        return {}

    claveserv_id = fields.Many2one('clave.prod.serv','Clave servicio', default=_get_clave_noexiste)
    num_pedimento = fields.Char('Pedimento', size=32)
    tax_target = fields.Selection([('01', '01-No objeto de impuesto'),('02','02-Si objeto de impuesto'),('03','03-Sí objeto de impuesto y no obligado al desglose')], 'Objeto de impuesto', copy=False, compute=_get_tax_target)
    account_predial = fields.Char(string="Cuenta predial", copy=False)

    def get_noIdentificacion(self, product_row):
        code = ''
        if product_row:
            code = product_row and product_row.default_code or ''
        return code

    def _get_computed_taxes(self):
        self.ensure_one()
        # Sea cambia el impuesto del 16 por el que se configura en Facturacion/ajustes/Estimulo fronterizo/impuesto de ventas
        # El cliente , la compañia y la clave del producto deben estar marcados como estimulo fronterizo para que se realice el cambio de impuesto.
        tax_ids = super(AccountMoveLine, self)._get_computed_taxes()
        company = self.move_id.company_emitter_id and \
                    self.move_id.company_emitter_id or self.move_id.company_id
        tax_with_border_stimulus = self.env['account.tax']
        if tax_ids and company.company_border_stimulus and self.move_id.partner_id.border_stimulus:
            if self.move_id.move_type in ('out_invoice', 'out_refund'):
                if company.sale_tax_border_stimulus and self.product_id.claveserv_id.border_stimulus:
                    for tax_row in tax_ids:
                        if tax_row.amount == 16:
                            tax_with_border_stimulus |= company.sale_tax_border_stimulus or tax_row
                        else:
                            tax_with_border_stimulus |= tax_row
            elif self.move_id.move_type in ('in_invoice', 'in_refund'):
                if company.purchase_tax_border_stimulus and self.product_id.claveserv_id.border_stimulus:
                    for tax_row in tax_ids:
                        if tax_row.amount == 16:
                            tax_with_border_stimulus |= company.purchase_tax_border_stimulus or tax_row
                        else:
                            tax_with_border_stimulus |= tax_row

        if not tax_with_border_stimulus:
            tax_with_border_stimulus = tax_ids  
        return tax_with_border_stimulus

    @api.onchange('product_id')
    def _inverse_product_id(self):
        res = super(AccountMoveLine,self)._inverse_product_id()
        for line in self:
            if not line.product_id or line.display_type in ('line_section', 'line_note'):
                continue
            if not line.product_id:
                continue
            line.claveserv_id = line.product_id.claveserv_id
        return res
    
    @api.constrains('account_predial')
    def _check_account_predial(self):
        for record in self:
            if record.account_predial and not record.account_predial.isdigit():
                raise UserError("El campo 'Cuenta predial' solo puede contener números.")

    def remove_move_reconcile(self):
        if self.env.context.get('partial_unlink'):
            unlink_partial_rows = self.env['account.partial.reconcile']
            # Filtramos los debitos y creditos para saber cual no ha sido eliminado y eliminarlo
            for debit_row in self.matched_debit_ids:
                if debit_row not in self.env.context.get('partial_unlink'):
                    unlink_partial_rows |= debit_row
            for credit_row in self.matched_credit_ids:
                if credit_row not in self.env.context.get('partial_unlink'):
                    unlink_partial_rows |= credit_row
            # Si aun faltan por eliminar se envian a eliminar
            if unlink_partial_rows:
                unlink_partial_rows.unlink()
        else:
            (self.matched_debit_ids + self.matched_credit_ids).unlink()

    ###########################################################
    # Obtener datos de pago como localizacion odoo
    # _l10n_mx_exdoo_cfdi_invoice_get_reconciled_payments_values l10n_mx_edi account_move.py-1480
    ############################################################
    
    # def _l10n_mx_exdoo_is_cfdi_payment(self):
    #     """ Helper to know if the current account.move is a payment or not.

    #     :return: True if the account.move is a payment, False otherwise.
    #     """
    #     self.ensure_one()
    #     return self.payment_id or self.statement_line_id

    # def _l10n_mx_exdoo_cfdi_invoice_get_reconciled_payments_values(self):
    #     """ Compute the residual amounts before/after each payment reconciled with the current invoices.

    #     :return: A mapping invoice => dictionary containing:
    #         * payment:                  The account.move of the payment.
    #         * reconciled_amount:        The reconciled amount.
    #         * amount_residual_before:   The residual amount before reconciliation.
    #         * amount_residual_after:    The residual_amount after reconciliation.
    #     """
    #     # Only consider the invoices already signed.
    #     invoices = self.filtered(lambda x: x.is_invoice() and x.xml_status == 'sign')

    #     # Collect the reconciled amounts.
    #     reconciliation_values = {}
    #     for invoice in invoices:
    #         pay_rec_lines = invoice.line_ids\
    #             .filtered(lambda line: line.account_type in ('asset_receivable', 'liability_payable'))
    #         exchange_move_map = {}
    #         reconciliation_values[invoice] = {
    #             'payments': defaultdict(lambda: {
    #                 'invoice_amount_currency': 0.0,
    #                 'balance': 0.0,
    #                 'invoice_exchange_balance': 0.0,
    #                 'payment_amount_currency': 0.0,
    #             }),
    #         }
    #         for field1, field2 in (('credit', 'debit'), ('debit', 'credit')):
    #             for partial in pay_rec_lines[f'matched_{field1}_ids'].sorted(lambda x: not x.exchange_move_id):
    #                 counterpart_line = partial[f'{field1}_move_id']
    #                 counterpart_move = counterpart_line.move_id

    #                 if partial.exchange_move_id:
    #                     exchange_move_map[partial.exchange_move_id] = counterpart_move

    #                 if counterpart_move._l10n_mx_exdoo_is_cfdi_payment():
    #                     pay_results = reconciliation_values[invoice]['payments'][counterpart_move]
    #                     pay_results['invoice_amount_currency'] += partial[f'{field2}_amount_currency']
    #                     pay_results['payment_amount_currency'] += partial[f'{field1}_amount_currency']
    #                     pay_results['balance'] += partial.amount
    #                 elif counterpart_move in exchange_move_map:
    #                     pay_results = reconciliation_values[invoice]['payments'][exchange_move_map[counterpart_move]]
    #                     pay_results['invoice_exchange_balance'] += partial.amount

    #     # Compute the chain of payments.
    #     results = {}
    #     for invoice, invoice_values in reconciliation_values.items():
    #         payment_values = invoice_values['payments']
    #         invoice_results = results[invoice] = []
    #         residual = invoice.amount_total
    #         for pay, pay_results in sorted(list(payment_values.items()), key=lambda x: x[0].date, reverse=True):
    #             reconciled_invoice_amount = pay_results['invoice_amount_currency']
    #             if invoice.currency_id == invoice.company_currency_id:
    #                 reconciled_invoice_amount += pay_results['invoice_exchange_balance']
    #             invoice_results.append({
    #                 **pay_results,
    #                 'payment': pay,
    #                 'invoice': invoice,
    #                 'number_of_payments': len(payment_values),
    #                 'reconciled_amount': reconciled_invoice_amount,
    #                 'amount_residual_before': residual,
    #                 'amount_residual_after': residual - reconciled_invoice_amount,
    #             })
    #             residual -= reconciled_invoice_amount

    #     return results

    # def _l10n_mx_exdoo_cfdi_payment_get_reconciled_invoice_values(self):
    #     """ Compute the amounts to send to the PAC from the current payments.

    #     :return: A mapping payment => dictionary containing:
    #         * invoices:         The reconciled invoices.
    #         * invoice_results:  A list of payment values, see '_l10n_mx_edi_cfdi_invoice_get_reconciled_payments_values'.
    #     """
    #     # Find all invoices linked to the current payments.
    #     results = {}
    #     payments = self.filtered(lambda x: x._l10n_mx_exdoo_is_cfdi_payment() and x.xml_status != 'cancelled')
    #     all_invoices = self.env['account.move']
    #     exchange_move_map = {}
    #     exchange_move_balances = defaultdict(lambda: defaultdict(lambda: 0.0))
    #     for payment in payments:
    #         # Only the fully reconciled payments need to be sent.
    #         pay_rec_lines = payment.line_ids\
    #             .filtered(lambda line: line.account_type in ('asset_receivable', 'liability_payable'))
    #         if any(not x.reconciled for x in pay_rec_lines):
    #             continue

    #         # The payments must only be sent when all reconciled invoices are sent.
    #         skip = False
    #         invoices = self.env['account.move']
    #         for field in ('debit', 'credit'):
    #             for partial in pay_rec_lines[f'matched_{field}_ids'].sorted(lambda x: not x.exchange_move_id):
    #                 counterpart_line = partial[f'{field}_move_id']
    #                 counterpart_move = counterpart_line.move_id

    #                 if counterpart_move in exchange_move_map:
    #                     exchange_move_balances[payment][exchange_move_map[counterpart_move]] += partial.amount
    #                     continue

    #                 if not counterpart_move.is_invoice() or not counterpart_move.l10n_mx_edi_cfdi_state:
    #                     skip = True
    #                     break

    #                 if partial.exchange_move_id:
    #                     exchange_move_map[partial.exchange_move_id] = counterpart_move

    #                 invoices |= counterpart_move

    #         if skip:
    #             continue

    #         all_invoices |= invoices

    #         reconciled_amls = pay_rec_lines.matched_debit_ids.debit_move_id \
    #                           + pay_rec_lines.matched_credit_ids.credit_move_id
    #         invoices = reconciled_amls.move_id.filtered(lambda x: x.l10n_mx_edi_is_cfdi_needed and x.is_invoice())
    #         if any(
    #             not invoice.l10n_mx_edi_cfdi_state or invoice.l10n_mx_edi_cfdi_customer_rfc == 'XAXX010101000'
    #             for invoice in invoices
    #         ):
    #             continue

    #         all_invoices |= invoices
    #         results[payment] = {
    #             'invoices': invoices,
    #             'invoice_results': [],
    #         }

    #     # Compute the amounts to send for each invoice.
    #     reconciled_invoice_values = all_invoices._l10n_mx_edi_cfdi_invoice_get_reconciled_payments_values()
    #     for invoice, pay_results_list in reconciled_invoice_values.items():
    #         for pay_results in pay_results_list:
    #             payment = pay_results['payment']
    #             if payment not in results:
    #                 continue

    #             pay_results['payment_exchange_balance'] = exchange_move_balances[payment][invoice]

    #             results[payment]['invoice_results'].append(pay_results)

    #     return results
