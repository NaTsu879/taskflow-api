from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.accounts.serializers import UserSummarySerializer
from apps.projects.models import Label
from apps.projects.serializers import LabelSummarySerializer

from . import services
from .models import Comment, Task

User = get_user_model()


class TaskSerializer(serializers.ModelSerializer):
    assignee = UserSummarySerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee",
        queryset=User.objects.all(),
        allow_null=True,
        required=False,
        write_only=True,
        help_text="Must be a member of the project. Send null to unassign.",
    )
    labels = LabelSummarySerializer(many=True, read_only=True)
    label_ids = serializers.PrimaryKeyRelatedField(
        source="labels",
        queryset=Label.objects.all(),
        many=True,
        required=False,
        write_only=True,
        help_text="Labels from the same project. Replaces the current set.",
    )
    created_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = Task
        fields = [
            "id",
            "project",
            "title",
            "description",
            "status",
            "priority",
            "due_date",
            "assignee",
            "assignee_id",
            "labels",
            "label_ids",
            "created_by",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project", "created_by", "completed_at", "created_at", "updated_at"]

    def validate(self, attrs):
        # Business rules live in services; run them here too so all errors come back together as a 400.
        project = self.instance.project if self.instance else self.context["project"]
        if "assignee" in attrs:
            services.validate_assignee(project, attrs["assignee"])
        if "labels" in attrs:
            services.validate_labels(project, attrs["labels"])
        return attrs

    def create(self, validated_data):
        return services.create_task(
            project=self.context["project"],
            created_by=self.context["request"].user,
            **validated_data,
        )

    def update(self, instance, validated_data):
        return services.update_task(instance, **validated_data)


class CommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "task", "author", "body", "created_at", "updated_at"]
        read_only_fields = ["id", "task", "author", "created_at", "updated_at"]

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment can't be empty.")
        return value
