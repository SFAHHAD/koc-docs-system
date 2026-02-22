"""
KOC Docs - Machine Learning Service
Topic clustering, similarity, auto-categorization.
Treats all documents as one corpus with multiple subjects.
"""
from collections import defaultdict

def cluster_documents_by_topic(docs: list, n_clusters: int = 8) -> list:
    """
    ML clustering: group docs by semantic similarity using TF-IDF + K-Means.
    docs: list of {id, subject, details, extracted_text}
    Returns: list of {cluster_id, label, doc_ids}
    """
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import normalize
    except ImportError:
        return _fallback_cluster(docs, n_clusters)

    texts = []
    ids = []
    for d in docs:
        t = " ".join([
            str(d.get("subject", "") or ""),
            str(d.get("details", "") or ""),
            (d.get("extracted_text") or "")[:1500]
        ]).strip()
        if t:
            texts.append(t)
            ids.append(d["id"])

    if len(texts) < 2:
        return [{"cluster_id": 0, "label": "الكل", "doc_ids": [d["id"] for d in docs]}]

    n_clusters = min(n_clusters, len(texts), 15)
    vectorizer = TfidfVectorizer(
        max_features=500,
        stop_words=None,
        ngram_range=(1, 2),
        min_df=1
    )
    X = vectorizer.fit_transform(texts)
    if X.shape[1] == 0:
        return _fallback_cluster(docs, n_clusters)

    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X)

    clusters = defaultdict(list)
    for i, doc_id in enumerate(ids):
        clusters[int(labels[i])].append(doc_id)

    result = []
    terms = vectorizer.get_feature_names_out()
    centers = kmeans.cluster_centers_
    for cid, doc_ids in sorted(clusters.items(), key=lambda x: -len(x[1])):
        top_idx = centers[cid].argsort()[-3:][::-1]
        top_terms = [terms[i] for i in top_idx if i < len(terms)][:3]
        label = " ".join(str(t) for t in top_terms)[:40] if top_terms else f"مجموعة {cid+1}"
        result.append({"cluster_id": cid, "label": label, "doc_ids": doc_ids})
    return result

def _fallback_cluster(docs: list, n_clusters: int) -> list:
    """Fallback when sklearn not available: group by subject prefix."""
    groups = defaultdict(list)
    for d in docs:
        subj = (d.get("subject") or d.get("filename") or "عام")[:20]
        groups[subj].append(d["id"])
    return [
        {"cluster_id": i, "label": k, "doc_ids": v}
        for i, (k, v) in enumerate(sorted(groups.items(), key=lambda x: -len(x[1])))
    ]

def get_similar_docs_by_content(doc_text: str, all_docs: list, top_k: int = 5) -> list:
    """ML similarity: find docs similar to given text using TF-IDF cosine similarity."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        return []

    if not doc_text or not all_docs:
        return []
    texts = [doc_text] + [
        " ".join([str(d.get("subject", "")), str(d.get("details", "")), (d.get("extracted_text") or "")[:1000]])
        for d in all_docs
    ]
    vectorizer = TfidfVectorizer(max_features=300, min_df=1)
    X = vectorizer.fit_transform(texts)
    sim = cosine_similarity(X[0:1], X[1:]).flatten()
    top_idx = sim.argsort()[-top_k:][::-1]
    return [{"doc_id": all_docs[i]["id"], "score": float(sim[i])} for i in top_idx if sim[i] > 0.01]
