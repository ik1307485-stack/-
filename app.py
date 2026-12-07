import os, sqlite3, json, hmac, io
from datetime import date, timedelta
from PIL import Image
import pandas as pd
import streamlit as st

st.set_page_config(page_title='LANA & LONA | Sales Quality', page_icon='💎', layout='wide')
CRITERIA = ['Швидкість відповіді','Грамотність та стиль','Персоналізація','Виявлення потреб','Презентація продукту','Експертність','Робота із запереченнями','Ініціативність','Наступний крок','Повторна комунікація']
ERRORS = ['Клієнт без відповіді','Неправильна ціна або інформація','Проігноровано готовність замовити','Некоректна комунікація','Не виконано обіцянку','Не здійснено повторний контакт','Помилка в CRM']
TYPES = ['Новий запит','Активний клієнт','Потенційний клієнт','Втрачений клієнт','Оформлене замовлення','Повторна комунікація']
password = os.getenv('APP_PASSWORD','')
if not password:
    st.error('Задайте змінну середовища APP_PASSWORD перед запуском.'); st.stop()
if not st.session_state.get('authenticated'):
    with st.form('login'):
        st.title('LANA & LONA'); p = st.text_input('Пароль',type='password'); login=st.form_submit_button('Увійти')
    if login:
        if hmac.compare_digest(p.encode(),password.encode()): st.session_state.authenticated=True; st.rerun()
        else: st.error('Невірний пароль')
    st.stop()
path=os.getenv('DB_PATH','quality.db')
os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
def db(sql,args=(),read=False):
    with sqlite3.connect(path,timeout=15) as c:
        if read: return pd.read_sql_query(sql,c,params=args)
        c.execute(sql,args)
db('CREATE TABLE IF NOT EXISTS managers (name TEXT PRIMARY KEY)')
db('CREATE TABLE IF NOT EXISTS audits (id INTEGER PRIMARY KEY, day TEXT, manager TEXT, client TEXT, kind TEXT, scores TEXT, score REAL, errors TEXT, comment TEXT, recommendation TEXT)')
db('CREATE TABLE IF NOT EXISTS screenshots (id INTEGER PRIMARY KEY, audit_id INTEGER NOT NULL, name TEXT NOT NULL, data BLOB NOT NULL)')
def prepare_images(files):
    result=[]
    if len(files)>10: raise ValueError('Максимум 10 скріншотів за одне завантаження.')
    for f in files:
        raw=f.getvalue()
        if len(raw)>10*1024*1024: raise ValueError('Максимум 10 МБ на файл.')
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG','JPEG','WEBP') or im.width*im.height>25000000: raise ValueError('Непідтримуване або надто велике зображення.')
            im.verify()
        result.append((f.name,raw))
    return result

def store_images(c,audit_id,images):
    c.executemany('INSERT INTO screenshots(audit_id,name,data) VALUES (?,?,?)',[(audit_id,n,b) for n,b in images])

st.markdown("""<style>.block-container{max-width:1250px;padding-top:2rem} [data-testid="stMetric"]{border:1px solid #8884;border-radius:12px;padding:16px} </style>""",unsafe_allow_html=True)
st.title('LANA & LONA'); st.caption('SALES QUALITY CONTROL 3.0 • Внутрішній аудит')
if st.sidebar.button('Вийти'): st.session_state.authenticated=False; st.rerun()
page=st.sidebar.radio('Розділи',['Аналітика','Нова перевірка','Історія','Критичні помилки','Менеджери'])
ms=db('SELECT name FROM managers ORDER BY name',read=True).name.tolist()
GUIDES=['Дотримання погодженого часу відповіді у робочі години.','Грамотність, ввічливість, професійний тон.','Врахування імені та контексту, без шаблонних відповідей.','З’ясування побажань, термінів, параметрів виробу.','Пояснення цінності, гарантії, матеріалів та переваг.','Коректність ціни, термінів та характеристик.','Відповідь на сумніви без тиску на клієнта.','Менеджер веде діалог, а не лише відповідає.','Погоджено консультацію, прорахунок або іншу дію.','Повторний контакт у погоджений термін, якщо він настав.']
def status(v):
    return '🟢 Якісно' if v>=85 else '🔵 Задовільно' if v>=70 else '🔴 Потребує покращення'
