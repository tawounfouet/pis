from django.urls import path

from pis_server.timeline.views import CorrectionView, ReconciliationCaseView

urlpatterns = [
    path("api/v2/life-events/<uuid:event_id>/corrections", CorrectionView.as_view()),
    path("api/v2/life-events/<uuid:event_id>/cases/<uuid:case_id>", ReconciliationCaseView.as_view()),
]
