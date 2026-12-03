from rest_framework import serializers

from apps.accounts.serializers import UserSummarySerializer

from . import services
from .models import Label, Project, ProjectMember


class ProjectSerializer(serializers.ModelSerializer):
    owner = UserSummarySerializer(read_only=True)
    my_role = serializers.CharField(read_only=True, help_text="Your role in this project.")
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "owner",
            "is_archived",
            "my_role",
            "member_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "owner", "created_at", "updated_at"]

    def create(self, validated_data):
        return services.create_project(owner=self.context["request"].user, **validated_data)


class MemberUserSerializer(UserSummarySerializer):
    class Meta(UserSummarySerializer.Meta):
        fields = ["id", "name", "email"]


class ProjectMemberSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)

    class Meta:
        model = ProjectMember
        fields = ["user", "role", "joined_at"]


class AddMemberSerializer(serializers.Serializer):
    email = serializers.EmailField()


class LabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Label
        fields = ["id", "project", "name", "color"]
        read_only_fields = ["id", "project"]

    def validate(self, attrs):
        project = self.instance.project if self.instance else self.context["project"]
        if "name" in attrs:
            services.validate_label_name_unique(project=project, name=attrs["name"], instance=self.instance)
        return attrs


class LabelSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Label
        fields = ["id", "name", "color"]


class MemberStatsSerializer(serializers.Serializer):
    user = UserSummarySerializer()
    role = serializers.CharField()
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    done = serializers.IntegerField()


class ProjectStatsSerializer(serializers.Serializer):
    """Shape of GET /projects/{id}/stats/ (documentation only)."""

    total = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_priority = serializers.DictField(child=serializers.IntegerField())
    overdue = serializers.IntegerField()
    unassigned = serializers.IntegerField()
    per_member = MemberStatsSerializer(many=True)
