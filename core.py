import sqlite3, re, hashlib
import fitz

PENDING = "Не розподілено"
LEVELS = ["Важкі", "Середні", "Незначні"]

def connect(path):
    c=sqlite3.connect(path, timeout=20)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init(path):
    with connect(path) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS managers(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS qc_people(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS qc_reports(id INTEGER PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL, UNIQUE(start,end));
        CREATE TABLE IF NOT EXISTS qc_imports(id INTEGER PRIMARY KEY, report INTEGER REFERENCES qc_reports(id), digest TEXT, filename TEXT, pdf BLOB, UNIQUE(report,digest));
        CREATE TABLE IF NOT EXISTS qc_errors(id INTEGER PRIMARY KEY, report INTEGER NOT NULL REFERENCES qc_reports(id), severity TEXT NOT NULL, description TEXT, person INTEGER REFERENCES qc_people(id), source INTEGER REFERENCES qc_imports(id), created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS qc_images(id INTEGER PRIMARY KEY, error INTEGER REFERENCES qc_errors(id) ON DELETE CASCADE, data BLOB NOT NULL);
        INSERT OR IGNORE INTO qc_people(name) SELECT name FROM managers;
        """)

def parse_pdf(raw):
    result=[]; current=None; warnings=[]; closed=False; last_marker=None
    def new():
        nonlocal current, closed
        current={"number":len(result)+1,"description":"","images":[],"pages":[]}
        result.append(current); closed=False
    with fitz.open(stream=raw,filetype="pdf") as doc:
        if len(doc)>150: raise ValueError("Максимум 150 сторінок")
        for page in doc:
            events=[]
            for info in page.get_image_info():
                rect=fitz.Rect(info["bbox"]) & page.rect
                if rect.width>=35 and rect.height>=35: events.append((rect.y0,0,rect))
            for block in page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
                for line in block.get("lines",[]):
                    text="".join(x["text"] for x in line["spans"]).strip().replace("ĸ","к")
                    if text: events.append((line["bbox"][1],1,text))
            for _,kind,value in sorted(events,key=lambda e:(e[0],e[1])):
                if kind==0:
                    if current is None or closed: new()
                    pix=page.get_pixmap(matrix=fitz.Matrix(2,2),clip=value,alpha=False)
                    current["images"].append(pix.tobytes("png"))
                    current["pages"].append(page.number+1)
                else:
                    marker=re.fullmatch(r"(?:Помилка\s*№?\s*)?(\d{1,3})[.)]?",value,re.I)
                    if marker:
                        n=int(marker.group(1))
                        if n==last_marker: warnings.append(f"Повтор номера {n}: перевірте межі карток")
                        last_marker=n
                        if current and current["images"]: closed=True
                    else:
                        if current is None: new()
                        current["description"]+=value+"\n"
                        closed=True
    result=[x for x in result if x["images"] or x["description"].strip()]
    for i,x in enumerate(result,1): x["number"]=i
    if not result: raise ValueError("Не знайдено скріншотів або тексту")
    warnings.append("Без номерів скріншоти до наступного опису об’єднуються автоматично. Перевірте межі карток перед збереженням.")
    return result,warnings

def save_batch(path,report,items,raw=None,filename=None):
    with connect(path) as c:
        source=None
        if raw is not None:
            source=c.execute("INSERT INTO qc_imports(report,digest,filename,pdf) VALUES(?,?,?,?)",(report,hashlib.sha256(raw).hexdigest(),filename,raw)).lastrowid
        for item in items:
            if item["severity"] not in LEVELS+[PENDING]: raise ValueError("Розподіліть усі картки")
            eid=c.execute("INSERT INTO qc_errors(report,severity,description,person,source) VALUES(?,?,?,?,?)",(report,item["severity"],item["description"],item.get("person"),source)).lastrowid
            c.executemany("INSERT INTO qc_images(error,data) VALUES(?,?)",[(eid,x) for x in item["images"]])


def delete_reports(path, report=None):
    with connect(path) as c:
        c.execute("BEGIN IMMEDIATE")
        where = " WHERE report=?" if report is not None else ""
        args = (report,) if report is not None else ()
        c.execute("DELETE FROM qc_errors"+where,args)
        c.execute("DELETE FROM qc_imports"+where,args)
        c.execute("DELETE FROM qc_reports"+(" WHERE id=?" if report is not None else ""),args)

def backup_bytes(path):
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)/"backup.db"
        from contextlib import closing
        with closing(connect(path)) as src, closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
        return target.read_bytes()
