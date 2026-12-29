from pathlib import Path

from ai_schema_txtannotation_workflow.workflow import (
    discover_sources,
    group_by_issue,
    merge_issue,
    validate_xml,
)


TEI_NS = "http://www.tei-c.org/ns/1.0"
NS = {"tei": TEI_NS}


def write_page(path: Path, body: str) -> Path:
    path.write_text(
        '<?xml version="1.0"?><PAGE>'
        '<NAV_HEADER><PUBL_DATE><PUBL_DAY>1</PUBL_DAY><PUBL_MONTH>2</PUBL_MONTH>'
        '<PUBL_YEAR>1911</PUBL_YEAR></PUBL_DATE></NAV_HEADER>'
        f"{body}</PAGE>",
        encoding="utf-8",
    )
    return path


def test_discovery_accepts_a_n_and_i(tmp_path: Path):
    write_page(tmp_path / "WR-03-02-14_n0321.xml", "<P>text</P>")
    write_page(tmp_path / "WR-03-02-14_a0322.xml", "<P>text</P>")
    write_page(tmp_path / "WR-03-02-14_i0323.xml", "<P>text</P>")
    write_page(tmp_path / "WR-03-02-14_support.xml", "<P>text</P>")

    sources = discover_sources(tmp_path)

    assert len(sources) == 3
    assert {source.page_style for source in sources} == {"n", "a", "i"}


def test_issue_merges_pages_with_pb_facs(tmp_path: Path):
    first = write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        '<DIV_START cat="prose"/><P>First</P><DIV_END/>',
    )
    second = write_page(
        tmp_path / "WR-03-02-14_n0322.xml",
        '<DIV_START cat="letter"/><P>Second</P><DIV_END/>',
    )

    sources = discover_sources(tmp_path)
    issues = group_by_issue(sources)

    assert len(issues) == 1
    result = merge_issue(issues[0])
    assert result.tei is not None
    root = result.tei.getroot()
    page_boundaries = root.xpath("//tei:pb", namespaces=NS)

    assert [pb.get("facs") for pb in page_boundaries] == [first.name, second.name]
    divisions = root.xpath("//tei:div", namespaces=NS)
    assert [division.get("type") for division in divisions] == ["prose", "letter"]
    assert not root.xpath(
        "//tei:rs[@type='DIV_START' or @type='DIV_END']",
        namespaces=NS,
    )


def test_tab_indents_paragraph_and_is_removed(tmp_path: Path):
    write_page(tmp_path / "WR-03-02-14_n0321.xml", "<P><TAB/>Indented text</P>")
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    p = result.tei.xpath("//tei:p", namespaces=NS)[0]

    assert p.get("rend") == "indent"
    assert "Indented text" in "".join(p.itertext())


def test_div_start_type_is_wrapped_as_div_without_rs(tmp_path: Path):
    write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        '<DIV_START type="verse" divStartID="ds1" endPtr="page.xml#end"/>'
        '<P>Verse line</P><DIV_END/>',
    )
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    root = result.tei.getroot()
    division = root.xpath("//tei:div", namespaces=NS)[0]

    assert division.get("ana").startswith("verse")
    assert "DIV_START:type=verse" in division.get("ana")
    assert "ds1" in str(division.get("{%s}id" % "http://www.w3.org/XML/1998/namespace"))
    assert division.get("source") == "page.xml#end"
    assert not root.xpath("//tei:rs[@type='DIV_START' or @type='DIV_END']", namespaces=NS)


def test_nested_div_in_table_is_div_not_rs(tmp_path: Path):
    write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        '<TABLE><ROW><CELL><DIV_START type="verse"/><P>Verse</P><DIV_END/></CELL></ROW></TABLE>',
    )
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    root = result.tei.getroot()

    divisions = root.xpath("//tei:cell/tei:div", namespaces=NS)
    assert len(divisions) == 1
    assert divisions[0].get("ana") == "verse"
    assert not root.xpath("//tei:rs[@type='DIV_START' or @type='DIV_END']", namespaces=NS)


def test_top_level_le_and_separator_use_mapped_elements(tmp_path: Path):
    write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        '<DIV_START cat="prose"/><LE/><SEPARATOR type="hr"/><DIV_END/>',
    )
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    root = result.tei.getroot()

    assert root.xpath("count(//tei:lb)", namespaces=NS) == 1
    milestone = root.xpath("//tei:milestone", namespaces=NS)[0]
    assert milestone.get("type") == "hr"
    assert not root.xpath("//tei:rs[@type='LE' or @type='SEPARATOR']", namespaces=NS)


def test_word_break_maps_to_lb_attributes(tmp_path: Path):
    write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        "<P><HYPH1 cont=\"wordbreak\">word=</HYPH1><LE/>"
        "<HYPH2>break</HYPH2></P>",
    )
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    lb = result.tei.xpath("//tei:lb", namespaces=NS)[0]

    assert lb.get("break") == "no"
    assert lb.get("type") == "d"


def test_wr_element_mappings_and_attribute_preservation(tmp_path: Path):
    write_page(
        tmp_path / "WR-03-02-14_n0321.xml",
        '<DIV_START cat="prose"/><P><ERR code="ocr1">wrong</ERR>'
        '<FT place="top">footer</FT></P><DIV_END/>',
    )
    issue = group_by_issue(discover_sources(tmp_path))[0]

    result = merge_issue(issue)
    assert result.tei is not None
    sic = result.tei.xpath("//tei:sic", namespaces=NS)[0]
    fw = result.tei.xpath("//tei:fw", namespaces=NS)[0]

    assert sic.text == "wrong"
    assert "ERR:code=ocr1" in (sic.get("ana") or "")
    assert fw.text == "footer"
    assert fw.get("place") == "top"


