# Analysis

## Repository and Environment

- The project uses `uv` and a Python 3.13 virtual environment.
- Installed and configured dependencies include `lxml`, `pydantic`, `pytest`, and `flake8`.
- The repository root contains `data/`, `example/`, `schema/`, `pyproject.toml`, and `.flake8`.
- `.venv` and Python cache/build artifacts are excluded by `.gitignore`.
- The initial project structure is committed on the `main` branch in commit `7b9c8a4`.
- Analysis work is being performed on a branch named `agent-analysis`.

## TEI Example

The supplied example is `example/Insel-03-01-01.xml`.

- It is well-formed XML and uses the TEI P5 namespace `http://www.tei-c.org/ns/1.0`.
- Its document root is `<TEI>`.
- A structural inspection found 3,241 TEI-namespaced elements.
- Important structural elements include `teiHeader`, `text`, `front`, `body`, `div`, `p`, `lb`, `pb`, `head`, `table`, `row`, `cell`, `hi`, `name`, `rs`, `date`, `metamark`, `milestone`, `titlePage`, and `titlePart`.
- The example combines metadata in `teiHeader` with front matter and body content in `text`.
- Repeated page boundaries and line breaks indicate that page/layout fidelity is represented as TEI milestones and text structure.

## Insel Schema

- The base validation schema is `schema/Insel.rng`.
- A Relax NG compilation was attempted with `lxml.etree.RelaxNG`; validation did not complete within a 10-minute timeout.
- This prevents a definitive conclusion from this analysis pass about the sample's current validation status. The timeout is most likely caused by the size or complexity of the generated schema, but that hypothesis has not yet been measured or proved.
- `schema/tei_all.rng` is also present and may provide a broader TEI P5 reference, while `Insel.rng` is the project-specific prerequisite named in the workflow.

## OCR Input Data

- OCR data currently includes `AK-01` and `WR-03-02`.
- The workflow filename rule accepts `PREFIX-XX-XX_aXXXX.xml`, `PREFIX-XX-XX_nXXXX.xml`, and `PREFIX-XX-XX_iXXXX.xml`, where `PREFIX` and numeric suffix portions are non-empty.
- `AK-01` has 745 XML files; 128 `a`-numbered and 612 `n`-numbered files qualify, while 5 are unmatched support files.
- `WR-03-02` has 336 numbered `n`-numbered PAGE XML files and 336 qualify under the `n` pattern.
- Unknown OCR tags in `WR-03-02` were reviewed and mapped where an appropriate TEI element was specified; remaining unmapped inline elements use the generic `<rs type="TAGNAME">` fallback.
- All 740 qualified files were parsed successfully and have `<PAGE>` as the root element.
- Both page-number styles belong to the processing queue. The `a`/`n` distinction should be preserved in source metadata but must not be used to exclude files.
- The qualified files are legacy OCR/PAGE XML, not TEI XML. They use elements such as `NAV_HEADER`, `DIV_START`, `DIV_END`, `P`, `LE`, `DATE`, `DATERANGE`, `TABLE`, `ROW`, `CELL`, `HYPH1`, `HYPH2`, `TITLE`, `TITLEPART`, `I`, `LANG`, `SPC`, `HD`, and `CTEXT`.
- Each qualified file contains navigation metadata and publication date fields in `NAV_HEADER`.

### Common OCR Patterns

- Lines are separated by `<LE/>` elements.
- Bold or emphasized text appears through `<B>`, `<I>`, and similar wrappers.
- Tables and table rows are encoded with `TABLE`, `ROW`, and `CELL`.
- Divisions are opened and closed with `DIV_START` and `DIV_END`, with category attributes such as `cat` and prose/issue attributes on `DIV_START`.
- Hyphenation is represented by paired `<HYPH1>` and `<HYPH2>` elements.
- Dates and date ranges use `DATE` and `DATERANGE`.
- Inline layout or text classes include `LANG`, `SPC`, `HD`, `CTEXT`, `AQ`, `TAB`, and `SYMBOL`.

## Robustness and Validation Requirements

- Input discovery must use exact filename matching, not merely XML extension matching.
- XML parsing should disable network access and external entity resolution.
- The workflow should reject or report malformed XML while continuing to process other files.
- Legacy OCR text must be normalized into TEI text plus `lb`, `hi`, `table`, `date`, and division structures without losing navigation or publication metadata.
- A customized ODD should retain only the TEI structures needed for this workflow and should produce a usable Relax NG validation copy.
- Schema validation should be separated from document parsing so one invalid result is reported precisely with the source file and Relax NG error log.
- Tests should cover the filename filter, an empty or malformed OCR file, representative division/table/date/hyphenation cases, TEI document creation, and validation against the customized schema.

