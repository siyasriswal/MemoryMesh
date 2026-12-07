import os
from functools import lru_cache
from neo4j import GraphDatabase
from qdrant_client import QdrantClient,models
from sentence_transformers import SentenceTransformer

@lru_cache
def encoder():
    return SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
def client():
    return QdrantClient(url=os.getenv('QDRANT_URL','http://localhost:6333'))
def rebuild(rows):
    q=client()
    if not q.collection_exists('memories'):
        q.create_collection('memories',vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE))
    with GraphDatabase.driver(os.getenv('NEO4J_URI','bolt://localhost:7687'),auth=('neo4j',os.environ['NEO4J_PASSWORD'])) as driver:
        for r in rows:
            driver.execute_query('MERGE (m:Memory {id:$id}) SET m.value=$value MERGE (s:Source {name:$source}) MERGE (m)-[:SUPPORTED_BY]->(s)',id=r['id'],value=r['value'],source=r['source'])
            for edge,ids in [('DEPENDS_ON',r['depends_on']),({'DISPUTED':'CONTRADICTS','REPLACE':'SUPERSEDES'}.get(r['decision'],'RELATED_TO'),r['parents'])]:
                for parent in ids:
                    driver.execute_query('MATCH (a:Memory {id:$a}),(b:Memory {id:$b}) MERGE (a)-[:'+edge+']->(b)',a=r['id'],b=parent)
            q.upsert('memories',[models.PointStruct(id=r['id'],vector=encoder().encode(r['excerpt']).tolist(),payload=r)])
    return {'indexed':len(rows)}
def search(text):
    return [p.payload for p in client().query_points('memories',query=encoder().encode(text).tolist(),limit=5).points]
