"""Shared title mechanics contract; category facts remain in category validators."""
from __future__ import annotations
import re
from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW
from .keywords import normalized
from .title_word_cap import word_cap_issues
from .attribute_priority_v120 import generic_title_errors

CONTRACT_REVISION = "v134_holiday_constraint_gate"


def _phrase(value):
    if isinstance(value, dict):
        return str(value.get("phrase") or value.get("keyword") or value.get("text") or "").strip()
    return str(value or "").strip()


def _sources(row):
    if not isinstance(row, dict):
        return []
    value = row.get("source") or row.get("sources") or row.get("source_ref")
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if isinstance(value, (list, tuple, set)):
        result = [str(x).strip() for x in value if str(x).strip()]
        if result:
            return result
    for key in ("custom_provenance", "origin_kind", "evidence_quote",
                "image_evidence", "verified_fields", "signature_derived_from"):
        if row.get(key):
            return [str(row[key])]
    derivation = row.get("derivation")
    if isinstance(derivation, dict):
        value = derivation.get("source_ref") or derivation.get("original")
        if value:
            return [str(value)]
    return []


def _slot(role, value):
    phrase = _phrase(value)
    return {"type": role, "phrase": phrase, "row": value}


def _source_map(assigned):
    maps = {"longtail": {}, "attribute": {}, "core": {}}
    def add(role, rows):
        for row in rows or []:
            phrase = _phrase(row)
            if phrase:
                maps[role][normalized(phrase)] = row
    add("attribute", assigned.get("bank_attribute_terms"))
    add("attribute", assigned.get("custom_attributes"))
    add("core", assigned.get("bank_core_terms"))
    add("core", assigned.get("custom_keywords"))
    add("longtail", assigned.get("bank_longtail_terms"))
    selected = assigned.get("selected_composition") or {}
    for role, key in (("longtail", "tails"), ("attribute", "attributes"), ("core", "cores")):
        add(role, selected.get(key))
    for row in assigned.get("v095_bank_snapshot") or []:
        if isinstance(row, dict) and row.get("role") in maps:
            add(row["role"], [row])
    add("core", assigned.get("v097_core_sources"))
    fact = assigned.get("v097_fact_plan") or {}
    core_source = fact.get("core_source") or {}
    if fact.get("opening") and _sources(core_source):
        maps["core"][normalized(fact["opening"])] = {
            "phrase": fact["opening"], "sources": _sources(core_source)}
    for row in fact.get("segments") or []:
        phrase = _phrase(row)
        source = row.get("source") or ["image_evidence:" + str(x) for x in row.get("fields", [])]
        if phrase and source:
            maps["attribute"][normalized(phrase)] = {"phrase": phrase, "sources": source}
    return maps


def _adapt(assigned):
    selected = assigned.get("selected_composition") or {}
    if selected:
        tails = [_slot("longtail", x) for x in selected.get("tails") or []]
        slots = []
        for group in selected.get("cycle_groups") or []:
            slots += [_slot("attribute", x) for x in group.get("attributes") or []]
            core = group.get("core") or group.get("keyword")
            if core:
                slots.append(_slot("core", core))
        return {"writer": "winter", "tails": tails, "slots": slots,
                "shortage": bool(selected.get("core_shortage_exception")),
                "metadata": selected}

    fact = assigned.get("v097_fact_plan") or {}
    if fact:
        tails = [_slot("longtail", x) for x in fact.get("tails") or []]
        slots = [_slot("attribute", x) for x in fact.get("segments") or []]
        if fact.get("opening"):
            slots.append(_slot("core", fact.get("opening")))
        return {"writer": "sleepwear_fact", "tails": tails, "slots": slots,
                "shortage": bool(fact.get("core_shortage_exception")), "metadata": fact}

    groups = assigned.get("v095_slot_groups") or []
    if groups:
        tails = [_slot("longtail", x) for x in assigned.get("v095_selected_primary_tails") or []]
        slots = []
        for group in groups:
            slots += [_slot("attribute", x) for x in group.get("attributes") or []]
            core = group.get("keyword") or group.get("core")
            if core:
                slots.append(_slot("core", core))
        return {"writer": "sleepwear", "tails": tails, "slots": slots,
                "shortage": bool(groups[-1].get("fallback_extra_attributes")), "metadata": groups}

    legacy = assigned.get("extension_groups") or []
    if legacy:
        tails = [_slot("longtail", x) for x in assigned.get("title_longtails") or []]
        slots = []
        for group in legacy:
            slots += [_slot("attribute", group.get("attribute1")),
                      _slot("attribute", group.get("attribute2"))]
            core = group.get("keyword") or group.get("core")
            if core:
                slots.append(_slot("core", core))
        return {"writer": "legacy_structured", "tails": tails, "slots": slots,
                "shortage": None, "metadata": legacy}

    parts = assigned.get("composition_parts") or []
    if parts:
        tails=[]; slots=[]
        for part in parts:
            kind=part.get("type"); phrase=_phrase(part)
            if kind == "primary_longtail":
                tails.append(_slot("longtail", part))
            elif kind in ("hero", "attribute"):
                item=_slot("attribute", part); item["connector_before"]=part.get("connector_before","")
                slots.append(item)
            elif kind in ("core", "ending_core"):
                item=_slot("core", part); item["connector_before"]=part.get("connector_before","")
                slots.append(item)
            else:
                slots.append(_slot("extra_longtail" if kind in ("longtail","supporting_longtail") else "unknown",part))
        if not tails:
            tails=[_slot("longtail",x) for x in assigned.get("title_longtails") or []]
        return {"writer":"apparel","tails":tails,"slots":slots,"shortage":None,"metadata":parts}
    return None


