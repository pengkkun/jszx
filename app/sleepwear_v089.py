"""v0.8.9 UK women's pyjamas: evidence-first, flexible keyword coverage.

New independent category route. Old UK sweatshirt generation is unchanged.
Real image analysis requires a user-configured vision-capable provider; a pasted
product image URL is only a locator, never treated as observed visual evidence.
"""
from __future__ import annotations
import hashlib
import json
import re
import random
from itertools import combinations
from pathlib import Path
from .llm import chat, extract_json, AIError, _image_content
from .policy_v080 import violating_brands
from .category_profiles_v088 import resolve_profile
from .store import app_dir
from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW, length_issues
from .longtail_rank_v093 import phrase_quality, pair_quality, _features
from .holiday_theme_v095 import holiday_signal, holiday_of_phrase
from .product_theme_v098 import theme_signal, themes_in
from .category_semantics_v098 import category_match, duplicate_product_intent
from .sleepwear_semantics_v096 import (two_piece_verified,is_two_piece_term,sourced_aliases,title_repetition_issues,category_family,full_set_core)

CATEGORY='UK女士睡衣'
VERSION='v099_uk_womens_pyjamas_task54_image_detail_rescue'
LEGACY_VERSIONS={'v089_uk_womens_pyjamas_evidence_flexible', 'v090_uk_womens_pyjamas_evidence_flexible', 'v091_uk_womens_pyjamas_evidence_flexible', 'v093_uk_womens_pyjamas_global_length', 'v094_uk_womens_pyjamas_strict_cycle', 'v095_uk_womens_pyjamas_holiday_random_verified_cycle', 'v096_uk_womens_pyjamas_semantic_dual_priority', 'v097_uk_womens_pyjamas_fact_anchored_revision', 'v098_uk_womens_pyjamas_semantic_theme_recovery', VERSION}
DATA_ROOT=Path(__file__).resolve().parent.parent/'data'/'uk_pyjamas'
BANK_OVERRIDE=app_dir()/'uk_pyjamas_keyword_bank.json'
_PROFILE=resolve_profile('uk_womens_pyjamas')
SOFT_MIN=TITLE_MIN
SOFT_MAX=TITLE_MAX
SAFE_MAX=TITLE_MAX  # Unified app-wide authoring standard, not a live platform claim.


def load_bank():
    file=BANK_OVERRIDE if BANK_OVERRIDE.is_file() else DATA_ROOT/'keyword_bank.json'
    raw=json.loads(file.read_text(encoding='utf-8'))
    return [item for item in raw if isinstance(item,dict) and item.get('phrase') and item.get('sources')]


def store_custom_bank(rows):
    if not rows:raise ValueError('新睡衣词库没有可用词条')
    tmp=BANK_OVERRIDE.with_suffix('.tmp')
    tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=1),encoding='utf-8')
    tmp.replace(BANK_OVERRIDE)


# Keep the historical keyword-import contract unchanged. Runtime safety
# additionally rejects spaced night-gown names and unrelated outfit types.
BLOCKED_CATEGORY=re.compile(r'(?i)\b(?:nightdress(?:es)?|nightgown(?:s)?|nightie(?:s)?|negligees?|lingerie|robe(?:s)?|dressing gown(?:s)?|track\s?suit(?:s)?|bridal|bridesmaid|maternity|nursing|mens pyjamas|nightshirt(?:s)?|bodysuit(?:s)?)\b')
BLOCKED_CATEGORY_RUNTIME=re.compile(r'(?i)\b(?:night[ -]?dress(?:es)?|night[ -]?gown(?:s)?|bride(?:s|groom)?|night[ -]?shirt(?:s)?|(?:pyjama|pajama)[ -]?dress(?:es)?|jumper(?:s)?)\b')

FABRIC=re.compile(r'(?i)\b(?:pure\s+)?(?:silk|cotton|fleece|wool|polyester|satin|modal|viscose|flannel|bamboo)\b')
SIZES=re.compile(r'(?i)\b(?:plus[ -]?size|petite|tall(?:[ -]?size)?|(?:xx?s|[2-9]xl|xsmall|xlarge)|(?:[2-9])xl|size[ -]?(?:\d{1,2}|small|medium|large|xl)|elderly)\b')
PACK=re.compile(r'(?i)\b(?:[2-9]\s*pack|pack\s*of\s*[2-9])\b')
COUNT_2=re.compile(r'(?i)\b(?:two\s+piece|2\s*piece|pyjama\s+set|pjs?\s+set|sets?)\b')
SET_CLAIM=re.compile(r'(?i)\b(?:pyjamas?|pajamas?|pijamas?|pjs?|sleepwear|nightwear|lounge\s*wear|loungewear)\s+sets?\b|\bsets?\s+(?:for\s+)?women\b')
KNOWN_COLOURS={'red','pink','blue','green','black','white','grey','gray','purple','yellow','navy','beige','cream','burgundy','brown'}
STRICT_VISUAL={'long sleeve':'sleeves','short sleeve':'sleeves','button':'closure','pockets':'pockets',
               'floral':'pattern','checked':'pattern','check':'pattern','plaid':'pattern',
               'christmas':'pattern','striped':'pattern','stripes':'pattern','polka dot':'pattern',
               'leopard':'pattern','animal print':'pattern','heart print':'pattern',
               'cartoon':'pattern','star print':'pattern'}
# Terms describing unseen styling are not validated by mere occurrence in the old title/word bank.
FIT_WORDS=re.compile(r'(?i)\b(?:oversized|loose\s+fit|slim\s+fit|relaxed\s+fit)\b')
NECK_WORDS=re.compile(r'(?i)\b(?:v[- ]?neck|round[- ]?neck|crew[- ]?neck|collared|lapel(?:s)?)\b')
MULTI_PERSON_RISK=re.compile(r'(?i)\b(?:family|couples?|children|kids?|baby|babies|parent[- ]?child|mother[- ]?daughter|father[- ]?son)\b')
BANNED_UNVERIFIED=re.compile(r'(?i)\b(?:breathable|hypoallergenic|organic|antibacterial|moisture[- ]?wicking|cashmere|luxury\s+silk|silky|super\s+soft|ultra\s+soft|naughty|open[ -]?back)\b')

