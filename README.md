# AI Schema Text Annotation Workflow

A small Python workflow for parsing, converting and validating historical OCR documents with TEI P5.

## Setup

```bash
uv sync
```

## Usage

Validate the supplied TEI example against the Insel Relax NG schema:

```bash
uv run python main.py example/Insel-03-01-01.xml
```

Convert a legacy OCR `PAGE` XML file to TEI:

```bash
uv run python main.py data/AK-01/AK-01-01_n0001.xml --convert --output output.xml
```

Merge all matching `_a`, `_n`, and `_i` OCR pages by magazine issue:

```bash
uv run python main.py data --batch --output output
```

Batch output is grouped by magazine:

```text
output/AK-01/AK-01-00.xml
output/AK-01/AK-01-01.xml
output/WR-03-02/WR-03-02-14.xml
```

Post-process generated TEI XML (including paragraph IDs, division metadata, person/cast lists, symbols, and form-work data):

```bash
uv run python main.py output --postprocess
uv run python main.py output/AK-01/AK-01-01.xml --postprocess --dry-run
```

Python API:

```python
from ai_schema_txtannotation_workflow import AnnotationRequest, create_tei_document, validate_xml

tei = create_tei_document(AnnotationRequest(text="OCR paragraph", title="Example"))
print(validate_xml(tei))
```

The customization is documented in `schema/Insel-custom.odd`; `schema/Insel-custom.rng` is the validation copy used by the workflow.

## Tests

```bash
uv run pytest
uv run flake8
```
