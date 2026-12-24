"""Search INSIDE the files of a project (the file manager's "محتوا" mode): which documents say this, on which page.

Purely lexical (no embedding call, so it is cheap enough to run while typing) and built on the indexes that already
exist on `document_chunks`: the GIN full-text index on `search_tsv` and the GIN trigram index on `search_text`.

Pipeline (see `.agents/document-content-search-plan.md`):
1. `parse_query`: normalized terms + exact phrases (`"..."`).
2. Candidates in SQL, cheapest and most precise first: AND of all terms -> (if too few documents) OR with a minimum
   number of term hits -> (if still too few and the query is short) trigram similarity for OCR/spelling noise.
   At most `CHUNKS_PER_DOCUMENT` chunks per document and `MAX_CANDIDATE_CHUNKS` overall come back.
3. Every candidate is re-checked against the chunk's own `content`. This matters because `search_text` also starts with
   the folder path and the file name (`documents/chunk_paths.py`): a chunk that matched only through its path is not
   a content match and is dropped here. The same pass builds the snippet and the highlight offsets.
4. Chunks are scored by how many query terms they really contain, documents by their best chunk (+ a small bonus for
   several matching chunks).

Access: only READY documents of the project (`project_documents_filter`).
"""

import math
import re
import uuid
from dataclasses import dataclass, field
from functools import lru_cache

from sqlalchemy import func, literal, literal_column, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.core.text_normalization import normalize, words
from app.features.documents.folder_service import load_folders, path_of
from app.features.documents.models import Document, DocumentChunk
from app.features.retrieval.access_filter import project_documents_filter

MIN_QUERY_LENGTH = 2
MAX_TERMS = 16
MAX_PHRASES = 3
# Fewer documents than this after a layer -> the next, looser layer also runs.
ENOUGH_DOCUMENTS = 10
CHUNKS_PER_DOCUMENT = 3
MAX_CANDIDATE_CHUNKS = 200
MAX_DOCUMENTS = 50
MAX_SNIPPETS = 3
SNIPPET_BEFORE = 50
SNIPPET_LENGTH = 170
STATEMENT_TIMEOUT_MS = 5000
# A word that only resembles a query term (trigram layer) counts for less than an exact one.
FUZZY_WEIGHT = 0.7

_TOKEN = re.compile(r"\w+")


@dataclass(frozen=True)
class ParsedQuery:
    terms: list[str]  # distinct normalized words without stopwords (free text and phrase words alike are NOT mixed in)
    phrases: list[list[str]]  # each phrase = its normalized tokens, in order, stopwords kept

    @property
    def empty(self) -> bool:
        return not self.terms and not self.phrases


@dataclass
class Snippet:
    page: int | None
    text: str
    highlights: list[tuple[int, int]]


@dataclass
class ContentHit:
    document: Document
    path: list[str]
    score: float
    snippets: list[Snippet] = field(default_factory=list)


def parse_query(query: str) -> ParsedQuery:
    """`"exact phrase" free words` -> phrases + terms. An unbalanced quote is treated as plain text."""
    phrases: list[list[str]] = []

    def take(match: re.Match) -> str:
        tokens = normalize(match.group(1)).split()
        if tokens and len(phrases) < MAX_PHRASES:
            phrases.append(tokens)
        return " "

    rest = re.sub(r'"([^"]+)"', take, query or "")
    seen: dict[str, None] = {}
    for word in words(rest):
        seen.setdefault(word, None)
    return ParsedQuery(terms=list(seen)[:MAX_TERMS], phrases=phrases)


# --- verification of one chunk against its own text ----------------------------------------------------------------


@lru_cache(maxsize=20000)
def _trigrams(word: str) -> frozenset[str]:
    """pg_trgm's trigram set of one word (padded with two spaces in front and one behind)."""
    padded = f"  {word} "
    return frozenset(padded[i : i + 3] for i in range(len(padded) - 2))


def _similar(term: str, token: str) -> float:
    """Share of the query term's trigrams found in the word: the same direction as pg_trgm's `word_similarity`, so the
    Python check agrees with the SQL `<%` that selected the chunk (plain `similarity` would reject what SQL accepted)."""
    grams = _trigrams(term)
    return len(grams & _trigrams(token)) / len(grams) if grams else 0.0


@dataclass
class ChunkMatch:
    score: float
    page: int | None
    snippet: Snippet
    coverage: float


