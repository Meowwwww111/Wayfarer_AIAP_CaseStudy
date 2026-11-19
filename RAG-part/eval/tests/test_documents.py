"""Synthetic admitted-document decoder tests; never raw client documents."""
import hashlib
import json
import unittest
from types import SimpleNamespace

from poc.wayfarer_ai.errors import BoundaryError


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


def document(content, media_type):
    return SimpleNamespace(content=content, mediaType=media_type,
                           reference=SimpleNamespace(digest=hashlib.sha256(content).hexdigest()))


class DocumentDecoderTests(unittest.TestCase):
    def setUp(self):
        from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
        self.decoder = AdmittedDocumentDecoder(timeout_seconds=5.0)

    def test_json_keeps_exact_coordinates_and_only_selected_pages(self):
        pages = [{'page': n, 'sections': [{'section': 'detail', 'anchor': f'a{n}', 'text': f'SYNTHETIC page {n}', 'readable': True}]} for n in [1, 2]]
        result = self.decoder.decode(document(json.dumps(pages).encode(), 'application/vnd.wayfarer.sections+json'), [2])
        self.assertEqual([p.page for p in result], [2])
        self.assertEqual(result[0].sections[0].anchor, 'a2')

    def test_pdf_preserves_physical_pages_and_blank_gap_without_ocr(self):
        result = self.decoder.decode(document(synthetic_pdf(['SYNTHETIC leader TL-SYN-001', '']), 'application/pdf'), [1, 2])
        self.assertEqual([p.page for p in result], [1, 2])
        self.assertIn('TL-SYN-001', result[0].sections[0].text)
        self.assertEqual(result[0].sections[0].anchor, 'page-1-text')
        self.assertFalse(result[1].sections[0].readable)
        self.assertEqual(result[1].sections[0].text, '')

    def test_hash_mismatch_rejected_before_parsing(self):
        doc = document(b'SYNTHETIC malformed pdf', 'application/pdf')
        doc.reference.digest = '0' * 64
        with self.assertRaises(BoundaryError) as raised:self.decoder.decode(doc, [1])
        self.assertEqual(raised.exception.code, 'INVALID_PROVENANCE')

    def test_malformed_pdf_error_does_not_echo_content(self):
        marker = b'SYNTHETIC-PROHIBITED-MARKER'
        with self.assertRaises(BoundaryError) as raised:
            self.decoder.decode(document(marker, 'application/pdf'), [1])
        self.assertNotIn(marker.decode(), str(raised.exception))

    def test_missing_pages_invalid_types_and_unknown_formats_are_rejected(self):
        cases = [(document(b'[]', 'application/vnd.wayfarer.sections+json'), [1]),
                 (document(b'[]', 'application/vnd.wayfarer.sections+json'), [True]),
                 (document(b'[]', 'application/vnd.wayfarer.sections+json'), [1, 1]),
                 (document(b'SYNTHETIC', 'text/plain'), [1])]
        for doc, pages in cases:
            with self.subTest(pages=pages, format=doc.mediaType), self.assertRaises(BoundaryError):
                self.decoder.decode(doc, pages)

    def test_duplicate_json_keys_and_oversize_content_are_denied(self):
        for doc in [document(b'[{"page":1,"page":2,"sections":[]}]', 'application/vnd.wayfarer.sections+json'),
                    document(b'x' * 5_000_001, 'application/pdf')]:
            with self.assertRaises(BoundaryError):self.decoder.decode(doc, [1])


class PdfBoundsTests(unittest.TestCase):
    def test_compressed_stream_limit_is_enforced_before_text_extraction(self):
        import io
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf (' + b'x' * 10_000_000 + b') Tj ET')
        page[NameObject('/Contents')] = writer._add_object(stream.flate_encode())
        buffer = io.BytesIO(); writer.write(buffer)
        with self.assertRaises(BoundaryError) as caught:
            AdmittedDocumentDecoder().decode(document(buffer.getvalue(), 'application/pdf'), [1])
        self.assertEqual(caught.exception.code, 'BUDGET_EXHAUSTED')

    def test_encrypted_pdf_is_rejected_without_password_or_content_logging(self):
        import io
        from pypdf import PdfWriter
        from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
        writer=PdfWriter();writer.add_blank_page(width=612,height=792);writer.encrypt('SYNTHETIC-password')
        buffer=io.BytesIO();writer.write(buffer)
        with self.assertRaises(BoundaryError) as caught:
            AdmittedDocumentDecoder().decode(document(buffer.getvalue(),'application/pdf'),[1])
        self.assertEqual(caught.exception.code,'INVALID_PROVENANCE')

    def test_worker_deadline_stops_parsing(self):
        from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
        with self.assertRaises(BoundaryError) as caught:
            AdmittedDocumentDecoder(timeout_seconds=0.001).decode(document(synthetic_pdf(['SYNTHETIC']), 'application/pdf'), [1])
        self.assertEqual(caught.exception.code,'TIMEOUT')
