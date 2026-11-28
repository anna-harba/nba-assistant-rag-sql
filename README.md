# NBA AI Assistant — RAG & SQL

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Mistral AI](https://img.shields.io/badge/Mistral-AI-orange)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![FAISS](https://img.shields.io/badge/FAISS-Vector_Search-blue)
![SQL](https://img.shields.io/badge/SQL-Database-336791)
![RAGAS](https://img.shields.io/badge/RAGAS-Evaluation-green)

## Présentation du projet

Développement d'un assistant conversationnel intelligent spécialisé dans les données de la NBA, combinant les modèles de langage Mistral, la génération augmentée par récupération (RAG) et l'interrogation de données structurées avec SQL.

Ce projet vise à améliorer la pertinence des réponses générées par un LLM en s'appuyant sur des sources documentaires et des données statistiques.

## Objectifs

- Développer un assistant conversationnel spécialisé dans la NBA.
- Exploiter des données structurées et non structurées.
- Améliorer la pertinence des réponses grâce au RAG.
- Intégrer un outil SQL pour les questions statistiques.
- Évaluer les performances de l'assistant avec RAGAS.
- Proposer une interface utilisateur interactive avec Streamlit.

## Fonctionnalités

- Recherche sémantique de documents avec FAISS.
- Génération de réponses contextualisées avec Mistral AI.
- Interrogation de données statistiques avec SQL.
- Génération et stockage des embeddings.
- Personnalisation des paramètres de recherche.
- Évaluation de la qualité des réponses.
- Interface conversationnelle avec Streamlit.

## Architecture fonctionnelle

```mermaid
flowchart TD
    A[Question utilisateur] --> B[Assistant NBA]
    B --> C[Recherche RAG]
    B --> D[Outil SQL]
    C --> E[Index vectoriel FAISS]
    D --> F[Données NBA]
    E --> G[Mistral LLM]
    F --> G
    G --> H[Réponse utilisateur]
    H --> I[Évaluation RAGAS]
```

## Stack technique

| Technologie | Utilisation |
|---|---|
| Python | Développement de l'application |
| Mistral AI | Génération de réponses et embeddings |
| RAG | Enrichissement contextuel des réponses |
| FAISS | Indexation et recherche vectorielle |
| SQL | Interrogation des données structurées |
| Streamlit | Interface utilisateur |
| RAGAS | Évaluation des réponses |
| Git / GitHub | Gestion de versions |

## Évaluation et résultats

Une première évaluation comparative a été réalisée sur un jeu de quatre questions afin d'analyser l'apport de l'approche RAG et SQL.

| Approche | Réponses correctes |
|---|---:|
| Approche de référence | 1/4 |
| Approche enrichie | 4/4 |

Ces résultats préliminaires illustrent le potentiel de l'approche enrichie, mais la taille limitée du jeu de test ne permet pas de généraliser les performances.

### Perspectives d'amélioration

- Étendre le jeu d'évaluation à au moins 20 questions.
- Diversifier les questions simples, complexes et bruitées.
- Approfondir l'évaluation des réponses avec RAGAS.
- Améliorer la robustesse de l'interrogation SQL.
- Analyser les erreurs et les hallucinations du modèle.

## Structure du projet

```text
nba-assistant-rag-sql/
├── inputs/
├── utils/
├── vector_db/
├── MistralChat.py
├── agent_integration_example.py
├── indexer.py
├── evaluate_ragas.py
├── test_questions.csv
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation

### 1. Cloner le dépôt

```bash
git clone https://github.com/userANNA123/nba-assistant-rag-sql.git
cd nba-assistant-rag-sql
```

### 2. Créer un environnement virtuel

```bash
python -m venv venv
```

Windows :

```bash
venv\Scripts\activate
```

macOS / Linux :

```bash
source venv/bin/activate
```

### 3. Installer les dépendances

```bash
pip install -r requirements.txt
```

### 4. Configurer la clé API Mistral

Créer un fichier `.env` à la racine du projet :

```env
MISTRAL_API_KEY=votre_cle_api_mistral
```

La clé API peut être obtenue sur :
https://console.mistral.ai/

Ne jamais publier le fichier `.env` ni les clés API sur GitHub.

## Utilisation

### Indexation des documents

Placer les documents sources dans le dossier `inputs/`, puis exécuter :

```bash
python indexer.py
```

Cette étape permet de charger les documents, de les découper en chunks, de générer les embeddings et de construire l'index vectoriel FAISS.

### Lancer l'application

```bash
streamlit run MistralChat.py
```

L'application est accessible à l'adresse :

http://localhost:8501

### Lancer l'évaluation

```bash
python evaluate_ragas.py
```

## Compétences mobilisées

- Intelligence artificielle générative
- Large Language Models (LLM)
- Retrieval-Augmented Generation (RAG)
- Vectorisation et recherche sémantique
- Analyse de données et SQL
- Évaluation des systèmes conversationnels
- Développement d'applications interactives
- Gestion de versions avec Git

## Contexte

Projet réalisé dans le cadre de la formation Data Scientist chez OpenClassrooms.

## Auteur

**Anna Harba**

Data Analyst | Data Science & MLOps

[GitHub](https://github.com/userANNA123)