def verify_chunk(
    content: str,
    page: int | None,
    query: ParsedQuery,
    *,
    min_term_hits: int,
    fuzzy_threshold: float | None,
) -> ChunkMatch | None:
    """Re-checks `content` itself. None = not a content match (e.g. it matched through the folder path only)."""
    normalized = normalize(content)
    tokens = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(normalized)]
    if not tokens:
        return None

    spans: list[tuple[int, int]] = []
    matched_terms: dict[str, float] = {}
    occurrences = 0
    by_token: dict[str, list[tuple[int, int]]] = {}
    for start, end, token in tokens:
        by_token.setdefault(token, []).append((start, end))

    for term in query.terms:
        exact = by_token.get(term)
        if exact:
            matched_terms[term] = 1.0
            spans.extend(exact)
            occurrences += len(exact)
        elif fuzzy_threshold is not None and len(term) >= 3:
            found = [
                (start, end)
                for token, positions in by_token.items()
                if abs(len(token) - len(term)) <= 2 and len(token) >= 3 and _similar(term, token) >= fuzzy_threshold
                for start, end in positions
            ]
            if found:
                matched_terms[term] = FUZZY_WEIGHT
                spans.extend(found)
                occurrences += len(found)

    phrases_found = 0
    token_texts = [t for _, _, t in tokens]
    for phrase in query.phrases:
        size = len(phrase)
        for i in range(len(token_texts) - size + 1):
            if token_texts[i : i + size] == phrase:
                phrases_found += 1
                spans.append((tokens[i][0], tokens[i + size - 1][1]))
                occurrences += 1
                break

    if phrases_found < len(query.phrases):
        return None  # an exact phrase must be present, always
    if query.terms and len(matched_terms) < min(min_term_hits, len(query.terms)):
        return None

    coverage = (sum(matched_terms.values()) / len(query.terms)) if query.terms else 1.0
    score = coverage + 0.1 * min(occurrences, 5) / 5 + (0.2 if query.phrases else 0.0)
    snippet = _snippet(content, spans, length_matches=len(normalized) == len(content), page=page)
    return ChunkMatch(score=score, page=page, snippet=snippet, coverage=coverage)


def _snippet(content: str, spans: list[tuple[int, int]], *, length_matches: bool, page: int | None) -> Snippet:
    """A window of ~SNIPPET_LENGTH characters around the densest group of matches, cut at word boundaries.
    Offsets are only valid when normalization kept the text length (it does, character for character, in practice)."""
    if not length_matches or not spans:
        return Snippet(page=page, text=" ".join(content.split())[:SNIPPET_LENGTH], highlights=[])
    spans = sorted(set(spans))
    best_start, best_value = spans[0][0], -1
    for start, _ in spans:
        window_start, window_end = start - SNIPPET_BEFORE, start - SNIPPET_BEFORE + SNIPPET_LENGTH
        inside = [s for s in spans if s[0] >= window_start and s[1] <= window_end]
        value = len(inside)
        if value > best_value:
            best_start, best_value = start, value
    begin = max(0, best_start - SNIPPET_BEFORE)
    end = min(len(content), begin + SNIPPET_LENGTH)
    # Snap to whitespace so words are not cut in half (only if a boundary is close).
    if begin > 0:
        gap = content.find(" ", begin, begin + 15)
        begin = gap + 1 if gap != -1 else begin
    if end < len(content):
        gap = content.rfind(" ", max(begin, end - 15), end)
        end = gap if gap != -1 else end
    highlights = [(s - begin, e - begin) for s, e in spans if s >= begin and e <= end]
    return Snippet(page=page, text=content[begin:end], highlights=highlights)


# --- candidates ----------------------------------------------------------------------------------------------------


def _quoted(terms: list[str]) -> list[str]:
    # Terms are `\w+` after normalization, quoting only guards against tsquery operator words.
    return [f"'{t}'" for t in terms]


