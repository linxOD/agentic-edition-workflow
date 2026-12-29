from __future__ import annotations

import argparse
from pathlib import Path

from ai_schema_txtannotation_workflow.workflow import (
    discover_sources,
    group_by_issue,
    merge_issue,
    validate_xml,
)


def write_issue_outputs(data_dir: Path, output_dir: Path) -> int:
    sources = discover_sources(data_dir)
    issues = group_by_issue(sources)
    output_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for issue in issues:
        result = merge_issue(issue)
        if result.tei is None:
            failures += 1
            continue
        magazine_key = issue.issue_key.rsplit("-", 1)[0]
        magazine_dir = output_dir / magazine_key
        magazine_dir.mkdir(parents=True, exist_ok=True)
        output = magazine_dir / issue.output_name
        result.tei.write(str(output), encoding="utf-8", xml_declaration=True, pretty_print=True)
        validation = validate_xml(output)
        if not validation.valid:
            failures += 1
            for error in validation.errors:
                print(f"VALIDATION {output}: {error}")
        for warning in result.warnings:
            print(f"WARNING {warning.source}: {warning.code}: {warning.message}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert OCR PAGE XML to merged TEI magazine issues")
    parser.add_argument("input", nargs="?", help="An XML file or data directory")
    parser.add_argument("--convert", action="store_true", help="Convert a single OCR PAGE file")
    parser.add_argument("--output", default="output", help="Output file or directory")
    parser.add_argument("--batch", action="store_true", help="Merge all matching OCR files by issue")
    parser.add_argument(
        "--postprocess",
        action="store_true",
        help="Normalize legacy TEI metadata in an XML file or directory",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report post-processing changes without writing files")
    args = parser.parse_args()

    if args.postprocess and args.input:
        from ai_schema_txtannotation_workflow.workflow import postprocess_directory
        results = postprocess_directory(Path(args.input), dry_run=args.dry_run)
        failures = 0
        for result in results:
            if result.warnings:
                failures += 1
                for warning in result.warnings:
                    print(f"WARNING {warning.source}: {warning.code}: {warning.message}")
            elif result.changed:
                action = "would update" if args.dry_run else "updated"
                print(f"{action}: {result.source}")
        return 1 if failures else 0

    if args.batch:
        return 1 if write_issue_outputs(Path(args.input or "data"), Path(args.output)) else 0

    if args.convert and args.input:
        from ai_schema_txtannotation_workflow.workflow import MagazineIssue, SourceDocument
        source = SourceDocument.from_path(Path(args.input))
        issue = MagazineIssue(issue_key=source.issue_key, sources=[source], output_name=Path(args.output).name)
        result = merge_issue(issue)
        if result.tei is None:
            return 2
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        result.tei.write(args.output, encoding="utf-8", xml_declaration=True, pretty_print=True)
        return 0

    if args.input:
        result = validate_xml(args.input)
        if result.valid:
            print("VALID")
            return 0
        for error in result.errors:
            print(error)
        return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
