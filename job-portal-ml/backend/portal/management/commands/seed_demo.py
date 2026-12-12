from datetime import date, timedelta
from io import BytesIO
import os
from pathlib import Path
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from docx import Document
import pymupdf as fitz

from ml_engine.scoring import refresh
from portal.models import (Application, ApplicationStatusHistory, CandidateProfile, Company, Job, JobCategory, JobSkill,
                           Notification, RecruiterProfile, Resume, Skill, User)

COMPANIES = [
    ("Amazon", "E-commerce & cloud computing", "Bengaluru, India", "peach", "https://www.amazon.in/",
     "Technology and retail company. These openings link to Amazon's official careers site."),
    ("Microsoft", "Software & cloud computing", "Bengaluru, India", "blue", "https://www.microsoft.com/en-in",
     "Software and cloud technology company. These openings link to Microsoft's official careers site."),
    ("Wipro Limited", "IT services & consulting", "Bengaluru, India", "violet", "https://www.wipro.com/",
     "Indian technology services and consulting company. These openings link to Wipro's official careers site."),
]
ROLES = [
    ("Senior Product Designer", "UI/UX Design", "Figma,Design Systems,Prototyping", "remote", 135000, 170000),
    ("Frontend Engineer", "Frontend Development", "React,TypeScript,CSS", "hybrid", 125000, 160000),
    ("Machine Learning Engineer", "Machine Learning", "Python,PyTorch,Scikit-learn", "remote", 140000, 185000),
    ("Backend Engineer", "Backend Development", "Python,Django,PostgreSQL", "remote", 120000, 160000),
    ("Data Scientist", "Data Science", "Pandas,SQL,Python", "hybrid", 115000, 155000),
    ("Cloud Platform Engineer", "Cloud Computing", "AWS,Kubernetes,Terraform", "remote", 135000, 175000),
    ("DevOps Engineer", "DevOps", "Docker,CI/CD,Linux", "hybrid", 120000, 155000),
    ("Security Analyst", "Cybersecurity", "Incident Response,Networking,SIEM", "on-site", 98000, 130000),
    ("Full Stack Developer", "Full Stack Development", "React,Node.js,PostgreSQL", "remote", 110000, 150000),
    ("QA Automation Engineer", "Software Testing", "Playwright,JavaScript,Testing", "hybrid", 90000, 125000),
    ("Software Engineering Intern", "Internships", "Python,Git,Testing", "remote", 42000, 60000),
    ("Software Engineer", "Software Development", "Java,Git,SQL", "hybrid", 105000, 150000),
    ("Product Manager", "Product Management", "Product Strategy,Roadmapping,Stakeholder Management", "hybrid", 120000, 165000),
    ("UX Researcher", "UX Research", "User Research,Accessibility,Communication", "remote", 95000, 135000),
    ("Data Analyst", "Data Analytics", "SQL,Python,Tableau", "hybrid", 85000, 120000),
    ("Data Engineer", "Data Engineering", "Python,Spark,Airflow", "remote", 125000, 165000),
    ("Analytics Engineer", "Analytics Engineering", "SQL,dbt,Data Modeling", "hybrid", 110000, 150000),
    ("Business Intelligence Developer", "Business Intelligence", "SQL,Power BI,Tableau", "hybrid", 100000, 140000),
    ("AI Engineer", "Artificial Intelligence", "Python,PyTorch,Machine Learning", "remote", 145000, 190000),
    ("NLP Engineer", "Natural Language Processing", "Python,Natural Language Processing,Transformers", "remote", 140000, 185000),
    ("Computer Vision Engineer", "Computer Vision", "Python,PyTorch,Computer Vision", "hybrid", 135000, 180000),
    ("iOS Developer", "Mobile Development", "Swift,SwiftUI,REST", "hybrid", 115000, 160000),
    ("Android Developer", "Mobile Development", "Kotlin,Android,REST", "remote", 110000, 155000),
    ("Site Reliability Engineer", "Site Reliability Engineering", "Linux,Prometheus,Kubernetes", "hybrid", 130000, 175000),
    ("Security Engineer", "Security Engineering", "Python,Linux,SIEM", "on-site", 120000, 165000),
    ("Technical Program Manager", "Program Management", "Agile,Stakeholder Management,Project Management", "hybrid", 125000, 170000),
    ("Business Analyst", "Business Analysis", "SQL,Requirements Analysis,Communication", "hybrid", 85000, 120000),
    ("Technical Writer", "Technical Writing", "Technical Writing,Documentation,REST", "remote", 80000, 115000),
    ("Customer Success Manager", "Customer Success", "Communication,Project Management,Analytics", "remote", 90000, 130000),
    ("Product Marketing Manager", "Product Marketing", "Product Strategy,Analytics,Communication", "hybrid", 105000, 150000),
    ("Solutions Architect", "Cloud Architecture", "AWS,System Design,Kubernetes", "remote", 140000, 185000),
    ("Technical Support Engineer", "Technical Support", "Linux,SQL,Communication", "on-site", 75000, 110000),
]
CANDIDATE_ROLES = ROLES[:12]
SOURCE_CHECKED_ON = date(2026, 12, 6)
OFFICIAL_JOBS = [
    {
        "company": "Amazon",
        "title": "Software Development Engineer, Amazon Business India",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 3,
        "maximum_experience": None,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Build software for Amazon's India business, including customer and seller experiences, "
                       "mobile-first products, payments, and e-commerce. The official listing describes work "
                       "across scalable services and technologies including AWS, JavaScript, and React.",
        "responsibilities": "Design, implement, and deploy applications for Amazon.in; own delivery of system "
                            "components; and contribute to quality planning and engineering execution.",
        "qualifications": "The employer lists 3+ years of professional software development experience, 2+ years "
                          "of design or architecture experience, and experience programming in at least one language.",
        "skills": ["AWS", "JavaScript", "React", "Machine Learning", "Distributed Systems"],
        "required_skills": [],
        "external_apply_url": "https://www.amazon.jobs/applicant/jobs/10605712/apply",
    },
    {
        "company": "Amazon",
        "title": "Software Dev Engineer I, L4",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 1,
        "maximum_experience": 3,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Develop and maintain software and automation solutions for product components. The employer "
                       "describes secure, stable, testable code and participation in design and testing.",
        "responsibilities": "Implement software features, extend automation frameworks, create or improve test tools, "
                            "and troubleshoot defects.",
        "qualifications": "The employer lists a bachelor's degree in Computer Science or Engineering and 1-3 years "
                          "of experience as a software development engineer.",
        "skills": ["AWS", "Software Testing", "Unit Testing", "Algorithms", "Data Structures"],
        "required_skills": [],
        "external_apply_url": "https://www.amazon.jobs/applicant/jobs/10605737/apply",
    },
    {
        "company": "Amazon",
        "title": "Sr. Software Development Engineer",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 5,
        "maximum_experience": None,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Lead design and architecture for large-scale distributed systems as an SDE III, owning complex "
                       "technical problems through production.",
        "responsibilities": "Set technical direction, guide system design, and work with product and engineering "
                            "partners to deliver scalable systems.",
        "qualifications": "The employer lists 5+ years of professional software development experience, programming "
                          "experience, and experience leading design or architecture.",
        "skills": ["Software Development", "System Design", "Distributed Systems", "Scalability", "Programming"],
        "required_skills": [],
        "external_apply_url": "https://www.amazon.jobs/applicant/jobs/10610986/apply",
    },
    {
        "company": "Microsoft",
        "title": "Software Engineer II - AI/ML Infrastructure CoreAI",
        "category": "Artificial Intelligence",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 0,
        "maximum_experience": None,
        "work_mode": "hybrid",
        "employment_type": "not specified",
        "description": "Software engineering role in Microsoft's AI/ML Infrastructure CoreAI organization. The official "
                       "India careers listing specifies Bengaluru and three days per week in office.",
        "responsibilities": "See the employer's listing for the full role description and requirements.",
        "qualifications": "See the employer's listing for the current qualifications.",
        "skills": ["Artificial Intelligence", "Machine Learning", "Python", "Distributed Systems"],
        "required_skills": [],
        "external_apply_url": "https://apply.careers.microsoft.com/careers/job/1970393557114738?hl=en",
    },
    {
        "company": "Microsoft",
        "title": "Senior Software Engineer",
        "category": "Software Development",
        "location": "Hyderabad, Telangana",
        "minimum_experience": 0,
        "maximum_experience": None,
        "work_mode": "hybrid",
        "employment_type": "not specified",
        "description": "Senior Software Engineer opening in Hyderabad. Microsoft's official India careers listing "
                       "specifies three days per week in office.",
        "responsibilities": "See the employer's listing for the full role description and requirements.",
        "qualifications": "See the employer's listing for the current qualifications.",
        "skills": ["Software Development", "Computer Science", "System Design"],
        "required_skills": [],
        "external_apply_url": "https://apply.careers.microsoft.com/careers/job/1970393557114740?hl=en",
    },
    {
        "company": "Microsoft",
        "title": "Senior Software Engineer",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 0,
        "maximum_experience": None,
        "work_mode": "remote",
        "employment_type": "not specified",
        "description": "Remote Senior Software Engineer opening in Bengaluru. Microsoft's official India careers "
                       "listing specifies zero required in-office days.",
        "responsibilities": "See the employer's listing for the full role description and requirements.",
        "qualifications": "See the employer's listing for the current qualifications.",
        "skills": ["Software Development", "Computer Science", "System Design"],
        "required_skills": [],
        "external_apply_url": "https://apply.careers.microsoft.com/careers/job/1970393557114195?hl=en",
    },
    {
        "company": "Wipro Limited",
        "title": "DEVELOPER L4",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 5,
        "maximum_experience": 8,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Design, test, and maintain software programs for client systems. Wipro's listing names "
                       "Collibra AI Governance as a mandatory skill and gives 5-8 years of experience.",
        "responsibilities": "Understand requirements, develop software solutions, automate validation, investigate "
                            "issues, and coordinate with project teams.",
        "qualifications": "The employer lists Collibra AI Governance as a mandatory skill and 5-8 years of experience.",
        "skills": ["Collibra AI Governance", "Software Development", "Software Testing", "Quality Assurance"],
        "required_skills": ["Collibra AI Governance"],
        "external_apply_url": "https://careers.wipro.com/job/Bengaluru-DEVELOPER-L4-IND-560035/1379210455/",
    },
    {
        "company": "Wipro Limited",
        "title": "DEVELOPER L2",
        "category": "Software Development",
        "location": "Bengaluru, Karnataka",
        "minimum_experience": 1,
        "maximum_experience": 3,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Develop and test assigned software modules. Wipro's listing names IPython as a mandatory skill "
                       "and gives 1-3 years of experience.",
        "responsibilities": "Deliver assigned code modules, execute tests, support implementation, and document "
                            "project specifications and status.",
        "qualifications": "The employer lists IPython as a mandatory skill and 1-3 years of experience.",
        "skills": ["IPython", "Software Development", "Unit Testing", "Documentation"],
        "required_skills": ["IPython"],
        "external_apply_url": "https://careers.wipro.com/job/Bengaluru-DEVELOPER-L2-IND-560035/1379130355/",
    },
    {
        "company": "Wipro Limited",
        "title": "Junior .NET Software Engineer Channels",
        "category": "Software Development",
        "location": "Mumbai, Maharashtra",
        "minimum_experience": 3,
        "maximum_experience": 5,
        "work_mode": "not specified",
        "employment_type": "not specified",
        "description": "Develop and test software modules based on client requirements. Wipro's listing names FullStack "
                       "Microsoft .NET Smart Web App as a mandatory skill and gives 3-5 years of experience.",
        "responsibilities": "Develop and test modules, support implementation, maintain project documentation, "
                            "and collaborate with cross-functional teams.",
        "qualifications": "The employer lists FullStack Microsoft .NET Smart Web App as a mandatory skill and 3-5 "
                          "years of experience.",
        "skills": [".NET", "C#", "FullStack Microsoft .NET Smart Web App", "Unit Testing", "Documentation"],
        "required_skills": ["FullStack Microsoft .NET Smart Web App"],
        "external_apply_url": "https://careers.wipro.com/job/Junior-_NET-Software-Engineer-Channels/203309-en_US/",
    },
]
LEGACY_COMPANY_NAMES = ["Linear Labs", "Orbit", "Layers", "Northstar", "Forma", "Daybreak", "Commonplace",
                        "Latitude", "Fieldwork", "Signal Works"]
