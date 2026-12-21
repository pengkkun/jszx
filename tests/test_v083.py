"""v0.8.3: no numeric middle-core limit, with traceable source/quality gates.

The five-core fixture uses clearly synthetic nouns. It verifies the *structural*
upper-bound removal and is NOT a claim those nouns are valid SEO for a photo.
"""
import unittest
from unittest.mock import patch

from app.compose_v076 import plan_single_pair
from app.title_v073 import (COPY_MODE_V073, VERSION_V083,
                            _render_parts, validate_v073_title)
from app.title_v070 import title_case_en
from app.ai_title_v073 import generate_listing_v073
from app.llm import AIConfig
from tests.test_v081 import (P, E, MATCH, BANK_ATTRIBUTES, BANK_CORE, TAILS)


PRIMARY = [
    {'phrase':'Womens Winter Wear For Workouts', 'source':'synthetic:longtail-1'},
    {'phrase':'Modern Casual Style', 'source':'synthetic:longtail-2'},
]
ATTR_NAMES = [
    'Elastic','Compact','Raglan','Relaxed','Plainly','Collar',
    'Banded','Draping','Detailed','Minimal','Balanced','Rounded',
]
CORE_NAMES = ['Alpha','Bravo','Charlie','Delta','Echo','Omega']
ATTRS = [{'phrase':x,'priority':1,'source':'synthetic:attribute-'+str(i)}
         for i,x in enumerate(ATTR_NAMES)]
CORES = [{'phrase':x,'priority':1,'source':'synthetic:core-'+str(i)}
         for i,x in enumerate(CORE_NAMES)]


