"""v087 offline regression: task #43 original AI OBSERVATIONS and real bank.

Not a live DeepSeek evaluation, not an image recognition accuracy assertion.
"""
import json, tempfile, unittest
from pathlib import Path
from app.policy_v087 import (approve_visual_terms, visual_photo_expansions,
                             with_photo_fact_aliases,tail_issues,rank_bank_tails)
from app.title_v073 import VERSION_V087,validate_v073_title,validate_source_provenance
from app.ai_title_v073 import _plan_all_pairs,_effective_banks_v081,_make_assigned
from app.title_v063 import banks_by_role
from app.policy_v077 import variant_safe_tail_bank
from app.excel_io import import_keywords
from app.compose_v076 import phrase_roots
from app.store import Store
from app.image_sheet_v087 import image_rows,import_image_updates,validate_image_updates

FIX=Path(__file__).parent/'fixtures'

class Task43VisionRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=json.loads((FIX/'task43_model_observations.json').read_text(encoding='utf-8'))
        cls.data=d
        cls.evidence={'product_type':'UK女卫衣','locale':'en_GB',
                      'verified_visual_observations':d['observations'],
                      'documented_attributes':{}}
        cls.product={'sku':'lxy9.17uk-ZJH260730503',
                     'category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
                     'variant_count':1,'member_skus':['lxy9.17uk-ZJH260730503'],
                     'images':['historical-AI-observation-only'],
                     'attributes':{'site_locale':'en_GB'}}
        cls.banks=banks_by_role(import_keywords(str(FIX/'UK女卫衣词表.xlsx')))
        cls.banks['original_longtail_terms']=list(cls.banks['longtails'])
        cls.banks['longtails']=variant_safe_tail_bank(cls.banks['longtails'],1)

    def test_original_chinese_ai_suggestions_are_no_longer_all_rejected(self):
        proposals=self.data['visual_suggestions']
        approved=approve_visual_terms(proposals,self.evidence,self.product,'attribute')
        selected={x['phrase'] for x in approved}
        self.assertTrue({'Ribbed Cuffs','Ribbed Hem','Drop Shoulder','Thumb Holes','Front Pockets'}.issubset(selected))
        self.assertTrue(all(x['evidence_quote'] and x['source'].startswith('AI主图证据/') for x in approved))
        # A phrase not supported by the actual quoted main-photo observation is still denied.
        made_up=[{'phrase':'Waterproof Cotton Lining','evidence_quote':'罗纹袖口带拇指孔'}]
        self.assertFalse(approve_visual_terms(made_up,self.evidence,self.product))

    def test_hood_and_fullzip_ranked_chinese_photo_and_wrong_necks_removed(self):
        adapted,aliases=with_photo_fact_aliases(self.evidence)
        self.assertIn('Attached hood',aliases)
        self.assertIn('Full zip front fastening',aliases)
        self.assertIn('hood',adapted['verified_visual_observations']['v087_evidence_search_aliases'].casefold())
        self.assertTrue(tail_issues('womens mock neck sweatshirt',self.evidence,self.product))
        self.assertTrue(tail_issues('quarter zip hoodie women',self.evidence,self.product))
        self.assertFalse(tail_issues('womens hoodies zip up',self.evidence,self.product))
        ranked,stats=rank_bank_tails(self.banks['longtails'],self.evidence,self.product,35)
        self.assertTrue(any('hood' in x['phrase'].lower() for x in ranked))
        self.assertGreater(stats['v087_original_source_tails'],1500)

    def test_chinese_negated_hood_and_zip_do_not_create_false_aliases(self):
        evidence={'product_type':'UK女卫衣','verified_visual_observations':{
            'hood':'没有兜帽，领口为圆领',
            'zip':'无拉链，只有套头结构',
            'sleeves':'长袖设计'}}
        _,aliases=with_photo_fact_aliases(evidence)
        self.assertNotIn('Attached hood',aliases)
        self.assertNotIn('Full zip front fastening',aliases)
        self.assertIn('Long sleeves',aliases)

    def test_separate_ribbed_cuff_hem_not_falsely_deduplicated(self):
        self.assertFalse(phrase_roots('Ribbed Cuffs') & phrase_roots('Ribbed Hem'))
        self.assertTrue(phrase_roots('Ribbed Cuffs') & phrase_roots('Ribbed Cuffs'))

    def test_real_bank_task43_offline_planning_and_independent_source_audit(self):
        match={'primary_longtails':['Long Sleeve Top Women','Oversized Plain Sweatshirts'],
               'alternate_primary_pairs':[],
               'matched_attributes':self.data['matched_attributes'],
               'matched_core_terms':[{'phrase':x} for x in ('Sweatshirt','Jumper','Sweaters','Top')],
               'supporting_longtails':[],
               'visual_attribute_suggestions':self.data['visual_suggestions'],
               'visual_core_suggestions':[]}
        evidence,_=with_photo_fact_aliases(self.evidence)
        (title,front,selected,parts,hero_used,stats),primary,attrs,cores,support,hero,_=\
            _plan_all_pairs(match,evidence,self.banks['attribute'],self.banks['core'],self.banks['longtails'],
            self.product,v080=True,v081=True,v082=True,v083=True,v084=True,v085=True,v086=True,v087=True,
            original_tails=self.banks['original_longtail_terms'])
        self.assertTrue(180<=len(title)<=195,(len(title),title,stats))
        self.assertNotIn('mock neck',title.casefold())
        self.assertNotIn('quarter zip',title.casefold())
        self.assertIn('zip',title.casefold())
        self.assertLessEqual(len(front),75)
        approved=_effective_banks_v081(self.banks,match,evidence,self.product,v086=True,v087=True)
        assigned=_make_assigned(self.product,evidence,approved,primary,attrs,cores,support,hero,
                                title,front,selected,parts,hero_used,'',[],[],v081=True)
        assigned['writer_rule_version']=VERSION_V087
        assigned['attribute_refill']=stats.get('attribute_refill')
        errors,_=validate_v073_title(title,assigned)
        self.assertEqual(errors,[],(title,errors))
        self.assertEqual(validate_source_provenance(assigned),[])

