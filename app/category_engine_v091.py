"""Unified product-category gateway. Existing tabs and batch worker remain the only entry points.

Products are not classified by their old seller title. A category must be
explicitly present in an imported machine field or set in product management.
"""
from __future__ import annotations
from pathlib import Path
import re
from .catalog import major_for_kind
from .keywords import make_keyword
from .sleepwear_sources_v089 import build_pyjama_keyword_bank, _CONDITIONAL, _RELATED, _EXCLUDE
from .sleepwear_v089 import CATEGORY as PYJAMAS_CATEGORY, BLOCKED_CATEGORY,load_bank

SLEEPWEAR_TYPES = frozenset({'PAJAMAS', 'PYJAMAS', 'SLEEPWEAR'})


def is_sleepwear_product(product):
    return str(product.get('category') or '').strip().upper() in SLEEPWEAR_TYPES


def sleepwear_keyword_file(filepath):
    """Explicit source-name test; never infer product facts from a seller title."""
    stem=re.sub(r'\(\d+\)$','',Path(filepath).stem.strip()).casefold()
    return (('睡衣' in stem or 'pyjama' in stem or 'pajama' in stem)
            and any(k in stem for k in ('词表','关键词','词库','keyword','term')))


def sleepwear_catalogue_entries(bank):
    """Translate a clean specialist bank into the standard SQLite word library."""
    rows=[]
    for item in bank:
        if BLOCKED_CATEGORY.search(item['phrase']):continue
        origin=item['sources'][0]
        row=make_keyword(item['phrase'],origin,declared=item['role'])
        row['sources']=list(dict.fromkeys(item['sources']))
        row['kind']=item['role']
        row['header_explicit_core']=bool(item.get('header_explicit_core'))
        row['major']=major_for_kind(item['role'])
        row['product_category']=PYJAMAS_CATEGORY
        row['subcategory']={'core':'核心商品词','attribute':'可核实属性',
                           'longtail':'精选长尾','hot':'参考热搜'}.get(item['role'],'其他参考')
        rows.append(row)
    return rows


def import_category_keywords(path):
    """One standard keyword-table import path, with category-specific cleaning.

    Return (catalogue_entries, stats) for a named pyjamas source, otherwise
    (None, None). Each term remains browsable in the EXISTING keyword library.
    """
    if not sleepwear_keyword_file(path):
        from .outerwear_sources_v123 import is_outerwear_keyword_file,read_outerwear_bank
        if is_outerwear_keyword_file(path):return read_outerwear_bank(path)
        from .winter_category_v101 import import_winter_keywords
        return import_winter_keywords(path)
    bank,stats=build_pyjama_keyword_bank(path)
    if not bank:raise ValueError('睡衣词表未检索到可用关键词')
    return sleepwear_catalogue_entries(bank),stats


def migrate_legacy_sleepwear_to_main_catalogue(store):
    """One-time v0.8.9/v0.9.0 migration: remove dependency on vanished new tab.

    The marker prevents a user's explicit 关键词库清空 from being silently undone
    every time the application restarts. Never modifies other category banks.
    """
    flag='v091_sleepwear_catalogue_migration_done'
    if store.setting(flag)=='yes':return 0
    if not any(is_sleepwear_product(p) for p in store.products()):return 0
    if PYJAMAS_CATEGORY in {e['category'] for e in store.keyword_tree()}:
        if not any(lib['writing_category']==PYJAMAS_CATEGORY for lib in store.libraries()):
            source=Path(__file__).resolve().parents[1]/'data'/'uk_pyjamas'/'sources'/'UK女士睡衣词表.xlsx'
            if source.is_file():
                store.import_keyword_library(source,sleepwear_catalogue_entries(load_bank()))
        store.save_setting(flag,'yes')
        return 0
    entries=sleepwear_catalogue_entries(load_bank())
    source=Path(__file__).resolve().parents[1]/'data'/'uk_pyjamas'/'sources'/'UK女士睡衣词表.xlsx'
    # Maintain the old one-time product migration, but now bind the resulting
    # keywords to ONE real source workbook in the new library tree.
    if source.is_file():
        imported=store.import_keyword_library(source,entries)['imported_entries']
    else:
        imported=store.upsert_keywords(entries)
    store.save_setting(flag,'yes')
    return imported


def sleepwear_bank_from_catalogue(scoped_rows):
    """Build role-specific rows from the exact uploaded-file placements."""
    bank=[];seen=set()
    for item in scoped_rows:
        placements=[p for p in item.get('placements',[]) if p.get('category')==PYJAMAS_CATEGORY]
        if not placements:continue
        phrase=' '.join(str(item.get('phrase') or '').split())
        if not phrase or BLOCKED_CATEGORY.search(phrase) or _EXCLUDE.search(phrase):continue
        if not _RELATED.search(phrase):continue
        for role in sorted({p.get('major') for p in placements}):
            if role not in ('core','attribute','longtail','hot','traffic','other'):continue
            key=(phrase.casefold(),role)
            if key in seen:continue
            seen.add(key)
            bank.append({'phrase':phrase,'role':role,'sources':item.get('sources') or ['手动录入'],
                         'conditional':bool(_CONDITIONAL.search(phrase)),'kind':'keyword',
                         'library_ids':item.get('library_ids') or [],
                         'library_names':item.get('library_names') or [],
                         'source_file_placements':item.get('source_file_placements') or []})
    return bank
