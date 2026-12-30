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

# Ownership of what the app shares with the print app of the family is taken before Frappe syncs the files of the app
# and handed back before it is removed (ownership.py).
before_install = ["forderungsbote.install.before_install"]
before_migrate = ["forderungsbote.install.before_migrate"]
before_uninstall = ["forderungsbote.install.before_uninstall"]
# The custom fields of the app (fields.py) and the preset of the German base rate exist after every install and
# migrate; installing takes over what the print app of the family kept for SEPA direct debit; removing the app takes
# away what it made (install.py).
after_install = ["forderungsbote.install.after_install"]
after_migrate = ["forderungsbote.install.after_migrate"]
after_uninstall = ["forderungsbote.install.after_uninstall"]

# The SEPA mandate of a Sales Invoice on saving, the SEPA direct debit in its e-invoice, which eu_einvoice raises when
# it is installed (direct_debit.py), the creditor identifier of a Company, the checks of a level, the consumer of a new
# Customer, and the charges and the submission of a Dunning whose Dunning
# Type is a level (dunning_levels.py).
doc_events = {
	"Sales Invoice": {
		"validate": "forderungsbote.direct_debit.set_mandate",
		"after_einvoice_generation": "forderungsbote.direct_debit.write_einvoice_debit",
	},
	"Company": {"validate": "forderungsbote.direct_debit.validate_creditor_identifier"},
	"Mode of Payment": {"validate": "forderungsbote.direct_debit.mark_collected"},
	"Dunning": {
		"validate": "forderungsbote.dunning_levels.charge",
		"onload": "forderungsbote.dunning_levels.note_letter_edited",
		"before_submit": "forderungsbote.dunning_levels.before_submit",
		"on_change": "forderungsbote.dunning_levels.follow_status",
	},
	"Dunning Type": {"validate": "forderungsbote.dunning_levels.validate_type"},
	"Customer": {
		"before_insert": "forderungsbote.dunning_levels.set_consumer",
		"validate": "forderungsbote.dunning_levels.note_consumer_by_hand",
	},
}
# The values of the reference interest rates whose automatic retrieval is on, once a day (reference_rates.py).
scheduler_events = {"daily": ["forderungsbote.reference_rates.daily"]}

# The providers of reference interest rates; other apps may add theirs to this hook (docs/en/interfaces.md).
forderungsbote_reference_rate_providers = ["forderungsbote.presets.bundesbank.PROVIDER"]

# The presets of the site: series with their values, rules for the start of default and dunning levels. Other apps may
# add theirs (docs/en/interfaces.md).
forderungsbote_presets = ["forderungsbote.presets.germany.PRESET"]

# The SEPA mandate of a Sales Invoice is offered from the enabled mandates of its company and customer.
# A level offers the print formats of Dunning and the channels apps declare for its actions; the forms of a level and
# of a Dunning show the warnings of its reference rate.
doctype_js = {
	"Sales Invoice": "public/js/sales_invoice.js",
	"Dunning Type": "public/js/dunning_type.js",
	"Dunning": "public/js/dunning.js",
}
# The list of Dunning Types loads the German levels for a company.
doctype_list_js = {"Dunning Type": "public/js/dunning_type_list.js"}
