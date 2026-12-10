
from django import forms
from django.forms import inlineformset_factory

from .models import (
    PlayerConversation,
    ConversationPoint,
    ConversationPointVideo,
)
from apps.core.choices import CompetitionType, SeasonChoices, PitchType



class PlayerConversationForm(forms.ModelForm):

    season = forms.ChoiceField(
        choices=SeasonChoices.choices,
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    class Meta:
        model = PlayerConversation
        fields = [
            "season",
            "cycle_name",
            "conversation_date",
            "summary",
        ]

        widgets = {
            "cycle_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Example: First Conversation",
            }),
            "conversation_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "summary": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
            }),
        }

class ConversationPointForm(forms.ModelForm):

    class Meta:
        model = ConversationPoint
        fields = [
            "point_type",
            "category",
            "title",
            "description",
            "action_plan",
            "target_date",
            "previous_point",
            "progress_status",
            "coach_notes",
            "order",
        ]

        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "action_plan": forms.Textarea(attrs={"rows": 3}),
            "coach_notes": forms.Textarea(attrs={"rows": 2}),
            "target_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, conversation=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["previous_point"].required = False

        if conversation:
            self.fields["previous_point"].queryset = (
                ConversationPoint.objects
                .filter(conversation__player=conversation.player)
                .exclude(conversation=conversation)
                .order_by("-conversation__conversation_date")
            )


class ConversationPointVideoForm(forms.ModelForm):

    class Meta:
        model = ConversationPointVideo
        fields = [
            "title",
            "youtube_url",
            "description",
            "start_seconds",
            "end_seconds",
        ]


ConversationPointVideoFormSet = inlineformset_factory(
    ConversationPoint,
    ConversationPointVideo,
    form=ConversationPointVideoForm,
    extra=2,
    can_delete=True,
)
