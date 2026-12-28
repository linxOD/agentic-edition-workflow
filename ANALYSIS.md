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

## Open Verification Items

- The full generated `Insel.rng` did not complete Relax NG compilation within the environment timeout. The custom validation copy is therefore intentionally lightweight and permissive while preserving TEI structure and OCR output attributes.
- A future step may compile a more complete ODD-based Insel customization if a TEI ODD compiler is available.
