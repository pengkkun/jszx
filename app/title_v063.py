"""v0.6.3 title contract: two longtails, then (attribute, attribute, CORE) cycles.

The user's taxonomy is authoritative: the 词根属性 sheet's 关键词 column
(kind='core') provides CORE slots; the remaining attribute columns provide
attributes; longtail/hot/traffic/suggest are for the two introductory tails.
No comma separators, free-form filler, or invented slot sources.
"""
from itertools import combinations
from .keywords import normalized
from .locales import roots
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX, repeated_extension_roots

COPY_MODE_V063='single_long_title_v063_two_attrs_core_only'
TAIL_KINDS={'longtail','hot','traffic','amazon_suggest'}


def phrase(row):
    return tidy(row.get('phrase','') if isinstance(row,dict) else row).strip(' ,;|-/')


def _is_major(row,major):
    return any(x.get('major')==major for x in (row.get('placements') or []) if isinstance(x,dict))


def banks_by_role(rows):
    """Never promote traffic terms or keyword-stuffed paragraphs to CORE."""
    tails=[];cores=[];attrs=[];seen={'tail':set(),'core':set(),'attribute':set()}
    for row in rows:
        p=phrase(row)
        if not p or len(p)>75:continue
        kind=row.get('kind','')
        role=('core' if kind=='core' or _is_major(row,'core') else
              'attribute' if kind=='attribute' or _is_major(row,'attribute') else
              'tail' if kind in TAIL_KINDS or _is_major(row,'longtail') or
              (kind=='other' and row.get('subcategory') in ('热搜词','流量词','亚马逊下拉词','精准长尾')) else '')
        if not role:continue
        key=normalized(p)
        if not key or key in seen[role]:continue
        seen[role].add(key)
        item={'phrase':p,'kind':kind,'source':row.get('sources',[]),
              'subcategory':row.get('subcategory','')}
        {'tail':tails,'core':cores,'attribute':attrs}[role].append(item)
    return {'longtails':tails,'core':cores,'attribute':attrs}


def get_verified_attribute_pool(rows,evidence,locale='en_GB'):
    """Use the actual attribute bank, verified against concrete visual/field facts.

    Also keep individual concise observed attributes with traceable visual source
    if the bank has no equivalent. These must not be unverified ERP title text.
    """
    from .title_contract import observed_attribute_inventory
    bank=banks_by_role(rows)['attribute']
    observed=observed_attribute_inventory(evidence)
    fact_roots=set()
    for obs in observed: fact_roots |= roots(phrase(obs),locale)
    approved=[];seen=set()
    for row in bank:
        p=phrase(row);r=roots(p,locale)
        if not r or not r.issubset(fact_roots):continue
        if normalized(p) not in seen:
            seen.add(normalized(p));approved.append(dict(row,provenance='词表属性＋实物证据'))
    for row in observed:
        p=phrase(row)
        # Single visible features, not sentence fragments or bundled claims.
        if not 1<=len(p.split())<=4 or len(p)>38:continue
        if repeated_extension_roots(p,locale):continue
        if normalized(p) not in seen:
            seen.add(normalized(p));approved.append(dict(row,provenance='核实商品图片或属性列'))
    return approved


def get_core_pool(rows,product,evidence):
    """CORE only from 词根属性 / 关键词, not 热搜、流量 or 整段埋词."""
    from .title_contract import _keyword_matches_confirmed_product
    cores=banks_by_role(rows)['core']
    # For category-generic nouns, the bank and actual product type must agree.
    # The main relevance check rejects general terms such as Activewear; accept
    # them only with corresponding positive sport/activity facts.
    out=[]
    facts=' '.join(str(v) for v in (evidence.get('verified_visual_observations') or {}).values())+' '+ \
          ' '.join(str(v) for v in (evidence.get('documented_attributes') or {}).values())
    low=facts.casefold(); cat=str(product.get('category','')).casefold()
    for row in cores:
        p=phrase(row);k=normalized(p)
        if not p or len(p.split())>3:continue
        if _keyword_matches_confirmed_product(product,evidence,p):
            out.append(row);continue
        if k in ('activewear','sportswear') and any(x in low for x in ('sport','gym','exercise','active','athletic')):
            out.append(row)
        elif k in ('jumper','jumpers') and any(x in cat+' '+low for x in ('jumper','sweater','knitwear')):
            out.append(row)
    return out


def canonical(groups):
    return ' '.join(phrase(g[k]) for g in groups for k in ('attribute1','attribute2','keyword'))


def check_group(group,approved_attrs,approved_cores,used,locale='en_GB'):
    if not isinstance(group,dict):return None
    a,b,k=(phrase(group.get(x,'')) for x in ('attribute1','attribute2','keyword'))
    if not a or not b or not k or ',' in a+b+k or ';' in a+b+k:return None
    if normalized(a) not in approved_attrs or normalized(b) not in approved_attrs or normalized(k) not in approved_cores:return None
    ra,rb,rk=roots(a,locale),roots(b,locale),roots(k,locale)
    if not all((ra,rb,rk)) or ra&rb or ra&rk or rb&rk or (ra|rb|rk)&used:return None
    if any(repeated_extension_roots(x,locale) for x in (a,b,k)):return None
    return ({'attribute1':a,'attribute2':b,'keyword':k},ra|rb|rk)