def add_manager(name):
    with sqlite3.connect(path,timeout=15) as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT COUNT(*) FROM managers').fetchone()[0]>=6: return False
        if c.execute('SELECT 1 FROM managers WHERE lower(name)=lower(?)',(name,)).fetchone(): return False
        c.execute('INSERT INTO managers VALUES (?)',(name,)); return True
if page=='Менеджери':
    st.header('Менеджери')
    st.metric('Менеджерів у команді',f'{len(ms)} / 6')
    with st.form('add'):
        name=st.text_input('Ім’я менеджера'); add=st.form_submit_button('Додати',disabled=len(ms)>=6)
    if add:
        if name.strip() and add_manager(name.strip()): st.rerun()
        else: st.warning('Вкажіть унікальне ім’я. Максимум 6 менеджерів.')
    for m in ms:
        count=int(db('SELECT COUNT(*) AS n FROM audits WHERE manager=?',(m,),True).iloc[0,0])
        with st.expander(f'{m} · {count} перевірок'):
            new=st.text_input('Змінити ім’я',value=m,key='rename'+m)
            if st.button('Зберегти ім’я',key='save'+m):
                new=new.strip()
                if not new or (new!=m and new.casefold() in [x.casefold() for x in ms]): st.error('Ім’я порожнє або вже існує.')
                else:
                    with sqlite3.connect(path) as c:
                        c.execute('UPDATE managers SET name=? WHERE name=?',(new,m)); c.execute('UPDATE audits SET manager=? WHERE manager=?',(new,m))
                    st.rerun()
            if count==0 and st.button('Видалити менеджера без перевірок',key='remove'+m):
                db('DELETE FROM managers WHERE name=? AND NOT EXISTS (SELECT 1 FROM audits WHERE manager=?)',(m,m)); st.rerun()
elif page=='Нова перевірка':
    st.header('Нова перевірка')
    if not ms: st.info('Спочатку додайте менеджера у відповідному розділі.'); st.stop()
    version=st.session_state.get('form_version',0)
    a,b=st.columns(2)
    manager=a.selectbox('Менеджер',ms); day=b.date_input('Дата перевірки',date.today()); client=a.text_input('ID клієнта в CRM',key=f'client{version}'); kind=b.selectbox('Тип переписки',TYPES)
    st.caption('0 — не виконано; 5 — частково; 10 — повністю. Н/З — не застосовується.')
    version=st.session_state.get('form_version',0)
    scores=[]
    for i,c in enumerate(CRITERIA):
        scores.append(st.selectbox(f'{i+1}. {c}',['—','Н/З']+list(range(11)),key=f's{version}_{i}',help=GUIDES[i]))
    valid=[x for x in scores if isinstance(x,int)]
    score=round(sum(valid)/len(valid)*10,1) if valid else 0
    st.metric('Загальна оцінка',f'{score:g}%' if valid else '—')
    if valid: st.write(status(score)); st.progress(score/100)
    st.caption(f'Оцінено {sum(x!="—" for x in scores)} з 10 критеріїв. Н/З не впливає на бал.')
    errors=st.multiselect('Критичні помилки',ERRORS,key=f'e{version}')
    if errors: st.warning('Є критичні помилки — зафіксуйте обставини та рекомендації.')
    comment=st.text_area('Опис помилок',key=f'c{version}'); recommendation=st.text_area('Рекомендації',key=f'r{version}')
    st.subheader('Скріншоти переписки')
    uploads=st.file_uploader('Додайте скріншоти (необов’язково)',type=['png','jpg','jpeg','webp'],accept_multiple_files=True,key=f'uploads{version}')
    images=[]; image_ok=True
    try:
        images=prepare_images(uploads)
        for n,b in images: st.image(b,caption=n,width=300)
    except Exception as e:
        image_ok=False; st.error(f'Не вдалося прочитати зображення: {e}')
    if st.button('Зберегти перевірку',type='primary',disabled=not(image_ok and client.strip() and valid and '—' not in scores and (not errors or (comment.strip() and recommendation.strip())))):
        with sqlite3.connect(path,timeout=15) as c:
            cursor=c.execute('INSERT INTO audits(day,manager,client,kind,scores,score,errors,comment,recommendation) VALUES (?,?,?,?,?,?,?,?,?)',(str(day),manager,client.strip(),kind,json.dumps(scores,ensure_ascii=False),score,json.dumps(errors,ensure_ascii=False),comment,recommendation))
            store_images(c,cursor.lastrowid,images)
        st.session_state.form_version=version+1; st.session_state.saved=True; st.rerun()
    if st.session_state.pop('saved',False): st.success('Перевірку збережено. Можна починати наступну перевірку.')
