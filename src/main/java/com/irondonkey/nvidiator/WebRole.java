// Nvidiator Android: Firefox's names for the parts of a web page, in Chromium's words.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

final class WebRole {
	private WebRole() {}

	/** Everything that reads a web role knows Chromium's names, so Firefox's are translated once,
	 *  here. A name both browsers share, or one nothing asks about, comes back unchanged. */
	static String fromGecko(String role, boolean roleDescription, boolean contentDescription) {
		// Up to Firefox 162 a heading or a named landmark arrives without a role, only described in
		// the user's language. Of the two, only a heading has its name as the content description.
		if (role.isEmpty()) return !roleDescription ? "" : contentDescription ? "heading" : "landmark";
		switch (role) {
			case "pushbutton": case "summary": return "button";
			case "buttonmenu": case "buttondropdown": return "popupbutton";
			case "toggle button": return "togglebutton";
			case "checkbutton": return "checkbox";
			case "graphic": return "image";
			case "entry": case "password text": return "textfield";
			case "editcombobox": return "textfieldwithcombobox";
			case "combobox list": return "listbox";
			case "combobox option": case "listbox option": case "listbox rich option": case "check rich option":
				return "listboxoption";
			case "definitionlist": return "list";
			case "tree table": return "table";
			case "pagetab": return "tab";
			case "pagetablist": return "tablist";
			case "propertypage": return "tabpanel";
			case "outline": return "tree";
			case "outlineitem": return "treeitem";
			case "menupopup": return "menu";
			case "parent menuitem": return "menuitem";
			case "check menu item": return "menuitemcheckbox";
			case "radio menu item": return "menuitemradio";
			case "statusbar": return "status";
			case "grouping": return "group";
			case "internal frame": return "iframe";
			case "document": return "rootwebarea";
			case "label": return "labeltext";
			case "text leaf": return "statictext";
			default: return role;
		}
	}
}