class UnlimitedVerifiedCoreTests(unittest.TestCase):
    def plan(self, dynamic=True):
        return plan_single_pair(PRIMARY,ATTRS,CORES,[],ending_only='Omega',
                                max_mid_cores=None if dynamic else 4,
                                dynamic_core_count=dynamic)

    def test_5_distinct_middle_cores_reach_183_chars_with_no_hard_ceiling(self):
        title,front,chosen,parts,hero,stats=self.plan()
        self.assertTrue(180 <= len(title) <= 195,(len(title),title,stats))
        self.assertGreater(sum(p['type']=='core' for p in parts),4)
        self.assertIsNone(stats['core_count_limit'])
        self.assertEqual(stats['mid_core_terms_used'],5)
        self.assertEqual(parts[-1]['type'],'ending_core')
        self.assertEqual(parts[-1]['phrase'],'Omega')
        self.assertEqual(title,_render_parts(parts))
        self.assertLessEqual(len(' '.join(p['phrase'] for p in PRIMARY)),75)
        self.assertEqual(front,title_case_en(' '.join(p['phrase'] for p in PRIMARY)))
        self.assertFalse(stats['search_budget_exhausted'])

    def test_six_core_terms_if_actual_character_space_allows(self):
        # Another purely structural fixture: no hidden "max 5" replacement.
        attrs=ATTRS+[{'phrase':'Padding','priority':1,'source':'synthetic:attr-extra-1'},
                     {'phrase':'Summery','priority':1,'source':'synthetic:attr-extra-2'}]
        cores=CORES[:-1]+[{'phrase':'Foxtrot','priority':1,
                           'source':'synthetic:core-extra'}]+CORES[-1:]
        primary=[{'phrase':'Womens Winter Wear','source':'synthetic:tail-1'},PRIMARY[1]]
        result=plan_single_pair(primary,attrs,cores,[],ending_only='Omega',
                                dynamic_core_count=True,max_mid_cores=None)
        self.assertTrue(180<=len(result[0])<=195,(result[0],result[5]))
        self.assertGreaterEqual(result[5]['mid_core_terms_used'],6)
        self.assertIsNone(result[5]['core_count_limit'])
        self.assertEqual(result[5]['verified_core_candidates'],len(cores))

    def test_prior_four_core_mode_cannot_produce_five(self):
        old=self.plan(dynamic=False)
        self.assertLessEqual(sum(p['type']=='core' for p in old[3]),4)

    def test_version_083_accepts_provenanced_five_core_sequence(self):
        title,front,chosen,parts,hero,stats=self.plan()
        used_attr=[p['phrase'] for p in parts if p['type']=='attribute']
        used_cores=[p['phrase'] for p in parts if p['type']=='core']
        data={'copy_mode':COPY_MODE_V073,'writer_rule_version':VERSION_V083,
              'title_longtails':PRIMARY,'mobile_title':front,
              'extension':title[len(front):].strip(),'hero_feature':'',
              'used_bank_attributes':used_attr,'used_supporting_longtails':[],
              'used_core_terms':used_cores,'ending_core':'Omega',
              'composition_parts':parts,'bank_attribute_terms':ATTRS,
              'bank_longtail_terms':PRIMARY,'original_longtail_terms':PRIMARY,
              'bank_core_terms':CORES,'custom_attributes':[],
              'custom_keywords':[],'no_custom_attributes_or_keywords':True,
              'core_reuse_exception':False,'core_reuse_kind':'',
              'evidence':{'product_type':'synthetic fixture','verified_visual_observations':{}},
              'variant_count':1,'attribute_refill':None,
              'semantic_review':{'pass':True,'problems':[],'unsupported_claims':[]}}
        errors,warnings=validate_v073_title(title,data)
        self.assertFalse(errors,(errors,title))
        missing=dict(data,bank_core_terms=[r for r in CORES if r['phrase']!='Delta'])
        errors,_=validate_v073_title(title,missing)
        self.assertTrue(any('来源' in error or '核心商品词' in error for error in errors),errors)

    def test_version_083_excel_parent_child_export_and_other_cells_preserved(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from openpyxl import Workbook, load_workbook
        from app.excel_io import export_template
        with patch('app.ai_title_v073._catalog_match',return_value=(
             MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)),\
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(
                AIConfig(model='mock'),P,BANK_ATTRIBUTES+BANK_CORE+TAILS,v083=True)
        self.assertEqual(assigned['writer_rule_version'],VERSION_V083)
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'src.xlsx';dest=Path(tmp)/'out.xlsx'
            wb=Workbook();sh=wb.active
            sh.append(['settings=contentLanguageTag=en_GB']);sh.append([]);sh.append([])
            sh.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            sh.append(['contribution_sku#1.value',
                       'child_parent_sku_relationship#1.parent_sku',
                       'item_name#1.value','item_highlight#1.value'])
            sh.append(['EXAMPLE','','Example','Example H'])
            sh.append(['SKU','','Old Parent','Retain Parent Highlight'])
            sh.append(['CHILD','SKU','Old Child','Retain Child Highlight'])
            wb.save(src);wb.close()
            report=export_template(src,dest,[{'sku':'SKU','title':title,
                   'assigned':assigned,'issues':issues,'approved':True}],
                   copy_mode='long_title',sync_variations=True)
            self.assertEqual(report['rows'],2,report)
            out=load_workbook(dest)
            self.assertEqual(out.active['C7'].value,title)
            self.assertEqual(out.active['C8'].value,title)
            self.assertEqual(out.active['D7'].value,'Retain Parent Highlight')
            self.assertEqual(out.active['D8'].value,'Retain Child Highlight')
            out.close()

    def test_main_generation_uses_v083_rule_and_preserves_review(self):
        with patch('app.ai_title_v073._catalog_match',return_value=(MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)),\
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(
                AIConfig(model='mock'),P,BANK_ATTRIBUTES+BANK_CORE+TAILS,v083=True)
        self.assertEqual(assigned['writer_rule_version'],VERSION_V083)
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertIsNone(assigned['planner_diagnostics'].get('core_count_limit') if 'planner_diagnostics' in assigned else None)
        self.assertFalse(validate_v073_title(title,assigned)[0])
        self.assertFalse([i for i in issues if i.startswith('错误：')],issues)

if __name__=='__main__':unittest.main()
