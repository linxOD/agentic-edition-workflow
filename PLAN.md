# Implementation Plan

## Objective

Build a robust Python workflow that discovers legacy OCR/PAGE XML documents, converts them into TEI P5 annotations, validates the results against a project-specific ODD customization, and verifies behavior with pytest.

## 1. Input Discovery

1. Search `data/` recursively for XML files.
2. Match source names exactly against the accepted numbered-page filename forms:
   - `PREFIX-XX-XX_aXXXX.xml`
   - `PREFIX-XX-XX_nXXXX.xml`
  - `PREFIX-XX-XX_iXXXX.xml`
3. Use a Pydantic model for each discovered source, including its path, prefix, section, page number style, and numeric page identifier.
4. Group the matched sources into magazine issues using `PREFIX-XX-XX`, excluding only the `_aXXXX`, `_nXXXX`, or `_iXXXX` page suffix.
5. Sort each issue's matched files deterministically by the source page identifier and path.
6. Ignore unmatched XML files and do not treat filename matching as XML validity.

## 2. XML Parsing and Fault Handling

1. Parse PAGE XML with `lxml.etree` using external entity resolution disabled and network access disabled.
2. Verify that the root element is `PAGE` and report unsupported or malformed roots as source-specific errors.
3. Catch `XMLSyntaxError` and continue processing the remaining files in batch mode.
4. Preserve navigation metadata from `NAV_HEADER`, publication date fields, and source file identity.
5. Record warnings for unknown or unhandled legacy elements instead of silently losing content.

## 3. Legacy OCR to TEI Conversion

1. Create one TEI P5 document for each magazine issue, merging all matched PAGE sources in that issue (`PREFIX-XX-XX`) into the same `TEI` document.
   - Name the merged output `PREFIX-XX-XX.xml`, for example `AK-01-01.xml`.
   - `teiHeader` contains the issue-level source identity, publication metadata, conversion metadata, and a list of merged source page filenames.
   - `text/front` or `text/body` contain the converted issue content in deterministic page order.
   - Insert a TEI `<pb/>` at the start of each source PAGE document.
   - Set `pb/@facs` to the filename of the source XML page as it is included in the merged issue, for example `facs="AK-01-01_n0001.xml"` or `facs="AK-01-00_a0003.xml"`.
   - Do not use the merged issue output filename in every `pb/@facs`; `facs` identifies the page source filename that begins the new page.
2. Convert line separators and word breaks:
   - `<LE/>` becomes a TEI `<lb/>` element.
  - Inspect each OCR line before `<LE/>` for a word-break indicator. If the line ends in `-`, `=`, or a `<HYPH1>` contains one of these indicators at the line-end, set the following `<lb>` to `break="no"`.
  - Classify the indicator from `schema/Insel.rng`'s `<lb>` vocabulary: a single dash `-` is `type="s"`; a double dash `--` or a single `=` used as the OCR double-dash indicator is `type="d"`.
  - Remove the OCR separator character from the normalized TEI text instead of emitting it as visible prose; retain the complete continuation from `HYPH1/@cont` and `HYPH2` only for word reconstruction or metadata, without duplicating source text.
  - A normal `<LE/>` without an end-of-line word-break indicator becomes `<lb/>` with neither `break` nor `type`.
  - When a `HYPH1`/`HYPH2` pair is present, the following `lb` is the boundary between the split halves; keep `break="no"` and `type` on that `lb`, and close or reopen inline entities safely across the boundary.
  - Preserve continuations marked by `HYPH1`/`HYPH2` without inventing source text.
3. Convert text and emphasis:
   - `<P>` becomes `<p>`.
   - If the first child of `<P>` is a self-closing `<TAB/>`, set `p/@rend="indent"` and remove the `<TAB/>` element from visible text. Use the schema value `indent` (the requested spelling `ident` is not an Insel schema value).
   - Apply indentation only when `<TAB/>` occurs at the beginning of `<P>` (allowing XML whitespace to be ignored). A `<TAB/>` later in a paragraph is layout metadata, not a paragraph indentation, and should be handled as a warning or separate inline layout signal rather than setting `p/@rend`.
   - `<B>` becomes `<hi rend="bold">`.
   - `<I>` becomes `<hi rend="italic">`.
   - Known inline classes use TEI `<hi>` with a documented `rend` value where appropriate.
   - `<AUCTOR>` becomes TEI `<rs type="person" subtype="author">`.
   - If `<AUCTOR>` has a `type` attribute, map that value to the TEI `subtype` attribute in preference to `subtype="author"`; for example, `type="editor"` becomes `subtype="editor"`.
   - Preserve nested `<SPC>` and other inline formatting inside `<rs>`.
   - If no `type` value is available, use `subtype="author"` as the default.