## Implementation and Validation Findings

- Implemented source discovery for `_a`, `_n`, and `_i` filename forms and issue grouping by `PREFIX-XX-XX`.
- Implemented merged PAGE-to-TEI conversion with article `<div>` classification, `pb/@facs`, `lb` word-break attributes, paragraph indentation, entity `<rs>` tags, and WR-03-02 element mappings.
- Added `schema/Insel-custom.odd` as the documented customization and `schema/Insel-custom.rng` as the lightweight validation copy.
- The implementation is committed on `agent-analysis`.
- Full discovery found 1,076 matched OCR sources across 60 magazine issue groups.
- Batch in-memory merge and validation produced 60 valid issue documents and 0 invalid issue documents.
- The batch produced 19 conversion warnings, primarily for unbalanced legacy `DIV_START`/`DIV_END` structures.
- The pytest suite passes with 6 tests, and flake8 passes for the workflow, CLI, and tests.

## Paragraph ID Post-Processing

- The generated TEI/XML files in `output/` contain paragraph identifiers stored in `p/@ana` using the OCR/legacy form `P:parID=xxxx`.
- This identifier is paragraph-specific metadata and should be represented by the TEI global `xml:id` attribute rather than retained as a paragraph analysis value.
- The legacy identifier text is extracted after `P:parID=`. Numeric IDs are prefixed to produce a valid XML NCName, for example `P:parID=04439` becomes `xml:id="p_04439"`; valid NCName values are preserved unchanged.
- `xml:id` values must be unique within each XML document. Duplicate or malformed identifiers should be reported and handled without silently overwriting existing paragraph IDs.
- If `p/@ana` contains only a paragraph-ID token, the attribute should be removed completely.
- If `p/@ana` contains additional whitespace-separated values, only the `P:parID=xxxx` token should be removed and the remaining values should be preserved in their original whitespace-separated form.
- Other elements' `ana` attributes must not be changed. The post-processing scope is limited to `<p>` elements whose `ana` value contains the exact `P:parID=` token pattern.
- The operation should be performed across `output/**/*.xml`, using parser-based XML rewriting rather than text replacement, to preserve namespace handling and document structure.

## Legacy ID Attributes on Tables, Titles, and Other Elements

- Legacy OCR identifiers stored in `@ana` may use element-specific forms such as `TABLE:parID=<value>` and `TITLE:titleID=<value>`.
- The identifier value after `=` is the TEI `xml:id` value. Remove the legacy identifying token and its prefix from `@ana`; do not retain the prefix or a redundant copy of the value in `@ana`.
- Examples:
  - `table ana="TABLE:parID=06119"` becomes `table xml:id="table_06119"` with no `ana` attribute.
  - `title ana="TITLE:titleID=tiID_2434_00277"` becomes `title xml:id="tiID_2434_00277"` with no `ana` attribute.
- Numeric legacy values are prefixed with the normalized element name because XML `xml:id` values must be NCNames and cannot begin with a digit. If the legacy value is already a valid NCName, it is used unchanged.
- Apply the same general `*:parID=<value>` and `*:titleID=<value>` rule to any TEI element that carries exactly such an ID token, including `<lg>`, while preserving the element's existing TEI structure and attributes.
- If `@ana` contains additional whitespace-separated values, remove only the matching ID token and preserve the remaining values exactly in first-occurrence order.
- If an element already has `xml:id`, preserve it and report a conflict rather than replacing it.
- Report malformed or ambiguous ID tokens, duplicate resulting `xml:id` values, and existing-ID conflicts; do not infer an identifier or silently overwrite evidence.

## Division Analysis Attribute Post-Processing