def _render(contract, assigned):
    if contract["writer"] == "apparel":
        from .title_v073 import _render_parts
        return _render_parts(contract["metadata"], assigned.get("selected_site_locale", "en_GB"))
    return " ".join(x["phrase"] for x in contract["tails"] + contract["slots"] if x["phrase"])


def validate_universal_title_contract(title, assigned=None, *, category=""):
    assigned = assigned or {}
    raw = str(title or "")
    title = re.sub(r"\s+", " ", raw).strip()
    errors=[]
    def err(message):
        errors.append("错误：【全品类统一规则】" + message)
    if not title:
        err("标题为空")
        return errors
    for detail in word_cap_issues(title):err(detail)
    for detail in generic_title_errors(title):err(detail)
    if raw != title or any(ch in raw for ch in "\r\n\t"):
        err("词槽之间只能使用普通空格")
    if not TITLE_MIN <= len(raw) <= TITLE_MAX:
        err(f"标题为{len(raw)}字符，必须为{TITLE_MIN}–{TITLE_MAX}字符")
    if re.search(r"[,;，；|.!?：:、/]", title):
        err("词槽之间只能使用空格，不允许标点或斜线充当连接符")

    plan = _adapt(assigned)
    if not plan:
        err("缺少生成器保存的有序词槽记录，不能仅凭标题文本判定合格")
        return list(dict.fromkeys(errors))

    tails=plan["tails"]; slots=plan["slots"]
    if len(tails) != 2:
        err("必须且只能有两条主长尾")
    else:
        tail_phrases=[x["phrase"] for x in tails]
        from .source_tail_v132 import first_tail_issues
        for detail in first_tail_issues(tail_phrases):err(detail)
        from .constraint_title_v134 import holiday_issues
        holiday_facts=assigned.get("vision_facts") or {}
        if not holiday_facts:
            ev=(assigned.get("evidence") or {}).get("verified_visual_observations") or {}
            holiday_facts={k:v if isinstance(v,dict) else {"value":v,"confidence":"high"} for k,v in ev.items()}
        for detail in holiday_issues(tail_phrases[0],holiday_facts):err(detail)
        opening=" ".join(tail_phrases)
        if not all(tail_phrases):
            err("主长尾存在空词槽")
        else:
            if not title.casefold().startswith(opening.casefold()+" "):
                err("标题必须以两条主长尾按选定顺序开头")
            if len(opening) > MOBILE_WINDOW:
                err(f"双长尾必须完整位于前{MOBILE_WINDOW}字符")
            if normalized(tail_phrases[0]) == normalized(tail_phrases[1]):
                err("两条主长尾重复")

    if not slots:
        err("双长尾之后缺少属性与核心词")
        return list(dict.fromkeys(errors))
    all_phrases=[x["phrase"] for x in tails+slots]
    norms=[normalized(x) for x in all_phrases if x]
    if len(norms)!=len(set(norms)):
        err("长尾、属性或核心词存在完整词组复用")
    if any(x["type"] not in ("attribute","core") for x in slots):
        err("双长尾之后只能使用属性与核心词，不能插入第三条长尾或未知词槽")
    core_positions=[i for i,x in enumerate(slots) if x["type"]=="core"]
    if not core_positions:
        err("缺少核心商品词")
    else:
        if core_positions[-1] != len(slots)-1:
            err("标题最后一个词槽必须是核心商品词，核心词后不得追加属性")
        if not title.casefold().endswith(slots[-1]["phrase"].casefold()):
            err("标题必须以最后一个完整核心商品词结束")

    attrs_since_core=0
    for index,slot in enumerate(slots):
        if slot["type"]=="attribute":
            attrs_since_core+=1
        elif slot["type"]=="core":
            core_no=sum(1 for x in core_positions if x<=index)
            if attrs_since_core!=2:
                if attrs_since_core<2:
                    err(f"第{core_no}个核心词前不足两项属性，未形成属性—核心词循环")
                elif index!=len(slots)-1:
                    err("正常循环每个核心词前必须恰好两项属性，只有最后一组可能例外")
                elif not plan["shortage"]:
                    err("核心词前出现多于两项属性，缺少经证明的核心词不足例外")
                else:
                    # Independent reviewer: a writer-provided exception flag
                    # is NOT proof of exhaustion of the actual core roster.
                    from .two_stage_format_v117 import audit as audit_slots
                    if plan["writer"]=="winter":
                        from .winter_bottoms_v101 import _core_semantic_family
                    else:
                        from .two_stage_format_v117 import norm as _core_semantic_family
                    groups=[]; attrs=[]
                    for entry in slots:
                        if entry["type"]=="attribute":attrs.append(entry["phrase"])
                        elif entry["type"]=="core":
                            groups.append({"attributes":attrs,"core":entry["phrase"]});attrs=[]
                    metadata=plan["metadata"] if isinstance(plan["metadata"],dict) else {}
                    source_roster=metadata.get("candidate_core_roster")
                    # The ordinary full bank snapshot is stronger evidence
                    # than a selected-only set of cores in the draft.
                    reviewed=audit_slots(title,[t["phrase"] for t in tails],groups,
                        mode="exception",family=_core_semantic_family,
                        available_cores=source_roster,
                        authoritative_roster=bool(metadata.get("core_roster_complete")),
                        search_exhausted=bool(metadata.get("standard_search_exhausted")),
                        standard_candidates=int(metadata.get("standard_candidate_count") or 0))
                    for detail in reviewed.errors:err(detail)
            attrs_since_core=0

    # Do not rely only on the category-specific writer to catch reused core
    # modifiers when manual review/export calls the shared validator directly.
    if core_positions:
        from .two_stage_format_v117 import reused_core_modifiers
        slot_groups=[]; pending=[]
        for x in slots:
            if x['type']=='attribute':pending.append(x['phrase'])
            elif x['type']=='core':
                slot_groups.append({'attributes':pending,'core':x['phrase']})
                pending=[]
        for label in reused_core_modifiers([x['phrase'] for x in tails],slot_groups):
            err('核心词与其他词槽重复使用独立属性：'+label)

    rendered=_render(plan,assigned)
    if rendered.casefold()!=title.casefold():
        err("标题文本与保存的双长尾及属性—核心词实际顺序不一致")

    source_maps=_source_map(assigned)
    snapshot=assigned.get("v095_bank_snapshot") or []
    for item in tails:
        row=item.get("row")
        if not _sources(row):
            row=source_maps["longtail"].get(normalized(item["phrase"]))
        if not _sources(row):
            row=next((x for x in snapshot if isinstance(x,dict) and x.get("role")=="longtail"
                      and normalized(_phrase(x))==normalized(item["phrase"])),None)
        if not _sources(row):
            err("主长尾来源无法追溯："+item["phrase"])
        from .source_tail_v132 import verify_gender_variant
        if isinstance(row,dict) and not verify_gender_variant(row):err('长尾性别删减来源不一致：'+item['phrase'])
    for item in slots:
        phrase=item["phrase"]; role=item["type"]; row=item.get("row")
        if not _sources(row):
            row=source_maps[role].get(normalized(phrase))
        if not _sources(row):
            err(("属性" if role=="attribute" else "核心商品词")+"来源无法追溯："+phrase)
    return list(dict.fromkeys(errors))


def validate_universal_title(title, assigned=None):
    """Compatibility entry point shared by all category validators and export."""
    assigned=assigned or {}
    return validate_universal_title_contract(
        title, assigned, category=assigned.get("selected_keyword_category","")
    )
