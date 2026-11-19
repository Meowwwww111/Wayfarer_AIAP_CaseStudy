"""Synthetic post-evaluation reader regressions; no answer-key fixtures."""
from pathlib import Path
import tempfile
import unittest
import pymupdf
from manifest_reader import NeedsReview
from wayfarer_core.evidence import RegisteredDocument, Row, read_claimed_amount, read_document, read_guest_count

def doc(lines,role='claim'):
    return RegisteredDocument('C-8001','example.pdf',role,1,'a'*64,
        [Row(t,1,(0,i*10,200,i*10+9)) for i,t in enumerate(lines)])

class GeneralizationTests(unittest.TestCase):
    def test_wrapped_prose_total(self):
        d=doc(['My daily allowance is 8 days at $75, which is','$600.00. No extra allowance is claimed.'])
        self.assertEqual(read_claimed_amount(d)['claimed_sgd'],'600.00')
    def test_prose_subtotal_with_extra_is_held(self):
        with self.assertRaises(NeedsReview):
            read_claimed_amount(doc(['Daily allowance, which comes to $600.00, plus $60 extra.']))
    def test_pax_total_not_room_count(self):
        d=doc(['Total pax: 27   Rooms: 14','Room 1 Twin 2'], 'rooming_list')
        self.assertEqual(read_guest_count(d)['guest_count'],27)
    def test_header_pax_total(self):
        self.assertEqual(read_guest_count(doc(['PAX 29 / ROOMS 16'],'rooming_list'))['guest_count'],29)
    def test_conflicting_totals_held(self):
        with self.assertRaises(NeedsReview):
            read_guest_count(doc(['Total pax: 27 Rooms: 14','Total guests: 29 Rooms: 15'],'rooming_list'))
    def test_email_without_claim_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'note.pdf'
            with pymupdf.open() as pdf:
                page=pdf.new_page()
                page.insert_text((30,40),'Dear Finance team,')
                page.insert_text((30,60),'For AS-XYZ-2601-A, 8 days at $75. Total $600.')
                pdf.save(p)
            self.assertEqual(read_document(p,'C-8001').role,'claim')
    def test_hotel_without_word_hotel(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'hotel.pdf'
            with pymupdf.open() as pdf:
                page=pdf.new_page()
                page.insert_text((30,40),'Banksia Grand')
                page.insert_text((30,60),'Group rooming list')
                page.insert_text((30,80),'AS-XYZ-2601-A')
                page.insert_text((30,100),'Total pax: 27 Rooms: 14')
                pdf.save(p)
            self.assertEqual(read_document(p,'C-8001').role,'rooming_list')

if __name__=='__main__': unittest.main()
