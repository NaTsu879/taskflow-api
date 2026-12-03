from django.contrib import admin

from .models import Label, Project, ProjectMember


class ProjectMemberInline(admin.TabularInline):
    model = ProjectMember
    extra = 0
    raw_id_fields = ["user"]


class LabelInline(admin.TabularInline):
    model = Label
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "is_archived", "created_at"]
    list_filter = ["is_archived"]
    search_fields = ["name", "owner__email"]
    raw_id_fields = ["owner"]
    inlines = [ProjectMemberInline, LabelInline]
