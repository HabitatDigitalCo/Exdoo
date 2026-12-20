# -*- encoding: utf-8 -*-
###########################################################################################
#
#   Author: Exdoo SAS (www.exdoo.mx)

# La presente licencia y derechos de autor aplica todos los módulos desarrollados por Experts
# y Exdoo en las versiones de Openerp v6.1, Openerp 7.0, Odoo v8.0, Odoo v10, Odoo v12, 
# Odoo v13, Odoo v14, Odoo v15 y Odoo v16.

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

{
    "name" : u"Facturación electrónica para México",
    "version" : "19.0.1.1",
    "author": "Exdoo TI",
    "category" : "account",
    "description" : """
        Módulos para timbrado de CFDI para México en la versión de XML 4.0
            * Cumple con todos los requisitos del SAT.
            * Incluyen todos los catalogos del SAT para poder ser ligados a: productos, clientes, impuestos, unidades de medida, etc.
            * Permite timbrar facturas y notas de crédito.
            * Permite la cancelación y obtención del acuse de la misma.
            * Se pueden probar en modo demo muy fácilmente.
            * Si requiere timbrar con validéz fiscal debe adquirir timbres, puede consultar los precios en esta dirección: https://experts.com.mx/page/folios-cfdi
            * Permite el envío por correo electrónico de ambos archivos.
            * Puede crear anticipos por descuento o por nota de credito segun la configuracion.

        Si tiene dudas, quiere reportar algún error o mejora póngase en contacto con nosotros: info@exdoo.mx
    """,
    'website': 'https://exdoo.mx',
    "license" : "AGPL-3",
    "depends" : ['base','account', 'uom'],
    "external_dependencies": {
        "python": [
            "pyOpenSSL",
            "unidecode",
            "xmltodict",
        ],
    },
    "demo" : [],
    "data" : [
            'security/groups.xml',
            'security/ir.model.access.csv',
            'security/ir_rules_data.xml',
            'wizard/partner_invoice_view.xml',
            'wizard/sat_read_xml_view.xml',
            'wizard/control_folio_wizard_view.xml',
            'views/invoice_view.xml',
            'views/account_view.xml',
            'views/res_company_view.xml',
            'views/res_partner_view.xml',
            'views/product_view.xml',
            'views/ir_cron.xml',
            'views/res_config_view.xml',
            'views/payment_view.xml',
            'views/res_partner_bank_view.xml',
            'report/invoice_pdf_view.xml',
            'report/invoice_view.xml',
            'report/voucher_pdf_view.xml',
            'report/voucher_view.xml',
            'report/payment_cancellation_pdf.xml',
            'report/account_move_cancellation_pdf.xml',
            'data/discount_data.xml',
            'data/email_template_edi_invoice.xml',
            'data/voucher_template_data.xml',
            'data/account_journal.xml',
            ],
    "qweb": [
    ],
    "installable" : True,
    "active" : False,
}
