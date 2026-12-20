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

import base64
import os
import time
from odoo import api, fields, models, SUPERUSER_ID, release, _, tools
from datetime import datetime
from pytz import timezone
from odoo.exceptions import ValidationError, UserError #except_orm
import logging
_logger = logging.getLogger(__name__)

try:
    from StringIO import StringIO
except ImportError:
    from io import StringIO
import tempfile
import subprocess

from lxml import etree
import ssl

try:
    import OpenSSL
    from OpenSSL import crypto
except ImportError:
    _logger.debug('No se puede importar la librería OpenSSL.')
import requests
import json

URL_service = "https://cfdi.exdoo.mx"
PORT = "443"

KEY_TO_PEM_CMD = 'openssl pkcs8 -in %s -inform der -outform pem -out %s -passin file:%s'

def convert_key_cer_to_pem(key, password):
    # TODO compute it from a python way
    with tempfile.NamedTemporaryFile('wb', suffix='.key', prefix='edi.mx.tmp.') as key_file, \
            tempfile.NamedTemporaryFile('wb', suffix='.txt', prefix='edi.mx.tmp.') as pwd_file, \
            tempfile.NamedTemporaryFile('rb', suffix='.key', prefix='edi.mx.tmp.') as keypem_file:
        key_file.write(key)
        key_file.flush()
        pwd_file.write(password)
        pwd_file.flush()
        subprocess.call((KEY_TO_PEM_CMD % (key_file.name, keypem_file.name, pwd_file.name)).split())
        key_pem = keypem_file.read()
    return key_pem

def str_to_datetime(dt_str, tz=timezone('America/Mexico_City')):
    return tz.localize(fields.Datetime.from_string(dt_str))

