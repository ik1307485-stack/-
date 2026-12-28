import os, sqlite3, hmac, io, zipfile, calendar
from datetime import date, timedelta
import pandas as pd
import streamlit as st

st.set_page_config(page_title='LANA & LONA | Quality',page_icon='💎',layout='wide')
password=os.getenv('APP_PASSWORD','')
if not password: st.error('Встановіть APP_PASSWORD.'); st.stop()
if not st.session_state.get('authenticated'):
    with st.form('login'):
        st.title('LANA & LONA'); p=st.text_input('Пароль',type='password'); ok=st.form_submit_button('Увійти')
    if ok:
        if hmac.compare_digest(p.encode(),password.encode()): st.session_state.authenticated=True; st.rerun()
        else: st.error('Невірний пароль')
    st.stop()
path=os.getenv('DB_PATH','quality.db'); os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
def db(sql,args=(),read=False):
    with sqlite3.connect(path,timeout=20) as c:
        if read: return pd.read_sql_query(sql,c,params=args)
        c.execute(sql,args)
db('CREATE TABLE IF NOT EXISTS managers(name TEXT PRIMARY KEY)')
db('CREATE TABLE IF NOT EXISTS quality_documents_v5(id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, title TEXT NOT NULL, severity TEXT NOT NULL, manager TEXT, filename TEXT NOT NULL, data BLOB NOT NULL)')
levels=['Важка','Середня','Незначна','Не класифіковано']; icons=['🔴','🟠','⚪','📂']; labels=dict(zip(levels,icons))
ms=db('SELECT name FROM managers ORDER BY name',read=True).name.tolist(); choices=['Без прив’язки']+ms
st.markdown('<style>.block-container{max-width:1200px;padding-top:2rem}[data-testid="stMetric"]{border:1px solid #8884;border-radius:12px;padding:16px}</style>',unsafe_allow_html=True)
st.title('LANA & LONA'); st.caption('SALES QUALITY MANAGEMENT • 5.0')
page=st.sidebar.radio('Розділи',['Загальна статистика','Управлінський контроль','База помилок','Звітність','Менеджери'])
if st.sidebar.button('Вийти'): st.session_state.authenticated=False; st.rerun()

def period():
    today=date.today(); month=st.date_input('Місяць (оберіть будь-який день)',today); first=month.replace(day=1); last=month.replace(day=calendar.monthrange(month.year,month.month)[1]); mode=st.radio('Період',['Місяць','1–15 число','16–кінець місяця','Останні 14 днів','Довільний'],horizontal=True)
    a,b=first,last
    if mode=='1–15 число': b=first.replace(day=15)
    elif mode=='16–кінець місяця': a=first.replace(day=16)
    elif mode=='Останні 14 днів': a,b=today-timedelta(days=13),today
    elif mode=='Довільний': a=st.date_input('Від',first); b=st.date_input('До',today)
    if a>b: st.error('Некоректний період'); st.stop()
    return a,b

def records(a=None,b=None):
    sql='SELECT id,day,title,severity,manager,filename FROM quality_documents_v5'; args=()
    if a is not None: sql+=' WHERE day BETWEEN ? AND ?'; args=(str(a),str(b))
    return db(sql+' ORDER BY day DESC,id DESC',args,True)

def stats(df):
    cols=st.columns(5); cols[0].metric('Усього файлів',len(df))
    for i,s in enumerate(levels): cols[i+1].metric(labels[s]+' '+s,int(df.severity.eq(s).sum()))
    if not df.empty:
        st.bar_chart(df.severity.value_counts().reindex(levels,fill_value=0))
        d=df.copy(); d['Період']=d.day.map(lambda x:x[:7]+(' / 01–15' if int(x[8:10])<=15 else ' / 16–кінець')); st.subheader('Динаміка за півмісяцями'); st.bar_chart(pd.crosstab(d['Період'],d.severity).reindex(columns=levels,fill_value=0))
        if d.manager.notna().any():
            st.subheader('По менеджерах'); st.dataframe(pd.crosstab(d.manager.fillna('Без прив’язки'),d.severity).reindex(columns=levels,fill_value=0),use_container_width=True)

def blob(i): return db('SELECT data FROM quality_documents_v5 WHERE id=?',(int(i),),True).iloc[0,0]
def preview(name,raw):
    ext=name.rsplit('.',1)[-1].lower()
    try:
        if ext in ['png','jpg','jpeg','webp']: st.image(raw)
        elif ext=='pdf':
            import fitz
            with fitz.open(stream=raw,filetype='pdf') as doc:
                st.caption(f'Сторінок: {len(doc)}'); p=st.number_input('Сторінка PDF',1,max(1,len(doc)),1,key='pdf_'+str(st.session_state.get('preview_id'))); st.image(doc[p-1].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).tobytes('png'))
        elif ext=='txt': st.text(raw.decode('utf-8-sig',errors='replace'))
        elif ext=='docx':
            from docx import Document
            doc=Document(io.BytesIO(raw)); st.caption('Текстовий перегляд; оригінальне оформлення та зображення — у файлі для завантаження.'); st.text('\n'.join(p.text for p in doc.paragraphs))
    except Exception as e: st.warning('Перегляд недоступний. Завантажте оригінал.')

