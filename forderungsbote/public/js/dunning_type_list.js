// The German levels as loadable defaults for a company (forderungsbote.dunning_levels.load_german_presets).
frappe.listview_settings["Dunning Type"] = Object.assign(frappe.listview_settings["Dunning Type"] || {}, {
	onload(listview) {
		listview.page.add_inner_button(__("Load German Levels"), () => {
			frappe.prompt(
				[
					{
						fieldname: "company",
						fieldtype: "Link",
						options: "Company",
						label: __("Company"),
						reqd: 1,
						default: frappe.defaults.get_user_default("Company"),
					},
					{
						fieldname: "income_account",
						fieldtype: "Link",
						options: "Account",
						label: __("Income Account"),
						get_query: () => ({ filters: { root_type: "Income", is_group: 0 } }),
					},
				],
				(values) => {
					frappe.call({
						method: "forderungsbote.dunning_levels.load_german_presets",
						args: values,
					}).then(() => listview.refresh());
				},
				__("Load German Levels"),
			);
		});
	},
});
