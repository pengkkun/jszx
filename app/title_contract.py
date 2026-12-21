"""v0.5.9: evidence-bound title vocabulary.

The language model may SELECT slots, but cannot add extra words or relabel
free-form attributes as keywords. No product fact is inferred from ERP titles.
"""
import re
from .keywords import normalized, rank_keywords
from .locales import roots
from .longtitle import tidy

# These terms describe generic filler instead of a product-specific feature.
# A genuine verified feature containing one of them can still be included when
# it appears as an explicit field in the trusted product evidence.
GENERIC_PHRASES = {
    'everyday layer','relaxed weekends','weekend styling','casual daywear',
    'outdoor activities','travel essentials','daily leisure outfits',
    'home lounge essentials','comfortable shape','simple design',
    'easy weekend outfits','casual everyday wear','versatile styling',
    'fashion style','stylish look','easy layering','ideal gift',
    'soft touch comfort','breathable feel',
}
EXCLUDE_KEYS = {
    'site_locale','parentage','sku','asin','url','product_url','image_url',
    'brand','barcode','item_id','product_id','variation_theme','source',
    'colour_name','color_name','size_name','size','color','colour',
}


def _pieces(text):
    for part in re.split(r'[;,|\n]+', tidy(text)):
        p=tidy(part).strip(' .:-')
        if p:
            yield p


def observed_attribute_inventory(evidence):
    """Only explicit observations or trusted spreadsheet attributes.

    The visual model may describe a ribbed surface or a high collar, but cannot
    prove fibre composition; human-provided material columns are treated as
    documented. Parent-wide colour/size is intentionally excluded.
    """
    entries=[];seen=set()
    for origin,source in (
        ('图片可见特征',evidence.get('verified_visual_observations') or {}),
        ('可信属性列',evidence.get('documented_attributes') or {}),
    ):
        if not isinstance(source,dict):continue
        for key,value in source.items():
            key=str(key).casefold().strip()
            if key in EXCLUDE_KEYS or key.startswith(('原','视觉待确认_')):continue
            if isinstance(value,bool) or value is None:continue
            if isinstance(value,(list,tuple)):
                values=value
            elif isinstance(value,str):
                values=list(_pieces(value))
            else:continue
            for val in values:
                term=tidy(val).strip(' .:-')
                words=term.split()
                if (not term or len(words)>8 or len(term)>72 or
                        term.casefold() in GENERIC_PHRASES or
                        re.search(r'https?://|\d{7,}',term,re.I) or
                        normalized(term) in seen):continue
                # A material name is allowed only when stated in a trusted
                # attribute column, never when guessed from a photograph.
                if origin=='图片可见特征' and key in ('material','composition','fiber','fibre','fabric_composition'):
                    continue
                seen.add(normalized(term));entries.append({'phrase':term,'source':origin,'field':key})
    return entries


def _category_core_recovery(product, rows, evidence):
    """A narrow, audited fallback for verified *product nouns* from the active bank.

    The main lexical ranker cannot find e.g. ``Pullover`` if an image analyst
    calls a quarter-zip a ``stand-collar sweatshirt``. Recover only a genuinely
    compatible product noun already present verbatim in the user's bank;
    never promote V-neck, fabric, colours, or unrelated clothing as a core term.
    """
    category=str(product.get('category','')).casefold()
    visible=' '.join(str(v) for v in (evidence.get('verified_visual_observations') or {}).values()).casefold()
    documented=' '.join(str(v) for v in (evidence.get('documented_attributes') or {}).values()).casefold()
    observed=visible+' '+documented
    # Broader product-class names are not visual style claims; hooded/zip type
    # still require specific positive evidence, not just a shared category.
    families={
        'sweatshirt': {'sweatshirt','sweatshirts','pullover','top','tops'},
        'hoodie': {'hoodie','hoodies','sweatshirt','pullover','top','tops'},
        'sweater': {'sweater','sweaters','jumper','jumpers','pullover','knitwear'},
        'strickpullover': {'strickpullover','pullover','oberteil'},
        'dress': {'dress','dresses','kleid'},
        'leggings': {'leggings','legging','hose'},
    }
    family=next((name for name in families if name in category),None)
    if not family:return []
    allowed=families[family]
    recovered=[]
    for row in rows:
        phrase=tidy(row.get('phrase',''));norm=normalized(phrase)
        if not norm or norm not in allowed:continue
        # A partial opening is a pullover construction. Full-front zips aren't.
        if norm=='pullover' and ('full zip' in observed or 'full-length zip' in observed):continue
        if norm in ('hoodie','hoodies') and family!='hoodie' and not any(
                s in observed for s in ('hood','hooded','kapuze')):continue
        if row.get('kind') not in ('core','longtail','other','attribute'):continue
        # Only permit attributes as core when the bank itself explicitly has a
        # clothing noun, and it is compatible with the confirmed product class.
        recovered.append({'phrase':phrase,'source':row.get('sources',[]),
            'kind':row.get('kind'),'preferred':False,
            'relevance':15,'provenance':'已选品类的实有商品名词'})
    return recovered


