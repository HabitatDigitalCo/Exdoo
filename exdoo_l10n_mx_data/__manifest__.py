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

{
    "name" : "Catálogos del SAT para timbrado base",
    "version" : "19.0.1.1",
    "author": "Exdoo TI",
    "category" : "account",
    "description" : """
        Instala los catálogos del SAT para timbrado CFDI para México

        - Compatible con Odoo Comunidad y enterprise

        Si tiene dudas, quiere reportar algún error o mejora póngase en contacto con nosotros: info@exdoo.mx
    """,
    'website': 'http://exdoo.mx',
    "license" : "AGPL-3",
    "depends" : ['base'],
    "demo" : [],
    "data" : [
            'data/clave.prod.uom.csv',
            'data/clave_product_data.xml',
            'data/zip.code.csv',
            # 'data/res.uso.cfdi.csv',
            # 'data/res.reg.fiscal.csv',
            'data/res_reg_fiscal.xml',
            'data/res_uso_cfdi.xml',
            'data/res.forma.pago.csv',
            'data/clave.prod.serv.csv',
            'data/res.met.pago.csv',
            'data/res.bank.csv',
            ],
    "installable" : True,
    "active" : False,
}
