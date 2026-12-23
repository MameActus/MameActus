import os, sqlite3, secrets, hashlib, hmac, re, json
from datetime import datetime, timezone
from urllib.parse import urlparse
import requests, feedparser
from flask import Flask, request, session, redirect, url_for, render_template, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','0')=='1', MAX_CONTENT_LENGTH=1024*1024)
DB=os.getenv('DATABASE_PATH','/mnt/data/mame_actus.sqlite3')
FEEDS=[('RTBF','https://rss.rtbf.be/article/rss/rtbfinfo_homepage.xml'),('RTBF Régions','https://rss.rtbf.be/article/rss/highlight_rtbfinfo_info-regions.xml'),('Google Actualités Belgique','https://news.google.com/rss/search?q=Belgique+actualit%C3%A9s&hl=fr&gl=BE&ceid=BE:fr'),('Google Actualités Bruxelles','https://news.google.com/rss/search?q=Bruxelles+faits+divers&hl=fr&gl=BE&ceid=BE:fr')]

def conn():
    os.makedirs(os.path.dirname(os.path.abspath(DB)),exist_ok=True)
    c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c

def init():
    with conn() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS candidates(id INTEGER PRIMARY KEY, title TEXT NOT NULL, link TEXT UNIQUE NOT NULL, publisher TEXT NOT NULL, published TEXT, summary TEXT, fetched_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'à vérifier');
        CREATE TABLE IF NOT EXISTS articles(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, category TEXT NOT NULL, sources TEXT NOT NULL, created_at TEXT NOT NULL, published INTEGER NOT NULL DEFAULT 0);''')
        if not c.execute('SELECT 1 FROM users').fetchone():
            user=os.getenv('ADMIN_USER');pwd=os.getenv('ADMIN_PASSWORD')
            if user and pwd and len(pwd)>=12:c.execute('INSERT INTO users(username,password_hash) VALUES (?,?)',(user,generate_password_hash(pwd)))
init()

def admin():return bool(session.get('uid'))
def require_admin():
    if not admin():abort(403)
def csrf():return session.setdefault('csrf',secrets.token_urlsafe(32))
def verify_csrf():
    if not hmac.compare_digest(str(request.form.get('csrf','')),str(session.get('csrf',''))):abort(400)
app.jinja_env.globals['csrf']=csrf

def valid_url(u):
    p=urlparse(u.strip());return p.scheme=='https' and bool(p.netloc) and not p.username and not p.password

@app.route('/')
def home():
    with conn() as c:articles=c.execute('SELECT * FROM articles WHERE published=1 ORDER BY id DESC LIMIT 60').fetchall()
    return render_template('home.html',articles=articles)
@app.route('/article/<int:id>')
def article(id):
    with conn() as c:a=c.execute('SELECT * FROM articles WHERE id=? AND published=1',(id,)).fetchone()
    if not a:abort(404)
    return render_template('article.html',a=a,sources=json.loads(a['sources']))
@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        verify_csrf()
        with conn() as c:u=c.execute('SELECT * FROM users WHERE username=?',(request.form.get('username',''),)).fetchone()
        if u and check_password_hash(u['password_hash'],request.form.get('password','')):
            session.clear();session['uid']=u['id'];csrf();return redirect(url_for('dashboard'))
        flash('Identifiants incorrects.')
    return render_template('login.html')
@app.post('/logout')
def logout():
    verify_csrf();session.clear();return redirect(url_for('home'))
@app.route('/studio')
def dashboard():
    require_admin()
    with conn() as c:
        candidates=c.execute('SELECT * FROM candidates ORDER BY id DESC LIMIT 120').fetchall()
        articles=c.execute('SELECT * FROM articles ORDER BY id DESC LIMIT 100').fetchall()
    return render_template('studio.html',candidates=candidates,articles=articles)
@app.post('/refresh')
def refresh():
    require_admin();verify_csrf();added=0;errors=[]
    with conn() as c:
        for name,url in FEEDS:
            try:
                r=requests.get(url,timeout=12,headers={'User-Agent':'MameActusNewsReader/1.0'});r.raise_for_status()
                feed=feedparser.parse(r.content)
                for entry in feed.entries[:30]:
                    link=entry.get('link','').strip();title=re.sub('<[^>]+>','',entry.get('title','')).strip()
                    if not valid_url(link) or not title:continue
                    summary=re.sub('<[^>]+>',' ',entry.get('summary',''))[:450]
                    cur=c.execute('INSERT OR IGNORE INTO candidates(title,link,publisher,published,summary,fetched_at) VALUES (?,?,?,?,?,?)',(title[:250],link,name,entry.get('published','')[:80],summary,datetime.now(timezone.utc).isoformat()))
                    added+=cur.rowcount
            except Exception as e:errors.append(name+': '+type(e).__name__)
    flash(f'{added} nouveaux titres collectés. Recoupement humain nécessaire.'+(' Flux indisponibles : '+', '.join(errors) if errors else ''))
    return redirect(url_for('dashboard'))
@app.post('/candidate/<int:id>/status')
def candidate_status(id):
    require_admin();verify_csrf();status=request.form.get('status','')
    if status not in ['à vérifier','recoupé','écarté']:abort(400)
    with conn() as c:c.execute('UPDATE candidates SET status=? WHERE id=?',(status,id))
    return redirect(url_for('dashboard'))
@app.post('/article/new')
def new_article():
    require_admin();verify_csrf()
    title=request.form.get('title','').strip()[:250];body=request.form.get('body','').strip()[:12000]
    category=request.form.get('category','Belgique')
    if category not in ['Belgique','Bruxelles','Faits divers','Monde','Sport']:abort(400)
    urls=[x.strip() for x in request.form.get('sources','').splitlines() if x.strip()]
    if not title or not body or not urls or len(urls)>8 or not all(valid_url(x) for x in urls):flash('Titre, texte et liens HTTPS valides requis.');return redirect(url_for('dashboard'))
    # A second independent source is editorially recommended; publication is a separate explicit action.
    with conn() as c:c.execute('INSERT INTO articles(title,body,category,sources,created_at) VALUES (?,?,?,?,?)',(title,body,category,json.dumps(urls),datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M UTC')))
    flash('Brouillon enregistré. Vérifie les sources avant de publier.');return redirect(url_for('dashboard'))
@app.post('/article/<int:id>/publish')
def publish(id):
    require_admin();verify_csrf()
    with conn() as c:
        a=c.execute('SELECT sources FROM articles WHERE id=?',(id,)).fetchone()
        if not a:abort(404)
        if len(set(urlparse(u).netloc for u in json.loads(a['sources'])))<2:
            flash('Publication bloquée : deux domaines sources distincts requis. La vérification du contenu reste manuelle.');return redirect(url_for('dashboard'))
        c.execute('UPDATE articles SET published=1 WHERE id=?',(id,))
    flash('Article publié.');return redirect(url_for('dashboard'))
@app.post('/article/<int:id>/unpublish')
def unpublish(id):
    require_admin();verify_csrf()
    with conn() as c:c.execute('UPDATE articles SET published=0 WHERE id=?',(id,))
    flash('Article retiré du public.');return redirect(url_for('dashboard'))
@app.get('/health')
def health():return {'status':'ok'}
if __name__=='__main__':app.run(host='127.0.0.1',port=int(os.getenv('PORT','5000')))
