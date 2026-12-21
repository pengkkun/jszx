"""Incident-focused source whitelist and AI-direct-title tests (offline)."""
import unittest
from unittest.mock import patch
from app.title_v071 import (COPY_MODE_V071, validate_written_title, same_title)
from app.title_v070 import title_case_en
from app.ai_title_v071 import (_make_draft, generate_listing_v071,
    _approve_bank_attributes, _writer)
from app.ai_title_v065 import TitleDraftError
from app.llm import AIConfig
from app.keywords import make_keyword

TAILS={'title_longtails':[{'phrase':'womens zip sweatshirt','sources':['bank!A63']},
                           {'phrase':'long sleeve pullover','sources':['bank!E145']}],
       'uncertainties':[]}
ATTRS=['Stand Collar','Contrast Piping','Ribbed Cuffs','Curved Hem','Front Pockets',
       'Relaxed Fit','Dropped Shoulders','Decorative Stitching']
FULL=title_case_en('womens zip sweatshirt long sleeve pullover Featuring Stand Collar '
    'And Contrast Piping Ribbed Cuffs Curved Hem With Front Pockets Relaxed Fit '
    'Dropped Shoulders Decorative Stitching Top')
SHORT='Womens Zip Sweatshirt Long Sleeve Sweatshirt Solid Collar Ribbed Top'
FACTS={'sku':'P1','locale':'en_GB','verified_visual_observations':{
        'neckline':'Stand Collar','piping':'Contrast Piping','cuffs':'Ribbed Cuffs',
        'hem':'Curved Hem','pockets':'Front Pockets','fit':'Relaxed Fit',
        'shoulders':'Dropped Shoulders','seams':'Decorative Stitching'},
       'documented_attributes':{}}
PRODUCT={'sku':'P1','member_skus':['P1'],'variant_count':2,
         'category':'UK女卫衣','images':['main.jpg'], 'attributes':{'site_locale':'en_GB'}}


def item(value,kind='attribute'):
    record=make_keyword(value,'UK女卫衣词表.xlsx / 词根属性');record['kind']=kind
    return record