4. Identify and tag article entities:
   - Wrap each identified person, place, organization, work, event, object, or other named entity in TEI `<rs>`; set `rs/@type` to the entity category and `rs/@subtype` to a role only when it is evidenced by the text.
   - Give priority to explicit OCR entity markup: `<AUCTOR>` maps to `type="person"` and its role subtype; `<PERS>` maps to `type="person"` and may use a role subtype when the surrounding text provides one; `<SOURCE>` maps to `type="bibl"` or `type="work"` according to the source context.
   - Identify place names and tag them as `type="place"`; use `subtype="country"`, `subtype="city"`, `subtype="region"`, or another specific role only when the name can be classified reliably.
   - Identify organization names, publications, works, events, and persons from textual context or, if implemented, a configured NER/gazetteer source. Do not invent entities or roles that are not supported by the OCR text or explicit markup.
   - Use role subtypes for evidenced relationships, for example `subtype="author"`, `subtype="editor"`, `subtype="translator"`, `subtype="publisher"`, or `subtype="character"`. Use no `subtype` when no role is applicable or cannot be determined.
   - For `AUCTOR/@type` values, translate the role directly into `subtype` while keeping `type="person"`; for example, `editor` or `translator` becomes the matching subtype.
   - Preserve exact OCR text and nested inline formatting inside `<rs>`; normalize only attributes, and retain ambiguity in warnings rather than overwriting it.
   - Run entity tagging inside each classified article and avoid tagging text outside an article; deduplicate repeated mentions only if that is a separate explicit identifier/linking design, otherwise create an independent `<rs>` per mention.
   - Record low-confidence or ambiguous entities as conversion warnings unless the configured NER model reports enough evidence to tag them confidently.
5. Convert tables:
   - `TABLE` becomes `table`.
   - `ROW` becomes `row`.
   - `CELL` becomes `cell`.
   - Preserve text and nested line breaks inside cells.
6. Convert dates:
   - `DATE` becomes `date` and uses a normalized `when` attribute when a normalized date can be derived.
   - `DATERANGE` becomes `date` with `from`/`to` attributes when derivable.
7. Classify and convert article divisions:
  - Every OCR article must be wrapped in a TEI `<div>` and must receive an article classification in `div/@type`; no article may remain in an unwrapped paragraph stream.
  - Track nested `DIV_START`/`DIV_END` pairs with a stack and use an explicit article boundary when `DIV_START` introduces content such as an article, title, poem, review, letter, or performance.
  - `DIV_START` and `DIV_END` are structural article delimiters, not OCR entities and never candidates for generic `<rs>` fallback mapping.
  - Create exactly one TEI `<div>` for each `DIV_START` and close it at the corresponding `DIV_END`; do not create an `<rs>` element for either delimiter or wrap the article in `<rs>`.
  - Derive the article classification primarily from `DIV_START/@cat` and, when present, from `DIV_START/@type` or recognized title metadata.
  - Use the schema-approved `div/@type` values from `schema/Insel.rng` whenever the OCR category matches exactly, including `act`, `scene`, `chapter`, `contents`, `dedication`, `masthead`, `advertisement`, `editorialStatement`, `halftitle`, `head`, `imprint`, `index`, `issue`, `letter`, `preface`, `review`, `compTitle`, and `song`.
  - Map OCR categories to the closest schema category or TEI analytic category rather than silently dropping classification. Examples:
    - `cat="speech"` → `type="speech"` only if the customized ODD adds that workflow value; otherwise use `type="chapter"` with `ana="prose"` and a warning.
    - performance content → `ana="performance"`; use `type="scene"` or `type="act"` when act/scene structure is available.
    - prose content → `ana="prose"`; verse content → `ana="verse"`; mixed content → `ana="mixed"`.
  - Preserve an unrecognized `cat` value as `type="<normalized-category>"` in a customized ODD that permits additional workflow types, and record a `conversion-warning` because it is outside the current base Insel enum.
  - For a `DIV_START` with no category, infer a temporary classification from title/byline/layout context; if classification remains unknown, use `type="chapter"` with `ana="mixed"` and record a warning. This fallback is not evidence that the article type is a chapter; it keeps output schema-valid while preserving uncertainty.
  - Raise a source-specific warning for unbalanced or missing article boundaries rather than emitting unclassified article text silently.
8. Convert known title and layout elements (`TITLE`, `TITLEPART`, `AUCTOR`, `HD`, `SPC`, `TAB`, `SYMBOL`, `LANG`, and `AQ`) to TEI where they have direct equivalents.
   - Add the magazine-specific mappings identified from `WR-03-02`: `<ADD>` → `add`, `<CAPTION>` → `figDesc`, `<CTEXT>` → `head`, `<ERR>` → `sic`, `<FT>` → `fw`, `<FORMULA>` → `formula`, `<IMG>` → `figure`, `<L>` → `l`, `<LG>` → `lg`, `<SD>` → `stage`, `<SEPARATOR>` → `milestone`, `<SIGNATURE>` → `signed`, `<SPAN>` → `seg`, `<SPK>` → `sp`, `<SUP>` → `hi rend="sup"`, `<HR/>` → `milestone`, and `<FN>` → `note`.
   - Preserve source attributes as data when converting every mapped element. Copy an attribute to the corresponding TEI attribute when it is valid on the target element. For attributes without a direct TEI equivalent, retain their original name and value in source metadata (`LegacyAttribute`) and/or TEI `@ana`/`@source` references; never silently discard attribute values.
   - Apply the same attribute-preservation rule to nested and fallback mappings, including `<CTEXT>`, `<ERR>`, `<IMG>`, and all newly mapped tags.
