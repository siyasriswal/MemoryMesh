import json,os
import requests
import streamlit as st
base=os.getenv('API_URL','http://localhost:8000')
st.set_page_config(page_title='MemoryMesh',layout='wide')
st.title('MemoryMesh')
st.link_button('Open interactive decision studio', os.getenv('STUDIO_PUBLIC_URL',base), type='primary')
def api(method,path,**kwargs):
    try:
        res=requests.request(method,base+path,timeout=180,**kwargs)
        res.raise_for_status()
        return res.json()
    except requests.RequestException as exc:
        st.error(str(exc))
        st.stop()
add,query,review,log=st.tabs(['Capture','Ask','Review','Timeline & graph'])
with add:
    upload=st.file_uploader('Upload plain text',type='txt')
    raw=st.text_area('Source excerpt',value=upload.getvalue().decode() if upload else '')
    source=st.text_input('Source','Deployment log')
    d=st.date_input('Document date')
    if st.button('Extract claim with Groq'):
        st.session_state.draft=api('POST','/extract',json=dict(text=raw,source=source,source_date=str(d)))
    draft=st.session_state.get('draft',dict(entity='Server A',property='python_version',value='3.10',context='production',effective='2026-11-01',kind='observation',source='Inventory',origin='Inventory',excerpt='Server A production runs Python 3.10.',depends_on=[]))
    edited=st.text_area('Confirm structured claim (JSON)',json.dumps(draft,indent=2),height=300,key=str(hash(json.dumps(draft))))
    if st.button('Save claim'):
        try: st.json(api('POST','/claims',json=json.loads(edited)))
        except ValueError: st.error('Invalid JSON')
with query:
    params={k:st.text_input(k,v) for k,v in [('entity','Server A'),('property','python_version'),('context','production')]}
    params['day']=str(st.date_input('Valid on'))
    params['known']=str(st.date_input('Evidence available by'))
    if st.button('Find answer'): st.json(api('GET','/ask',params=params))
    phrase=st.text_input('Semantic search')
    if st.button('Search synced vector index'): st.json(api('GET','/similar',params={'text':phrase}))
rows=api('GET','/timeline')
with review:
    pending=[r for r in rows if r['decision']=='DISPUTED' and not any(x.get('review_of')==r['id'] for x in rows)]
    for r in pending:
        st.json([x for x in rows if x['id'] in r['parents']+[r['id']]])
        reason=st.text_input('Review reason',key=r['id'])
        outcome=st.selectbox('Outcome',['Accept incoming','Retain prior'],key='o'+r['id'])
        if st.button('Resolve',key='b'+r['id'],disabled=not reason.strip()):
            api('POST','/review',params=dict(event_id=r['id'],accept=outcome=='Accept incoming',reason=reason))
            st.rerun()
    if not pending: st.write('No pending disputes.')
with log:
    st.dataframe(rows)
    import graphviz
    g=graphviz.Digraph()
    for r in rows:
        g.node(r['id'],r['value']+' · '+r['decision'])
        for p in r['parents']: g.edge(r['id'],p,r['decision'])
        for p in r['depends_on']: g.edge(r['id'],p,'depends on')
    st.graphviz_chart(g)
    if st.button('Sync Neo4j and Qdrant'): st.json(api('POST','/sync'))
with query:
    natural=st.text_input('Ask a question in plain English')
    if st.button('Ask with Groq',disabled=not natural.strip()):
        st.json(api('POST','/question',json={'text':natural}))