class NaturalDirectTitle(unittest.TestCase):
    def test_synthetic_complete_183_char_title_is_source_grounded(self):
        self.assertEqual(len(FULL),183)
        errors,_=validate_written_title(FULL,TAILS['title_longtails'],ATTRS,'Top',ATTRS,['Top'])
        self.assertEqual(errors,[])

    def test_failed_actual_68_char_example_is_never_accepted(self):
        errors,_=validate_written_title(SHORT,TAILS['title_longtails'],
                            ['Solid','Collar','Ribbed'],'Top',
                            ['Solid','Collar','Ribbed'],['Top'])
        self.assertTrue(any('68' in e for e in errors),errors)

    def test_unknown_observation_text_rejected(self):
        t=FULL.replace('Decorative Stitching','Short Visible Extent')
        errors,_=validate_written_title(t,TAILS['title_longtails'],ATTRS[:-1],'Top',ATTRS,['Top'])
        self.assertTrue(any('观察' in x or '未由词库' in x for x in errors),errors)

    def test_unlisted_attribute_not_accepted_even_if_model_claims_it(self):
        bad=list(ATTRS);bad[-1]='Fabric Feel'
        t=FULL.replace('Decorative Stitching','Fabric Feel')
        e,_=validate_written_title(t,TAILS['title_longtails'],bad,'Top',ATTRS,['Top'])
        self.assertTrue(any('原词' in x for x in e),e)

    def test_exact_duplicates_and_near_duplicates_are_rejected(self):
        self.assertTrue(same_title(FULL,FULL.lower()))
        e,_=validate_written_title(FULL,TAILS['title_longtails'],ATTRS,'Top',ATTRS,['Top'],
                other_titles=[FULL.lower()])
        self.assertTrue(any('相同' in x for x in e),e)

    def test_title_must_end_in_actual_bank_core(self):
        t=FULL[:-3]+'Sweatshirt'
        e,_=validate_written_title(t,TAILS['title_longtails'],ATTRS,'Sweatshirt',ATTRS,['Top'])
        self.assertTrue(any('核心' in x for x in e),e)

    def test_large_title_not_reduced_to_short_68_char_slot_fallback(self):
        d=_make_draft(FULL,ATTRS,'Top',TAILS,FACTS,[item(x) for x in ATTRS],[item('Top','core')],PRODUCT)
        self.assertEqual(d['title'],FULL)
        self.assertEqual(d['assigned']['copy_mode'],COPY_MODE_V071)
        self.assertFalse(any(x.startswith('错误：') for x in d['issues']),d['issues'])

    def test_unsupported_facts_cannot_authorize_new_bank_words(self):
        response={'supported':[{'phrase':'Cotton','evidence_quote':'Ribbed Cuffs'},
                               {'phrase':'Relaxed Fit','evidence_quote':'Relaxed Fit'},
                               {'phrase':'Completely Invented','evidence_quote':'Relaxed Fit'}]}
        with patch('app.ai_title_v071._json_call',return_value=response):
            results=_approve_bank_attributes(AIConfig(model='unused'),FACTS,
                        [item('Cotton'),item('Relaxed Fit')],'en_GB')
        self.assertEqual([x['phrase'] for x in results],['Relaxed Fit'])

    def test_writer_prompt_returns_full_title_not_mechanical_group_slots(self):
        with patch('app.ai_title_v071._json_call',return_value={'title':FULL}) as call:
            res=_writer(AIConfig(model='fake'),TAILS,FACTS,[item(x) for x in ATTRS],
                        [item('Top','core')],[], '',None)
        self.assertEqual(res['title'],FULL)
        self.assertIn('WRITE THE COMPLETE TITLE YOURSELF',call.call_args.args[1])
        self.assertIn('180–195',call.call_args.args[1])

    def test_real_generation_retries_68_char_then_successful_183(self):
        rows=[item(x) for x in ATTRS]+[item('Top','core'),
             item('womens zip sweatshirt','traffic'),item('long sleeve pullover','traffic')]
        with patch('app.ai_title_v071.collect_evidence',return_value=FACTS),\
             patch('app.ai_title_v071._relevant_cores',return_value=[item('Top','core')]),\
             patch('app.ai_title_v071._approve_bank_attributes',return_value=[item(x) for x in ATTRS]),\
             patch('app.ai_title_v071.select_terms',return_value=TAILS),\
             patch('app.ai_title_v071._writer',side_effect=[
                 {'title':SHORT,'used_attributes':['Solid','Collar','Ribbed'],'ending_core':'Top'},
                 {'title':FULL,'used_attributes':ATTRS,'ending_core':'Top'}]) as writer,\
             patch('app.ai_title_v071._quality_review_v070',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}) as reviewer:
            title,_,assigned,issues=generate_listing_v071(AIConfig(model='fake'),PRODUCT,rows)
        self.assertEqual(title,FULL)
        self.assertEqual(writer.call_count,2)
        self.assertEqual(reviewer.call_count,1)
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertEqual(assigned['used_bank_attributes'],ATTRS)

    def test_ai_cannot_save_same_title_as_another_parent(self):
        rows=[item(x) for x in ATTRS]+[item('Top','core')]
        with patch('app.ai_title_v071.collect_evidence',return_value=FACTS),\
             patch('app.ai_title_v071._relevant_cores',return_value=[item('Top','core')]),\
             patch('app.ai_title_v071._approve_bank_attributes',return_value=[item(x) for x in ATTRS]),\
             patch('app.ai_title_v071.select_terms',return_value=TAILS),\
             patch('app.ai_title_v071._writer',return_value={
                 'title':FULL,'used_attributes':ATTRS,'ending_core':'Top'}):
            with self.assertRaises(TitleDraftError) as context:
                generate_listing_v071(AIConfig(model='fake'),PRODUCT,rows,
                    existing=[{'sku':'other','title':FULL,'assigned':{}}])
        self.assertTrue(any('相同' in x for x in context.exception.candidate['issues']))

    def test_legacy_v071_draft_is_rejected_by_current_export_gate(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from openpyxl import Workbook
        from app.excel_io import export_template
        draft=_make_draft(FULL,ATTRS,'Top',TAILS,FACTS,
            [item(x) for x in ATTRS],[item('Top','core')],PRODUCT)
        draft['assigned']['semantic_review']={'pass':True,'problems':[],'unsupported_claims':[]}
        with TemporaryDirectory() as td:
            src=Path(td)/'in.xlsx';dst=Path(td)/'out.xlsx'
            book=Workbook();sheet=book.active
            sheet.append(['settings=contentLanguageTag=en_GB'])
            sheet.append([]);sheet.append([])
            sheet.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            sheet.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                         'item_name#1.value','item_highlight#1.value'])
            sheet.append(['SAMPLE','','Example','Example H'])
            sheet.append(['P1','','Old','KEEP P1'])
            book.save(src);book.close()
            with self.assertRaisesRegex(ValueError,'未匹配到任何可回填 SKU'):
                export_template(src,dst,[{'sku':'P1','title':FULL,'assigned':draft['assigned'],
                    'issues':[],'approved':True}],copy_mode='long_title',sync_variations=True)

    def test_tampered_title_and_source_metadata_cannot_bypass_revalidation(self):
        from app.longtitle import validate_long_title
        draft=_make_draft(FULL,ATTRS,'Top',TAILS,FACTS,
            [item(x) for x in ATTRS],[item('Top','core')],PRODUCT)
        assigned=draft['assigned']
        altered=FULL.replace('Decorative Stitching','No Visible Pockets')
        errs=validate_long_title(PRODUCT,altered,assigned,
                 mobile_part=assigned['mobile_title'],extension=assigned['extension'])
        self.assertTrue(any(e.startswith('错误：') for e in errs),errs)
        assigned=dict(assigned,bank_attribute_terms=[item('Ribbed Cuffs')])
        errs2=validate_long_title(PRODUCT,FULL,assigned,
                 mobile_part=assigned['mobile_title'],extension=assigned['extension'])
        self.assertTrue(any('词库原词' in e for e in errs2),errs2)


if __name__=='__main__':unittest.main()
