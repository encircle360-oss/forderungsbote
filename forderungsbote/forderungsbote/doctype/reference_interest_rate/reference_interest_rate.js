// The providers registered on the site, the retrieval at once, and the warnings of the series
// (forderungsbote/reference_rates.py).
frappe.ui.form.on("Reference Interest Rate", {
	setup(frm) {
		frappe.call("forderungsbote.reference_rates.provider_names").then((response) => {
			frm.set_df_property("provider", "options", response.message || []);
		});
	},
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frappe.call({
			method: "forderungsbote.reference_rates.warnings_of",
			args: { series: frm.doc.name },
		}).then((response) => {
			for (const warning of response.message || []) {
				frm.dashboard.add_comment(warning, "yellow", true);
			}
		});
		if (frm.doc.automatic_retrieval && frm.doc.provider) {
			frm.add_custom_button(__("Fetch Now"), () => {
				frappe.call({
					method: "forderungsbote.reference_rates.fetch_now",
					args: { series: frm.doc.name },
					freeze: true,
				}).then((response) => {
					frappe.msgprint({ title: frm.doc.title, message: response.message.message });
					frm.reload_doc();
				});
			});
		}
	},
});
