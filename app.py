import os, hmac, sqlite3, hashlib
from datetime import date, timedelta
import streamlit as st
import pandas as pd
from core import *
st.set_page_config(page_title="LANA & LONA | Quality",layout="wide",page_icon="💎")
password=os.getenv("APP_PASSWORD","")
if not password:
    st.error("Встановіть APP_PASSWORD"); st.stop()
if not st.session_state.get("authenticated"):
    with st.form("login"):
        st.title("LANA & LONA")
        p=st.text_input("Пароль",type="password")
        if st.form_submit_button("Увійти"):
            if hmac.compare_digest(p,password): st.session_state.authenticated=True; st.rerun()
            else: st.error("Невірний пароль")
    st.stop()
path=os.getenv("DB_PATH","quality.db")
os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
init(path)
def rows(sql,args=()):
    with connect(path) as c: return [dict(r) for r in c.execute(sql,args)]
def write(sql,args=()):
    with connect(path) as c: return c.execute(sql,args).lastrowid
st.title("LANA & LONA")
st.caption("SALES QUALITY CONTROL • Управлінська звітність")
if st.sidebar.button("Вийти"):
    st.session_state.clear(); st.rerun()
page=st.sidebar.radio("Розділи",["Управлінський контроль","Аналітика","Менеджери"])
people=rows("SELECT * FROM qc_people ORDER BY name")
names={p["id"]:p["name"] for p in people}
active=[p["id"] for p in people if p["active"]]
def person_label(x): return names.get(x,"Не вказано")
def report_label(r): return r["start"]+" — "+r["end"]
def card(e):
    with st.container(border=True):
        a,b=st.columns([1,1])
        with a:
            for im in rows("SELECT id,data FROM qc_images WHERE error=? ORDER BY id",(e["id"],)):
                st.image(im["data"],width=300)
                with st.expander("Збільшити скріншот"):
                    st.image(im["data"],use_container_width=True)
        with b:
            st.markdown("**Помилка №"+str(e["id"])+" · "+e["severity"]+"**")
            st.write(e["description"])
            if e["person"]: st.caption(person_label(e["person"]))
if page=="Менеджери":
    st.header("Менеджери")
    with st.form("newperson"):
        name=st.text_input("Ім’я")
        if st.form_submit_button("Додати"):
            try:
                if not name.strip(): raise ValueError("Вкажіть ім’я")
                write("INSERT INTO qc_people(name) VALUES(?)",(name.strip(),)); st.rerun()
            except (ValueError,sqlite3.IntegrityError): st.error("Вкажіть унікальне ім’я")
    for p in people:
        with st.form("person"+str(p["id"])):
            name=st.text_input("Ім’я",p["name"])
            enabled=st.checkbox("Активний",bool(p["active"]))
            if st.form_submit_button("Зберегти"):
                try:
                    if not name.strip(): raise ValueError()
                    write("UPDATE qc_people SET name=?,active=? WHERE id=?",(name.strip(),int(enabled),p["id"])); st.rerun()
                except (ValueError,sqlite3.IntegrityError): st.error("Вкажіть унікальне ім’я")
    st.stop()
reports=rows("SELECT * FROM qc_reports ORDER BY start DESC,end DESC")
if page=="Управлінський контроль":
    st.header(page)
    with st.form("create"):
        a,b=st.columns(2)
        start=a.date_input("Від",date.today()-timedelta(days=6))
        end=b.date_input("До",date.today())
        if st.form_submit_button("Сформувати звіт"):
            if start>end: st.error("Некоректний період")
            else:
                write("INSERT OR IGNORE INTO qc_reports(start,end) VALUES(?,?)",(str(start),str(end)))
                st.session_state["report_choice"]=rows("SELECT id FROM qc_reports WHERE start=? AND end=?",(str(start),str(end)))[0]["id"]; st.rerun()
if not reports:
    st.info("Спочатку сформуйте звіт"); st.stop()