def _verified_flag(value):
    return value is True or (isinstance(value,str) and value.strip().casefold() in ('yes','true','verified','1'))

def _supported_style(term,vision):
    lower=term.casefold()
    if FIT_WORDS.search(lower):
        fit=vision.get('fit',{}).get('value','').casefold()
        from .title_policy_v133 import positive_text
        fit=positive_text(fit)
        if not fit:return False
        if re.search(r'\bslim[ -]+fit\b',lower) and not re.search(r'\b(?:slim|fitted|close fitting)\b',fit):return False
        if re.search(r'\b(?:loose[ -]+fit|relaxed[ -]+fit|oversized)\b',lower) and not re.search(r'\b(?:loose|relaxed|oversized|roomy|wide fitting)\b',fit):return False
    if NECK_WORDS.search(lower):
        neckline=vision.get('neckline',{}).get('value','').casefold()
        from .title_policy_v133 import positive_text
        neckline=positive_text(neckline)
        if not neckline:return False
        if ('v-neck' in lower or 'v neck' in lower) and not re.search(r'\bv[- ]?(?:neck|shaped)\b',neckline):return False
        if ('collared' in lower or 'lapel' in lower) and not any(w in neckline for w in ('collar','lapel')):return False
        if any(w in lower for w in ('round neck','round-neck','crew neck','crew-neck')) and not any(w in neckline for w in ('round','crew')):return False
    return True



def _text(x):return ' '.join(str(x or '').split())


def _normalized(x):return re.sub(r'[^a-z0-9]+',' ',_text(x).casefold()).strip()


def manual_override_valid(draft):
    """Persisted override applies only to the exact stored title, not an edited one."""
    assigned=draft.get('assigned') or {}
    human=assigned.get('human_review') or {}
    title=_text(draft.get('title'))
    basic=bool(draft.get('approved') and title and human.get('approved') is True
                and human.get('source')=='manual_override'
                and human.get('title_sha256')==hashlib.sha256(title.encode('utf8')).hexdigest())
    if not basic:return False
    from .pair_contract import is_pair, errors
    if is_pair(assigned):
        return not errors(title, draft.get('bullets'), assigned)
    # A human content override cannot waive the universal structural contract.
    from .universal_title_contract import validate_universal_title
    return not validate_universal_title(title,assigned)


def _evidence(facts):
    if not isinstance(facts,dict):return {}
    accepted={}
    for k,v in facts.items():
        if isinstance(v,dict):
            value=_text(v.get('value'))
            confidence=_text(v.get('confidence')).lower()
            observation=_text(v.get('evidence'))
            if value and confidence in ('high','observed','documented') and observation:
                accepted[k]={'value':value,'source':observation}
    return accepted


def _matches_value(term,key,visual):
    from .title_policy_v133 import positive_text
    val=positive_text(visual.get(key,{}).get('value',''))
    if not val:return False
    low=term.casefold()
    if key=='sleeves':return ('long' in val if 'long' in low else 'short' in val)
    if key=='pockets':return val in ('yes','visible','true','two','one') or ('pocket' in val and not any(w in val for w in ('no pocket','without pocket','not visible')))
    if key=='closure':return 'button' in val
    if key=='pattern':
        if 'strip' in low:return 'strip' in val
        if 'polka' in low:return 'dot' in val or 'polka' in val
        if 'leopard' in low:return 'leopard' in val
        if 'animal print' in low:return 'animal' in val
        if 'heart print' in low:return 'heart' in val
        if 'star print' in low:return 'star' in val
        if 'cartoon' in low:return 'cartoon' in val
        if 'christmas' in low:
            theme_value=visual.get('theme',{}).get('value','').casefold()
            return ('christmas' in val or 'xmas' in val or 'santa' in val or 'reindeer' in val or 'christmas' in theme_value)
        if low in ('checked','check','plaid'):return any(x in val for x in ('check','plaid','tartan','gingham'))
        if low=='floral':return any(x in val for x in ('floral','flower'))
        return low in val
    return low in val



def _season_suitable(phrase, vision, documented):
    """Ordinary seasonal styling is not a thermal-performance assertion."""
    from .title_policy_v133 import positive_text
    text=str(phrase).casefold()
    if _verified_flag(documented.get('season_verified')):return True
    if re.search(r'\b(?:thermal|warm|warmer|warmth|heated|insulated)\b',text):return False
    sleeves=positive_text(vision.get('sleeves',{}).get('value',''))
    bottoms=positive_text(vision.get('bottoms',{}).get('value',''))
    surface=' '.join(positive_text(vision.get(k,{}).get('value','')) for k in ('texture','surface','material_appearance'))
    if re.search(r'\bwinter\b',text) and not (('long' in sleeves and re.search(r'long|full length|trousers|pants',bottoms)) or re.search(r'fluffy|plush|fleece|thick',surface)):return False
    if re.search(r'\bsummer\b',text) and not re.search(r'short|sleeveless',sleeves+' '+bottoms):return False
    return True

# Named motifs require an actual pattern/motif observation, not a generic
# print flag or the old seller title. Style words such as casual/cute do not.
_MOTIFS={
    'cat':r'\b(?:cats?|kittens?|feline)\b', 'dog':r'\b(?:dogs?|pupp(?:y|ies)|canine)\b',
    'bear':r'\b(?:bears?|teddy bear)\b', 'rabbit':r'\b(?:rabbits?|bunn(?:y|ies))\b',
    'heart':r'\bhearts?\b', 'star':r'\bstars?\b', 'bow':r'\bbows?\b',
    'feather':r'\bfeathers?\b', 'leopard':r'\bleopard\b',
}
def _motif_issues(phrase,vision):
    from .title_policy_v133 import positive_text
    observed=' '.join(positive_text(vision.get(k,{}).get('value','')) for k in ('pattern','theme','motif','print','graphic'))
    return [name for name,pattern in _MOTIFS.items() if re.search(pattern,phrase,re.I) and not re.search(pattern,observed,re.I)]

