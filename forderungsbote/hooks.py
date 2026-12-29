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

after_uninstall = ["forderungsbote.install.after_uninstall"]
