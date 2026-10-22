# Language tests

Goal: the same question in all supported languages should be detected correctly and find the same occupation ("Database designers and administrators") in the English knowledge base.

- Date: 2026-10-22
- LLM: `openai/gpt-5-mini`, embeddings: `openai/text-embedding-3-small`
- Search: `multi_query_search` on `job_postings`, k=3
- Pass: detected language is correct AND the top hit is the expected occupation

| language | question | detected | english_query | top 3 hits (ad_id: esco_label) | pass |
|---|---|---|---|---|---|
| en | What skills do I need to become a database administrator? | en | What skills do I need to become a database administrator? | 883: Database designers and administrators<br>885: Database designers and administrators<br>882: Database designers and administrators | ✅ |
| de | Welche Fähigkeiten brauche ich, um Datenbankadministrator zu werden? | de | What skills do I need to become a database administrator? | 885: Database designers and administrators<br>883: Database designers and administrators<br>882: Database designers and administrators | ✅ |
| es | ¿Qué habilidades necesito para convertirme en administrador de bases de datos? | es | What skills do I need to become a database administrator? | 883: Database designers and administrators<br>882: Database designers and administrators<br>885: Database designers and administrators | ✅ |
| it | Quali competenze mi servono per diventare amministratore di database? | it | What skills do I need to become a database administrator? | 885: Database designers and administrators<br>883: Database designers and administrators<br>876: Database designers and administrators | ✅ |
| fr | Quelles compétences dois-je avoir pour devenir administrateur de bases de données ? | fr | What skills do I need to become a database administrator? | 883: Database designers and administrators<br>885: Database designers and administrators<br>504: Systems analysts | ✅ |

**Result: 5/5 passed**