def _phrase_suitable(phrase,vision,documented):
    term=_text(phrase);lower=term.lower()
    if _motif_issues(lower,vision):return False
    if len(re.findall(r'\b(?:trousers|pants|bottoms)\b',lower))>1:return False
    if re.search(r"(?i)\b(?:men(?:['’]s|s)?|man(?:['’]s|s)?|male|boys?|girls?)\b",term):return False
    if BLOCKED_CATEGORY.search(lower) or BLOCKED_CATEGORY_RUNTIME.search(lower) or violating_brands(term):return False
    if not category_match('pyjamas',term):return False
    # A single photo of one women's pyjama product cannot prove a family/couple
    # bundle even if the phrase is popular at Christmas.
    if MULTI_PERSON_RISK.search(lower) and not _verified_flag(documented.get('family_bundle_verified')):return False
    for m in FABRIC.finditer(lower):
        declared=_text(documented.get('material'))
        if not declared or m.group().casefold() not in declared.casefold():return False
    if SIZES.search(lower) and not _verified_flag(documented.get('size_range_verified')):return False
    if PACK.search(lower) and not _verified_flag(documented.get('pack_quantity_verified')):return False
    for colour in set(re.findall(r'[a-z]+',lower)) & KNOWN_COLOURS:
        if colour not in vision.get('colour',{}).get('value','').casefold():return False
    themes=themes_in(term)
    if themes and not themes.issubset(set(theme_signal(vision)['verified'])):return False
    if not _season_suitable(lower,vision,documented):return False
    for feature,key in STRICT_VISUAL.items():
        if feature in lower and not _matches_value(feature,key,vision):return False
    # Verify visible bottom length / outfit type. Do not describe pictured
    # trousers as shorts, or a short set as long trousers, even if the bank has it.
    bottoms=vision.get('bottoms',{}).get('value','').casefold()
    if re.search(r'(?i)\b(?:shorts|short pants|short bottoms|short[- ](?:pyjamas?|pajamas?|pjs?))\b',lower):
        if not any(k in bottoms for k in ('shorts','short trousers','short pants')):return False
    if re.search(r'(?i)\b(?:long trousers|full length pants|wide leg trousers)\b',lower):
        if not any(k in bottoms for k in ('long','full length','wide','trousers','pants')):return False
    if is_two_piece_term(lower) and not two_piece_verified(vision):return False
    if SET_CLAIM.search(lower) and not (
        two_piece_verified(vision) or
        vision.get('is_pyjamas_set',{}).get('value','').casefold() in ('yes','true','two piece')):
        return False
    if BANNED_UNVERIFIED.search(lower):return False
    if re.search(r'(?i)\b(?:fluffy|fleecy|fuzzy)\b',lower):
        texture=' '.join(vision.get(x,{}).get('value','') for x in ('texture','surface','material_appearance')).casefold()
        if not any(word in texture for word in ('fluffy','fleecy','fuzzy','plush')):return False
    if not _supported_style(term,vision):return False
    # User v0.9.5: broad matching is acceptable, but unsupported concrete
    # cut/garment features must never be invented as SEO filler.
    asserted=_features(term) - {'print'}
    from .title_policy_v133 import positive_text
    observed=set().union(*(_features(positive_text(v['value'])) for v in vision.values() if isinstance(v,dict))) if vision else set()
    if asserted-observed:return False
    return True


