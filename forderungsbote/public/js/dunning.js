// A Dunning of a level shows the warnings of its reference rate, why its interest cannot be computed, and the
// Dunnings it superseded; a draft can render its letter text again (forderungsbote/dunning_levels.py).
const LETTER_FIELDS = ["body_text", "closing_text", "letter_title", "language", "payment_deadline", "letter_fingerprint"];
const FILLED = "_forderungsbote_letter";
const OWN = "forderungsbote_letter";
let letter_call = 0;

frappe.provide("forderungsbote.letter");
forderungsbote.letter.answered = forderungsbote.letter.answered || 0;

// ERPNext's form fills the letter text on the event get_dunning_letter_text (after a change of type or language),
// edited or not, and its handler is the first registered: the doctype's own script runs before those of the apps.
// This script takes its place and asks first where the person edited the text.
const letter_handlers = frappe.ui.form.get_event_handler_list("Dunning", "get_dunning_letter_text");
for (let index = letter_handlers.length - 1; index >= 0; index--) {
	if (letter_handlers[index][OWN]) {
		letter_handlers.splice(index, 1);
	}
}
forderungsbote.letter.erpnext_handlers_removed = letter_handlers.length ? letter_handlers.splice(0, 1).length : 0;
if (!forderungsbote.letter.erpnext_handlers_removed) {
	console.warn("Forderungsbote: ERPNext's handler of get_dunning_letter_text was not found; edits are guarded after it.");
}

const text_of = (frm) => [frm.doc.body_text || "", frm.doc.closing_text || ""];
const same_text = (one, other) => one[0] === other[0] && one[1] === other[1];

const remember_letter = (frm) => {
	frm[FILLED] = text_of(frm);
};

// A text counts as filled in by the app only where it is known to be so; any other text is asked about.
const replace_unless_kept = (frm, changed, replace) => {
	forderungsbote.letter.answered++;
	const filled = frm[FILLED];
	const now = text_of(frm);
	if ((filled && same_text(now, filled)) || !now.join("").trim()) {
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
	const otherwise = () => (as_erpnext ? fill_as_erpnext(frm, changed) : forderungsbote.letter.answered++);
	if (frm.doc.docstatus !== 0 || !frm.doc.dunning_type || !frm.doc.customer) {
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
			if (call !== letter_call || frm.doc.docstatus !== 0) {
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

// Where ERPNext's handler could not be taken out, it fills the text first; an edit it replaced is put back and asked
// about.
const guard_after_erpnext = (frm) => {
	const before = text_of(frm);
	const edited = !frm[FILLED] || !same_text(before, frm[FILLED]);
	frappe.after_ajax(() =>
		setTimeout(() => {
			if (!same_text(text_of(frm), before) && edited && before.join("").trim()) {
				[frm.doc.body_text, frm.doc.closing_text] = before;
				frm.refresh_fields();
			} else {
				remember_letter(frm);
			}
			fill_letter(frm, true, true);
		})
	);
};

const own_letter_handler = (frm) => {
	if (forderungsbote.letter.erpnext_handlers_removed) {
		fill_letter(frm, true, true);
	} else {
		guard_after_erpnext(frm);
	}
};
own_letter_handler[OWN] = true;
letter_handlers.push(own_letter_handler);

frappe.ui.form.on("Dunning", {
	onload(frm) {
		if (frm.is_new()) {
			remember_letter(frm);
			fill_letter(frm, false, false);
		}
	},
	customer(frm) {
		if (frm.is_new()) {
			fill_letter(frm, true, false);
		}
	},
	refresh(frm) {
		if (!frm.is_new() && !frm.is_dirty()) {
			if ((frm.doc.__onload || {}).letter_edited) {
				frm[FILLED] = null;
			} else {
				remember_letter(frm);
			}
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