class ResCompanyFacturaeCertificate(models.Model):
    _name = 'res.company.facturae.certificate'
    _description = "Certificado SAT"
    _rec_name = 'serial_number'

    company_id = fields.Many2one('res.company', 'Compañía', required=True, help='Compañia para la cual se requiere este certificado.',default=lambda self: self.env.user.company_id)
    certificate_file = fields.Binary('Archivo CER', required=True, help='Este es el archivo .cer del CSD, lo obtiene del SAT')
    certificate_key_file = fields.Binary('Archivo KEY', required=True,help='Este es el archivo .key del CSD, lo obtiene del SAT')
    certificate_password = fields.Char('Contraseña', size=64, required=True, help='Esta contraseña es la que escogió al generar los CSD')
    certificate_file_pem = fields.Binary('Certificado PEM')
    certificate_key_file_pem = fields.Binary('Certificado llave PEM')
    date_start = fields.Date('Fecha inicio', required=False,default=lambda *a: time.strftime('%Y-%m-%d'), help='Fecha de inicio de validéz del certificado')
    date_end = fields.Date('Fecha fin', required=True, help='Fecha final de validéz del certificado')
    serial_number = fields.Char('Número de serie', size=64, required=True, help='Número de serie del certificado.')
    fname_xslt = fields.Char('File XML Parser (.xslt)', size=256,required=False)
    active = fields.Boolean('Activo', help='Indica si este certificado esta activo o no', default=True)

    def get_pem_key(self, key, password):
        '''Get the current key in PEM format
        '''
        self.ensure_one()
        return convert_key_cer_to_pem(base64.decodebytes(key), password.encode('UTF-8'))

    def get_encrypted_cadena(self, cadena):
        '''Encrypt the cadena using the private key.
        '''
        self.ensure_one()
        key_pem = self.get_pem_key(self.certificate_key_file, self.certificate_password)
        private_key = crypto.load_privatekey(crypto.FILETYPE_PEM, bytes(key_pem))
        encrypt = 'sha256WithRSAEncryption'
        cadena_crypted = crypto.sign(private_key, bytes(cadena.encode()), encrypt)
        return base64.b64encode(cadena_crypted)

    def get_mx_current_datetime(self):
        '''Get the current datetime with the Mexican timezone.
        '''
        return fields.Datetime.context_timestamp(
            self.with_context(tz='America/Mexico_City'), datetime.now())

    def get_valid_certificate(self):
        '''Search for a valid certificate that is available and not expired.
        '''
        mexican_dt = self.get_mx_current_datetime()
        for record in self:
            date_start = str_to_datetime(record.date_start)
            date_end = str_to_datetime(record.date_end)
            if date_start <= mexican_dt <= date_end:
                return record
        return None

    @api.onchange('certificate_password')
    def onchange_certificate_info(self):
        certificate_lib = self
        value = {}
        warning = {}
        if self.certificate_file and self.certificate_key_file and self.certificate_password:
            mexican_tz = timezone('America/Mexico_City')
            date_format = '%Y%m%d%H%M%SZ'
            
            base64_str = base64.encodebytes(('%s' % (self.certificate_password,)).encode())

            try:
                cer_pem, certificate = certificate_lib.get_data(self.certificate_file)
                cer_pem_b64 = base64.encodebytes(cer_pem)
                before = mexican_tz.localize(
                        datetime.strptime(certificate.get_notBefore().decode("utf-8"), date_format))
                after = mexican_tz.localize(
                    datetime.strptime(certificate.get_notAfter().decode("utf-8"), date_format))
                serial_number = self.get_serial_number(certificate.get_serial_number())
            except UserError as UserError:
                raise UserError(_('El certificado es inválido.'))
            except Exception:
                raise ValidationError(_('El certificado es inválido.'))

            try:
                key_pem = convert_key_cer_to_pem(base64.decodebytes(self.certificate_key_file), self.certificate_password.encode('UTF-8'))
                # key_pem = convert_key_cer_to_pem(self.certificate_key_file, self.certificate_password)
                key_pem_b64 = base64.encodebytes(key_pem)
                crypto.load_privatekey(crypto.FILETYPE_PEM, key_pem)
            except Exception:
                raise ValidationError(_('El certificado es inválido o la contraseña incorrecta.'))

            if not key_pem_b64 or not cer_pem_b64:
                warning = {
                    'title': _('Aviso!'),
                    'message': _('You certificate file, key file or password \
                        is incorrect.\nVerify uppercase and lowercase')
                }
                self.certificate_file_pem = False
                self.certificate_key_file_pem = False
                self.date_start = False
                self.date_end = False
                self.serial_number = False
            else:
                self.certificate_file_pem = cer_pem_b64
                self.certificate_key_file_pem = key_pem_b64
                self.date_start = before.date()
                self.date_end = after.date()
                self.serial_number = serial_number
        if warning:
            return {'warning': warning}
        return {}

    def get_pem_cer(self, content):
        '''Get the current content in PEM format
        '''
        # Python 3.4 
        # return ssl.DER_cert_to_PEM_cert(base64.decodebytes(content)).encode('UTF-8')
        # Python 2.6
        return ssl.DER_cert_to_PEM_cert(base64.decodebytes(content)).encode('UTF-8')

    def get_data(self, content):
        '''Return the content (b64 encoded) and the certificate decrypted
        '''
        # cert = OpenSSL.crypto.load_certificate(OpenSSL.crypto.FILETYPE_PEM, open("test.cer").read())
        cer_pem = self.get_pem_cer(content)
        certificate = OpenSSL.crypto.load_certificate(OpenSSL.crypto.FILETYPE_PEM, cer_pem)
        serial = str(u'{0:0>40x}'.format(certificate.get_serial_number ()))
        for to_del in ['\n', ssl.PEM_HEADER, ssl.PEM_FOOTER]:
            cer_pem = cer_pem.replace(to_del.encode('UTF-8'), b'')
        return cer_pem, certificate

    def get_serial_number(self, serial_number):
        serial_number = str(u'{0:0>40x}'.format(serial_number))
        return serial_number.replace('33', 'B').replace('3', '').replace(
            'B', '3').replace(' ', '').replace('\r', '').replace(
            '\n', '').replace('\r\n', '')

