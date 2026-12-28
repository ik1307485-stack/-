import os, sqlite3, hmac, io, calendar, zipfile, csv
from datetime import date, timedelta
from PIL import Image
import streamlit as st
import pandas as pd

st.set_page_config(page_title='LANA & LONA | Sales Quality',page_icon='💎',layout='wide')
password=os.getenv('APP_PASSWORD','')
if not password:
    st.error('Встановіть APP_PASSWORD у змінних середовища.'); st.stop()
if not st.session_state.get('authenticated'):
    with st.form('login'):
        st.title('LANA & LONA'); p=st.text_input('Пароль',type='password')
        if st.form_submit_button('Увійти'):
            if hmac.compare_digest(p.encode(),password.encode()): st.session_state.authenticated=True; st.rerun()
            else: st.error('Невірний пароль')
    st.stop()
path=os.getenv('DB_PATH','quality.db'); os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
def connect():
    c=sqlite3.connect(path,timeout=15); c.execute('PRAGMA foreign_keys=ON'); return c
def run(sql,args=()):
    with connect() as c: c.execute(sql,args)
def read(sql,args=()):
    with connect() as c: return pd.read_sql_query(sql,c,params=args)
with connect() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS managers(name TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS reports_v4(id INTEGER PRIMARY KEY,title TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,notes TEXT DEFAULT '',CHECK(start<=end));
    CREATE TABLE IF NOT EXISTS errors_v4(id INTEGER PRIMARY KEY,report_id INTEGER NOT NULL REFERENCES reports_v4(id) ON DELETE CASCADE,day TEXT NOT NULL,manager TEXT NOT NULL,severity TEXT NOT NULL,title TEXT NOT NULL,description TEXT NOT NULL,recommendation TEXT DEFAULT '',client TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS images_v4(id INTEGER PRIMARY KEY,error_id INTEGER NOT NULL REFERENCES errors_v4(id) ON DELETE CASCADE,name TEXT NOT NULL,data BLOB NOT NULL);''')
LEVELS=['Важкі','Середні','Незначні']; ICONS=['🔴','🟠','⚪']; labels=dict(zip(LEVELS,ICONS))
def images(files):
    if len(files)>10: raise ValueError('Максимум 10 файлів')
    out=[]
    for f in files:
        b=f.getvalue()
        if len(b)>10*1024*1024: raise ValueError('Максимум 10 МБ на файл')
        with Image.open(io.BytesIO(b)) as im:
            if im.format not in ('PNG','JPEG','WEBP') or im.width*im.height>25000000: raise ValueError('Некоректне зображення')
            im.verify()
        out.append((f.name,b))
    return out
def save_images(c,eid,files):
    c.executemany('INSERT INTO images_v4(error_id,name,data) VALUES(?,?,?)',[(eid,n,b) for n,b in files])
def get_errors(rid): return read('SELECT * FROM errors_v4 WHERE report_id=? ORDER BY day DESC,id DESC',(rid,))
def metrics(df):
    cols=st.columns(4); cols[0].metric('Всього помилок',len(df))
    for col,l in zip(cols[1:],LEVELS): col.metric(labels[l]+' '+l,int((df.severity==l).sum()))
def summary(df):
    if df.empty: st.info('Помилок поки немає.'); return
    t=pd.crosstab(df.manager,df.severity).reindex(columns=LEVELS,fill_value=0); t['Всього']=t.sum(axis=1); st.dataframe(t,use_container_width=True)
def export_zip(df,report):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.txt',f'{report.title}\n{report.start} — {report.end}\n{report.notes}')
        safe=df.drop(columns=['report_id']).copy()
        for col in safe.select_dtypes(include='object'):
            safe[col]=safe[col].map(lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        z.writestr('errors.csv',safe.to_csv(index=False).encode('utf-8-sig'))
        with connect() as c:
            for eid in df.id:
                for sid,n,data in c.execute('SELECT id,name,data FROM images_v4 WHERE error_id=?',(int(eid),)):
                    z.writestr(f'error_{eid}/{sid}_{os.path.basename(n)}',data)
    return b.getvalue()
st.markdown('''<style>.block-container{max-width:1200px;padding-top:2rem}[data-testid="stMetric"]{border:1px solid #8884;border-radius:12px;padding:16px}</style>''',unsafe_allow_html=True)
st.title('LANA & LONA'); st.caption('SALES QUALITY CONTROL 4.0 • Звітність команди')
if st.sidebar.button('Вийти'): st.session_state.authenticated=False; st.rerun()
page=st.sidebar.radio('Розділи',['Головна','Звіти / архів','Додати помилку','Аналітика','Менеджери'])
ms=read('SELECT name FROM managers ORDER BY name').name.tolist(); reports=read('SELECT * FROM reports_v4 ORDER BY start DESC,id DESC')
def choose_report(key):
    if reports.empty: st.info('Спочатку створіть звіт у розділі «Звіти / архів».'); st.stop()
    lookup={int(r.id):r for r in reports.itertuples()}
    rid=st.selectbox('Звіт',list(lookup),format_func=lambda i:f'{lookup[i].title} | {lookup[i].start} — {lookup[i].end}',key=key)
    return lookup[rid]
if page=='Менеджери':
    st.header('Менеджери')
    with st.form('manager'):
        n=st.text_input('Ім’я'); submit=st.form_submit_button('Додати')
        if submit:
            if not n.strip() or n.strip().casefold() in [m.casefold() for m in ms]: st.error('Вкажіть унікальне ім’я')
            else: run('INSERT INTO managers VALUES(?)',(n.strip(),)); st.rerun()
    for m in ms:
        with st.expander(m):
            st.write('Зафіксовано помилок:',int(read('SELECT COUNT(*) n FROM errors_v4 WHERE manager=?',(m,)).iloc[0,0]))
            d=read('SELECT * FROM errors_v4 WHERE manager=?',(m,)); metrics(d)
            if not d.empty: st.dataframe(d[['day','severity','title','description']],hide_index=True)
elif page=='Звіти / архів':
    st.header('Звіти та архів')
    with st.expander('＋ Створити звіт',expanded=reports.empty):
        mode=st.radio('Період',['Пів місяця (1–15 / 16–кінець)','Місяць','14 днів','Довільний'],horizontal=True)
        anchor=st.date_input('Дата в періоді',date.today())
        last=calendar.monthrange(anchor.year,anchor.month)[1]
        if mode.startswith('Пів'): a=anchor.replace(day=1 if anchor.day<=15 else 16); b=anchor.replace(day=15 if anchor.day<=15 else last)
        elif mode=='Місяць': a=anchor.replace(day=1); b=anchor.replace(day=last)
        elif mode=='14 днів': a=anchor; b=a+timedelta(days=13)
        else: a=st.date_input('Від',anchor); b=st.date_input('До',anchor)
        st.caption(f'{a:%d.%m.%Y} — {b:%d.%m.%Y}')
        with st.form('report'):
            title=st.text_input('Назва',value='Звіт контролю якості'); notes=st.text_area('Загальні висновки')
            if st.form_submit_button('Створити звіт'):
                if a>b or not title.strip(): st.error('Перевірте назву та дати')
                else: run('INSERT INTO reports_v4(title,start,end,notes) VALUES(?,?,?,?)',(title.strip(),str(a),str(b),notes)); st.rerun()
    r=choose_report('archive'); df=get_errors(r.id)
    person=st.selectbox('Менеджер',['Уся команда']+sorted(set(ms)|set(df.manager)))
    if person!='Уся команда': df=df[df.manager==person]
    metrics(df); summary(df)
    with st.expander('Висновки звіту'):
        notes=st.text_area('Висновки',r.notes,key=f'notes{r.id}')
        if st.button('Зберегти висновки'): run('UPDATE reports_v4 SET notes=? WHERE id=?',(notes,r.id)); st.rerun()
    tabs=st.tabs([f'{labels[l]} {l} ({sum(df.severity==l)})' for l in LEVELS])
    for tab,l in zip(tabs,LEVELS):
        with tab:
            for e in df[df.severity==l].itertuples():
                with st.expander(f'{e.title} · {e.manager} · {e.day}'):
                    with connect() as c: pics=c.execute('SELECT id,name,data FROM images_v4 WHERE error_id=? ORDER BY id',(e.id,)).fetchall()
                    for sid,n,data in pics: st.image(data,caption=n,width=650)
                    st.markdown('**Опис помилки**'); st.write(e.description)
                    if e.recommendation: st.markdown('**Як потрібно було зробити**'); st.write(e.recommendation)
                    if e.client: st.caption('CRM: '+e.client)
                    if st.checkbox('Редагувати',key=f'edit{e.id}'):
                        with st.form(f'editform{e.id}'):
                            t=st.text_input('Назва',e.title); d=st.text_area('Опис',e.description); rec=st.text_area('Рекомендація',e.recommendation); sev=st.selectbox('Категорія',LEVELS,index=LEVELS.index(e.severity)); extra=st.file_uploader('Додати скріншоти',type=['png','jpg','jpeg','webp'],accept_multiple_files=True); remove=st.multiselect('Видалити скріншоти',[p[0] for p in pics],format_func=lambda x:next(p[1] for p in pics if p[0]==x))
                            if st.form_submit_button('Зберегти зміни'):
                                try:
                                    if not t.strip() or not d.strip(): raise ValueError('Заповніть назву й опис')
                                    prepared=images(extra)
                                    with connect() as c:
                                        c.execute('UPDATE errors_v4 SET title=?,description=?,recommendation=?,severity=? WHERE id=?',(t,d,rec,sev,e.id)); c.executemany('DELETE FROM images_v4 WHERE id=? AND error_id=?',[(x,e.id) for x in remove]); save_images(c,e.id,prepared)
                                    st.rerun()
                                except Exception as ex: st.error(str(ex))
                    if st.checkbox('Підтвердити видалення помилки',key=f'confirm{e.id}') and st.button('Видалити',key=f'del{e.id}'): run('DELETE FROM errors_v4 WHERE id=?',(e.id,)); st.rerun()
    st.download_button('Завантажити звіт зі скріншотами (ZIP)',export_zip(df,r),f'report_{r.id}.zip','application/zip')
elif page=='Додати помилку':
    st.header('Нова помилка'); r=choose_report('add')
    if not ms: st.info('Додайте менеджера.'); st.stop()
    if st.session_state.pop('saved',False): st.success('Помилку збережено')
    with st.form('error',clear_on_submit=True):
        a,b=st.columns(2); m=a.selectbox('Менеджер',ms); day=b.date_input('Дата',min(max(date.today(),date.fromisoformat(r.start)),date.fromisoformat(r.end)),min_value=date.fromisoformat(r.start),max_value=date.fromisoformat(r.end)); sev=st.radio('Категорія',LEVELS,format_func=lambda x:labels[x]+' '+x,horizontal=True); t=st.text_input('Назва помилки'); files=st.file_uploader('Скріншоти',type=['png','jpg','jpeg','webp'],accept_multiple_files=True); d=st.text_area('Опис помилки'); rec=st.text_area('Як потрібно було зробити (необов’язково)'); client=st.text_input('ID клієнта (необов’язково)')
        if st.form_submit_button('Зберегти помилку',type='primary'):
            try:
                if not t.strip() or not d.strip(): raise ValueError('Заповніть назву й опис')
                prepared=images(files)
                with connect() as c:
                    cur=c.execute('INSERT INTO errors_v4(report_id,day,manager,severity,title,description,recommendation,client) VALUES(?,?,?,?,?,?,?,?)',(r.id,str(day),m,sev,t,d,rec,client)); save_images(c,cur.lastrowid,prepared)
                st.session_state.saved=True; st.rerun()
            except Exception as ex: st.error(str(ex))
elif page=='Головна':
    st.header('Огляд звіту'); r=choose_report('home'); df=get_errors(r.id); metrics(df); st.subheader('Результати менеджерів'); summary(df); st.write(r.notes)
else:
    st.header('Порівняння звітів'); df=read('SELECT * FROM errors_v4'); person=st.selectbox('Менеджер',['Уся команда']+ms)
    if person!='Уся команда': df=df[df.manager==person]
    rows=[]
    for r in reports.sort_values(['start','id']).itertuples():
        subset=df[df.report_id==r.id]; rows.append({'Період':f'{r.start} — {r.end} (#{r.id})',**{l:int(sum(subset.severity==l)) for l in LEVELS}})
    if rows:
        table=pd.DataFrame(rows).set_index('Період'); st.bar_chart(table,stack=False); st.dataframe(table.assign(Всього=table.sum(axis=1))); st.caption('Порівнюються кількості зафіксованих помилок, а не рівень якості. Періоди можуть перетинатися.')
    else: st.info('Створіть перший звіт.')
