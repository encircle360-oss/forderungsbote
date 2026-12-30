// The actions of a level offer the print formats of Dunning, the channels the apps of the site declare and the
// dispatch rules they offer for the level; the form
// shows the warnings of the reference rate of the level (forderungsbote/dunning_levels.py).
frappe.ui.form.on("Dunning Type", {
	setup(frm) {
		frm.set_query("print_format", "dunning_actions", () => ({ filters: { doc_type: "Dunning" } }));
	},
	onload(frm) {
		frappe.call("forderungsbote.dunning_levels.dispatch_channels").then((response) => {
			frm.fields_dict.dunning_actions.grid.update_docfield_property("channel", "options", response.message || []);
		});
		frappe.call({
			method: "forderungsbote.dunning_levels.dispatch_rules",
			args: { dunning_type: frm.is_new() ? null : frm.doc.name },
		}).then((response) => {
			frm.fields_dict.dunning_actions.grid.update_docfield_property(
				"dispatch_rule",
				"options",
				response.message || [],
			);
		});
	},
	refresh(frm) {
		if (frm.is_new() || !frm.doc.dunning_level) {
			return;
		}
		frappe.call({
			method: "forderungsbote.dunning_levels.warnings_of_level",
			args: { dunning_type: frm.doc.name },
		}).then((response) => {
			for (const warning of response.message || []) {
				frm.dashboard.add_comment(warning, "yellow", true);
			}
		});
	},
});