EXTRA = """C++,C#,.NET,Go,Rust,Ruby,Swift,Kotlin,PHP,Scala,Haskell,Elixir,Erlang,OCaml,Julia,R,MATLAB,
Perl,Lua,Dart,Flutter,React Native,Angular,Vue,Svelte,Next.js,Nuxt,HTML,Sass,Tailwind CSS,Storybook,
UX Research,Accessibility,Wireframing,Typography,Motion Design,Illustrator,Photoshop,Framer,Sketch,
FastAPI,Flask,Spring Boot,Express,Rails,Laravel,Redis,MongoDB,MySQL,SQLite,Oracle,BigQuery,Snowflake,
Airflow,Spark,Kafka,dbt,Databricks,Excel,Tableau,Power BI,NumPy,TensorFlow,Machine Learning,
Natural Language Processing,Computer Vision,Statistics,A/B Testing,Data Modeling,ETL,Azure,GCP,
Ansible,Prometheus,Grafana,Nginx,GitHub Actions,Jenkins,Helm,Argo CD,Shell,Bash,PowerShell,
Unit Testing,Test Automation,Selenium,Cypress,Jest,Vitest,Pytest,Agile,Scrum,Communication,
Leadership,Project Management,Product Strategy,Stakeholder Management,Technical Writing,REST,GraphQL,
Product Management,Roadmapping,User Research,Transformers,SwiftUI,Android,Requirements Analysis,
Documentation,Analytics,System Design"""
ALIASES = {"JavaScript": ["JS"], "React": ["ReactJS", "React.js"], "PostgreSQL": ["Postgres"],
           "Machine Learning": ["ML"], "Natural Language Processing": ["NLP"], "AWS": ["Amazon Web Services"]}


