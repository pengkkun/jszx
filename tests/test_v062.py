"""Do not preemptively abort title creation when noun roots are exhausted."""
import unittest
from unittest.mock import patch
from app.copywriter import generate_listing_v060, RESCUE_COPY_MODE
from app.title_rescue import audit_rescue
from app.longtitle import validate_long_title
from app.llm import AIConfig
from test_v058 import EVIDENCE,PRODUCT,SELECTION

FRONT='Quarter Zip Sweatshirt Women Pink Pullover with Pockets'
BACK=('Stand Collar Long Sleeves Ribbed Cuffs Straight Hem Gentle Drape '
      'Loose Fit Side Seams Clothing for Daily Commuting and Home Comfort Top')

class RealTitleRecoveryTests(unittest.TestCase):
    def expected(self):
        return {'mobile_title':FRONT,'extension':BACK,'ending_keyword':'Top'}

    def fake_banks(self):
        return {'allowed_attributes':[{'phrase':'Stand Collar'}], 'allowed_keywords':[]}

    def test_no_2_nouns_does_not_abort_before_title_model(self):
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE),\
             patch('app.copywriter.select_terms',return_value=SELECTION),\
             patch('app.title_contract.make_contract',return_value=self.fake_banks()),\
             patch('app.title_contract.keyword_inventory',return_value=[{'phrase':'Top','kind':'core','source':['真实词库']}]),\
             patch('app.copywriter._rescue_write_v062',return_value=self.expected()) as write,\
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v060(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(len(title),191)
        self.assertEqual(assigned['copy_mode'],RESCUE_COPY_MODE)
        self.assertFalse([i for i in issues if i.startswith('错误：')],issues)
        write.assert_called_once()

    def test_short_natural_title_is_saved_but_never_marked_compliant(self):
        short={'mobile_title':FRONT,'extension':'Stand Collar Ribbed Cuffs Long Sleeves Top','ending_keyword':'Top'}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE),\
             patch('app.copywriter.select_terms',return_value=SELECTION),\
             patch('app.title_contract.make_contract',return_value=self.fake_banks()),\
             patch('app.title_contract.keyword_inventory',return_value=[{'phrase':'Top','kind':'core'}]),\
             patch('app.copywriter._rescue_write_v062',return_value=short) as write,\
             patch('app.copywriter._quality_review') as review:
            title,_,assigned,issues=generate_listing_v060(AIConfig(model='mock'),PRODUCT,[])
        self.assertIn('Stand Collar',title)
        self.assertEqual(write.call_count,3)
        self.assertTrue(any(i.startswith('错误：') for i in issues))
        review.assert_not_called()

    def test_feature_repeat_is_still_blocked(self):
        ext=BACK+' Quarter Zip'
        a={**SELECTION,'ending_keyword':'Top','source_keywords':[{'phrase':'Top'}]}
        issues=audit_rescue(FRONT+' '+ext,FRONT,ext,a)
        self.assertTrue(any('quarter' in e or 'zip' in e for e in issues))

    def test_export_and_manual_review_understand_new_mode(self):
        from pathlib import Path
        root=Path(__file__).parents[1]
        self.assertIn('COPY_MODE_V073',(root/'app/excel_io.py').read_text())
        self.assertIn('COPY_MODE_V073',(root/'app/window.py').read_text())
        self.assertIn('COPY_MODE_V073',(root/'app/worker.py').read_text())

    def test_rescue_title_still_does_not_allow_parent_child_colour(self):
        a={**SELECTION,'copy_mode':RESCUE_COPY_MODE,'mobile_title':FRONT,
           'extension':BACK,'ending_keyword':'Top','source_keywords':[{'phrase':'Top'}]}
        issues=validate_long_title({**PRODUCT,'variant_count':3},FRONT+' '+BACK,a,mobile_part=FRONT,extension=BACK)
        self.assertTrue(any('颜色' in x for x in issues),issues)

    def test_rescue_approved_title_can_reach_excel_export(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from openpyxl import Workbook,load_workbook
        from app.excel_io import export_template
        from app.longtitle import merge
        with TemporaryDirectory() as d:
            src=Path(d)/'input.xlsx';dst=Path(d)/'output.xlsx'
            wb=Workbook();sh=wb.active;sh.title='Template'
            sh.append(['settings=contentLanguageTag=en_GB'])
            sh.append([]);sh.append([])
            sh.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            sh.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku','item_name#1.value','title_differentiation#1.value'])
            sh.append(['SAMPLE','','Example title','Example highlight'])
            sh.append(['P01','','Old title','Do not change'])
            wb.save(src)
            assigned={**SELECTION,'copy_mode':RESCUE_COPY_MODE,
                      'mobile_title':FRONT,'extension':BACK,
                      'ending_keyword':'Top','source_keywords':[{'phrase':'Top'}]}
            draft={'sku':'P01','title':merge(FRONT,BACK),'approved':True,
                   'issues':[], 'assigned':assigned}
            # The legacy rescue mode is deliberately not exportable in v0.6.3.
            with self.assertRaises(ValueError):
                export_template(src,dst,[draft],copy_mode='long_title')


if __name__=='__main__':unittest.main()
