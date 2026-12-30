"""What a person sees on the desk in German: the refusal to submit a draft whose hand-edited text no longer follows its
claim, the note on such a draft, the real letter in a new Dunning before its first save, and a draft in the report Due
Reminders."""

from urllib.parse import quote


def new_dunning_from_the_invoice(page, documents) -> None:
	open_form(page, "sales-invoice", documents["open_invoice"])
	page.evaluate(
		"(source) => { frappe.model.open_mapped_doc({method: "
		"'erpnext.accounts.doctype.sales_invoice.sales_invoice.create_dunning', source_name: source}); }",
		documents["open_invoice"],
	)
	page.wait_for_function("() => window.cur_frm && cur_frm.doctype === 'Dunning' && cur_frm.is_new()")


def open_form(page, doctype: str, name: str) -> None:
	page.goto(f"/desk/{doctype}/{quote(name)}", wait_until="domcontentloaded")
	page.wait_for_function("(name) => window.cur_frm && cur_frm.doc && cur_frm.doc.name === name", arg=name)


def test_a_refused_submit_shows_why(page, documents):
	open_form(page, "dunning", documents["marked"])
	page.evaluate("() => { cur_frm.savesubmit(); }")
	page.locator(".modal.show").get_by_role("button", name="Ja").click()
	page.locator(".modal.show").get_by_text("von Hand bearbeitet").first.wait_for()
	page.wait_for_timeout(1000)
	assert page.locator(".modal.show").filter(has_text="von Hand bearbeitet").count() == 1
	assert page.evaluate("() => cur_frm.doc.docstatus") == 0


def test_a_marked_draft_says_so_with_the_three_ways(page, documents):
	open_form(page, "dunning", documents["marked"])
	note = page.get_by_text("Brieftext nicht erneuert").first
	note.wait_for()
	assert page.get_by_role("button", name="Brief neu erzeugen").is_visible()
	assert page.get_by_role("button", name="Brieftext geprüft").is_visible()


def test_a_new_dunning_from_the_invoice_offers_the_real_letter(page, documents):
	new_dunning_from_the_invoice(page, documents)
	page.evaluate("(type) => { cur_frm.set_value('dunning_type', type); }", documents["reminder"])
	page.wait_for_function(
		"() => cur_frm.doc.payment_deadline && (cur_frm.doc.body_text || '').includes("
		"frappe.datetime.str_to_user(cur_frm.doc.payment_deadline))"
	)


def test_the_report_shows_a_draft_of_a_case(page, documents):
	page.goto(
		f"/desk/query-report/Due Reminders?company={quote(documents['company'])}",
		wait_until="domcontentloaded",
	)
	page.get_by_text(documents["draft"]).first.wait_for()
	page.get_by_text("Entwurf vorhanden").first.wait_for()


def test_a_late_letter_does_not_overwrite_an_edit_without_asking(page, documents):
	"""The server's letter is held back until the person has edited the text; then the form asks before it replaces
	the edit."""
	new_dunning_from_the_invoice(page, documents)
	page.evaluate(
		"""() => {
			const call = frappe.call;
			frappe.call = (options) => {
				if (options && String(options.method).endsWith('render_unsaved_letter')) {
					return new Promise((resolve) => { window.release_letter = () => call(options).then(resolve); });
				}
				return call(options);
			};
		}"""
	)
	page.evaluate("(type) => { cur_frm.set_value('dunning_type', type); }", documents["reminder"])
	page.wait_for_function("() => typeof window.release_letter === 'function'")
	page.evaluate("() => { cur_frm.doc.body_text = '<p>Muster-Text von Hand</p>'; }")
	page.evaluate("() => { window.release_letter(); }")
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()
	assert "Muster-Text von Hand" in page.evaluate("() => cur_frm.doc.body_text")


