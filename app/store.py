"""SQLite persistence. A new connection is used per call for background-thread safety."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


def app_dir():
    base = os.getenv('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')
    folder = Path(base) / 'AmazonCopyStudio'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


class Store:
    def __init__(self, path=None):
        self.path = str(path or app_dir() / 'studio.db')
        self.init()

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=20)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA busy_timeout=20000')
        c.execute('PRAGMA journal_mode=WAL')
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def init(self):
        with self.conn() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS products (
                    sku TEXT PRIMARY KEY, parent_sku TEXT DEFAULT '', name TEXT DEFAULT '',
                    brand TEXT DEFAULT '', category TEXT DEFAULT '', description TEXT DEFAULT '',
                    attributes TEXT DEFAULT '{}', images TEXT DEFAULT '[]', source_url TEXT DEFAULT '',
                    original_title TEXT DEFAULT '', source_file TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS keyword_placements (
                    keyword_id INTEGER NOT NULL,
                    category TEXT NOT NULL DEFAULT '未分类',
                    major TEXT NOT NULL DEFAULT 'other',
                    subcategory TEXT NOT NULL DEFAULT '未细分',
                    PRIMARY KEY(keyword_id,category,major,subcategory),
                    FOREIGN KEY(keyword_id) REFERENCES keywords(id)
                );
                CREATE INDEX IF NOT EXISTS idx_keyword_placements_category
                    ON keyword_placements(category,major,subcategory);
                CREATE TABLE IF NOT EXISTS keyword_libraries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_name TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    clothing_major TEXT NOT NULL,
                    clothing_minor TEXT NOT NULL,
                    writing_category TEXT NOT NULL,
                    imported_at TEXT NOT NULL,
                    UNIQUE(file_name,content_sha256)
                );
                CREATE TABLE IF NOT EXISTS keyword_library_items (
                    library_id INTEGER NOT NULL,
                    keyword_id INTEGER NOT NULL,
                    major TEXT NOT NULL,
                    subcategory TEXT NOT NULL,
                    source TEXT NOT NULL,
                    PRIMARY KEY(library_id,keyword_id,major,source),
                    FOREIGN KEY(library_id) REFERENCES keyword_libraries(id),
                    FOREIGN KEY(keyword_id) REFERENCES keywords(id)
                );
                CREATE INDEX IF NOT EXISTS idx_keyword_library_items_kw ON keyword_library_items(keyword_id);
                CREATE TABLE IF NOT EXISTS keywords (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, phrase TEXT NOT NULL,
                    normalized TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
                    sources TEXT NOT NULL DEFAULT '[]', volume INTEGER NOT NULL DEFAULT 0,
                    priority REAL NOT NULL DEFAULT 0, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS keyword_analysis (
                    keyword_id INTEGER PRIMARY KEY REFERENCES keywords(id),
                    version INTEGER NOT NULL, term TEXT NOT NULL, analysis TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_analysis_term ON keyword_analysis(term);
                CREATE TABLE IF NOT EXISTS keyword_decisions (
                    term TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drafts (
                    sku TEXT PRIMARY KEY, title TEXT NOT NULL, bullets TEXT NOT NULL,
                    assigned TEXT NOT NULL, issues TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL, FOREIGN KEY(sku) REFERENCES products(sku)
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL, status TEXT NOT NULL,
                    total INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_items (
                    task_id INTEGER NOT NULL, sku TEXT NOT NULL, status TEXT NOT NULL,
                    error TEXT NOT NULL DEFAULT '', PRIMARY KEY(task_id,sku)
                );
                CREATE TABLE IF NOT EXISTS auxiliary_references (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL, kind TEXT NOT NULL, content TEXT NOT NULL,
                    UNIQUE(source,content)
                );
                CREATE TABLE IF NOT EXISTS golden_examples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL,
                    locale TEXT NOT NULL, title TEXT NOT NULL, highlight TEXT NOT NULL,
                    rationale TEXT NOT NULL, sku TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE(sku, title, highlight)
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ai_cache (
                    cache_key TEXT PRIMARY KEY, stage TEXT NOT NULL,
                    payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
            ''')
            from .learning_memory_v135 import initialise
            initialise(c)
            # Upgrade older local databases without deleting their keyword records.
            from .catalog import major_for_kind, product_category_from_source, subcategory_from_source
            for row in c.execute("SELECT id, kind, sources FROM keywords WHERE id NOT IN (SELECT keyword_id FROM keyword_placements)").fetchall():
                sources=json.loads(row['sources'])
                for src in sources or ['']:
                    c.execute("INSERT OR IGNORE INTO keyword_placements(keyword_id,category,major,subcategory) VALUES(?,?,?,?)",(
                        row['id'], product_category_from_source(src), major_for_kind(row['kind']),
                        subcategory_from_source(row['kind'],src)))
            self._migrate_library_origins(c)
            from .keyword_index import backfill
            backfill(c)
            c.execute("UPDATE tasks SET status='中断' WHERE status IN ('运行中','暂停')")

    @staticmethod
    def _invalidate_drafts(c, skus):
        """Revoke approval of both copy and optional auxiliary repairs after fact changes."""
        for sku in {str(x).strip() for x in skus if x}:
            row=c.execute('SELECT assigned FROM drafts WHERE sku=?',(sku,)).fetchone()
            if not row:continue
            assigned=json.loads(row['assigned'])
            if isinstance(assigned.get('human_review'),dict):
                assigned['human_review']['approved']=False
                assigned['human_review']['invalidated_reason']='商品事实或主图发生变化，必须重新人工审核'
            if isinstance(assigned.get('auxiliary'),dict):
                assigned['auxiliary']['approved']=False
                assigned['auxiliary']['issues']=['错误：商品事实已修改，AG–AL 需重新人工审核']
            c.execute('UPDATE drafts SET approved=0,assigned=?,updated_at=? WHERE sku=?',
                      (json.dumps(assigned,ensure_ascii=False),timestamp(),sku))

    def upsert_products(self, products):
        with self.conn() as c:
            for p in products:
                sku = str(p.get('sku') or '').strip()
                if not sku:
                    continue
                old = c.execute('SELECT * FROM products WHERE sku=?', (sku,)).fetchone()
                attrs = dict(json.loads(old['attributes'])) if old else {}
                attrs.update(p.get('attributes') or {})
                # For a freshly fetched product page, the new main image must
                # win over older OG thumbnails already stored for the same ASIN.
                old_images = list(json.loads(old['images'])) if old else []
                new_images = [im for im in (p.get('images') or []) if im]
                images = (list(dict.fromkeys(new_images)) if (p.get('image_sheet_replace') and new_images)
                          else list(dict.fromkeys(new_images + old_images)) if (p.get('replace_images') and new_images)
                          else old_images)
                if not (p.get('replace_images') and new_images):
                    for im in new_images:
                        if im not in images:images.append(im)
                fields = ['parent_sku','name','brand','category','description','source_url','original_title','source_file']
                vals = {k: str(p.get(k) or (old[k] if old else '')).strip() for k in fields}
                if old:
                    current={k:old[k] for k in fields}
                    change=any(current[k]!=vals[k] for k in fields if k!='source_file')
                    change=change or json.loads(old['attributes'])!=attrs or json.loads(old['images'])!=images
                    if change:
                        family=vals.get('parent_sku') or (old['parent_sku'] if old else '')
                        self._invalidate_drafts(c,[sku,family])
                c.execute('''INSERT INTO products(sku,parent_sku,name,brand,category,description,
                    attributes,images,source_url,original_title,source_file,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(sku) DO UPDATE SET
                    parent_sku=excluded.parent_sku,name=excluded.name,brand=excluded.brand,
                    category=excluded.category,description=excluded.description,
                    attributes=excluded.attributes,images=excluded.images,source_url=excluded.source_url,
                    original_title=excluded.original_title,source_file=excluded.source_file,
                    updated_at=excluded.updated_at''', (
                    sku, *(vals[k] for k in fields[:5]), json.dumps(attrs,ensure_ascii=False),
                    json.dumps(images,ensure_ascii=False), *(vals[k] for k in fields[5:]), timestamp()
                ))

    def replace_images_existing(self, sku_links):
        """Atomic, exact SKU-only picture replacement; never creates products.

        Previously confirmed copy is invalidated if its visual evidence changed.
        """
        if not sku_links:return 0
        with self.conn() as c:
            rows={sku:c.execute('SELECT sku,parent_sku,images FROM products WHERE sku=?',(sku,)).fetchone()
                  for sku in sku_links}
            missing=[sku for sku,row in rows.items() if row is None]
            if missing:raise ValueError('以下SKU尚未导入商品管理，操作未执行：'+', '.join(missing[:20]))
            count=0
            for sku,link in sku_links.items():
                row=rows[sku]
                images=[link]
                if json.loads(row['images'])==images:continue
                c.execute('UPDATE products SET images=?,updated_at=? WHERE sku=?',
                          (json.dumps(images,ensure_ascii=False),timestamp(),sku))
                self._invalidate_drafts(c,[sku,row['parent_sku']])
                count+=1
            return count

    def update_product_details(self, sku, details):
        """Replace editable facts and invalidate any previously approved draft."""
        allowed=('parent_sku','name','brand','category','description','source_url')
        attributes=details.get('attributes',{})
        if not isinstance(attributes,dict):raise ValueError('商品属性必须是 JSON 对象')
        images=details.get('images',[])
        if not isinstance(images,list):raise ValueError('图片列表应为数组')
        with self.conn() as c:
            if not c.execute('SELECT 1 FROM products WHERE sku=?',(sku,)).fetchone():
                raise ValueError('该 SKU 不存在')
            c.execute("UPDATE products SET parent_sku=?,name=?,brand=?,category=?,description=?,source_url=?,attributes=?,images=?,updated_at=? WHERE sku=?",
                tuple(str(details.get(k,'')).strip() for k in allowed) +
                (json.dumps(attributes,ensure_ascii=False),json.dumps(images,ensure_ascii=False),timestamp(),sku))
            parent=details.get('parent_sku','')
            self._invalidate_drafts(c,[sku,parent])

    def products(self, search=''):
        with self.conn() as c:
            if search:
                rows = c.execute('SELECT * FROM products WHERE sku LIKE ? OR name LIKE ? OR brand LIKE ? ORDER BY sku',
                                 (f'%{search}%',)*3).fetchall()
            else:
                rows = c.execute('SELECT * FROM products ORDER BY sku').fetchall()
            return [self._product(r) for r in rows]

    @staticmethod
    def _product(row):
        if row is None: return None
        d = dict(row); d['attributes'] = json.loads(d['attributes']); d['images'] = json.loads(d['images'])
        return d

    def product(self, sku):
        with self.conn() as c:
            return self._product(c.execute('SELECT * FROM products WHERE sku=?', (sku,)).fetchone())

    def delete_product(self, sku):
        return self.delete_products([sku])

    def delete_products(self, skus):
        """Delete selected product/variant rows and their drafts atomically.

        Original Excel, keywords and historical task logs are left untouched.
        """
        ids=list(dict.fromkeys(str(x).strip() for x in skus if str(x).strip()))
        if not ids:return 0
        with self.conn() as c:
            c.executemany('DELETE FROM drafts WHERE sku=?',[(x,) for x in ids])
            cur=c.executemany('DELETE FROM products WHERE sku=?',[(x,) for x in ids])
            return cur.rowcount

    @staticmethod
    def _migrate_library_origins(c):
        """Backfill original uploaded-workbook ownership from historical sources.

        One-time only: an intentional clear does not re-create stale libraries.
        """
        from .keyword_library_v102 import source_workbook,classify_library
        if c.execute("SELECT value FROM settings WHERE key='v102_library_migration_done'").fetchone():
            return
        cache={}
        from .catalog import major_for_kind,subcategory_from_source
        for row in c.execute('SELECT id,kind,sources FROM keywords').fetchall():
            for src in json.loads(row['sources'] or '[]'):
                name=source_workbook(src)
                if not name:continue
                if name not in cache:
                    big,small,category=classify_library(name)
                    c.execute('''INSERT OR IGNORE INTO keyword_libraries
                        (file_name,content_sha256,clothing_major,clothing_minor,writing_category,imported_at)
                        VALUES(?,?,?,?,?,?)''',(name,'legacy:'+name.casefold(),big,small,category,timestamp()))
                    found=c.execute('SELECT id FROM keyword_libraries WHERE file_name=? AND content_sha256=?',
                                    (name,'legacy:'+name.casefold())).fetchone()
                    cache[name]=found['id']
                major=major_for_kind(row['kind'])
                minor=subcategory_from_source(row['kind'],src)
                c.execute('''INSERT OR IGNORE INTO keyword_library_items
                    (library_id,keyword_id,major,subcategory,source) VALUES(?,?,?,?,?)''',
                    (cache[name],row['id'],major,minor,src))
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('v102_library_migration_done','yes')")

    def import_keyword_library(self,path,entries,*,clothing_major=None,clothing_minor=None):
        """One uploaded workbook => one persistent library, no subtype splitting."""
        from pathlib import Path
        from .keyword_library_v102 import classify_library,workbook_key
        from .catalog import major_for_kind,subcategory_from_source
        file_name=Path(path).name
        big,small,target=classify_library(file_name,major=clothing_major,minor=clothing_minor)
        digest=workbook_key(path)
        entries=list(entries)
        if clothing_major is None and clothing_minor is None and entries and entries[0].get('product_category')=='DE男士运动鞋':
            big,small,target='鞋子','德国男士运动鞋','DE男士运动鞋'
        cells = entries[0].get('de_asin_cells') if entries and target == 'DE男士运动鞋' else None
        if cells is None and target == 'DE男士运动鞋' and Path(path).suffix.lower() in ('.xls', '.xlsx', '.xlsm'):
            from .de_competitors import cells as read_cells
            from .excel_io import read_rows
            cells = read_cells(read_rows(path))
        count=self.upsert_keywords(entries)
        with self.conn() as c:
            if cells is not None:
                from .de_competitors import INDEX
                c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)',
                          (INDEX + digest, json.dumps(cells, ensure_ascii=False)))
            original=c.execute('SELECT id FROM keyword_libraries WHERE file_name=? ORDER BY id LIMIT 1',
                               (file_name,)).fetchone()
            found=c.execute('SELECT id FROM keyword_libraries WHERE file_name=? AND content_sha256=?',
                            (file_name,digest)).fetchone()
            if found:
                library_id=found['id']
            elif original:
                library_id=original['id']
                c.execute('''UPDATE keyword_libraries SET content_sha256=?,clothing_major=?,
                    clothing_minor=?,writing_category=?,imported_at=? WHERE id=?''',
                    (digest,big,small,target,timestamp(),library_id))
            else:
                c.execute('''INSERT INTO keyword_libraries
                  (file_name,content_sha256,clothing_major,clothing_minor,writing_category,imported_at)
                  VALUES(?,?,?,?,?,?)''',(file_name,digest,big,small,target,timestamp()))
                library_id=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute('''UPDATE keyword_libraries SET clothing_major=?,clothing_minor=?,
                         writing_category=?,imported_at=? WHERE id=?''',
                      (big,small,target,timestamp(),library_id))
            c.execute('DELETE FROM keyword_library_items WHERE library_id=?',(library_id,))
            seen=set()
            for k in entries:
                norm=k.get('normalized','')
                if not norm:continue
                kw=c.execute('SELECT id FROM keywords WHERE normalized=?',(norm,)).fetchone()
                if not kw:continue
                role=k.get('major') or major_for_kind(k.get('kind'))
                minor=k.get('subcategory') or subcategory_from_source(k.get('kind'),(k.get('sources') or [''])[0])
                for source in k.get('sources') or [file_name]:
                    key=(kw['id'],role,source)
                    if key in seen:continue
                    seen.add(key)
                    c.execute('''INSERT OR IGNORE INTO keyword_library_items
                       (library_id,keyword_id,major,subcategory,source) VALUES(?,?,?,?,?)''',
                       (library_id,kw['id'],role,minor,source))
            from .keyword_index import backfill
            backfill(c,library_id)
        return {'library_id':library_id,'imported_entries':count,'unique_terms':len({k.get('normalized') for k in entries}),
                'file_name':file_name,'clothing_major':big,'clothing_minor':small}

    def libraries(self):
        with self.conn() as c:
            return [dict(r) for r in c.execute('''SELECT lib.*,
                COUNT(DISTINCT li.keyword_id) AS word_count
                FROM keyword_libraries lib LEFT JOIN keyword_library_items li
                ON li.library_id=lib.id GROUP BY lib.id
                ORDER BY lib.clothing_major,lib.clothing_minor,lib.file_name,lib.id''')]

    def update_library_group(self,library_id,major,minor):
        from .keyword_library_v102 import classify_library
        if not str(major).strip() or not str(minor).strip():raise ValueError('大类和子类不可为空')
        with self.conn() as c:
            row=c.execute('SELECT file_name FROM keyword_libraries WHERE id=?',(int(library_id),)).fetchone()
            if not row:raise ValueError('所选词库不存在')
            big,small,target=classify_library(row['file_name'],major=major,minor=minor)
            c.execute('UPDATE keyword_libraries SET clothing_major=?,clothing_minor=?,writing_category=? WHERE id=?',
                      (big,small,target,int(library_id)))

    def keywords_from_libraries(self,library_ids,target_category='',search=''):
        """Merged, deduplicated, provenance-preserving multi-workbook pool."""
        ids=sorted({int(x) for x in library_ids or []})
        if not ids:return []
        with self.conn() as c:
            placeholders=','.join('?' for _ in ids)
            records=c.execute(f'''SELECT k.*,li.library_id,li.major AS lib_major,
                  li.subcategory AS lib_minor,li.source AS lib_source,lib.file_name,
                  lib.clothing_major AS source_clothing_major,
                  lib.clothing_minor AS source_clothing_minor
                FROM keyword_library_items li JOIN keyword_libraries lib ON lib.id=li.library_id
                JOIN keywords k ON k.id=li.keyword_id
                WHERE li.library_id IN ({placeholders}) ORDER BY k.id,li.library_id''',ids).fetchall()
        merged={}
        for r in records:
            # A phrase is deduplicated only within the SAME role. The same
            # text may be a core noun in one uploaded workbook and a longtail
            # in another; selecting both must preserve both role subsets.
            major=str(r['lib_major'] or 'other')
            key=(r['id'],major)
            if key not in merged:
                rec={field:r[field] for field in ('id','phrase','normalized','volume','priority','updated_at')}
                rec.update(kind=major,sources=[],placements=[],library_ids=[],library_names=[],
                           product_category=target_category or '',major=major,
                           subcategory=r['lib_minor'],source_file_placements=[])
                merged[key]=rec
            rec=merged[key]
            if r['library_id'] not in rec['library_ids']:
                rec['library_ids'].append(r['library_id'])
                rec['library_names'].append(r['file_name'])
            if r['lib_source'] not in rec['sources']:
                rec['sources'].append(r['lib_source'])
            placement={'category':target_category or '', 'major':major,
                       'subcategory':r['lib_minor']}
            if placement not in rec['placements']:rec['placements'].append(placement)
            file_placement={'library_id':r['library_id'],'file_name':r['file_name'],
                'clothing_major':r['source_clothing_major'],
                'clothing_minor':r['source_clothing_minor'],
                'role':major,'subcategory':r['lib_minor'],'source':r['lib_source']}
            if file_placement not in rec['source_file_placements']:
                rec['source_file_placements'].append(file_placement)
        return [x for x in merged.values()
                if not search or search.casefold() in (x['phrase']+' '.join(x['sources'])).casefold()]

    def library_ids_for_branch(self,major='',minor=''):
        return [l['id'] for l in self.libraries()
                if (not major or l['clothing_major']==major) and
                   (not minor or l['clothing_minor']==minor)]

    def upsert_keywords(self, keywords):
        """Merge equal phrases while retaining every category/subcategory placement."""
        from .catalog import major_for_kind, product_category_from_source, subcategory_from_source
        count=0
        with self.conn() as c:
            for k in keywords:
                norm=k.get('normalized','')
                if not norm:continue
                old=c.execute('SELECT * FROM keywords WHERE normalized=?',(norm,)).fetchone()
                sources=json.loads(old['sources']) if old else []
                for src in k.get('sources',[]):
                    if src not in sources:sources.append(src)
                # Retain historical volumes for backwards compatibility only.
                # Do not invent or rank by a missing search volume.
                volume=max(int(k.get('volume',0)),int(old['volume']) if old else 0)
                priority=max(float(k.get('priority',0)),float(old['priority']) if old else 0.0)
                # A header-declared 核心关键词/核心词 must remain a real core
                # keyword even when the same phrase was previously a longtail.
                # Do not downgrade a curated core when reimporting other sources.
                if k.get('header_explicit_core') and k.get('kind')=='core':
                    kind='core'
                else:
                    kind=k['kind'] if not old or old['kind']=='other' else old['kind']
                c.execute("""INSERT INTO keywords(phrase,normalized,kind,sources,volume,priority,updated_at)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(normalized) DO UPDATE SET
                    sources=excluded.sources,volume=excluded.volume,priority=excluded.priority,
                    kind=excluded.kind,updated_at=excluded.updated_at""",(
                    k['phrase'],norm,kind,json.dumps(sources,ensure_ascii=False),volume,priority,timestamp()))
                keyword_id=c.execute('SELECT id FROM keywords WHERE normalized=?',(norm,)).fetchone()['id']
                for src in k.get('sources',[]) or ['']:
                    category=(k.get('product_category') or product_category_from_source(src)).strip() or '未分类'
                    raw_kind=k.get('kind','other')
                    major=k.get('major') or major_for_kind(raw_kind)
                    minor=k.get('subcategory') or subcategory_from_source(raw_kind,src)
                    c.execute("""INSERT OR IGNORE INTO keyword_placements
                        (keyword_id,category,major,subcategory) VALUES(?,?,?,?)""",(
                        keyword_id,category,major,minor))
                count+=1
        return count

    def keywords(self, search='', limit=None, category='', major='', subcategory=''):
        """Flat search for AI, or filtered browsing in the keyword tree."""
        with self.conn() as c:
            sql='SELECT * FROM keywords k'
            params=[]
            has_filter=bool(category or major or subcategory)
            if has_filter:
                sql+=' WHERE EXISTS (SELECT 1 FROM keyword_placements pl WHERE pl.keyword_id=k.id'
                for col,val in (('category',category),('major',major),('subcategory',subcategory)):
                    if val:
                        sql+=f' AND pl.{col}=?'
                        params.append(val)
                sql+=')'
            if search:
                sql+=(' AND ' if has_filter else ' WHERE ')
                sql+='(k.phrase LIKE ? OR k.kind LIKE ? OR EXISTS (SELECT 1 FROM keyword_placements p2 WHERE p2.keyword_id=k.id AND (p2.category LIKE ? OR p2.subcategory LIKE ?)))'
                params.extend([f'%{search}%']*4)
            sql+=' ORDER BY k.priority DESC, k.id ASC'
            if limit:
                sql+=' LIMIT ?'
                params.append(limit)
            res=[dict(row) for row in c.execute(sql,params)]
            for r in res:
                r['sources']=json.loads(r['sources'])
                groups=[dict(x) for x in c.execute(
                    'SELECT category,major,subcategory FROM keyword_placements WHERE keyword_id=? ORDER BY category,major,subcategory',(r['id'],))]
                r['placements']=groups
                preferred=next((g for g in groups if (not category or g['category']==category) and
                    (not major or g['major']==major) and (not subcategory or g['subcategory']==subcategory)),
                    groups[0] if groups else {'category':'未分类','major':'other','subcategory':'未细分'})
                r.update(product_category=preferred['category'],major=preferred['major'],subcategory=preferred['subcategory'])
        return res

    def keywords_for_product(self, product, rows=None):
        """Reuse the appropriate category bank, leaving unknown classes unrestricted."""
        from .catalog import keyword_categories_for_product
        rows=list(rows) if rows is not None else self.keywords()
        choices=keyword_categories_for_product(product,
                    [p['category'] for row in rows for p in row.get('placements',[])])
        if not choices:return rows
        scoped=[row for row in rows if any(p['category'] in choices or p['category']=='未分类'
                    for p in row.get('placements',[]))]
        # Require enough terms for a two-longtail title; otherwise do not silently
        # starve the model of all candidates.
        longtails=sum(bool(row.get('kind')=='longtail' or
                    any(p['major']=='longtail' for p in row.get('placements',[]))) for row in scoped)
        return scoped if longtails>=2 else rows

    def keyword_tree(self):
        with self.conn() as c:
            return [dict(row) for row in c.execute("""SELECT category,major,subcategory,COUNT(*) AS count
                FROM keyword_placements GROUP BY category,major,subcategory
                ORDER BY category,major,subcategory""")]

    def add_keyword_placement(self, ids, category, major, subcategory):
        from .catalog import MAJORS
        if major not in MAJORS:raise ValueError('无效的关键词大类')
        if not category.strip() or not subcategory.strip():raise ValueError('品类和子类不能为空')
        with self.conn() as c:
            for id_ in dict.fromkeys(int(x) for x in ids):
                if c.execute('SELECT 1 FROM keywords WHERE id=?',(id_,)).fetchone():
                    c.execute("""INSERT OR IGNORE INTO keyword_placements
                        (keyword_id,category,major,subcategory) VALUES(?,?,?,?)""",
                        (id_,category.strip(),major,subcategory.strip()))

    def remove_keyword_placement(self, ids, category, major, subcategory):
        """Never remove a keyword's last category or its keyword record."""
        with self.conn() as c:
            for id_ in dict.fromkeys(int(x) for x in ids):
                count=c.execute('SELECT COUNT(*) FROM keyword_placements WHERE keyword_id=?',(id_,)).fetchone()[0]
                if count<=1:continue
                c.execute("""DELETE FROM keyword_placements WHERE
                    keyword_id=? AND category=? AND major=? AND subcategory=?""",
                    (id_,category,major,subcategory))

    def update_library_keyword_roles(self,library_id,keyword_ids,major,subcategory):
        """Edit word-role subsets only inside one selected source workbook."""
        from .catalog import MAJORS
        if major not in MAJORS:raise ValueError('词类必须是核心词、长尾词、属性词或其他之一')
        if not str(subcategory).strip():raise ValueError('关键词子类不可为空')
        ids=sorted({int(x) for x in keyword_ids})
        changed=0
        with self.conn() as c:
            if not c.execute('SELECT 1 FROM keyword_libraries WHERE id=?',(int(library_id),)).fetchone():
                raise ValueError('词库文件不存在')
            for word_id in ids:
                sources=[r['source'] for r in c.execute('''SELECT DISTINCT source
                   FROM keyword_library_items WHERE library_id=? AND keyword_id=?''',
                   (int(library_id),word_id)).fetchall()]
                if not sources:continue
                c.execute('DELETE FROM keyword_library_items WHERE library_id=? AND keyword_id=?',
                          (int(library_id),word_id))
                for source in sources:
                    c.execute('''INSERT OR IGNORE INTO keyword_library_items
                        (library_id,keyword_id,major,subcategory,source) VALUES(?,?,?,?,?)''',
                        (int(library_id),word_id,major,str(subcategory).strip(),source))
                changed+=1
        return changed

    def clear_keywords(self):
        with self.conn() as c:
            c.execute('DELETE FROM keyword_analysis')
            c.execute('DELETE FROM keyword_decisions')
            c.execute('DELETE FROM keyword_library_items')
            c.execute('DELETE FROM keyword_libraries')
            c.execute('DELETE FROM keyword_placements')
            c.execute('DELETE FROM keywords')

    def save_draft(self, sku, title, bullets, assigned, issues, approved=False):
        if approved and (assigned or {}).get('reference_only'):
            raise ValueError('待核词参考稿不能确认')
        with self.conn() as c:
            c.execute('''INSERT INTO drafts(sku,title,bullets,assigned,issues,approved,updated_at)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET title=excluded.title,
                bullets=excluded.bullets,assigned=excluded.assigned,issues=excluded.issues,
                approved=excluded.approved,updated_at=excluded.updated_at''',
                (sku,title,json.dumps(bullets,ensure_ascii=False),json.dumps(assigned,ensure_ascii=False),
                 json.dumps(issues,ensure_ascii=False),int(approved),timestamp()))

    def draft(self, sku):
        with self.conn() as c:
            r = c.execute('SELECT * FROM drafts WHERE sku=?',(sku,)).fetchone()
        if not r: return None
        d = dict(r)
        for k in ('bullets','assigned','issues'): d[k] = json.loads(d[k])
        d['approved'] = bool(d['approved'])
        return d

    def delete_draft(self, sku):
        return self.delete_drafts([sku])>0

    def delete_drafts(self, skus):
        """Bulk-delete generated drafts only, not products/images/keywords/tasks."""
        ids=list(dict.fromkeys(str(x).strip() for x in skus if str(x).strip()))
        if not ids:return 0
        with self.conn() as c:
            before=c.total_changes
            c.executemany('DELETE FROM drafts WHERE sku=?',[(x,) for x in ids])
            return c.total_changes-before

    def drafts(self, approved_only=False):
        with self.conn() as c:
            query = 'SELECT * FROM drafts' + (' WHERE approved=1' if approved_only else '') + ' ORDER BY sku'
            rows = [dict(r) for r in c.execute(query)]
        for r in rows:
            for k in ('bullets','assigned','issues'): r[k] = json.loads(r[k])
        return rows

    def approve(self, sku, value=True):
        if value and ((self.draft(sku) or {}).get('assigned') or {}).get('reference_only'):
            raise ValueError('待核词参考稿不能确认')
        with self.conn() as c: c.execute('UPDATE drafts SET approved=?,updated_at=? WHERE sku=?', (int(value),timestamp(),sku))

    def manual_approve_draft(self, sku, method='single_review', expected_title=None, expected_bullets=None):
        # Human approval may override soft semantic diagnostics, never the
        # global title structure, double-tail, cycle, terminal-core or length gates.
        from .title_global_v093 import TITLE_MIN, TITLE_MAX
        """Atomic highest-priority human approval for a PRESENT, SAVED title.

        Preserve the entire original diagnostic list. The approval is bound to
        a SHA-256 of the exact title and revoked on product/photo/field edits.
        A missing SKU, empty draft, or stale editor must never report success.
        """
        import hashlib
        with self.conn() as c:
            c.execute('BEGIN IMMEDIATE')
            product=c.execute('SELECT 1 FROM products WHERE sku=?',(sku,)).fetchone()
            draft=c.execute('SELECT * FROM drafts WHERE sku=?',(sku,)).fetchone()
            if product is None:raise ValueError('商品SKU不存在，不能人工确认')
            if draft is None:raise ValueError('该主体尚无已保存标题，不能人工确认')
            title=' '.join(str(draft['title'] or '').split())
            if not title:raise ValueError('该主体标题为空，不能人工确认')
            from .pair_contract import is_pair, errors, highlight_hash
            assigned=json.loads(draft['assigned'] or '{}')
            pair = is_pair(assigned)
            bullets = json.loads(draft['bullets'] or '[]')
            if pair and expected_bullets is not None and bullets != expected_bullets:
                raise ValueError('亮点已在其他操作中变化，请重新加载')
            if not pair and not TITLE_MIN<=len(title)<=TITLE_MAX:
                raise ValueError(f'标题必须为{TITLE_MIN}–{TITLE_MAX}字符，人工确认不能跳过统一硬性字符限制（当前{len(title)}）')
            if expected_title is not None and title!=' '.join(str(expected_title).split()):
                raise ValueError('标题已在其他操作中变化，请重新加载后再确认')
            issues=json.loads(draft['issues'] or '[]')
            from .universal_title_contract import validate_universal_title
            contract_errors=errors(title, bullets, assigned) if pair else validate_universal_title(title,assigned)
            if pair and any(str(x).startswith('错误：') for x in issues):
                raise ValueError('请先处理短标题或亮点中的错误')
            if contract_errors:
                raise ValueError('人工确认不能覆盖全品类标题结构硬规则：'+contract_errors[0])
            assigned['human_review']={
                'approved':True,'source':'manual_override','method':method,
                'approved_utc':timestamp(),
                'title_sha256':hashlib.sha256(title.encode('utf-8')).hexdigest(),
                'original_auto_issue_count':len(issues),
                'auto_issues_overridden_for_export':True,
                'diagnostics_retained':True,
            }
            if pair:
                assigned['human_review']['highlight_sha256'] = highlight_hash(bullets)
            c.execute('UPDATE drafts SET approved=1,assigned=?,updated_at=? WHERE sku=?',
                      (json.dumps(assigned,ensure_ascii=False),timestamp(),sku))
            return {'sku':sku,'title':title,'overridden_issues':len(issues)}

    def cached_stage(self, cache_key):
        with self.conn() as c:
            r=c.execute('SELECT payload FROM ai_cache WHERE cache_key=?',(cache_key,)).fetchone()
            return json.loads(r['payload']) if r else None

    def cache_stage(self, cache_key, stage, payload):
        with self.conn() as c:
            c.execute('INSERT OR REPLACE INTO ai_cache(cache_key,stage,payload,created_at) VALUES(?,?,?,?)',
                      (cache_key,stage,json.dumps(payload,ensure_ascii=False),timestamp()))

    def clear_ai_cache(self):
        with self.conn() as c:
            n=c.execute('SELECT COUNT(*) FROM ai_cache').fetchone()[0]
            c.execute('DELETE FROM ai_cache')
            return n

    def save_setting(self, key, val):
        with self.conn() as c:
            c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                      (key,str(val)))

    def setting(self, key, default=''):
        with self.conn() as c:
            r = c.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
            return r['value'] if r else default

    def create_task(self, skus, label):
        with self.conn() as c:
            now=timestamp()
            cur = c.execute('INSERT INTO tasks(label,status,total,created_at,updated_at) VALUES(?,?,?,?,?)',
                            (label,'运行中',len(skus),now,now))
            id_ = cur.lastrowid
            c.executemany('INSERT INTO task_items(task_id,sku,status) VALUES(?,?,?)',
                          [(id_,s,'等待') for s in skus])
            return id_

    def set_item(self, task_id, sku, status, error=''):
        with self.conn() as c:
            c.execute('UPDATE task_items SET status=?, error=? WHERE task_id=? AND sku=?',
                      (status,str(error)[:1000],task_id,sku))
            done, failed = c.execute('SELECT SUM(status=?),SUM(status=?) FROM task_items WHERE task_id=?',
                                     ('完成','失败',task_id)).fetchone()
            c.execute('UPDATE tasks SET done=?, failed=?, updated_at=? WHERE id=?',
                      (done or 0,failed or 0,timestamp(),task_id))

    def set_task_status(self, task_id, status):
        with self.conn() as c:
            c.execute('UPDATE tasks SET status=?, updated_at=? WHERE id=?',(status,timestamp(),task_id))

    def tasks(self):
        with self.conn() as c:
            return [dict(x) for x in c.execute('''SELECT tasks.*,
                (SELECT COUNT(*) FROM task_items WHERE task_id=tasks.id AND status='待核词') AS pending_terms
                FROM tasks ORDER BY id DESC LIMIT 100''')]

    def failed_skus(self, task_id):
        with self.conn() as c:
            return [r['sku'] for r in c.execute('SELECT sku FROM task_items WHERE task_id=? AND status=?',
                                                (task_id,'失败'))]

    def unfinished_skus(self, task_id):
        with self.conn() as c:
            return [r['sku'] for r in c.execute('SELECT sku FROM task_items WHERE task_id=? AND status IN (?,?,?)',
                                                (task_id,'等待','运行中','跳过'))]

    def add_example(self, sku, category, locale, title, highlight, rationale=''):
        if not title:raise ValueError('优秀范例大标题不能为空')
        with self.conn() as c:
            c.execute('INSERT OR IGNORE INTO golden_examples(category,locale,title,highlight,rationale,sku,created_at) VALUES(?,?,?,?,?,?,?)',
                      (category or '',locale or 'en_GB',title,highlight,rationale or '人工审核满意；请学习精准度和自然语序，不复制固定词组',sku,timestamp()))

    def examples(self, category='', locale='en_GB', limit=3):
        if not (category or '').strip():return []
        with self.conn() as c:
            rows=[dict(r) for r in c.execute('SELECT * FROM golden_examples WHERE locale=? AND lower(category)=lower(?) ORDER BY id DESC LIMIT ?',
                     (locale,category or '',limit))]
        # Never inject unrelated category examples; avoid overfitting to other product types.
        return rows

    def delete_example(self, id_):
        with self.conn() as c:c.execute('DELETE FROM golden_examples WHERE id=?',(id_,))

    def add_auxiliary_references(self, entries):
        with self.conn() as c:
            c.executemany('INSERT OR IGNORE INTO auxiliary_references(source,kind,content) VALUES(?,?,?)',
                  [(x['source'],x['kind'],x['content']) for x in entries])
        return len(entries)

    def auxiliary_references(self, limit=5000):
        with self.conn() as c:
            return [dict(x) for x in c.execute('SELECT source,kind,content FROM auxiliary_references ORDER BY id LIMIT ?',(limit,))]