class Command(BaseCommand):
    help = "Seed demo accounts and official India job listings. Requires DEMO_MODE=1 and a supplied password."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True)

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Demo mode must be enabled.")
        password = options["password"]
        if len(password) < 12:
            raise CommandError("Use a demo password with at least 12 characters.")
        with transaction.atomic():
            self.seed(password)
        self.stdout.write(self.style.SUCCESS("Demo accounts and official India job listings are ready."))

    def seed(self, password):
        def user(email, role, first, last):
            existing = User.objects.filter(email=email).first()
            if existing:
                return existing
            return User.objects.create_user(email, password, role=role, first_name=first, last_name=last,
                                            is_verified=True, is_staff=role == "admin", is_superuser=role == "admin")

        user("admin@workframe.test", "admin", "Avery", "Admin")
        recruiters = [user(f"recruiter{i or ''}@workframe.test", "recruiter", ["Jordan", "Morgan", "Casey", "Quinn", "Taylor"][i],
                           "Recruiting") for i in range(5)]
        names = {name.strip() for name in EXTRA.replace("\n", "").split(",")} | {
            name for role in ROLES for name in role[2].split(",")} | {
            name for role in OFFICIAL_JOBS for name in role["skills"]}
        skills = {}
        for name in sorted(names):
            skills[name], _ = Skill.objects.get_or_create(name=name, defaults={"aliases": ALIASES.get(name, [])})
        Company.objects.filter(name__in=LEGACY_COMPANY_NAMES).delete()
        companies = []
        now = timezone.now()
        companies_by_name = {}
        for i, (name, industry, location, color, website, description) in enumerate(COMPANIES):
            recruiter = recruiters[i]
            RecruiterProfile.objects.get_or_create(user=recruiter, defaults={"designation": "Talent Partner",
                                                                            "verification_status": "approved"})
            company, _ = Company.objects.update_or_create(name=name, defaults={"slug": slugify(name),
                "owner": recruiter, "industry": industry, "location": location, "color": color, "verified": False,
                "website": website, "company_size": "", "description": description})
            companies.append(company)
            companies_by_name[name] = company
        official_urls = [role["external_apply_url"] for role in OFFICIAL_JOBS]
        Job.objects.filter(company__in=companies, external_apply_url__gt="").exclude(
            external_apply_url__in=official_urls).delete()
        for role in OFFICIAL_JOBS:
            company = companies_by_name[role["company"]]
            category, _ = JobCategory.objects.get_or_create(slug=slugify(role["category"]),
                                                             defaults={"name": role["category"]})
            fields = {
                "recruiter": company.owner,
                "category": category,
                "description": role["description"],
                "responsibilities": role["responsibilities"],
                "qualifications": role["qualifications"],
                "location": role["location"],
                "work_mode": role["work_mode"],
                "employment_type": role["employment_type"],
                "minimum_experience": role["minimum_experience"],
                "maximum_experience": role["maximum_experience"],
                "minimum_salary": None,
                "maximum_salary": None,
                "currency": "INR",
                "application_deadline": now + timedelta(days=30),
                "external_apply_url": role["external_apply_url"],
                "source_checked_on": SOURCE_CHECKED_ON,
                "status": "published",
                "published_at": now,
            }
            job, _ = Job.objects.update_or_create(
                company=company, external_apply_url=role["external_apply_url"],
                defaults={"title": role["title"], **fields})
            JobSkill.objects.filter(job=job).delete()
            JobSkill.objects.bulk_create([
                JobSkill(job=job, skill=skills[name], is_required=name in role["required_skills"])
                for name in role["skills"]
            ])
        for i in range(30):
            account = user(f"candidate{i or ''}@workframe.test", "candidate", ["Alex", "Sam", "Riley", "Jamie", "Devon"][i % 5], f"Demo {i + 1}")
            role = CANDIDATE_ROLES[(i + 3) % len(CANDIDATE_ROLES)]
            candidate, created = CandidateProfile.objects.get_or_create(user=account, defaults={"headline": role[0],
                "professional_summary": f"I build reliable products using {role[2].replace(',', ', ')}.",
                "location": "San Francisco, CA", "years_of_experience": i % 5 + 2, "preferred_work_mode": "remote"})
            if created:
                candidate.skills.set([skills[name] for name in role[2].split(",")])
        candidate = User.objects.get(email="candidate@workframe.test").candidate
        sample = "Alex Demo\nBackend Engineer\nPython, Django, PostgreSQL, Docker and REST\nBuilt transactional job services."
        examples = Path(os.getenv("DEMO_SAMPLE_DIR", settings.BASE_DIR.parent / "docs" / "samples"))
        examples.mkdir(parents=True, exist_ok=True)
        with fitz.open() as pdf:
            pdf.new_page().insert_text((72, 72), sample)
            (examples / "sample-resume.pdf").write_bytes(pdf.tobytes())
        doc = Document()
        for line in sample.splitlines():
            doc.add_paragraph(line)
        data = BytesIO()
        doc.save(data)
        (examples / "sample-resume.docx").write_bytes(data.getvalue())
        if not candidate.resumes.exists():
            resume = Resume(candidate=candidate, original_filename="sample-resume.pdf", extracted_text=sample,
                            parsed_data={"skills": [{"id": skills[name].pk, "name": name} for name in ("Python", "Django", "PostgreSQL")]},
                            processing_status="completed", confirmed=True)
            import hashlib
            contents = (examples / "sample-resume.pdf").read_bytes()
            resume.content_hash = hashlib.sha256(contents).hexdigest()
            resume.file.save("sample-resume.pdf", ContentFile(contents))
            resume.confirmed_skills.set([skills[name] for name in ("Python", "Django", "PostgreSQL")])
            for status, job in zip(("submitted", "shortlisted", "reviewed"),
                                   Job.objects.filter(external_apply_url="").order_by("-published_at")[3:6]):
                application = Application.objects.create(candidate=candidate, job=job, resume=resume, status=status)
                ApplicationStatusHistory.objects.create(application=application, actor=candidate.user, status=status)
            Notification.objects.create(user=candidate.user, message="Your sample resume is ready. Explore your job matches.")
        refresh(candidate)
