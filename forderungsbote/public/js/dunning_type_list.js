// The German levels as loadable defaults for a company (forderungsbote.dunning_levels.load_german_presets); where an
// app offers dispatch rules, the dialog offers one per level for its sending actions.
frappe.listview_settings["Dunning Type"] = Object.assign(frappe.listview_settings["Dunning Type"] || {}, {
	onload(listview) {
		listview.page.add_inner_button(__("Load German Levels"), async () => {
			const rules = (await frappe.call("forderungsbote.dunning_levels.dispatch_rules")).message || [];
			const titles = rules.length
				? (await frappe.call("forderungsbote.dunning_levels.german_level_titles")).message || []
				: [];
			const fields = [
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
				...titles.map((title, index) => ({
					fieldname: `rule_${index}`,
					fieldtype: "Autocomplete",
					options: rules,
					label: __("Dispatch Rule for {0}", [title]),
				})),
			];
			frappe.prompt(
				fields,
				(values) => {
					const chosen = {};
					titles.forEach((title, index) => {
						if (values[`rule_${index}`]) {
							chosen[title] = values[`rule_${index}`];
						}
					});
					frappe.call({
						method: "forderungsbote.dunning_levels.load_german_presets",
						args: {
							company: values.company,
							income_account: values.income_account,
							dispatch_rules: JSON.stringify(chosen),
						},
					}).then(() => listview.refresh());
				},
				__("Load German Levels"),
			);
		});
	},
});
