# Semantic skill matching: threshold evaluation

- Date: 2026-12-28
- Embeddings: `openai/text-embedding-3-small`, cosine similarity
- Pairs: 20 matching, 20 non-matching
- Threshold in config: 0.7
- Best F1: 0.45 (0.69)
- Lowest tested threshold without a false match: 0.85 (recall 0.15)

| threshold | precision | recall | F1 | false matches | missed |
|---|---|---|---|---|---|
| 0.3 | 0.47 | 0.90 | 0.62 | 20 | 2 |
| 0.35 | 0.49 | 0.90 | 0.63 | 19 | 2 |
| 0.4 | 0.50 | 0.90 | 0.64 | 18 | 2 |
| 0.45 | 0.56 | 0.90 | 0.69 | 14 | 2 |
| 0.5 | 0.61 | 0.70 | 0.65 | 9 | 6 |
| 0.55 | 0.65 | 0.65 | 0.65 | 7 | 7 |
| 0.6 | 0.71 | 0.60 | 0.65 | 5 | 8 |
| 0.65 | 0.69 | 0.55 | 0.61 | 5 | 9 |
| 0.7 (config) | 0.75 | 0.45 | 0.56 | 3 | 11 |
| 0.75 | 0.86 | 0.30 | 0.44 | 1 | 14 |
| 0.8 | 0.75 | 0.15 | 0.25 | 1 | 17 |
| 0.85 | 1.00 | 0.15 | 0.26 | 0 | 17 |
| 0.9 | 1.00 | 0.10 | 0.18 | 0 | 18 |

| similarity | user skill | required skill | should match |
|---|---|---|---|
| 0.929 | NodeJS | Node.js | yes |
| 0.917 | Postgres | PostgreSQL | yes |
| 0.887 | unit testing | unit tests | yes |
| 0.822 | frontend development | backend development | no |
| 0.800 | cloud computing | cloud technologies | yes |
| 0.793 | JS | JavaScript | yes |
| 0.751 | React.js | React | yes |
| 0.744 | HTML5 | HTML | yes |
| 0.727 | TDD | test-driven development | yes |
| 0.723 | AWS | Amazon Web Services | yes |
| 0.708 | AWS | Azure | no |
| 0.704 | HTML | CSS | no |
| 0.687 | network security | network administration | no |
| 0.677 | k8s | Kubernetes | yes |
| 0.664 | REST APIs | RESTful services | yes |
| 0.662 | Java | JavaScript | no |
| 0.628 | continuous integration | CI/CD | yes |
| 0.582 | Scrum | agile development | yes |
| 0.574 | React | Angular | no |
| 0.564 | project management | product management | no |
| 0.540 | unit testing | penetration testing | no |
| 0.529 | Docker | Kubernetes | no |
| 0.507 | Git | version control | yes |
| 0.495 | GitHub Actions | CI/CD | yes |
| 0.492 | PostgreSQL | MongoDB | no |
| 0.488 | Linux | Windows Server | no |
| 0.488 | C | C# | no |
| 0.472 | Git | CI/CD | no |
| 0.467 | Docker | containerisation | yes |
| 0.465 | SQL | NoSQL | no |
| 0.456 | CI | CI/CD | yes |
| 0.455 | ML | machine learning | yes |
| 0.447 | Java | Kotlin | no |
| 0.426 | Scrum | Kanban | no |
| 0.426 | React | REST | no |
| 0.403 | data analysis | database administration | no |
| 0.396 | Python | automation | no |
| 0.320 | machine learning | data entry | no |
| 0.165 | Jest | test automation | yes |
| 0.114 | Cypress | test automation | yes |
