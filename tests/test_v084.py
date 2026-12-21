"""v0.8.4: failure-path tests motivated by user task #37.

All observations are OFFLINE MOCKS, not live DeepSeek image recognition.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.attribute_refill_v084 import refill_short_plan
from app.title_v073 import _render_parts, VERSION_V084, COPY_MODE_V073, validate_v073_title
from app.policy_v081 import audit_visual_terms, evidence_conflict
from app.testlog_v078 import event, track_task, export_task, read_records

FRONT=['Womens Modern Casual Apparel','Autumn Collection Weekend Style']
OLD=['Raglan','Soft Ribbing','Banded','Warm','Simple Stitching','Neat','Elastic','Front Pocket']
END='Jumper'

def row(x,kind='attribute'):
    return {'phrase':x,'priority':2,'source':'unit_test_bank/'+x.replace(' ','_'),
            'kind':kind}

def base_plan(attributes=OLD,primary=FRONT,ending=END):
    parts=[{'type':'primary_longtail','phrase':x,'connector_before':''} for x in primary]
    parts +=[{'type':'attribute','phrase':x,'connector_before':''} for x in attributes]
    parts +=[{'type':'ending_core','phrase':ending,'connector_before':'',
              'reuse_exception':False,'repeat_kind':''}]
    title=_render_parts(parts)
    return title,_render_parts(parts[:2]),[{'type':'attribute','phrase':x,'priority':2} for x in attributes],parts,'',{}

class WholeTitleRepairTests(unittest.TestCase):
    def test_can_insert_before_earlier_attributes_and_keeps_immutable_core_and_front(self):
        old=base_plan();extras=['Designed For Versatile Everyday Layering',
                    'With A Neat Half Zip Front Fastening']
        self.assertEqual(len(old[0]),142)
        new=refill_short_plan(old,[row(x) for x in OLD+extras],{},max_expansions=1200)
        self.assertTrue(180<=len(new[0])<=195,(new[0],new[5]))
        self.assertEqual(new[3][:2],old[3][:2]);self.assertEqual(new[3][-1],old[3][-1])
        self.assertEqual(_render_parts(new[3]),new[0])
        self.assertEqual(len(new[5]['attribute_refill']['added']),1)
        self.assertNotEqual(new[3][-2]['phrase'],new[5]['attribute_refill']['added'][0])
        self.assertEqual(new[5]['attribute_refill']['original_characters'],142)
        self.assertGreater(new[5]['attribute_refill']['expansions'],0)

    def test_long_attribute_chain_does_not_mean_zero_explorations(self):
        old=base_plan();out=refill_short_plan(old,[row(x) for x in OLD+[
            'With A Distinct Casual Relaxed Silhouette','Suitable For Informal Weekend Outings']],{},
            max_expansions=400)
        diag=out[5]['attribute_refill']
        self.assertTrue(diag['attempted']);self.assertGreater(diag['expansions'],0)
        self.assertGreater(diag['eligible_attributes'],0)
        self.assertTrue(diag['rejection_counts'] or diag['added'] or diag['reason'])

    def test_can_replace_when_new_phrase_is_too_long_to_append(self):
        old=base_plan()
        # base length 145 + this phrase >195; replacing a short source
        # attribute changes the length without inventing any new words.
        phrase='Designed For Comfortable Everyday Layering And Movement'
        self.assertGreater(len(phrase)+len(old[0])+1,195)
        candidates=[row(x) for x in OLD+[phrase]]
        out=refill_short_plan(old,candidates,{},max_expansions=1100)
        self.assertTrue(180<=len(out[0])<=195,(len(out[0]),out[5]))
        info=out[5]['attribute_refill']
        self.assertTrue(info['replacements'],info)
        self.assertEqual(len(info['removed']),1)
        self.assertIn(phrase,info['added'])
        self.assertEqual(out[0],_render_parts(out[3]))

    def test_unverified_or_forbidden_words_never_used(self):
        old=base_plan();out=refill_short_plan(old,[row('Nike Limited Edition'),row('Crew Neck'),
                 row('Synthetic Fleece Lined'),row('Changing Robe')],
                 {'product_type':'UK女卫衣','verified_visual_observations':{
                     'neckline':'Half Zip Stand Collar','lining':'No fleece lining visible'}},
                 max_expansions=30)
        self.assertEqual(out[0],old[0])
        self.assertFalse(out[5]['attribute_refill']['added'])
        self.assertTrue(evidence_conflict('Changing Robe',{'product_type':'UK女卫衣'}))

    def test_empty_old_planner_can_make_short_seed_from_verified_rows(self):
        front=[{'phrase':x,'source':'unit:tail'} for x in FRONT]
        candidates=[row(x) for x in OLD+['Designed For Versatile Everyday Layering',
                                          'With A Neat Half Zip Front Fastening']]
        old=('','',[],[],'',{})
        out=refill_short_plan(old,candidates,{},primary=front,
                    ending=row(END,'core'),max_expansions=900)
        self.assertTrue(out[5]['attribute_refill']['seed_recovered'],out[5])
        self.assertTrue(out[3]);self.assertEqual(out[3][-1]['phrase'],END)
        self.assertTrue(all(p['type']=='primary_longtail' for p in out[3][:2]))

    def test_v084_auditor_checks_inserted_attributes_anywhere_not_just_at_end(self):
        old=base_plan()
        extra='Designed For Versatile Everyday Layering'
        out=refill_short_plan(old,[row(x) for x in OLD+[extra]],{},max_expansions=900)
        title,front,chosen,parts,hero,stats=out
        info=stats['attribute_refill']
        self.assertTrue(info['added'])
        assigned={'copy_mode':COPY_MODE_V073,'writer_rule_version':VERSION_V084,
            'title_longtails':[row(x,'longtail') for x in FRONT],
            'mobile_title':front,'extension':title[len(front):].strip(),
            'hero_feature':'','used_bank_attributes':[p['phrase'] for p in parts if p['type']=='attribute'],
            'used_supporting_longtails':[],'used_core_terms':[],
            'ending_core':END,'composition_parts':parts,
            'core_reuse_exception':False,'core_reuse_kind':'',
            'bank_attribute_terms':[row(x) for x in OLD+[extra]],
            'bank_longtail_terms':[row(x,'longtail') for x in FRONT],
            'original_longtail_terms':[row(x,'longtail') for x in FRONT],
            'bank_core_terms':[row(END,'core')],
            'custom_attributes':[],'custom_keywords':[],
            'no_custom_attributes_or_keywords':True,'variant_count':1,
            'evidence':{'product_type':'synthetic fixture',
                'verified_visual_observations':{}},
            'attribute_refill':info}
        errors,_=validate_v073_title(title,assigned)
        self.assertFalse(errors,(errors,title))
        forged=dict(assigned,attribute_refill={**info,'added':['Fake Attribute']})
        errors,_=validate_v073_title(title,forged)
        self.assertTrue(any('智能补足' in x for x in errors),errors)

class VisionAttributeLogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'task_99.jsonl'
        self.patch=patch('app.testlog_v078.log_path',return_value=self.path)
        self.patch.start();self.addCleanup(self.patch.stop)

    def test_records_raw_image_attributes_approval_and_rejection(self):
        evidence={'product_type':'UK女卫衣','locale':'en_GB',
            'verified_visual_observations':{'cuffs':'ribbed cuffs are visible',
                                            'neck':'half zip stand collar is visible'}}
        proposals=[{'phrase':'Ribbed Cuffs','evidence_quote':'ribbed cuffs'},
                   {'phrase':'Crew Neck','evidence_quote':'half zip stand collar'},
                   {'phrase':'Changing Robe','evidence_quote':'ribbed cuffs'},
                   {'phrase':'Nike Ribbing','evidence_quote':'ribbed cuffs'}]
        approved,decisions=audit_visual_terms(proposals,evidence,
                    {'category':'UK女卫衣'},'attribute')
        self.assertEqual([x['phrase'] for x in approved],['Ribbed Cuffs'])
        self.assertEqual(len(decisions),4)
        self.assertEqual(sum(x['status']=='rejected' for x in decisions),3)
        with track_task(99,'SKU-VISION'):
            event('v084_vision_observations',source='主图初轮',
                  observations=evidence['verified_visual_observations'],cached=False)
            event('v084_vision_attribute_decisions',ai_proposed_count=4,
                  approved_count=1,rejected_count=3,decisions=decisions)
            event('v084_final_attribute_usage',source_attributes=['Ribbed Cuffs'])
        records=read_records(99)
        self.assertEqual(len(records),3)
        self.assertIn('ribbed cuffs',str(records[0]))
        self.assertIn('Changing Robe',str(records[1]))
        archive=Path(self.temp.name)/'export.zip'
        export_task(99,archive)
        import zipfile
        with zipfile.ZipFile(archive) as z:
            self.assertIn('主图AI属性识别与筛选明细.txt',z.namelist())
            report=z.read('主图AI属性识别与筛选明细.txt').decode('utf-8')
            self.assertIn('SKU-VISION',report)
            self.assertIn('排除 | Changing Robe',report)
            self.assertIn('Ribbed Cuffs',report)

class OfficialPipelineWiringTests(unittest.TestCase):
    def test_official_pair_planner_triggers_v084_repair_before_second_ai_call(self):
        from app.ai_title_v073 import _plan_all_pairs
        original=base_plan()
        candidates=[row(x) for x in OLD+['Designed For Versatile Everyday Layering']]
        response={'primary_longtails':FRONT,'alternate_primary_pairs':[],
                  'supporting_longtails':[]}
        data_primary=[row(x,'longtail') for x in FRONT]
        with patch('app.ai_title_v073._validate_match',return_value=(
                data_primary,candidates,[row(END,'core')],[],'')),\
             patch('app.compose_v076.plan_single_pair',return_value=original):
            result,primary,attrs,cores,support,hero,count=_plan_all_pairs(
                response,{'locale':'en_GB','product_type':'UK女卫衣'},
                candidates,[row(END,'core')],data_primary,
                {'sku':'TEST','category':'UK女卫衣'},v081=True,v082=True,v083=True,v084=True)
        self.assertTrue(180<=len(result[0])<=195,(result[0],result[5]))
        self.assertTrue(result[5]['attribute_refill']['added'])
        self.assertEqual(result[3][-1]['type'],'ending_core')

    def test_primary_photo_audit_logs_actual_ai_observations_and_reasoned_exclusions(self):
        from app.ai_title_v073 import _catalog_match
        from app.llm import AIConfig
        evidence={'neckline':'Mock neck with short front zip',
                  'cuffs':'Ribbed cuffs are clearly visible'}
        response={'visual_observations':evidence,'primary_longtails':['Womens Top','Casual Sweatshirt'],
            'matched_attributes':[{'phrase':'Ribbed Cuffs',
                'evidence_quote':'Ribbed cuffs are clearly visible'}],
            'matched_core_terms':['Jumper'],'supporting_longtails':[],
            'visual_attribute_suggestions':[
                {'phrase':'Ribbed Cuffs','evidence_quote':'Ribbed cuffs'},
                {'phrase':'Wrong Feature','evidence_quote':'missing evidence'}],
            'visual_core_suggestions':[]}
        recorded=[]
        cfg=AIConfig(model='mock',vision_model='mock')
        banks={'attribute':[row('Ribbed Cuffs')],
               'core':[row('Jumper','core')],
               'longtails':[row('Womens Top','longtail'),row('Casual Sweatshirt','longtail')]}
        product={'sku':'PRODUCT1','category':'UK女卫衣',
                 'images':['https://invalid.example/main.jpg'],'attributes':{}}
        with patch('app.ai_title_v073.cache_load',return_value=None),\
             patch('app.ai_title_v073.cache_save'),\
             patch('app.ai_title_v073.chat',return_value=json.dumps(response)),\
             patch('app.ai_title_v073._image_content',return_value={
                 'type':'image_url','image_url':{'url':'https://invalid.example/main.jpg'}}),\
             patch('app.ai_title_v073.test_event',side_effect=lambda kind,**kw: recorded.append((kind,kw))):
            match,ev,a,c,t=_catalog_match(cfg,product,banks,v081=True)
        vision=next(data for kind,data in recorded if kind=='v084_vision_observations')
        self.assertIn('Mock neck',vision['observations']['neckline'])
        audit=next(data for kind,data in recorded if kind=='v084_vision_attribute_decisions')
        self.assertEqual(audit['approved_count'],1)
        self.assertEqual(audit['rejected_count'],1)
        bank=next(data for kind,data in recorded if kind=='v084_bank_attribute_decisions')
        self.assertEqual(bank['proposed_count'],1)
        self.assertEqual(bank['passed_count'],1)
        self.assertTrue(vision['photo_supplied'])
        self.assertEqual(ev['image_count'],1)

if __name__=='__main__': unittest.main()
