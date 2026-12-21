"""v0.7.8: Python scans ALL source rows, AI sees capped high-recall shortlist.

This is a budget control, not a proof of relevance. To avoid dropping entire
columns, a portion of attribute candidates is reserved per subcategory. The
original bank remains authoritative for source checks and final title export.
"""
from __future__ import annotations
import re, contextvars
from contextlib import contextmanager
from .keywords import normalized
from .policy_v077 import is_material_forbidden

_active=contextvars.ContextVar('jszx078_prefilter',default=None)
_alias={
    'zip':{'zip','zipper','half','closure','front','fastening','quarter'},
    'rib':{'rib','ribbed','cuff','hem','knit','texture'},
    'collar':{'collar','neck','neckline','mock','stand','high'},
    'pocket':{'pocket','kangaroo','front','side','patch'},
    'hood':{'hood','hooded','hoodie','drawstring'},
    'sleeve':{'sleeve','long','short','cuff'},
    'fleece':{'fleece','lined','lining','plush','pile','brushed'},
    'pullover':{'pullover','sweatshirt','jumper','top','sweater'},
    'woman':{'women','womens','woman','ladies','lady','female'},
    'loose':{'loose','relaxed','oversized','fit'},
    'sweatshirt':{'sweatshirt','jumper','top','pullover','hoodie'},
}

# Chinese product-name category words mapped to English family terms. The bank
# phrases are English, so a Chinese-only name otherwise matches nothing in the
# score context; these lift the right family words into the context set.
# Order matters: more specific sleepwear / leggings rules precede the loose
# trousers / outerwear fallbacks.
_ZH_CATEGORY=[
    (('睡衣','家居服','睡裙','睡袍'), ('sleepwear','pyjama','pajama','nightwear')),
    (('打底裤','保暖裤','瑜伽裤','紧身裤'), ('leggings','legging','tights','jegging')),
    (('睡裤','暖暖裤'), ('pyjama','pajama','sleepwear','nightwear','lounge')),
    (('长裤','牛仔裤','休闲裤','九分裤','小脚裤','裤'),
     ('trousers','pants','jeans','bottoms','joggers')),
    (('外套','夹克','大衣','风衣','棉服','棉袄','羽绒服','马甲','背心','羽绒'),
     ('jacket','coat','gilet','waistcoat','parka','puffer','outerwear')),
    (('卫衣','帽衫','套头衫'), ('sweatshirt','hoodie','jumper','pullover')),
    (('毛衣','针织衫','开衫'), ('sweater','knitwear','cardigan','pullover')),
    (('连衣裙',), ('dress','dresses')),
    (('衬衫','衬衣'), ('shirt','blouse')),
    (('短裤',), ('shorts','short')),
]


def _zh_category_terms(text):
    blob=str(text or '')
    found=set()
    for keys,terms in _ZH_CATEGORY:
        if any(k in blob for k in keys):
            found.update(terms)
    return found


# Chinese product-name modifier words mapped to English roots that actually occur
# in the bank. This only lifts the scoring context so long, matched phrases
# outrank generic ones; the local composer never writes these words into a
# title/highlight on its own.
_ZH_MODIFIER = [
    (('保暖', '加绒', '加厚', '珊瑚绒', '暖暖', '毛绒', '绒'),
     ('fleece', 'lined', 'warm', 'thick', 'fluffy', 'thermal')),
    (('冬季', '冬天', '冬', '秋'), ('winter', 'autumn', 'thermal', 'warm')),
    (('高腰', '高弹'), ('high', 'waisted', 'waist')),
    (('紧身', '修身', '显瘦', '小脚'), ('tight', 'slim', 'skinny')),
    (('仿牛仔', '牛仔'), ('denim', 'jean', 'jegging', 'jeggings')),
    (('瑜伽', '健身', '运动'), ('yoga', 'gym', 'sport', 'sports', 'running')),
    (('宽松', '休闲', '大码'), ('loose', 'relaxed', 'casual', 'wide', 'plus')),
    (('口袋', '兜'), ('pocket', 'pockets')),
    (('睡裤', '家居', '睡衣', '居家'), ('lounge', 'sleepwear', 'pyjama', 'pajama', 'nightwear')),
    (('九分', '短款', '踝', '七分'), ('capri', 'ankle', 'cropped', 'short')),
    (('防水'), ('waterproof', 'rain')),
    (('拉链'), ('zip', 'zipper')),
    (('连帽', '帽衫'), ('hood', 'hoodie', 'hooded')),
    (('直筒'), ('straight', 'wide')),
    (('工装'), ('cargo')),
    (('印花', '图案', '花纹'), ('print', 'graphic', 'patterned')),
    (('长款', '长袖', '加长'), ('long',)),
    (('轻薄', '薄款', '轻便'), ('lightweight', 'packable')),
    (('羽绒', '鸭绒', '鹅绒'), ('down',)),
    (('绗缝', '衍缝', '夹棉', '棉服'), ('quilted', 'padded')),
    (('皮', '仿皮'), ('leather',)),
]


def _zh_modifier_terms(text):
    blob = str(text or '')
    found = set()
    for keys, terms in _ZH_MODIFIER:
        if any(k in blob for k in keys):
            found.update(terms)
    return found

def _words(value):
    return {x for x in re.findall(r'[a-z0-9]+',normalized(str(value))) if len(x)>1}

