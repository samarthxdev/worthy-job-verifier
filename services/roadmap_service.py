"""
services/roadmap_service.py
===========================
Interactive roadmap.sh-style Career Roadmaps & Curated Learning Resources Service.
Supports milestone spines, branching topic nodes, priority tiers (core/recommended/optional),
resume skill-gap matching, and per-user SQLite progress tracking.
"""

from typing import Any, Dict, List, Optional, Set
from .candidate_schema import normalize_skill
from .db import get_db_connection

VALID_NODE_STATUSES = {'todo', 'in_progress', 'done', 'skip'}
VALID_LEVELS = {'beginner', 'intermediate', 'experienced'}

LEVEL_META = {
    'beginner': {
        'label': 'Beginner (0–1 yrs)',
        'focus': 'Build rock-solid fundamentals, syntax fluency, and guided portfolio projects.'
    },
    'intermediate': {
        'label': 'Intermediate (1–4 yrs)',
        'focus': 'Deepen architecture, testing, databases, and production deployment skills.'
    },
    'experienced': {
        'label': 'Experienced (4+ yrs)',
        'focus': 'Master distributed scale, reliability, performance tuning, and system design.'
    }
}

ROADMAPS: Dict[str, Dict[str, Any]] = {
    'backend-python': {
        'slug': 'backend-python',
        'title': 'Backend Python Engineer',
        'summary': 'Design scalable APIs, relational databases, caching, and cloud deployments in Python.',
        'estimated_weeks': 12,
        'stages': [
            {
                'stage_id': 'bp-1',
                'stage': '1. Internet, Git & Core Python',
                'nodes': [
                    {
                        'id': 'bp-python',
                        'title': 'Python Core & OOP',
                        'skill_key': 'Python',
                        'priority': 'core',
                        'description': 'Master Python syntax, data structures, virtual environments, decorators, async/await, and clean OOP.',
                        'subtopics': ['Data Structures', 'Virtualenv & Poetry', 'Decorators & Generators', 'Type Hints', 'AsyncIO'],
                        'resources': [
                            {'name': 'Official Python Tutorial', 'url': 'https://docs.python.org/3/tutorial/', 'type': 'Docs'},
                            {'name': 'roadmap.sh Python Path', 'url': 'https://roadmap.sh/python', 'type': 'Roadmap'},
                            {'name': 'Real Python Tutorials', 'url': 'https://realpython.com/', 'type': 'Articles'},
                        ]
                    },
                    {
                        'id': 'bp-git',
                        'title': 'Git & Version Control',
                        'skill_key': 'Git',
                        'priority': 'core',
                        'description': 'Branching, rebasing, pull requests, and collaborative Git workflows.',
                        'subtopics': ['Branching & Merging', 'Rebase vs Merge', 'GitHub PR Workflows'],
                        'resources': [
                            {'name': 'Pro Git Book (Free)', 'url': 'https://git-scm.com/book/en/v2', 'type': 'Book'},
                            {'name': 'Learn Git Branching', 'url': 'https://learngitbranching.js.org/', 'type': 'Interactive'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'bp-2',
                'stage': '2. Web Frameworks & REST APIs',
                'nodes': [
                    {
                        'id': 'bp-flask',
                        'title': 'Flask / FastAPI',
                        'skill_key': 'Flask',
                        'priority': 'core',
                        'description': 'Build lightweight microservices, blueprints, middleware, and Pydantic-validated endpoints.',
                        'subtopics': ['Routing & Blueprints', 'Auth & Sessions', 'Request Validation', 'OpenAPI Docs'],
                        'resources': [
                            {'name': 'Flask Official Docs', 'url': 'https://flask.palletsprojects.com/', 'type': 'Docs'},
                            {'name': 'FastAPI Tutorial', 'url': 'https://fastapi.tiangolo.com/tutorial/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'bp-django',
                        'title': 'Django & ORM',
                        'skill_key': 'Django',
                        'priority': 'recommended',
                        'description': 'Full-featured batteries-included framework with ORM, migrations, and admin.',
                        'subtopics': ['Models & Migrations', 'Django REST Framework', 'Class-Based Views'],
                        'resources': [
                            {'name': 'Django Official Tutorial', 'url': 'https://docs.djangoproject.com/en/stable/intro/tutorial01/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'bp-rest',
                        'title': 'REST API Design & Security',
                        'skill_key': 'REST API',
                        'priority': 'core',
                        'description': 'HTTP semantics, status codes, JWT/OAuth2, rate limiting, and input validation.',
                        'subtopics': ['HTTP Methods & Statuses', 'JWT & OAuth2', 'Rate Limiting', 'OWASP API Top 10'],
                        'resources': [
                            {'name': 'roadmap.sh Backend Path', 'url': 'https://roadmap.sh/backend', 'type': 'Roadmap'},
                            {'name': 'OWASP API Security', 'url': 'https://owasp.org/www-project-api-security/', 'type': 'Security'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'bp-3',
                'stage': '3. Databases & Caching',
                'nodes': [
                    {
                        'id': 'bp-sql',
                        'title': 'SQL & Query Optimization',
                        'skill_key': 'SQL',
                        'priority': 'core',
                        'description': 'Joins, aggregations, indexing, transactions, and EXPLAIN query plans.',
                        'subtopics': ['Joins & CTEs', 'Indexes & B-Trees', 'ACID Transactions'],
                        'resources': [
                            {'name': 'SQLBolt Interactive Lessons', 'url': 'https://sqlbolt.com/', 'type': 'Interactive'},
                        ]
                    },
                    {
                        'id': 'bp-postgres',
                        'title': 'PostgreSQL',
                        'skill_key': 'PostgreSQL',
                        'priority': 'core',
                        'description': 'Production relational database modeling, JSONB, and connection pooling.',
                        'subtopics': ['Schema Design', 'JSONB', 'Connection Pooling'],
                        'resources': [
                            {'name': 'PostgreSQL Official Docs', 'url': 'https://www.postgresql.org/docs/current/tutorial.html', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'bp-redis',
                        'title': 'Redis Caching & Queues',
                        'skill_key': 'Redis',
                        'priority': 'optional',
                        'description': 'In-memory caching, TTL strategies, session stores, and Celery task queues.',
                        'subtopics': ['Cache-Aside Pattern', 'Pub/Sub', 'Background Workers'],
                        'resources': [
                            {'name': 'Redis University (Free)', 'url': 'https://redis.io/learn/', 'type': 'Course'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'bp-4',
                'stage': '4. Containers & Cloud Deployment',
                'nodes': [
                    {
                        'id': 'bp-docker',
                        'title': 'Docker & Containers',
                        'skill_key': 'Docker',
                        'priority': 'core',
                        'description': 'Containerize Python apps with multi-stage Dockerfiles and Docker Compose.',
                        'subtopics': ['Dockerfile Best Practices', 'Docker Compose', 'Image Optimization'],
                        'resources': [
                            {'name': 'Docker Get Started', 'url': 'https://docs.docker.com/get-started/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'bp-aws',
                        'title': 'AWS & Linux Basics',
                        'skill_key': 'AWS',
                        'priority': 'recommended',
                        'description': 'Deploy services on EC2/ECS/Lambda, manage S3, RDS, and IAM permissions.',
                        'subtopics': ['EC2 & Load Balancers', 'RDS & S3', 'IAM Least Privilege'],
                        'resources': [
                            {'name': 'AWS Skill Builder', 'url': 'https://explore.skillbuilder.aws/', 'type': 'Course'},
                        ]
                    },
                ]
            },
        ]
    },
    'fullstack-js': {
        'slug': 'fullstack-js',
        'title': 'Full Stack JS / React Engineer',
        'summary': 'Build interactive React/TypeScript frontends paired with Node.js/Express APIs.',
        'estimated_weeks': 14,
        'stages': [
            {
                'stage_id': 'fs-1',
                'stage': '1. Web Foundations',
                'nodes': [
                    {
                        'id': 'fs-html-css',
                        'title': 'HTML5 & Modern CSS',
                        'skill_key': 'HTML',
                        'priority': 'core',
                        'description': 'Semantic HTML, Flexbox, Grid, responsive design, and accessibility (a11y).',
                        'subtopics': ['Semantic Tags', 'Flexbox & Grid', 'Responsive Breakpoints'],
                        'resources': [
                            {'name': 'MDN Web Docs', 'url': 'https://developer.mozilla.org/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'fs-js',
                        'title': 'JavaScript (ES6+)',
                        'skill_key': 'JavaScript',
                        'priority': 'core',
                        'description': 'Closures, promises/async-await, DOM manipulation, fetch API, and modules.',
                        'subtopics': ['Event Loop', 'Promises & Async/Await', 'ES Modules'],
                        'resources': [
                            {'name': 'JavaScript.info', 'url': 'https://javascript.info/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'fs-ts',
                        'title': 'TypeScript',
                        'skill_key': 'TypeScript',
                        'priority': 'recommended',
                        'description': 'Static typing, interfaces, generics, and type-safe API contracts.',
                        'subtopics': ['Interfaces & Types', 'Generics', 'Utility Types'],
                        'resources': [
                            {'name': 'TypeScript Handbook', 'url': 'https://www.typescriptlang.org/docs/handbook/intro.html', 'type': 'Docs'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'fs-2',
                'stage': '2. React & Backend APIs',
                'nodes': [
                    {
                        'id': 'fs-react',
                        'title': 'React & State Management',
                        'skill_key': 'React',
                        'priority': 'core',
                        'description': 'Components, hooks, routing, data fetching, and performance optimization.',
                        'subtopics': ['Hooks (useState/useEffect)', 'React Router', 'Context / Zustand'],
                        'resources': [
                            {'name': 'React Official Learn', 'url': 'https://react.dev/learn', 'type': 'Docs'},
                            {'name': 'roadmap.sh React', 'url': 'https://roadmap.sh/react', 'type': 'Roadmap'},
                        ]
                    },
                    {
                        'id': 'fs-node',
                        'title': 'Node.js & Express',
                        'skill_key': 'Node.js',
                        'priority': 'core',
                        'description': 'Event-driven server APIs, middleware, authentication, and error handling.',
                        'subtopics': ['Express Routing', 'JWT Auth', 'Error Middleware'],
                        'resources': [
                            {'name': 'Full Stack Open', 'url': 'https://fullstackopen.com/en/', 'type': 'Course'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'fs-3',
                'stage': '3. Databases & Deployment',
                'nodes': [
                    {
                        'id': 'fs-db',
                        'title': 'PostgreSQL & MongoDB',
                        'skill_key': 'PostgreSQL',
                        'priority': 'core',
                        'description': 'Relational and document modeling, ORMs (Prisma/Mongoose), and migrations.',
                        'subtopics': ['Relational Modeling', 'Prisma ORM', 'Indexing'],
                        'resources': [
                            {'name': 'roadmap.sh Full Stack', 'url': 'https://roadmap.sh/full-stack', 'type': 'Roadmap'},
                        ]
                    },
                    {
                        'id': 'fs-docker',
                        'title': 'Docker & CI/CD',
                        'skill_key': 'Docker',
                        'priority': 'optional',
                        'description': 'Containerize frontend + backend and automate GitHub Actions deploys.',
                        'subtopics': ['Docker Compose', 'GitHub Actions'],
                        'resources': [
                            {'name': 'Docker Get Started', 'url': 'https://docs.docker.com/get-started/', 'type': 'Docs'},
                        ]
                    },
                ]
            },
        ]
    },
    'java-springboot': {
        'slug': 'java-springboot',
        'title': 'Java & Spring Boot Engineer',
        'summary': 'Enterprise backend engineering with Java, Spring Boot microservices, Kafka, and Kubernetes.',
        'estimated_weeks': 14,
        'stages': [
            {
                'stage_id': 'jb-1',
                'stage': '1. Core Java & OOP',
                'nodes': [
                    {
                        'id': 'jb-java',
                        'title': 'Java 17+ & Collections',
                        'skill_key': 'Java',
                        'priority': 'core',
                        'description': 'Streams API, concurrency, JVM memory model, and clean OOP design.',
                        'subtopics': ['Streams & Lambdas', 'Generics', 'Multithreading'],
                        'resources': [
                            {'name': 'roadmap.sh Java', 'url': 'https://roadmap.sh/java', 'type': 'Roadmap'},
                            {'name': 'Dev.java Official Learn', 'url': 'https://dev.java/learn/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'jb-sql',
                        'title': 'SQL & Relational Design',
                        'skill_key': 'SQL',
                        'priority': 'core',
                        'description': 'Database normalization, indexing, and JPA/Hibernate performance tuning.',
                        'subtopics': ['Normalization', 'N+1 Query Prevention', 'Transactions'],
                        'resources': [
                            {'name': 'SQLBolt', 'url': 'https://sqlbolt.com/', 'type': 'Interactive'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'jb-2',
                'stage': '2. Spring Boot & Microservices',
                'nodes': [
                    {
                        'id': 'jb-rest',
                        'title': 'Spring Boot & REST APIs',
                        'skill_key': 'REST API',
                        'priority': 'core',
                        'description': 'Dependency injection, Spring Web, Spring Security, and Spring Data JPA.',
                        'subtopics': ['Spring IoC', 'Spring Data JPA', 'Spring Security'],
                        'resources': [
                            {'name': 'Spring Boot Guides', 'url': 'https://spring.io/guides', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'jb-k8s',
                        'title': 'Docker & Kubernetes',
                        'skill_key': 'Kubernetes',
                        'priority': 'recommended',
                        'description': 'Containerized microservices orchestration, health probes, and scaling.',
                        'subtopics': ['Containers', 'Pods & Services', 'ConfigMaps'],
                        'resources': [
                            {'name': 'Kubernetes Tutorials', 'url': 'https://kubernetes.io/docs/tutorials/', 'type': 'Docs'},
                        ]
                    },
                ]
            },
        ]
    },
    'data-ml-ai': {
        'slug': 'data-ml-ai',
        'title': 'Data Science, ML & GenAI Engineer',
        'summary': 'Analyze data, train classical/deep ML models, and ship production LLM & RAG systems.',
        'estimated_weeks': 16,
        'stages': [
            {
                'stage_id': 'ml-1',
                'stage': '1. Data Foundations',
                'nodes': [
                    {
                        'id': 'ml-python',
                        'title': 'Python, Pandas & NumPy',
                        'skill_key': 'Python',
                        'priority': 'core',
                        'description': 'Vectorized computation, data cleaning, EDA, and visualization.',
                        'subtopics': ['NumPy Arrays', 'Pandas DataFrames', 'Data Cleaning'],
                        'resources': [
                            {'name': 'Kaggle Learn', 'url': 'https://www.kaggle.com/learn', 'type': 'Interactive'},
                        ]
                    },
                    {
                        'id': 'ml-sql',
                        'title': 'SQL for Analytics',
                        'skill_key': 'SQL',
                        'priority': 'core',
                        'description': 'Window functions, CTEs, cohort analysis, and analytical queries.',
                        'subtopics': ['Window Functions', 'Aggregations', 'CTEs'],
                        'resources': [
                            {'name': 'Mode SQL Tutorial', 'url': 'https://mode.com/sql-tutorial/', 'type': 'Course'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'ml-2',
                'stage': '2. Classical & Deep ML',
                'nodes': [
                    {
                        'id': 'ml-sklearn',
                        'title': 'Scikit-learn & Supervised ML',
                        'skill_key': 'Scikit-learn',
                        'priority': 'core',
                        'description': 'Feature engineering, cross-validation, tree ensembles, and evaluation metrics.',
                        'subtopics': ['Pipelines', 'Cross-Validation', 'Random Forest & XGBoost'],
                        'resources': [
                            {'name': 'Scikit-learn User Guide', 'url': 'https://scikit-learn.org/stable/user_guide.html', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'ml-pytorch',
                        'title': 'Deep Learning & PyTorch',
                        'skill_key': 'PyTorch',
                        'priority': 'recommended',
                        'description': 'Neural networks, transformers, fine-tuning, and GPU training.',
                        'subtopics': ['Autograd', 'CNNs & Transformers', 'Fine-tuning'],
                        'resources': [
                            {'name': 'Fast.ai Course', 'url': 'https://course.fast.ai/', 'type': 'Course'},
                            {'name': 'PyTorch Tutorials', 'url': 'https://pytorch.org/tutorials/', 'type': 'Docs'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'ml-3',
                'stage': '3. MLOps & GenAI Deployment',
                'nodes': [
                    {
                        'id': 'ml-docker',
                        'title': 'Model Serving & Docker',
                        'skill_key': 'Docker',
                        'priority': 'core',
                        'description': 'Serve ML/LLM APIs reliably in containers with monitoring and guardrails.',
                        'subtopics': ['FastAPI Serving', 'Docker', 'Model Evaluation'],
                        'resources': [
                            {'name': 'roadmap.sh AI & Data Scientist', 'url': 'https://roadmap.sh/ai-data-scientist', 'type': 'Roadmap'},
                        ]
                    },
                ]
            },
        ]
    },
    'devops-cloud': {
        'slug': 'devops-cloud',
        'title': 'DevOps & Cloud Engineer',
        'summary': 'Automate CI/CD pipelines, containers, Kubernetes clusters, and cloud infrastructure.',
        'estimated_weeks': 12,
        'stages': [
            {
                'stage_id': 'dv-1',
                'stage': '1. OS, Networking & Scripting',
                'nodes': [
                    {
                        'id': 'dv-linux',
                        'title': 'Linux & Shell Scripting',
                        'skill_key': 'Linux',
                        'priority': 'core',
                        'description': 'Process management, permissions, systemd, DNS, HTTP, and bash/Python automation.',
                        'subtopics': ['Permissions & Processes', 'Networking & DNS', 'Bash/Python'],
                        'resources': [
                            {'name': 'roadmap.sh DevOps', 'url': 'https://roadmap.sh/devops', 'type': 'Roadmap'},
                        ]
                    },
                    {
                        'id': 'dv-git',
                        'title': 'Git & CI/CD Pipelines',
                        'skill_key': 'Git',
                        'priority': 'core',
                        'description': 'Automated testing, artifact builds, and GitHub Actions deployment workflows.',
                        'subtopics': ['GitHub Actions', 'Build Caching', 'Secrets Management'],
                        'resources': [
                            {'name': 'GitHub Actions Docs', 'url': 'https://docs.github.com/en/actions', 'type': 'Docs'},
                        ]
                    },
                ]
            },
            {
                'stage_id': 'dv-2',
                'stage': '2. Containers, K8s & Cloud',
                'nodes': [
                    {
                        'id': 'dv-docker',
                        'title': 'Docker',
                        'skill_key': 'Docker',
                        'priority': 'core',
                        'description': 'Container networking, volumes, multi-stage builds, and security scanning.',
                        'subtopics': ['Multi-stage Builds', 'Volumes & Networks'],
                        'resources': [
                            {'name': 'Docker Docs', 'url': 'https://docs.docker.com/get-started/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'dv-k8s',
                        'title': 'Kubernetes',
                        'skill_key': 'Kubernetes',
                        'priority': 'core',
                        'description': 'Deployments, Ingress, Helm charts, autoscaling, and observability.',
                        'subtopics': ['Deployments & Services', 'Ingress', 'Helm'],
                        'resources': [
                            {'name': 'Kubernetes Tutorials', 'url': 'https://kubernetes.io/docs/tutorials/', 'type': 'Docs'},
                        ]
                    },
                    {
                        'id': 'dv-aws',
                        'title': 'AWS / Azure / GCP',
                        'skill_key': 'AWS',
                        'priority': 'recommended',
                        'description': 'VPC networking, IAM, managed Kubernetes, and Infrastructure as Code.',
                        'subtopics': ['VPC & IAM', 'Terraform IaC', 'Monitoring'],
                        'resources': [
                            {'name': 'AWS Well-Architected Labs', 'url': 'https://www.wellarchitectedlabs.com/', 'type': 'Lab'},
                        ]
                    },
                ]
            },
        ]
    }
}


class RoadmapService:
    """Provides roadmap.sh-style interactive roadmaps, skill-gap analysis, and user progress."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def list_roadmaps(self) -> List[Dict[str, Any]]:
        result = []
        for rm in ROADMAPS.values():
            node_count = sum(len(st['nodes']) for st in rm['stages'])
            result.append({
                'slug': rm['slug'],
                'title': rm['title'],
                'summary': rm['summary'],
                'estimated_weeks': rm['estimated_weeks'],
                'stage_count': len(rm['stages']),
                'node_count': node_count,
            })
        return result

    def get_user_progress(self, user_id: int, slug: str) -> Dict[str, str]:
        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT node_id, status FROM user_roadmap_progress WHERE user_id = ? AND roadmap_slug = ?",
                (user_id, slug)
            ).fetchall()
            return {r['node_id']: r['status'] for r in rows}

    def save_node_progress(self, user_id: int, slug: str, node_id: str, status: str) -> Dict[str, Any]:
        if slug not in ROADMAPS:
            return {'success': False, 'error': f"Roadmap '{slug}' not found."}
        if status not in VALID_NODE_STATUSES:
            return {'success': False, 'error': f"Invalid status '{status}'. Must be one of {sorted(VALID_NODE_STATUSES)}."}

        valid_node_ids = {
            node['id']
            for st in ROADMAPS[slug]['stages']
            for node in st['nodes']
        }
        if node_id not in valid_node_ids:
            return {'success': False, 'error': f"Node '{node_id}' not found in roadmap '{slug}'."}

        with get_db_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO user_roadmap_progress (user_id, roadmap_slug, node_id, status, updated_at)
                VALUES (?, ?, ?, ?, datetime('now'))
                ON CONFLICT(user_id, roadmap_slug, node_id)
                DO UPDATE SET status = excluded.status, updated_at = datetime('now')
                """,
                (user_id, slug, node_id, status)
            )
        return {'success': True, 'node_id': node_id, 'status': status}

    def get_roadmap(
        self,
        slug: str,
        user_skills: Optional[List[str]] = None,
        user_id: Optional[int] = None,
        level: str = 'beginner'
    ) -> Dict[str, Any]:
        rm = ROADMAPS.get(slug)
        if not rm:
            return {'success': False, 'error': f"Roadmap '{slug}' not found."}

        clean_level = str(level or 'beginner').lower().strip()
        if clean_level not in VALID_LEVELS:
            clean_level = 'beginner'

        user_norm: Set[str] = {normalize_skill(s) for s in (user_skills or []) if str(s).strip()}
        saved_progress = self.get_user_progress(user_id, slug) if user_id else {}

        all_skills: List[str] = []
        completed_skills: List[str] = []
        missing_skills: List[str] = []
        enriched_stages: List[Dict[str, Any]] = []

        total_nodes = 0
        done_nodes = 0

        level_tips = {
            'beginner': 'Start with core syntax, official quickstarts, and a small hands-on mini-project.',
            'intermediate': 'Focus on production patterns, automated tests, error handling, and real-world APIs.',
            'experienced': 'Optimize throughput, observability, fault tolerance, and architectural trade-offs.'
        }
        level_extra_resources = {
            'beginner': [
                {'name': 'freeCodeCamp Full Courses (YouTube/Web)', 'url': 'https://www.freecodecamp.org/learn/', 'type': 'Course', 'level': 'beginner'},
                {'name': 'CS50x Harvard OpenCourseWare', 'url': 'https://cs50.harvard.edu/x/', 'type': 'Course', 'level': 'beginner'},
            ],
            'intermediate': [
                {'name': 'NeetCode & LeetCode Practice', 'url': 'https://neetcode.io/practice', 'type': 'Practice', 'level': 'intermediate'},
                {'name': 'The Twelve-Factor App Methodology', 'url': 'https://12factor.net/', 'type': 'Architecture', 'level': 'intermediate'},
            ],
            'experienced': [
                {'name': 'System Design Primer (GitHub)', 'url': 'https://github.com/donnemartin/system-design-primer', 'type': 'System Design', 'level': 'experienced'},
                {'name': 'High Scalability & Engineering Blogs', 'url': 'https://roadmap.sh/system-design', 'type': 'Roadmap', 'level': 'experienced'},
            ]
        }

        for idx, st in enumerate(rm['stages']):
            enriched_nodes = []
            stage_skills = []
            stage_resources = []

            for node in st['nodes']:
                total_nodes += 1
                norm_sk = normalize_skill(node['skill_key'])
                from_resume = norm_sk in user_norm
                explicit_status = saved_progress.get(node['id'])

                if explicit_status in VALID_NODE_STATUSES:
                    status = explicit_status
                elif from_resume:
                    status = 'done'
                else:
                    status = 'todo'

                is_done = status == 'done'
                if is_done:
                    done_nodes += 1
                    completed_skills.append(norm_sk)
                elif status != 'skip':
                    missing_skills.append(norm_sk)

                all_skills.append(norm_sk)
                stage_skills.append({'name': node['skill_key'], 'completed': is_done})
                curated_res = list(node['resources']) + level_extra_resources[clean_level]
                stage_resources.extend(curated_res)

                enriched_nodes.append({
                    'id': node['id'],
                    'title': node['title'],
                    'skill_key': node['skill_key'],
                    'priority': node['priority'],
                    'description': node['description'],
                    'level_tip': f"{LEVEL_META[clean_level]['label']}: {level_tips[clean_level]}",
                    'subtopics': node['subtopics'],
                    'resources': curated_res,
                    'status': status,
                    'from_resume': from_resume,
                })

            enriched_stages.append({
                'stage_id': st['stage_id'],
                'stage': st['stage'],
                'recommended_for_level': (
                    (clean_level == 'beginner' and idx == 0) or
                    (clean_level == 'intermediate' and idx <= 1) or
                    (clean_level == 'experienced')
                ),
                'nodes': enriched_nodes,
                'skills': stage_skills,
                'resources': stage_resources,
            })

        readiness_pct = int(round((done_nodes / max(total_nodes, 1)) * 100))

        return {
            'success': True,
            'roadmap': {
                'slug': rm['slug'],
                'title': rm['title'],
                'summary': rm['summary'],
                'estimated_weeks': rm['estimated_weeks'],
                'level': clean_level,
                'level_meta': LEVEL_META[clean_level],
                'total_nodes': total_nodes,
                'completed_nodes': done_nodes,
                'readiness_pct': readiness_pct,
                'completed_skills': completed_skills,
                'missing_skills': missing_skills,
                'stages': enriched_stages,
            }
        }
