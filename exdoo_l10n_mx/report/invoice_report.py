# -*- encoding: utf-8 -*-
###########################################################################################
#
#   Author: Exdoo SAS (www.exdoo.mx)

# La presente licencia y derechos de autor aplica todos los módulos desarrollados por Experts
# y Exdoo en las versiones de Openerp v6.1, Openerp 7.0, Odoo v8.0, Odoo v10, Odoo v12, 
# Odoo v14 y Odoo v14.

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
import json

class AccountMove(models.Model):
    _inherit = 'account.move'

    def get_partner_xml_data(self):
        data = {}
        dic_data = self.get_dic_data()
        reg_fis_name = ''
        if dic_data:
            data_receptor = dic_data.get('cfdi:Receptor')
            reg_fis_code = data_receptor.get('@RegimenFiscalReceptor')
            reg_fis_row = self.env['res.reg.fiscal'].search([('name','=', reg_fis_code)],limit=1)
            if reg_fis_row:
                reg_fis_name = reg_fis_row.name + ' - ' + reg_fis_row.description 
            else:
                reg_fis_name = reg_fis_code
            data.update({
                'partner_name': data_receptor.get('@Nombre'),
                'partner_zip': data_receptor.get('@DomicilioFiscalReceptor'),
                'partner_vat': data_receptor.get('@Rfc'),
                'partner_reg_fis': reg_fis_name,
            })
        else:
            if self.partner_id.reg_fis_id:
                reg_fis_name = self.partner_id.reg_fis_id.name + ' - ' + self.partner_id.reg_fis_id.description 
            data.update({
                'partner_name': self.partner_id.name,
                'partner_zip': self.partner_id.zip,
                'partner_vat': self.partner_id.vat,
                'partner_reg_fis': reg_fis_name,
            })
        return data

    def get_name_company(self):
        name_company = ""
        self = self.sudo()
        # account_invoice_rows = account_invoice_obj.browse(self._ids)[0]
        if self.company_emitter_id._fields.get('fiscal_name',False):
            if self.company_emitter_id.fiscal_name:
                name_company= self.company_emitter_id.fiscal_name
            else:
                name_company=self.company_emitter_id.partner_id.name
        else:
            name_company=self.company_emitter_id.partner_id.name
        return name_company

    def get_partner_shipping(self):
        # account_invoice_rows = account_invoice_obj.browse(self._ids)[0]
        if self._fields.get('partner_shipping_id',False):
            return True
        return False

    def get_rfc(self):
        rfc = ""
        # account_invoice_rows = account_invoice_obj.browse(self._ids)[0]
        if self.company_emitter_id:
            rfc = self.company_emitter_id.vat or ''
        else:
            rfc = self.company_id.vat or ''
        return rfc

    def get_rfc_partner(self):
        rfc = ""
        if self.sign:
            if self.cfdi_partner_id.vat:
                if len(self.cfdi_partner_id.vat) > 13:
                    rfc = self.cfdi_partner_id.vat[2:]
                else:
                    rfc = self.cfdi_partner_id.vat
        else:
            if self.partner_id.vat:
                if len(self.partner_id.vat) > 13:
                    rfc = self.partner_id.vat[2:]
                else:
                    rfc = self.partner_id.vat
        return rfc

    def get_invoice_cce(self):
        cce = False
        if self._fields.get('cce',False):
            cce = self.cce
        return cce

    def get_local_taxes(self):
        local_tax = False
        if self._fields.get('local_tax',False):
            if self.local_tax in ('tax_deductions_pdf','tax_deductions'):
                local_tax = True
        return local_tax

    def get_invoice_waybill(self):
        waybill_inv = False
        if self._fields.get('waybill_inv',False):
            waybill_inv = self.waybill_inv
        return waybill_inv

    def get_incoterm(self):
        incoterm = False
        # Buscamos la SO origen
        if self.ref:
            sale_row = self.env['sale.order'].search([('name','=',self.ref)])
            if sale_row.incoterm:
                incoterm =  sale_row.incoterm.code
        return incoterm

    def get_partner_name_xml(self):
        partner_name = ''
        if self.cfdi_partner_id.type == 'invoice':
            partner_name = self.cfdi_partner_id.parent_id.name
        else:
            partner_name = self.cfdi_partner_id.name
        return partner_name

    def get_line_name_description(self, invoice_line):
        description = ""
        pedimento = ""
        # Si tiene numero de pedimento y no es nacional
        if invoice_line.num_pedimento:
            if hasattr(invoice_line.pedimento_id, 'national'):
                if not invoice_line.pedimento_id.national:
                    pedimento = " - Pedimento: " + invoice_line.num_pedimento
            else:
                pedimento = " - Pedimento: " + invoice_line.num_pedimento
        description = invoice_line.name + pedimento
        if invoice_line.product_id and invoice_line.product_id._fields.get('brand_id',False) and self.env.user.company_id.show_brand:
            if invoice_line.product_id.brand_id:
                description += "\n Marca: " + invoice_line.product_id.brand_id.name
        return description

    def get_currency_pdf(self):
        return self.currency_id.with_context(date=self.invoice_datetime).inverse_rate

    def get_invoice_line(self):
        # account_invoice_rows = account_invoice_obj.browse(self._ids)
        line = dict()
        lines = []
        # Comprobamos si se deben de imprimir las lineas de notas en las facturas
        if self.sudo().company_id.print_line_notes:
            invoice_line_ids = self.sudo().invoice_line_ids
        else:
            invoice_line_ids = self.sudo().invoice_line_ids.filtered(lambda l: l.display_type not in ('line_section','line_note'))

        # Para cada linea de factura
        for invoice_line in invoice_line_ids:
            # description = self.get_line_name_description(invoice_line)
            pedimento = ""
            # Si tiene numero de pedimento y no es nacional
            if invoice_line.num_pedimento:
                if invoice_line._fields.get('pedimento_id') and hasattr(invoice_line.pedimento_id, 'national'):
                    if not invoice_line.pedimento_id.national:
                        pedimento = " - Pedimento: " + invoice_line.num_pedimento
                else:
                    pedimento = " - Pedimento: " + invoice_line.num_pedimento
            # description = invoice_line.name + pedimento
            description = invoice_line.name
            brand = ''
            predial = ''
            if invoice_line.product_id and invoice_line.product_id._fields.get('brand_id',False) and self.env.user.company_id.show_brand:
                if invoice_line.product_id.brand_id:
                    brand = "\n Marca: " + invoice_line.product_id.brand_id.name
            if invoice_line.account_predial:
                predial = "\n Cuenta Predial: " + invoice_line.account_predial
            description_pack = ""
            if invoice_line.product_id and invoice_line.product_id._fields.get('is_product_pack',False):
                if invoice_line.product_id.is_product_pack and invoice_line.product_id.print_in_invoice:
                    description_pack = " Contenido por paquete: "
                    for item_row in invoice_line.product_id.product_pack_line_ids:
                        item_description = "%s %s-%s , "%(item_row.qty,invoice_line.product_id.uom_id.name,item_row.product_id.partner_ref)
                        description_pack += item_description
                    try:
                        description_pack = description_pack[:-2]
                    except:
                        pass
            # Impuestos por línea
            taxs = []
            if invoice_line.tax_ids:
                for tax_line in invoice_line.tax_ids:
                    tax = ''
                    amount_tax = invoice_line.price_subtotal * tax_line.amount/100
                    tax += "        Impuesto:" + str(tax_line.name) + "        Tipo/Factor: Tasa" + "        Tasa/cuota:" + str(tax_line.amount/100).ljust(6, '0') + "        Base:$" + str(invoice_line.price_subtotal) + "        Importe:$" + str(amount_tax)
                    taxs.append(tax)
            # Obtenemos la rpresicion decimal del precio unitario
            decimal_price = self.env.ref('product.decimal_price')
            num_round = 2
            if decimal_price:
                num_round = decimal_price.digits
            # creamos el formato con el numero de decimales configurados
            num_format = '{:20,.%sf}'%(num_round,)
            line['default_code'] = invoice_line.product_id.default_code
            line['description'] = description
            line['brand'] = brand
            line['pedimento'] = pedimento
            line['quantity'] = invoice_line.quantity
            line['uom_name'] = invoice_line.product_uom_id.name
            line['price_unit'] = num_format.format(invoice_line.price_unit)
            line['discount'] = '{:20,.2f}'.format(invoice_line.discount)
            line['price_subtotal'] = '{:20,.2f}'.format(invoice_line.price_subtotal)
            line['claveserv_name'] = invoice_line.claveserv_id.name or '01010101'
            line['claveuni_clave'] = invoice_line.product_uom_id.claveuni_id.clave or 'H87'
            line['taxs'] = taxs
            line['display_type'] = invoice_line.display_type
            line['description_pack'] = description_pack
            line['price_total'] = num_format.format(invoice_line.price_total)
            line['predial'] = predial
            lines.append(line)
            line = dict()
        return lines

    def get_subtotal(self):
        for invoice in self.sudo():
            return '{:20,.2f}'.format(invoice.amount_untaxed)

    def get_total(self):
        for invoice in self.sudo():
            return '{:20,.2f}'.format(invoice.amount_total)

    def get_amount_tax(self):
        for invoice in self.sudo():
            return '{:20,.2f}'.format(invoice.amount_tax)

    def get_amount_tax_with_amount_base(self):
        invoice = self.sudo()
        tax_totals_json = invoice.tax_totals
        groups_by_subtotal = tax_totals_json.get('groups_by_subtotal',{})
        tax_amount_data = groups_by_subtotal.get('Importe sin impuestos',[])
        return tax_amount_data

    def get_cantidad_letra(self):
        for invoice in self.sudo():
            num  = invoice.amount_total
            centavos =  (abs(num) - abs(int(num)))*100
            word = number2letter.to_word(int(num))
            amount2text = str(word) + " " + str(int(round(centavos)))+"/100 " + invoice.currency_id.name
            return amount2text

    def get_dic_data(self):
        attach_obj = self.env['ir.attachment'].sudo()
        attach_row = attach_obj.search([('res_id','=',self.id),('res_model','=','account.move')])
        dict_data = {}
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext and not atta.name.count('Acuse_Cancelacion') and atta.name.count(self.name):
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {})) if atta.datas else {}
                break
        return dict_data

    def get_date_sign(self,dic_data):
        date_sign = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@FechaTimbrado', '')
        return date_sign or " "

    def _get_time_zone(self):
        res_users_obj = self.env['res.users']
        userstz = self.env.user.tz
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

    def get_fecha_emision(self):
        time_zone = self._get_time_zone()
        for invoice in self:
            if invoice.invoice_datetime:
                dte = invoice.invoice_datetime
                return (dte + timedelta(hours=time_zone))
            else:
                return ''

    def get_cer(self,dic_data):
        certificate=dic_data.get('@NoCertificado', '')
        return certificate or " "

    def get_cfdi_cer(self,dic_data):
        certificate_sat = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@NoCertificadoSAT', '')
        return certificate_sat or " "

    def get_lugar_expedicion(self,dic_data):
        lugar_expedicion=dic_data.get('@LugarExpedicion', '')
        return lugar_expedicion or " "

    def get_tipo_comprobante(self,dic_data):
        tipo = dic_data.get('@TipoDeComprobante', '')
        if tipo:
            if tipo == 'I':
                tipo += " - Ingreso"
            if tipo == 'E':
                tipo += " - Egreso"
        else:
            tipo = ''
        return tipo

    def get_regimen(self,dic_data):
        regimen = dic_data.get('cfdi:Emisor', {}).get('@RegimenFiscal', '')
        if regimen:
            # Buscamos el uso en los catálogos
            res_regimen_row = self.env['res.reg.fiscal'].search([('name','=',regimen)])[0]
            regimen+" - "+res_regimen_row.description
        else:
            regimen = ''
        return regimen

    def get_uuid(self,dic_data):
        uuid = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@UUID', '')
        return uuid or " "

    def get_uso_cfdi(self,dic_data):
        uso_cfdi = dic_data.get('cfdi:Receptor', {}).get('@UsoCFDI', '')
        if uso_cfdi:
            # Buscamos el uso en los catálogos
            res_uso_cfdi_row = self.env['res.uso.cfdi'].search([('name','=',uso_cfdi)])[0]
            uso_cfdi_str = uso_cfdi+" - "+res_uso_cfdi_row.description
        else:
            uso_cfdi_str = False
        return uso_cfdi_str

    def get_cfdi_sello(self,dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloSAT', '')
        return cfdi_sello or " "

    def get_cfdi_folio(self,dic_data):
        # Obtenemos la fila del attachment
        cfdi_sello= dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@SelloCFD', '')
        return cfdi_sello or " "

    def get_rfc_pac(self,dic_data):
        rfc_pac = dic_data.get('cfdi:Complemento', {}).get('tfd:TimbreFiscalDigital', {}).get('@RfcProvCertif', '')
        return rfc_pac or " "

    def get_xml_data(self):
        data = {}
        dic_data = self.sudo().get_dic_data()
        data.update({
            'date_sign': self.get_date_sign(dic_data),
            'certificate': self.get_cer(dic_data),
            'certificate_sat': self.get_cfdi_cer(dic_data),
            'tipo': self.get_tipo_comprobante(dic_data),
            'regimen': self.get_regimen(dic_data),
            'uuid': self.get_uuid(dic_data),
            'uso_cfdi_str': self.get_uso_cfdi(dic_data),
            'cfdi_sello': self.get_cfdi_sello(dic_data),
            'cfdi_sellocfd': self.get_cfdi_folio(dic_data),
            'lugar_expedicion': self.get_lugar_expedicion(dic_data),
            'rfc_pac': self.get_rfc_pac(dic_data),
        })
        return data

    def get_cfdi_type_rel(self):
        for invoice in self.sudo():
            if invoice.cfdi_type_rel:
                if invoice.cfdi_type_rel == '01':
                    return '01 - Nota de credito de los documentos relacionados'
                if invoice.cfdi_type_rel == '02':
                    return '02 - Nota de debito de los documentos relacionados'
                if invoice.cfdi_type_rel == '03':
                    return '03 - Devolución de mercancia sobre facturas o traslados previos'
                if invoice.cfdi_type_rel == '04':
                    return '04 - Sustitución de los CFDI previos'
                if invoice.cfdi_type_rel == '05':
                    return '05 - Traslados de mercancias facturados previamente'
                if invoice.cfdi_type_rel == '06':
                    return '06 - Factura generada por traslados previos'
                if invoice.cfdi_type_rel == '07':
                    return '07 - CFDI por aplicación de anticipo'
            return ''

    def get_invoice_line_products(self):
        line = []
        lines = []
        # Para cada linea de factura
        for invoice_line in self.sudo().invoice_line_ids:
            line.append(invoice_line.product_id.default_code)
            try:
                line.append(str('('+invoice_line.product_id.fraccion_id.clave+')' )+ invoice_line.product_id.fraccion_id.name)
            except:
                line.append('-')
            try:
                if invoice_line.product_id.ml > 0:
                    res = round(((invoice_line.product_id.ml/1000)*invoice_line.quantity), 2)
                    res = "{:.2f}".format(res)
                    line.append(res)
            except:
                res = "{:.2f}".format(invoice_line.quantity)
                line.append(res)
            try:
                line.append(str('('+str(invoice_line.product_id.product_tmpl_id.uom_cce_id.name)+') '+invoice_line.product_id.product_tmpl_id.uom_cce_id.description))
            except:
                line.append('-')
            try:
                if invoice_line.product_id.ml > 0:
                    ml_qty = (invoice_line.product_id.ml/1000)*invoice_line.quantity
                    line.append('{:20,.2f}'.format(invoice_line.price_subtotal / ml_qty))
            except:
                line.append('{:20,.2f}'.format(invoice_line.price_unit))
            line.append('{:20,.2f}'.format(invoice_line.price_subtotal))
            lines.append(line)
            line = []
        return lines

    def get_taxes_info(self):
        # obtiene el codigo sat para elrpeorte CCE
        line = []
        lines = []
        if self.sudo().tax_line_ids:
            for inv_row in self.tax_line_ids:
                if inv_row.tax_id.code_sat:
                    line.append('('+str(inv_row.tax_id.code_sat) +') ' +str(inv_row.tax_id.tax_group_id.name) + ' - Tasa ' + str('{:20,.4f}'.format(inv_row.tax_id.amount)) + '%')
                else:
                    line.append(str(inv_row.tax_id.code_sat.tax_group_id.name) + ' - Tasa ' + str('{:20,.4f}'.format(inv_row.tax_id.amount)) + '%')
                line.append(inv_row.amount)
                lines.append(line)
        return lines

    def get_promisory_text(self):
        cad = ""
        for invoice in self.sudo():
            if invoice.company_id.promisory:
                cad = invoice.company_id.promisory_text
                # Obtenemos datos
                invoice_number = u""+(invoice.name or "")
                emmiter_name = u""+(invoice.company_emitter_id.name or "")
                company_name = u""+(invoice.partner_id.name or "")
                date_due = u""+(invoice.invoice_date_due and invoice.invoice_date_due.strftime("%Y/%m/%d") or "")
                plazo = u""+(invoice.invoice_payment_term_id.name or "")
                total = self.get_total() + " (" +  self.get_cantidad_letra() + ")"
                # Reemplazar
                cad = cad.replace('[emisor]',emmiter_name)
                cad = cad.replace('[receptor]',company_name)
                cad = cad.replace('[vence]',date_due and date_due or '')
                cad = cad.replace('[total]',total)
                cad = cad.replace('[factura]',invoice_number)
                cad = cad.replace('[plazo]',plazo)
            return cad

    def create_qrcode(self):
        rfc_emisor = ""
        rfc_receptor = ""
        folio_fiscal = ""
        amount_total = 0
        # account_invoice_obj = self.env['account.invoice']
        # account_invoice_rows = account_invoice_obj.browse(self._ids)[0]
        self = self.sudo()
        if self.company_id.partner_id.vat_split:
            rfc_emisor = self.company_id.partner_id.vat_split
        if self.cfdi_partner_id.vat:
            rfc_receptor = self.cfdi_partner_id.vat_split
        amount_total = self.amount_total
        if self.name:
            folio_fiscal = self.cfdi_folio_fiscal or ''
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

    def create_qrcode_link(self):
        rfc_emisor = ""
        rfc_receptor = ""
        folio_fiscal = ""
        amount_total = 0
        # account_invoice_obj = self.env['account.invoice']
        # account_invoice_rows = account_invoice_obj.browse(self._ids)[0]
        self = self.sudo()
        if self.company_id.partner_id.vat_split:
            rfc_emisor = self.company_id.partner_id.vat_split
        if self.cfdi_partner_id.vat:
            rfc_receptor = self.cfdi_partner_id.vat_split
        amount_total = self.amount_total
        if self.name:
            folio_fiscal = self.cfdi_folio_fiscal or ''
        #
        amount_total = str.zfill("%0.6f" % amount_total, 17)
        dic_data = self.get_dic_data()
        sellocfd = self.get_cfdi_folio(dic_data)
        qrstr = "https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id=%s&re=%s&rr=%s&tt=%s&fe=%s"%(folio_fiscal,rfc_emisor,rfc_receptor,amount_total, sellocfd[-8:])
        return qrstr

    def create_waybill_qrcode(self):
        return ""

    def get_address(self):
        address = ""
        company = self.company_id.partner_id
        if company.street:
            address += " " + company.street + " "
        else:
            address += " "
        if company.street2:
            address += " " + company.street2 + ","
        else:
            address += ","
        if company.city:
            address += " " + company.city + ","
        else:
            address += ","
        if company.state_id.name:
            address += " " + company.state_id.name + ","
        else:
            address += ","
        if company.zip:
            address += " " + company.zip + ","
        else:
            address += ","
        if company.country_id.name:
            address += " " + company.country_id.name + "."
        return address

    def get_address_partner(self):
        address = ""
        company = self.partner_id
        if company.street:
            address += " " + company.street + " "
        else:
            address += " "
        if company.street2:
            address += " " + company.street2
        else:
            address += " "
        if company.l10n_mx_street3:
            address += " " + company.l10n_mx_street3
        else:
            address += " "
        if company.l10n_mx_street4:
            address += " " + company.l10n_mx_street4 + ","
        else:
            address += ","
        if company.city:
            address += " " + company.city + ","
        else:
            address += ","
        if company.state_id.name:
            address += " " + company.state_id.name + ","
        else:
            address += ","
        if company.zip:
            address += " " + company.zip + ","
        else:
            address += ","
        if company.country_id.name:
            address += " " + company.country_id.name + "."
        return address