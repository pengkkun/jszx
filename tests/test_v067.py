"""Regression: scarce real CORE vocabulary, evidenced custom ATTRs, true length."""
import unittest
from unittest.mock import patch
from app.title_v067 import (COPY_MODE_V067, plan_title, validate_structure,
                             support_bank_attributes, canonical)
from app.ai_title_v067 import (_make_evidence_attributes, generate_listing_v067,
                                _front, _relevant_cores)
from app.ai_title_v065 import TitleDraftError
from app.keywords import make_keyword
from app.longtitle import validate_long_title
from app.llm import AIConfig

ATTRS = ['Ribbed cuffs','Curved hem','Side pockets','Textured front panel',
         'Contrast decorative stitching','Smooth back finish','Raised fabric pattern',
         'Relaxed silhouette','Wide waistband','Dropped shoulders',
         'Decorative side seams','Short front closure','High stand collar',
         'Double stitched edging']
FRONT='womens zip sweatshirt long sleeve pullover'


def kw(p,k):
    row=make_keyword(p,'UK女卫衣词表/词根属性!A');row['kind']=k
    return row


def evidence():
    return {'sku':'PARENT','locale':'en_GB',
            'verified_visual_observations':{'details':', '.join(ATTRS)},
            'documented_attributes':{}, 'visual_uncertainties':[]}


def product():
    return {'sku':'PARENT','images':['local-image.jpg'],'category':'UK女卫衣',
            'member_skus':['PARENT','CHILD'],'variant_count':2,
            'attributes':{'site_locale':'en_GB'}}


def selection():
    return {'title_longtails':[{'phrase':'womens zip sweatshirt','sources':['real!A63']},
                               {'phrase':'long sleeve pullover','sources':['custom']}],
            'hero_feature':'Ribbed cuffs and side pockets','uncertainties':[]}


