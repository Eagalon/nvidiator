# What's new, from the original author

What is new in the original author's Nvidiator, as he describes it, kept as a plain list of
changes so each one can be implemented here. It names no version and says nothing about a
release.

- Object navigation on touch can now follow the object tree, as NVDA's touch screen does: swipe
 right and left for the next and previous object at the same level, swipe up for the containing
 object, and swipe down for the first contained object. Empty layout containers are skipped, as in
 NVDA's simple review. Turn it on in Settings, Touch interaction, or with a three-finger double tap
 and hold; the flat list stays the default.
- Web mode, NVDA's browse mode for web pages: on a page, swipe up or down to choose what to move by
 (headings, links, buttons, form fields, landmarks, edit fields, lists, list items, tables,
 graphics, check boxes, combo boxes, radio buttons, text after links, or heading levels 1 to 6),
 then swipe right or left to move. NVDA+Space, focus mode, turns it off for typing. It plays NVDA's
 browse mode sound on entering a page. Web mode is on by default; change it in Settings, Navigation,
 or with a four-finger triple tap.
- The elements list, as in NVDA (NVDA+F7, or a two-finger double tap and hold): the links, headings,
 form fields, buttons and landmarks of the page, with a filter, Move to and Activate.
- New single-letter keys from NVDA's browse mode: 1 to 6 for heading levels, and N for text after
 links.
- Turning the screen reader off now removes its notification and stops its service completely. A
 notification left behind earlier is removed when Nvidiator starts with the screen reader off.
- Add-on development on the phone, in Tools, Add-on development: a new add-on project laid out like
 NVDA's add-on template, as a global plugin or a synthesizer driver; a code editor with Go to line
 and Check for errors; a manifest editor; building the .nvda-addon package; Install and test, with
 the full error if the add-on fails to start; Share add-on package; and Publish to the Add-on Store,
 which fills in NV Access's submission form.
- NVDA's Developer Scratchpad: Settings, Advanced, Enable loading custom code from Developer
 Scratchpad directory, off by default as in NVDA, and a button that opens the scratchpad folder.
- More of NVDA's modules for add-ons: aria, colors, exceptions and l10nUtil are real ports now
 instead of stand-ins.