def new_dunning_with_letter(page, documents) -> None:
	new_dunning_from_the_invoice(page, documents)
	page.evaluate("(type) => { cur_frm.set_value('dunning_type', type); }", documents["reminder"])
	page.wait_for_function(
		"() => cur_frm.doc.payment_deadline && (cur_frm.doc.body_text || '').includes("
		"frappe.datetime.str_to_user(cur_frm.doc.payment_deadline))"
	)


def answer_no(page) -> None:
	page.locator(".modal.show").get_by_role("button", name="Nein").click()
	page.wait_for_function("() => !document.querySelector('.modal.show')")


def answered(page) -> int:
	return page.evaluate("() => forderungsbote.letter.answered")


def choose_the_type_again(page, documents) -> None:
	page.evaluate("() => cur_frm.set_value('dunning_type', '')")
	page.evaluate("(type) => { cur_frm.set_value('dunning_type', type); }", documents["reminder"])


def edit_and_choose_the_type_again(page, documents) -> None:
	page.evaluate("() => { cur_frm.doc.body_text = '<p>Muster-Text von Hand</p>'; }")
	page.evaluate("() => cur_frm.set_value('dunning_type', '')")
	page.evaluate("(type) => { cur_frm.set_value('dunning_type', type); }", documents["reminder"])
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()


def test_an_edit_made_before_the_type_changes_is_kept_when_the_person_says_so(page, documents):
	new_dunning_with_letter(page, documents)
	edit_and_choose_the_type_again(page, documents)
	answer_no(page)
	assert "Muster-Text von Hand" in page.evaluate("() => cur_frm.doc.body_text")


def test_an_edit_made_before_the_type_changes_is_replaced_when_the_person_says_so(page, documents):
	new_dunning_with_letter(page, documents)
	edit_and_choose_the_type_again(page, documents)
	page.locator(".modal.show").get_by_role("button", name="Ja").click()
	page.wait_for_function("() => !(cur_frm.doc.body_text || '').includes('Muster-Text von Hand')")
	assert page.evaluate(
		"() => cur_frm.doc.body_text.includes(frappe.datetime.str_to_user(cur_frm.doc.payment_deadline))"
	)


def test_the_app_fills_the_letter_in_place_of_erpnext(page, documents):
	"""ERPNext's own handler of the form event get_dunning_letter_text would replace the text unasked; it is found and
	replaced, and no other handler of the event is touched."""
	open_form(page, "dunning", documents["marked"])
	assert page.evaluate("() => forderungsbote.letter.erpnext_handlers_removed") == 1


def test_an_edit_in_an_unsaved_form_is_kept_on_a_change_of_language(page, documents):
	new_dunning_with_letter(page, documents)
	page.evaluate("() => { cur_frm.doc.body_text = '<p>Muster-Text von Hand</p>'; }")
	page.evaluate("() => { cur_frm.set_value('language', 'en'); }")
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()
	answer_no(page)
	assert "Muster-Text von Hand" in page.evaluate("() => cur_frm.doc.body_text")


def test_a_saved_edit_is_kept_on_a_change_of_type(page, documents):
	open_form(page, "dunning", documents["edited"])
	before = page.evaluate("() => cur_frm.doc.body_text")
	choose_the_type_again(page, documents)
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()
	answer_no(page)
	assert page.evaluate("() => cur_frm.doc.body_text") == before


def test_a_saved_edit_is_kept_on_a_change_of_language(page, documents):
	open_form(page, "dunning", documents["edited"])
	before = page.evaluate("() => cur_frm.doc.body_text")
	page.evaluate("() => { cur_frm.set_value('language', 'en'); }")
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()
	answer_no(page)
	assert page.evaluate("() => cur_frm.doc.body_text") == before


def test_an_untouched_draft_stays_untouched_after_a_change_of_type(page, documents):
	open_form(page, "dunning", documents["untouched"])
	count = answered(page)
	choose_the_type_again(page, documents)
	page.wait_for_function("(count) => forderungsbote.letter.answered > count", arg=count)
	assert page.locator(".modal.show").count() == 0
	page.evaluate("() => { cur_frm.save(); }")
	page.wait_for_function("() => !cur_frm.is_dirty() && !cur_frm.doc.__unsaved")
	assert page.evaluate("() => cur_frm.doc.letter_outdated") == 0


