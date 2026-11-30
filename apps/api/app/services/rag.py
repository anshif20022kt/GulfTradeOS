from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk
from app.scope import visible_chunk
from app.services.llm import complete, llm_configured


def search_chunks(db: Session, company_id: int, question: str, limit: int = 5) -> list[KnowledgeChunk]:
    safe = question.strip().replace("%", "").replace("_", "")
    like = f"%{safe}%"
    found = db.execute(
        text(
            """
            SELECT id
            FROM knowledge_chunks
            WHERE (company_id IS NULL OR company_id = :company_id)
              AND (
                to_tsvector('english', content) @@ plainto_tsquery('english', :question)
                OR content ILIKE :like
                OR source_title ILIKE :like
              )
            ORDER BY id
            LIMIT :limit
            """
        ),
        {"company_id": company_id, "question": safe, "like": like, "limit": limit},
    )
    ids = [row[0] for row in found]
    if not ids:
        return []
    rows = db.query(KnowledgeChunk).filter(KnowledgeChunk.id.in_(ids)).all()
    return [row for row in rows if visible_chunk(row.company_id, company_id)]


def answer_question(chunks: list[KnowledgeChunk], question: str) -> dict:
    citations = [
        {
            "chunk_id": chunk.id,
            "source_title": chunk.source_title,
            "source_ref": chunk.source_ref,
            "excerpt": chunk.content[:500],
            "company_scoped": chunk.company_id is not None,
        }
        for chunk in chunks
    ]
    if not citations:
        return {
            "engine": "retrieval",
            "answer": "No matching source was found for this company. Try a phrase from an uploaded document or the operations guide.",
            "citations": [],
        }
    packed = "\n\n".join(f"[{index}] {item['source_title']}: {item['excerpt']}" for index, item in enumerate(citations, start=1))
    generated = complete(
        "Answer only from the numbered sources. Cite the source numbers you use. If the sources do not contain the answer, say so.",
        f"Question: {question}\n\nSources:\n{packed}",
    )
    if generated:
        return {"engine": "openai", "answer": generated, "citations": citations}
    quoted = " ".join(item["excerpt"] for item in citations[:2])
    return {
        "engine": "retrieval",
        "answer": (
            "This answer quotes retrieved sources and does not use an external language model. "
            + quoted
        ),
        "citations": citations,
    }
