"""Pre-fill the database with demo users, projects, labels, tasks and comments.

python manage.py seed_demo           # does nothing if the demo data already exists
python manage.py seed_demo --reset   # wipe the demo data and recreate it
"""

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.projects.models import Label, Project, ProjectMember
from apps.projects.services import create_project
from apps.tasks.models import Comment, Task

User = get_user_model()

DEMO_PASSWORD = "Demo@1234"
DEMO_DOMAIN = "taskflow.dev"

USERS = [
    ("alice", "Alice Rahman"),
    ("bob", "Bob Karim"),
    ("carol", "Carol Chowdhury"),
    ("dan", "Dan Hossain"),
    ("eve", "Eve Akter"),
]

LABELS = [
    ("bug", "#e5484d"),
    ("feature", "#3e63dd"),
    ("design", "#8e4ec6"),
    ("docs", "#12a594"),
    ("urgent", "#f76b15"),
]

PROJECTS = [
    {
        "name": "Company Website Redesign",
        "description": "New marketing site: fresh design, faster pages, better SEO.",
        "owner": "alice",
        "members": ["bob", "carol", "dan"],
        "tasks": [
            "Audit current site analytics",
            "Draft new sitemap",
            "Design homepage hero section",
            "Design pricing page",
            "Build responsive navigation",
            "Fix login button on mobile",
            "Set up image CDN",
            "Write copy for About page",
            "Migrate blog posts",
            "Add cookie consent banner",
            "Improve Lighthouse score above 90",
            "Set up redirects from old URLs",
            "Add structured data for SEO",
            "Contact form spam protection",
            "Accessibility review (WCAG AA)",
            "Footer links broken on Safari",
            "Create 404 page",
            "Launch checklist",
            "Dark mode colour tokens",
            "Newsletter signup integration",
            "Team page photos",
            "Cross-browser testing",
        ],
    },
    {
        "name": "Mobile App v2",
        "description": "Second major release of the iOS and Android app.",
        "owner": "bob",
        "members": ["alice", "dan", "eve"],
        "tasks": [
            "Push notification opt-in screen",
            "Offline mode for task list",
            "Crash on Android 12 when rotating",
            "Biometric login",
            "Redesign onboarding flow",
            "In-app feedback form",
            "Reduce app size below 40 MB",
            "Deep links from email",
            "Write release notes",
            "Update App Store screenshots",
            "Sync conflicts when editing offline",
            "Add analytics events",
            "Settings screen refresh",
            "Token refresh race condition",
            "Localise into Bangla",
            "Beta test with 50 users",
            "Accessibility labels for icons",
            "Profile picture upload",
            "Search with filters",
            "Fix slow startup on older phones",
        ],
    },
    {
        "name": "Office IT Setup",
        "description": "Equipment, accounts and network for the new office.",
        "owner": "carol",
        "members": ["alice", "eve"],
        "tasks": [
            "Order laptops for new hires",
            "Set up Wi-Fi with guest network",
            "Configure shared printer",
            "Create email accounts",
            "Password manager rollout",
            "Write IT onboarding guide",
            "Back up shared drive nightly",
            "Meeting room screen setup",
            "VPN access for remote staff",
            "Label all network cables",
            "Asset inventory spreadsheet",
            "UPS for the server cabinet",
            "Set up 2FA for admin accounts",
            "Replace broken monitor in room 3",
            "Software licence audit",
            "Security awareness session",
            "Install door access system",
            "Printer driver issue on macOS",
        ],
    },
]

COMMENTS = [
    "I can pick this up tomorrow.",
    "Blocked until we hear back from the client.",
    "Pushed a first version, please review.",
    "Can we split this into two smaller tasks?",
    "Looks good to me.",
    "Found the root cause, fix is on the way.",
    "Moving the due date, this depends on the design sign-off.",
    "Tested on Chrome, Firefox and Safari: all fine.",
    "Who owns this now?",
    "Done, closing.",
]


