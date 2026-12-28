# Implementation Plan

## Objective

Build a robust Python workflow that discovers legacy OCR/PAGE XML documents, converts them into TEI P5 annotations, validates the results against a project-specific ODD customization, and verifies behavior with pytest.

## 1. Input Discovery

1. Search `data/` recursively for XML files.
2. Match source names exactly against both filename forms:
   - `PREFIX-XX-XX_aXXXX.xml`
   - `PREFIX-XX-XX_nXXXX.xml`
3. Use a Pydantic model for each discovered source, including its path, prefix, section, page number style, and numeric page identifier.
4. Sort matched files deterministically by the source page identifier and path.
5. Ignore unmatched XML files and do not treat filename matching as XML validity.

## 2. XML Parsing and Fault Handling

1. Parse PAGE XML with `lxml.etree` using external entity resolution disabled and network access disabled.
2. Verify that the root element is `PAGE` and report unsupported or malformed roots as source-specific errors.
3. Catch `XMLSyntaxError` and continue processing the remaining files in batch mode.
4. Preserve navigation metadata from `NAV_HEADER`, publication date fields, and source file identity.
5. Record warnings for unknown or unhandled legacy elements instead of silently losing content.

## 3. Legacy OCR to TEI Conversion

1. Create a TEI P5 document containing:
   - `teiHeader` for source identity, publication metadata, and conversion metadata.
   - `text/front` or `text/body` as appropriate for the source's recognized division structure.
   - `pb` elements carrying source page identity and filename.
2. Convert line separators:
   - `<LE/>` becomes a TEI `<lb/>` element.
   - Preserve continuations marked by `HYPH1`/`HYPH2` without inventing source text.
3. Convert text and emphasis:
   - `<P>` becomes `<p>`.
   - `<B>` becomes `<hi rend="bold">`.
   - `<I>` becomes `<hi rend="italic">`.
   - Known inline classes use TEI `<hi>` with a documented `rend` value where appropriate.
   - `<AUCTOR>` becomes TEI `<rs type="person" subtype="author">`.
   - If `<AUCTOR>` has a `type` attribute, map that value to the TEI `subtype` attribute in preference to `subtype="author"`; for example, `type="editor"` becomes `subtype="editor"`.
   - Preserve nested `<SPC>` and other inline formatting inside `<rs>`.
   - If no `type` value is available, use `subtype="author"` as the default.
4. Convert tables:
   - `TABLE` becomes `table`.
   - `ROW` becomes `row`.
   - `CELL` becomes `cell`.
   - Preserve text and nested line breaks inside cells.
5. Convert dates:
   - `DATE` becomes `date` and uses a normalized `when` attribute when a normalized date can be derived.
   - `DATERANGE` becomes `date` with `from`/`to` attributes when derivable.
6. Convert divisions:
   - Track nested `DIV_START`/`DIV_END` pairs with a stack.
   - Map the `cat` attribute to a TEI `div` attribute such as `type` or `ana` according to a documented mapping.
   - Raise a source-specific warning for unbalanced divisions rather than emitting unstructured output silently.
7. Convert known title and layout elements (`TITLE`, `TITLEPART`, `AUCTOR`, `HD`, `SPC`, `TAB`, `SYMBOL`, `LANG`, and `AQ`) to TEI where they have direct equivalents.
8. Preserve all remaining OCR text content and attach unknown-element diagnostics to the conversion result.

## 4. Pydantic Data Models

Create a small, explicit model layer for:

- `SourceDocument`: path and parsed filename components.
- `PublicationData`: day, month, year, issue number, and source description.
- `AuctorName`: extracted person name and optional source `type`, normalized to TEI `subtype`.
- `ConversionWarning`:  source element or location, warning code, and message.
- `AnnotationRequest`: source text and optional metadata for direct TEI creation.
- `ConversionResult`: TEI document, warnings, source path, and success state.

Models should validate path values and constrain enums where the controlled vocabulary is known, while preserving unknown legacy values as warnings rather than rejecting valid OCR documents.

## 5. ODD Customization

1. Create `schema/Insel-custom.odd` as the TEI customization source.
2. Base the customization on TEI P5 and restrict it to the elements and attributes exercised by the workflow:
   - Core document structure: `TEI`, `teiHeader`, `fileDesc`, `titleStmt`, `publicationStmt`, `sourceDesc`, `text`, `front`, `body`, `div`, `p`, `lb`, `pb`, `hi`, `rs`, `table`, `row`, `cell`, `date`, `title`, `head`.
   - Permit `rs/@type` as `person` and `rs/@subtype` as `author` or a preserved `AUCTOR/@type` value such as `editor`.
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
   - converting a matching OCR file;
   - batch-processing all matched `a` and `n` files;
   - writing batch output to a configurable directory.
2. Expose reusable functions from `ai_schema_txtannotation_workflow`:
   - filename discovery;
   - PAGE parsing;
   - OCR conversion;
   - TEI creation;
   - Relax NG validation;
   - batch processing.
3. Use exit status codes to distinguish successful processing, partial batch failures, and fatal setup errors.

## 8. Testing

1. Add unit tests for discovery:
   - accepts both `_a` and `_n` filename forms;
   - rejects `_n`/`_a` variants with malformed suffixes or prefixes;
   - handles nested directories deterministically.
2. Add parser tests using small fixtures:
   - `<LE/>` line breaks;
   - bold and italic text;
   - nested divisions and unbalanced division diagnostics;
   - tables and table cells;
   - dates and date ranges;
   - hyphenation pairs;
   - `<AUCTOR>` with and without `type="..."`, including nested `<SPC>` text;
   - unknown elements and malformed XML.
3. Add model tests for source metadata and invalid source paths.
4. Add TEI structure tests for `teiHeader`, `text`, `front`/`body`, `pb`, `p`, `lb`, and `rs type="person"` author/editor mappings.
5. Add validation tests for:
   - a valid generated document;
   - a known invalid document;
   - a missing customized schema;
   - batch continuation after one malformed source.
6. Test the direct example against `Insel.rng` and the customized validation copy only after the customized copy is actually generated and verified.

## 9. Verification and Quality Gates

Before implementation is considered complete:

1. Run targeted pytest tests, then the full pytest suite.
2. Run `flake8` using `.flake8`.
3. Verify at least one representative `_a` file and one representative `_n` file convert successfully.
4. Verify batch discovery reports 740 matched files and 5 unmatched XML files for the current dataset, without changing data files.
5. Validate generated XML against `Insel-custom.rng` and report invalid or warning counts separately.
6. Confirm no OCR source files are added to Git; `data/` remains ignored.

## 10. Delivery Sequence

1. Create Pydantic models and filename discovery.
2. Implement resilient PAGE parsing and conversion helpers.
3. Create the TEI ODD customization and validation copy.
4. Implement public API and CLI batch orchestration.
5. Add pytest coverage and run targeted tests.
6. Run full tests and lint, correct failures, and summarize residual risks.
