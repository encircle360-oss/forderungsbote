// A Dunning of a level shows the warnings of its reference rate, why its interest cannot be computed, and the
// Dunnings it superseded; a draft can render its letter text again (forderungsbote/dunning_levels.py).
const LETTER_FIELDS = ["body_text", "closing_text", "letter_title", "language", "payment_deadline", "letter_fingerprint"];
let letter_call = 0;

// The answer comes after the person may have typed: it replaces the text as it was when the call began, and asks
// before it replaces what the person wrote since.
const render_unsaved_letter = (frm, changed) => {
	if (!frm.is_new() || !frm.doc.dunning_type || !frm.doc.customer) {
		return;
	}
	const call = ++letter_call;
	const before = [frm.doc.body_text || "", frm.doc.closing_text || ""];
	frappe
		.call({
			method: "forderungsbote.dunning_levels.render_unsaved_letter",
			args: { doc: frm.doc },
		})
		.then((response) => {
			if (call !== letter_call || !frm.is_new()) {
				return;
			}
			const letter = response.message || {};
			if (letter.problem) {
				frm.dashboard.add_comment(letter.problem, "red", true);
				return;
			}
			if (!letter.body_text) {
				return;
			}
			const apply = () => {
				for (const field of LETTER_FIELDS) {
					frm.doc[field] = letter[field];
				}
				frm.refresh_fields();
			};
			const now = [frm.doc.body_text || "", frm.doc.closing_text || ""];
			if (now[0] === before[0] && now[1] === before[1]) {
				apply();
				return;
			}
			frappe.confirm(
				changed
					? __(
							"The letter text was edited while the letter for the new Dunning Type or customer was created; the edited text was written for the previous one and may no longer fit. Replace it with the newly created letter?"
						)
					: __("The letter text was edited while the letter was created. Replace the edit with the newly created letter?"),
				apply
			);
		})
		.catch(() => null);
};

frappe.ui.form.on("Dunning", {
	onload(frm) {
		render_unsaved_letter(frm);
	},
	dunning_type(frm) {
		render_unsaved_letter(frm, true);
	},
	customer(frm) {
		render_unsaved_letter(frm, true);
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.letter_outdated) {
			frm.dashboard.set_headline_alert(
				`<b>${__("Letter Text Not Renewed")}</b>: ${__(
					"What this Dunning claims changed, but its letter text was edited by hand. Change its words and save it, confirm it with Letter Text Checked, or replace it with Create Letter Again."
				)}`,
				"orange",
			);
		}
		if (frm.doc.interest_problem) {
			frm.dashboard.add_comment(frm.doc.interest_problem, "red", true);
		}
		if (!frm.doc.dunning_type) {
			return;
		}
		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			frm.add_custom_button(__("Create Letter Again"), () => {
				frappe.call({
					method: "forderungsbote.dunning_levels.create_letter_again",
					args: { dunning: frm.doc.name },
				}).then(() => frm.reload_doc());
			});
		}
		if (frm.doc.docstatus === 0 && frm.doc.letter_outdated) {
			frm.add_custom_button(__("Letter Text Checked"), () => {
				frappe.call({
					method: "forderungsbote.dunning_levels.mark_letter_text_checked",
					args: { dunning: frm.doc.name },
				}).then(() => frm.reload_doc());
			});
		}
		frappe.call({
			method: "forderungsbote.dunning_levels.warnings_of_level",
			args: { dunning_type: frm.doc.dunning_type },
		}).then((response) => {
			for (const warning of response.message || []) {
				frm.dashboard.add_comment(warning, "yellow", true);
			}
		});
		if (!frm.is_new()) {
			frappe.db
				.get_list("Dunning", { filters: { superseded_by: frm.doc.name }, pluck: "name" })
				.then((names) => {
					if (names.length) {
						const links = names.map((name) => frappe.utils.get_form_link("Dunning", name, true));
						frm.dashboard.add_comment(__("Supersedes {0}", [links.join(", ")]), "blue", true);
					}
				});
		}
	},
});
