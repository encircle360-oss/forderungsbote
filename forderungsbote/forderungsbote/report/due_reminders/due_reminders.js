// The cases of a company due for a level on a day with what each Dunning would claim; the selected due ones become
// submitted Dunnings dated as the report shows (forderungsbote.dunning_levels.create_due_dunnings).
frappe.query_reports["Due Reminders"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
		},
		{ fieldname: "date", label: __("Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "minimum", label: __("Minimum Outstanding"), fieldtype: "Currency", default: 1 },
		{ fieldname: "page", label: __("Page"), fieldtype: "Int", default: 1 },
	],
	get_datatable_options(options) {
		return Object.assign(options, { checkboxColumn: true });
	},
	onload(report) {
		report.page.add_inner_button(__("Create and Submit Dunnings"), () => {
			const checked = report.datatable.rowmanager
				.getCheckedRows()
				.map((index) => report.data[index])
				.filter((row) => row.due);
			if (!checked.length) {
				frappe.msgprint(__("Select the cases to dun first."));
				return;
			}
			const customers = new Set(checked.map((row) => row.customer)).size;
			const total_of = (rows) => {
				const sums = {};
				for (const row of rows) {
					const currency = row.dunning_currency || row.currency;
					sums[currency] = (sums[currency] || 0) + (row.grand_total || 0);
				}
				return Object.entries(sums)
					.map(([currency, sum]) => format_currency(sum, currency))
					.join(" + ");
			};
			const total = total_of(checked);
			const question =
				checked.length === 1
					? __("Create and submit 1 Dunning for 1 customer, claiming {0} in total?", [
							total,
						])
					: __("Create and submit {0} Dunnings for {1} customers, claiming {2} in total?", [
							checked.length,
							customers,
							total,
						]);
			const drafts = checked.filter((row) => row.draft);
			if (!drafts.length) {
				frappe.confirm(question, () => create(checked, false));
				return;
			}
			const listed = drafts
				.map(
					(row) =>
						`${frappe.utils.get_form_link("Dunning", row.draft, true)}: ${frappe.datetime.str_to_user(
							row.draft_date
						)}, ${format_currency(row.grand_total || 0, row.dunning_currency || row.currency)}`
				)
				.join("<br>");
			const links = `${listed}<br>${__(
				"The total includes the drafts ({0}); without the tick they are not submitted.",
				[total_of(drafts)]
			)}`;
			const dialog = new frappe.ui.Dialog({
				title: __("Create and Submit Dunnings"),
				fields: [
					{ fieldtype: "HTML", fieldname: "question", options: `<p>${question}</p>` },
					{
						fieldtype: "Check",
						fieldname: "take_drafts",
						label: __("Submit the {0} existing drafts", [drafts.length]),
						description: links,
					},
				],
				primary_action_label: __("Create and Submit"),
				primary_action(values) {
					dialog.hide();
					create(checked, Boolean(values.take_drafts));
				},
			});
			dialog.show();
		});
		const create = (checked, take_drafts) =>
			frappe.call({
				method: "forderungsbote.dunning_levels.create_due_dunnings",
				args: {
					company: report.get_filter_value("company"),
					posting_date: report.get_filter_value("date"),
					take_drafts: take_drafts ? 1 : 0,
					cases: checked.map((row) => ({
						sales_invoice: row.sales_invoice,
						payment_schedules: JSON.parse(row.payment_schedules || "[]"),
						dunning_type: row.dunning_type,
						outstanding: row.outstanding,
						level_reached: row.level_reached,
					})),
				},
				freeze: true,
			}).then((response) => {
				const result = response.message;
				const links = result.created.map((name) => frappe.utils.get_form_link("Dunning", name, true));
				const failed = result.failed.map((row) => `${row[0]}: ${row[2]}`);
				const lost = (result.lost || []).map((name) => __("{0}: undone", [name]));
				const not_run = (result.not_run || []).map((row) => __("{0}: not run, run it again", [row[0]]));
				const lines = [result.message, links.join(", "), ...failed, ...lost, ...not_run].filter(Boolean);
				frappe.msgprint(lines.join("<br>"));
				report.refresh();
			})
			.catch(() => report.refresh());
	},
};
