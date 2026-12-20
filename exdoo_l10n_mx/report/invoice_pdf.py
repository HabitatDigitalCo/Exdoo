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
import xmltodict
import tempfile
import os
from . import number2letter
from datetime import date, timedelta, datetime
from pytz import timezone
from collections import OrderedDict
import logging
_logger = logging.getLogger(__name__)
try:
    from qrcode import QRCode, ERROR_CORRECT_L
except ImportError:
    _logger.debug('Can not import qrcode.')
try:
    import xmltodict
except ImportError:
    _logger.debug('Can not import xmltodict.')

class report_pdf(models.AbstractModel):
    # _name must be report.module_name.template_id
    _name = 'report.exdoo_l10n_mx.invoice_pdf'
    _description="Reporte PDF CFDI"

    def get_recs(self,account_invoice_rows):
        account_invoice_obj = self.env['account.move']
        attach_obj = self.env['ir.attachment']
        attach_row = attach_obj.search([('res_id','=',account_invoice_rows.id),('res_model','=','account.move')])
        for atta in attach_row:
            ext = atta.name.split('.')[-1].lower()
            if 'xml' == ext:
                dict_data = dict(xmltodict.parse(base64.decodebytes( atta.datas)).get('cfdi:Comprobante', {}))
                # self.dic=dict_data
        account_invoice_rows = account_invoice_obj.browse(account_invoice_rows.id)
        return account_invoice_rows

    # The main function that pass on xml file
    def render_html(self, docids, data=None):
        report_obj = self.env['report']
        report = report_obj._get_report_from_name('exdoo_l10n_mx.report_invoice_pdf_doc')
        # inv_obj = self.env['account.invoice'].browse(docids)
        if docids != None:
            inv_obj = self.env['account.move'].browse(docids)
        else:
            if data:
                inv_obj = self.env['account.move'].browse(data.get('ids'))
                docids = data.get('ids')
        self.dic={}
        docargs = {
            'get_recs':self.get_recs(inv_obj),
            'doc_ids': docids,
            'doc_model': report.model,
            'docs': inv_obj,
        }
        return report_obj.render('exdoo_l10n_mx.report_invoice_pdf_doc', docargs)

    @api.model
    def _get_report_values(self, docids, data=None):
        report_obj = self.env['ir.actions.report']
        report = report_obj._get_report_from_name('exdoo_l10n_mx.report_invoice_pdf_doc')
        # inv_obj = self.env['account.invoice'].browse(docids)
        if docids != None:
            inv_obj = self.env['account.move'].browse(docids)
        else:
            if data:
                inv_obj = self.env['account.move'].browse(data.get('ids'))
                docids = data.get('ids')
        # self.dic={}
        docargs = {
            'get_recs':self.get_recs(inv_obj),
            'doc_ids': docids,
            'doc_model': report.model,
            'docs': inv_obj,
        }
        return docargs
