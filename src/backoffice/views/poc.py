from __future__ import annotations

import logging

from django.contrib import messages
from django.db import transaction
from django.urls import reverse
from django.views.generic import ListView
from django.views.generic.edit import FormView

from phonebook.models import PocSettings
from camps.mixins import CampViewMixin
from backoffice.mixins import OrgaOrPocTeamViewMixin
from backoffice.forms import PocBackendSettingsForm
from phonebook.models import DectRegistration

logger = logging.getLogger(f"bornhack.{__name__}")

# ################# LAYERS ########################


class PocUserListView(CampViewMixin, OrgaOrPocTeamViewMixin, ListView):
    """View for the list of phonebook users."""

    model = DectRegistration 
    template_name = "poc_users.html"


class PocBackendSettingsView(CampViewMixin, OrgaOrPocTeamViewMixin, FormView):
    """View for showing and changing settings for POC."""

    template_name = "poc_backend_settings.html"
    form_class = PocBackendSettingsForm

    def get_initial(self):
        initial = super().get_initial()
        keys = self.form_class.base_fields.keys()
        stored = PocSettings.objects.filter(camp=self.camp, setting__in=keys).values_list("setting", "value")
        initial.update(dict(stored))
        return initial

    def form_valid(self, form):
        with transaction.atomic():
            for key, value in form.cleaned_data.items():
                if value:
                    PocSettings.objects.update_or_create(camp=self.camp, setting=key, defaults={"value": value})
        return super().form_valid(form)

    def get_success_url(self):
        messages.success(
            self.request,
            f"Configuration has been updated",
        )
        return reverse("backoffice:poc_user_list", kwargs={"camp_slug": self.camp.slug})
