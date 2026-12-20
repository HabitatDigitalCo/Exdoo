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
from datetime import datetime,date
import base64
import tempfile
import os
from collections import OrderedDict
try:
    from qrcode import QRCode, ERROR_CORRECT_L
except ImportError:
    _logger.debug('Can not import qrcode.')
try:
    import xmltodict
except ImportError:
    _logger.debug('Can not import xmltodict.')

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def get_rfc(self):
        rfc = ""
        if self.company_emitter_id.vat:
            rfc = self.company_emitter_id.vat
        return rfc

    def get_dic(self):
        payment_obj = self.env['account.payment']
        payment_rows = self
        attach_obj = self.env['ir.attachment']
        attach_row = attach_obj.search([('res_id','=',payment_rows.id),('res_model','=','account.payment')])
        dic = {}
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext:
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {}))
                dic=dict_data
                break
        return dic

    def get_dic_data(self):
        attach_obj = self.env['ir.attachment']
        attach_row = attach_obj.search([('res_id','=',self.id),('res_model','=','account.payment')])
        dict_data = {}
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext and not atta.name.count('Acuse_Cancelacion'):
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {}))
                break
        return dict_data

    def get_amount_report(self):
        return self.amount

    def get_name_partner(self, dic_data):
        if self.factoring_id:
            return self.factoring_id.name
        else:
            return dic_data.get('cfdi:Receptor',{}).get('@Nombre',' ')

    def get_rfc_partner(self ,dic_data):
        if self.factoring_id:
            return self.factoring_id.vat
        else:
            return dic_data.get('cfdi:Receptor',{}).get('@Rfc',' ')

    def get_date_sign(self, dic_data):
        date_sign=dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@FechaTimbrado', '')
        return date_sign or " "

    def get_uuid(self, dic_data):
        uuid=dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@UUID', ' ')
        return uuid or " "

    def get_cer(self, dic_data):
        certificate=dic_data.get('@NoCertificado', ' ')
        return certificate or " "

    def get_cfdi_cer(self, dic_data):
        certificate_sat=dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@NoCertificadoSAT', ' ')
        return certificate_sat or " "

    def get_cfdi_sello(self, dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello=dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloSAT', ' ')
        return cfdi_sello or " "

    def get_cfdi_folio(self, dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello=dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloCFD', ' ')
        return cfdi_sello or " "

    def get_cfdi_rate(self, dic_data):
        # Obtenemos la fila del attachment
        currecny_rate=dic_data.get('cfdi:Complemento', {}).get('pago20:Pagos', {}).get('pago20:Pago',{}).get('@TipoCambioP', 1)
        return currecny_rate or 1

    def get_xml_data(self):
        data = {}
        dic_data = self.get_dic_data()
        data.update({
            'name_partner': self.get_name_partner(dic_data),
            'rfc_partner': self.get_rfc_partner(dic_data),
            'date_sign': self.get_date_sign(dic_data),
            'uuid': self.get_uuid(dic_data),
            'cer': self.get_cer(dic_data),
            'cfdi_cer': self.get_cfdi_cer(dic_data),
            'cfdi_sello': self.get_cfdi_sello(dic_data),
            'cfdi_folio': self.get_cfdi_folio(dic_data),
            'currency_rate': self.get_cfdi_rate(dic_data),
        })
        return data

    def get_payment_lines(self):
        lines=[]
        dic = self.get_dic()
        if dic:
            xml_version = dic.get('@Version','')
            if xml_version == '3.3':
                xml_payments = dic.get('cfdi:Complemento', {}).get('pago10:Pagos',{}).get('pago10:Pago',{}).get('pago10:DoctoRelacionado',{})
            if xml_version == '4.0':
                xml_payments = dic.get('cfdi:Complemento', {}).get('pago20:Pagos',{}).get('pago20:Pago',{}).get('pago20:DoctoRelacionado',{})
            if not isinstance(xml_payments, (list,)):
                xml_payments = [xml_payments]
            for payment_line in xml_payments:
                line = []
                uuid = payment_line.get('@IdDocumento','')
                inv_row = self.env['account.move'].search([('move_type','=','out_invoice'),('cfdi_folio_fiscal','=',uuid)],limit=1)
                if not inv_row:
                    inv_row = self.env['account.move'].search([('move_type','=','out_invoice'),('cfdi_folio_fiscal','=',uuid.upper())],limit=1)
                if inv_row:
                    line.append(inv_row.name)
                    line.append(uuid)
                    line.append(inv_row.invoice_date)
                    line.append(inv_row.invoice_date_due)
                    line.append(str(inv_row.amount_total)+ ' %s'% inv_row.currency_id.symbol)
                    line.append(payment_line.get("@ImpSaldoAnt",'')+ ' %s'% inv_row.currency_id.symbol)
                    line.append(payment_line.get("@ImpSaldoInsoluto",'')+ ' %s'% inv_row.currency_id.symbol)
                    line.append(payment_line.get("@ImpPagado",'')+ ' %s'% inv_row.currency_id.symbol)
                    lines.append(line)
                else:
                    move_row = self.env['account.move'].search([('cfdi_folio_fiscal','=',uuid),('move_type','=','entry')],limit=1)
                    if move_row:
                        move_line_row = move_row.line_ids.filtered(lambda x: x.account_id.reconcile)
                        currency_move = move_row.currency_id
                        if move_line_row.amount_currency:
                            balance = move_line_row.amount_currency
                            currency_move = move_line_row.currency_id
                        else:
                            balance = move_line_row.balance
                        line.append(move_row.name)
                        line.append(uuid)
                        line.append(move_row.date)
                        line.append(move_line_row.date_maturity)
                        line.append(balance)
                        line.append(payment_line.get("@ImpSaldoAnt",'')+ ' %s'% currency_move.symbol)
                        line.append(payment_line.get("@ImpSaldoInsoluto",'')+ ' %s'% currency_move.symbol)
                        line.append(payment_line.get("@ImpPagado",'')+ ' %s'% currency_move.symbol)
                        lines.append(line)
                    else:
                        line.append('')
                        line.append(uuid)
                        line.append('')
                        line.append('')
                        line.append('')
                        line.append(payment_line.get("@ImpSaldoAnt",'')+ ' $')
                        line.append(payment_line.get("@ImpSaldoInsoluto",'')+ ' $')
                        line.append(payment_line.get("@ImpPagado",'')+ ' $')
                        lines.append(line)
            return lines
        else:
            line = []
            line.append('')
            line.append('')
            line.append('')
            line.append('')
            line.append('')
            line.append('')
            line.append('')
            line.append('')
            lines.append(line)
        return lines

    def create_qrcode(self):
        rfc_emisor = ""
        rfc_receptor = ""
        folio_fiscal = ""
        amount_total = 0
        payment_rows =  self
        if payment_rows.company_id.vat:
            rfc_emisor = payment_rows.company_id.vat
        if payment_rows.partner_id.vat:
            rfc_receptor = payment_rows.partner_id.vat
        amount_total = payment_rows.amount
        if payment_rows.cfdi_folio_fiscal:
            folio_fiscal = payment_rows.cfdi_folio_fiscal
        #
        amount_total = str.zfill("%0.6f" % amount_total, 17)
        dic_data = self.get_dic_data()
        sellocfd = self.get_cfdi_folio(dic_data)

        qrstr = "https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id=%s&re=%s&rr=%s&tt=%s&fe=%s"%(folio_fiscal,rfc_emisor,rfc_receptor,amount_total, sellocfd[-8:])
        # qrstr = "?re=" + rfc_emisor + "&rr=" + rfc_receptor + "&tt=" + amount_total + "&id=" + folio_fiscal
        qr = QRCode(version=1, error_correction=ERROR_CORRECT_L)
        qr.add_data(qrstr)
        qr.make()  # Generate the QRCode itself
        im = qr.make_image()
        fname = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        im.save(fname.name)
        return base64.encodebytes(open(os.path.join(fname.name), 'rb').read())

        