- TEI `<div>` elements may contain multiple whitespace-separated values in `@ana`, for example `mixed DIV_START:cat=imprint`.
- `DIV_START:cat=...` is redundant legacy metadata: the corresponding category is already represented by `div/@type` (for example `cat="imprint"` as `type="imprint"`).
- `DIV_START:type=...` is also redundant legacy metadata when it reflects the division's existing type or analysis classification. It should not be repeated in `@ana`.
- Duplicate whitespace-separated values in `div/@ana` should be removed, preserving the first occurrence only.
- Remove only redundant or duplicate tokens. Preserve meaningful distinct analysis values such as `mixed`, `performance`, `prose`, or `verse`.
- If no meaningful `@ana` tokens remain after cleanup, remove `@ana` completely.
- This cleanup is limited to `<div>` elements and their whitespace-separated `@ana` values and redundant `@source` metadata. However, `div/@type` is corrected when a `DIV_START:cat=<value>` token provides a category: `@type` must match `<value>` because the category is the division's authoritative classification.
- Processing should detect malformed or ambiguous legacy tokens, report them, and leave their handling conservative unless the category can be matched directly to `@type` or identified as duplicate information.
- TEI `<div>` elements may also carry a legacy `@source` attribute pointing to an OCR page and `DIV_END` ID, such as `WR-03-02-20_n0488.xml#//DIV_END[@divEndID='...']`.
- These `div/@source` values are conversion-specific legacy references that are redundant for the cleaned post-processing output and should be removed from every `<div>`.
- Removing `div/@source` must not affect `<pb/@facs>`, `@xml:id`, `@type`, `@ana`, or any other TEI attributes.
- The OCR category in `DIV_START:cat=<value>` is authoritative for post-processing: if `div/@type` differs from `<value>`, set `div/@type` to `<value>`.
- Example: `ana="prose DIV_START:cat=speech DIV_START:type=prose"` with `type="chapter"` must become `type="speech"`, followed by removal of the legacy `DIV_START:*` tokens while preserving `ana="prose"`.
- `DIV_START:type=<value>` must not override `DIV_START:cat=<value>` or otherwise change `@type`.
- If no valid `DIV_START:cat=<value>` token exists, preserve `div/@type` and apply only the general duplicate/legacy cleanup rules.
- The corrected `@type` value is then used by subsequent person/cast-list and validation processing.

## Person and Cast List Post-Processing

- TEI `<div type="persList">` elements are legacy list containers and are not the final TEI representation for the person/cast list.
- The final TEI structure is either:
  - `<listPerson><person>…</person>…</listPerson>` for a general person list; or
  - `<castList><castItem>…</castItem>…</castList>` when the `persList` belongs to performance content.
- Determine the applicable list type from ancestry: if the `<div type="persList">` is contained by another TEI `<div>` whose whitespace-separated `@ana` contains `performance`, use `castList`; otherwise use `listPerson`.
- The existing generated corpus demonstrates this distinction: a `persList` nested within `div type="chapter" ana="performance"` should be converted to `<castList>`, while an isolated `persList` or a persList without a performance-`ana` ancestor should become `<listPerson>`.
- For both list types, replace the `persList` container with the selected TEI list element, preserving its meaningful global attributes and converted child content.
- Remove the legacy `div/@type="persList"` container; do not retain it as a wrapper around `listPerson` or `castList`.
- Preserve the list heading, if present, as a TEI `<head>` rather than an arbitrary paragraph or generic `<rs>`.
- Convert person-list entries to TEI `<person>` elements. Convert performance/cast-list entries to TEI `<castItem>` elements.
- Existing `<rs type="person">` entries should be preserved as evidence but normalized into the new entry structure: for `listPerson`, each entry becomes `<person>` containing the person's text or nested inline content; for `castList`, each entry becomes `<castItem>` containing the role text or nested inline content.
- Line-break `<lb/>` milestones separating list entries must not become duplicate text or remain inside a single entry. One entry per logical OCR list line should be created, using the existing `<lb/>` boundaries to split entries.
- Ambiguous list contents that cannot be confidently divided into entries should remain as nested TEI content and be reported rather than invented or flattened.
- Global `xml:id`, `rend`, and other valid TEI attributes on the source `persList` should be retained where supported; legacy `ana`, `source`, and redundant `DIV_START:*` metadata are handled by the separate cleanup rules.
- Existing `<listPerson>` elements also require a performance-context check: if a `listPerson` is already present and is contained by an ancestor `<div>` with exact `ana="performance"` in its whitespace-separated analysis values, convert it to `<castList>`.
- Under that conversion, direct or nested `<person>` entries beneath the `<listPerson>` become `<castItem>` entries, while headings and other supported TEI content remain in the `<castList>`.

## SPC-to-Spaced Emphasis Post-Processing

- TEI `<rs type="SPC">` elements in the generated corpus are legacy formatting markers, not semantic named entities.
- These elements should be transformed into TEI emphasis markup: replace each `<rs type="SPC">` with `<hi rend="spaced">`.
- Preserve the complete textual and nested inline content of the source `<rs>` element inside `<hi rend="spaced">`.
- Preserve valid existing global/formatting attributes where supported. Remove the legacy `rs/@type="SPC"` because it is replaced by `hi/@rend="spaced"`.
- Do not apply this conversion to `<rs>` elements with other `@type` values, including semantic person, place, work, or organization annotations.
- If an `<rs type="SPC">` has a meaningful supported attribute such as `xml:id`, preserve it on the replacement `<hi>`; legacy source-only or unrecognized attributes should follow the project attribute-retention policy.
- Apply the transformation at any document position, including inside paragraphs, headings, person/cast-list entries, tables, and nested inline markup.
- Splitting or flattening nested text must be avoided; the `<rs>` wrapper is replaced in place.

