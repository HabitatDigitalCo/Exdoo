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

from odoo import api, fields, models, tools, SUPERUSER_ID, netsvc, _
from odoo.exceptions import UserError
from . import number2letter
import xmltodict
import base64
from datetime import date, timedelta, datetime
from pytz import timezone
import tempfile
import logging
import os
_logger = logging.getLogger(__name__)
try:
    from qrcode import QRCode, ERROR_CORRECT_L
except ImportError:
    _logger.debug('Can not import qrcode.')

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def get_name_company_adv(self):
        name_company = ""
        if self.company_emitter_id._fields.get('fiscal_name',False):
            if self.company_emitter_id.fiscal_name:
                name_company= self.company_emitter_id.fiscal_name
            else:
                name_company=self.company_emitter_id.partner_id.name
        else:
            name_company=self.company_emitter_id.partner_id.name
        return name_company

    def get_rfc_adv(self):
        rfc = ""
        if self.company_emitter_id:
            rfc = self.company_emitter_id.vat or ''
        else:
            rfc = self.company_id.vat or ''
        return rfc

    def get_rfc_partner_adv(self):
        rfc = ""
        if self.partner_id.vat:
            if len(self.partner_id.vat) > 13:
                rfc = self.partner_id.vat[2:]
            else:
                rfc = self.partner_id.vat
        return rfc

    def get_cantidad_letra_adv(self):
        for payment in self:
            num  = payment.amount
            centavos =  (abs(num) - abs(int(num)))*100
            word = number2letter.to_word(int(num))
            amount2text = str(word) + " " + str(int(round(centavos)))+"/100 " + payment.currency_id.name
            return amount2text

    def get_dic_data_adv(self):
        attach_obj = self.env['ir.attachment']
        attach_row = attach_obj.search([('res_id','=',self.id),('res_model','=','account.payment')])
        dict_data = {}
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext and not atta.name.count('Acuse_Cancelacion') and atta.name.count(self.name):
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {}))
                break
        return dict_data

    def get_date_sign_adv(self,dic_data):
        date_sign = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@FechaTimbrado', '')
        return date_sign or " "

    def _get_time_zone_adv(self):
        res_users_obj = self.env['res.users']
        userstz = res_users_obj.browse(self._uid).tz
        a = 0
        if userstz:
            hours = timezone(userstz)
            fmt = '%Y-%m-%d %H:%M:%S %Z%z'
            now = datetime.now()
            loc_dt = hours.localize(datetime(now.year, now.month, now.day,
                                             now.hour, now.minute, now.second))
            timezone_loc = (loc_dt.strftime(fmt))
            diff_timezone_original = timezone_loc[-5:-2]
            timezone_original = int(diff_timezone_original)
            s = str(datetime.now(timezone(userstz)))
            s = s[-6:-3]
            timezone_present = int(s)*-1
            a = timezone_original + ((
                timezone_present + timezone_original)*-1)
        return a

    def get_fecha_emision_adv(self):
        time_zone = self._get_time_zone_adv()
        for payment in self:
            if payment.payment_datetime:
                dte = payment.payment_datetime
                return (dte + timedelta(hours=time_zone))
            else:
                return ''

    def get_cer_adv(self,dic_data):
        certificate=dic_data.get('@NoCertificado', '')
        return certificate or " "

    def get_cfdi_cer_adv(self,dic_data):
        certificate_sat = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@NoCertificadoSAT', '')
        return certificate_sat or " "

    def get_tipo_comprobante_adv(self,dic_data):
        tipo = dic_data.get('@TipoDeComprobante', '')
        if tipo:
            if tipo == 'I':
                tipo += " - Ingreso"
            if tipo == 'E':
                tipo += " - Egreso"
        else:
            tipo = ''
        return tipo

    def get_regimen_adv(self,dic_data):
        regimen = dic_data.get('cfdi:Emisor', {}).get('@RegimenFiscal', '')
        if regimen:
            # Buscamos el uso en los catálogos
            res_regimen_row = self.env['res.reg.fiscal'].search([('name','=',regimen)])[0]
            regimen+" - "+res_regimen_row.description
        else:
            regimen = ''
        return regimen

    def get_uuid_adv(self,dic_data):
        uuid = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@UUID', '')
        return uuid or " "

    def get_uso_cfdi_adv(self,dic_data):
        uso_cfdi = dic_data.get('cfdi:Receptor', {}).get('@UsoCFDI', '')
        if uso_cfdi:
            # Buscamos el uso en los catálogos
            res_uso_cfdi_row = self.env['res.uso.cfdi'].search([('name','=',uso_cfdi)])[0]
            uso_cfdi_str = uso_cfdi+" - "+res_uso_cfdi_row.description
        else:
            uso_cfdi_str = False
        return uso_cfdi_str

    def get_cfdi_sello_adv(self,dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloSAT', '')
        return cfdi_sello or " "

    def get_cfdi_folio_adv(self,dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello= dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloCFD', '')
        return cfdi_sello or " "

    def get_totals_adv(self,dic_data):
        # Obtenemos la fila del attachment
        subtotal=float(dic_data.get('@SubTotal', 0.0))
        total=float(dic_data.get('@Total', 0.0))
        iva = total - subtotal
        return total, subtotal, iva

    def get_line_inv_adv(self,dic_data):
        # Obtenemos la fila del attachment
        line_vals = dic_data.get('cfdi:Conceptos', {}).get('cfdi:Concepto', {})
        return line_vals.get('@Cantidad', 1.0), line_vals.get('@Unidad', 'Pieza'), line_vals.get('@Descripcion', ''), line_vals.get('@ValorUnitario', 0.0),line_vals.get('@Importe', 0.0), line_vals.get('@ClaveProdServ', 0.0), line_vals.get('@ClaveUnidad', 0.0)

    def get_xml_data_adv(self):
        data = {}
        dic_data = self.get_dic_data_adv()
        totals = self.get_totals_adv(dic_data)
        line_data = self.get_line_inv_adv(dic_data)
        data.update({
            'date_sign': self.get_date_sign_adv(dic_data),
            'certificate': self.get_cer_adv(dic_data),
            'certificate_sat': self.get_cfdi_cer_adv(dic_data),
            'tipo': self.get_tipo_comprobante_adv(dic_data),
            'regimen': self.get_regimen_adv(dic_data),
            'uuid': self.get_uuid_adv(dic_data),
            'uso_cfdi_str': self.get_uso_cfdi_adv(dic_data),
            'cfdi_sello': self.get_cfdi_sello_adv(dic_data),
            'cfdi_sellocfd': self.get_cfdi_folio_adv(dic_data),
            'total': round(totals[0],2),
            'subtotal': round(totals[1],2),
            'iva': round(totals[2],2),
            'prod_code': '',
            'prod_clave_sat': line_data[5],
            'prod_description': line_data[2],
            'prod_qty': line_data[0],
            'prod_uom': line_data[1],
            'prod_clave_unidad': line_data[6],
            'prod_pu': round(float(line_data[3]),2),
            'prod_discount': 0.0,
            'prod_subtotal': round(float(line_data[4]),2),
        })
        return data

    def create_qrcode_adv(self):
        rfc_emisor = ""
        rfc_receptor = ""
        folio_fiscal = ""
        amount_total = 0
        if self.company_id.partner_id.vat_split:
            rfc_emisor = self.company_id.partner_id.vat
        if self.partner_id.vat:
            rfc_receptor = self.partner_id.vat
        amount_total = self.amount
        if self.cfdi_folio_fiscal:
            folio_fiscal = self.cfdi_folio_fiscal or ''
        #
        amount_total = str.zfill("%0.6f" % amount_total, 17)
        qrstr = "?re=" + rfc_emisor + "&rr=" + rfc_receptor + "&tt=" + amount_total + "&id=" + folio_fiscal
        qr = QRCode(version=1, error_correction=ERROR_CORRECT_L)
        qr.add_data(qrstr)
        qr.make()  # Generate the QRCode itself
        im = qr.make_image()
        fname = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        im.save(fname.name)
        return base64.encodebytes(open(os.path.join(fname.name), 'rb').read())