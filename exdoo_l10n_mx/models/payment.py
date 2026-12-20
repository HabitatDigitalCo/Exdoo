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

from odoo.tools import float_is_zero, float_compare
from odoo import api, fields, models, tools, SUPERUSER_ID, netsvc, _
from odoo.tools.float_utils import float_round
from odoo.exceptions import UserError
import base64
import logging
import re
import xmltodict
import os
import tempfile
import time
import requests
import json
from datetime import datetime, timedelta
from odoo.http import request
from pytz import timezone
import pytz
_logger = logging.getLogger(__name__)

URL_service = "https://cfdi.exdoo.mx"
PORT = "443"

class AccountPaymentCfdiRelReplace(models.Model):
    _name='account.payment.cfdi.rel.replace'
    _description = 'Lista de UUID relacionados a anticipo'
    
    payment_id = fields.Many2one('account.payment', 'Pago' , ondelete='cascade')
    uuid = fields.Char('UUID', required=True)

class AccountPayment(models.Model):
    _inherit='account.payment'

    def _get_payment_done(self):
        residual = 0.0
        # sign = self.type in ['in_refund', 'out_refund'] and -1 or 1
        payment_done = False
        for line in self.sudo().move_id.line_ids:
            if line.account_id.account_type in ('asset_receivable', 'liability_payable'):
                if line.reconciled:
                    payment_done = True
                else:
                    payment_done = False
                break
        self.payment_done = payment_done
        return {}

    def _get_payment_residual_adv(self):
        residual = 0.0
        for line in self.sudo().move_id.line_ids:
            if line.account_id.account_type in ('asset_receivable', 'liability_payable'):
                if line.currency_id == self.currency_id:
                    residual += line.amount_residual_currency if line.currency_id else line.amount_residual
                else:
                    from_currency = (line.currency_id and line.currency_id.with_context(date=line.date)) or line.company_id.currency_id.with_context(date=line.date)
                    residual += self.company_id.currency_id.compute(line.amount_residual, self.currency_id)
        self.payment_residual_adv = abs(residual)
        return {}

    def _get_company_emitter_payment(self):
        res = {}
        for payment_row in self:
            journal_id = payment_row.journal_id
            company_invoice = payment_row.journal_id.company2_id and \
                payment_row.journal_id.company2_id.id or payment_row.company_id and \
                payment_row.company_id.id or False
            payment_row.company_emitter_id = company_invoice
        return res


    def _get_time_zone(self):
        res_users_obj = self.env['res.users']
        userstz = self.env.user.partner_id.tz
        result = 0
        if userstz:
            hours = timezone(userstz)
            fmt = '%Y-%m-%d %H:%M:%S %Z%z'
            now = datetime.now()
            loc_dt = hours.localize(datetime(now.year, now.month,
                                                      now.day, now.hour,
                                                      now.minute, now.second))
            timezone_loc = (loc_dt.strftime(fmt))
            diff_timezone_original = timezone_loc[-5:-2]
            timezone_original = int(diff_timezone_original)
            str_datetime = str(datetime.now(pytz.timezone(userstz)))
            str_datetime = str_datetime[-6:-3]
            timezone_present = int(str_datetime) * -1
            result = timezone_original + ((
                timezone_present + timezone_original) * -1)
        return result

    def _assigned_datetime(self):
        res = {}

        user_hour = self._get_time_zone()
        time_invoice = datetime.utcnow().time()
        today = fields.Date.context_today(self)
        date_invoice = today
        dt_invoice = datetime.combine(date_invoice, time_invoice).strftime('%Y-%m-%d %H:%M:%S')
        return dt_invoice

    @api.depends('reconciled_invoice_ids','state', 'moves_reconcile_cfdi_ids')
    def _get_sign_voucher(self):
        res = {}
        payment_obj = self.env['account.payment']
        attachment_obj = self.env['ir.attachment']
        for payment_row in self:
            sign_voucher = True
            if not payment_row.reconciled_invoice_ids and not payment_row.moves_reconcile_cfdi_ids:
                sign_voucher = False
            else:
                for inv_row in payment_row.reconciled_invoice_ids:
                    if inv_row.met_pago_id.name != 'PPD':
                        sign_voucher = False
                        break
            payment_row.sign_33 = sign_voucher
        return res

    def _get_moves_reconcile_cfdi_ids(self):
        for payment_row in self:
            move_line_rows = self.env['account.move.line']
            for aml in payment_row.move_id.line_ids.filtered(lambda x: x.account_id.reconcile):
                for partial_reconcilie_row in aml.matched_debit_ids:
                    if not partial_reconcilie_row.debit_move_id.move_id and partial_reconcilie_row.debit_move_id.move_id.uuid:
                        move_line_rows |= partial_reconcilie_row.debit_move_id
            payment_row.moves_reconcile_cfdi_ids = move_line_rows.ids
        return {}

    payment_datetime = fields.Datetime('Fecha y hora del pago', copy=False, default=_assigned_datetime)
    payment_sign_datetime = fields.Datetime('Fecha y hora de timbrado', readonly=True, copy=False)
    payment_sign_datetime_tz = fields.Datetime('Fecha y hora de timbrado con TZ', readonly=True, copy=False)
    partner_bank_id = fields.Many2one('res.partner.bank', 'Cuenta del cliente', domain="[('partner_id','=', partner_id)]", copy=False)
    bank = fields.Boolean('bancarizado', copy=False)
    required_bank_account = fields.Boolean('Requiere bancarizado', copy=False)
    sign_33 = fields.Boolean('Puede ser timbrado', compute="_get_sign_voucher", store=True, copy=False, help="Un pago puede ser timbrado si el total del pago ya fue consumido en una o mas facturas y todas estas tienen como forma de pago PPD.")
    notes = fields.Text('Notas')
    moves_reconcile_cfdi_ids = fields.Many2many('account.move.line', string='Polizas pagadas', compute="_get_moves_reconcile_cfdi_ids", readonly=True)
    inv_replace_id = fields.Many2one('account.move', 'Factura a la que pagaban y que sera sustituida', copy=False)
    cfdi_folio_fiscal = fields.Char('Folio fiscal UUID', size=256, help="Es el folio fiscal (UUID) que el SAT otorga al realizar el timbrado", copy=False)
    cfdi_fecha_cancelacion = fields.Datetime('Fecha cancelación', copy=False)
    cfdi_cadena_original = fields.Text('Cadena original', copy=False)
    cfdi_version = fields.Selection([('3.2','XML - 3.2'),('3.3', 'XML - 3.3'), ('4.0', 'XML - 4.0')], 'Versión de factura', readonly=True, copy=False)
    forma_pago_id = fields.Many2one('res.forma.pago', 'Forma de pago', copy=False)
    payment_datetime_advanced = fields.Datetime('Fecha y hora',default=fields.Datetime.now)
    payment_done = fields.Boolean('Pago Finalizado', compute='_get_payment_done')
    payment_residual_adv = fields.Float('Anticipo sin aplicar', compute="_get_payment_residual_adv")
    company_emitter_id = fields.Many2one('res.company',string='Emisor', compute='_get_company_emitter_payment')
    sign = fields.Boolean('Timbrado', copy=False, help="Indica si esta pago ya fué timbrado")
    factoring_id = fields.Many2one('res.partner', 'Factoraje', copy=False,help='Si este pago lo realizó alguna institución a nombre del cliente elijala aquí para que aparezca en el timbrado.')
    uuid_ids = fields.One2many('account.payment.cfdi.rel.replace', 'payment_id', 'UUIDs relacionados',help="Los Folios fiscales puestos aqui se agregaran en el XML de anticipo con relacion 04 Sustitucion de Anticipo.")
    reason_cancel_uuid = fields.Selection([
        ('01', '01-Comprobante emitido con errores con relación'),
        ('02','02-Comprobante emitido con errores sin relación'),
        ('03','03-No se llevo acabo la operación'),
        ('04','04-Operacion nominativa relacionada en una factura global')],
         u'Motivo de cancelación', copy=True, help="Expresa el motivo por el cual se cancela el documento.")
    inv_cancel_rel_id = fields.Many2one('account.payment', 'Facura que sustituye', domain="[('payment_type', '=', 'inbound'),('sign','=', True),('partner_type','=', 'customer')]")
    uuid_cancel_rel = fields.Char('Folio fiscal que sustituye al cancelado.')
    status_cfdi = fields.Text('Estatus CFDI')
    round_tax_cfdi = fields.Boolean('Redondear cálculo de impuestos CFDI',default=True)
    exdoo_payment_xml_attachment_id = fields.Many2one('ir.attachment', 'Pago XML Timbrado', copy=False)

    def action_get_status_xml(self):
        msg = ''
        folio_cancel = ''
        uuids = ''
        values={}
        status = False
        payment = self
        resultado = {}
        if payment.cfdi_folio_fiscal:
            attach_row = False
            attach_rows = self.env['ir.attachment'].search([('res_id','=',payment.id),('res_model','=','account.payment')])
            for attach in attach_rows:
                ext = attach.name.split('.')[-1].lower()
                if 'xml' == ext and not attach.name.count('Acuse_Cancelacion') and attach.name.count(payment.name):
                    attach_row = attach
                    break
            if not attach_row:
                raise UserError (_('Error !\n\nEl Pago/Anticipo no tiene xml adjunto!'))
            else:
                attachment = attach_row
                rfc_pac=xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@RfcProvCertif', '')
                total=xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('@Total', '0.0')
            if not payment.company_emitter_id.demo:
                taxpayer_id = payment.company_emitter_id.partner_id.vat
                rfc_emisor = payment.company_emitter_id.partner_id.vat
            else:
                taxpayer_id = 'IIA040805DZ4'
                rfc_emisor = 'IIA040805DZ4'
            uuid = payment.cfdi_folio_fiscal
            # Obtenemos el estatus
            values = {'rfc': taxpayer_id, 'data':{'demo': payment.company_emitter_id.demo, 'taxpayer_id': taxpayer_id, 'uuid': uuid, 'rtaxpayer_id': payment.partner_id.vat, 'total': total, 'rfc_pac': rfc_pac} }
            headers = {
                'Content-Type': "application/json"
            }
            result = requests.post(URL_service+":"+PORT+"/get_status_cfdi", json = values, headers=headers)
            result = json.loads(result.text)
            # Obtenemos los valores correctos
            if not payment.company_emitter_id.demo:
                if result.get('status', '') == 'ERROR':
                    resultado = {'state': result.get('status', ''), 'code_status': result.get('msg', ''), 'estatus_cancelable': '', 'status_cancel': ''}
                else:
                    resultado = {'state': result.get('estado', ''), 'code_status': result.get('codigo_estatus', ''), 'estatus_cancelable': result.get('es_cancelable', ''), 'status_cancel': result.get('estado_cancel', '')}
            else:
                resultado = result
                
        return resultado

    def action_status_xml(self):
        self.ensure_one()
        result = self.action_get_status_xml()
        status = "Estado de factura en el SAT: %s \nCodigo: %s \nCancelable: %s \nEstado de cancelacion: %s"%(result.get('state',' '),result.get('code_status',' '),result.get('estatus_cancelable',' '),result.get('status_cancel',' '))
        self.write({'status_cfdi': status})
        return True

    @api.onchange('inv_cancel_rel_id')
    def onchange_inv_cancel_rel_id(self):
        if self.inv_cancel_rel_id and self.inv_cancel_rel_id.cfdi_folio_fiscal:
            self.uuid_cancel_rel = self.inv_cancel_rel_id.cfdi_folio_fiscal
        else:
            self.uuid_cancel_rel = ""
        return {}

    def action_cancel_payment(self):
        self.action_draft()
        self.action_cancel()
        return True

    def action_post(self):
        for payment_row in self:
            if payment_row._fields.get('expense_sheet_id'):
                if not payment_row.expense_sheet_id:
                    payment_row._synchronize_to_moves(['destination_account_id'])
            if payment_row.amount <= 0.0:
                raise UserError(_('Error!\n\nNo se puede confirmar un pago con importe menor o igual a cero !'))
            # Si se crea un pago por una transaccion se crea el pago sin la cuenta de anticipo
            if payment_row.payment_transaction_id and payment_row.partner_type == 'customer':
                payment_row.destination_account_id = payment_row.partner_id.property_account_receivable_id.id
        return super(AccountPayment, self).action_post()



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
        return name

    def cancel_xml(self):
        attach_obj = self.env['ir.attachment']
        res = False
        msg = ''
        folio_cancel = ''
        uuids = []
        status = False
        for payment in self:
            values = {}
            if payment.sign:
                # Se valida si estamos trabajando en modo demo
                rfc_emisor = payment.company_emitter_id.partner_id.vat
                if payment.company_emitter_id.demo:
                    values = {'demo':True,'context':self.env.context}
                    # taxpayer_id = payment.company_emitter_id.partner_id.vat
                    taxpayer_id = 'IIA040805DZ4'
                else:
                    taxpayer_id = payment.company_emitter_id.partner_id.vat
                    certificate_id = payment.company_emitter_id.get_certificate_date()
                    if certificate_id:
                        cer_no_pem = certificate_id.certificate_file_pem
                        key_no_pem = base64.decodebytes(certificate_id.certificate_key_file_pem)
                        pass_cer = certificate_id.certificate_password
                        # Para poder cancelar con SMARTWEB
                        cer64 = base64.encodebytes(certificate_id.certificate_file).decode("utf-8")
                        key64 = base64.encodebytes(certificate_id.certificate_key_file).decode("utf-8")
                        values={'cer_no_pem':cer_no_pem.decode("utf-8"),'key_no_pem':key_no_pem.decode("utf-8"), 'pass_cer': pass_cer,'cer64': cer64,'key64':key64}
                    else:
                        raise UserError(_('Error !\n\nNo tienes definido certificado para esta compañia !'))
                #
                values.update({'customer_exdoo': True})
                folio_cancel = payment.cfdi_folio_fiscal

                values['taxpayer_id'] = taxpayer_id
                values['uuid'] = payment.cfdi_folio_fiscal
                values['reason'] = payment.reason_cancel_uuid
                values['uuid_rel'] = payment.uuid_cancel_rel
                attach_row = False
                attach_rows = attach_obj.search([('res_id','=',payment.id),('res_model','=','account.payment')])
                for attach in attach_rows:
                        ext = attach.name.split('.')[-1].lower()
                        if 'xml' == ext:
                            attach_row = attach
                            break
                xml64 = ''
                if not attach_row:
                    raise UserError (_('Error !\n\nEl pago no tiene xml adjunto!'))
                else:
                    attachment = attach_row
                    try:
                        rfc_pac = xmltodict.parse(base64.decodebytes(attachment.datas)).get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@RfcProvCertif', '')
                    except:
                        raise UserError (_('Error !\n\nEl Archivo XML %s no tiene el formato correcto!'%(attachment.name,)))
                    values['rfc_pac'] = rfc_pac
                    
                    xml64 = base64.encodebytes(attachment.datas).decode("utf-8")

                headers = {
                    'Content-Type': "application/json"
                }
                vals = {'rfc': rfc_emisor, 'data': values,'xml': xml64}
                result = requests.post(URL_service+":"+PORT+"/cancel_sign", json = vals, headers=headers)
                resultado = json.loads(result.text)

                time.sleep(1)
                if resultado.get('incidencia',False):
                    raise UserError(_('Error !\n\n' + resultado.get('incidencia','')))
                else:
                    payment.write({'cfdi_fecha_cancelacion': time.strftime('%Y-%m-%d %H:%M:%S')})

                if resultado.get('acuse_cancel',False):
                    self.env['ir.attachment'].create({
                        'name': 'Acuse_Cancelacion_' + payment.name +'.xml',
                        'res_name':  'Acuse_Cancelacion_' + payment.name +'.xml',
                        'datas': base64.encodebytes(resultado.get('acuse_cancel','').encode()),
                        'res_model': 'account.payment',
                        'res_id': payment.id
                    })
                    report = self.env.ref('exdoo_l10n_mx.exdoo_l10n_mx_payment_cancellation_action')

                    result, format = report._render_qweb_pdf(res_ids = [payment.id],report_ref = 'exdoo_l10n_mx.payment_cancellation_pdf')
                    pdf_base64 = base64.b64encode(result)

                    attachment = self.env['ir.attachment'].create({
                        'name': f'Acuse_Cancelacion_{payment.name}.pdf',
                        'res_name': f'Acuse_Cancelacion_{payment.name}.pdf',
                        'datas': pdf_base64,
                        'res_model': 'account.payment',
                        'res_id': payment.id,
                        'mimetype': 'application/pdf',
                    })

                    
                  
                
        return True
    def get_data_cancellation(self):
        for payment in self:
            # Buscar archivos adjuntos relacionados con el pago
            attach_obj = self.env['ir.attachment']
            attach_row = attach_obj.search([('res_id', '=', payment.id), ('res_model', '=', 'account.payment')])
            for attach in attach_row:
                ext = attach.name.split('.')[-1].lower()
                if ext == 'xml':  # Verificar si es un archivo XML
                    try:
                        decoded_data = base64.decodebytes(attach.datas)
                        dict_data = xmltodict.parse(decoded_data)
                        comprobante = dict_data.get('cfdi:Comprobante', None)
                        if comprobante:
                            attach_row = attach
                            break
                    except Exception as e:
                        return []
            if not attach_row:
                return []
            try:
                timbre_fiscal = dict_data.get('cfdi:Comprobante', {}).get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {})
                sello_sat = timbre_fiscal.get('@SelloSAT', '')
            except:
                return []

            data = {
                'rfc_emisor': payment.company_id.partner_id.vat,
                'rfc_receptor': payment.partner_id.vat if not payment.factoring_id else payment.factoring_id.vat,
                'uuid': payment.cfdi_folio_fiscal,
                'folio_fiscal': payment.cfdi_folio_fiscal,
                'sello_sat': sello_sat
            }
            status_data = payment.action_get_status_xml()
            data['status_cfdi'] = status_data.get('state',' ')
            data['status_cancel'] = status_data.get('status_cancel',' ')
            return data

    def action_cancel(self):
        res = False
        inv_rows = self.env['account.move']

        for payment_row in self:
            if payment_row.sign and not payment_row.reason_cancel_uuid:
                raise UserError (_(u'Primero debes seleccionar un motivo de cancelación. Esto es un campo requerido por el SAT a partir del 01 de Enero del 2022.'))
        res=super(AccountPayment, self).action_cancel()
        if inv_rows:
            inv_rows.write({'reason_cancel_uuid': '03'})
            inv_rows.action_invoice_xml_cancel()
        self.cancel_xml()
        if res:
            return res
        return True

    def _get_datetime_with_user_tz(self, datetime_invoice=False):
        datetime_inv_tz = False
        if datetime_invoice:
            hours_tz = int(self.company_id.time_zone)
            datetime_inv_tz = (datetime_invoice - timedelta(hours=hours_tz)).strftime('%Y-%m-%d %H:%M:%S')
        return datetime_inv_tz

    @api.onchange('journal_id')
    def onchange_journal_forma_pago(self):
        if not self.journal_id:
            self.forma_pago_id = False
            return False
        if self.journal_id.forma_pago_id:
            self.forma_pago_id = self.journal_id.forma_pago_id.id
        else:
            self.forma_pago_id = False
        return {}

    @api.onchange('payment_datetime')
    def onchange_payment_datetime(self):
        if not self.payment_datetime:
            self.date = False
        tz = self._get_time_zone()
        voucher_datetime = self.payment_datetime
        date_v = voucher_datetime + timedelta(hours=tz)
        if date_v:
            self.date = date_v.date()
        return {}

    @api.onchange('forma_pago_id')
    def onchange_forma_pago_id(self):
        if not self.forma_pago_id:
            self.bank = False
            self.required_bank_account = False
            return {}
        if self.forma_pago_id.required_bank_account:
            self.bank = True
            self.required_bank_account = True
        elif self.forma_pago_id.bancarizado:
            self.bank = True
            self.required_bank_account = False
        else:
            self.bank = False
            self.required_bank_account = False
        return {}

    def get_payment_amount(self):
        for payment in self:
            domain = [('move_id','=',payment.move_id.id),('partner_id', '=', self.env['res.partner']._find_accounting_partner(payment.partner_id).id), ('amount_residual', '!=', 0.0),('credit', '>', 0), ('debit', '=', 0)]
            line_row = self.env['account.move.line'].search(domain, limit=1)
            if abs(line_row.amount_residual) > 0 :
                raise UserError(_('Error !\n\nPrimero debe consumir todo el pago realizado aun falta $ %s de este pago.'%(abs(line_row.amount_residual),)))
        return True

    def payment_pdf_attach(self):
        self.ensure_one()
        Template_obj = self.env['account.payment']
        dummy, report_id = self.env['ir.model.data'].get_object_reference('exdoo_l10n_mx', 'custom_voucher_pdf')
        report = self.env[dummy].browse(report_id)
        report_service = report.report_name
        if report.report_type in ['qweb-html', 'qweb-pdf']:
            pdf = self.env.ref('exdoo_l10n_mx.custom_voucher_pdf').sudo()._render_qweb_pdf([self.id])[0]
        return True

    def action_payment_sent_now(self):
        self.ensure_one()
        template = self.env.ref('exdoo_l10n_mx.email_template_edi_payment', False)
        template.with_context(active_id=self.id,active_model='account.payment').send_mail(self.id)
        return True

    def get_percent_pay_vs_invoice(self, amount_original, amount,):
        return amount_original != 0 and float(amount) / float(
            amount_original) or 1.0

    def float_truncate(self, number, digits_number=2):
        
        if self.round_tax_cfdi:
            number_return = float_round(number, precision_digits=digits_number)
            # # Truncamos a 3 decimales
            # # number = round(number,3)
            # number_str = str(number)
            # number_split = number_str.split('.')
            # if len(number_split) > 1:
            #     if len(number_split[1]) >= 3:
            #         digits_num = number_split[1][0] + number_split[1][1] + number_split[1][2]
            #         number = float(number_split[0] + '.' +digits_num)
            #     else:
            #         number = float(number_str)
            # number_return = str(number)
            # number_str = str(number)
            # number_split = number_str.split('.')
            # if len(number_split) > 1:
            #     if len(number_split[1]) >= digits_number:
            #         if len(number_split[1]) >= digits_number +1:
            #             if int(number_split[1][2]) >= 6:
            #                 number_return = round(number,2)
            #             elif int(number_split[1][2]) == 5:
            #                 number_return = round(number+.001,2)
            #                 # number_return = round(number,2)
            #             else:
            #                 digits_num = number_split[1][0] + number_split[1][1]
            #                 number_return = number_split[0] + '.' +digits_num
            #         else:
            #             digits_num = number_split[1][0] + number_split[1][1]
            #             number_return = number_split[0] + '.' +digits_num
            #     else:
            #         number_return = number_str
        else:
            number_return = str(number)
            number_str = str(number)
            number_split = number_str.split('.')
            if len(number_split) > 1:
                if len(number_split[1]) >= digits_number:
                    digits_num = number_split[1][0] + number_split[1][1]
                    number_return = number_split[0] + '.' +digits_num
                else:
                    number_return = number_str
        return float(number_return)

    def get_amount_payment_tax(self, payment_data, invoice, tax_group, equi_rate = 1):
        # Metodo para obtener los impuestos pagados en moneda de la factura y sumando todos los montos en moneda del pago
        # base_mxn: base del en moneda del pago
        # amount_mxn: impuesto del en moneda del pago
        # base_inv: Base en moneda de la factura evaluada
        # amount_inv: impuesto en moneda de la factura evaluada
        # tax_group: Diccionario con la suma de los impuestos y bases de todas las facturas pagadas
        # tax_dr: Diccionario con los montos base e impuesto pagadas de la factura evaluada - invoice 
        tax_dr = {'ImpuestosDR': {
                    'TrasladosDR': [],
                    'RetencionesDR': [],
                },}
        # Obtenemos el porcentaje pagado 
        inv_amount_total = invoice.amount_total
        amount_payment = float(payment_data.get('ImpPagado'))
        percentage_payment = amount_payment / inv_amount_total
        for tax_vals in invoice._compute_invoice_taxes_by_tax():
            tax_row = self.env['account.tax'].browse(tax_vals[6])
            if not tax_row.code_sat:
                raise UserError(_('Error !\n\nEl impuesto %s no tiene asignado un codigo SAT.'%(tax_row.name,)))
            # Obtenemos lo que se paga de Base y lo que se paga de impuesto en moneda de la Factura
            # amount_tax_inv = abs(tax_vals[1])*percentage_payment
            base_amount_inv = abs(tax_vals[2])*percentage_payment
            # Se trunca los montos por que asi permite timbrar
            # amount_tax_inv = self.float_truncate(amount_tax_inv)
            base_amount_inv = self.float_truncate(base_amount_inv)
            amount_tax_inv = self.float_truncate(base_amount_inv * abs(tax_row.amount/100.0))
            # amount_tax_inv = float(int(amount_tax_inv * (100.0)))/(100.0)
            # base_amount_inv = float(int(base_amount_inv * (100.0)))/(100.0)
            # Calculamos lo que se paga de Base e impuesto en moneda del pago con base a lo que se calculo solo dividiendo por el monto de equivalencia
            # Equivalencia = Monto Pagado en moneda del pago / Monto que se pago en moneda de Factura
            amount_tax = amount_tax_inv/float(equi_rate)
            base_amount = base_amount_inv/float(equi_rate)
            # amount_tax = self.float_truncate(amount_tax)
            # base_amount = self.float_truncate(base_amount)
            if tax_group.get(tax_vals[6]):
                tax_group.get(tax_vals[6]).update({'base_mxn': tax_group.get(tax_vals[6]).get('base_mxn') + base_amount, 'amount_mxn': tax_group.get(tax_vals[6]).get('amount_mxn') + amount_tax, 'base_inv': tax_group.get(tax_vals[6]).get('base_inv') + base_amount_inv, 'amount_inv': tax_group.get(tax_vals[6]).get('amount_inv') + amount_tax_inv})
            else:
                tax_group.update({tax_vals[6]: {'base_mxn': base_amount, 'amount_mxn':amount_tax , 'amount_inv': amount_tax_inv, 'base_inv': base_amount_inv}})
            if tax_row.amount >= 0:
                tax_dr['ImpuestosDR']['TrasladosDR'].append({
                    'ImpuestoDR': tax_row.code_sat,
                    'TasaOCuotaDR': "%.6f" % (abs(tax_row.amount)/100),
                    'TipoFactorDR': 'Tasa',
                    'ImporteDR': "%.2f" % amount_tax_inv,
                    'BaseDR':"%.2f" % base_amount_inv,
                })
            elif tax_row.amount < 0:
                tax_dr['ImpuestosDR']['RetencionesDR'].append({
                    'ImpuestoDR': tax_row.code_sat,
                    'TasaOCuotaDR': "%.6f" % (abs(tax_row.amount)/100),
                    'TipoFactorDR': 'Tasa',
                    'ImporteDR': "%.2f" % amount_tax_inv,
                    'BaseDR':"%.2f" % base_amount_inv,
                })
        return tax_group, tax_dr

    def create_xml(self):
        attach_obj = self.env['ir.attachment']
        type_voucher='P'
        # Validamos que los pagos esten gastados por completo
        self.get_payment_amount()
        for payment in self:
            factoring = False
            pagos = []
            lines = []
            moneda = payment.company_id.currency_id.name
            moneda_mxn = 'MXN'
            tipo_cambio = '1'
            partner_rfc = ''
            partner_name = ''
            if payment.sign:
                continue
            if not payment.sign_33:
                continue
            # Definimos el RFC emisor por si estamos timbrando en modo DEMO
            if payment.company_emitter_id.demo:
                rfc_emisor = 'IIA040805DZ4'
                reg_fiscal = '601'
            else:
                rfc_emisor = payment.company_emitter_id.partner_id.vat
                reg_fiscal = payment.company_emitter_id.partner_id.reg_fis_id.name
            # Es obligatoria la forma de pago
            if not payment.forma_pago_id:
                raise UserError (_('Error !\n\nEl pago no tiene forma de pago fiscal!'))
            moneda = payment.currency_id.name
            if str(moneda) != payment.company_id.currency_id.name:
                tipo_cambio = str(round(1 / payment.currency_id.with_context(date=payment.date).rate,4))
            if str(moneda_mxn) != payment.company_id.currency_id.name and moneda != moneda_mxn:
                currency_mxn_row = self.env['res.currency'].search([('name','=','MXN')],limit=1)
                if currency_mxn_row:
                    tipo_cambio = str(round(currency_mxn_row.with_context(date=payment.date).rate,4))
            # Obtenemos el monto total pagado en moneda de la compañia
            amount_payment_total_mxn = payment.move_id.amount_total_signed
            # Llenamos el dic del pago completo
            if payment.currency_id == payment.company_id.currency_id:
                rate = 1
            else:
                currency_rate = payment.currency_id._get_rates(payment.company_id, payment.date)
                rate = round(1/currency_rate.get(payment.currency_id.id),4)
            tax_group = {}
            invoice_vals_list = []
            payment_residual = payment.amount
            amount_exchange = 0.0
            payment_amount_total = 0.0
            if not payment.move_id:
                raise UserError (_('Error !\n\nEl pago %s no tiene poliza contable!'%(payment.name,)))
            reconciled_invoices_partials_list, exchange_diff_moves = payment.move_id._get_reconciled_invoices_partials()
            if not reconciled_invoices_partials_list:
                continue
            for invoice_partials, amount, invoice_line in reconciled_invoices_partials_list:
                # invoice_partials = reconciled_invoices_partials[0]
                partial = invoice_partials
                # amount =  invoice_partials[1]
                # invoice_line = invoice_partials[2]
                invoice = invoice_line.move_id
                full_reconcile_row = partial.full_reconcile_id
                if invoice.journal_id == payment.company_id.currency_exchange_journal_id:
                    amount_exchange += amount
                    continue
                if invoice.journal_id.type != 'sale':
                    continue
                amount += amount_exchange
                amount_exchange = 0.0
                tax_target = '01'
                count_payments = 1
                # obtenemos si la factura es objeto de impuesto
                for line_row in invoice.invoice_line_ids:
                    if line_row.tax_target == '02':
                        tax_target = '02'
                        break
                # Buscamos el XML de la factura timbrada
                attach_row =False
                attach_rows = attach_obj.search([('res_id','=',invoice.id),('res_model','=','account.move')])\
                    .filtered(lambda att: not att.name.count('Acuse_Cancelacion')) 
                for attach in attach_rows:
                    ext = attach.name.split('.')[-1].lower()
                    if 'xml' == ext:
                        attach_row = attach
                        break
                if not attach_row:
                    raise UserError (_('Error !\n\nLa factura no tiene xml adjunto!'))
                else:
                    # Obtenemos el UUID del XML
                    attachment = attach_row
                    dict_data = dict(xmltodict.parse(base64.decodebytes( attachment.datas)).get('cfdi:Comprobante', {}))
                    IdDocumento = dict_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@UUID', '')
                    if payment.factoring_id:
                        factoring = True
                        partner_rfc = payment.factoring_id.vat
                        partner_name = payment.factoring_id.name
                        partner_zip = payment.factoring_id.zip
                        partner_reg_fis_id = payment.factoring_id.reg_fis_id
                        if not partner_rfc:
                            raise UserError(_('Error !\n\nNo tiene asignado RFC el cliente de factoraje: %s !'%(payment.factoring_id.name,)))
                    if not partner_rfc:
                        partner_rfc = payment.partner_id.vat
                        partner_name = payment.partner_id.name
                        partner_zip = payment.partner_id.zip
                        partner_reg_fis_id = payment.partner_id.reg_fis_id
                    else:
                        if partner_rfc != dict_data.get('cfdi:Receptor',{}).get('@Rfc') and not factoring:
                            raise UserError(_('Error !\n\nSe esta tratando de timbrar un pago con facturas timbradas a diferentes RFC %s y %s !'%(partner_rfc,dict_data.get('cfdi:Receptor',{}).get('@Rfc'))))

                if payment_residual < partial.credit_amount_currency:
                    if payment_residual <= 0.0:
                        payment_amount = partial.credit_amount_currency
                    else:
                        payment_amount = payment_residual
                    payment_residual = 0.0
                else:
                    payment_amount = partial.credit_amount_currency
                    payment_residual = payment_residual - partial.credit_amount_currency
                exchange_rate = invoice.amount_total / abs(invoice.amount_total_signed)
                amount_inv_paid = round(amount * exchange_rate,2)
                invoice_residual = invoice.amount_total
                i = 0
                amont_payment_after = 0.0
                payment_apply = False
                amount_exchange = 0.0
                # Obtenemos datos de pagos anteriores a este pago
                inv_reconciled_invoices_partials = invoice._get_reconciled_invoices_partials()
                if inv_reconciled_invoices_partials:
                    inv_reconciled_invoices_partials = inv_reconciled_invoices_partials[0]
                for inv_invoice_partials in inv_reconciled_invoices_partials:
                    if not inv_invoice_partials:
                        continue
                    inv_partial = inv_invoice_partials[0]
                    payment_amount_inv = inv_invoice_partials[1]
                    move_line = inv_invoice_partials [2]
                    if partial == inv_partial:
                        payment_apply = True
                    if full_reconcile_row == inv_partial.full_reconcile_id and move_line.journal_id == payment.company_id.currency_exchange_journal_id:
                        amount_exchange = payment_amount_inv
                        continue
                    if not payment_apply:
                        count_payments +=1
                        amont_payment_after += payment_amount_inv
                        invoice_residual = round(invoice_residual - payment_amount_inv,2)
                
                invoice_residual = round(invoice_residual,2)
                amount_payment_with_exchange = round(partial.debit_amount_currency + amount_exchange,2)
                if round(amount_payment_with_exchange,2) > invoice_residual:
                    amount_inv_paid = invoice_residual
                else:
                    amount_inv_paid = round(amount_payment_with_exchange,2)
                if invoice.amount_residual < 0.0:
                    amount_residual_after = 0.0
                else:
                    amount_residual_after = invoice.amount_total - amont_payment_after - amount_inv_paid
                    if invoice.amount_residual < 0.0:
                        amount_residual_after = 0.0
                    if amount_residual_after < 0.0:
                        amount_residual_after = 0.0
                amount_unreconciled = amount_residual_after + amount_inv_paid
                if payment.currency_id == invoice.currency_id:
                    equi_rate = 1
                else:
                    equi_rate = round(1/(payment_amount/amount_inv_paid),6)
                payment_amount_total += self.float_truncate(amount_inv_paid/equi_rate)
                pago = {
                    'IdDocumento': IdDocumento,
                    'MonedaDR':invoice.currency_id.name,
                    'MetodoDePagoDR':dict_data.get('@MetodoPago', ''),
                    'ImpSaldoAnt':"%.2f" % (amount_unreconciled),
                    'ImpPagado':"%.2f" % (amount_inv_paid),
                    'ImpSaldoInsoluto': "%.2f" % (amount_residual_after),
                    'NumParcialidad':str(count_payments),
                    'ObjetoImpDR': tax_target,
                    'EquivalenciaDR': round(equi_rate,6),
                    'ImpuestosDR': {},
                }
                # Obtenemos datos generales del pago a la factura
                payment_amount += float(int((amount_inv_paid/equi_rate) * (10**2)))/(10**2)
                # Obtenemos los datos de impuestos
                tax_group, tax_dr = payment.get_amount_payment_tax(pago, invoice, tax_group, equi_rate)
                if tax_dr.get('ImpuestosDR').get('TrasladosDR'):
                    pago.get('ImpuestosDR').update({'TrasladosDR': tax_dr.get('ImpuestosDR').get('TrasladosDR')})
                if tax_dr.get('ImpuestosDR').get('RetencionesDR'):
                    pago.get('ImpuestosDR').update({'RetencionesDR': tax_dr.get('ImpuestosDR').get('RetencionesDR')})
                pagos.append(pago)

            # Obtenemos la fecha de la factura
            date_now = datetime.now()
            payment_datetimetim = self._get_datetime_with_user_tz(date_now)
            payment_datetimetim = time.strftime('%Y-%m-%dT%H:%M:%S',time.strptime(payment_datetimetim, '%Y-%m-%d %H:%M:%S'))
            payment_date = payment.payment_datetime
            payment_datetime = self._get_datetime_with_user_tz(payment_date)
            payment_datetime = time.strftime('%Y-%m-%dT%H:%M:%S',time.strptime(payment_datetime, '%Y-%m-%d %H:%M:%S'))
           
            line_dic={
                'cantidad': 1,
                'descripcion': 'Pago',  # Optional
                'valorUnitario':0,
                'importe': 0,
                'ClaveUnidad':'ACT',
                'ClaveProdServ':'84111506',
                'ObjetoImp': '01',
                }
            lines.append(line_dic)
            acc_number=''
            rfc_bank=''
            # Si el pago no es en efectivo buscamos los datos bancarios del cliente
            if payment.forma_pago_id.required_bank_account:
                if not payment.partner_bank_id:
                    raise UserError(_('Error !\n\nFaltan datos del banco del cliente!'))
                else:
                    # Obtenemos el nuemro de cuenta del cliente
                    acc_number=payment.partner_bank_id.acc_number
                    if len(acc_number) < 10:
                        raise UserError(_('Error !\n\nDigitos de cuenta invalidos!'))
                    rfc_bank=payment.partner_bank_id.bank_bic or False
                    if not rfc_bank:
                        raise UserError(_('Error !\n\nRFC del Banco no definido!'))
            # Obtenemos posicion fiscal de la compañia emisora
            if payment.company_emitter_id._fields.get('fiscal_name',False):
                if payment.company_emitter_id.fiscal_name:
                    name_company= payment.company_emitter_id.fiscal_name
                else:
                    name_company=payment.company_emitter_id.name
            else:
                name_company=payment.company_emitter_id.name
            # Obtenemos el monto total de Pagos
            total_tax = {'MontoTotalPagos': round((payment_amount_total*rate),2)}
            # Obtenemos el monto de impuestos pagados en moneda del pago
            tax_payment = {}
            if tax_group and tax_target == '02':
                tax_payment = {'RetencionesP': [], 'TrasladosP': []}
                currency_rate = payment.currency_id._get_rates(payment.company_id, payment.date)
                for tax_id in tax_group.keys():
                    tax_row = self.env['account.tax'].browse(tax_id)
                    # baseP = payment.company_id.currency_id._convert(tax_group.get(tax_id).get('base_inv'), payment.currency_id, payment.company_id, payment.date)
                    # importeP = payment.company_id.currency_id._convert(tax_group.get(tax_id).get('amount_inv'), payment.currency_id, payment.company_id, payment.date)
                    baseP = self.float_truncate(tax_group.get(tax_id).get('base_mxn'))
                    importeP = self.float_truncate(tax_group.get(tax_id).get('amount_mxn'))
                    # importeP = self.float_truncate(importeP)
                    # baseP = self.float_truncate(baseP)
                    # importeP = float(int(importeP * (10**2)))/(10**2)
                    # baseP = float(int(baseP * (10**2)))/(10**2)
                    if tax_row.amount >= 0.0:
                        tax_val = {
                            'BaseP': baseP,
                            'ImpuestoP': tax_row.code_sat,
                            'TipoFactorP': 'Tasa',
                            'TasaOCuotaP': "%.6f" % (tax_row.amount/100),
                            'ImporteP': importeP,
                        }
                        tax_payment.get('TrasladosP').append(tax_val)
                    else:
                        tax_val = {
                            'ImpuestoP': tax_row.code_sat,
                            'ImporteP': importeP,
                        }
                        tax_payment.get('RetencionesP').append(tax_val)
                    baseP_mxn = self.float_truncate((baseP * rate))
                    importeP_mxn = self.float_truncate((importeP * rate))
                    if tax_row.amount == 16 and tax_row.code_sat == '002':
                        if total_tax.get('TotalTrasladosBaseIVA16'):
                            total_tax.update({'TotalTrasladosBaseIVA16': total_tax.get('TotalTrasladosBaseIVA16') + baseP_mxn, 'TotalTrasladosImpuestoIVA16': self.float_truncate(total_tax.get('TotalTrasladosImpuestoIVA16') + importeP_mxn)})
                        else:
                            total_tax.update({
                                'TotalTrasladosBaseIVA16': baseP_mxn,
                                'TotalTrasladosImpuestoIVA16': importeP_mxn,
                            })
                    elif tax_row.amount == 8 and tax_row.code_sat == '002':
                        if total_tax.get('TotalTrasladosBaseIVA8'):
                            total_tax.update({'TotalTrasladosBaseIVA8': total_tax.get('TotalTrasladosBaseIVA8') + baseP_mxn, 'TotalTrasladosImpuestoIVA8': total_tax.get('TotalTrasladosImpuestoIVA8') + importeP_mxn})
                        else:
                            total_tax.update({
                                'TotalTrasladosBaseIVA8': baseP_mxn,
                                'TotalTrasladosImpuestoIVA8': importeP_mxn,
                            })
                    elif tax_row.amount == 0 and tax_row.code_sat == '002':
                        if total_tax.get('TotalTrasladosBaseIVA0'):
                            total_tax.update({'TotalTrasladosBaseIVA0': total_tax.get('TotalTrasladosBaseIVA0') + baseP_mxn, 'TotalTrasladosImpuestoIVA0': total_tax.get('TotalTrasladosImpuestoIVA0') + importeP_mxn})
                        else:
                            total_tax.update({
                                'TotalTrasladosBaseIVA0': baseP_mxn,
                                'TotalTrasladosImpuestoIVA0': importeP_mxn,
                            })
                    elif tax_row.code_sat == '003' and tax_row.amount <= 0.0:
                        if total_tax.get('TotalRetencionesIEPS'):
                            total_tax.update({'TotalRetencionesIEPS': total_tax.get('TotalRetencionesIEPS') + importeP_mxn})
                        else:
                            total_tax.update({
                                'TotalRetencionesIEPS': importeP_mxn,
                            })
                    elif tax_row.code_sat == '002' and tax_row.amount <= 0.0:
                        if total_tax.get('TotalRetencionesIVA'):
                            total_tax.update({'TotalRetencionesIVA': total_tax.get('TotalRetencionesIVA') + importeP_mxn})
                        else:
                            total_tax.update({
                                'TotalRetencionesIVA': importeP_mxn,
                            })
                    elif tax_row.code_sat == '001':
                        if total_tax.get('TotalRetencionesISR'):
                            total_tax.update({'TotalRetencionesISR': total_tax.get('TotalRetencionesISR') + importeP_mxn})
                        else:
                            total_tax.update({
                                'TotalRetencionesISR': importeP_mxn,
                            })
                if not tax_payment.get('RetencionesP'):
                    tax_payment.pop('RetencionesP')
                if not tax_payment.get('TrasladosP'):
                    tax_payment.pop('TrasladosP')
            data = {
                'Atributos': {
                    'serie': '',
                    'folio': payment.name,
                    'fecha': payment_datetimetim,
                    'fecha_real': payment_datetime,
                    'formaDePago': payment.forma_pago_id.name,
                    'sello': '',
                    'noCertificado': '',
                    'certificado': '',
                    'condicionesDePago': '',
                    'subTotal': 0,
                    'Moneda': 'XXX',
                    'total': 0,
                    'tipoDeComprobante': type_voucher,
                    'LugarExpedicion': payment.company_emitter_id.zip,
                    'Version': '3.3',
                    'Monto':"%.2f" % (payment_amount_total),
                    'acc_number':acc_number,
                    'Exportacion': '01',
                    'rfc_bank':rfc_bank,
                    'MonedaP':moneda,
                    'Totales': total_tax,
                    'TipoCambioP': rate,
                },
                'Emisor': {
                    'rfc': rfc_emisor,
                    'nombre': self.get_name_partner_upper(name_company),
                    'regimenFiscal': reg_fiscal,
                },
                'Receptor': {
                    'rfc': partner_rfc,
                    'nombre': self.get_name_partner_upper(partner_name),  # Optional
                    'UsoCFDI':  'CP01',
                    'DomicilioFiscalReceptor': partner_zip,
                    'RegimenFiscalReceptor': partner_reg_fis_id.name,
                },
                'Conceptos': lines,
                'Pagos':pagos,
                'Impuestos':{},
            }
            if tax_payment:
                data.update({'ImpuestosP':tax_payment})
            if payment.forma_pago_id.required_bank_account:
                data.update({'bank':True})
            else:
                data.update({'bank':False})

            if str(moneda) != 'MXN':
                data['Atributos'].update({'TipoCambioP':tipo_cambio})

            # Se valida si estamos trabajando en modo demo
            if payment.company_emitter_id.demo:
                values={'data':data,'demo':True,'context':self.env.context}
            else:
                # Se buscan los certificados de la compañia
                certificate_obj = self.env['res.company.facturae.certificate']
                company = payment.company_emitter_id
                # certificate_ids = certificate_obj.search([
                #     ('company_id', '=', company.id)], limit=1)
                # certificate_id = certificate_ids and certificate_ids[0] or False
                # certificate_id = certificate_ids
                certificate_id = company.get_certificate_date()
                if certificate_id:
                    cer = certificate_id.certificate_file.decode("utf-8")
                    key = certificate_id.certificate_key_file.decode("utf-8")
                    pass_key = certificate_id.certificate_password
                    cer64 = base64.encodebytes(certificate_id.certificate_file).decode("utf-8")
                    key64 = base64.encodebytes(certificate_id.certificate_key_file).decode("utf-8")
                    values={'data':data,'cer':cer,'key':key,'pass_key':pass_key,'context':self.env.context,'cer64':cer64,'key64':key64}
                else:
                    raise UserError(_('Error !\n\nNo tienes definido certificado para esta compañia !'))
            values.update({'customer_exdoo': True})
            values['voucher'] = True
            headers = {
                'Content-Type': "application/json"
            }
            vals = {'rfc': rfc_emisor, 'data': values}
            if not self.env.context.get('only_xml'):
                try:
                    # result = requests.post(URL_service+":"+PORT+"/sign_invoice", json = vals, headers=headers)
                    result = requests.post(URL_service+":"+PORT+"/sign_invoice_all", json = vals, headers=headers)
                    resultado = json.loads(result.text)
                except Exception as e:
                    raise UserError (_('Error de conexión al servidor de timbrado!1\n\nRevise su conexión a Internet, verifique que su servidor puede acceder a exdoo.mx, si aún tiene problemas escríbanos un correo a: info@exdoo.mx.\n\n'+str(e)))
            else:
                try:
                    # Se obtiene el XML sin timbrar
                    result = requests.post(URL_service+":"+PORT+"/get_xml", json = vals, headers=headers)
                    resultado = json.loads(result.text)
                except Exception as e:
                    raise UserError (_('Error de conexión al servidor de timbrado\n\nRevise su conexión a Internet, verifique que su servidor puede acceder a exdoo.mx, si aún tiene problemas escríbanos un correo a: info@exdoo.mx.\n\n'+str(e)))
                cfdi_xml = resultado.get('xml','')
                cfdi_xml = cfdi_xml.encode('utf-8')
                # cfdi_xml = resultado.get('xml','').encode('ascii', 'xmlcharrefreplace') or ''
                fname = rfc_emisor + '_' + str(payment.name) +  '_test.xml' or ''
                attach_xml_rows = attach_obj.search([('res_model','=', 'account.payment'),('res_id', '=', payment.id),('name','=',fname)])
                if attach_xml_rows:
                    attach_xml_rows.with_context(cancel_total=True).unlink()
                attach_obj.with_context({}).create({
                    'name': fname,
                    'res_name': fname,
                    'datas': base64.encodebytes(cfdi_xml),
                    'res_model': 'account.payment',
                    'res_id': payment.id,
                    'type': 'binary',
                })
                return True

            if resultado.get('incidencia',False):
                raise UserError(_('Error !\n\n' + resultado.get('incidencia','')))
            # Obtenemos datos de las respuesta del servidor
            payment_attch_row = False
            if not resultado.get('incidencia',False):
                folio_fiscal = resultado.get('uuid', '')
                original_string = self._create_original_str(resultado)
                cfdi_xml = resultado.get('xml','').encode(
                    'ascii', 'xmlcharrefreplace') or ''
                #Eliminamos el archivo de test si existe 
                fname_test = rfc_emisor + '_' + str(payment.name) +  '_test.xml' or ''
                attach_xml_rows = attach_obj.search([('res_model','=', 'account.payment'),('res_id', '=', payment.id),('name','=',fname_test)])
                if attach_xml_rows:
                    attach_xml_rows.with_context(cancel_total=True).unlink()
                fname = rfc_emisor + '_' + payment.name +  '.xml' or ''
                payment_attch_row = attach_obj.with_context({}).create({
                    'name': fname,
                    'datas': base64.encodebytes(cfdi_xml),
                    'res_name': fname,
                    'res_model': 'account.payment',
                    'res_id': payment.id,
                })
                original_string = self._create_original_str(resultado)
                if resultado.get('cfdi_fecha_timbrado',False):
                    date_sign = resultado.get('cfdi_fecha_timbrado',False)
                    payment_datetime = date_sign.replace('T',' ')
                    date_sign_datetime = datetime.strptime(payment_datetime, '%Y-%m-%d %H:%M:%S')
                    date_now = date_sign_datetime + timedelta(hours=6)
                payment.write({'sign':True,'cfdi_cadena_original':original_string,'cfdi_folio_fiscal':folio_fiscal, 'payment_sign_datetime_tz':payment_datetime, 'payment_sign_datetime': date_now , 'exdoo_payment_xml_attachment_id': payment_attch_row.id})

        datas = {
            'ids': [self.id]
        }
        try:
            self.payment_pdf_attach()
        except:
            pass
        return self.action_view_payment()

    def action_view_payment(self):
        payments = self
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_account_payments")
       
        form_view = [(self.env.ref('account.view_account_payment_form').id, 'form')]
        if 'views' in action:
            action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
        else:
            action['views'] = form_view
        action['res_id'] = payments.id
        context = {
            'default_move_type': 'out_invoice',
        }
        action['context'] = context
        return action

    def action_payment_sent(self):
        self.ensure_one()
        fname = self.company_emitter_id.partner_id.vat + '_' + self.name
        fname_demo = self.company_emitter_id.partner_id.vat + '_' + self.name
        attach_rows = self.env['ir.attachment'].search([('res_id','=',self.id), ('res_model','=','account.payment'),('name','like',fname)])
        attach_xml_ids = []
        for atta in attach_rows:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext:
                attach_xml_ids.append(atta.id)
            elif 'pdf' == ext:
                attach_xml_ids.append(atta.id)
        template = self.env.ref('account.mail_template_data_payment_receipt')
        # template = self.env.ref('exdoo_l10n_mx.email_template_edi_payment')
        compose_form = self.env.ref('mail.email_compose_message_wizard_form', False)
        ctx = dict(
            default_model='account.payment',
            default_res_ids=self.ids,
            default_use_template=bool(template),
            default_template_id=template and template.id or False,
            default_composition_mode='comment',
            default_partner_ids = [self.partner_id.id],
            default_attachment_ids= attach_xml_ids,
        )
        return {
            'name': _('Email'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mail.compose.message',
            'views': [(compose_form.id, 'form')],
            'view_id': compose_form.id,
            'target': 'new',
            'context': ctx,
        }

    def _create_original_str(self,result):
        cfdi_folio_fiscal = result.get('udid', '')
        cfdi_fecha_timbrado = result.get('cfdi_fecha_timbrado', '')
        sello = result.get('satseal', '')
        cfdi_no_certificado = result.get('cfdi_no_certificado', '')
        original_string = '||1.0|' + cfdi_folio_fiscal + '|' + str(
            cfdi_fecha_timbrado) + '|' + sello + '|' \
            + cfdi_no_certificado + '||'
        return original_string


class ResBank(models.Model):
    _inherit = 'res.bank'

    _unique_bic_unique = models.Constraint(
        'UNIQUE (bic)',
        'El RFC debe ser unico.',
    )

class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _get_time_zone(self):
        res_users_obj = self.env['res.users']
        userstz = self.env.user.partner_id.tz
        result = 0
        if userstz:
            hours = timezone(userstz)
            fmt = '%Y-%m-%d %H:%M:%S %Z%z'
            now = datetime.now()
            loc_dt = hours.localize(datetime(now.year, now.month,
                                                      now.day, now.hour,
                                                      now.minute, now.second))
            timezone_loc = (loc_dt.strftime(fmt))
            diff_timezone_original = timezone_loc[-5:-2]
            timezone_original = int(diff_timezone_original)
            str_datetime = str(datetime.now(pytz.timezone(userstz)))
            str_datetime = str_datetime[-6:-3]
            timezone_present = int(str_datetime) * -1
            result = timezone_original + ((
                timezone_present + timezone_original) * -1)
        return result

    def _assigned_datetime(self):
        res = {}
        user_hour = self._get_time_zone()
        time_invoice = datetime.utcnow().time()
        today = fields.Date.context_today(self)
        date_invoice = today
        dt_invoice = datetime.combine(date_invoice, time_invoice).strftime('%Y-%m-%d %H:%M:%S')
        return dt_invoice

    forma_pago_id = fields.Many2one('res.forma.pago', 'Forma de pago', copy=False)
    partner_bank_id = fields.Many2one('res.partner.bank', 'Cuenta del cliente', domain="[('partner_id','=', partner_id)]", copy=False)
    bank = fields.Boolean('bancarizado', copy=False)
    required_bank_account = fields.Boolean('bancarizado requerido', copy=False)
    payment_datetime = fields.Datetime('Fecha del pago', copy=False, default=_assigned_datetime)
    factoring_id = fields.Many2one('res.partner', 'Factoraje', copy=False,help='Si este pago lo realizó alguna institución a nombre del cliente elijala aquí para que aparezca en el timbrado.')

    @api.model
    def default_get(self, fields_list):
        rec = super(AccountPaymentRegister, self).default_get(fields_list)
        lines = False
        if self.env.context.get('active_model') == 'account.move':
            lines = self.env['account.move'].browse(self.env.context.get('active_ids', [])).line_ids
        elif self.env.context.get('active_model') == 'account.move.line':
            lines = self.env['account.move.line'].browse(self.env.context.get('active_ids', []))
        if lines:
            for line_row in lines:
                if not line_row.move_id.filtered(lambda i: i.journal_id.type_acce == 'inv'):
                    return rec
                factoring = line_row.move_id.factoring_id
                rec['factoring_id'] = line_row.move_id.factoring_id and line_row.move_id.factoring_id.id or False
        return rec

    @api.onchange('payment_datetime')
    def onchange_payment_datetime(self):
        if not self.payment_datetime:
            self.payment_date = False
        tz = self._get_time_zone()
        voucher_datetime = self.payment_datetime
        date_v = voucher_datetime + timedelta(hours=tz)
        if date_v:
            self.payment_date = date_v.date()
        return {}


    @api.onchange('journal_id')
    def onchange_journal_forma_pago(self):
        if not self.journal_id:
            self.forma_pago_id = False
            return False
        if self.journal_id.forma_pago_id:
            self.forma_pago_id = self.journal_id.forma_pago_id.id
        else:
            self.forma_pago_id = False
        return {}

    @api.onchange('forma_pago_id')
    def onchange_forma_pago_id(self):
        if not self.forma_pago_id:
            self.bank = False
            self.required_bank_account = False
            return {}
        if self.forma_pago_id.required_bank_account:
            self.bank = True
            self.required_bank_account = True
        elif self.forma_pago_id.bancarizado:
            self.bank = True
            self.required_bank_account = False
        else:
            self.bank = False
            self.required_bank_account = False
        return {}

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super(AccountPaymentRegister, self)._create_payment_vals_from_wizard(batch_result)
        vals.update({
            'forma_pago_id': self.forma_pago_id and self.forma_pago_id.id or False,
            'partner_bank_id': self.partner_bank_id and self.partner_bank_id.id or False,
            'bank': self.bank, 'required_bank_account':self.required_bank_account,
            'payment_datetime': self.payment_datetime,
            'factoring_id': self.factoring_id and self.factoring_id.id or False,
        })
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super(AccountPaymentRegister, self)._create_payment_vals_from_batch(batch_result)
        vals.update({
            'forma_pago_id': self.forma_pago_id and self.forma_pago_id.id or False,
            'partner_bank_id': self.partner_bank_id and self.partner_bank_id.id or False,
            'bank': self.bank, 'required_bank_account':self.required_bank_account,
            'payment_datetime': self.payment_datetime,
            'factoring_id': self.factoring_id and self.factoring_id.id or False,
        })       
        return vals

