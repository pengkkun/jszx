# -*- coding: utf-8 -*-
"""Stage1 offline audit. Open in PyCharm and Run; never changes Amazon listing XLSM."""
from pathlib import Path
import json
from app.winter_bottoms_sources_v100 import (
    read_keyword_references, combine_references,read_parent_listing,export_audit_csv
)
ROOT=Path(__file__).resolve().parent
SOURCES=ROOT/'data'/'uk_winter_bottoms'/'sources'
OUT=ROOT/'data'/'uk_winter_bottoms'/'audit'
OUT.mkdir(parents=True,exist_ok=True)
new,new_stats=read_keyword_references(SOURCES/'UK女士保暖裤词表11.3.xlsx',period='new')
old,old_stats=read_keyword_references(SOURCES/'旧8.14女士保暖裤词表uk.xlsx',period='old')
keywords,stats=combine_references(new,old)
parents=read_parent_listing(SOURCES/'hn20%保暖裤上架表11.10.xlsm')
(OUT/'阶段一_词库候选及来源.json').write_text(json.dumps(keywords,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'42主体_标题与图片链接审计.json').write_text(json.dumps(parents,ensure_ascii=False,indent=2),encoding='utf-8')
export_audit_csv(parents,OUT/'42主体_标题与图片链接审计.csv')
summary={'new_reference_stats':new_stats,'old_reference_stats':old_stats,
         'merged_reference_stats':stats,'parent_count':len(parents),
         'sku_count':sum(x['n_skus'] for x in parents),
         'all_parents_have_image_link':all(x['first_image_url'] for x in parents),
         'image_pixels_checked':False,
         'notes':'候选词未经特定商品视觉/卖家证据审核；仅作第一阶段参考池，未启用正式生成。'}
(OUT/'阶段一_统计摘要.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print('阶段一词库审计完成：',stats['distinct_candidates'],'个去重候选；',len(parents),'个商品父体；',summary['sku_count'],'条SKU')
print('输出位置:',OUT)