lookup={r["id"]:r for r in reports}
rid=st.selectbox("Звіт",list(lookup),format_func=lambda x:report_label(lookup[x]),key="report_choice" if page=="Управлінський контроль" else "analytics_report")
errors=rows("SELECT * FROM qc_errors WHERE report=? ORDER BY id",(rid,))
if page=="Управлінський контроль":
    st.caption(f"Збережено помилок: {len(errors)}")
    tab,one,edit=st.tabs(["Імпорт PDF","Одна помилка","Збережені помилки"])
    with tab:
        version=st.session_state.get("upload_version",0)
        f=st.file_uploader("PDF: номери 1, 2, 3… окремими рядками",type=["pdf"],key=f"pdf{rid}_{version}")
        if f:
            raw=f.getvalue(); digest=hashlib.sha256(raw).hexdigest(); token=f"{rid}_{digest}"
            if rows("SELECT id FROM qc_imports WHERE report=? AND digest=?",(rid,digest)): st.warning("Цей PDF уже додано до звіту")
            else:
                if st.button("Розпізнати PDF",key="parse"+token):
                    try: st.session_state["draft"+token]=parse_pdf(raw)
                    except Exception as ex: st.error(str(ex))
                if "draft"+token in st.session_state:
                    items,warnings=st.session_state["draft"+token]
                    st.write(f"Знайдено карток: {len(items)}")
                    for w in warnings: st.warning(w)
                    for i,item in enumerate(items):
                        k=f"{token}_{i}"
                        with st.container(border=True):
                            st.markdown(f"**Помилка {item['number']}**")
                            a,b=st.columns(2)
                            for im in item["images"]: a.image(im,width=220)
                            item["description"]=b.text_area("Опис",item["description"],key="desc"+k)
                            item["severity"]=b.radio("Категорія",["Не розподілено"]+LEVELS,horizontal=True,key="sev"+k)
                    count=sum(x["severity"] in LEVELS for x in items)
                    st.progress(count/len(items),text=f"Розподілено {count} із {len(items)}")
                    for col,level in zip(st.columns(3),LEVELS):
                        with col:
                            st.subheader(level)
                            for x in items:
                                if x["severity"]==level: st.write(f"№{x['number']} · {x['description'][:100]}")
                    if st.button("Зберегти звіт",type="primary",disabled=count!=len(items)):
                        try:
                            save_batch(path,rid,items,raw,f.name)
                            del st.session_state["draft"+token]; st.session_state["upload_version"]=version+1; st.rerun()
                        except sqlite3.IntegrityError: st.error("Документ уже збережено")
    with one:
        with st.form("single"+str(rid),clear_on_submit=True):
            desc=st.text_area("Опис помилки")
            sev=st.radio("Категорія",LEVELS,horizontal=True)
            person=st.selectbox("Менеджер (необов’язково)",[None]+active,format_func=person_label)
            images=st.file_uploader("Скріншоти",type=["png","jpg","jpeg","webp"],accept_multiple_files=True)
            if st.form_submit_button("Додати помилку"):
                if not desc.strip() and not images: st.error("Додайте опис або скріншот")
                else:
                    save_batch(path,rid,[dict(description=desc,severity=sev,person=person,images=[x.getvalue() for x in images])]); st.rerun()
    with edit:
        for e in errors:
            with st.expander(f"№{e['id']} · {e['severity']} · {e['description'][:60]}"):
                card(e)
                with st.form("edit"+str(e["id"])):
                    desc=st.text_area("Опис",e["description"])
                    sev=st.selectbox("Категорія",LEVELS,index=LEVELS.index(e["severity"]))
                    opts=[None]+active
                    if e["person"] not in opts: opts.append(e["person"])
                    person=st.selectbox("Менеджер",opts,index=opts.index(e["person"]),format_func=person_label)
                    if st.form_submit_button("Зберегти зміни"):
                        write("UPDATE qc_errors SET description=?,severity=?,person=? WHERE id=?",(desc,sev,person,e["id"])); st.rerun()
                if st.checkbox("Підтвердити видалення",key="confirm"+str(e["id"])) and st.button("Видалити",key="delete"+str(e["id"])):
                    write("DELETE FROM qc_errors WHERE id=?",(e["id"],)); st.rerun()
else:
    st.header("Аналітика")
    labels=["Усі"]+LEVELS
    counts=[len(errors)]+[sum(e["severity"]==l for e in errors) for l in LEVELS]
    for col,l,n in zip(st.columns(4),labels,counts):
        if col.button(f"{l} · {n}",use_container_width=True): st.session_state["filter"]=l
        col.caption(f"{n/len(errors):.1%}" if errors else "0%")
    st.bar_chart(pd.Series(dict(zip(LEVELS,counts[1:]))))
    selected=st.session_state.get("filter","Усі")
    st.subheader(selected)
    for e in errors:
        if selected=="Усі" or e["severity"]==selected: card(e)
    assigned=[e for e in errors if e["person"] is not None]
    if assigned:
        st.subheader("Статистика менеджерів")
        for pid in sorted({e["person"] for e in assigned}):
            subset=[e for e in assigned if e["person"]==pid]
            with st.expander(f"{person_label(pid)} — {len(subset)} помилок"):
                st.write(" · ".join(f"{l}: {sum(e['severity']==l for e in subset)}" for l in LEVELS))
                for e in subset: card(e)
    st.subheader("Порівняння періодів")
    data=rows("SELECT r.start || ' — ' || r.end AS period,e.severity,COUNT(e.id) AS n FROM qc_reports r LEFT JOIN qc_errors e ON e.report=r.id GROUP BY r.id,e.severity ORDER BY r.start")
    if any(x["n"] for x in data):
        st.bar_chart(pd.DataFrame(data).pivot_table(index="period",columns="severity",values="n",fill_value=0))
