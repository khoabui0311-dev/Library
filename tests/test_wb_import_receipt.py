"""WB-IMPORT-01: receipt provenance must not alias mutable caller mapping.
Synthetic CSV and XLSX only. Independently derive exact expected payloads/hashes.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from threading import Lock
import unittest
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'components'/p) for p in ('workbook', 'electrochemistry')]
from table_import import csv_snapshot, xlsx_snapshot
from workbook import verify


def expected_digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def mapping():
    return [dict(index=0, id='f', label='Frequency', quantity='frequency', unit='Hz'),
            dict(index=1, id='z', label='Z real', quantity='impedance', unit='ohm')]


def xlsx_bytes():
    wb=Workbook(); ws=wb.active; ws.title='Data'
    for row in [('f/Hz','Re/Ohm','note'),(100,5,'first'),(10,55,'second'),(10,56,'repeat')]:
        ws.append(row)
    out=BytesIO(); wb.save(out); wb.close(); return out.getvalue()


class FrozenImportReceiptTests(unittest.TestCase):
    def source(self, fmt):
        if fmt == 'csv':
            raw=b'f/Hz,Re/Ohm,note\n100,5,first\n10,55,second\n10,56,repeat\n'
            bounds=None
            def call(m):
                return csv_snapshot(raw,'eis-probe',encoding='utf-8',delimiter=',',header_rows=1,decimal='.',mapping=m)
            ids=['record-2','record-3','record-4']
            origin=dict(format='csv',source_sha256=sha256(raw).hexdigest(),encoding='utf-8',delimiter=',',header_rows=1,row_id_kind='logical_record')
        else:
            raw=xlsx_bytes(); bounds=[1,4,1,3]
            def call(m):
                return xlsx_snapshot(raw,'eis-probe',sheet='Data',bounds=bounds,header_rows=1,decimal='.',mapping=m)
            ids=['row-2','row-3','row-4']
            origin=dict(format='xlsx',source_sha256=sha256(raw).hexdigest(),sheet='Data',bounds=[1,4,1,3],header_rows=1,row_id_kind='worksheet_row')
        return call, ids, origin, bounds

    def expected(self, ids, origin):
        columns=[dict(id='f',label='Frequency',quantity='frequency',unit='Hz',values=[100,10,10]),
                 dict(id='z',label='Z real',quantity='impedance',unit='ohm',values=[5,55,56])]
        if origin['format']=='csv':
            for col in columns: col['values']=[float(v) for v in col['values']]
        p=dict(dataset_id='eis-probe',revision=0,row_ids=ids,columns=columns,excluded=[])
        book=dict(p,sha256=expected_digest(p))
        q=dict(origin,decimal='.',headers=['f/Hz','Re/Ohm','note'],mapping=mapping(),omitted_columns=[2],row_ids=ids,dataset_sha256=book['sha256'])
        receipt=dict(q,import_sha256=expected_digest(q))
        return book, receipt

    def assert_frozen(self, book, receipt, ids, origin):
        expected_book, expected_receipt=self.expected(ids,origin)
        self.assertEqual(book,expected_book)
        self.assertEqual(receipt,expected_receipt)
        self.assertEqual(verify(book),book)
        self.assertEqual(receipt['import_sha256'],expected_digest({k:v for k,v in receipt.items() if k!='import_sha256'}))

    def run_mutation(self, fmt, mutation):
        call,ids,origin,bounds=self.source(fmt); m=mapping()
        book,receipt=call(m); self.assert_frozen(book,receipt,ids,origin)
        # A caller edits its UI selection after the historical import.
        mutation(m)
        if bounds is not None: bounds[0]=2
        self.assert_frozen(book,receipt,ids,origin)
        self.assertIsNot(receipt['mapping'],m)

    def test_csv_nested_mapping_field_is_frozen(self):
        self.run_mutation('csv',lambda m:m[0].__setitem__('unit','kHz'))

    def test_xlsx_nested_mapping_field_and_bounds_are_frozen(self):
        self.run_mutation('xlsx',lambda m:m[0].__setitem__('unit','kHz'))

    def test_csv_list_append_is_frozen(self):
        self.run_mutation('csv',lambda m:m.append(dict(index=2,id='note',label='Note',quantity='note',unit='1')))

    def test_xlsx_list_replacement_is_frozen(self):
        self.run_mutation('xlsx',lambda m:m.__setitem__(0,dict(m[0],label='New label',unit='kHz')))

    def test_two_csv_receipts_independent_of_each_other_and_caller(self):
        self.check_two_receipts('csv')

    def test_two_xlsx_receipts_independent_of_each_other_and_caller(self):
        self.check_two_receipts('xlsx')

    def test_csv_invalid_uncopyable_metadata_keeps_validation_error(self):
        self.check_invalid_metadata('csv')

    def test_xlsx_invalid_uncopyable_metadata_keeps_validation_error(self):
        self.check_invalid_metadata('xlsx')

    def check_invalid_metadata(self, fmt):
        call, _, _, _ = self.source(fmt)
        # Invalid Python metadata must reach the unchanged schema validation;
        # copying an arbitrary Lock first instead raises a pickle TypeError.
        m = mapping()
        m[0]['unit'] = Lock()
        with self.assertRaisesRegex(ValueError, 'Explicit column metadata required'):
            call(m)
        self.assertEqual(m[1], mapping()[1])

    def check_two_receipts(self, fmt):
        call,ids,origin,_=self.source(fmt); m=mapping(); old=deepcopy(m)
        b1,r1=call(m);b2,r2=call(m)
        self.assert_frozen(b1,r1,ids,origin);self.assert_frozen(b2,r2,ids,origin)
        self.assertEqual(r1,r2)
        r1['mapping'][0]['unit']='kHz'
        self.assertEqual(m,old)
        self.assert_frozen(b2,r2,ids,origin)
        self.assertEqual(b1,b2)
        # Directly editing a returned receipt contradicts its frozen hash;
        # only that edited object is invalid, not the independent original.
        self.assertNotEqual(r1['import_sha256'],expected_digest({k:v for k,v in r1.items() if k!='import_sha256'}))


if __name__=='__main__': unittest.main()