def listing(df,edit=True):
    if df.empty: st.info('Немає документів.'); return
    for s in levels:
        group=df[df.severity==s]; st.subheader(f'{labels[s]} {s} · {len(group)}')
        for r in group.itertuples():
            with st.container(border=True):
                st.write(f'**{r.title}**'); st.caption(f'{r.day} · {r.filename} · {r.manager or "Без прив’язки"}')
                if st.button('Відкрити / закрити',key=f'open{r.id}'): st.session_state.preview_id=None if st.session_state.get('preview_id')==r.id else r.id
                if st.session_state.get('preview_id')==r.id:
                    raw=blob(r.id); preview(r.filename,raw); st.download_button('Завантажити оригінал',raw,r.filename,key=f'dl{r.id}')
                    if edit:
                        with st.form(f'edit{r.id}'):
                            title=st.text_input('Назва',r.title); day=st.date_input('Дата',date.fromisoformat(r.day)); sev=st.selectbox('Категорія',levels,index=levels.index(r.severity)); m=st.selectbox('Менеджер',choices,index=choices.index(r.manager) if r.manager in choices else 0); save=st.form_submit_button('Зберегти зміни')
                        if save: db('UPDATE quality_documents_v5 SET title=?,day=?,severity=?,manager=? WHERE id=?',(title.strip() or r.filename,str(day),sev,None if m==choices[0] else m,r.id)); st.rerun()
                        if st.checkbox('Підтверджую видалення',key=f'confirm{r.id}') and st.button('Видалити файл',key=f'del{r.id}'): db('DELETE FROM quality_documents_v5 WHERE id=?',(r.id,)); st.session_state.preview_id=None; st.rerun()

if page=='Управлінський контроль':
    st.header('Додати готовий документ'); st.caption('Один файл = одна помилка. Менеджер та назва необов’язкові.')
    if st.session_state.pop('saved',False): st.success('Документи збережено.')
    with st.form('upload'+str(st.session_state.get('version',0))):
        files=st.file_uploader('Файли',type=['pdf','docx','txt','png','jpg','jpeg','webp'],accept_multiple_files=True); title=st.text_input('Назва (для одного файлу)'); day=st.date_input('Дата',date.today()); sev=st.radio('Категорія',levels,index=3,format_func=lambda x:labels[x]+' '+x); m=st.selectbox('Менеджер (необов’язково)',choices); save=st.form_submit_button('Зберегти',type='primary')
    if save:
        if not files: st.error('Додайте файл.')
        elif any(f.size>25*1024*1024 or f.size==0 for f in files) or sum(f.size for f in files)>100*1024*1024: st.error('Максимум 25 МБ на файл та 100 МБ за раз; порожні файли не дозволені.')
        else:
            with sqlite3.connect(path,timeout=20) as c:
                c.executemany('INSERT INTO quality_documents_v5(day,title,severity,manager,filename,data) VALUES(?,?,?,?,?,?)',[(str(day),title.strip() if len(files)==1 and title.strip() else f.name,sev,None if m==choices[0] else m,f.name,f.getvalue()) for f in files])
            st.session_state.version=st.session_state.get('version',0)+1; st.session_state.saved=True; st.rerun()
elif page=='Менеджери':
    st.header('Менеджери'); st.caption('Необов’язкова функція. Загальна статистика працює без менеджерів.')
    with st.form('manager'):
        name=st.text_input('Ім’я'); add=st.form_submit_button('Додати')
    if add:
        if not name.strip() or name.strip().casefold() in [x.casefold() for x in ms] or name.strip()==choices[0]: st.error('Вкажіть унікальне ім’я.')
        else: db('INSERT INTO managers(name) VALUES(?)',(name.strip(),)); st.rerun()
    for m in ms: st.write(m, '—',len(records().query('manager == @m')),'помилок')
elif page=='База помилок':
    st.header('База помилок'); df=records(); q=st.text_input('Пошук за назвою файлу або помилки'); selected=st.multiselect('Категорії',levels,default=levels); df=df[df.severity.isin(selected)]
    if q: df=df[df.title.str.contains(q,case=False,regex=False)|df.filename.str.contains(q,case=False,regex=False)]
    listing(df)
else:
    st.header(page); a,b=period(); df=records(a,b); who=st.selectbox('Показати',['Уся команда','Без прив’язки']+ms)
    if who=='Без прив’язки': df=df[df.manager.isna()]
    elif who!='Уся команда': df=df[df.manager==who]
    st.caption(f'{a:%d.%m.%Y} — {b:%d.%m.%Y}'); stats(df)
    prev=records(a-(b-a)-timedelta(days=1),a-timedelta(days=1))
    if who=='Без прив’язки': prev=prev[prev.manager.isna()]
    elif who!='Уся команда': prev=prev[prev.manager==who]
    st.subheader('Порівняння з попереднім рівним періодом'); st.dataframe(pd.DataFrame({'Попередній':prev.severity.value_counts(),'Поточний':df.severity.value_counts()}).reindex(levels).fillna(0).astype(int).assign(Зміна=lambda x:x['Поточний']-x['Попередній']))
    if page=='Звітність':
        listing(df,False)
        if st.button('Підготувати ZIP звіту'):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                export=df.copy()
                for col in ['title','manager','filename']:
                    export[col]=export[col].map(lambda x:"'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x)
                z.writestr('report.csv',export.to_csv(index=False).encode('utf-8-sig'))
                for r in df.itertuples(): z.writestr(f'{r.severity}/{r.id}_{os.path.basename(r.filename).replace(chr(92),"_")}',blob(r.id))
            st.download_button('Завантажити звіт',buf.getvalue(),f'report_{a}_{b}.zip','application/zip')