def _keyword_matches_confirmed_product(product, evidence, phrase):
    """A scoped category bank is not automatically relevant to every SKU.

    Real UK sweatshirt banks contain coats, blankets, cardigans and other
    merchandise. Reject that cross-class noise rather than padding a title
    with any phrase that happens to share ``long sleeve``.
    """
    text=' '+normalized(phrase)+' '
    category=str(product.get('category','')).casefold()
    observed=' '.join(str(v) for v in (evidence.get('verified_visual_observations') or {}).values()).casefold()
    documented=' '.join(str(v) for v in (evidence.get('documented_attributes') or {}).values()).casefold()
    facts=observed+' '+documented
    if '卫衣' in category or any(t in category for t in ('sweatshirt','hoodie')):
        nouns=('sweatshirt','sweatshirts','pullover','top','tops','hoodie','hoodies')
        if not any(' '+n+' ' in text for n in nouns):return False
        wrong=('jacket','coat','cardigan','dress','blanket','waistcoat','vest','raincoat',
               'blazer','jeans','leggings','shorts','skirts','tunic')
        if any(' '+n+' ' in text for n in wrong):return False
        if any(' '+n+' ' in text for n in ('hooded','hoodie','hoodies','hood')) and not (
              'hood' in facts or 'hoodie' in category):return False
    # Pattern/neckline/closure and fibre claims cannot be inferred from a bank.
    # The photo is authoritative for construction, documented attributes for
    # fibre composition. None of these features is *required*.
    if any(t in text for t in (' v neck ',' v neckline ')) and not any(
            q in facts for q in ('v neck','v-neck','v neckline')):return False
    for claim in ('full zip','half zip','quarter zip','fleece','cotton','wool','leather'):
        if ' '+claim+' ' in text and claim not in facts:
            return False
    return True


def keyword_inventory(product, keyword_rows, evidence, selection):
    """Preserve the real category-bank core nouns before front-root locking.

    Ranking is a useful ordering signal, not permission to discard every core
    noun when the evidence uses a different synonym for the same product.
    """
    visual=evidence.get('verified_visual_observations') or {}
    enriched=dict(product)
    enriched['name']=''
    enriched['description']=' '.join(str(x) for x in visual.values())
    enriched['attributes']={**(evidence.get('documented_attributes') or {}),**visual,
                            'site_locale':evidence.get('locale','en_GB')}
    preferred={normalized(x.get('phrase','') if isinstance(x,dict) else x)
               for x in (selection.get('extension_keywords') or [])}
    ranked=rank_keywords(enriched,keyword_rows)
    allowed_kinds={'core','longtail','amazon_suggest','hot','traffic','other'}
    items=[];seen=set()
    for row in ranked:
        phrase=tidy(row.get('phrase',''));norm=normalized(phrase)
        if (row.get('kind') not in allowed_kinds or not norm or norm in seen
                or norm in GENERIC_PHRASES
                or not _keyword_matches_confirmed_product(product,evidence,phrase)):
            continue
        seen.add(norm)
        items.append({'phrase':phrase,'source':row.get('sources',[]),
                      'kind':row.get('kind'),'preferred':norm in preferred,
                      'relevance':row.get('relevance',0)})
    # Run this *after* category-scope filtering, and never infer a particular
    # collar, neckline or closure from the category label alone.
    for row in _category_core_recovery(product,keyword_rows,evidence):
        norm=normalized(row['phrase'])
        if norm not in seen and _keyword_matches_confirmed_product(product,evidence,row['phrase']):
            seen.add(norm);items.append(row)
    items.sort(key=lambda x:(not x['preferred'],x['kind']!='core',-x['relevance']))
    return items[:80]


def make_contract(product,keyword_rows,evidence,selection):
    attrs=observed_attribute_inventory(evidence)
    kw=keyword_inventory(product,keyword_rows,evidence,selection)
    locale=evidence.get('locale','en_GB')
    front=roots(' '.join(str(x.get('phrase','')) for x in selection.get('title_longtails',[]))+
                ' '+str(selection.get('hero_feature','')),locale)
    attrs=[x for x in attrs if not roots(x['phrase'],locale)&front]
    kw=[x for x in kw if not roots(x['phrase'],locale)&front]
    return {'allowed_attributes':attrs,'allowed_keywords':kw,
            'locale':locale,'contract_version':'evidence_exact_slots_v061'}
