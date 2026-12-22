# Ideas

Possible later features. Nothing here is planned or promised.

## Missing theme texts

Show the reviewer, read-only, the texts missing from the store theme's translations, as reported
by Shopify's own theme checker. Nothing in the theme is changed.

## Language model check

Ask a language model about what the current checks cannot understand, such as what a number refers
to. Test cases, all but the last in the sample data:

- "A 2 in 1 jacket" translated as "Una giacca 2 in 1" is right. The quantity check reads "2 in" as
  2 inches and gives two false alarms.
- "waist 32 in" translated as "vita 81 cm" is right, and as "vita 32 cm" is wrong.
- "waist 32 in" translated as "vita 32 pollici" is right. The quantity check knows no units written
  as words, so it gives false alarms.

## Protected names on the page

Add and remove the protected brand and product names from the review page, and store them per store
in the database, in place of the file `protected-names.txt`.
