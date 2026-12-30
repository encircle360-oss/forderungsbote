// A Dunning of a level shows the warnings of its reference rate and why its interest cannot be computed
// (forderungsbote/dunning_levels.py).
frappe.ui.form.on("Dunning", {
	refresh(frm) {
		if (frm.doc.interest_problem) {
			frm.dashboard.add_comment(frm.doc.interest_problem, "red", true);
		}
		if (!frm.doc.dunning_type) {
			return;
		}
		frappe.call({
			method: "forderungsbote.dunning_levels.warnings_of_level",
			args: { dunning_type: frm.doc.dunning_type },
		}).then((response) => {
			for (const warning of response.message || []) {
				frm.dashboard.add_comment(warning, "yellow", true);
			}
		});
	},
});