class FlexibleBankOnlyTests(unittest.TestCase):
    def test_sole_core_can_end_valid_187_character_title(self):
        chosen=plan_title(FRONT,[kw(x,'attribute') for x in ATTRS],[kw('Top','core')])
        self.assertIsNotNone(chosen)
        self.assertEqual(len(chosen['title']),187)
        self.assertEqual(chosen['extension_groups'][-1]['keyword'],'Top')
        self.assertEqual(chosen['title'].count(' Top'),1)
        errors,warns=validate_structure(chosen['mobile_title'],chosen['extension'],
                              chosen['extension_groups'],[kw(x,'attribute') for x in ATTRS],
                              [kw('Top','core')])
        self.assertFalse(errors,errors)

    def test_only_bank_core_can_finish_and_no_core_reuse(self):
        attrs=[kw(x,'attribute') for x in ATTRS]
        bad=[{'attributes':['Ribbed cuffs','Curved hem'],'keyword':'Raincoat'}]
        problems,_=validate_structure(FRONT,canonical(bad),bad,attrs,[kw('Top','core')])
        self.assertTrue(any('不是当前品类词库' in x for x in problems),problems)
        bad=[{'attributes':['Ribbed cuffs','Curved hem'],'keyword':'Top'},
             {'attributes':['Side pockets','Relaxed silhouette'],'keyword':'Top'}]
        problems,_=validate_structure(FRONT,canonical(bad),bad,attrs,[kw('Top','core')])
        self.assertTrue(any('重复核心' in x for x in problems),problems)

    def test_repeated_attribute_feature_still_rejected(self):
        bank=[kw('Ribbed cuffs','attribute'),kw('Ribbed hem','attribute')]
        g=[{'attributes':['Ribbed cuffs','Ribbed hem'],'keyword':'Top'}]
        problems,_=validate_structure(FRONT,canonical(g),g,bank,[kw('Top','core')])
        self.assertTrue(any('重复' in x for x in problems),problems)

    def test_avoidable_generic_noun_overlap_is_one_review_exception(self):
        title_front='womens zip sweatshirt long sleeve pullover top'
        selected=plan_title(title_front,[kw(x,'attribute') for x in ATTRS],[kw('Top','core')])
        self.assertIsNotNone(selected)
        problems,warnings=validate_structure(title_front,selected['extension'],
            selected['extension_groups'],[kw(x,'attribute') for x in ATTRS],[kw('Top','core')])
        self.assertFalse(problems,problems)
        self.assertEqual(len(warnings),1)

    def test_bank_attributes_need_real_entire_observation(self):
        bank=[kw('V Neck','attribute'),kw('Ribbed cuffs','attribute'),kw('Cotton','attribute')]
        e={'verified_visual_observations':{'neck':'Crew Neck','decor':'V shaped stitching',
                                           'cuffs':'Ribbed cuffs and hem'},
           'documented_attributes':{}}
        approved=support_bank_attributes(bank,e)
        self.assertEqual([x['phrase'] for x in approved],['Ribbed cuffs'])

    def test_only_verified_evidence_can_create_custom_attribute(self):
        e={'sku':'PARENT','locale':'en_GB',
           'verified_visual_observations':{'cuffs':'Ribbed cuffs and hem'},
           'documented_attributes':{}}
        proposals=[{'phrase':'Ribbed hem','evidence_quote':'Ribbed cuffs and hem',
                    'evidence_field':'cuffs','evidence_source':'图片可见特征'},
                   {'phrase':'Cotton fabric','evidence_quote':'Ribbed cuffs and hem',
                    'evidence_field':'cuffs','evidence_source':'图片可见特征'},
                   {'phrase':'V Neck','evidence_quote':'Ribbed cuffs and hem',
                    'evidence_field':'cuffs','evidence_source':'图片可见特征'}]
        with patch('app.ai_title_v067._prompt_custom_attributes_v064',return_value=proposals):
            pool,custom=_make_evidence_attributes(AIConfig(model='mock'),e,[],
                                [kw('Top','core')],selection(),None)
        self.assertEqual([x['phrase'] for x in custom],['Ribbed hem'])
        self.assertTrue(custom[0]['custom'])
        self.assertEqual(custom[0]['evidence_quote'],'Ribbed cuffs and hem')

    def test_uk_sweatshirt_does_not_use_coat_core(self):
        items=[kw('Raincoat','core'),kw('Vest','core'),kw('Top','core')]
        with patch('app.ai_title_v067.get_core_pool',return_value=items):
            result=_relevant_cores(items,product(),evidence())
        self.assertEqual([x['phrase'] for x in result],['Top'])

    def test_end_to_end_model_short_draft_local_repair_and_review(self):
        bank=[kw(x,'attribute') for x in ATTRS]+[kw('Top','core'),
             kw('womens zip sweatshirt','longtail'),kw('long sleeve pullover','longtail')]
        short={'mobile_title':FRONT,'extension_groups':[
            {'attributes':['Ribbed cuffs','Curved hem'],'keyword':'Top'}]}
        with patch('app.ai_title_v067.collect_evidence',return_value=evidence()), \
             patch('app.ai_title_v067.select_terms',return_value=selection()) as select, \
             patch('app.ai_title_v067._writer_prompt',return_value=short), \
             patch('app.ai_title_v067._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v067(AIConfig(model='mock'),
                                                            product(),bank)
        self.assertEqual(len(title),187)
        self.assertEqual(assigned['copy_mode'],COPY_MODE_V067)
        self.assertEqual(assigned['extension_groups'][-1]['keyword'],'Top')
        self.assertEqual(len(assigned['custom_attributes']),0)
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertTrue(select.call_args.kwargs['relaxed_core_planning'])
        issues_recheck=validate_long_title(product(),title,assigned,
                                    mobile_part=assigned['mobile_title'],extension=assigned['extension'])
        self.assertFalse([x for x in issues_recheck if x.startswith('错误：')],issues_recheck)

    def test_short_unfixable_draft_is_preserved_but_never_exportable(self):
        e={'sku':'PARENT','locale':'en_GB',
           'verified_visual_observations':{'cuffs':'Ribbed cuffs and hem'},
           'documented_attributes':{}}
        bank=[kw('Ribbed cuffs','attribute'),kw('Top','core'),
             kw('womens zip sweatshirt','longtail'),kw('long sleeve pullover','longtail')]
        short={'mobile_title':FRONT,'extension_groups':[
            {'attributes':['Ribbed cuffs','Unknown cotton'],'keyword':'Top'}]}
        with patch('app.ai_title_v067.collect_evidence',return_value=e), \
             patch('app.ai_title_v067.select_terms',return_value=selection()), \
             patch('app.ai_title_v067._prompt_custom_attributes_v064',return_value=[]), \
             patch('app.ai_title_v067._writer_prompt',return_value=short):
            with self.assertRaises(TitleDraftError) as err:
                generate_listing_v067(AIConfig(model='mock'),product(),bank)
        self.assertTrue(any(x.startswith('错误：') for x in err.exception.candidate['issues']))


