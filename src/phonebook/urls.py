"""URLs for app phonebook."""

from __future__ import annotations

from django.urls import include
from django.urls import path
from django.urls import re_path

from .views import ApiDectUpdateIPEI
from .views import DectExportJsonView
from .views import DectRegistrationCreateView
from .views import DectRegistrationDeleteView
from .views import DectRegistrationDetailView
from .views import DectRegistrationListView
from .views import DectRegistrationUpdateView
from .views import PhonebookListView
from .views import HandsetDeprovisionView
from .views import AtaDeprovisionView 

app_name = "phonebook"
urlpatterns = [
    path("", PhonebookListView.as_view(), name="list"),
    path("json/", DectExportJsonView.as_view(), name="json"),
    path(
        "dectregistrations/",
        include(
            [
                path(
                    "",
                    DectRegistrationListView.as_view(),
                    name="dectregistration_list",
                ),
                path(
                    "create/",
                    DectRegistrationCreateView.as_view(),
                    name="dectregistration_create",
                ),
                re_path(
                    r"^(?P<dect_number>\d{4,9})/",
                    include(
                        [
                            path(
                                "update/ipei/",
                                ApiDectUpdateIPEI.as_view(),
                                name="dectregistration_api_update_ipei",
                            ),
                            path(
                                "update/",
                                DectRegistrationUpdateView.as_view(),
                                name="dectregistration_update",
                            ),
                            path(
                                "delete/",
                                DectRegistrationDeleteView.as_view(),
                                name="dectregistration_delete",
                            ),
                            path(
                                "detail/",
                                DectRegistrationDetailView.as_view(),
                                name="dectregistration_detail",
                            ),
                            path(
                                "deprovision/",
                                HandsetDeprovisionView.as_view(),
                                name="handset_deprovision",
                            ),
                            path(
                                "deprovision/<int:ata>/<int:port>/",
                                AtaDeprovisionView.as_view(),
                                name="ata_deprovision",
                            ),
                        ],
                    ),
                ),
            ],
        ),
    ),
]