def _context(product,evidence=None):
    values=[product.get('category',''),product.get('selected_keyword_category',''),
            product.get('name',''),str(product.get('original_title') or '')]
    hints=product.get('source_title_hints') or []
    values.extend(str(x) for x in hints)
    fields=product.get('attributes') or {}
    values.extend(str(v) for k,v in fields.items() if v and str(k).lower() not in
                  ('colour','color','size','site_locale','原始标题'))
    if evidence:
        values.extend(str(x) for x in (evidence.get('verified_visual_observations') or {}).values())
        values.extend(str(x) for x in (evidence.get('documented_attributes') or {}).values())
    blob=' '.join(values)
    raw=_words(blob)
    expanded=set(raw) | _zh_category_terms(blob) | _zh_modifier_terms(blob)
    for stem,terms in _alias.items():
        if stem in raw or raw&terms:expanded|=terms
    return expanded,raw

def _score(row,context,original,kind):
    phrase=row.get('phrase','')
    words=_words(phrase)
    matched=words & context
    # Do not treat generic "women" alone as a high-confidence match.
    generic={'women','woman','womens','ladies','lady','fashion','style','wear','top'}
    content=words-generic
    score=4*len(content&context)+len(words&original)+1*len(words&context)
    if content and content.issubset(context):score+=7
    if kind=='tail' and 3<=len(words)<=8:score+=2
    if kind=='attribute' and 1<=len(words)<=3:score+=1
    volume=row.get('volume',0)
    try:score+=min(float(volume),10000)/10000
    except (TypeError,ValueError):pass
    return score

def shortlist(banks,product,evidence=None,total=90,wide=False,tail_skew=False):
    """Scans whole category inventory, bounded payload with slot diversity.

    ``tail_skew`` is used only by the v142 short-pair pipeline: its highlight
    keywords need complete longtails/long cores, so the budget is skewed toward
    longtails and multi-word phrases get a floor. The legacy 180–195 title
    pipeline keeps its original core/attribute budget.
    """
    attrs=list(banks.get('attribute') or [])
    cores=list(banks.get('core') or [])
    tails=list(banks.get('longtails') or [])
    context,original=_context(product,evidence)
    total=max(30,int(total))
    if tail_skew:
        core_limit=min(len(cores),max(8,round(total*.20)))
        attr_limit=min(len(attrs),max(12,round(total*.28)))
        core_floor=min(3,len(cores)); tail_floor=min(12,len(tails))
    else:
        core_limit=min(len(cores),max(10,total//4))
        attr_limit=min(len(attrs),max(14,int(total*.50)))
        core_floor=0; tail_floor=0
    tail_limit=max(10,total-core_limit-attr_limit)
    # Allocate vacant core slots back to candidate tails and attributes.
    spare=max(0,total-core_limit-attr_limit-tail_limit)
    tail_limit+=spare
    def _wc(row):
        return len(_words(row.get('phrase','')))
    def rank(rows,kind):
        # Same score: prefer the longer multi-word phrase, then original order.
        return sorted(enumerate(rows),key=lambda ir:(- _score(ir[1],context,original,kind),
                                                      -_wc(ir[1]),ir[0]))
    def _with_long_floor(ranked, limit, long_floor):
        long=[item for _,item in ranked if len(_words(item.get('phrase','')))>=4]
        short=[item for _,item in ranked if len(_words(item.get('phrase','')))<4]
        picked=long[:min(len(long),long_floor)]
        for item in short:
            if len(picked)>=limit:break
            picked.append(item)
        return picked[:limit]
    ranked_cores=rank(cores,'core')
    picked_cores=_with_long_floor(ranked_cores,core_limit,core_floor)
    ranked_attrs=rank(attrs,'attribute')
    # Reserve slots across actual source subcategories, not only global topN.
    # Within each subcategory, prefer multi-word descriptive attributes over
    # one-word generic fillers; the rotation still keeps category diversity.
    buckets={}
    for i,row in ranked_attrs:
        cat=str(row.get('subcategory','') or row.get('kind','attribute'))
        buckets.setdefault(cat,[]).append((i,row))
    for cat in buckets:
        buckets[cat].sort(key=lambda ir:(-_wc(ir[1]),
                                       -_score(ir[1],context,original,'attribute'),ir[0]))
    selected=[];ids=set()
    while len(selected)<min(attr_limit,len(attrs)) and buckets:
        for cat in sorted(list(buckets)):
            if not buckets[cat]:continue
            i,row=buckets[cat].pop(0)
            if i not in ids:
                selected.append(row);ids.add(i)
            if len(selected)>=attr_limit:break
        buckets={k:v for k,v in buckets.items() if v}
    ranked_tails=rank(tails,'tail')
    picked_tails=_with_long_floor(ranked_tails,tail_limit,tail_floor)
    # Every source row is considered by Python, even if not forwarded to AI.
    result={'attribute':selected,'core':picked_cores,'longtails':picked_tails}
    stats={'whole_catalogue':{'attribute':len(attrs),'core':len(cores),'longtails':len(tails)},
           'forwarded':{k:len(v) for k,v in result.items()},
           'budget':total,'has_visual_context':bool(evidence),
           'score_band':{'attribute_top':round(_score(ranked_attrs[0][1],context,original,'attribute'),2) if ranked_attrs else 0,
                         'tail_top':round(_score(ranked_tails[0][1],context,original,'tail'),2) if ranked_tails else 0}}
    return result,stats

@contextmanager
def active_shortlist(selected,prior_visual=None):
    t=_active.set((selected,prior_visual))
    try:yield
    finally:_active.reset(t)

def current():
    return _active.get()
