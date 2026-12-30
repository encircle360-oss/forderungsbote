// The German levels as loadable defaults for a company (forderungsbote.dunning_levels.load_german_presets); where an
// app offers dispatch rules, a second dialog offers one for each level that loading creates for the company.
frappe.listview_settings["Dunning Type"] = Object.assign(frappe.listview_settings["Dunning Type"] || {}, {
	onload(listview) {
		const load = (values, chosen) =>
			frappe
				.call({
					method: "forderungsbote.dunning_levels.load_german_presets",
					args: {
						company: values.company,
						income_account: values.income_account,
						dispatch_rules: JSON.stringify(chosen),
					},
				})
				.then(() => listview.refresh());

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
				async (values) => {
					const rules = (await frappe.call("forderungsbote.dunning_levels.dispatch_rules")).message || [];
					if (!rules.length) {
						return load(values, {});
					}
					const titles =
						(
							await frappe.call({
								method: "forderungsbote.dunning_levels.german_level_titles",
								args: { company: values.company },
							})
						).message || [];
					frappe.prompt(
						titles.map((title, index) => ({
							fieldname: `rule_${index}`,
							fieldtype: "Autocomplete",
							options: rules,
							label: __("Dispatch Rule for {0}", [title]),
						})),
						(picked) => {
							const chosen = {};
							titles.forEach((title, index) => {
								if (picked[`rule_${index}`]) {
									chosen[title] = picked[`rule_${index}`];
								}
							});
							load(values, chosen);
						},
						__("Load German Levels"),
					);
				},
				__("Load German Levels"),
			);
		});
	},
});
