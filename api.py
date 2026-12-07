import os, uuid, json
from datetime import date,datetime,timezone
from typing import Literal,TypedDict
import dateparser
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import create_engine,Table,Column,Integer,JSON,MetaData,select
from langgraph.graph import StateGraph,START,END
from engine import decide,answer,related
db=create_engine(os.getenv('DATABASE_URL','sqlite:///memorymesh.db'))
meta=MetaData()
events=Table('events',meta,Column('seq',Integer,primary_key=True),Column('body',JSON,nullable=False))
meta.create_all(db)
app=FastAPI(title='MemoryMesh')
class Claim(BaseModel):
    entity:str=Field(min_length=1)
    property:str=Field(min_length=1)
    value:str=Field(min_length=1)
    context:str='unknown'
    effective:date
    source:str=Field(min_length=1)
    origin:str=Field(min_length=1)
    excerpt:str=Field(min_length=1)
    kind:Literal['observation','migration']='observation'
    depends_on:list[str]=Field(default_factory=list)

def history(conn):
    return list(conn.execute(select(events.c.body).order_by(events.c.seq)).scalars())

def append(conn,event):
    event.update(id=str(uuid.uuid4()),recorded=datetime.now(timezone.utc).isoformat())
    conn.execute(events.insert().values(body=event))
    return event

class State(TypedDict):
    rows:list
    claim:dict
    event:dict

builder=StateGraph(State)
builder.add_node('resolve',lambda s:{'event':decide(s['rows'],s['claim'])})
builder.add_edge(START,'resolve')
builder.add_edge('resolve',END)
flow=builder.compile()

@app.get('/timeline')
def timeline():
    with db.connect() as conn:
        return history(conn)

@app.post('/claims')
def ingest(claim:Claim):
    with db.begin() as conn:
        rows=history(conn)
        if set(claim.depends_on)-{r['id'] for r in rows}:
            raise HTTPException(422,'Unknown dependency')
        event=flow.invoke({'rows':rows,'claim':claim.model_dump(mode='json')})['event']
        return append(conn,event)

@app.get('/ask')
def ask(entity:str,property:str,context:str,day:date,known:date=date.max):
    return answer(timeline(),dict(entity=entity,property=property,context=context),day.isoformat(),known.isoformat())

@app.post('/review')
def review(event_id:str,accept:bool,reason:str):
    with db.begin() as conn:
        rows=history(conn)
        target=next((r for r in rows if r['id']==event_id and r['decision']=='DISPUTED'),None)
        if not target or any(r.get('review_of')==event_id for r in rows):
            raise HTTPException(409,'Select an unresolved dispute')
        append(conn,dict(target,decision='REVIEW',verified=accept,review_of=event_id,reason=reason))
        if not accept:
            append(conn,dict(target,decision='REJECT',reason=reason))
        prior=next((r for r in reversed(rows) if r['id'] in target['parents']),target)
        chosen=target if accept else prior
        return append(conn,dict(chosen,effective=target['effective'],decision='MODIFY',reason=reason,parents=[event_id]))

class Raw(BaseModel):
    text:str
    source:str
    source_date:date

@app.post('/extract')
def extract(raw:Raw):
    from langchain_groq import ChatGroq
    if not os.getenv('GROQ_API_KEY'):
        raise HTTPException(400,'Set GROQ_API_KEY or use structured entry')
    model=ChatGroq(model=os.getenv('GROQ_MODEL','llama-3.3-70b-versatile'),temperature=0)
    class Draft(BaseModel):
        entity:str
        property:str
        value:str
        context:str
        date_expression:str
        kind:Literal['observation','migration']
        excerpt:str
    draft=model.with_structured_output(Draft).invoke([
        ('system','Extract one factual claim. Copy its exact excerpt. Use unknown for missing context and empty date_expression for missing date.'),
        ('human',raw.text)])
    parsed=dateparser.parse(draft.date_expression,settings={'RELATIVE_BASE':datetime.combine(raw.source_date,datetime.min.time())}) if draft.date_expression else None
    return dict(draft.model_dump(),source=raw.source,origin=raw.source,effective=parsed.date().isoformat() if parsed else None)

@app.post('/sync')
def sync():
    from indexes import rebuild
    return rebuild(timeline())

@app.get('/similar')
def similar(text:str):
    from indexes import search
    return search(text)

class Question(BaseModel):
    text:str

@app.post('/question')
def question(question:Question):
    from langchain_groq import ChatGroq
    if not os.getenv('GROQ_API_KEY'):
        raise HTTPException(400,'Set GROQ_API_KEY for natural language queries')
    class Filters(BaseModel):
        entity:str
        property:str
        context:str
        day:date
        known:date
    model=ChatGroq(model=os.getenv('GROQ_MODEL','llama-3.3-70b-versatile'),temperature=0)
    catalog=sorted({(r['entity'],r['property'],r['context']) for r in timeline()})
    filters=model.with_structured_output(Filters).invoke([
        ('system',f'Choose fields from catalog {catalog}. Today is {date.today()}. day means valid on, known means evidence available by. Default missing dates to today.'),
        ('human',question.text)])
    result=ask(**filters.model_dump())
    summary=model.invoke([('system','Answer from supplied records only. Mention conflicting values, stale dependencies and source names when present.'),
                          ('human',json.dumps([question.text,result]))]).content
    return dict(answer=summary,filters=filters.model_dump(),**result)

# Standard API launch also serves the interactive studio from the root URL.
from studio import app as studio_app
app.mount('/',studio_app)
