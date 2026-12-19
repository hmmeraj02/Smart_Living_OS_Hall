
{
  "name"                 :  "Backend Debrand",
  "summary"              :  """This is the backend debranding module.""",
  "category"             :  "Industries",
  "version"              :  "1.0.1",
  "sequence"             :  1,
  "depends"              :  [
                             'web',
                             'mail',
                             'portal',
                            ],
  "data"                 :  [
                             'views/res_config_view.xml',
                             'views/web_client_template.xml',
                             'views/portal_templates.xml',
                             'views/email_templates.xml',
                             'data/data.xml',
                            ],
  "qweb"                 :  [
                             'static/src/xml/base.xml',
                             'static/src/xml/client_action.xml',
                            ],
  "assets"               : {  
                            "web.assets_backend": [
                                '/dsl_backend_debrand/static/src/js/encrypted_backend_url.js',
                                '/dsl_backend_debrand/static/src/js/web_client.js',
                                '/dsl_backend_debrand/static/src/js/dialog.js',
                                '/dsl_backend_debrand/static/src/js/my_widget.js',
                                '/dsl_backend_debrand/static/src/js/user_menu.js',
                                '/dsl_backend_debrand/static/src/js/mail_dialog.js'
                            ],
                            'web.assets_qweb': [
                                'dsl_backend_debrand/static/src/xml/dashboard.xml',
                                'dsl_backend_debrand/static/src/xml/base.xml',
                                'dsl_backend_debrand/static/src/xml/client_action.xml',
                            ],
                         },
  "application"          :  True,
  "installable"          :  True,
  "auto_install"         :  False,
  "pre_init_hook"        : "pre_init_check",
}
