// A Dunning of a level shows the warnings of its reference rate, why its interest cannot be computed, and the
// Dunnings it superseded; a draft can render its letter text again (forderungsbote/dunning_levels.py).
const LETTER_FIELDS = ["body_text", "closing_text", "letter_title", "language", "payment_deadline", "letter_fingerprint"];
const FILLED = "_forderungsbote_letter";
let letter_call = 0;

// ERPNext's own handler would replace the letter text on every change of type or language, edited or not; this
// script fills the text itself and asks first where the person edited it.
frappe.ui.form.get_event_handler_list("Dunning", "get_dunning_letter_text").splice(0);

const text_of = (frm) => [frm.doc.body_text || "", frm.doc.closing_text || ""];

const remember_letter = (frm) => {
	frm[FILLED] = text_of(frm);
};

const replace_unless_kept = (frm, changed, replace) => {
	const filled = frm[FILLED];
	const now = text_of(frm);
	if (!filled || (now[0] === filled[0] && now[1] === filled[1]) || !now.join("").trim()) {
		replace();
		return;
	}
	frappe.confirm(
		changed
			? __(
					"The letter text was edited by hand for the previous Dunning Type or customer and may no longer fit. Replace it with the newly created letter?"
				)
			: __("The letter text was edited by hand. Replace the edit with the newly created letter?"),
		replace
	);
};

const fill_as_erpnext = (frm, changed) => {
	if (!frm.doc.dunning_type) {
		return;
	}
	replace_unless_kept(frm, changed, () =>
		frm.call("get_dunning_letter_text").then((response) => {
			if (!response.exc) {
				frm.refresh_fields();
				remember_letter(frm);
			}
		})
	);
};

// Only the change of type or language fills a letter the way ERPNext does where the app has none to give.
const fill_letter = (frm, changed, as_erpnext) => {
	const otherwise = () => as_erpnext && fill_as_erpnext(frm, changed);
	if (!frm.is_new() || !frm.doc.dunning_type || !frm.doc.customer) {
		otherwise();
		return;
	}
	const call = ++letter_call;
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
				otherwise();
				return;
			}
			if (!letter.body_text) {
				otherwise();
				return;
			}
			replace_unless_kept(frm, changed, () => {
				for (const field of LETTER_FIELDS) {
					frm.doc[field] = letter[field];
				}
				frm.refresh_fields();
				remember_letter(frm);
			});
		})
		.catch(() => null);
};

frappe.ui.form.on("Dunning", {
	onload(frm) {
		remember_letter(frm);
		if (frm.is_new()) {
			fill_letter(frm, false, false);
		}
	},
	get_dunning_letter_text(frm) {
		fill_letter(frm, true, true);
	},
	customer(frm) {
		if (frm.is_new()) {
			fill_letter(frm, true, false);
		}
	},
	refresh(frm) {
		if (!frm.is_new() && !frm.is_dirty()) {
			remember_letter(frm);
		}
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
