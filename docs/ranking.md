# Paper Ranking

The ranking system sorts research papers based on three factors:

1. **Relevance (60%)** – Measures how many keywords from the user's question appear in the paper's title and abstract.
2. **Recency (20%)** – Gives higher scores to recently published papers. Older papers receive lower scores.
3. **Source Trust (20%)** – Assigns different trust weights depending on the source:
   - OpenAlex: 1.0
   - Semantic Scholar: 1.0
   - arXiv: 0.8
   - Tavily: 0.4

### Scoring Formula

```text
Final Score = (0.6 × Relevance)
            + (0.2 × Recency)
            + (0.2 × Source Trust)
```

The relevance score is calculated using keyword overlap:

```text
Relevance = Matching Keywords / Total Query Keywords
```

The final score is rounded to three decimal places. Papers are sorted in descending order, and only the requested number of results is returned.

### Limitation

Keyword matching cannot recognize synonyms or understand context. For example, a search for "machine learning" may not properly rank a paper that discusses "predictive modelling" without using those exact keywords.

Future improvements could include citation-based ranking and semantic similarity using embeddings.