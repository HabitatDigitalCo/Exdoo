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
import logging

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError

class MailTemplate(models.Model):
    _inherit = "mail.template"
    
    def _generate_template_attachments(self, res_ids, render_fields, render_results=None):
        
        values = super(MailTemplate, self)._generate_template_attachments(res_ids, render_fields, render_results)

        invoice_obj = self.env['account.move']
        payment_obj = self.env['account.payment']

        # for res_id in res_ids:
        #     if 'attachment_ids' in render_fields:
        # if self.env.context.get('active_ids'):
        if res_ids:
            
            for active_id in res_ids:
                
                attach_xml_ids = []
                attach_pdf_ids = []
                attach_name = []
                if values.get(active_id):
                    
                    val = values.get(active_id)

                    if self.env.context.get('active_model') == 'account.move':
                        
                        # values[active_id]['attachments'] = []
                        # attacments = values[active_id]['attachments']
                        invoice_row = invoice_obj.browse(active_id)
                        fname = invoice_row.company_emitter_id.partner_id.vat_split + '_' + invoice_row.name
                        fname_demo = 'IIA040805DZ4' + invoice_row.name
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.move'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                    # attacments.append((fname+'.xml', atta.datas))
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            
                            # values[active_id]['attachment_ids'].extend(attach_xml_ids)
                            values[active_id].setdefault('attachment_ids', []).extend(attach_xml_ids)
                            
                    elif self.env.context.get('active_model') == 'account.payment':
                        # values[active_id]['attachments'] = []
                        payment_row = payment_obj.browse(active_id)
                        fname = payment_row.company_id.partner_id.vat_split + '_' + payment_row.name
                        fname_demo = 'IIA040805DZ4' + payment_row.name
                        # attach_rows = self.env['ir.attachment'].search([('res_id','=',self.env.context.get('active_id')), ('res_model','=','account.payment'),('name','like',fname)])
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.payment'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            # values[active_id]['attachment_ids'].extend(attach_xml_ids)
                            values[active_id].setdefault('attachment_ids', []).extend(attach_xml_ids)

                    elif val.get('model') == 'account.move':
                        val.update({'attachments':[]})
                        invoice_row = invoice_obj.browse(active_id)
                        fname = invoice_row.company_emitter_id.partner_id.vat_split + '_' + invoice_row.name
                        fname_demo = 'IIA040805DZ4' + invoice_row.name
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.move'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            val.update({'attachment_ids':attach_xml_ids})
                    elif val.get('model') == 'account.payment':
                        values.update({'attachments':[]})
                        payment_row = payment_obj.browse(active_id)
                        fname = payment_row.company_id.partner_id.vat_split + '_' + payment_row.name
                        fname_demo = 'IIA040805DZ4' + payment_row.name
                        # attach_rows = self.env['ir.attachment'].search([('res_id','=',self.env.context.get('active_id')), ('res_model','=','account.payment'),('name','like',fname)])
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.payment'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            values.update({'attachment_ids':attach_xml_ids})


                else:
                    if self.env.context.get('active_model') == 'account.move':
                        # values['attachments'] = []
                        # attacments = values[active_id]['attachments']
                        invoice_row = invoice_obj.browse(active_id)
                        fname = invoice_row.company_emitter_id.partner_id.vat_split + '_' + invoice_row.name
                        fname_demo = 'IIA040805DZ4' + invoice_row.name
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.move'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                    # attacments.append((fname+'.xml', atta.datas))
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            # values['attachment_ids'].extend(attach_xml_ids)
                            values[active_id].setdefault('attachment_ids', []).extend(attach_xml_ids)


                    elif self.env.context.get('active_model') == 'account.payment':
                        # values['attachments'] = []
                        payment_row = payment_obj.browse(active_id)
                        fname = payment_row.company_id.partner_id.vat_split + '_' + payment_row.name
                        fname_demo = 'IIA040805DZ4' + payment_row.name
                        # attach_rows = self.env['ir.attachment'].search([('res_id','=',self.env.context.get('active_id')), ('res_model','=','account.payment'),('name','like',fname)])
                        attach_rows = self.env['ir.attachment'].search(['|','|','&',('res_id','=',active_id), ('res_model','=','account.payment'),('name','like',fname),('name','like',fname_demo)])
                        for atta in attach_rows:
                            if atta.name not in attach_name:
                                ext = atta.name.split('.')[-1].lower()
                                if 'xml' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                                elif 'pdf' == ext:
                                    attach_name.append(atta.name)
                                    attach_xml_ids.append(atta.id)
                        if attach_xml_ids:
                            # values['attachment_ids'].extend(attach_xml_ids)
                            values[active_id].setdefault('attachment_ids', []).extend(attach_xml_ids)

        return values


