"""v0.8.1 priority regressions: task 35 misclassification, visual bypass, export."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from app.policy_v081 import (approve_visual_terms, sweatshirt_core_ok,
                              evidence_conflict, semantic_group, combination_conflict)
from app.policy_v080 import compatible_core_bank, violating_brands
from app.ai_title_v073 import (generate_listing_v073,_validate_match,
                                _effective_banks_v081,_review_rejected_words)
from app.title_v073 import validate_v073_title,validate_source_provenance,VERSION_V081
from app.keywords import make_keyword
from app.llm import AIConfig


def kw(p,k='longtail'):
    r=make_keyword(p,'UK女卫衣词表.xlsx/词根属性!A2');r['kind']=k
    return r


ATTRS=['Ribbed Cuffs','Curved Hem','Side Pockets','Contrast Piping','Metal Pull Tab',
       'Drop Shoulders','Raised Seams','Drawstring Hem','Slouchy Silhouette',
       'Decorative Panels','Stitched Yoke','High Collar','Front Placket']
P={'sku':'SKU','category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
   'variant_count':2,'member_skus':['SKU','CHILD'],'attributes':{'site_locale':'en_GB'},
   'images':['photo.png']}
E={'sku':'SKU','product_type':'UK女卫衣','locale':'en_GB',
   'verified_visual_observations':{str(i):x for i,x in enumerate(ATTRS)},
   'documented_attributes':{},'visual_uncertainties':[]}
TAILS=[kw('oversized sweatshirt for women'),kw('long sleeve casual pullover')]
BANK_ATTRIBUTES=[kw('Soft','attribute')]
BANK_CORE=[kw('Top','core')]
MATCH={'primary_longtails':[t['phrase'] for t in TAILS],
       'matched_attributes':[],'matched_core_terms':['Top'],
       'supporting_longtails':[], 'alternate_primary_pairs':[],
       'visual_attribute_suggestions':[{'phrase':x,'evidence_quote':x,'priority':2}
                                       for x in ATTRS],
       'visual_core_suggestions':[]}


class VisualEvidencePolicyTests(unittest.TestCase):
    def test_wrong_apparel_core_excluded_even_when_in_bank(self):
        bank=[kw(x,'core') for x in ['Top','Sweatshirt','Jumper','Fashionwear','Clothing',
                                    'Bolero','Robe','Shrugs','Cover ups','Outwear','Poncho']]
        ok={x['phrase'] for x in compatible_core_bank(bank,P,E)}
        self.assertIn('Top',ok)
        self.assertTrue({'Bolero','Robe','Shrugs','Cover ups','Outwear','Poncho'}.isdisjoint(ok),ok)

    def test_model_attribute_outside_bank_is_evidence_approved(self):
        result=approve_visual_terms([{'phrase':'Contrast Piping',
            'evidence_quote':'Contrast Piping'}],E,P,'attribute')
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]['custom'])
        self.assertEqual(result[0]['evidence_source'],'主图识别')

    def test_visual_core_not_in_bank_can_be_approved(self):
        e={**E,'verified_visual_observations':dict(E['verified_visual_observations'],
             specialty='Half Zip Sweatshirt')}
        good=approve_visual_terms([{'phrase':'Half Zip Sweatshirt',
                  'evidence_quote':'Half Zip Sweatshirt'}],e,P,'core')
        self.assertEqual([x['phrase'] for x in good],['Half Zip Sweatshirt'])
        self.assertFalse(approve_visual_terms([{'phrase':'Bolero',
                  'evidence_quote':'Half Zip Sweatshirt'}],e,P,'core'))

    def test_negative_photo_does_not_approve_fleece_lining(self):
        e={**E,'verified_visual_observations':{'lining':'No fleece lining visible',
                                         'fabric':'Smooth sweatshirt face'}}
        terms=[{'phrase':'Fleece Lined','evidence_quote':'No fleece lining visible'},
               {'phrase':'Cotton Fabric','evidence_quote':'Smooth sweatshirt face'},
               {'phrase':'Nike Style','evidence_quote':'Smooth sweatshirt face'},
               {'phrase':'Sherpa','evidence_quote':'Smooth sweatshirt face'}]
        self.assertEqual(approve_visual_terms(terms,e,P,'attribute'),[])

    def test_crew_neck_vs_half_zip_stand_collar_rejected(self):
        e={**E,'verified_visual_observations':{'collar':'Half zip stand collar'}}
        self.assertTrue(evidence_conflict('Crew Neck',e))
        self.assertFalse(evidence_conflict('Stand Collar',e))

    def test_short_zip_not_short_garment(self):
        e={**E,'verified_visual_observations':{'closure':'Short front zip with metal pull'}}
        self.assertTrue(evidence_conflict('Short',e))
        self.assertFalse(evidence_conflict('Short Front Zip',e))

    def test_warmth_synonyms_not_stacked(self):
        errors=combination_conflict(['Warm','Winter','Thermal','Sherpa','Lined'],E)
        self.assertTrue(any('堆叠' in x for x in errors),errors)
        self.assertNotEqual(semantic_group('Thermal'),semantic_group('Winter'))

    def test_reviewer_returns_exact_phrase_blacklist_only(self):
        assigned={'composition_parts':[{'type':'core','phrase':'Top'},
                                        {'type':'core','phrase':'Bolero'}]}
        banned=_review_rejected_words({'rejected_phrases':['Bolero','Unknown']},assigned)
        self.assertEqual(banned,{'bolero'})

    def test_approved_visual_word_rechecks_source_independently(self):
        approved=approve_visual_terms(MATCH['visual_attribute_suggestions'],E,P,'attribute')
        effective=_effective_banks_v081({'attribute':BANK_ATTRIBUTES,'core':BANK_CORE,
           'longtails':TAILS},MATCH,E,P)
        self.assertEqual(len(effective['attribute']),1+len(approved))
        assigned={'writer_rule_version':VERSION_V081,'bank_attribute_terms':effective['attribute'],
                  'bank_core_terms':BANK_CORE,'bank_longtail_terms':TAILS,
                  'title_longtails':[],'used_bank_attributes':[],'used_core_terms':[],
                  'composition_parts':[],'evidence':E,'no_custom_attributes_or_keywords':False,
                  'variant_count':2}
        self.assertEqual(validate_source_provenance(assigned),[])
        assigned['bank_attribute_terms'][-1]=dict(assigned['bank_attribute_terms'][-1],
                                                 evidence_quote='Made up photo fact')
        self.assertTrue(any('证据' in x for x in validate_source_provenance(assigned)))


class VisualOffBankPipelineTests(unittest.TestCase):
    def _generate(self):
        with patch('app.ai_title_v073._catalog_match',return_value=(MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)),\
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}) as review:
            result=generate_listing_v073(AIConfig(model='mock'),P,
                                          BANK_ATTRIBUTES+BANK_CORE+TAILS,v081=True)
        return result, review

    def test_model_evidenced_terms_enable_187_character_title(self):
        (title,_,assigned,issues),review=self._generate()
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertEqual(assigned['writer_rule_version'],VERSION_V081)
        self.assertTrue(assigned['custom_attributes'])
        self.assertTrue(all(a['evidence_quote'] for a in assigned['custom_attributes']))
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertEqual(review.call_count,1)
        errors,_=validate_v073_title(title,assigned)
        self.assertEqual(errors,[])

    def test_model_visual_terms_can_end_title_outside_bank(self):
        e={**E,'verified_visual_observations':dict(E['verified_visual_observations'],
             specialty='Zip Neck Sweatshirt')}
        core=approve_visual_terms([{'phrase':'Zip Neck Sweatshirt',
             'evidence_quote':'Zip Neck Sweatshirt'}],e,P,'core')
        self.assertTrue(core)
        self.assertEqual(core[0]['phrase'],'Zip Neck Sweatshirt')
        self.assertNotIn(core[0]['phrase'],[x['phrase'] for x in BANK_CORE])

    def test_excel_variants_preserve_existing_fields(self):
        from openpyxl import Workbook,load_workbook
        from app.excel_io import export_template
        (title,_,assigned,issues),_=self._generate()
        with TemporaryDirectory() as d:
            src=Path(d)/'src.xlsx';out=Path(d)/'out.xlsx'
            w=Workbook();ws=w.active;ws.title='Template'
            ws.append(['settings=contentLanguageTag=en_GB']);ws.append([]);ws.append([])
            ws.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            ws.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                       'item_name#1.value','item_highlight#1.value'])
            ws.append(['EXAMPLE','','Example','EXAMPLE H'])
            ws.append(['SKU','','Old Parent','Existing H'])
            ws.append(['CHILD','SKU','Old Child','Child H'])
            w.save(src);w.close()
            report=export_template(src,out,[{'sku':'SKU','title':title,'assigned':assigned,
                              'issues':issues,'approved':True}],copy_mode='long_title',sync_variations=True)
            self.assertEqual(report['rows'],2)
            book=load_workbook(out)
            self.assertEqual(book.active['C7'].value,title)
            self.assertEqual(book.active['C8'].value,title)
            self.assertEqual(book.active['D7'].value,'Existing H')
            self.assertEqual(book.active['D8'].value,'Child H')
            book.close()

if __name__=='__main__':unittest.main()

class VisualReviewRepairTests(unittest.TestCase):
    def test_reviewer_invalidates_one_exact_phrase_and_local_repair_reuses_plan(self):
        from app.title_v073 import _render_parts
        from app.ai_title_v073 import _plan_all_pairs
        from app.title_v073 import validate_v073_title
        # Obtain one independently verified candidate, then supply the
        # previously computed alternate sequence without revisiting the photo.
        with patch('app.ai_title_v073._catalog_match',return_value=(MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)), \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,base,issues=generate_listing_v073(AIConfig(model='mock'),P,
                BANK_ATTRIBUTES+BANK_CORE+TAILS,v081=True)
        original=base['composition_parts']
        self.assertIn('Metal Pull Tab',title)
        self.assertNotIn('Drop Shoulders',title)
        new_parts=[dict(x,phrase=('Drop Shoulders' if x['phrase']=='Metal Pull Tab' else x['phrase']))
                   for x in original]
        title2=_render_parts(new_parts)
        self.assertEqual(len(title2),len(title))
        self.assertNotEqual(title,title2)
        matched=base['matched_attributes']
        cores=base['matched_cores'];supports=base['matched_supporting_longtails']
        primary=base['title_longtails']
        first=(title,base['mobile_title'],[x for x in original if x['type'] not in ('primary_longtail','ending_core')],
               original,base.get('hero_feature',''),{})
        second=(title2,base['mobile_title'],[x for x in new_parts if x['type'] not in ('primary_longtail','ending_core')],
                new_parts,base.get('hero_feature',''),{})
        def plan(*args,**kwargs):
            pool=kwargs.get('review_pool')
            if pool is not None:
                pool.extend([((1,),first,primary,matched,cores,supports,''),
                             ((1,),second,primary,matched,cores,supports,'')])
            return first,primary,matched,cores,supports,'',2
        semantic_bad={'pass':False,'problems':['Metal Pull Tab is inappropriate'],
                      'unsupported_claims':[],'rejected_phrases':['Metal Pull Tab']}
        semantic_good={'pass':True,'problems':[],'unsupported_claims':[],'rejected_phrases':[]}
        with patch('app.ai_title_v073._catalog_match',return_value=(MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)), \
             patch('app.ai_title_v073._plan_all_pairs',side_effect=plan) as planner, \
             patch('app.ai_title_v073._quality_review_v073',side_effect=[semantic_bad,semantic_good]) as reviewer:
            chosen,_,assigned,problems=generate_listing_v073(AIConfig(model='mock'),P,
                BANK_ATTRIBUTES+BANK_CORE+TAILS,v081=True)
        self.assertEqual(chosen,title2)
        self.assertTrue(assigned.get('review_fallback_used'))
        self.assertEqual(planner.call_count,1)
        self.assertEqual(reviewer.call_count,2)
        self.assertFalse(validate_v073_title(chosen,assigned)[0])

class EndToEndNewVisualCoreTest(unittest.TestCase):
    def test_nonbank_core_is_used_and_audited_as_ai_main_photo_term(self):
        ev=dict(E,verified_visual_observations=dict(E['verified_visual_observations'],
                 specialty='Zip Neck Sweatshirt'))
        match=dict(MATCH,visual_core_suggestions=[{
            'phrase':'Zip Neck Sweatshirt','evidence_quote':'Zip Neck Sweatshirt',
            'priority':1}])
        with patch('app.ai_title_v073._catalog_match',return_value=(
                match,ev,BANK_ATTRIBUTES,BANK_CORE,TAILS)), \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(AIConfig(model='mock'),P,
                              BANK_ATTRIBUTES+BANK_CORE+TAILS,v081=True)
        self.assertTrue(180<=len(title)<=195)
        self.assertTrue(title.endswith('Zip Neck Sweatshirt'),title)
        self.assertEqual([x['phrase'] for x in assigned['custom_keywords']],
                         ['Zip Neck Sweatshirt'])
        self.assertFalse(validate_source_provenance(assigned))
        self.assertFalse(validate_v073_title(title,assigned)[0])

class NoBankVisualTermRecoveryTests(unittest.TestCase):
    def test_missing_attribute_and_core_bank_can_use_audited_main_photo_terms(self):
        """Both role banks empty: image evidence can provide legitimate slots."""
        ev={**E, 'verified_visual_observations':dict(E['verified_visual_observations'],
                                                      specialty='Zip Neck Sweatshirt')}
        match=dict(MATCH, matched_core_terms=[],
                   visual_core_suggestions=[{'phrase':'Zip Neck Sweatshirt',
                                             'evidence_quote':'Zip Neck Sweatshirt',
                                             'priority':1}])
        with patch('app.ai_title_v073._catalog_match', return_value=(
                   match, ev, [], [], TAILS)), \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(AIConfig(model='mock'),P,
                                                           TAILS,v081=True)
        self.assertTrue(180 <= len(title) <= 195,(len(title),title))
        self.assertTrue(title.endswith('Zip Neck Sweatshirt'),title)
        self.assertTrue(assigned['custom_attributes'])
        self.assertEqual([x['phrase'] for x in assigned['custom_keywords']],
                         ['Zip Neck Sweatshirt'])
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertFalse(validate_source_provenance(assigned))
        self.assertFalse(validate_v073_title(title,assigned)[0])
