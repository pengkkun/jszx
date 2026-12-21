"""Keyword normalization, source retention and conservative relevance ranking."""
import re
from collections import Counter

STOP = set('a an and are as at be by for from in into is it its of on or the to with without your my our this that these those'.split())
ATTR = set('cotton linen leather steel wood plastic waterproof soft slim loose oversized lightweight breathable durable long short sleeveless v-neck round neck red blue black white green pink gold silver adjustable foldable portable non slip non-slip'.split())


def tokens(text):
    return re.findall(r"[a-zäöüß0-9]+", str(text).lower())


def normalized(text):
    return ' '.join(tokens(text))


def stem(word):
    """Conservative heuristic, not a full English morphology analyzer."""
    w = word.lower()
    if len(w)>5 and w.endswith('ies'): return w[:-3]+'y'
    if len(w)>5 and w.endswith('ing'): return w[:-3]
    if len(w)>5 and w.endswith('ed'): return w[:-2]
    if len(w)>4 and w.endswith('s') and not w.endswith('ss'): return w[:-1]
    return w


def content_roots(phrase):
    return {stem(w) for w in tokens(phrase) if w not in STOP and len(w)>2}


def classify(phrase, source='', volume=0, declared=''):
    # A source column explicitly labelled core outranks the word-count heuristic.
    if str(declared or '').strip().casefold() in ('core','核心词','核心商品词','核心关键词'):
        return 'core'
    src = (source+' '+declared).lower()
    if '下拉' in src or 'suggest' in src or 'autocomplete' in src: return 'amazon_suggest'
    if '热搜' in src or 'hot' in src or 'trend' in src or 'search volume' in src: return 'hot'
    if '属性' in src or 'attribute' in src: return 'attribute'
    if '长尾' in src or 'longtail' in src or 'long_tail' in src: return 'longtail'
    ts=tokens(phrase)
    if len(ts)>=3: return 'longtail'
    if len(ts)<=2 and ts and all(t in ATTR for t in ts): return 'attribute'
    return 'other'


def make_keyword(phrase, source, volume=0, declared=''):
    phrase=' '.join(str(phrase).strip().split())
    norm=normalized(phrase)
    raw_vol=str(volume or '0').replace(',','').replace(' ','')
    volume=int(float(raw_vol)) if raw_vol.replace('.','',1).isdigit() else 0
    kind=classify(phrase,source,volume,declared)
    # Priority is based on keyword type, never a fabricated/missing search volume.
    priority = {'longtail':12,'core':10,'amazon_suggest':9,'attribute':6,
                'hot':5,'traffic':5,'other':4}.get(kind,4)
    return {'phrase':phrase,'normalized':norm,'kind':kind,'sources':[source],
            'volume':volume,'priority':round(priority,2)}


def product_context(product):
    attr=product.get('attributes',{})
    values=[product.get('name',''),product.get('brand',''),product.get('category',''),
            product.get('description','')]
    values.extend(str(v) for k,v in attr.items() if v is not None and not str(k).startswith(('视觉待确认_','原')) and str(k).lower()!='parentage')
    return ' '.join(values)


FAMILY = { 'dress','shirt','pant','jean','skirt','jacket','sweater','shoe','sandal','boot','sock','hat','bag','coat','hoodie' }

def rank_keywords(product, keyword_rows):
    """Require real lexical evidence. Do not assign unrelated phrases just to fill slots."""
    ctx=tokens(product_context(product))
    if not ctx:
        return []
    context=set(ctx)-STOP
    counts=Counter(ctx)
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    if locale=='de_DE':
        from .locales import roots as multilingual_roots
        context_roots=multilingual_roots(' '.join(context),locale)
    else:context_roots={stem(x) for x in context}
    item_families=context_roots & FAMILY
    result=[]
    for k in keyword_rows:
        ts=[t for t in tokens(k['phrase']) if t not in STOP]
        if not ts: continue
        phrase_families={stem(t) for t in ts} & FAMILY
        if item_families and phrase_families and (phrase_families-item_families):
            continue  # contradictory product type in the keyword
        if locale=='de_DE':
            matched=[t for t in ts if multilingual_roots(t,locale)&context_roots]
        else:
            matched=[t for t in ts if t in context or stem(t) in context_roots]
        overlap=len(matched)/len(ts)
        # Require at least one substantive matching word plus enough phrase overlap.
        if not matched or overlap < 0.35: continue
        specificity=0.3 if len(ts)>=3 else 0
        repeated=sum(counts[t] for t in matched)*0.02
        score=(overlap*65)+specificity*10+min(12,float(k.get('priority',0))*0.4)+min(5,repeated)
        result.append(dict(k,relevance=round(score,2)))
    return sorted(result,key=lambda k:(-k['relevance'],-len(tokens(k['phrase']))))


def assign_keywords(product, keyword_rows, bullet_count=5):
    ranked=rank_keywords(product,keyword_rows)
    longtails=[x for x in ranked if len(tokens(x['phrase']))>=3 and x['kind'] in ('longtail','amazon_suggest','hot','traffic','other')]
    # Dedup by normalized phrase and give distinct phrases to each slot.
    seen=set(); chosen=[]
    for k in longtails:
        if k['normalized'] not in seen:
            seen.add(k['normalized']); chosen.append(k)
        if len(chosen)>=1+bullet_count: break
    attributes=[k for k in ranked if k['kind']=='attribute'][:8]
    return {'title':chosen[0] if chosen else None,
            'bullets':chosen[1:1+bullet_count],
            'attributes':attributes,'ranked':ranked[:30],
            'missing':max(0,1+bullet_count-len(chosen))}
