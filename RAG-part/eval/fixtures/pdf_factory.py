"""Construct minimal clearly synthetic text/blank PDF test artifacts."""
from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import (
    BooleanObject, DecodedStreamObject, DictionaryObject,
    NameObject, NumberObject, StreamObject,
)

def synthetic_pdf(page_texts):
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    kids = []
    for text in page_texts:
        page_id = len(objects) + 1
        content_id = page_id + 1
        kids.append(f'{page_id} 0 R')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>'.encode())
        escaped = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        stream = ('BT /F1 12 Tf 72 720 Td (' + escaped + ') Tj ET').encode('ascii') if text else b''
        objects.append(b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream')
    objects[1] = ('<< /Type /Pages /Kids [' + ' '.join(kids) + f'] /Count {len(kids)} >>').encode()
    data = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data)); data.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(data)
    data.extend(f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(data)


def synthetic_fax_pdf():
    """One 240x240 page with a black H at x/y 60..180.

    At scale 1, pixel (72,72) is black, (120,72) is white, and
    (120,120) is black. These relative positions remain stable at any scale.
    """
    writer = PdfWriter()
    page = writer.add_blank_page(width=240, height=240)
    # CCITT T.4 one-dimensional runs. Each row is W0 B2 W4 B2 (11000011)
    # except the two middle rows, W0 B8 (11111111), forming an 8x8 H.
    eol = '000000000001'
    side_bars = '00110101' + '11' + '1011' + '11'
    cross_bar = '00110101' + '000101'
    bits = ''.join(eol + (cross_bar if row in (3, 4) else side_bars)
                   for row in range(8)) + eol * 6
    bits += '0' * (-len(bits) % 8)
    image = StreamObject()
    image._data = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    image.update({
        NameObject('/Type'): NameObject('/XObject'),
        NameObject('/Subtype'): NameObject('/Image'),
        NameObject('/Width'): NumberObject(8),
        NameObject('/Height'): NumberObject(8),
        NameObject('/ColorSpace'): NameObject('/DeviceGray'),
        NameObject('/BitsPerComponent'): NumberObject(1),
        NameObject('/Filter'): NameObject('/CCITTFaxDecode'),
        NameObject('/DecodeParms'): DictionaryObject({
            NameObject('/K'): NumberObject(0),
            NameObject('/Columns'): NumberObject(8),
            NameObject('/Rows'): NumberObject(8),
            NameObject('/EndOfLine'): BooleanObject(True),
        }),
    })
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/XObject'): DictionaryObject({NameObject('/Im0'): writer._add_object(image)}),
    })
    content = DecodedStreamObject()
    content.set_data(b'q 120 0 0 120 60 60 cm /Im0 Do Q')
    page[NameObject('/Contents')] = writer._add_object(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
