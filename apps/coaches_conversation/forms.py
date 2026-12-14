from django import forms
from django.forms import inlineformset_factory

from .models import (
    ConversationPeriod,
    PlayerConversation,
    ConversationPoint,
    ConversationPointVideo,
)

from apps.core.choices import SeasonChoices


class ConversationPeriodForm(forms.ModelForm):
    season = forms.ChoiceField(
        choices=SeasonChoices.choices,
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    class Meta:
        model = ConversationPeriod
        fields = [
            "name",
            "season",
            "start_date",
            "end_date",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Example: First Conversation",
            }),
            "start_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "end_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
        }


class ConversationPeriodSelectForm(forms.Form):
    period = forms.ModelChoiceField(
        queryset=ConversationPeriod.objects.none(),
        empty_label="Select a conversation period",
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["period"].queryset = (
            ConversationPeriod.objects
            .filter(status=ConversationPeriod.Status.OPEN)
            .order_by("-start_date")
        )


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