def act_as_erpnext_with_a_renamed_letter_event(page, refill: bool) -> None:
	"""Stands for a later ERPNext whose handler of the language field refills the letter from another handler than the
	one the app replaces: the app's own fill is off, and where asked a stand-in in ERPNext's place (before the app's
	own handlers of the field) refills the text from the server."""
	page.evaluate(
		"""(refill) => {
			forderungsbote.letter.erpnext_handlers_removed = 0;
			if (refill) {
				const handlers = frappe.ui.form.get_event_handler_list('Dunning', 'language');
				const own = handlers.findIndex((handler) => handler.forderungsbote_letter_check);
				handlers.splice(own, 0, (frm) => {
					frm.call('get_dunning_letter_text').then(() => frm.refresh_fields());
				});
			}
		}""",
		refill,
	)


def settle(page) -> None:
	page.evaluate("() => new Promise((resolve) => frappe.after_ajax(resolve))")


def test_an_edit_survives_an_erpnext_that_renamed_its_letter_event(page, documents):
	new_dunning_with_letter(page, documents)
	act_as_erpnext_with_a_renamed_letter_event(page, refill=True)
	page.evaluate("() => { cur_frm.doc.body_text = '<p>Muster-Text von Hand</p>'; }")
	page.evaluate("() => { cur_frm.set_value('language', 'en'); }")
	page.locator(".modal.show").get_by_text("ersetzen").first.wait_for()
	answer_no(page)
	assert "Muster-Text von Hand" in page.evaluate("() => cur_frm.doc.body_text")


def test_typing_after_no_is_kept(page, documents):
	new_dunning_with_letter(page, documents)
	edit_and_choose_the_type_again(page, documents)
	answer_no(page)
	page.evaluate("() => cur_frm.set_value('body_text', '<p>Muster-Text von Hand, korrigiert</p>')")
	settle(page)
	assert page.locator(".modal.show").count() == 0
	assert "korrigiert" in page.evaluate("() => cur_frm.doc.body_text")


def test_typing_after_a_change_is_kept_where_erpnext_renamed_its_event(page, documents):
	new_dunning_with_letter(page, documents)
	act_as_erpnext_with_a_renamed_letter_event(page, refill=False)
	page.evaluate("() => cur_frm.set_value('body_text', '<p>Muster-Text von Hand</p>')")
	page.evaluate("() => cur_frm.set_value('language', 'en')")
	settle(page)
	page.evaluate("() => cur_frm.set_value('body_text', '<p>Muster-Text von Hand, korrigiert</p>')")
	page.evaluate("() => cur_frm.script_manager.trigger('validate')")
	settle(page)
	assert page.locator(".modal.show").count() == 0
	assert "korrigiert" in page.evaluate("() => cur_frm.doc.body_text")


def test_another_dunning_keeps_its_text_where_erpnext_renamed_its_event(page, documents):
	open_form(page, "dunning", documents["edited"])
	act_as_erpnext_with_a_renamed_letter_event(page, refill=False)
	page.evaluate("() => cur_frm.set_value('language', 'en')")
	settle(page)
	page.evaluate("(name) => { frappe.set_route('Form', 'Dunning', name); }", documents["draft"])
	page.wait_for_function("(name) => cur_frm.doc.name === name", arg=documents["draft"])
	page.evaluate("() => cur_frm.script_manager.trigger('validate')")
	settle(page)
	stored = page.evaluate(
		"async (name) => (await frappe.db.get_value('Dunning', name, 'body_text')).message.body_text",
		documents["draft"],
	)
	assert page.locator(".modal.show").count() == 0
	assert page.evaluate("() => cur_frm.doc.body_text") == stored