def _candidates_query(project_id: uuid.UUID, condition, rank):
    ranked = (
        select(
            DocumentChunk.id.label("chunk_id"),
            DocumentChunk.document_id.label("document_id"),
            rank.label("rank"),
            func.row_number().over(partition_by=DocumentChunk.document_id, order_by=rank.desc()).label("rn"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(project_documents_filter(project_id))
        .where(condition)
        .subquery()
    )
    return (
        select(DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.content, DocumentChunk.chunk_metadata)
        .join(ranked, ranked.c.chunk_id == DocumentChunk.id)
        .where(ranked.c.rn <= CHUNKS_PER_DOCUMENT)
        .order_by(ranked.c.rank.desc())
        .limit(MAX_CANDIDATE_CHUNKS)
    )


def _fts_condition(query: ParsedQuery, *, operator: str):
    """(WHERE condition, rank expression) for the terms joined by `operator` ('&' or '|') plus every phrase."""
    tsquery = None
    if query.terms:
        tsquery = func.to_tsquery(literal_column("'simple'::regconfig"), f" {operator} ".join(_quoted(query.terms)))
    for phrase in query.phrases:
        phrase_query = func.phraseto_tsquery(literal_column("'simple'::regconfig"), " ".join(phrase))
        tsquery = phrase_query if tsquery is None else tsquery.op("&&")(phrase_query)
    return DocumentChunk.search_tsv.op("@@")(tsquery), func.ts_rank_cd(DocumentChunk.search_tsv, tsquery)


async def search_content(db: AsyncSession, project_id: uuid.UUID, raw_query: str) -> list[ContentHit]:
    """Documents of the project whose text contains the query, best first, each with up to MAX_SNIPPETS snippets."""
    if len((raw_query or "").strip()) < MIN_QUERY_LENGTH:
        raise BadRequestError(f"Search text must be at least {MIN_QUERY_LENGTH} characters")
    query = parse_query(raw_query)
    if query.empty:
        raise BadRequestError("Search text has no searchable words (only common words or punctuation)")

    settings = get_settings()
    min_hits = settings.retrieval_lexical_min_term_hits
    try:
        await db.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))
        # layer name -> (rows, fuzzy threshold used when verifying)
        layers: list[tuple[list, float | None, int]] = []
        found_documents: set[uuid.UUID] = set()

        async def run(condition, rank, *, fuzzy: float | None, required_hits: int) -> None:
            rows = (await db.execute(_candidates_query(project_id, condition, rank))).all()
            found_documents.update(row.document_id for row in rows)
            layers.append((rows, fuzzy, required_hits))

        all_condition, all_rank = _fts_condition(query, operator="&")
        await run(all_condition, all_rank, fuzzy=None, required_hits=len(query.terms))

        if len(found_documents) < ENOUGH_DOCUMENTS and len(query.terms) > 2:
            any_condition, any_rank = _fts_condition(query, operator="|")
            await run(any_condition, any_rank, fuzzy=None, required_hits=min(min_hits, len(query.terms)))

        if (
            len(found_documents) < ENOUGH_DOCUMENTS
            and settings.retrieval_trigram_enabled
            and query.terms
            and len(query.terms) <= settings.retrieval_trigram_max_terms
        ):
            phrase = " ".join(query.terms)
            # Transaction-local, so the threshold cannot leak to other queries on pooled connections.
            await db.execute(
                text("SELECT set_config('pg_trgm.word_similarity_threshold', :v, true)"),
                {"v": str(settings.retrieval_trigram_threshold)},
            )
            await run(
                literal(phrase).op("<%")(DocumentChunk.search_text),
                func.word_similarity(phrase, DocumentChunk.search_text),
                fuzzy=settings.retrieval_trigram_threshold,
                required_hits=len(query.terms),
            )
    except DBAPIError as exc:
        if "statement timeout" in str(exc).lower():
            raise BadRequestError("Search took too long; use more specific words") from exc
        raise

    # Verify against the chunk text itself; the first layer that accepts a chunk decides its score.
    per_document: dict[uuid.UUID, dict[uuid.UUID, ChunkMatch]] = {}
    for rows, fuzzy, required_hits in layers:
        for row in rows:
            known = per_document.setdefault(row.document_id, {})
            if row.id in known:
                continue
            page = (row.chunk_metadata or {}).get("page")
            match = verify_chunk(
                row.content, page if isinstance(page, int) else None, query, min_term_hits=required_hits, fuzzy_threshold=fuzzy
            )
            if match is not None:
                known[row.id] = match

    scored: list[tuple[float, uuid.UUID, list[ChunkMatch]]] = []
    for document_id, matches in per_document.items():
        if not matches:
            continue
        ordered = sorted(matches.values(), key=lambda m: m.score, reverse=True)
        score = ordered[0].score + 0.15 * math.log(1 + len(ordered)) + (0.2 if ordered[0].coverage >= 1.0 else 0.0)
        scored.append((score, document_id, ordered))
    scored.sort(key=lambda item: item[0], reverse=True)
    scored = scored[:MAX_DOCUMENTS]
    if not scored:
        return []

    documents = {
        d.id: d
        for d in (await db.execute(select(Document).where(Document.id.in_([item[1] for item in scored])))).scalars().all()
    }
    folders = await load_folders(db, project_id)
    hits: list[ContentHit] = []
    for score, document_id, ordered in scored:
        document = documents.get(document_id)
        if document is None:
            continue
        snippets = _distinct_snippets(ordered)
        hits.append(
            ContentHit(
                document=document,
                path=[f.name for f in path_of(folders, document.folder_id)],
                score=round(score, 3),
                snippets=snippets,
            )
        )
    return hits


def _distinct_snippets(ordered: list[ChunkMatch]) -> list[Snippet]:
    """Best snippets first, at most one per page so the same page is not listed three times."""
    seen_pages: set[int | None] = set()
    result: list[Snippet] = []
    for match in ordered:
        if match.page is not None and match.page in seen_pages:
            continue
        seen_pages.add(match.page)
        result.append(match.snippet)
        if len(result) == MAX_SNIPPETS:
            break
    return result
