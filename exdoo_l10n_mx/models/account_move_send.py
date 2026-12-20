# -*- encoding: utf-8 -*-
##################################################################################################
#
#   Author: Exdoo TI (https://exdoo.mx)
#   Coded by: Marco Palacios (marco.palacios@exdoo.mx)
#   License: https://blog.exdoo.mx/licencia-de-uso-de-software/
#
##################################################################################################

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError

class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    @api.model
    def _get_invoice_extra_attachments(self, move):
        attach_extra_rows = super(AccountMoveSend, self)._get_invoice_extra_attachments(move)
        if self.env.context.get('linked_to_pos'):
            return attach_extra_rows
        if self.env.context.get('active_model') == 'account.move':
            invoice_row = self.env['account.move'].browse(move.id)
            inv_xml_attach_row = invoice_row.exdoo_xml_attachment_id
            if inv_xml_attach_row:
                attach_extra_rows |= inv_xml_attach_row
        return attach_extra_rows