9. Apply the fallback for every other OCR element that has not already been mapped by the plan:
   - Wrap the element's complete textual and nested inline content in TEI `<rs>`.
   - Set `rs/@type` to the normalized source tag name, for example `<SPC>` → `rs type="SPC"`, unless the element is already handled by a more specific rule.
   - Do not add `rs/@subtype` unless the element or surrounding context supplies an explicit, evidence-backed role; otherwise leave `subtype` absent.
   - Exclude structural and already-mapped elements from this fallback, including `PAGE`, `NAV_HEADER`, `DIV_START`, `DIV_END`, `P`, `LE`, `TABLE`, `ROW`, `CELL`, `HYPH1`, `HYPH2`, `DATE`, `DATERANGE`, `TITLE`, `TITLEPART`, `AUCTOR`, `TAB`, `SEPARATOR`, `HR`, and all TEI article/page/container elements.
   - Verify known mappings at both inline and top-level positions through one shared dispatch; top-level `P`, `TABLE`, `ROW`, `CELL`, `TITLE`, `FN`, `HD`, `FT`, `LG`, `IMG`, `LE`, and `SEPARATOR` must not fall through to `<rs>`.
   - The generic `<rs>` fallback is only the final branch after explicit structural and entity mappings, never a way to bypass already-defined conversions. `<LE>` must become `<lb>` and `<SEPARATOR>`/`<HR>` must become `<milestone>` regardless of whether they occur inside or outside a paragraph.
   - In particular, never apply the generic fallback to `DIV_START` or `DIV_END`: article boundaries must always become TEI `<div>` elements with a classification; no corresponding `<rs>` is created.
   - Preserve nested formatting and nested entity tags rather than flattening the content; convert or retain `<rs>` fallback tags only around textual spans.
   - Normalize uppercase source tag names consistently in `rs/@type` (for example, `PERS` → `PERS`) or document a lower-case convention; the chosen convention must be applied uniformly and allowed by the customized ODD.
   - Record a conversion warning for fallback mapping because the element is not a fully modeled entity, but never discard its text or replace it with diagnostic-only output.

## 4. Pydantic Data Models

Create a small, explicit model layer for:

- `SourceDocument`: path and parsed filename components.
- `MagazineIssue`: issue key `PREFIX-XX-XX`, ordered source PAGE documents, merged output filename, and issue-level publication metadata.
- `PublicationData`:  day, month, year, issue number, and source description.
- `AuctorName`: extracted person name and optional source `type`, normalized to TEI `subtype`.
- `ArticleClassification`: normalized TEI `type`, optional `ana` (`performance`, `prose`, `verse`, or `mixed`), source category, and whether the value is schema-native or inferred.
- `EntityMention`: entity text, TEI `type`, optional role `subtype`, source element or offset, confidence, and evidence source (`explicit`, `context`, or `ner/gazetteer`).
- `GenericElementMention`: source tag name normalized for `rs/@type`, nested text/content, and fallback evidence source (`tag-name`).
- `LegacyAttribute`: source OCR tag name, original attribute name and value, target TEI element and/or TEI attribute where copied, and whether the value is retained only as source metadata.
- `WordBreak`:   whether the OCR line break continues a word, indicator (`-`, `=`, or `--`), normalized TEI `lb` attributes (`break="no"` and `type="s"`/`type="d"`), and optional reconstructed continuation.
- `ParagraphIndent`: whether the paragraph begins with `<TAB/>` and the normalized TEI `p/@rend="indent"` value.
- `ConversionWarning`:      source element or location, warning code, and message.
- `AnnotationRequest`: source text and optional metadata for direct TEI creation.
- `ConversionResult`: TEI document, warnings, source path, and success state.

Models should validate path values and constrain enums where the controlled vocabulary is known, while preserving unknown legacy values as warnings rather than rejecting valid OCR documents.

## 5. ODD Customization

1. Create `schema/Insel-custom.odd` as the TEI customization source.
2. Base the customization on TEI P5 and restrict it to the elements and attributes exercised by the workflow:
   - Core document structure: `TEI`, `teiHeader`, `fileDesc`, `titleStmt`, `publicationStmt`, `sourceDesc`, `text`, `front`, `body`, `div`, `p`, `lb`, `pb`, `hi`, `rs`, `table`, `row`, `cell`, `date`, `title`, `head`.
   - Permit `rs/@type` entity categories including `person`, `place`, `org`, `bibl`, `work`, `event`, and `object`; permit the custom profile to add other evidenced categories without making them free-form unvalidated article metadata.
   - Permit generic `rs/@type` values for unmapped OCR tag names, including observed inline/layout tags such as `SPC`, `AQ`, `LANG`, and `PERS`, in addition to the semantic entity categories; add only the tag names actually exercised rather than arbitrary generated values.
   - Permit `rs/@subtype` roles such as `author`, `editor`, `translator`, `publisher`, `character`, `country`, `city`, and `region`, plus preserved source roles only when explicitly evidenced.
   - Permit `rs/@type="person"` and `rs/@subtype="author"` or a preserved `AUCTOR/@type` value such as `editor`.
   - Permit article `div/@type` values from the base Insel enum plus workflow classifications observed in OCR, such as `speech`, `epigraph`, `persList`, `form`, and `titlepage`, only if represented explicitly in the ODD.
   - Preserve `div/@ana` using `mixed`, `performance`, `prose`, or `verse`, matching the base schema.
   - Permit `lb/@break="no"` and `lb/@type="s"` or `lb/@type="d"` for line-final word breaks, matching `schema/Insel.rng`.
   - Permit `p/@rend="indent"` for paragraphs beginning with OCR `<TAB/>`; do not permit the misspelled `ident` value.
   - Metadata elements required for source identity and publication data.
   - Attributes for page identity, source file reference, content type, date normalization, text rendering, and division classification.