def test_batch_output_is_grouped_by_magazine(tmp_path: Path):
    from main import write_issue_outputs

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    write_page(data_dir / "AK-01-00_a0001.xml", "<P>AK text</P>")
    write_page(data_dir / "WR-03-02-14_n0321.xml", "<P>WR text</P>")
    output_dir = tmp_path / "output"

    assert write_issue_outputs(data_dir, output_dir) == 0
    assert (output_dir / "AK-01" / "AK-01-00.xml").is_file()
    assert (output_dir / "WR-03-02" / "WR-03-02-14.xml").is_file()


def test_create_tei_document_is_valid_against_custom_schema():
    from ai_schema_txtannotation_workflow.workflow import AnnotationRequest, create_tei_document

    tree = create_tei_document(AnnotationRequest(text="OCR paragraph", title="Example"))
    validation = validate_xml(tree)

    assert validation.valid, validation.errors[:5]


def test_postprocess_paragraph_table_title_and_hi(tmp_path: Path):
    from ai_schema_txtannotation_workflow.workflow import postprocess_xml_path
    from lxml import etree

    path = tmp_path / "post.xml"
    path.write_text(
        '<?xml version="1.0"?><TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>'
        '<p ana="P:parID=04439 prose">Text</p>'
        '<table ana="TABLE:parID=06119"><row><cell>A</cell></row></table>'
        '<title ana="TITLE:titleID=tiID_2434_00277">Title</title>'
        '<hi xml:lang="fr" ana="LANG:iso=fr">bonjour</hi>'
        '</body></text></TEI>',
        encoding="utf-8",
    )

    result = postprocess_xml_path(path)
    assert result.changed
    root = etree.parse(str(path)).getroot()
    ns = {"tei": TEI_NS}

    p = root.xpath("//tei:p", namespaces=ns)[0]
    assert p.get("{%s}id" % "http://www.w3.org/XML/1998/namespace") == "p_04439"
    assert p.get("ana") == "prose"
    table = root.xpath("//tei:table", namespaces=ns)[0]
    assert table.get("{%s}id" % "http://www.w3.org/XML/1998/namespace") == "table_06119"
    title = root.xpath("//tei:title", namespaces=ns)[0]
    assert title.get("{%s}id" % "http://www.w3.org/XML/1998/namespace") == "tiID_2434_00277"
    hi = root.xpath("//tei:hi", namespaces=ns)[0]
    assert hi.get("ana") is None


def test_postprocess_existing_list_person_under_performance(tmp_path: Path):
    from ai_schema_txtannotation_workflow.workflow import postprocess_xml_path
    from lxml import etree

    path = tmp_path / "list.xml"
    path.write_text(
        '<?xml version="1.0"?><TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>'
        '<div type="chapter" ana="performance"><listPerson xml:id="persons">'
        '<head>Persons</head><person>Actor One</person><person>Actor Two</person>'
        '</listPerson></div></body></text></TEI>',
        encoding="utf-8",
    )

    result = postprocess_xml_path(path)
    assert result.changed
    root = etree.parse(str(path)).getroot()
    ns = {"tei": TEI_NS}
    assert len(root.xpath("//tei:castList", namespaces=ns)) == 1
    assert len(root.xpath("//tei:castItem", namespaces=ns)) == 2
    assert not root.xpath("//tei:listPerson", namespaces=ns)


def test_postprocess_divisions_lists_symbol_spc_fw(tmp_path: Path):
    from ai_schema_txtannotation_workflow.workflow import postprocess_xml_path
    from lxml import etree

    path = tmp_path / "post.xml"
    path.write_text(
        '<?xml version="1.0"?><TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>'
        '<div type="chapter" ana="prose DIV_START:cat=speech DIV_START:type=prose" source="legacy"><p>Hi</p></div>'
        '<div type="chapter" ana="performance"><div type="persList" ana="mixed">'
        '<rs type="person">Actor One.</rs><lb/><rs type="person">Actor Two.</rs></div></div>'
        '<p><rs type="SPC">spaced</rs><rs type="SYMBOL" ana="SYMBOL:num=2 SYMBOL:type=3dots"/> '
        '<rs type="SYMBOL" ana="SYMBOL:num=2 SYMBOL:type=undefined"/></p>'
        '<fw type="pn" ana="FT:num=562 FT:c_text=— 562 —"/>'
        '</body></text></TEI>',
        encoding="utf-8",
    )

    result = postprocess_xml_path(path)
    assert result.changed
    root = etree.parse(str(path)).getroot()
    ns = {"tei": TEI_NS}

    divisions = root.xpath("//tei:div", namespaces=ns)
    assert divisions[0].get("type") == "speech"
    assert divisions[0].get("ana") == "prose"
    assert divisions[0].get("source") is None
    assert len(root.xpath("//tei:castList", namespaces=ns)) == 1
    assert len(root.xpath("//tei:castItem", namespaces=ns)) == 2
    assert len(root.xpath("//tei:hi[@rend='spaced']", namespaces=ns)) == 1
    milestones = root.xpath("//tei:milestone", namespaces=ns)
    assert milestones[0].get("type") == "3dots"
    assert milestones[0].get("ana") == "symbol SYMBOL:num=2"
    assert milestones[1].get("type") == "undefined"
    assert milestones[1].get("ana") == "symbol SYMBOL:num=2"
    fw = root.xpath("//tei:fw", namespaces=ns)[0]
    assert fw.get("n") == "562"
    assert fw.text == "— 562 —"
    assert fw.get("ana") is None
