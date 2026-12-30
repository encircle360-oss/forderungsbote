// The SEPA mandate of a Sales Invoice is one of the enabled mandates its customer has given its company
// (forderungsbote/direct_debit.py checks the same on saving).
frappe.ui.form.on("Sales Invoice", {
	setup(frm) {
		frm.set_query("sepa_mandate", () => ({
			filters: {
				company: frm.doc.company,
				customer: frm.doc.customer,
				disabled: 0,
			},
		}));
	},
});