3. Keep a separate generated validation copy at `schema/Insel-custom.rng`.
4. If tools for TEI ODD compilation are unavailable, generate and document the Relax NG baseline from the existing `Insel.rng` and keep the ODD as the canonical human-readable customization; do not claim a compiled customization until compilation succeeds.
5. Version the customization and validation copy together.

## 6. Validation

1. Compile `Insel-custom.rng` once before a batch run.
2. Validate every generated TEI document with `lxml.etree.RelaxNG`.
3. Return a structured validation result containing success, source file, and ordered Relax NG errors.
4. If batch validation encounters a single invalid document, continue processing remaining sources and collect the invalid result.
5. Provide a direct API for validating an existing TEI document or XML path.

## 7. CLI and Python API

1. Implement `main.py` with subcommands or arguments for:
   - validating an existing TEI example;
   - converting one matching OCR source for inspection;
   - merging all matched `a`, `n`, and `i` files by magazine issue into one TEI XML file per issue;
   - writing batch issue output to a configurable directory, grouped into one subdirectory per magazine (`PREFIX-XX`), for example `output/AK-01/` or `output/WR-03-02/`.  
2. Expose reusable functions from `ai_schema_txtannotation_workflow`:
   - filename discovery;
   - PAGE parsing;
   - OCR conversion;
   - TEI creation;
   - issue grouping and merge processing;
   - page boundary insertion with `pb/@facs` source filenames;
   - Relax NG validation;
   - batch processing.
3. Use exit status codes to distinguish successful processing, partial batch failures, and fatal setup errors.

## 8. Testing

1. Add unit tests for discovery:
   - accepts `_a`, `_n`, and `_i` filename forms;
   - rejects variants with malformed suffixes or prefixes;
   - handles nested directories deterministically.
   - groups `_a`, `_n`, and `_i` source files by `PREFIX-XX-XX` into one magazine issue;
   - writes issue files beneath `PREFIX-XX` magazine subdirectories.
2. Add parser tests using small fixtures:
   - `<LE/>` line breaks, including ordinary line breaks without word-break attributes;
   - end-of-line `-` markers mapped to `<lb break="no" type="s"/>`;
   - end-of-line `=` or `--` markers mapped to `<lb break="no" type="d"/>`;
   - `<HYPH1>`/`<HYPH2>` continuations that preserve the split word without duplicating or emitting the OCR separator;
   - bold and italic text;
   - paragraphs beginning with `<TAB/>` mapped to `p rend="indent"` and `<TAB/>` removed from visible text;
   - nested divisions and unbalanced division diagnostics;
   - tables and table cells;
   - dates and date ranges;
   - hyphenation pairs and line-final separators that do not match `-`, `=`, or `--` (recorded as warnings when ambiguous);
   - `<AUCTOR>` with and without `type="..."`, including nested `<SPC>` text;
   - `<PERS>` and `<SOURCE>` entity mappings and nested inline formatting;
   - all `WR-03-02` mappings (`ADD`, `CAPTION`, `CTEXT`, `ERR`, `FT`, `FORMULA`, `IMG`, `L`, `LG`, `SD`, `SEPARATOR`, `SIGNATURE`, `SPAN`, `SPK`, `SUP`, `HR`, and `FN`) with source attribute-value preservation assertions;
   - unmapped OCR elements wrapped in `<rs type="TAGNAME">`, including representative `<SPC>` and `<AQ>` fallback cases;
   - person/place/organization/work/event entities tagged with `<rs type="...">` and only evidence-backed `<rs subtype="...">` roles;
   - ambiguous or unsupported entity guesses that emit warnings instead of tags;
   - article wrapping for every OCR article and required `div/@type` classification;
   - merged issue output containing all pages in deterministic source order;
   - one `<pb>` at the start of each source page, with `facs` equal to that source XML filename;
   - exact schema-native mappings for categories such as `letter`, `review`, `song`, `advertisement`, and `editorialStatement`;
   - performance classification with `ana="performance"` and act/scene `type` where available;
   - fallback classification and warnings for uncategorized or unknown OCR categories;
   - unknown elements and malformed XML.
