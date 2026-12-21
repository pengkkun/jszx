"""v0.9.2: old keyword page; strict header role even for multiword product phrases."""
import csv
import tempfile
import unittest
from pathlib import Path
from app.keyword_column_rules_v092 import core_header,core_columns,core_phrases
from app.excel_io import import_keywords
from app.category_engine_v091 import import_category_keywords, sleepwear_bank_from_catalogue, PYJAMAS_CATEGORY
from app.store import Store

ROOT=Path(__file__).resolve().parent.parent
EXAMPLE=ROOT/'data/uk_pyjamas/sources/UK女士睡衣词表.xlsx'

class HeaderDetection(unittest.TestCase):
    def test_substrings_and_english_headers(self):
        for title in ('关键词','榜单核心关键词','亚马逊搜索关键词列表','核心词','核心词（主商品）',
                      '关键词挖掘','Keywords','Core Terms','Primary core phrases'):
            with self.subTest(title=title):self.assertTrue(core_header(title))
        for title in ('属性词','词组','搜索量','竞品排名','中文翻译'):
            self.assertFalse(core_header(title))

    def test_full_phrases_not_broken_by_spaces(self):
        self.assertEqual(core_phrases('Womens Pyjama Set, Ladies Pjs; Pyjamas for Women\nSoft Nightwear'),
                         ['Womens Pyjama Set','Ladies Pjs','Pyjamas for Women','Soft Nightwear'])
        self.assertEqual(core_phrases('Two Piece Womens Pyjamas'),['Two Piece Womens Pyjamas'])
        self.assertEqual(core_columns([(1,{0:'产品',1:'核心词',3:'关键词列表'}),
                                       (2,{1:'Womens Pyjamas'})]),{1:1,3:1})

class OldImporter(unittest.TestCase):
    def test_multiple_core_columns_single_and_many_phrases_with_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'demo.csv'
            with file.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f)
                w.writerow(['产品组','主力核心关键词','亚马逊核心词（补充）','流量'])
                w.writerow(['睡衣','Womens Pyjama Set','Ladies Pjs, Pyjamas for Women','100'])
                w.writerow(['睡衣','Two Piece Cotton Pyjamas','Women Nightwear; Winter Pjs','200'])
            words=import_keywords(file)
            core={w['phrase']:w for w in words if w['kind']=='core'}
            self.assertEqual(set(core),{'Womens Pyjama Set','Ladies Pjs','Pyjamas for Women',
                                         'Two Piece Cotton Pyjamas','Women Nightwear','Winter Pjs'})
            self.assertTrue(all(w['major']=='core' and w['subcategory']=='核心商品词' for w in core.values()))
            self.assertTrue(core['Ladies Pjs']['sources'][0].endswith('!C2'))
            with tempfile.TemporaryDirectory() as work:
                store=Store(Path(work)/'test.db')
                store.upsert_keywords(words)
                for term in core:
                    row=next(r for r in store.keywords() if r['phrase']==term)
                    self.assertEqual(row['kind'],'core')
                    self.assertIn('core',{x['major'] for x in row['placements']})

    def test_renamed_core_header_overrides_existing_longtail(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'UK女士睡衣词表.csv'
            with file.open('w',encoding='utf8',newline='') as f:
                w=csv.writer(f);w.writerow(['榜单核心关键词']);w.writerow(['Womens Long Sleeve Pyjama Set'])
            rows=import_keywords(file)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['kind'],'core')
            store=Store(Path(tmp)/'db.sqlite')
            # New sheet overrides existing incorrect auto-classification.
            store.upsert_keywords([{'phrase':rows[0]['phrase'],'normalized':rows[0]['normalized'],
                                     'kind':'longtail','sources':['old!A1'],'volume':0,'priority':12}])
            store.upsert_keywords(rows)
            record=store.keywords()[0]
            self.assertEqual(record['kind'],'core')
            self.assertIn('core',{p['major'] for p in record['placements']})
            self.assertIn('old!A1',record['sources'])

    def test_generic_legacy_bilingual_attributes_still_supported(self):
        # Plain CSV preserves the earlier bilingual grid role for non-core columns.
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'女装词根属性.csv'
            with file.open('w',encoding='utf8',newline='') as f:
                w=csv.writer(f)
                w.writerow(['关键词','翻译','材质','翻译','版型','翻译'])
                w.writerow(['Womens Pyjama Set','女士睡衣套装','Cotton','棉','Relaxed Fit','宽松版型'])
            words=import_keywords(file)
            d={x['phrase']:x for x in words}
            self.assertEqual(d['Womens Pyjama Set']['kind'],'core')
            self.assertEqual(d['Cotton']['kind'],'attribute')
            self.assertEqual(d['Relaxed Fit']['kind'],'attribute')
            self.assertEqual(len(words),3)

class RealPyjamaWordbook(unittest.TestCase):
    def test_actual_header_rows_and_normal_keyword_categories(self):
        bank,stats=import_category_keywords(EXAMPLE)
        index={item['phrase'].casefold():item for item in bank}
        self.assertEqual(len(bank),1728)
        self.assertGreater(stats['explicit_core_count'],50)
        for phrase,source in [('womens pyjama set','基础词根!D72'),
                              ('halloween pyjamas women','8.12秋冬长尾!A2'),
                              ('pyjamas women','8.12秋冬长尾!A1')]:
            if phrase=='pyjamas women':continue # header is A1, values begin A2
            item=index[phrase]
            self.assertEqual(item['kind'],'core')
            self.assertTrue(item['header_explicit_core'])
            self.assertTrue(any(source in s for s in item['sources']),item['sources'])
        self.assertEqual(index['pyjamas womens long sleeve']['kind'],'longtail')
        self.assertTrue(all('nightgown' not in item['phrase'].casefold() for item in bank))
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'db.sqlite');store.upsert_keywords(bank)
            scoped=store.keywords(category=PYJAMAS_CATEGORY)
            chosen={x['phrase'].casefold():x for x in sleepwear_bank_from_catalogue(scoped)}
            self.assertEqual(chosen['womens pyjama set']['role'],'core')
            self.assertEqual(chosen['pyjamas womens long sleeve']['role'],'longtail')

if __name__=='__main__':unittest.main()
