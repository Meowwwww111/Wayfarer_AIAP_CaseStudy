"""Versioned local reconciliation workbooks; not a certified Accounting import template."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'


def workbook(headers, rows, title):
    sheet = ET.Element('worksheet', xmlns=NS)
    data = ET.SubElement(sheet, 'sheetData')
    for index, values in enumerate([headers, *rows], 1):
        row = ET.SubElement(data, 'row', r=str(index))
        for value in values:
            # Tuple values are exact numeric money cells; all text is inline, never formulas.
            if isinstance(value, tuple):
                cell = ET.SubElement(row, 'c', t='n')
                ET.SubElement(cell, 'v').text = value[0]
            else:
                cell = ET.SubElement(row, 'c', t='inlineStr')
                ET.SubElement(ET.SubElement(cell, 'is'), 't').text = str(value or '')
    files = {
        '[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        '_rels/.rels': '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        'xl/workbook.xml': f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{title}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels': '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml': ET.tostring(sheet, encoding='utf-8', xml_declaration=True),
    }
    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    # Independently re-read the produced cells and count/type-check numeric values.
    with ZipFile(BytesIO(output.getvalue())) as archive:
        parsed = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        actual = parsed.findall(f'{{{NS}}}sheetData/{{{NS}}}row')
        assert len(actual) == len(rows) + 1
        for actual_row, expected in zip(actual, [headers, *rows]):
            cells = list(actual_row)
            assert len(cells) == len(expected)
            for cell, value in zip(cells, expected):
                assert cell.find(f'{{{NS}}}f') is None
                if isinstance(value, tuple):
                    assert cell.get('t') == 'n' and cell.find(f'{{{NS}}}v').text == value[0]
                else:
                    assert (cell.find(f'{{{NS}}}is/{{{NS}}}t').text or '') == str(value or '')
    return output.getvalue()