def demo_email(handle: str) -> str:
    return f"{handle}@{DEMO_DOMAIN}"


class Command(BaseCommand):
    help = "Create demo users, projects, labels, tasks and comments (password: Demo@1234)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first.")
        parser.add_argument("--seed", type=int, default=42, help="Random seed (default 42).")

    def handle(self, *args, reset=False, seed=42, **options):
        demo_users = User.objects.filter(email__endswith=f"@{DEMO_DOMAIN}")
        if reset:
            deleted = self._wipe(demo_users)
            self.stdout.write(self.style.WARNING(f"Removed existing demo data ({deleted} users)."))
        elif demo_users.filter(email=demo_email("alice")).exists():
            self.stdout.write("Demo data already exists; nothing to do. Use --reset to recreate it.")
            return

        with transaction.atomic():
            counts = self._create(random.Random(seed))
        self.stdout.write(
            self.style.SUCCESS(
                "Demo data created: {users} users, {projects} projects, {labels} labels, "
                "{tasks} tasks, {comments} comments. Log in as alice@taskflow.dev / Demo@1234.".format(
                    **counts
                )
            )
        )

    @transaction.atomic
    def _wipe(self, demo_users) -> int:
        Project.objects.filter(owner__in=demo_users).delete()
        count = demo_users.count()
        demo_users.delete()
        return count

    def _create(self, rng: random.Random) -> dict:
        users = {}
        for handle, name in USERS:
            users[handle] = User.objects.create_user(
                email=demo_email(handle), name=name, password=DEMO_PASSWORD
            )

        today = timezone.localdate()
        now = timezone.now()
        statuses = [Task.Status.TODO] * 4 + [Task.Status.IN_PROGRESS] * 3 + [Task.Status.DONE] * 4
        priorities = [Task.Priority.LOW] * 3 + [Task.Priority.MEDIUM] * 4 + [Task.Priority.HIGH] * 3
        counts = {"users": len(users), "projects": 0, "labels": 0, "tasks": 0, "comments": 0}

        for spec in PROJECTS:
            owner = users[spec["owner"]]
            project = create_project(owner=owner, name=spec["name"], description=spec["description"])
            ProjectMember.objects.bulk_create(
                ProjectMember(project=project, user=users[h], role=ProjectMember.Role.MEMBER)
                for h in spec["members"]
            )
            team = [owner, *(users[h] for h in spec["members"])]
            labels = Label.objects.bulk_create(Label(project=project, name=n, color=c) for n, c in LABELS)
            counts["projects"] += 1
            counts["labels"] += len(labels)

            for title in spec["tasks"]:
                status = rng.choice(statuses)
                # Spread due dates from 3 weeks ago to 6 weeks ahead; some tasks have none.
                due = today + timedelta(days=rng.randint(-21, 42)) if rng.random() < 0.85 else None
                if status != Task.Status.DONE and due and due < today and rng.random() < 0.5:
                    due = today + timedelta(days=rng.randint(1, 14))  # keep overdue to a realistic share
                task = Task.objects.create(
                    project=project,
                    title=title,
                    description=f"{title}. Part of {project.name}.",
                    status=status,
                    priority=rng.choice(priorities),
                    due_date=due,
                    assignee=rng.choice(team) if rng.random() < 0.85 else None,
                    created_by=rng.choice(team),
                    completed_at=(
                        now - timedelta(days=rng.randint(0, 20)) if status == Task.Status.DONE else None
                    ),
                )
                lowered = title.lower()
                picked = (
                    {labels[0]}
                    if any(w in lowered for w in ("fix", "broken", "crash", "issue", "race"))
                    else set()
                )
                picked.update(rng.sample(labels, k=rng.randint(0, 2)))
                task.labels.set(picked)
                counts["tasks"] += 1

                for _ in range(rng.choice([0, 0, 1, 2, 3])):
                    Comment.objects.create(task=task, author=rng.choice(team), body=rng.choice(COMMENTS))
                    counts["comments"] += 1

        return counts