else:
    st.header(page)
    period=st.radio('Період',['Сьогодні','7 днів','Поточний місяць','Увесь час','Свій період'],index=2,horizontal=True)
    default_start={'Сьогодні':date.today(),'7 днів':date.today()-timedelta(days=6),'Поточний місяць':date.today().replace(day=1),'Увесь час':date(2000,1,1),'Свій період':date.today().replace(day=1)}[period]
    a,b,c=st.columns(3); start=a.date_input('Від',default_start,key='start'+period,disabled=period!='Свій період'); end=b.date_input('До',date.today(),key='end'+period,disabled=period!='Свій період'); chosen=c.multiselect('Менеджери',ms)
    if start>end: st.error('Некоректний період'); st.stop()
    df=db('SELECT * FROM audits WHERE day BETWEEN ? AND ? ORDER BY day DESC,id DESC',(str(start),str(end)),True)
    if chosen: df=df[df.manager.isin(chosen)]
    if df.empty: st.info('За цей період перевірок немає.'); st.stop()
    df['error_list']=df.errors.map(json.loads); df['error_count']=df.error_list.map(len)
    df['has_error']=df.error_count.gt(0)
    if page=='Аналітика':
        a,b,c,d=st.columns(4); a.metric('Перевірено',len(df)); b.metric('Середня оцінка',f'{df.score.mean():.1f}%'); c.metric('Критичних помилок',int(df.error_count.sum())); d.metric('Переписки з критичними помилками',f'{df.has_error.mean()*100:.1f}%')
        summary=df.groupby('manager').agg(Перевірок=('id','count'),Оцінка=('score','mean'),Помилок=('error_count','sum')).round(1)
        st.subheader('Результати менеджерів')
        summary['Частка з критичними, %']=df.groupby('manager').has_error.mean().mul(100).round(1)
        summary=summary.reindex(chosen or ms)
        summary['Перевірок']=summary['Перевірок'].fillna(0).astype(int)
        summary['Статус']=summary['Оцінка'].map(lambda x:status(x) if pd.notna(x) else 'Немає перевірок')
        st.dataframe(summary,use_container_width=True); st.bar_chart(summary['Оцінка'].dropna())
        st.subheader('Щоденний контроль')
        target=st.number_input('План перевірок на менеджера за день',1,30,3)
        today=db('SELECT manager,COUNT(*) AS n FROM audits WHERE day=? GROUP BY manager',(str(date.today()),),True).set_index('manager').n
        for m in chosen or ms:
            n=int(today.get(m,0)); st.write(f'{m}: {n} / {target}'); st.progress(min(n/target,1))
        st.subheader('Індивідуальний профіль')
        person=st.selectbox('Менеджер для детального аналізу',chosen or ms)
        individual=df[df.manager==person]
        if not individual.empty:
            st.line_chart(individual.groupby('day').score.mean().sort_index())
            values=pd.DataFrame(individual.scores.map(json.loads).tolist(),columns=CRITERIA).apply(pd.to_numeric,errors='coerce')
            profile=pd.DataFrame({'Оцінка %':values.mean()*10,'Оцінено переписок':values.count()}).round(1)
            st.dataframe(profile,use_container_width=True)
            st.write('Останні рекомендації')
            for _,r in individual[individual.recommendation.str.strip().ne('')].head(10).iterrows(): st.write(f'{r.day}: {r.recommendation}')
        else: st.info('Немає перевірок цього менеджера за період.')
        st.subheader('Динаміка оцінок'); st.line_chart(df.pivot_table(index='day',columns='manager',values='score',aggfunc='mean').sort_index())
        st.subheader('Оцінки за критеріями'); details=pd.DataFrame(df.scores.map(json.loads).tolist(),columns=CRITERIA).apply(pd.to_numeric,errors='coerce'); st.bar_chart(details.mean().dropna()*10,horizontal=True)
        st.subheader('Найпоширеніші критичні помилки'); st.bar_chart(pd.Series({e:sum(e in x for x in df.error_list) for e in ERRORS}),horizontal=True)
    else:
        if page=='Критичні помилки': df=df[df.has_error]
        query=st.text_input('Пошук за ID клієнта')
        if query: df=df[df.client.str.contains(query,case=False,regex=False)]
        for _,r in df.iterrows():
            with st.expander(f"{r.day} | {r.manager} | {r.client} | {r.score:g}% | {r.error_count} крит. помилок"):
                st.write(r.kind); st.write(dict(zip(CRITERIA,json.loads(r.scores)))); st.write('Помилки: '+(', '.join(r.error_list) or 'Немає')); st.write('Опис: '+r.comment); st.write('Рекомендації: '+r.recommendation)
                st.markdown('**Скріншоти переписки**')
                with sqlite3.connect(path) as c:
                    pictures=c.execute('SELECT id,name,data FROM screenshots WHERE audit_id=? ORDER BY id',(int(r.id),)).fetchall()
                if not pictures: st.caption('Скріншотів немає.')
                for sid,name,raw in pictures:
                    st.image(raw,caption=name,width=450)
                    st.download_button('Завантажити скріншот',raw,file_name=name,mime='application/octet-stream',key=f'download_image{sid}')
                    if st.checkbox('Підтвердити видалення скріншота',key=f'confirm_image{sid}') and st.button('Видалити скріншот',key=f'delete_image{sid}'):
                        db('DELETE FROM screenshots WHERE id=?',(sid,)); st.rerun()
                more=st.file_uploader('Додати скріншоти до перевірки',type=['png','jpg','jpeg','webp'],accept_multiple_files=True,key=f'more{r.id}_{st.session_state.get(f"image_version{r.id}",0)}')
                if st.button('Зберегти додані скріншоти',key=f'add_images{r.id}',disabled=not more):
                    try:
                        prepared=prepare_images(more)
                        with sqlite3.connect(path,timeout=15) as c: store_images(c,int(r.id),prepared)
                        st.session_state[f'image_version{r.id}']=st.session_state.get(f'image_version{r.id}',0)+1
                        st.rerun()
                    except Exception as e: st.error(f'Не вдалося зберегти: {e}')
                if st.checkbox('Підтвердити видалення',key=f'confirm{r.id}') and st.button('Видалити',key=f'del{r.id}'):
                    with sqlite3.connect(path,timeout=15) as c:
                        c.execute('DELETE FROM screenshots WHERE audit_id=?',(int(r.id),))
                        c.execute('DELETE FROM audits WHERE id=?',(int(r.id),))
                    st.rerun()
    export=df[['day','manager','client','kind','score','comment','recommendation']].copy(); export.columns=['Дата','Менеджер','ID клієнта','Тип','Оцінка %','Опис','Рекомендації']; export['Критичні помилки']=df.error_list.map(lambda x:'; '.join(x))
    for i,c in enumerate(CRITERIA): export[c]=df.scores.map(lambda x:json.loads(x)[i])
    buf=io.BytesIO()
    with pd.ExcelWriter(buf,engine='openpyxl') as writer:
        export.to_excel(writer,index=False,sheet_name='Перевірки')
        if not df.empty:
            df.groupby('manager').agg(Перевірок=('id','count'),Оцінка=('score','mean'),Критичних=('error_count','sum')).round(1).to_excel(writer,sheet_name='Менеджери')
        for sheet in writer.sheets.values():
          sheet.freeze_panes='A2'
          sheet.auto_filter.ref=sheet.dimensions
          for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type=='f': cell.data_type='s'
    st.download_button('Експорт в Excel',buf.getvalue(),'sales_quality.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