3. Add model tests for source metadata and invalid source paths.
4. Add TEI structure tests for `teiHeader`, `text`, `front`/`body`, `pb`, `p`, `lb`, classified `div`, merged issue grouping, and `rs` entity type/subtype mappings including person roles and place classifications; include a beginning-`<TAB/>` paragraph asserting `p/@rend="indent"`.
5. Add validation tests for:
   - a valid generated document;
   - a known invalid document;
   - a missing customized schema;
   - articles missing `div/@type` or using a category not declared by the custom ODD;
   - missing or incorrect `<pb facs>` page filenames in a merged issue;
   - undeclared `rs/@type` or `rs/@subtype` values rejected by the custom ODD;
   - each `WR-03-02`-specific mapping and lossless source attribute-value preservation;
   - unmapped OCR elements producing `<rs type="TAGNAME">` while preserving nested text and formatting;
   - nested and top-level `DIV_START`/`DIV_END` tests inside tables and paragraphs, asserting `<div>` wrappers and no delimiter `<rs>` elements;
   - top-level and inline `<LE>` tests requiring `<lb>` and no `rs type="LE"`;
   - top-level and inline `<SEPARATOR>` tests requiring `<milestone>` and no `rs type="SEPARATOR"`;
   - `DIV_START`/`DIV_END` pair tests asserting TEI `<div type="...">` wrappers and no `<rs>` tags representing the delimiters;
   - beginning `<TAB/>` producing `p/@rend="indent"` and later/mid-paragraph `<TAB/>` handled as layout rather than indentation;
   - batch continuation after one malformed source.
6. Test the direct example against `Insel.rng` and the customized validation copy only after the customized copy is actually generated and verified.

## 9. Verification and Quality Gates

Before implementation is considered complete:

1. Run targeted pytest tests, then the full pytest suite.
2. Run `flake8` using `.flake8`.
3. Verify representative `_a`, `_n`, and `_i` files convert successfully when present in the dataset.
4. Verify all matched files merge into one issue XML document per `PREFIX-XX-XX` group, with unmatched support/non-page XML excluded, and without changing data files.
5. Verify every `DIV_START`/`DIV_END` pair produces a classified TEI `<div>` and creates no `<rs>` fallback for the delimiters.
6. Verify every page boundary in a merged issue is a `<pb>` with `facs` containing the corresponding source PAGE XML filename.
7. Verify representative articles contain expected explicit `<AUCTOR>`, `<PERS>`, and place/entity `<rs>` tags with valid type/subtype values.
8. Verify representative `WR-03-02` elements use their selected TEI mappings and every source attribute name/value is preserved in a valid TEI attribute or source metadata.
9. Verify representative unmapped OCR elements are preserved as `<rs type="TAGNAME">` and that fallback mappings do not discard text or nesting.
10. Verify representative line breaks have `break="no"` and `type="s"` or `type="d"` only for detected word breaks; ordinary line breaks remain attribute-free.
11. Verify paragraphs beginning with `<TAB/>` use `p rend="indent"` and that no `<TAB/>` remains as visible TEI text.
12. Validate generated XML against `Insel-custom.rng` and report invalid or warning counts separately.
13. Confirm no OCR source files are added to Git; `data/` remains ignored.

## 10. Division Analysis Attribute Post-Processing

1. For every TEI `<div>` element, inspect whitespace-separated tokens in `@ana`.
2. Before removing legacy metadata, read valid `DIV_START:cat=<value>` tokens and use `<value>` as the authoritative division category.
   - If `div/@type` differs from `<value>`, set `div/@type` to `<value>`.
   - Example: `ana="prose DIV_START:cat=speech DIV_START:type=prose"` with `type="chapter"` becomes `type="speech"` and later `ana="prose"`.
   - `DIV_START:type=<value>` must never override `DIV_START:cat=<value>`.
   - If no valid `DIV_START:cat=<value>` token exists, preserve `div/@type`.
3. Remove legacy `DIV_START:*` tokens after applying the category correction, because they are redundant with the corrected TEI attributes.
4. Deduplicate remaining `@ana` tokens in first-occurrence order. Repeated values such as `prose prose` must produce only one retained token.
5. Preserve meaningful whitespace-separated analysis values that are not legacy delimiter metadata or duplicates, including `mixed`, `performance`, `prose`, and `verse`.
6. If `@ana` contains no meaningful tokens after cleanup, delete `@ana`.
7. Otherwise, join retained tokens with one space and set the cleaned value on `@ana`.
8. Remove `@source` from every TEI `<div>` element, since it records a conversion-specific OCR page/`DIV_END` reference and is not needed in the cleaned output.
9. Do not modify `div/@xml:id` or `@ana` on non-`div` elements; preserve page boundaries and source filenames in `<pb/@facs>`.
10. Record malformed or ambiguous legacy category tokens and leave them conservatively unhandled instead of guessing.
11. Add pytest coverage for:
    - `ana="mixed DIV_START:cat=imprint"` with `type="imprint"` becoming `ana="mixed"`;
    - `ana="prose DIV_START:cat=speech DIV_START:type=prose"` with `type="chapter"` becoming `type="speech"` and `ana="prose"`;
    - `DIV_START:type=chapter` with no `DIV_START:cat` not changing `div/@type`;
    - duplicate analysis values being reduced to a first-occurrence-only value;
    - `DIV_START:*` being removed when no meaningful `@ana` value remains;
    - `div/@source` being removed while `div/@type`, `div/@xml:id`, and `pb/@facs` remain intact;
    - paragraph and other element `@ana` attributes remaining unchanged.

