# -*- encoding: utf-8 -*-
###########################################################################################
#
#   Author: Exdoo TI (https://exdoo.mx)
#   Coded by: Daniel Xithe (daniel.xithe@exdoo.mx)
#   Migrated by: Marco Palacios (marco.palacios@exdoo.mx)
#   License: https://blog.exdoo.mx/licencia-de-uso-de-software/
#
###########################################################################################

from odoo import api, fields, models, SUPERUSER_ID, release, _
from odoo.exceptions import UserError

class control_folios_wizard(models.TransientModel):
    _name = 'control.folios.wizard'
    _description = 'control.folios.wizard'

    name = fields.Char('Description', default='Información de folios', readonly=True)
    line_ids = fields.One2many('control.folios.line.wizard', 'wizard_id', 'Compañias')

class control_folios_line_wizard(models.TransientModel):
    _name = 'control.folios.line.wizard'
    _description = 'control.folios.line.wizard'

    wizard_id = fields.Many2one('control.folios.wizard', 'Wizard')
    company_id = fields.Many2one('res.company', 'Compañia')
    vat = fields.Char('RFC')
    date_done = fields.Date('Fecha vencimiento')
    qty = fields.Char('Folios adquiridos', default='0')
    qty_consumed = fields.Char('Folios usados', default='0')
    qty_available = fields.Char('Folios Disponibles', default='0')