def select_keywords(vision,bank,documented=None,limit=500):
    """Soft retrieval: bank enriches SEO, not a universal word-for-word whitelist."""
    documented=documented or {}
    keys=' '.join(x['value'] for x in vision.values()).casefold()
    tokens=set(re.findall(r'[a-z]{3,}',keys))
    choices=[]
    for item in bank:
        phrase=_text(item['phrase'])
        if not _phrase_suitable(phrase,vision,documented):continue
        if item.get('role')=='hot': continue   # ranking inspiration, not authoritative evidence
        # A bare trouser/top or a second audience+product combination is not
        # automatically a core name for a complete pyjama set.
        if item.get('role')=='core' and not full_set_core(phrase):continue
        if item.get('role')=='attribute':
            if category_family(phrase) in ('pyjamas','loungewear','nightwear'):continue
            # A product noun or a list of equivalent nouns is not a property.
            if re.fullmatch(r'(?i)(?:(?:women|womens|ladies|trousers|pants|bottoms|tops|set|sets|and|for|with)\s*)+',phrase):continue
        words=set(re.findall('[a-z]{3,}',phrase.casefold()))
        score=8 if item.get('role')=='core' else 1
        score+=len(words & tokens)*3
        score+=max(0,5-len(phrase)//18)
        if item.get('conditional'):score-=2
        if any(x in words for x in ('nightwear','lounge','loungewear')):score-=1
        choices.append((score,item))
    choices.sort(key=lambda x:(-x[0],len(x[1]['phrase'])))
    # Reserve verified core/attribute supply before applying the tail ranking cap.
    direct=[item for _,item in choices if item.get('role') in ('core','attribute')]
    return direct+[item for _,item in choices if item.get('role') not in ('core','attribute')][:max(0,limit-len(direct))]



def rank_sleepwear_tail_pairs(vision,bank,documented=None,limit=64,original_titles=(),rng=None):
    """Randomise among eligible *verified* pairs, holiday tails first when pictured.

    Original seller titles affect ranking only, never authorise a claim alone.
    Evaluate the whole eligible longtail bank instead of stopping at the first
    generic pair. Preserve bank source and selection trace for reproducibility.
    """
    from .title_rules_v095 import fragment_collision
    rng=rng or random.Random()
    documented=documented or {}
    # Never use a low-confidence model guess as visual support. Direct callers
    # can pass raw model facts; generation passes _evidence()-filtered facts.
    vision={k:v for k,v in (vision or {}).items() if isinstance(v,dict) and (
        not v.get('confidence') or str(v.get('confidence')).strip().casefold() in ('high','verified','observed','documented'))}
    if not vision and not documented:
        return [],{'compatible_longtails_scanned':0,'pair_pool_scored':0,'holiday_signal':holiday_signal({},original_titles),
                    'reason':'no high confidence image evidence'}
    signal=theme_signal(vision,original_titles)
    verified=set(signal['verified']);corroborated=set(signal['corroborated'])
    verified_two_piece=two_piece_verified(vision)
    observed={k:v.get('value','') for k,v in (vision or {}).items() if isinstance(v,dict)}
    evidence={'product_type':CATEGORY,'verified_visual_observations':observed,
              'documented_attributes':documented,'locale':'en_GB'}
    title_features=set().union(*(_features(t) for t in original_titles)) if original_titles else set()
    evidence_features=set().union(*(_features(t) for t in observed.values())) if observed else set()
    trusted_title_features=title_features & evidence_features
    generic={'womens','women','ladies','woman','for','with','the','and','pjs','pajamas','pajama','pyjamas','pyjama','set','sets','nightwear','sleepwear','uk'}
    # Only a mild lexical preference. Seller titles do NOT corroborate material,
    # size, season or style claims that failed the image/document gate.
    hint_words={w for hint in original_titles for w in re.findall(r'[a-z]{3,}',hint.casefold())}-generic
    candidates=[];seen=set()
    for row in bank or []:
        if row.get('role')!='longtail':continue
        phrase=_text(row.get('phrase'))
        n=_normalized(phrase)
        if not n or n in seen or len(phrase)>72:continue
        seen.add(n)
        if not _phrase_suitable(phrase,vision,documented):continue
        q=phrase_quality(phrase,evidence)
        themes=themes_in(phrase)
        supported=themes&verified
        # Festival theme is a *ranking preference*, not an asserted property.
        holiday_boost=46*len(supported&corroborated)+30*len(supported-corroborated)
        title_boost=5*len(_features(phrase)&trusted_title_features)
        lexical_title_boost=min(5,len(set(re.findall(r'[a-z]{3,}',phrase.casefold()))&hint_words))*1.1
        score=q['score']+holiday_boost+title_boost+lexical_title_boost
        two_piece=bool(verified_two_piece and is_two_piece_term(phrase))
        if two_piece:score+=85
        candidates.append({'row':row,'phrase':phrase,'score':score,
                           'themes':supported,'two_piece':two_piece,'facts':q['supported'],'quality':q})
    candidates.sort(key=lambda r:(-r['score'],_normalized(r['phrase'])))
    # Keep diverse evidence signatures; generic phrases must not exhaust pool.
    shortlist=[];per_sig={}
    for item in candidates:
        sig=(tuple(item['facts']),tuple(sorted(item['themes'])),len(item['phrase'])//8)
        if per_sig.get(sig,0)>=20:continue
        per_sig[sig]=per_sig.get(sig,0)+1
        shortlist.append(item)
        if len(shortlist)>=300:break
    pool=[]
    for a,b in combinations(shortlist,2):
        if fragment_collision(a['phrase'],b['phrase']):continue
        pair=[a['phrase'],b['phrase']]
        if len(' '.join(pair))>MOBILE_WINDOW:continue
        qa,qb=a['quality'],b['quality']
        if qa.get('unsupported') or qb.get('unsupported'):continue
        unique=set(qa['supported'])|set(qb['supported']);shared=set(qa['supported'])&set(qb['supported'])
        common=set(qa['feature_terms'])&set(qb['feature_terms'])
        qs=qa['score']+qb['score']+9*len(unique)-12*len(shared)-5*len(common)
        if qa['supported'] and qb['supported']:qs+=10
        if not unique:qs-=20
        q={'score':qs,'supported':sorted(unique)}
        is_holiday=bool((a['themes']|b['themes'])&verified)
        is_two_piece=bool(a['two_piece'] or b['two_piece'])
        if a['themes']&verified and not b['themes']&verified:ordered=(a,b)
        elif b['themes']&verified and not a['themes']&verified:ordered=(b,a)
        elif a['two_piece'] and not b['two_piece']:ordered=(a,b)
        elif b['two_piece'] and not a['two_piece']:ordered=(b,a)
        else:ordered=(a,b) if rng.randrange(2) else (b,a)
        from .source_tail_v132 import has_gender
        if not has_gender(ordered[0]['phrase']) and has_gender(ordered[1]['phrase']):ordered=ordered[::-1]
        if not has_gender(ordered[0]['phrase']):continue
        score=q['score']+sum(x['score'] for x in (a,b))*.40+(90 if is_holiday else 0)+(115 if is_two_piece else 0)
        priority=int(is_holiday)+int(is_two_piece)
        pool.append({'phrases':[ordered[0]['phrase'],ordered[1]['phrase']],
                     'score':score,'matched_photo_facts':q['supported'],
                     'holiday_prioritised':is_holiday,'two_piece_prioritised':is_two_piece,
                     'priority_tier':priority,'source_rows':[ordered[0]['row'],ordered[1]['row']]})
    pool.sort(key=lambda x:(-x['priority_tier'],-x['score']))
    # Two-piece + holiday are co-equal first-level signals. Where both are
    # visually verified, try pairs that cover BOTH before any one-signal pair.
    # The category bank is exhausted and ranked, not accepted at its first row.
    tiers={2:[],1:[],0:[]}
    for row in pool:tiers[row['priority_tier']].append(row)
    def mix(items,max_count):
        if not items:return []
        chosen=[];position=0
        while position<len(items) and len(chosen)<max_count:
            top=items[position]['score'];group=[]
            while position<len(items) and items[position]['score']>=top-10:
                group.append(items[position]);position+=1
            rng.shuffle(group)
            chosen.extend(group)
        return chosen[:max_count]
    result=[]
    for level in (2,1,0):
        if len(result)>=limit:break
        result.extend(mix(tiers[level],limit-len(result)))
    audit={'compatible_longtails_scanned':len(candidates),'pair_pool_scored':len(pool),
           'eligible_festival_pairs':sum(p['holiday_prioritised'] for p in pool),
           'eligible_two_piece_pairs':sum(p['two_piece_prioritised'] for p in pool),
           'eligible_both_pairs':len(tiers[2]),'two_piece_verified':verified_two_piece,
           'holiday_signal':holiday_signal(vision,original_titles), 'product_theme_signal':signal,
           'original_title_guides_ranking':True,
           'randomised_eligible_pair_sampling':True,
           'paired_examples':[{'phrases':x['phrases'],'score':round(x['score'],2),
                               'holiday_prioritised':x['holiday_prioritised'],
                               'two_piece_prioritised':x['two_piece_prioritised']}
                              for x in result[:5]]}
    return result,audit


def validate_pyjamas_title(title,assigned=None):
    """Unified title length and separately verified product facts are mandatory.

    A single unconfirmed fact is never silently counted as verified visual fact.
    """
    title=_text(title);assigned=assigned or {};vision=_evidence(assigned.get('vision_facts'))
    documented=assigned.get('documented_facts') or {}
    errors=[];warnings=[]
    if not title:return ['错误：大标题为空']
    if assigned.get('v098_category_review_required'):
        errors.append('错误：图片仅证实宽泛家居服，尚未证实睡衣，需人工核实商品类目')
    errors.extend(length_issues(title))
    if re.search(r'[,;，；|.!?：:、]', title):
        errors.append('错误：标题只允许以空格连接，不得插入逗号、连字符或句子标点')
    errors.extend('错误：'+msg for msg in title_repetition_issues(title))
    if assigned.get('writer_rule_version') in (VERSION,'v097_uk_womens_pyjamas_fact_anchored_revision','v096_uk_womens_pyjamas_semantic_dual_priority'):
        if assigned.get('v097_fact_plan'):
            from .sleepwear_fact_copy_v097 import validate_fact_plan
            errors.extend(validate_fact_plan(title,assigned))
        else:
            from .title_rules_v095 import compose
            pair=assigned.get('v095_selected_primary_tails') or []
            groups=assigned.get('v095_slot_groups') or []
            saved_bank=assigned.get('v095_bank_snapshot') or []
            if saved_bank:
                reconstructed,issues=compose(pair,groups,saved_bank,
                    {'verified_visual_observations':{k:v.get('value','') for k,v in vision.items()},
                     'documented_attributes':documented},
                    tail_separator=assigned.get('v098_tail_separator',' '))
                errors.extend('错误：'+x for x in issues)
                if reconstructed!=title:errors.append('错误：标题与锁定词槽结构不一致')
            else:
                errors.append('错误：新版标题缺少词库来源快照，不能验证词槽')

    if BLOCKED_CATEGORY.search(title):errors.append('错误：标题混入睡裙、内衣、运动服等其他商品类目')
    if violating_brands(title):errors.append('错误：出现品牌黑名单或未获授权的商标词，需要人工核实')
    if not re.search(r'(?i)\b(?:pyjamas?|pajamas?|pjs|nightwear|sleepwear|loungewear|lounge\s*wear)\b',title):
        errors.append('错误：标题缺少睡衣核心商品名')
    if FABRIC.search(title) and not _phrase_suitable(title,vision,documented):
        errors.append('错误：棉、丝、缎等材质缺少可信商品成分证明')
    if SIZES.search(title) and not _verified_flag(documented.get('size_range_verified')):
        errors.append('错误：大码或具体尺码未按SKU尺码范围证实')
    if PACK.search(title) and not _verified_flag(documented.get('pack_quantity_verified')):
        errors.append('错误：2 Pack等包装数量无法由两件套直接推出')
    if is_two_piece_term(title) and not two_piece_verified(vision):
        errors.append('错误：两件套未获得可靠主图证据')
    if SET_CLAIM.search(title) and not (
        two_piece_verified(vision) or
        vision.get('is_pyjamas_set',{}).get('value','').casefold() in ('yes','true','two piece')):
        errors.append('错误：睡衣套装 Set/Sets 没有主图证据，不可凭原标题认定')
    colours=vision.get('colour',{}).get('value','').casefold()
    if assigned.get('variant_colour_scope')=='unverified' and set(re.findall(r'[a-z]+',title.casefold())) & KNOWN_COLOURS:
        errors.append('错误：主体存在多款不同主图，尚未核实全部颜色变体，不允许在共用标题中指定颜色')
    for word in set(re.findall(r'[a-z]+',title.casefold())) & KNOWN_COLOURS:
        if word not in colours:
            errors.append(f'错误：颜色 {word} 未经代表主图核实（可能只适用某一颜色变体）')
    if _motif_issues(title,vision):errors.append('错误：具体印花主题缺少图案证据：'+','.join(_motif_issues(title,vision)))
    # Verify actual individual terms, not the complete title as if it were one source phrase.
    if assigned.get('v095_slot_groups') and assigned.get('v095_selected_primary_tails'):
        slot_terms=list(assigned['v095_selected_primary_tails'])+[t for g in assigned['v095_slot_groups'] for t in list(g.get('attributes') or [])+[g.get('keyword','')]]
        for term in slot_terms:
            if not _phrase_suitable(term,vision,documented):errors.append('错误：实际词槽未通过睡衣事实审核：'+term)
    mentioned_themes=themes_in(title)
    verified_themes=set(theme_signal(vision)['verified'])
    if mentioned_themes-verified_themes:
        errors.append('错误：节日、运动或国家旗帜主题缺少图片证据：'+','.join(sorted(mentioned_themes-verified_themes)))
    for token,key in STRICT_VISUAL.items():
        if token in title.lower() and not _matches_value(token,key,vision):
            errors.append(f'错误：{token.title() if token == "christmas" else token} 特征缺少可追溯主图依据')
    if not _supported_style(title,vision):errors.append('错误：领口或版型描述缺少可信主图依据')
    if BANNED_UNVERIFIED.search(title):errors.append('错误：未经核实的功效、成分或主观夸张描述')
    if not _season_suitable(title,vision,documented):
        errors.append('错误：季节或保暖性能未经可信字段核实')
    lower=_normalized(title);words=lower.split()
    for n in (3,4):
        triples=[' '.join(words[i:i+n]) for i in range(len(words)-n+1)]
        if len(triples)!=len(set(triples)):
            warnings.append('提醒：存在重复的标题词组，可适当精简')
            break
    from .universal_title_contract import validate_universal_title
    errors.extend(validate_universal_title(title,assigned))
    return list(dict.fromkeys(errors+warnings))


def _vision_prompt():
    from .title_policy_v133 import prompt_for
    return '''Describe the *actual photographed garment* without assuming it is pyjamas. JSON object only:
{"is_sleepwear":{"value":"yes/no/uncertain","confidence":"high/uncertain","evidence":"..."},
"is_pyjamas_set":{"value":"yes/no/uncertain","confidence":"high/uncertain","evidence":"..."},
"visible_garments":{"value":"top and trousers / top and shorts / top only / other / unclear","confidence":"...","evidence":"..."},
"piece_count":{"value":"two pieces: top and trousers / two pieces: top and shorts / one garment / unclear","confidence":"...","evidence":"..."},
"is_loungewear":{"value":"yes/no/uncertain","confidence":"high/uncertain","evidence":"..."},
"is_tracksuit":{"value":"yes/no/uncertain","confidence":"high/uncertain","evidence":"..."},
"sleeves":{...},"bottoms":{...},"bottom_cuffs":{...},"closure":{...},"neckline":{...},"pockets":{...},
"pattern":{...},"theme":{...},"motif":{...},"colour":{...},"fit":{...},"waistband":{...},"drawstring":{...},"texture":{...},"surface":{...},"hem":{...},"cuffs":{...}}.
Do not equate a single garment with a TWO-PIECE set. A coordinated top + bottom visibly shown together =>
report TWO pieces in piece_count and name BOTH in visible_garments. A pair can be photographed separately.
Distinguish sleepwear vs robes, dresses, tracksuits. If you see sleepwear but cannot verify two pieces,
report is_sleepwear yes, is_pyjamas_set uncertain, piece_count unclear; do NOT call it two pieces.
Each high-confidence field must explain literal pixels in its evidence. Missing details => uncertain.
Describe theme, holiday, sport, flag or tournament ONLY when the garment itself visibly carries that print/graphic; record sport/event/flag as extra high-confidence JSON fields. Plain colours, the background or the marketplace country are never proof of national flags or events. A pyjama item is a type of loungewear, but a loungewear item is NOT automatically pyjamas; do not label a tracksuit as pyjamas solely from the seller title.
Do not infer textile content, sizes, warmth, comfort, pack quantity, branding, or variant-wide colours.
Seller's title is NOT shown: image observations must be independent.''' + prompt_for('sleepwear')


def _classify_sleepwear_photo(visual):
    """Do not reject confirmed sleepwear solely because two pieces are unclear."""
    val=lambda k:str(visual.get(k,{}).get('value','')).strip().casefold()
    yes={'yes','true','pyjamas','pajamas','sleepwear','two piece'}
    if val('is_sleepwear') in yes or val('is_pyjamas_set') in yes:return True
    if val('is_sleepwear') in ('no','false') and val('is_pyjamas_set') in ('no','false'):return False
    # Visible top-and-bottom alone does not prove sleepwear; requires a positive
    # explicit sleepwear observation to avoid misclassifying loungewear/track suit.
    return False


def _compatible_lounge_pending(visual,original_title):
    # The reverse inference (loungewear => pyjamas) is forbidden. This returns
    # only a *draft/review* permission, never automatic sleepwear confirmation.
    if not re.search(r'(?i)\b(?:pyjamas?|pajamas?|pjs?)\b',str(original_title or '')):
        return False
    good={'yes','true','loungewear','lounge wear','lounge set','homewear'}
    field=visual.get('is_loungewear') or visual.get('garment_type') or {}
    val=str(field.get('value','')).casefold().strip() if isinstance(field,dict) else ''
    if val not in good:return False
    for key in ('is_sleepwear','is_pyjamas_set','is_tracksuit'):
        e=visual.get(key) or {}
        v=str(e.get('value','')).casefold().strip() if isinstance(e,dict) else ''
        if key=='is_tracksuit' and v in ('yes','true'):return False
        if key in ('is_sleepwear','is_pyjamas_set') and v in ('no','false'):return False
    return True


def generate_pyjamas_listing(config,product,bank=None,existing=None):
    selected_category=str(product.get('selected_keyword_category') or '').strip()
    source_category=str(product.get('category') or '').upper()
    if selected_category != CATEGORY and source_category not in ('PAJAMAS','PYJAMAS','SLEEPWEAR'):
        raise ValueError('未明确选择UK女士睡衣类目，不能调用睡衣策略')
    from .image_transport_v121 import prepare_images_for_vision
    candidates=product.get('image_candidates') or product.get('images') or []
    parts,loaded,failed=prepare_images_for_vision(candidates,target=3)
    if not parts:
        raise AIError('全部同SKU图片链接均不可用，请核实链接与权限；无法在无图片时生成')
    image=loaded[0];image_parts=[]
    for i,part in enumerate(parts,1):image_parts.extend([{'type':'text','text':f'Photo {i}'},part])
    from .testlog_v078 import event as _image_event
    _image_event('sleepwear_image_fallback',used=loaded,failed_links=failed)
    response=chat(config,[{'role':'system','content':'Only verified photo observations. JSON object only.'},
                          {'role':'user','content':[{'type':'text','text':_vision_prompt()}]+image_parts}],
                  model=config.vision_model or config.model,max_tokens=2500,json_mode=True)
    raw=extract_json(response)
    visual=_evidence(raw)
    from .testlog_v078 import event as test_event
    test_event('sleepwear_vision_evidence',confirmed_visual_fields={k:v['value'] for k,v in visual.items()},
               unconfirmed_fields={k:str(v.get('value','')) for k,v in raw.items() if isinstance(v,dict) and k not in visual})

    category_review_required=False
    if not _classify_sleepwear_photo(visual):
        # A single ambiguous label from a visual model should not permanently
        # fail an item whose actual visible garment may be sleepwear. Re-check
        # once with focused classification, never silently promote a guess.
        if any(not isinstance(raw.get(k),dict) or
               str(raw.get(k,{}).get('value','')).casefold() in ('uncertain','unknown','unclear','')
               for k in ('is_sleepwear','is_pyjamas_set')):
            clarification=chat(config,[{'role':'system','content':'Strict clothing classification. JSON only.'},
               {'role':'user','content':[{'type':'text','text':_vision_prompt()+"\nRecheck especially garment kind and whether top AND bottom are really visible. Do not guess."}]+image_parts}],
               model=config.vision_model or config.model,max_tokens=1300,json_mode=True)
            raw_second=extract_json(clarification)
            better=_evidence(raw_second)
            for key,value in better.items():
                if key not in visual or str(visual[key].get('value','')).casefold() in ('unclear','unknown','uncertain'):
                    visual[key]=value;raw[key]=raw_second[key]
        if not _classify_sleepwear_photo(visual):
            # Explicit user-selected category remains the classification source.
            # Visual uncertainty or a high-confidence contrary garment label is
            # retained as a hard manual-review gate, not used to discard the SKU.
            category_review_required=True
            test_event('sleepwear_category_review_required',
                selected_category=selected_category or CATEGORY,
                confirmed_visual_fields={k:v['value'] for k,v in visual.items()},
                classification='user-selected category retained; manual review required')
    documented={}
    attrs=product.get('attributes') or {}
    for key in ('material','size_range_verified','pack_quantity_verified','season_verified'):
        # Only dedicated trusted fields; original_title and copied Excel fabric cells are NOT trusted.
        if key=='material' and isinstance(attrs.get('verified_'+key),str) and attrs['verified_'+key].strip():
            documented[key]=attrs['verified_'+key].strip()
        elif key!='material' and _verified_flag(attrs.get('verified_'+key)):
            documented[key]=True
    # A representative image does not prove every colour variant has the same shade.
    # If child variants point to multiple images, suppress colour claims until
    # an explicit all-variants verification workflow is available.
    family=product.get('family_members') or []
    image_urls={str(u) for m in family for u in (m.get('images') or [])[:1] if u}
    variant_colours={str((m.get('attributes') or {}).get(key,'')).strip().casefold()
                     for m in family for key in ('color','colour','color_name','colour_name')
                     if str((m.get('attributes') or {}).get(key,'')).strip()}
    if (image_urls and len(image_urls | {str(image)})>1) or len(variant_colours)>1:
        colour_scope='unverified'
        visual_for_keywords={k:v for k,v in visual.items() if k!='colour'}
    else:
        colour_scope='representative_only'
        visual_for_keywords=visual
    active_bank=list(bank if bank is not None else load_bank())
    from .testlog_v078 import replay_snapshot
    replay_snapshot("sleepwear_source_bank",active_bank,raw)
    from .source_tail_v132 import gender_variant
    for original in list(active_bank):
        if original.get('role') not in ('longtail','hot','traffic'):continue
        if not _phrase_suitable(original.get('phrase',''),visual_for_keywords,documented):continue
        row={**original,'role':'longtail','source_role':original.get('role')}
        if original.get('role')!='longtail':active_bank.append(row)
        variant=gender_variant(row)
        if variant and _phrase_suitable(variant['phrase'],visual_for_keywords,documented):active_bank.append(variant)
    selected=select_keywords(visual_for_keywords,active_bank,documented)
    # Prior user rule: verified, contiguous longtail fragments may serve as
    # attributes, but retain original source and NEVER double-use the same
    # feature already present in either primary tail or another slot.
    from .longtail_attribute_v093 import extract_attribute_rows
    evidence_for_extract={'product_type':CATEGORY,
        'verified_visual_observations':{k:v.get('value','') for k,v in visual_for_keywords.items()},
        'documented_attributes':documented}
    derived=extract_attribute_rows([r for r in active_bank if r.get('role') in ('longtail','hot','traffic') and not r.get('audience_derivation_v132')],
                                   evidence_for_extract,product,max_candidates=48)
    from .vision_attributes_v096 import visible_attribute_rows
    derived.extend(visible_attribute_rows(visual_for_keywords,documented))
    for row in derived:
        if not _phrase_suitable(row['phrase'],visual_for_keywords,documented):continue
        selected.append({**row,'role':'attribute','sources':row.get('sources') or row.get('source') or [],
                         'origin_kind':row.get('origin_kind') or 'v093_longtail_attribute'})
    original_hints=list(product.get('source_title_hints') or [])
    if not original_hints and product.get('original_title'):original_hints=[product['original_title']]
    if not original_hints and product.get('name'):original_hints=[product['name']]
    # A per-generation random seed is stored in the draft for audit/replay.
    seed=random.SystemRandom().randrange(2**48)
    paired_tails,tail_audit=rank_sleepwear_tail_pairs(visual_for_keywords,
        active_bank,documented,limit=240,original_titles=original_hints,rng=random.Random(seed))
    from .title_rules_v095 import search_pairs,compose
    # An exhausted longtail pool is not a reason to throw away verified photo
    # details. Still require a sourced core, then try the factual rescue path.
    if not paired_tails:tail_audit['reason']='no photo-matched source longtail pair; no unproven fallback'
    # A core row must denote the actual pyjama product, not unrelated garments.
    pool=[r for r in selected if r.get('role') in ('core','attribute')]
    pair_phrases={_normalized(p) for pair in paired_tails for p in pair['phrases']}
    bank_with_tails=sourced_aliases(pool+[r for r in active_bank
        if r.get('role')=='longtail' and _normalized(r['phrase']) in pair_phrases])
    evidence={'verified_visual_observations':{k:v.get('value','') for k,v in visual_for_keywords.items()},
              'documented_attributes':documented}
    def check_complete(title,pair,groups):
        # Reuse the production category validator (which also invokes the shared contract).
        probe={'writer_rule_version':VERSION,'selected_keyword_category':CATEGORY,
               'vision_facts':raw,'documented_facts':documented,'variant_colour_scope':colour_scope,
               'v095_selected_primary_tails':pair,'v095_slot_groups':groups,
               'v095_bank_snapshot':bank_with_tails,'v098_tail_separator':' '}
        return [x for x in validate_pyjamas_title(title,probe) if str(x).startswith('错误：')]
    result=(search_pairs(paired_tails,bank_with_tails,evidence,
                        max_pairs=240,beam=85,rng=random.Random(seed+1),candidate_check=check_complete) if paired_tails
            else {'candidate':None,'partial':None,'diagnostics':{'reason':'no eligible double-tail pair'}})
    selected_result=result.get('candidate')
    if selected_result is None:
        # A bounded standard search cannot authorise the older one-core fact
        # fallback. Preserve diagnostics, not a noncompliant title.
        rescue={'reason':'standard search not proven exhausted; factual one-core fallback disabled','trials':0}
        diagnostics=result.get('diagnostics') or {}
        diagnostics['v097_factual_rescue_failure']=rescue.get('reason')
        diagnostics['v097_options_checked']=rescue.get('trials',0)
        reason=str(diagnostics.get('reason') or '没有合规完整标题')
        shortage=diagnostics.get('shortage') or {}
        # Store an explicit incomplete draft for review, without claiming it
        # passed or allowing accidental export as a compliant title.
        partial=result.get('partial') or {}
        assigned={'copy_mode':'long_title','writer_rule_version':VERSION,
                  'selected_site_locale':'en_GB','selected_keyword_category':CATEGORY,
                  'vision_facts':raw,'documented_facts':documented,
                  'image_evidence_url':image,'category_profile_id':'uk_womens_pyjamas',
                  'variant_colour_scope':colour_scope,
                  'v095_title_hint_sources':original_hints[:4],
                  'v095_selection_seed':seed,'v095_pair_pool_audit':tail_audit,
                  'v095_composition_diagnostics':diagnostics,
                  'v095_selected_primary_tails':partial.get('pair') or [],
                  'v095_slot_groups':partial.get('groups') or [],
                  'v095_bank_snapshot':bank_with_tails,
                  'v095_unfinished':True}
        assigned['v098_category_review_required']=category_review_required
        if partial.get('title'):
            assigned['rejected_candidate_length']=len(partial['title'])
            return '',assigned,[
                '错误：草稿未达到180–195字符或属性-关键词循环规范',
                f'错误：{reason}；可用核心词 {shortage.get("usable_core_terms","?")}，'
                f'独立属性 {shortage.get("independent_attributes_after_primary_tails","?")}。请检查图片证据和关键词库']
        return '',assigned,['错误：'+reason+'；诊断：'+str(shortage)[:240]]
    title=selected_result['title'];groups=selected_result['groups']
    chosen=selected_result['pair']
    selected_separator=selected_result.get('tail_separator',' ')
    # Product title serves as ranking evidence only; it is never copied into
    # generation unless the terms independently exist in verified bank slots.
    assigned={'copy_mode':'long_title','writer_rule_version':VERSION,'selected_site_locale':'en_GB',
              'selected_keyword_category':CATEGORY,'vision_facts':raw,
              'documented_facts':documented,'image_evidence_url':image,
              'category_profile_id':'uk_womens_pyjamas',
              'variant_colour_scope':colour_scope,
              'keyword_sources':[{'phrase':x['phrase'],'source':(x.get('sources') or [])[:2]}
                                 for x in selected[:25]],
              'semantic_review':{'pass':True,'note':'本地确定性校验通过；实际商品仍需人工核对'},
              'generation_note':'v0.9.9 图片证实主题及两件套优先，按真实图片细节补足标题',
              'v095_title_hint_sources':original_hints[:4],
              'v095_selection_seed':seed,'v095_pair_pool_audit':tail_audit,
              'v095_composition_diagnostics':result.get('diagnostics') or {},
              'v095_selected_primary_tails':chosen,'v095_slot_groups':groups,
              'v098_tail_separator':selected_separator,
              'v095_bank_snapshot':bank_with_tails,
              'v095_used_slot_sources':[{'role':r.get('role'),'phrase':r.get('phrase'),
                  'sources':r.get('sources') or [],'derived_from':r.get('derived_from')}
                  for r in bank_with_tails if _normalized(r.get('phrase','')) in
                  {_normalized(t) for t in chosen+[z for g in groups for z in [*(g.get('attributes') or []),g.get('keyword','')]]}],
              'family_skus':[p.get('sku') for p in (product.get('family_members') or []) if p.get('sku')]}
    assigned['v098_category_review_required']=category_review_required
    issues=validate_pyjamas_title(title,assigned)
    reconstructed,problems=compose(chosen,groups,bank_with_tails,evidence,
                                   tail_separator=selected_separator)
    issues.extend('错误：'+x for x in problems)
    if reconstructed!=title:issues.append('错误：标题与实际选词循环不一致')
    return title,assigned,list(dict.fromkeys(issues))