if __name__=='__main__':unittest.main()

class V067ExportAndHeroTests(unittest.TestCase):
    def test_visible_nonrepeating_hero_can_fit_in_75(self):
        s=selection(); s['hero_feature']='Half-zip stand collar with metal pull'
        e={'verified_visual_observations':{'collar':'Half-zip stand collar with metal pull'},
           'documented_attributes':{}}
        first=_front(s,'en_GB',e)
        self.assertEqual(len(first),71)
        self.assertTrue(first.endswith('stand collar with metal pull'))
        self.assertEqual(first.count('zip'),1)

    def test_export_parent_to_child_retains_other_cells(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from openpyxl import Workbook, load_workbook
        from app.excel_io import export_template
        from app.ai_title_v067 import _from_groups
        attrs=[kw(x,'attribute') for x in ATTRS]
        cores=[kw('Top','core')]
        expected=plan_title(_front(selection(),'en_GB',evidence()),attrs,cores)
        self.assertIsNotNone(expected)
        proof=_from_groups(expected['extension_groups'],selection(),product(),evidence(),attrs,cores)
        self.assertFalse([x for x in proof['issues'] if x.startswith('错误：')],proof['issues'])
        proof['assigned']['semantic_review']={'pass':True,'unsupported_claims':[]}
        with TemporaryDirectory() as dirname:
            path=Path(dirname)/'source.xlsx';dest=Path(dirname)/'export.xlsx'
            w=Workbook();ws=w.active;ws.title='Template'
            ws.append(['settings=contentLanguageTag=en_GB'])
            ws.append([]);ws.append([])
            ws.append(['SKU','Parent SKU','Item Name','Item Highlight','Bullet Point 1'])
            ws.append(['contribution_sku#1.value',
                       'child_parent_sku_relationship#1.parent_sku',
                       'item_name#1.value','item_highlight#1.value',
                       'bullet_point#1.value'])
            ws.append(['EXAMPLE','','Example','Example H','Example bullet'])
            ws.append(['PARENT','','Old','Old H','Keep this bullet'])
            ws.append(['CHILD','PARENT','Old child','Old child H','=1+1'])
            w.save(path);w.close()
            d={'sku':'PARENT','title':proof['title'],'approved':True,
               'assigned':proof['assigned'],'issues':proof['issues']}
            with self.assertRaises(ValueError):
                export_template(path,dest,[d],copy_mode='long_title',sync_variations=True)
            out=load_workbook(path)
            self.assertEqual(out.active['C7'].value,'Old')
            self.assertEqual(out.active['D7'].value,'Old H')
            self.assertEqual(out.active['D8'].value,'Old child H')
            self.assertEqual(out.active['E8'].value,'=1+1')
            out.close()

class V067KeywordSourceTests(unittest.TestCase):
    def test_model_invented_longtail_replaced_by_real_bank_pair(self):
        from app.copywriter import select_terms
        candidates=[kw('womens zip sweatshirt','longtail'),
                    kw('long sleeve pullover','traffic'),
                    kw('ribbed cuff jumper style','hot')]
        response={'title_longtails':[{'phrase':'invented made up keywords'},
                                      {'phrase':'long sleeve pullover'}],
                  'hero_feature':'','extension_keywords':[],'extension_attributes':[]}
        with patch('app.copywriter._rank_all',return_value=(candidates,candidates,[])), \
             patch('app.copywriter._json_call',return_value=response):
            result=select_terms(AIConfig(model='mock'),product(),candidates,evidence(),
                                relaxed_core_planning=True)
        self.assertEqual(len(result['title_longtails']),2)
        self.assertTrue(all(not t['custom'] for t in result['title_longtails']))
        self.assertTrue(all(t['phrase'] in [x['phrase'] for x in candidates]
                            for t in result['title_longtails']))

    def test_not_enough_real_longtails_refuses_invention(self):
        from app.copywriter import select_terms
        from app.llm import AIError
        candidates=[kw('womens zip sweatshirt','longtail')]
        response={'title_longtails':[{'phrase':'invented different tail'},
                                      {'phrase':'womens zip sweatshirt'}]}
        with patch('app.copywriter._rank_all',return_value=(candidates,candidates,[])), \
             patch('app.copywriter._json_call',return_value=response):
            with self.assertRaises(AIError) as error:
                select_terms(AIConfig(model='mock'),product(),candidates,evidence(),
                             relaxed_core_planning=True)
        self.assertIn('禁止自拟关键词',str(error.exception))