## 11. Person and Cast List Post-Processing

1. For every TEI `<div type="persList">`, determine the containing `<div>` ancestry.
2. If the persList is contained by an ancestor `<div>` whose whitespace-separated `@ana` contains the exact token `performance`, transform the container to `<castList>`; otherwise transform it to `<listPerson>`.
   - The explicit ancestry rule is `ancestor::tei:div[tokenize(normalize-space(@ana), ' ')[. = 'performance']]` under the TEI namespace.
   - Check `@ana`, not `@type`: an ancestor may have `type="chapter" ana="performance"` or a different TEI `@type` while still identifying the performance context.
3. Replace the `<div>` element with the selected TEI list element at the same document position, not by leaving a nested `div type="persList">` wrapper.
4. Preserve supported attributes from the original `persList` on the replacement list element, and remove legacy `type="persList"`, `ana`/`source` values according to the existing cleanup rules.
5. Preserve a `TITLE/TITLEPART` or existing `<titlePart>/<head>` heading as `<head>` when appropriate.
6. For `listPerson` output:
   - Convert each logical person entry to `<person>`.
   - Preserve nested `<rs type="person">` text and inline formatting by normalizing the wrapper to entry content or `<persName>` as supported; do not duplicate text.
7. For `castList` output:
   - Convert each logical cast entry to `<castItem>`.
   - Preserve role text and inline formatting, including nested `<stage>`, `<hi>`, `<lb>`, or `<rs>` content where valid.
8. Use existing `<lb/>` elements only as entry boundaries when they separate OCR list lines. Remove the milestone used solely to terminate the entry rather than repeating it inside the entry.
9. If entries contain unstructured prose or cannot be split confidently, keep the content without destructive flattening and record an ambiguity warning.
10. Add pytest coverage for:
    - isolated `persList` becomes `<listPerson>` with `<person>` entries;
    - `persList` nested in `div ana="performance"` becomes `<castList>` with `<castItem>` entries;
    - a nested `persList` is not mistaken for cast-list content when no ancestor `div @ana` contains exact `performance`;
    - existing person `<rs>` text is not duplicated during entry conversion;
    - headings remain `<head>` and line-break boundaries produce one entry per OCR list line;
    - `div type="persList"`, legacy `ana`, and legacy `source` do not remain on the replacement list;
    - ambiguous list content is retained and reported rather than silently discarded.
11. For existing `<listPerson>` elements created by an earlier pass or present in source TEI:
    - Inspect ancestor `<div>` elements for an exact whitespace-separated token `performance` in `@ana`.
    - If matched, replace `<listPerson>` with `<castList>` and replace each `<person>` entry beneath it with `<castItem>`.
    - Preserve the cast-list/entry global attributes, headings, text, and nested inline content; do not duplicate or discard entry text.
    - If no performance-`ana` ancestor exists, leave `<listPerson>` unchanged.
12. Add follow-up pytest coverage for:
    - `listPerson` beneath `div ana="performance"` becoming `castList` with `castItem` entries;
    - `listPerson` beneath a performance division with another `@type` still becoming `castList`;
    - `listPerson` with no performance-`ana` ancestor remaining unchanged.


## 12. Paragraph XML-ID Post-Processing

1. Discover all XML documents below `output/` recursively and parse each with external entities and network access disabled.
2. For every TEI `<p>` element, inspect whitespace-separated tokens in `@ana`.
3. Recognize exactly one OCR paragraph-ID token matching `P:parID=xxxx`, where `xxxx` is the identifier suffix to become `xml:id`.
4. Set `p/{http://www.w3.org/XML/1998/namespace}id` to the suffix after `=` only when the target is not already occupied by another element. Numeric suffixes must be prefixed for XML NCName validity (for example `04439` becomes `p_04439`); preserve an existing `xml:id` and report a conflict rather than replacing it.
5. Remove only the matching `P:parID=xxxx` token from `@ana`.
   - If no other tokens remain, delete `@ana`.
   - If other whitespace-separated tokens remain, join them with single spaces and retain `@ana`.
6. Leave malformed or ambiguous paragraph-ID tokens unconverted and report them; do not infer an ID or partially alter the token.
7. Detect duplicate resulting `xml:id` values within each document and record source file plus paragraph location in a post-processing report.
8. Write the XML only after successful parsing and transformation, using `xml_declaration=True` and pretty printing consistent with the existing workflow outputs.
9. Add a reusable post-processing function and CLI option if the operation is intended to be repeatable, with dry-run/report behavior for user review.
10. Add pytest coverage for:
    - `ana="P:parID=04439"` becoming `xml:id="p_04439"` with no `ana` attribute;
    - `ana="P:parID=04440 prose"` preserving `ana="prose"`;
    - an existing `xml:id` without a paragraph conflict;
    - duplicate and malformed IDs;
    - paragraphs with no paragraph-ID token remaining unchanged;
    - processing all files in `output/` recursively.

## 13. SPC-to-Spaced Emphasis Post-Processing