def compile_title(front,groups,attrs,cores,locale='en_GB',preferred=188,beam=700,max_groups=6):
    """Deterministically choose only whole 2+1 groups within 180–195 chars."""
    front=tidy(front)
    if not front or len(front)>75:return None
    allowed_a={normalized(phrase(x)) for x in attrs}
    allowed_c={normalized(phrase(x)) for x in cores}
    # More candidate groups can be considered than the original 18-slot limit.
    raw=[];seen=set();front_r=roots(front,locale)
    for g in groups or []:
        c=check_group(g,allowed_a,allowed_c,front_r,locale)
        if c:
            key=tuple(normalized(c[0][x]) for x in ('attribute1','attribute2','keyword'))
            if key not in seen:seen.add(key);raw.append(c)
    if not raw:return None
    states=[(len(front),frozenset(front_r),(),(),0)]
    finished=[]
    for idx,(g,gr) in enumerate(raw):
        next_states=list(states)
        for length,used,picked,indices,score in states:
            if len(picked)>=max_groups or gr&used:continue
            segment=' '.join(g[x] for x in ('attribute1','attribute2','keyword'))
            size=length+len(segment)+1
            if size>TITLE_MAX:continue
            new=(size,frozenset(set(used)|gr),picked+(g,),indices+(idx,),score)
            if size>=TITLE_MIN:finished.append(new)
            else:next_states.append(new)
        # Truncate search by a balanced length + pool diversity heuristic.
        uniq={}
        for state in next_states:
            key=(state[0],state[1],len(state[2]))
            if key not in uniq:uniq[key]=state
        states=sorted(uniq.values(),key=lambda s:(abs(180-s[0]),-len(s[2]),s[3]))[:beam]
    if not finished:return None
    best=min(finished,key=lambda s:(abs(s[0]-preferred),len(s[2]),s[3]))
    chosen=list(best[2]);back=canonical(chosen);title=merge(front,back)
    if not TITLE_MIN<=len(title)<=TITLE_MAX:return None
    return {'title':title,'mobile_title':front,'extension':back,'extension_groups':chosen,
            'attribute_count':[2]*len(chosen),'ending_keyword':chosen[-1]['keyword']}


def generate_local_candidates(front,attrs,cores,locale='en_GB',limit=230):
    """Build many sourced alternatives; never fabricate content for length."""
    front_r=roots(front,locale)
    valid_a=[phrase(x) for x in attrs if roots(phrase(x),locale) and not roots(phrase(x),locale)&front_r]
    valid_c=[phrase(x) for x in cores if roots(phrase(x),locale) and not roots(phrase(x),locale)&front_r]
    valid_a=list(dict.fromkeys(valid_a))[:40]
    valid_c=list(dict.fromkeys(valid_c))[:25]
    out=[]
    for c in valid_c:
        # Rotate by diverse attributes and long/short combinations to fit length.
        pairs=[]
        for a,b in combinations(valid_a,2):
            if roots(a,locale)&roots(b,locale) or roots(a+' '+b,locale)&roots(c,locale):continue
            pairs.append((abs((len(a)+len(b))-32),{'attribute1':a,'attribute2':b,'keyword':c}))
        pairs.sort(key=lambda x:x[0])
        for _,g in pairs[:max(12,limit//max(len(valid_c),1))]:
            out.append(g)
    # Interleave cores, otherwise beam search gets dominated by first category term.
    buckets={c:[] for c in valid_c}
    for g in out:buckets[g['keyword']].append(g)
    rotated=[]
    for i in range(max((len(x) for x in buckets.values()),default=0)):
        for c in valid_c:
            if i<len(buckets[c]):rotated.append(buckets[c][i])
            if len(rotated)>=limit:return rotated
    return rotated


def validate_title(front,extension,groups,attrs,cores,locale='en_GB'):
    errors=[];front=tidy(front);extension=tidy(extension)
    if len(front)>75:errors.append('前段超过75字符')
    if not groups:errors.append('未提供属性1 属性2 核心词循环')
    allowed_a={normalized(phrase(x)) for x in attrs};allowed_c={normalized(phrase(x)) for x in cores}
    used=roots(front,locale);clean=[]
    for i,g in enumerate(groups or [],1):
        result=check_group(g,allowed_a,allowed_c,used,locale)
        if not result:errors.append(f'第{i}组不是两个已核实属性＋一个词库核心词，或存在词根复用');continue
        item,rs=result;used|=rs;clean.append(item)
    if len(clean)!=len(groups or []):return errors
    if canonical(clean)!=extension:errors.append('后段不是严格的 属性1 属性2 核心词 连续组合，或存在多余文字/标点')
    if clean and not extension.endswith(clean[-1]['keyword']):errors.append('末尾不是完整词库核心商品词')
    return errors
