"""Off-line Amazon HTML import and AI hard-length editor regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from app.excel_io import import_saved_amazon_html
from app.copywriter import _repair_length, generate_listing
from app.llm import AIConfig
from app.longtitle import merge
from app.store import Store
from test_v045 import MOBILE, EXT, TITLE, ASSIGN, PRODUCT
from test_v054 import HTML, LINK, MAIN


class V055Tests(unittest.TestCase):
    def test_browser_saved_amazon_html_with_url(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'product.html';p.write_text(HTML,encoding='utf-8')
            item=import_saved_amazon_html(p,LINK)
            self.assertEqual(item['category'],'Novelty Radios')
            self.assertEqual(item['sku'],'B08V17BPBC')
            self.assertEqual(item['images'][0],MAIN)
            self.assertIn('浏览器本地网页',item['source_file'])

    def test_browser_saved_amazon_html_with_canonical(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'saved.htm'
            p.write_text(HTML.replace('</head>',f'<link rel="canonical" href="{LINK}"></head>'),encoding='utf-8')
            item=import_saved_amazon_html(p)
            self.assertEqual(item['sku'],'B08V17BPBC')
            self.assertEqual(item['category'],'Novelty Radios')

    def test_saved_html_missing_source_url_must_not_invent(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'product.html';p.write_text(HTML,encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'原始网址'):
                import_saved_amazon_html(p)

    def test_saved_html_wrong_host_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'product.html';p.write_text(HTML,encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'亚马逊'):
                import_saved_amazon_html(p,'https://example.com/product')

    def test_repair_grossly_long_title_to_valid_range(self):
        draft={'mobile_title':MOBILE,'extension':EXT+' Every Day More Comfortable'*4,
               'extension_groups':ASSIGN['extension_groups']}
        self.assertGreater(len(merge(draft['mobile_title'],draft['extension'])),195)
        fixed={'mobile_title':MOBILE,'extension':EXT,
               'extension_groups':ASSIGN['extension_groups']}
        with patch('app.copywriter._json_call',return_value=fixed) as api:
            result=_repair_length(AIConfig(model='fake'),
                {'locale':'en_GB','product_type':'Sweatshirt'},
                {'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral'},draft,
                ['原大标题超限'])
        self.assertEqual(merge(result['mobile_title'],result['extension']),TITLE)
        self.assertEqual(api.call_count,1)
        self.assertEqual(api.call_args.kwargs['stage'],'大标题长度专项修正')

    def test_large_initial_title_repaired_before_review(self):
        e={'sku':'P01','locale':'en_GB','documented_attributes':{'pattern':'Floral'},
           'verified_visual_observations':{'pattern':'Floral'},'visual_uncertainties':[]}
        selected={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral'}
        raw={'mobile_title':MOBILE,'extension':EXT+' Easy Layering Everyday Wear'*4,
             'extension_groups':ASSIGN['extension_groups']}
        fixed={'mobile_title':MOBILE,'extension':EXT,'extension_groups':ASSIGN['extension_groups']}
        with TemporaryDirectory() as d,\
             patch('app.copywriter.collect_evidence',return_value=e),\
             patch('app.copywriter.select_terms',return_value=selected),\
             patch('app.copywriter._prompt_write',return_value=raw),\
             patch('app.copywriter._json_call',return_value=fixed) as editor,\
             patch('app.copywriter._quality_review',return_value={'pass':True,'problems':[],
                    'unsupported_claims':[]}):
            db=Store(Path(d)/'t.db')
            title,highlight,assigned,issues=generate_listing(AIConfig(model='fake'),PRODUCT,[],store=db)
        self.assertEqual(title,TITLE)
        self.assertEqual(highlight,'')
        self.assertFalse([x for x in issues if x.startswith('错误：')])
        self.assertTrue(assigned['length_repair_log'])
        self.assertEqual(editor.call_count,1)

    def test_oversized_title_never_marked_compliant_if_editor_fails(self):
        e={'sku':'P01','locale':'en_GB','documented_attributes':{'pattern':'Floral'},
           'verified_visual_observations':{'pattern':'Floral'},'visual_uncertainties':[]}
        selected={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral'}
        raw={'mobile_title':MOBILE,'extension':EXT+' lots of extra filler that repeats product information'*4,
             'extension_groups':ASSIGN['extension_groups']}
        with TemporaryDirectory() as d,\
             patch('app.copywriter.collect_evidence',return_value=e),\
             patch('app.copywriter.select_terms',return_value=selected),\
             patch('app.copywriter._prompt_write',return_value=raw),\
             patch('app.copywriter._json_call',return_value=raw),\
             patch('app.copywriter._quality_review') as review:
            db=Store(Path(d)/'t.db')
            _,_,_,issues=generate_listing(AIConfig(model='fake'),PRODUCT,[],store=db)
        self.assertTrue(any('180–195' in x for x in issues))
        review.assert_not_called()


if __name__=='__main__':unittest.main()
