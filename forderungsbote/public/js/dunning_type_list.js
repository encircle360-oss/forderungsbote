// The German levels as loadable defaults for a company (forderungsbote.dunning_levels.load_german_presets); where an
// app offers dispatch rules, a second dialog offers one for each level that loading creates for the company.
frappe.listview_settings["Dunning Type"] = Object.assign(frappe.listview_settings["Dunning Type"] || {}, {
	onload(listview) {
		const load = async (values, chosen) => {
			try {
				const response = await frappe.call({
					method: "forderungsbote.dunning_levels.load_german_presets",
					args: {
						company: values.company,
						income_account: values.income_account,
						dispatch_rules: JSON.stringify(chosen),
						take_default: values.take_default ? 1 : 0,
						written_in: values.written_in || null,
						reset_languages: JSON.stringify(values.reset_languages || []),
					},
				});
				listview.refresh();
			} catch (error) {
				// The server has shown why; nothing is left to handle here.
			}
		};

		const ask_language = async (values) => {
			try {
				const choice = (
					await frappe.call({
						method: "forderungsbote.dunning_levels.takeover_choice",
						args: { company: values.company },
					})
				).message;
				const fields = [];
				if (choice.has_texts) {
					fields.push({
						fieldname: "written_in",
						fieldtype: "Select",
						options: choice.languages,
						default: choice.default,
						reqd: 1,
						label: __("Language the existing texts are written in"),
						description: __(
							"The print app kept texts or titles of its own for this company; they are taken over only into the letters in this language."
						),
					});
				}
				if (choice.has_levels) {
					fields.push({
						fieldname: "reset_languages",
						fieldtype: "MultiCheck",
						options: choice.languages.map((language) => ({ label: language.label, value: language.value })),
						label: __("Set the texts of the existing levels anew from the preset"),
						description: __("Only for the languages ticked; texts edited on the levels and texts taken over from the print app are replaced too."),
					});
				}
				if (!fields.length) {
					return ask_rules(values);
				}
				frappe.prompt(
					fields,
					(picked) => ask_rules(Object.assign(values, picked)),
					__("Load German Levels"),
					__("Next"),
				);
			} catch (error) {
				// The server has shown why; nothing is left to handle here.
			}
		};

		const ask_rules = async (values) => {
			try {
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
					__("Load"),
				);
			} catch (error) {
				// The server has shown why; nothing is left to handle here.
			}
		};

		listview.page.add_inner_button(__("Load German Levels"), () => {
			const dialog = frappe.prompt(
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
						get_query: () => ({
							filters: { root_type: "Income", is_group: 0, company: dialog.get_value("company") },
						}),
					},
					{
						fieldname: "take_default",
						fieldtype: "Check",
						label: __("Make the payment reminder the default Dunning Type of the company"),
						description: __(
							"A Dunning made from an invoice starts with the default type; a default type without a level loses its default."
						),
					},
				],
				ask_language,
				__("Load German Levels"),
				__("Load"),
			);
		});
	},
});
