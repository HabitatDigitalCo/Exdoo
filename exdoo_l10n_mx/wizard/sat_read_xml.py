from odoo import api, fields, models, _, SUPERUSER_ID
from odoo import tools
import base64
from xml.dom import minidom
import xmltodict
import base64
from odoo.exceptions import UserError
import xml.parsers.expat 
import xml.etree.ElementTree as ET
from base64 import b64decode
from datetime import datetime,timedelta

class wizard_read_xml(models.TransientModel):
    _name = 'exdoo.read.xml.sat'
    _description = 'Wizard para importar XML proveedor'
    xml_file = fields.Binary('Archivo XML')

    def read_xml(self, invoice_id):
        xml_data = self.xml_file
        
        if not xml_data:
            raise UserError('No se ha proporcionado un archivo XML.')

        invoice = self.env['account.move'].browse(invoice_id)
        if not invoice:
            raise UserError('No se pudo encontrar el movimiento contable asociado.')

           # Obtener RFC de la compañía
        rfc_company = invoice.company_id.vat

           # Obtener número de factura
        invoice_number = invoice.name

           # Crear nombre del archivo
        xml_filename = f"{rfc_company}_{invoice_number}.xml"

           # Crear un archivo adjunto con el XML
        attachment = self.env['ir.attachment'].create({
            'name': xml_filename,
            'type': 'binary',
            'datas': xml_data,
            'mimetype': 'application/xml',
            'res_model': 'account.move',
            'res_id': invoice_id,
        })
        invoice.exdoo_xml_attachment_id = attachment

        return True
    
    def save_and_import_xml(self):
        self.ensure_one()
        active_id = self.env.context.get('active_id')
        if not active_id:
            raise UserError('No se pudo encontrar el ID del registro activo.')

           # Obtener la factura
        invoice = self.env['account.move'].browse(active_id)

           # Decodificar los datos XML
        xml_data = base64.b64decode(self.xml_file)
        root = ET.fromstring(xml_data)
        
        namespace = {'cfdi': 'http://www.sat.gob.mx/cfd/4', 'tfd': 'http://www.sat.gob.mx/TimbreFiscalDigital'}
         # Obtener RFC del emisor y receptor del XML
        rfc_emisor = root.find('.//cfdi:Emisor', namespace).attrib.get('Rfc', '')
        rfc_receptor = root.find('.//cfdi:Receptor', namespace).attrib.get('Rfc', '')
        
         # Validar que el RFC del emisor coincida con el de la compañía
        if rfc_emisor != invoice.company_id.vat:
            raise UserError(f'El RFC del emisor en el XML ({rfc_emisor}) no coincide con el RFC de la compañía ({invoice.company_id.vat}).')
        
         # Validar que el RFC del receptor coincida con el del cliente de la factura
        if rfc_receptor != invoice.partner_id.vat:
            raise UserError(f'El RFC del receptor en el XML ({rfc_receptor}) no coincide con el RFC del cliente de la factura ({invoice.partner_id.vat}).')

              # Obtener monto total de la factura
        total_amount = float(root.attrib.get('Total', '0'))

           # Validar que el monto total del XML coincida con el monto total de la factura
        if total_amount != invoice.amount_total:
            raise UserError(f'El monto total en el XML ({total_amount}) no coincide con el monto total de la factura ({invoice.amount_total}).')

           # Obtener UUID
        tfd_element = root.find('.//tfd:TimbreFiscalDigital', namespace)
        uuid = tfd_element.attrib.get('UUID', '')

           # Validar si existe otra factura con el mismo UUID
        existing_invoice = self.env['account.move'].search([('cfdi_folio_fiscal', '=', uuid)])
        if existing_invoice:
            message = f"Ya existe una factura con el folio fiscal (UUID): {uuid} en la factura: {existing_invoice.name}. No se puede importar el XML."
            raise UserError(message)

           # Obtener Fecha de timbrado
        fecha_timbrado = tfd_element.attrib.get('FechaTimbrado', '')
        
        # Instanciar account.move para acceder a _get_time_zone
        move_model = self.env['account.move']
        timezone_adjustment = move_model._get_time_zone()
        
        fecha_timbradob = datetime.strptime(fecha_timbrado, '%Y-%m-%dT%H:%M:%S') + timedelta(hours=timezone_adjustment)*-1
        
        # Obtener Uso de CFDI
        receptor_element = root.find('.//cfdi:Receptor', namespace)
        uso_cfdi = receptor_element.attrib.get('UsoCFDI', '')
        if not uso_cfdi:
            raise UserError('No se encontró la información de Uso de CFDI en el XML.')
        
        # Buscar el registro correspondiente en res.uso.cfdi
        uso_cfdi_obj = self.env['res.uso.cfdi'].search([('name', '=', uso_cfdi)], limit=1)

           # Obtener Forma de pago
        forma_pago = root.attrib.get('FormaPago', '')
        if not forma_pago:
            raise UserError('No se encontró la información de Forma de Pago en el XML.')

           # Obtener Metodo de pago
        metodo_pago = root.attrib.get('MetodoPago', '')
        if not metodo_pago:
            raise UserError('No se encontró la información de Metodo de Pago en el XML.')

           # Buscar el registro correspondiente en res.forma.pago
        forma_pago_obj = self.env['res.forma.pago'].search([('name', '=', forma_pago)], limit=1)

           # Buscar el registro correspondiente en res.met.pago
        metodo_pago_obj = self.env['res.met.pago'].search([('name', '=', metodo_pago)], limit=1)

           # Obtener Version de factura
        version_factura = root.attrib.get('Version', '')
    
       # Obtener el cliente asociado a la factura
        cliente_factura = invoice.partner_id

           # Obtener Exportacion
        exportacion = root.attrib.get('Exportacion', '')

           # Marcar como timbrada
        invoice.write({'sign': True})

           # Leer el XML y adjuntarlo a la factura
        self.read_xml(active_id)

           # Asignar datos a los campos de la pestaña CFDI
        invoice.write({
            'forma_pago_id': forma_pago_obj.id if forma_pago_obj else False,
            'met_pago_id': metodo_pago_obj.id if metodo_pago_obj else False,
            'uso_cfdi_id': uso_cfdi_obj.id if uso_cfdi_obj else False,
            'cfdi_export': exportacion,
            'cfdi_folio_fiscal': uuid,
            'cfdi_partner_id': cliente_factura.id,
            'date_invoice_sign': fecha_timbradob,
            'cfdi_version': version_factura,
            'xml_status': 'signed',
            
        })

        return {'type': 'ir.actions.act_window_close'}