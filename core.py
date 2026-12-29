import sqlite3, re, hashlib
import fitz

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
    result=[]; current=None; expected=1; warnings=[]
    with fitz.open(stream=raw,filetype="pdf") as doc:
        if len(doc)>150: raise ValueError("Максимум 150 сторінок")
        for page in doc:
            blocks=page.get_text("dict",sort=True)["blocks"]
            for b in blocks:
                if b["type"]==1:
                    if current is not None: current["images"].append(b["image"])
                    else: warnings.append("Зображення перед першим номером")
                    continue
                for line in b.get("lines",[]):
                    s="".join(x["text"] for x in line["spans"]).strip()
                    m=re.fullmatch(r"(?:Помилка\s*№?\s*)?(\d{1,3})[.)]?",s,re.I)
                    if m and int(m.group(1))==expected:
                        current={"number":expected,"description":"","images":[]}; result.append(current); expected+=1
                    elif s and current is not None:
                        current["description"]+=s+"\n"
                    elif s: warnings.append("Текст перед першим номером: "+s[:80])
    if not result: raise ValueError("Не знайдено номер 1. Номери мають бути окремими текстовими рядками.")
    return result,list(dict.fromkeys(warnings))

def save_batch(path,report,items,raw=None,filename=None):
    with connect(path) as c:
        source=None
        if raw is not None:
            source=c.execute("INSERT INTO qc_imports(report,digest,filename,pdf) VALUES(?,?,?,?)",(report,hashlib.sha256(raw).hexdigest(),filename,raw)).lastrowid
        for item in items:
            if item["severity"] not in LEVELS: raise ValueError("Розподіліть усі картки")
            eid=c.execute("INSERT INTO qc_errors(report,severity,description,person,source) VALUES(?,?,?,?,?)",(report,item["severity"],item["description"],item.get("person"),source)).lastrowid
            c.executemany("INSERT INTO qc_images(error,data) VALUES(?,?)",[(eid,x) for x in item["images"]])