class ResCompany(models.Model):

    _inherit = 'res.company'

    def get_certificate_date(self, date_cer = False):
        res = {}
        certificate_obj = self.env['res.company.facturae.certificate']
        if not date_cer:
            date_cer = time.strftime('%Y-%m-%d')

        certificate_row = certificate_obj.search([
            ('id', 'in', self.certificate_ids.ids),
            ('date_start', '<=', date_cer),
            ('date_end', '>=', date_cer),
            ('active', '=', True),
        ], limit=1)
        return certificate_row

    def _get_address_data(self):
        for company in self.filtered(lambda company: company.partner_id):
            address_data = company.partner_id.sudo().address_get(adr_pref=['contact'])
            if address_data['contact']:
                partner = company.partner_id.sudo().browse(address_data['contact'])
                company.l10n_mx_city2 = partner.l10n_mx_city2
                company.l10n_mx_street3 = partner.l10n_mx_street3
                company.l10n_mx_street4 = partner.l10n_mx_street4

    def _inverse_l10n_mx_city2(self):
        for company in self:
            company.partner_id.l10n_mx_city2 = company.l10n_mx_city2

    def _inverse_l10n_mx_street3(self):
        for company in self:
            company.partner_id.l10n_mx_street3 = company.l10n_mx_street3

    def _inverse_l10n_mx_street4(self):
        for company in self:
            company.partner_id.l10n_mx_street4 = company.l10n_mx_street4

    #                                    help='Certificates configurated in this company')
    certificate_ids = fields.Many2many('res.company.facturae.certificate',
        string='Certificados de sello digital (CSD)')
    l10n_mx_street3 = fields.Char(string="No. Exterior", compute = '_get_address_data', inverse='_inverse_l10n_mx_street3', size=128,)
    l10n_mx_street4 = fields.Char(string="No. Interno", compute = '_get_address_data', inverse='_inverse_l10n_mx_street4', size=128)
    l10n_mx_city2 =fields.Char(string="Localidad", compute = '_get_address_data', inverse='_inverse_l10n_mx_city2', size=128)
    demo = fields. Boolean('Timbrar en demo',copy=False,default=True)
    promisory = fields.Boolean(u'Mostrar pagaré', help="""Utilice el editor para especificar el texto y formato a mostrar en el pagaré; puede utilizar los siguientes campos para mostrar información de la factura:

            - Escriba: [emisor] para mostrar el nombre de la compañia emisora.
            - Escriba: [receptor] para mostrar el nombre del cliente al cual le generó la factura.
            - Escriba: [factura] para mostrar el número de factura.
            - Escriba: [total] para mostrar el total del monto facturado.
            - Escriba: [vence] para mostrar la fecha en la que vence la factura.
            - Escriba: [fecha] para mostrar la fecha en que se generó la factura.
            - Escriba: [plazo] para mostrar el plazo de pago de la factura.

            No olvide utilizar los corchetes y el nombre correcto de los campos para vizualiar la información de manera correcta.
            """)
    promisory_text  = fields.Html(u'Pagaré', default="""<p>Folio: <span style="font-weight: bold;">[factura] <br></span></p><p align="justify"><font style="color: rgb(66, 66, 66);">Recibi de conformidad la mercancía arriba citada con factura original. Por este pagaré, reconozco (emos), deber y me(nos) obligo(amos) a pagar incondicionalmente a su vencimiento el día&nbsp;</font><font style="color: rgb(66, 66, 66);"><b>[vence]</b>&nbsp;a la orden de&nbsp;</font><font style="color: rgb(66, 66, 66);"><b>[emisor]</b>&nbsp;la cantidad de&nbsp;</font><font style="color: rgb(66, 66, 66);"><b>[total]</b>, valor recibido en mercancías y/o servicios, a mi (nuestra) entera satisfacción. En caso de mora, causará un interés moratorio mensual del 10% hasta su total liquidación. Este pagaré no es domiciliado, es mercantil y está regido por la ley General de Títulos y Operaciones de Crédito, quedando dispensado del protesto para todo los efectos legales a que haya lugar, todo Cheque Devuelto causará un cargo del 20% sobre el monto del mismo, de conformidad con lo dispuesto por la Ley General de Títulos y Operaciones de Crédito.</font></p><p><span style="font-weight: bold;">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; </span><br><span style="font-weight: bold;"></span></p><p align="center"><span style="font-weight: bold;"><font style="font-size: 14px;">[receptor]</font></span><br><span style="font-weight: bold;">Firma de conformidad </span><br><br></p>""")
    tax_invoice_advanced = fields.Boolean('Agregar impuestos a anticipos', help='Indica que se agregarán impuestos a anticipos', default=False)
    tax_invoice_advanced_id = fields.Many2one('account.tax','impuestos a anticipos', domain=[('type_tax_use','=','sale')])
    show_date_due = fields.Boolean("Fecha de vencimiento en PDF", default=True)
    print_narration = fields.Boolean('Imprimir términos y condiciones')
    print_line_notes = fields.Boolean('Imprimir notas en lineas de factura')
    show_brand = fields.Boolean("Marca del producto en PDF", default=True)
    update_partner = fields.Boolean("Actualizar datos del cliente", default=True, help='Si está seleccionado y se cambian los parámetros en el asistente de facturación como método y forma de pago se actualizarán en el cliente.')
    company_border_stimulus = fields.Boolean('Estimulo fronterizo', default=False, help="Indica que la compañia cumple con todos los requisitos del SAT para otorgar el 50% de descuento en IVA.")
    sale_tax_border_stimulus = fields.Many2one('account.tax','Impuesto de venta', domain=[('type_tax_use','=','sale')])
    purchase_tax_border_stimulus = fields.Many2one('account.tax','Impuesto de compra', domain=[('type_tax_use','=','purchase')])
    company_bank_text = fields.Text('Cuentas para deposito')
    account_customer_bridge_advanced_id = fields.Many2one('account.account', string="Cuenta anticipo puente a Clientes")
    advanced_controls = fields.Selection([('credit_note', u'Nota de Crédito'), ('discount', u'Descuento')], string='Control de anticipos fiscales', default='credit_note')
    time_zone = fields.Selection([
        ('5', 'UTC-5'),
        ('6', 'UTC-6'),
        ('7', 'UTC-7'),
        ('8', 'UTC-8'),
    ], u'Zona horaria', default='6')
    email_date_due_csd = fields.Char('Correo')
    sign_inv_out_time = fields.Boolean('Timbrado despues de 72hrs', default=False, help="Indica que si ya pasaron 72 hrs y se intenta timbrar la factura la fecha de factura cambia para poder ser timbrada.")
    select_reg_fis = fields.Boolean('El cliente utiliza varios regímenes fiscales', default=False)
    add_discount_in_xml = fields.Boolean('Agregar descuentos en XML de Facturas y Notas de crédito', default=True)
    

    def action_send_notification_date_due_csd(self):
        comany_rows = self.env['res.company'].sudo().search([('demo','=', False)])
        date_now = datetime.now().date()
        body_text = """ Hola,<br/><br/>
Los certificados de sellos digital CSD para la compañía %s vencerán en %s. Tramita unos certificados nuevos a la brevedad para evitar contratiempos con tu timbrado.<br/><br/>
Si tienes dudas o requieres soporte no dudes en contactarnos.<br/><br/>
Saludos. """
        for company_row in comany_rows:
            if not company_row.email_date_due_csd:
                continue
            csd_row = self.env['res.company.facturae.certificate'].search([('company_id','=', company_row.id), ('active', '=', True)],limit=1)
            if csd_row:
                day_diff = csd_row.date_end - date_now
                if day_diff.days == 30:
                    body_text = body_text%(company_row.name, "30 días")
                    # Creamos el diccionario para mandar correo
                    email_vals = {'subject': "Aviso fecha de vencimiento de Certificado",'body_html':body_text, 'email_to':company_row.email_date_due_csd,'email_from': self.env.user.email}
                    company_row.send_email(email_vals)
                elif day_diff.days == 7:
                    body_text = body_text%(company_row.name, "7 días")
                    # Creamos el diccionario para mandar correo
                    email_vals = {'subject': "Aviso fecha de vencimiento de Certificado",'body_html':body_text, 'email_to':company_row.email_date_due_csd,'email_from': self.env.user.email}
                    company_row.send_email(email_vals)
                elif day_diff.days == 3:
                    body_text = body_text%(company_row.name, "3 días")
                    # Creamos el diccionario para mandar correo
                    email_vals = {'subject': "Aviso fecha de vencimiento de Certificado",'body_html':body_text,'email_to':company_row.email_date_due_csd,'email_from': self.env.user.email}
                    company_row.send_email(email_vals)
                elif day_diff.days == 1:
                    body_text = body_text%(company_row.name, "1 día")
                    # Creamos el diccionario para mandar correo
                    email_vals = {'subject': "Aviso fecha de vencimiento de Certificado",'body_html':body_text,'email_to':company_row.email_date_due_csd,'email_from': self.env.user.email}
                    company_row.send_email(email_vals)

        return True

    def send_email(self, email_vals):
        """
        Método para mandar correos
        email_vals: Diccionario con los datos de correo electronico "Asunto"->"subject" "Mensaje"->"body_text"
        name_actions: Nombre de la accion que se va a ejecutar
        """
        try:
            msg_id = False
            # Objetos
            #~ mail_message_obj = self.pool.get('mail.message')
            mail_message_obj = self.env['mail.mail']
            # Enviamos los correos electronicos
            # Contruimos y enviamos correo
            if email_vals:
                # Creamos el Correo
                mail_id = mail_message_obj.create(email_vals)
                mail_id.send( False, False)
        except:
            pass
        return True

    def action_get_data_folios(self):
        """
        Método para obtener la información de folios por empresa.
        Si hay un error en la conexión, lanza un UserError en Odoo.
        Muestra la respuesta en un wizard.
        """
        self.ensure_one()
        company_id = self
        if not company_id.vat:
            raise UserError("Registre el RFC de la empresa para poder mostrar los folios")

        base_url = f"{URL_service}:{PORT}/get_folios?rfc={company_id.vat}" 
        headers = {
            'Content-Type': "application/json"
        }
        try:
            response = requests.get(base_url, headers=headers, timeout=10)
            response.raise_for_status()
            response_text = response.text.replace("'", '"').replace("\n", " ").strip()
            try:
                data = json.loads(response_text)  
            except json.JSONDecodeError:
                data = response.text  

            if isinstance(data, dict): 
                if data.get('status') == "ERROR":
                    msg = data.get('msg', 'No se proporcionó un mensaje de error detallado.')
                    raise UserError(f"Se produjo un error en la respuesta: {msg}")
            else:
                raise UserError(f"Error inesperado en la respuesta: {data}")
            

            wizard_row = self.env['control.folios.wizard'].create({})

            self.env['control.folios.line.wizard'].create({
                'wizard_id': wizard_row.id,
                'company_id': company_id.id,
                'vat': data.get('rfc'),
                'qty': data.get('adquiridos'),
                'qty_consumed': data.get('consumidos'),
                'qty_available': data.get('disponibles'),
                'date_done': data.get('date_done'),
            })

            return {
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': 'control.folios.wizard',
                'res_id': wizard_row.id,
                'target': 'new',
                'context': {
                    'view_type': 'form'
                },
            }

        except requests.exceptions.ConnectionError:
            raise UserError("No se pudo conectar al servicio de folios. Asegúrate de que está en ejecución.")
        except requests.exceptions.Timeout:
            raise UserError("La solicitud al servicio de folios ha tardado demasiado en responder.")
        except requests.exceptions.RequestException as e:
            raise UserError(f"Ocurrió un error inesperado: {str(e)}")




