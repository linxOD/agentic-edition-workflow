from __future__ import annotations

from pathlib import Path
import re
from typing import Iterable

from lxml import etree
from pydantic import BaseModel, ConfigDict, Field

TEI_NS = "http://www.tei-c.org/ns/1.0"
NS = {"tei": TEI_NS}


def QN(name: str) -> str:
    return f"{{{TEI_NS}}}{name}"


FILENAME_RE = re.compile(
    r"^(?P<prefix>.+)-(?P<yearnumber>\d{2})-(?P<issuesection>\d{2})_"
    r"(?P<page_style>[ani])(?P<page_number>\d{4})\.xml$",
    re.IGNORECASE,
)
SCHEMA_TYPES = {
    "act", "scene", "chapter", "contents", "dedication", "masthead",
    "advertisement", "editorialStatement", "halftitle", "head", "imprint",
    "index", "issue", "letter", "preface", "review", "compTitle", "song",
}


class SourceDocument(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    path: Path
    prefix: str
    issue_key: str
    page_style: str
    page_number: int

    @classmethod
    def from_path(cls, path: Path) -> "SourceDocument":
        match = FILENAME_RE.fullmatch(path.name)
        if not match:
            raise ValueError(f"Filename does not match OCR pattern: {path.name}")
        page_style = match.group("page_style").lower()
        prefix = match.group("prefix")
        yearnumber = match.group("yearnumber")
        issuesection = match.group("issuesection")
        return cls(
            path=path,
            prefix=prefix,
            issue_key=f"{prefix}-{yearnumber}-{issuesection}",
            page_style=page_style,
            page_number=int(match.group("page_number")),
        )


class MagazineIssue(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    issue_key: str
    sources: list[SourceDocument]
    output_name: str


class AnnotationRequest(BaseModel):
    text: str = Field(min_length=1)
    title: str | None = None


class ConversionWarning(BaseModel):
    source: str
    code: str
    message: str


class ConversionResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    tei: etree._ElementTree | None = None
    source: str
    warnings: list[ConversionWarning] = Field(default_factory=list)


class ValidationResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    valid: bool
    errors: list[str] = Field(default_factory=list)


class PostProcessWarning(BaseModel):
    source: str
    code: str
    message: str


class PostProcessResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    tree: etree._ElementTree | None
    source: str
    warnings: list[PostProcessWarning] = Field(default_factory=list)
    changed: bool = False


def discover_sources(data_dir: Path | str) -> list[SourceDocument]:
    root = Path(data_dir)
    sources: list[SourceDocument] = []
    if not root.exists():
        return sources
    for path in sorted(root.rglob("*.xml")):
        if FILENAME_RE.fullmatch(path.name):
            sources.append(SourceDocument.from_path(path))
    return sources


def group_by_issue(sources: Iterable[SourceDocument]) -> list[MagazineIssue]:
    grouped: dict[str, list[SourceDocument]] = {}
    for source in sources:
        grouped.setdefault(source.issue_key, []).append(source)
    issues: list[MagazineIssue] = []
    for issue_key in sorted(grouped):
        ordered = sorted(
            grouped[issue_key],
            key=lambda source: (source.page_style, source.page_number, str(source.path)),
        )
        issues.append(MagazineIssue(issue_key=issue_key, sources=ordered, output_name=f"{issue_key}.xml"))
    return issues


def parse_page(path: Path) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=False)
    document = etree.parse(str(path), parser)
    root = document.getroot()
    if root.tag != "PAGE":
        raise ValueError(f"Expected PAGE root in {path}, found {root.tag}")
    return root


def create_tei_document(request: AnnotationRequest) -> etree._ElementTree:
    tei = etree.Element(QN("TEI"), nsmap={None: TEI_NS})
    header = etree.SubElement(tei, QN("teiHeader"))
    file_desc = etree.SubElement(header, QN("fileDesc"))
    title_stmt = etree.SubElement(file_desc, QN("titleStmt"))
    title = etree.SubElement(title_stmt, QN("title"))
    title.text = request.title or "OCR annotation"
    publication = etree.SubElement(file_desc, QN("publicationStmt"))
    publisher = etree.SubElement(publication, QN("publisher"))
    publisher.text = "Unspecified"
    source_desc = etree.SubElement(file_desc, QN("sourceDesc"))
    bibl = etree.SubElement(source_desc, QN("bibl"))
    bibl.text = "OCR source"
    text = etree.SubElement(tei, QN("text"))
    body = etree.SubElement(text, QN("body"))
    div = etree.SubElement(body, QN("div"), type="chapter", ana="mixed")
    p = etree.SubElement(div, QN("p"))
    p.text = request.text
    return etree.ElementTree(tei)


def _copy_attributes(source: etree._Element, target: etree._Element, direct: set[str]) -> None:
    retained: list[str] = []
    for name, value in source.attrib.items():
        if name in direct:
            target.set(name, value)
        else:
            retained.append(f"{source.tag}:{name}={value}")
    if retained:
        previous = target.get("ana")
        target.set("ana", " ".join(([previous] if previous else []) + retained))


def _append_text(parent: etree._Element, text: str | None) -> None:
    if not text:
        return
    if len(parent):
        child = parent[-1]
        child.tail = (child.tail or "") + text
    else:
        parent.text = (parent.text or "") + text


def _word_break_for_element(element: etree._Element) -> tuple[str, str | None]:
    text = "".join(element.itertext())
    stripped = text.rstrip()
    if stripped.endswith("--"):
        return stripped[:-2], "d"
    if stripped.endswith("="):
        return stripped[:-1], "d"
    if stripped.endswith("-"):
        return stripped[:-1], "s"
    return text, None


def _convert_inline(source: etree._Element, target: etree._Element) -> None:
    base_target = target
    active_target = base_target
    div_stack: list[etree._Element] = []
    _append_text(active_target, source.text)

    for child in source:
        tag = child.tag

        if tag == "DIV_START":
            div_type, ana = _article_type(child)
            div = etree.SubElement(active_target, QN("div"), type=div_type, ana=ana)
            if child.get("author"):
                div.set("resp", child.get("author"))
            if child.get("divStartID"):
                div.set("{http://www.w3.org/XML/1998/namespace}id", child.get("divStartID"))
            if child.get("endPtr"):
                div.set("source", child.get("endPtr"))
            div_stack.append(div)
            active_target = div

        elif tag == "DIV_END":
            if div_stack:
                div_stack.pop()
            active_target = div_stack[-1] if div_stack else base_target

        elif tag == "LE":
            indicator = ""
            if len(active_target):
                previous = active_target[-1]
                candidate = previous.tail or previous.text or ""
            else:
                candidate = active_target.text or ""
            candidate = candidate.rstrip()
            if candidate.endswith("--"):
                indicator = "--"
            elif candidate.endswith("="):
                indicator = "="
            elif candidate.endswith("-"):
                indicator = "-"

            if indicator:
                if len(active_target):
                    previous = active_target[-1]
                    if previous.tail:
                        previous.tail = previous.tail.rstrip()[:-len(indicator)]
                    elif previous.text:
                        previous.text = previous.text.rstrip()[:-len(indicator)]
                else:
                    active_target.text = active_target.text.rstrip()[:-len(indicator)]

            if indicator == "--" or indicator == "=":
                attrs = {"break": "no", "type": "d"}
            elif indicator == "-":
                attrs = {"break": "no", "type": "s"}
            else:
                attrs = {}
            etree.SubElement(active_target, QN("lb"), attrs)

        elif tag == "HYPH1":
            _append_text(active_target, child.text)

        elif tag == "HYPH2":
            _append_text(active_target, child.text)

        elif tag == "TAB":
            pass

        elif tag == "B":
            node = etree.SubElement(active_target, QN("hi"), rend="bold")
            _convert_inline(child, node)

        elif tag == "I":
            node = etree.SubElement(active_target, QN("hi"), rend="italic")
            _convert_inline(child, node)

        elif tag == "AUCTOR":
            subtype = child.get("type") or "author"
            node = etree.SubElement(active_target, QN("rs"), type="person", subtype=subtype)
            _copy_attributes(child, node, {"type", "subtype"})
            _convert_inline(child, node)

        elif tag == "PERS":
            node = etree.SubElement(active_target, QN("rs"), type="person")
            _copy_attributes(child, node, set())
            _convert_inline(child, node)

        elif tag == "SOURCE":
            node = etree.SubElement(active_target, QN("rs"), type="bibl")
            _copy_attributes(child, node, set())
            _convert_inline(child, node)

        elif tag == "P":
            node = etree.SubElement(active_target, QN("p"))
            if len(child) and child[0].tag == "TAB":
                node.set("rend", "indent")
            _copy_attributes(child, node, {"part", "rend", "style"})
            _convert_inline(child, node)

        elif tag == "TABLE":
            node = etree.SubElement(active_target, QN("table"))
            _copy_attributes(child, node, {"cols", "rows", "rend"})
            for row in child:
                if row.tag == "ROW":
                    tei_row = etree.SubElement(node, QN("row"))
                    for cell in row:
                        if cell.tag == "CELL":
                            tei_cell = etree.SubElement(tei_row, QN("cell"))
                            _copy_attributes(cell, tei_cell, {"role", "type", "rend"})
                            _convert_inline(cell, tei_cell)

        elif tag == "ROW":
            node = etree.SubElement(active_target, QN("row"))
            for cell in child:
                if cell.tag == "CELL":
                    tei_cell = etree.SubElement(node, QN("cell"))
                    _convert_inline(cell, tei_cell)

        elif tag == "CELL":
            node = etree.SubElement(active_target, QN("cell"))
            _copy_attributes(child, node, {"role", "type", "rend"})
            _convert_inline(child, node)

        elif tag == "DATE":
            node = etree.SubElement(active_target, QN("date"))
            _convert_inline(child, node)

        elif tag == "DATERANGE":
            node = etree.SubElement(active_target, QN("date"))
            _convert_inline(child, node)

        elif tag == "ADD":
            node = etree.SubElement(active_target, QN("add"))
            _copy_attributes(child, node, {"place", "type", "rend"})
            _convert_inline(child, node)

        elif tag == "CAPTION":
            node = etree.SubElement(active_target, QN("figDesc"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag in {"CTEXT", "HD"}:
            node = etree.SubElement(active_target, QN("head"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag in {"HR", "SEPARATOR"}:
            node = etree.SubElement(active_target, QN("milestone"))
            _copy_attributes(child, node, {"type", "rend", "unit", "n"})

        elif tag == "ERR":
            node = etree.SubElement(active_target, QN("sic"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag == "FT":
            node = etree.SubElement(active_target, QN("fw"))
            _copy_attributes(child, node, {"type", "place", "rend"})
            _convert_inline(child, node)

        elif tag == "FORMULA":
            node = etree.SubElement(active_target, QN("formula"))
            _copy_attributes(child, node, {"notation", "rend"})
            _convert_inline(child, node)

        elif tag == "IMG":
            node = etree.SubElement(active_target, QN("figure"))
            _copy_attributes(child, node, {"rend", "type"})
            _convert_inline(child, node)

        elif tag == "L":
            node = etree.SubElement(active_target, QN("l"))
            _copy_attributes(child, node, {"type", "part", "rend"})
            _convert_inline(child, node)

        elif tag == "LG":
            node = etree.SubElement(active_target, QN("lg"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag == "SD":
            node = etree.SubElement(active_target, QN("stage"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag == "SEPARATOR" or tag == "HR":
            node = etree.SubElement(active_target, QN("milestone"))
            _copy_attributes(child, node, {"type", "rend", "unit", "n"})

        elif tag == "SIGNATURE":
            node = etree.SubElement(active_target, QN("signed"))
            _copy_attributes(child, node, {"rend", "type"})
            _convert_inline(child, node)

        elif tag == "SPAN":
            node = etree.SubElement(active_target, QN("seg"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag == "SPK":
            node = etree.SubElement(active_target, QN("sp"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        elif tag == "SUP":
            node = etree.SubElement(active_target, QN("hi"), rend="sup")
            _copy_attributes(child, node, {"rend", "type"})
            _convert_inline(child, node)

        elif tag == "FN":
            node = etree.SubElement(active_target, QN("note"))
            _copy_attributes(child, node, {"type", "place", "n", "rend"})
            _convert_inline(child, node)

        elif tag in {"TITLE", "TITLEPART"}:
            node = etree.SubElement(active_target, QN("titlePart" if tag == "TITLEPART" else "title"))
            _copy_attributes(child, node, {"type", "rend", "style", "subtype"})
            _convert_inline(child, node)

        elif tag == "LANG":
            node = etree.SubElement(active_target, QN("hi"))
            if child.get("iso"):
                node.set("{http://www.w3.org/XML/1998/namespace}lang", child.get("iso"))
            _copy_attributes(child, node, {"type", "rend"})
            _convert_inline(child, node)

        else:
            node = etree.SubElement(active_target, QN("rs"), type=tag)
            _copy_attributes(child, node, set())
            _convert_inline(child, node)

        if child.tail:
            _append_text(active_target, child.tail)


def _convert_top_level(source: etree._Element, target: etree._Element) -> None:
    wrapper = etree.Element("WRAPPER")
    wrapper.append(source)
    _convert_inline(wrapper, target)


def _article_type(div_start: etree._Element) -> tuple[str, str]:
    cat = div_start.get("cat")
    source_type = div_start.get("type")

    if cat:
        if cat in SCHEMA_TYPES:
            div_type = cat
        elif cat == "speech":
            div_type = "chapter"
        else:
            div_type = re.sub(r"[^A-Za-z0-9_-]+", "-", cat).strip("-") or "chapter"
    else:
        div_type = "chapter"

    if source_type in {"mixed", "performance", "prose", "verse"}:
        ana = source_type
    elif cat in {"act", "scene", "song"}:
        ana = "performance"
    elif cat == "speech":
        ana = "prose"
    else:
        ana = "mixed"

    return div_type, ana


def merge_issue(issue: MagazineIssue, schema_path: Path | None = None) -> ConversionResult:
    tei = etree.Element(QN("TEI"), nsmap={None: TEI_NS})
    header = etree.SubElement(tei, QN("teiHeader"))
    file_desc = etree.SubElement(header, QN("fileDesc"))
    title_stmt = etree.SubElement(file_desc, QN("titleStmt"))
    title = etree.SubElement(title_stmt, QN("title"))
    title.text = issue.issue_key
    publication = etree.SubElement(file_desc, QN("publicationStmt"))
    etree.SubElement(publication, QN("publisher")).text = "OCR conversion"
    source_desc = etree.SubElement(file_desc, QN("sourceDesc"))
    bibl = etree.SubElement(source_desc, QN("bibl"))
    bibl.text = ", ".join(source.path.name for source in issue.sources)

    text = etree.SubElement(tei, QN("text"))
    body = etree.SubElement(text, QN("body"))
    warnings: list[ConversionWarning] = []
    div_stack: list[etree._Element] = []

    for source in issue.sources:
        try:
            root = parse_page(source.path)
        except (etree.XMLSyntaxError, ValueError) as exc:
            warnings.append(ConversionWarning(source=str(source.path), code="PAGE_PARSE_ERROR", message=str(exc)))
            continue

        parent = div_stack[-1] if div_stack else body
        etree.SubElement(parent, QN("pb"), facs=source.path.name)

        for child in root:
            if child.tag == "NAV_HEADER":
                continue
            if child.tag == "DIV_START":
                div_type, ana = _article_type(child)
                parent = div_stack[-1] if div_stack else body
                div = etree.SubElement(parent, QN("div"), type=div_type, ana=ana)
                if child.get("author"):
                    div.set("resp", child.get("author"))
                if child.get("divStartID"):
                    div.set("{http://www.w3.org/XML/1998/namespace}id", child.get("divStartID"))
                if child.get("endPtr"):
                    div.set("source", child.get("endPtr"))
                legacy: list[str] = []
                if child.get("cat"):
                    legacy.append(f"DIV_START:cat={child.get('cat')}")
                if child.get("type"):
                    legacy.append(f"DIV_START:type={child.get('type')}")
                if legacy:
                    div.set("ana", " ".join([ana] + legacy))
                div_stack.append(div)
            elif child.tag == "DIV_END":
                if div_stack:
                    div_stack.pop()
            else:
                parent = div_stack[-1] if div_stack else body
                _convert_top_level(child, parent)

    if div_stack:
        warnings.append(ConversionWarning(
            source=issue.issue_key,
            code="UNBALANCED_DIVISION",
            message="One or more DIV_START elements lacked DIV_END",
        ))

    tree = etree.ElementTree(tei)
    return ConversionResult(tei=tree, source=issue.issue_key, warnings=warnings)


def merge_all_issues(data_dir: Path | str) -> list[tuple[MagazineIssue, ConversionResult]]:
    sources = discover_sources(data_dir)
    return [(issue, merge_issue(issue)) for issue in group_by_issue(sources)]


XML_NS = "http://www.w3.org/XML/1998/namespace"
XML_ID = f"{{{XML_NS}}}id"


def _local_name(element: etree._Element) -> str:
    return etree.QName(element).localname


def _valid_xml_id(value: str, element_name: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", value):
        return value
    prefix = re.sub(r"[^A-Za-z0-9_.-]+", "_", element_name).strip("_") or "id"
    return f"{prefix}_{value}"


def _replace_element(
    source: etree._Element,
    target_name: str,
    attributes: dict[str, str] | None = None,
) -> etree._Element:
    target = etree.Element(QN(target_name), nsmap=source.nsmap)
    for name, value in (attributes or {}).items():
        target.set(name, value)
    target.text = source.text
    for child in list(source):
        target.append(child)
    target.tail = source.tail
    parent = source.getparent()
    if parent is not None:
        parent.replace(source, target)
    return target


def _clean_ana(element: etree._Element, remove_predicate) -> list[str]:
    ana = element.get("ana")
    if not ana:
        return []
    tokens = ana.split()
    kept = [token for token in tokens if not remove_predicate(token)]
    if kept:
        element.set("ana", " ".join(kept))
    else:
        element.attrib.pop("ana", None)
    return kept


def _postprocess_p(paragraph: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    ana = paragraph.get("ana")
    if not ana:
        return False
    tokens = ana.split()
    ids = [token for token in tokens if re.fullmatch(r"P:parID=[^\s]+", token)]
    if not ids:
        return False
    if len(ids) > 1:
        warnings.append(PostProcessWarning(
            source=source,
            code="AMBIGUOUS_PARAGRAPH_ID",
            message="Paragraph has more than one P:parID token",
        ))
        return False
    value = ids[0].split("=", 1)[1]
    existing = paragraph.get(XML_ID)
    xml_id_value = _valid_xml_id(value, "p")
    if existing and existing != xml_id_value:
        warnings.append(PostProcessWarning(
            source=source,
            code="PARAGRAPH_XML_ID_CONFLICT",
            message=f"Existing xml:id={existing!r}; legacy P:parID={value!r}",
        ))
    elif not existing:
        paragraph.set(XML_ID, xml_id_value)
    kept = [token for token in tokens if token != ids[0]]
    if kept:
        paragraph.set("ana", " ".join(kept))
    else:
        paragraph.attrib.pop("ana", None)
    return True


def _postprocess_division(division: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    ana = division.get("ana")
    tokens = ana.split() if ana else []
    cat_tokens = [token for token in tokens if token.startswith("DIV_START:cat=")]
    if len(cat_tokens) == 1:
        category = cat_tokens[0].split("=", 1)[1]
        if category:
            if division.get("type") != category:
                division.set("type", category)
                changed = True
    elif len(cat_tokens) > 1:
        warnings.append(PostProcessWarning(
            source=source,
            code="AMBIGUOUS_DIVISION_CATEGORY",
            message="Division has multiple DIV_START:cat tokens",
        ))

    kept = []
    seen = set()
    for token in tokens:
        if token.startswith("DIV_START:"):
            changed = True
            continue
        if token in seen:
            changed = True
            continue
        seen.add(token)
        kept.append(token)
    if kept:
        cleaned = " ".join(kept)
        if ana != cleaned:
            division.set("ana", cleaned)
            changed = True
    elif ana:
        division.attrib.pop("ana", None)
        changed = True

    if "source" in division.attrib:
        division.attrib.pop("source")
        changed = True
    return changed


def _postprocess_person_lists(root: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    for division in list(root.xpath("//*[local-name()='div' and @type='persList']")):
        performance = False
        parent = division.getparent()
        while parent is not None:
            if _local_name(parent) == "div":
                ancestor_ana = parent.get("ana") or ""
                if "performance" in ancestor_ana.split():
                    performance = True
                    break
            parent = parent.getparent()
        list_name = "castList" if performance else "listPerson"

        attrs = {}
        for name in ("xml:id", "rend", "n"):
            key = XML_ID if name == "xml:id" else name
            if division.get(key) is not None:
                attrs[key] = division.get(key)
        replacement = _replace_element(division, list_name, attrs)

        children = list(replacement)
        head_created = False
        for child in children:
            if _local_name(child) in {"title", "titlePart", "head"}:
                if _local_name(child) == "title":
                    parts = child.xpath(".//*[local-name()='titlePart']")
                    if parts:
                        head = etree.Element(QN("head"))
                        for index, part in enumerate(parts):
                            if index:
                                head.text = (head.text or "") + " "
                            _copy_text_and_children(part, head)
                        child.addprevious(head)
                        replacement.remove(child)
                elif _local_name(child) == "titlePart" and not head_created:
                    head = etree.Element(QN("head"))
                    head.text = child.text
                    child.getparent().remove(child)
                    replacement.insert(0, head)
                    head_created = True

        entry_name = "castItem" if performance else "person"
        for rs in list(replacement.xpath(".//*[local-name()='rs' and @type='person']")):
            entry = _replace_element(rs, entry_name)
            entry.attrib.pop("type", None)
            entry.attrib.pop("subtype", None)

        for lb in list(replacement.xpath(".//*[local-name()='lb']")):
            lb_parent = lb.getparent()
            if lb_parent is not None:
                lb_parent.remove(lb)
        changed = True
    return changed


def _copy_text_and_children(source: etree._Element, target: etree._Element) -> None:
    target.text = (target.text or "") + (source.text or "")
    for child in list(source):
        target.append(child)


def _postprocess_list_person_castlists(root: etree._Element) -> bool:
    changed = False
    for list_person in list(root.xpath("//*[local-name()='listPerson']")):
        performance = False
        parent = list_person.getparent()
        while parent is not None:
            if _local_name(parent) == "div":
                ancestor_ana = parent.get("ana") or ""
                if "performance" in ancestor_ana.split():
                    performance = True
                    break
            parent = parent.getparent()
        if not performance:
            continue

        attrs = {}
        for name in (XML_ID, "rend", "n"):
            if list_person.get(name) is not None:
                attrs[name] = list_person.get(name)
        cast_list = _replace_element(list_person, "castList", attrs)

        for person in list(cast_list.xpath(".//*[local-name()='person']")):
            person_attrs = {}
            for name in person.attrib:
                if name in {XML_ID, "rend", "n", "role", "type"}:
                    person_attrs[name] = person.get(name)
            cast_item = _replace_element(person, "castItem", person_attrs)
            cast_item.attrib.pop("type", None)
        changed = True
    return changed


def _postprocess_spc(root: etree._Element) -> bool:
    changed = False
    for rs in list(root.xpath("//*[local-name()='rs' and @type='SPC']")):
        attrs = {}
        if rs.get(XML_ID) is not None:
            attrs["{%s}id" % XML_NS] = rs.get(XML_ID)
        hi = _replace_element(rs, "hi", attrs)
        hi.attrib.pop("type", None)
        hi.set("rend", "spaced")
        hi.attrib.pop("ana", None)
        changed = True
    return changed


def _postprocess_symbol(root: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    for rs in list(root.xpath("//*[local-name()='rs' and @type='SYMBOL']")):
        ana = rs.get("ana")
        tokens = ana.split() if ana else []
        type_tokens = [token for token in tokens if token.startswith("SYMBOL:type=")]
        if len(type_tokens) != 1:
            warnings.append(PostProcessWarning(
                source=source,
                code="AMBIGUOUS_SYMBOL_TYPE",
                message="SYMBOL element does not contain exactly one type token",
            ))
            continue
        value = type_tokens[0].split("=", 1)[1]
        if not value:
            warnings.append(PostProcessWarning(
                source=source,
                code="AMBIGUOUS_SYMBOL_TYPE",
                message=f"SYMBOL type is not usable: {value!r}",
            ))
            continue
        kept = [token for token in tokens if token != type_tokens[0] and token.startswith("SYMBOL:")]
        ana_value = " ".join(["symbol"] + kept)
        attrs = {"type": value, "ana": ana_value}
        _replace_element(rs, "milestone", attrs)
        changed = True
    return changed


def _postprocess_generic_ids(root: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    id_re = re.compile(r"^[A-Z][A-Z0-9_]*:(?:parID|titleID)=([^\s]+)$")
    for element in root.xpath("//*"):
        if _local_name(element) == "p":
            continue
        ana = element.get("ana")
        if not ana:
            continue
        tokens = ana.split()
        id_tokens = [token for token in tokens if id_re.fullmatch(token)]
        if not id_tokens:
            continue
        if len(id_tokens) > 1:
            warnings.append(PostProcessWarning(
                source=source,
                code="AMBIGUOUS_LEGACY_ID",
                message=f"{_local_name(element)} has more than one legacy ID token",
            ))
            continue
        match = id_re.fullmatch(id_tokens[0])
        value = match.group(1)
        existing = element.get(XML_ID)
        xml_id_value = _valid_xml_id(value, _local_name(element))
        if existing and existing != xml_id_value:
            warnings.append(PostProcessWarning(
                source=source,
                code="LEGACY_XML_ID_CONFLICT",
                message=f"Existing xml:id={existing!r}; legacy ID={value!r}",
            ))
        elif not existing:
            element.set(XML_ID, xml_id_value)
        kept = [token for token in tokens if token != id_tokens[0]]
        if kept:
            element.set("ana", " ".join(kept))
        else:
            element.attrib.pop("ana", None)
        changed = True

    return changed


def _postprocess_hi(root: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    for hi in list(root.xpath("//*[local-name()='hi']")):
        ana = hi.get("ana")
        if not ana:
            continue
        tokens = ana.split()
        lang_tokens = [token for token in tokens if token.startswith("LANG:iso=")]
        if not lang_tokens:
            continue
        if len(lang_tokens) != 1:
            warnings.append(PostProcessWarning(
                source=source,
                code="AMBIGUOUS_HI_LANGUAGE",
                message="hi has multiple LANG:iso tokens",
            ))
            continue
        value = lang_tokens[0].split("=", 1)[1]
        xml_lang = hi.get("{%s}lang" % XML_NS)
        if xml_lang is None:
            warnings.append(PostProcessWarning(
                source=source,
                code="HI_LANGUAGE_UNVALIDATED",
                message=f"LANG:iso={value} has no matching xml:lang",
            ))
            continue
        if xml_lang != value:
            warnings.append(PostProcessWarning(
                source=source,
                code="HI_LANGUAGE_CONFLICT",
                message=f"xml:lang={xml_lang!r}; LANG:iso={value!r}",
            ))
            continue
        kept = [token for token in tokens if token != lang_tokens[0]]
        if kept:
            hi.set("ana", " ".join(kept))
        else:
            hi.attrib.pop("ana", None)
        changed = True
    return changed


def _postprocess_fw(root: etree._Element, warnings: list[PostProcessWarning], source: str) -> bool:
    changed = False
    for fw in list(root.xpath("//*[local-name()='fw']")):
        ana = fw.get("ana")
        if not ana:
            continue
        num_match = re.search(r"(?:^|\s)FT:num=([^\s]+)", ana)
        c_text_match = re.search(r"(?:^|\s)FT:c_text=(.*)$", ana)
        if num_match:
            value = num_match.group(1)
            existing = fw.get("n")
            if existing and existing != value:
                warnings.append(PostProcessWarning(
                    source=source,
                    code="FW_NUMBER_CONFLICT",
                    message=f"Existing fw/@n={existing!r}; FT:num={value!r}",
                ))
            elif not existing:
                fw.set("n", value)
            changed = True
        if c_text_match:
            text_value = c_text_match.group(1).strip()
            if text_value:
                if fw.text or len(fw):
                    warnings.append(PostProcessWarning(
                        source=source,
                        code="FW_TEXT_CONFLICT",
                        message="Existing fw content would be overwritten",
                    ))
                else:
                    fw.text = text_value
                changed = True

        kept = ana
        if num_match:
            kept = re.sub(r"(?:^|\s)FT:num=[^\s]+", "", kept).strip()
        if c_text_match:
            kept = re.sub(r"(?:^|\s)FT:c_text=.*$", "", kept).strip()
        if kept:
            fw.set("ana", " ".join(kept.split()))
        else:
            fw.attrib.pop("ana", None)
    return changed


def postprocess_xml_tree(tree: etree._ElementTree, source: str = "<memory>") -> PostProcessResult:
    root = tree.getroot()
    warnings: list[PostProcessWarning] = []
    changed = False

    for paragraph in list(root.xpath("//*[local-name()='p']")):
        changed |= _postprocess_p(paragraph, warnings, source)
    for division in list(root.xpath("//*[local-name()='div']")):
        changed |= _postprocess_division(division, warnings, source)
    changed |= _postprocess_person_lists(root, warnings, source)
    changed |= _postprocess_list_person_castlists(root)
    changed |= _postprocess_spc(root)
    changed |= _postprocess_symbol(root, warnings, source)
    changed |= _postprocess_generic_ids(root, warnings, source)
    changed |= _postprocess_hi(root, warnings, source)
    changed |= _postprocess_fw(root, warnings, source)

    # Duplicate paragraph IDs and all other xml:id values are checked once after conversion.
    seen: dict[str, etree._Element] = {}
    for element in root.iter():
        value = element.get(XML_ID)
        if value is None:
            continue
        if value in seen:
            warnings.append(PostProcessWarning(
                source=source,
                code="DUPLICATE_XML_ID",
                message=f"Duplicate xml:id={value!r}",
            ))
        else:
            seen[value] = element

    return PostProcessResult(tree=tree, source=source, warnings=warnings, changed=changed)


def postprocess_xml_path(path: Path | str, dry_run: bool = False) -> PostProcessResult:
    xml_path = Path(path)
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        tree = etree.parse(str(xml_path), parser)
    except (etree.XMLSyntaxError, OSError) as exc:
        return PostProcessResult(
            tree=None,
            source=str(xml_path),
            warnings=[PostProcessWarning(source=str(xml_path), code="POSTPROCESS_PARSE_ERROR", message=str(exc))],
            changed=False,
        )
    result = postprocess_xml_tree(tree, str(xml_path))
    if result.changed and not dry_run:
        tree.write(str(xml_path), encoding="utf-8", xml_declaration=True, pretty_print=True)
    return result


def postprocess_directory(directory: Path | str, dry_run: bool = False) -> list[PostProcessResult]:
    root = Path(directory)
    if root.is_file():
        return [postprocess_xml_path(root, dry_run=dry_run)]
    results = []
    for path in sorted(root.rglob("*.xml")):
        results.append(postprocess_xml_path(path, dry_run=dry_run))
    return results


def validate_xml(
    xml: etree._Element | etree._ElementTree | Path | str,
    schema: Path | str | None = None,
) -> ValidationResult:
    if isinstance(xml, (Path, str)):
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        tree = etree.parse(str(xml), parser)
    elif isinstance(xml, etree._Element):
        tree = etree.ElementTree(xml)
    else:
        tree = xml

    if schema is None:
        schema = Path(__file__).resolve().parent.parent / "schema" / "Insel-custom.rng"
    relaxng_document = etree.parse(str(schema), etree.XMLParser(resolve_entities=False, no_network=True))
    relaxng = etree.RelaxNG(relaxng_document)
    valid = relaxng.validate(tree)
    errors = [str(error) for error in relaxng.error_log] if not valid else []
    return ValidationResult(valid=valid, errors=errors)
