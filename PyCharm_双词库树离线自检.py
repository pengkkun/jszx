# -*- coding: utf-8 -*-
"""Independent source-workbook + dual-bank self check; no PySide6 or API key."""
from pathlib import Path
from tempfile import TemporaryDirectory
from app.store import Store
from app.keyword_library_v102 import WINTER_CATEGORY,winter_workbook_rows

root=Path(__file__).resolve().parent
names=['UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx']
with TemporaryDirectory(prefix='jszx_v102_') as tmp:
    store=Store(Path(tmp)/'test.db')
    for name in names:
        source=root/'data'/'uk_winter_bottoms'/'sources'/name
        if not source.is_file():raise FileNotFoundError(f'未找到附带的源文件：{name}')
        rows,_=winter_workbook_rows(source)
        store.import_keyword_library(source,rows)
    books=store.libraries()
    print('服装大类 → 子类 → 原Excel词库')
    for entry in books:
        print(entry['clothing_major'],'→',entry['clothing_minor'],'→',
              entry['file_name'],f"({entry['word_count']}条)")
    all_words=store.keywords_from_libraries([x['id'] for x in books],WINTER_CATEGORY)
    shared=sum(len(x['library_ids'])==2 for x in all_words)
    print('可同时勾选词库：',len(books),'份')
    print('合并后去重候选：',len(all_words),'条；跨库相同词：',shared,'条')
    assert len(books)==2, '上传两份，不应该出现三个拆分库'
    assert len(all_words)==2926,'随包两份历史词表的候选总数不匹配'
    assert all(x['sources'] for x in all_words),'有词条丢失源单元格追溯'
    print('v0.10.3 词库树、多库合并、本地来源审计：通过')