## SYMBOL-to-Milestone Post-Processing

- TEI `<rs type="SYMBOL" ana="SYMBOL:type=<value>">` elements are legacy symbol markers, not semantic named entities.
- Replace each matching element in place with `<milestone type="<value>" ana="symbol">`.
- Extract `<value>` only from the whitespace-separated `SYMBOL:type=<value>` token in `@ana`; use it as `milestone/@type`.
- Remove only the processed `SYMBOL:type=<value>` token from `@ana`.
- Set the replacement's `ana` attribute to lowercase `symbol` plus all remaining whitespace-separated `SYMBOL:*` tokens that are not `SYMBOL:type=<value>`, preserving their original token text and value.
- `SYMBOL:type=undefined` is also a valid conversion case. It becomes `<milestone type="undefined" ana="symbol ...">`; `undefined` is preserved as the explicit OCR-derived type rather than removed or guessed.
- Example: `ana="SYMBOL:num=2 SYMBOL:type=undefined"` produces `<milestone type="undefined" ana="symbol SYMBOL:num=2"/>`.
- If no meaningful `SYMBOL:type=<value>` token exists, leave the `<rs type="SYMBOL">` element unchanged and preserve all of its original `@ana` tokens for review rather than inventing a milestone type.
- Preserve valid TEI/global attributes supported on `<milestone>` where applicable; remove `rs/@type` and the legacy symbol metadata from the replacement.
- Apply the conversion at every document position, including paragraphs, verse lines, headings, tables, and nested inline content.
- Preserve text, tail, and nested child content by replacing the wrapper in place without duplication. Symbol OCR elements in the corpus are expected to be milestones and may be empty elements.
- Do not transform `<rs>` elements with other `@type` values or existing `<milestone>` elements.

## hi Language Analysis Post-Processing

- TEI `<hi>` elements may contain legacy language metadata in `@ana`, for example `LANG:iso=fr`, while the actual language is already represented by `@xml:lang="fr"`.
- For each `<hi>`, inspect whitespace-separated `@ana` tokens for `LANG:iso=<value>`.
- If `hi/@xml:lang` exists and is exactly equal to `<value>`, remove the matching `LANG:iso=<value>` token from `@ana`.
  - If no other `@ana` tokens remain, delete `@ana`.
  - If other whitespace-separated values remain, preserve them in their original order and rejoin them with single spaces.
- Do not alter `hi/@xml:lang`.
- If `hi/@xml:lang` exists but differs from `<value>`, preserve both values and report a language-metadata conflict rather than choosing or overwriting one.
- If `@xml:lang` is absent, preserve `LANG:iso=<value>` and report that the legacy language token could not be validated against an existing TEI language attribute.
- Malformed or ambiguous `LANG:iso` tokens should remain unchanged and be reported; do not infer a language code.
- Apply the rule only to `<hi>` elements and matching `LANG:iso=<value>` tokens; it must not change `@ana` on other elements or remove unrelated analysis values.

## fw Forme/Running-Title Metadata Post-Processing

- TEI `<fw>` elements may carry legacy OCR metadata in `@ana`, for example `FT:num=562 FT:c_text=— 562 —`.
- `FT:num=<value>` is a page/form number and must become `fw/@n="<value>"`.
- `FT:c_text=<value>` is the rendered form-work text and must become the text content of the `<fw>` element, for example `<fw n="562" type="pn">— 562 —</fw>`.
- Because `FT:c_text=<value>` may contain whitespace, parse it as the remainder of the legacy metadata value after the `FT:c_text=` marker rather than splitting it into separate whitespace tokens.
- Remove only the processed `FT:num=...` and `FT:c_text=...` metadata from `@ana`.
- If no unrelated `@ana` tokens remain, remove `@ana` completely.
- If unrelated whitespace-separated values remain, preserve them in their original order and rejoin them with single spaces.
- If `<fw>` already contains text or child content and `FT:c_text=...` is present, do not overwrite or append content silently; report a content conflict and preserve existing content.
- If `fw/@n` already exists and differs from `FT:num=<value>`, preserve the existing `@n` and report a conflict instead of overwriting it.
- Malformed or ambiguous `FT:num`/`FT:c_text` values should remain in `@ana` and be reported rather than partially guessed.
- Apply the rule only to `<fw>` elements and matching legacy `FT:*` metadata.

## Open Verification Items

- The full generated `Insel.rng` did not complete Relax NG compilation within the environment timeout. The custom validation copy is therefore intentionally lightweight and permissive while preserving TEI structure and OCR output attributes.
- A future step may compile a more complete ODD-based Insel customization if a TEI ODD compiler is available.