1. For every TEI `<rs>` element with `@type="SPC"`, replace the element in place with `<hi rend="spaced">`.
2. Preserve all textual content, tails, and nested child elements from the source `<rs>` inside the replacement `<hi>`.
3. Set `hi/@rend="spaced"` and remove `rs/@type="SPC"` from the replacement because it is no longer an entity reference.
4. Preserve valid TEI/global attributes on the source element where applicable. Retain legacy or unsupported attribute values according to the existing attribute-preservation policy rather than silently discarding them.
5. Do not transform `<rs>` elements with other `@type` values, and do not modify `<hi>` elements that already use `rend="spaced"`.
6. Apply the operation consistently at top-level and nested positions: paragraphs, headings, person/cast-list entries, tables, and inline content.
7. Record malformed or ambiguous cases only where nested content cannot be safely moved; do not flatten or duplicate text.
8. Add pytest coverage for:
   - `<rs type="SPC">text</rs>` becomes `<hi rend="spaced">text</hi>`;
   - nested inline formatting is preserved inside the replacement `<hi>`;
   - `<rs type="person">` and other semantic entity types remain unchanged;
   - existing valid attributes are preserved and `rs/@type="SPC"` is removed;
   - application is identical inside paragraphs and top-level/nested containers;
   - no text or child element is duplicated or lost.

## 14. SYMBOL-to-Milestone Post-Processing

1. For every TEI `<rs>` element with `@type="SYMBOL"`, inspect whitespace-separated tokens in `@ana`.
2. If exactly one valid `SYMBOL:type=<value>` token exists, replace the element in place with `<milestone type="<value>" ana="symbol ...">`.
   - Extract `<value>` after `SYMBOL:type=` and copy it verbatim to `milestone/@type` unless normalization is explicitly required by a schema rule.
   - Examples include `SYMBOL:type=3dots`, `SYMBOL:type=2dots`, `SYMBOL:type=4dots`, `SYMBOL:type=equals`, and `SYMBOL:type=undefined`.
   - Remove the processed `SYMBOL:type=<value>` token from `@ana`.
   - Preserve every remaining whitespace-separated `SYMBOL:*` token in the replacement `@ana`, retaining both the token name and value exactly (for example `SYMBOL:num=2`).
   - Begin the replacement `@ana` with lowercase `symbol`, then append remaining tokens in their original order, separated by single spaces.
4. If there are multiple type tokens or the type token is malformed/empty, leave the source `<rs>` unchanged and record an ambiguity warning.
5. If no `SYMBOL:type=<value>` token exists, leave the source `<rs>` unchanged and preserve all original `SYMBOL:*` tokens and values in `@ana` for manual review rather than substituting a type.
6. Preserve valid TEI/global attributes supported on `<milestone>` where applicable; remove `rs/@type="SYMBOL"` and replace the legacy `ana` with `symbol` plus retained non-type `SYMBOL:*` tokens.
7. Apply the replacement at every document position without flattening text or nested inline content.
8. Add pytest coverage for:
   - `<rs type="SYMBOL" ana="SYMBOL:type=3dots"/>` becomes `<milestone type="3dots" ana="symbol"/>`;
   - additional legacy tokens such as `SYMBOL:num=2` are retained in milestone `ana` as `SYMBOL:num=2`;
   - `SYMBOL:type=undefined` becomes `<milestone type="undefined" ana="symbol"/>` or `ana="symbol SYMBOL:num=<value>"` when additional retained tokens exist;
   - malformed or missing `SYMBOL:type` values remain unchanged and generate a warning;
   - multiple symbol type tokens are handled conservatively and reported;
   - semantic non-SYMBOL `<rs>` elements and existing `<milestone>` elements remain unchanged.

## 15. Legacy Table, Title, and Element ID Post-Processing

1. For every TEI element with `@ana`, inspect whitespace-separated tokens for legacy element-ID metadata.
2. Recognize `*:parID=<value>` and `*:titleID=<value>` tokens, where `*` is the normalized source element/tag name.
   - `TABLE:parID=06119` on `<table>` becomes `xml:id="table_06119"`.
   - `TITLE:titleID=tiID_2434_00277` on `<title>` becomes `xml:id="tiID_2434_00277"`.
   - Apply the same rule to other matching elements, for example `LG:parID=<value>` on `<lg>`.
3. Remove only the matching ID token from `@ana`; do not remove unrelated whitespace-separated analysis values.
   - If no tokens remain, delete `@ana`.
   - Otherwise join the remaining tokens with single spaces and retain `@ana`.
4. Set the element's TEI `xml:id` to the value after `=` when it is already a valid NCName. For numeric values, prefix it with the normalized element name (for example `06119` becomes `table_06119`) to keep the XML valid. Apply only when no existing `xml:id` conflicts.
   - Preserve an existing `xml:id` and record a conflict instead of overwriting it.
