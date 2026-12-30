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
			frappe.call({
				method: "forderungsbote.dunning_levels.create_due_dunnings",
				args: {
					company: report.get_filter_value("company"),
					posting_date: report.get_filter_value("date"),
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
				const failed = response.message.failed.map((row) => `${row[0]}: ${row[2]}`).join("<br>");
				frappe.msgprint(response.message.message + (failed ? `<br>${failed}` : ""));
				report.refresh();
			});
		});
	},
};