# class MailComposer(models.TransientModel):
#     _inherit = 'mail.compose.message'

#     def render_message(self, res_ids):
#         """Generate template-based values of wizard, for the document records given
#         by res_ids. This method is meant to be inherited by email_template that
#         will produce a more complete dictionary, using Jinja2 templates.

#         Each template is generated for all res_ids, allowing to parse the template
#         once, and render it multiple times. This is useful for mass mailing where
#         template rendering represent a significant part of the process.

#         Default recipients are also computed, based on mail_thread method
#         _message_get_default_recipients. This allows to ensure a mass mailing has
#         always some recipients specified.

#         :param browse wizard: current mail.compose.message browse record
#         :param list res_ids: list of record ids

#         :return dict results: for each res_id, the generated template values for
#                               subject, body, email_from and reply_to
#         """
#         self.ensure_one()
#         multi_mode = True
#         if isinstance(res_ids, int):
#             multi_mode = False
#             res_ids = [res_ids]

#         subjects = self.env['mail.render.mixin']._render_template(self.subject, self.model, res_ids)
#         bodies = self.env['mail.render.mixin']._render_template(self.body, self.model, res_ids, post_process=True)
#         emails_from = self.env['mail.render.mixin']._render_template(self.email_from, self.model, res_ids)
#         replies_to = self.env['mail.render.mixin']._render_template(self.reply_to, self.model, res_ids)
#         default_recipients = {}
#         if not self.partner_ids:
#             records = self.env[self.model].browse(res_ids).sudo()
#             default_recipients = records._message_get_default_recipients()

#         results = dict.fromkeys(res_ids, False)
#         for res_id in res_ids:
#             results[res_id] = {
#                 'subject': subjects[res_id],
#                 'body': bodies[res_id],
#                 'email_from': emails_from[res_id],
#                 'reply_to': replies_to[res_id],
#             }
#             results[res_id].update(default_recipients.get(res_id, dict()))

#         # generate template-based values
#         if self.template_id:
#             template_values = self.generate_email_for_composer(
#                 self.template_id.id, res_ids,
#                 ['email_to', 'partner_to', 'email_cc', 'attachment_ids', 'mail_server_id'])
#         else:
#             template_values = {}

#         for res_id in res_ids:
#             if template_values.get(res_id):
#                 # recipients are managed by the template
#                 results[res_id].pop('partner_ids', None)
#                 results[res_id].pop('email_to', None)
#                 results[res_id].pop('email_cc', None)
#                 # remove attachments from template values as they should not be rendered
#                 # template_values[res_id].pop('attachment_ids', None)
#             else:
#                 template_values[res_id] = dict()
#             # update template values by composer values
#             template_values[res_id].update(results[res_id])

#         return multi_mode and template_values or template_values[res_ids[0]]

# class AccountInvoiceSend(models.TransientModel):
#     _inherit = 'account.invoice.send'

#     def _send_email(self):
#         super(AccountInvoiceSend, self)._send_email()
#         if self.is_email:
#             for inv_row in self.invoice_ids:
#                 attachment_rows = self.env['ir.attachment'].search([('res_model','=', 'account.move'), ('res_id','=', inv_row.id)])
#                 attch_unlink_rows = self.env['ir.attachment']
#                 for attachment_row in attachment_rows:
#                     if attachment_row not in attch_unlink_rows:
#                         att_rows = self.env['ir.attachment'].search([('res_model','=', 'account.move'), ('res_id','=', inv_row.id), ('name','=', attachment_row.name), ('id','!=',attachment_row.id)])
#                         if att_rows:
#                             attch_unlink_rows |= att_rows
#                 if attch_unlink_rows:
#                     attch_unlink_rows.with_context(cancel_total=True).unlink()