5. Do not convert `P:parID=<value>` separately in this pass; it is handled by the dedicated paragraph-ID rule, and do not modify non-ID legacy tokens such as `SYMBOL:type`, `DIV_START:cat`, or attribute metadata outside the recognized ID pattern.
6. Reject malformed or ambiguous ID tokens and report them; do not infer a value from surrounding text or an incomplete token.
7. Detect duplicate resulting `xml:id` values within each document and report their element locations.
8. Add pytest coverage for:
   - `table ana="TABLE:parID=06119"` becoming `table xml:id="table_06119"` with no `ana`;
   - `title ana="TITLE:titleID=tiID_2434_00277"` becoming `title xml:id="tiID_2434_00277"` with no `ana`;
   - `lg ana="LG:parID=06110"` becoming `lg xml:id="06110"` with no `ana`;
   - an element with additional `@ana` values preserving the remaining tokens after removing the ID token;
   - existing `xml:id` conflicts and duplicate/malformed IDs being reported without destructive changes.

## 16. hi Language Analysis Post-Processing

1. For every TEI `<hi>` element with `@ana`, inspect whitespace-separated tokens for `LANG:iso=<value>`.
2. If `hi/@xml:lang` exists:
   - When `xml:lang` exactly matches `<value>`, remove the matching `LANG:iso=<value>` token from `@ana`.
   - Delete `@ana` if no other tokens remain.
   - Preserve all remaining whitespace-separated tokens in original order if additional values remain.
   - Do not change `hi/@xml:lang`.
3. If `hi/@xml:lang` differs from `<value>`, preserve both values and report a language-metadata conflict.
4. If `hi/@xml:lang` is absent, preserve `LANG:iso=<value>` and report that the legacy token could not be validated against TEI `xml:lang`.
5. Leave malformed or ambiguous `LANG:iso` tokens unchanged and report them; do not infer a language code.
6. Apply this rule only to `<hi>` elements. Do not remove or modify `LANG:iso=<value>` on other elements or remove unrelated `@ana` values.
7. Add pytest coverage for:
   - `hi xml:lang="fr" ana="LANG:iso=fr"` becomes `hi xml:lang="fr"` with no `ana`;
   - matching language plus another analysis token preserves only the other token;
   - mismatched `xml:lang="fr"` and `LANG:iso=de` is reported and both values remain;
   - a missing `xml:lang` preserves `LANG:iso=<value>` and reports it;
   - malformed language tokens remain unchanged and are reported;
   - `<hi>` language cleanup does not alter `@ana` on non-`hi` elements.

## 17. fw Form-Work Metadata Post-Processing

1. For every TEI `<fw>` element with `@ana`, inspect legacy `FT:num=<value>` and `FT:c_text=<value>` metadata.
2. Convert `FT:num=<value>` to `fw/@n="<value>"`.
   - If `fw/@n` is absent, set it.
   - If `fw/@n` already equals `<value>`, preserve it and remove the redundant legacy token.
   - If `fw/@n` differs, preserve it and report a conflict; do not overwrite it.
3. Convert `FT:c_text=<value>` to a text child/node on `<fw>`.
   - Parse the text as the remainder of `@ana` after `FT:c_text=` because it may contain whitespace, punctuation, and em dashes.
   - Example: `FT:c_text=— 562 —` produces text `— 562 —`.
   - Remove the processed `FT:c_text=...` metadata from `@ana`.
4. If `<fw>` already contains text or child content:
   - Preserve existing content and report a conflict rather than overwriting or silently concatenating it.
   - Apply `@n` conversion independently unless it also conflicts.
5. Remove `FT:num=...` and `FT:c_text=...` from `@ana` as processed tokens.
   - Delete `@ana` if no unrelated values remain.
   - Preserve other whitespace-separated legacy/analysis values in original order if present.
6. Leave malformed or ambiguous `FT:num`/`FT:c_text` values unchanged and report them; do not infer missing text or numbers.
7. Apply this rule only to `<fw>` elements. Do not modify `@ana` metadata on other elements or unrelated `<fw>` attributes.
8. Add pytest coverage for:
   - `fw type="pn" ana="FT:num=562 FT:c_text=— 562 —"` becomes `fw n="562" type="pn">— 562 —</fw>` with no `ana`;
   - `FT:num` with no content text sets only `@n` and removes its legacy token;
   - `FT:c_text` with no number sets only `<fw>` text and removes its legacy token;
   - existing `fw/@n` conflicts are reported and preserved;
   - existing `<fw>` text/children are preserved and conflicts reported rather than overwritten;
   - unrelated `@ana` values remain after both FT tokens are processed;
   - malformed or ambiguous FT metadata remains unchanged and is reported.

## 18. Delivery Sequence

1. Create Pydantic models and filename discovery.
2. Implement resilient PAGE parsing and issue grouping helpers.
3. Implement merged issue conversion and page `<pb facs="...">` boundaries.
4. Implement article entity identification and `rs/@type` plus evidence-backed `rs/@subtype` tagging.
   - Add the `WR-03-02` element mappings identified during planning and retain source attributes.
   - Add the generic fallback that maps unmapped OCR tag names to `rs/@type="TAGNAME"`.
5. Implement paragraph indentation from beginning `<TAB/>` elements using `p/@rend="indent"`.
6. Create the TEI ODD customization and validation copy.
7. Implement public API and CLI batch orchestration.
8. Add pytest coverage and run targeted tests.
9. Run full tests and lint, correct failures, and summarize residual risks.
