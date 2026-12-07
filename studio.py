"""Self-contained hackathon studio. Each browser gets its own persistent workspace."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict, model_validator

from engine import answer, decide, descendants, key, norm, value_key

app = FastAPI(title='MemoryMesh Studio')
assets = Path(__file__).parent / 'static'
app.mount('/assets', StaticFiles(directory=assets), name='assets')


class Claim(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    entity: str = Field(min_length=1)
    property: str = Field(min_length=1)
    context: str = Field(min_length=1)
    value: str = Field(min_length=1)
    effective: date
    until: date | None = None
    source: str = Field(min_length=1)
    excerpt: str = Field(min_length=1)
    kind: Literal['observation','migration','refinement','plan']='observation'
    quality: Literal['reported','direct','hearsay']='reported'
    multiple: bool=False
    copied_from: str | None=None
    confirms: str | None=None
    depends_on: list[str]=Field(default_factory=list)
    revision: int | None=None

    @model_validator(mode='after')
    def dates(self):
        if self.until and self.until<=self.effective:
            raise ValueError('End date must follow the start date')
        return self


@contextmanager
def session(write=False):
    db=sqlite3.connect(os.getenv('STUDIO_DB','studio.db'),timeout=15)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE IF NOT EXISTS journal (seq INTEGER PRIMARY KEY, workspace TEXT, body TEXT)')
        db.execute('CREATE INDEX IF NOT EXISTS by_workspace ON journal(workspace,seq)')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield db
        db.commit()
    finally:
        db.close()


def history(db,w):
    if not db.execute('SELECT 1 FROM workspaces WHERE id=?',(w,)).fetchone():
        raise HTTPException(404,'Workspace unavailable')
    return [json.loads(r[0]) for r in db.execute(
        'SELECT body FROM journal WHERE workspace=? ORDER BY seq',(w,))]


def append(db,w,event,recorded=None):
    row=dict(event,id=str(uuid4()),recorded=recorded or datetime.now(timezone.utc).isoformat())
    db.execute('INSERT INTO journal(workspace,body) VALUES (?,?)',(w,json.dumps(row)))
    return row


def evaluate(rows,claim):
    c=claim.model_dump(mode='json')
    revision=c.pop('revision')
    if revision is not None and len(rows)!=revision:
        raise HTTPException(409,'History changed. Preview again.')
    by_id={r['id']:r for r in rows}
    for ident in [*c['depends_on'],c['copied_from'],c['confirms']]:
        if ident and ident not in by_id:
            raise HTTPException(422,'Linked memory is missing')
    if c['confirms']:
        plan=by_id[c['confirms']]
        if (plan['decision']!='PLANNED' or c['kind']!='migration' or
            key(plan)!=key(c) or value_key(plan)!=value_key(c)):
            raise HTTPException(422,'Completion must match the planned entity, context, property and value')
    c['origin']=by_id[c['copied_from']]['origin'] if c['copied_from'] else c['source']
    return decide(rows,c)


@app.get('/')
def home():
    return FileResponse(assets/'index.html')


@app.post('/studio')
def create(demo:bool=True):
    w=str(uuid4())
    with session(True) as db:
        db.execute('INSERT INTO workspaces VALUES (?)',(w,))
        if demo:
            rows=[]
            def seed(prop,value,day,source,excerpt,deps,kind='observation'):
                c=Claim(entity='Server A',property=prop,context='production',value=value,
                        effective=day,source=source,excerpt=excerpt,depends_on=deps,quality='direct',kind=kind)
                r=append(db,w,evaluate(rows,c),day+'T09:00:00+00:00')
                rows.append(r)
                return r['id']
            runtime=seed('python_version','3.10','2026-11-01','Runtime inventory','Production reports Python 3.10.',[])
            check=seed('compatibility','Passed','2026-11-02','CI report','The test suite passed on Python 3.10.',[runtime])
            seed('deployment','Approved','2026-11-03','Release board','Approved on the basis of the CI report.',[check])
    return {'id':w}


@app.get('/studio/{w}')
def read(w:str):
    with session() as db:
        return history(db,w)


@app.post('/studio/{w}/preview')
def preview(w:str,claim:Claim):
    rows=read(w)
    return dict(evaluate(rows,claim),revision=len(rows))


@app.post('/studio/{w}/save')
def save(w:str,claim:Claim):
    with session(True) as db:
        return append(db,w,evaluate(history(db,w),claim))


@app.get('/studio/{w}/answer')
def lookup(w:str,entity:str,property:str,context:str,day:date,known:date=date.max):
    return answer(read(w),dict(entity=entity,property=property,context=context),day.isoformat(),known.isoformat())


class Resolution(BaseModel):
    event:str
    accept:bool
    reason:str=Field(min_length=1)
    context:str | None=None


@app.post('/studio/{w}/review')
def review(w:str,body:Resolution):
    with session(True) as db:
        rows=history(db,w)
        by_id={r['id']:r for r in rows}
        t=by_id.get(body.event)
        if not t or t['decision']!='DISPUTED' or any(r.get('review_of')==t['id'] for r in rows):
            raise HTTPException(409,'Select an unresolved dispute')
        moved=bool(body.context and norm(body.context)!=norm(t['context']))
        if body.context and not moved:
            raise HTTPException(422,'Choose a different corrected context')
        # Retraction removes just the incoming assertion. Acceptance closes its rivals.
        closes=t['parents'] if body.accept and not moved else [t['id']]
        record=append(db,w,dict(t,decision='REVIEW',review_of=t['id'],verified=body.accept and not moved,
                                reason=body.reason,closes=closes,parents=[t['id']],impact_roots=closes,
                                impact=[r['id'] for r in descendants(rows,closes)]))
        if moved:
            corrected=dict(t,context=body.context)
            del corrected['id']  # The correction is a new observation in its own context.
            fixed=decide(rows+[record],corrected)
            append(db,w,dict(fixed,correction_of=t['id']))
        return record

class TextInput(BaseModel):
    text: str=Field(min_length=1)
    source: str=Field(min_length=1)
    source_date: date


@app.post('/studio-extract')
def raw_claim(raw:TextInput):
    # Keep cloud extraction optional for offline judging.
    if not os.getenv('GROQ_API_KEY'):
        raise HTTPException(400,'Configure GROQ_API_KEY on the server to extract text. Manual entry works offline.')
    try:
        from langchain_groq import ChatGroq
    except ImportError:
        raise HTTPException(503,'Install requirements.txt for Groq extraction')
    class Extracted(BaseModel):
        entity:str
        property:str
        value:str
        context:str
        effective:date | None
        excerpt:str
        kind:Literal['observation','migration','refinement','plan']
    llm=ChatGroq(model=os.getenv('GROQ_MODEL','llama-3.3-70b-versatile'),temperature=0)
    data=llm.with_structured_output(Extracted).invoke([
        ('system',f'Extract one claim for human verification. Resolve relative dates against {raw.source_date}. Use null for an unknown date. Copy an exact supporting excerpt. Distinguish plans from completed events.'),
        ('human',raw.text)])
    if data.excerpt not in raw.text:
        raise HTTPException(422,'Generated excerpt could not be matched to the source.')
    return data.model_dump()

class ImportJournal(BaseModel):
    events:list[dict]


@app.post('/studio-import')
def import_journal(data:ImportJournal):
    """Import the original project's /timeline response into an isolated workspace."""
    w=str(uuid4())
    required={'id','recorded','entity','property','context','value','source','origin','excerpt','decision','effective','score','parents','depends_on','reason','kind'}
    ids=set()
    with session(True) as db:
        db.execute('INSERT INTO workspaces VALUES (?)',(w,))
        for r in data.events:
            if (not required.issubset(r) or not all(isinstance(r[k],str) for k in required-{'score','parents','depends_on'})
                or not isinstance(r['score'],(float,int)) or r['id'] in ids
                or not all(isinstance(r[k],list) and all(isinstance(p,str) and p in ids for p in r[k])
                           for k in ('parents','depends_on'))):
                raise HTTPException(422,'Invalid journal entry or broken reference')
            ids.add(r['id'])
            db.execute('INSERT INTO journal(workspace,body) VALUES (?,?)',(w,json.dumps(r)))
    return {'id':w}


@app.get('/studio/{w}/approval/{event}')
def approval_check(w: str, event: str, day: date):
    from approval import check_release
    rows = read(w)
    approval = next((r for r in rows if r['id'] == event), None)
    if approval is None:
        raise HTTPException(404, 'Approval unavailable')
    if value_key(approval) != 'approved':
        raise HTTPException(422, 'Choose an approval record')
    return check_release(rows, approval, day.isoformat())