class ManualReviewRegression(unittest.TestCase):
    def test_human_signoff_clears_ai_language_only_errors_not_fact_errors(self):
        from app.review_policy_v087 import retain_hard_issues_after_human_approval
        source=[
            '错误：AI指出商品类别/特征语义错误；备选标题也未通过审核，拒绝导出',
            '错误：词库原词组合后的标题未通过英文自然度审稿；请调整词库匹配结果',
            '错误：没有图片证据的材料成分不得出现在标题',
            '错误：完整标题实际 150 字符',
            '提醒：AI认为标题不自然',
        ]
        remaining=retain_hard_issues_after_human_approval(source)
        self.assertEqual(remaining,source[2:])


class ImageSheetRegression(unittest.TestCase):
    def test_packaged_xlsx_template_header_is_readable(self):
        template=Path(__file__).parent.parent/'assets'/'SKU主图链接批量更新_示例模板.xlsx'
        rows=image_rows(template)
        self.assertEqual(rows,({},[]))

    def test_exact_sku_updates_existing_only_and_is_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/'studio.db')
            store.upsert_products([{'sku':'SKU-1','name':'one','images':['https://old.example/one.jpg']},
                                   {'sku':'SKU-2','name':'two','images':['https://old.example/two.jpg']}])
            path=Path(d)/'images.csv'
            path.write_text('SKU,图片链接\nSKU-1,https://img.example/new.jpg\nSKU-MISSING,https://img.example/extra.jpg\n',encoding='utf-8')
            with self.assertRaises(ValueError):import_image_updates(store,path)
            self.assertEqual(store.product('SKU-1')['images'],['https://old.example/one.jpg'])
            path.write_text('SKU,图片链接\nSKU-1,https://img.example/new.jpg\n',encoding='utf-8')
            self.assertEqual(import_image_updates(store,path),1)
            self.assertEqual(store.product('SKU-1')['images'],['https://img.example/new.jpg'])
            self.assertEqual(store.product('SKU-1')['name'],'one')
            self.assertEqual(store.product('SKU-2')['images'],['https://old.example/two.jpg'])

    def test_image_change_revokes_previous_human_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/'studio.db')
            store.upsert_products([{'sku':'SKU-1','name':'white sweatshirt',
                                    'images':['https://example.com/old.jpg']}])
            store.save_draft('SKU-1','Existing reviewed title',[],{'human_review':{'approved':True}},[],approved=True)
            self.assertTrue(store.draft('SKU-1')['approved'])
            csv_file=Path(d)/'new_images.csv'
            csv_file.write_text('SKU,图片链接\nSKU-1,https://example.com/new.jpg\n',encoding='utf-8')
            import_image_updates(store,csv_file)
            self.assertFalse(store.draft('SKU-1')['approved'])
            self.assertFalse(store.draft('SKU-1')['assigned']['human_review']['approved'])
            self.assertEqual(store.product('SKU-1')['images'],['https://example.com/new.jpg'])

if __name__=='__main__':unittest.main()
