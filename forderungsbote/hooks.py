app_name = "forderungsbote"
app_title = "Forderungsbote"
app_publisher = "encircle360 GmbH"
app_description = (
	"The claim after the invoice in ERPNext: SEPA mandates, dunning by level and default interest from a dated "
	"reference rate"
)
app_email = "oss@encircle360.com"
app_license = "AGPL-3.0-or-later"

required_apps = ["frappe/erpnext"]

# The icon of the module on the rail of ERPNext (dock/forderungsbote) and in the header of its sidebar.
app_include_icons = ["/assets/forderungsbote/icons/module-icons.svg"]

# The block Über Forderungsbote at the bottom of the workspace is a Custom HTML Block, which has no module; bench
# migrate imports it anew each time, and removing the app removes it (install.after_uninstall).
fixtures = [{"dt": "Custom HTML Block", "filters": [["name", "=", "Über Forderungsbote"]]}]

# The custom fields of the app (fields.py) exist after every install and migrate; installing takes over what the print
# app of the family kept for SEPA direct debit; removing the app takes away what it made (install.py).
# Ownership of what the app shares with the print app of the family is taken before Frappe syncs the files of the app
# and handed back before it is removed (ownership.py).
before_install = ["forderungsbote.install.before_install"]
before_migrate = ["forderungsbote.install.before_migrate"]
before_uninstall = ["forderungsbote.install.before_uninstall"]
after_install = ["forderungsbote.install.after_install"]
after_migrate = ["forderungsbote.install.after_migrate"]
after_uninstall = ["forderungsbote.install.after_uninstall"]

# The SEPA mandate of a Sales Invoice on saving, the SEPA direct debit in its e-invoice, which eu_einvoice raises when
# it is installed (direct_debit.py), and the creditor identifier of a Company.
doc_events = {
	"Sales Invoice": {
		"validate": "forderungsbote.direct_debit.set_mandate",
		"after_einvoice_generation": "forderungsbote.direct_debit.write_einvoice_debit",
	},
	"Company": {"validate": "forderungsbote.direct_debit.validate_creditor_identifier"},
}
# The SEPA mandate of a Sales Invoice is offered from the enabled mandates of its company and customer.
doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}
