from django.urls import reverse
from rest_framework.test import APIClient

from ralph.accounts.tests.factories import RegionFactory, SuperuserFactory, UserFactory
from ralph.back_office.models import BackOfficeAsset, BackOfficeAssetStatus
from ralph.back_office.tests.factories import BackOfficeAssetFactory
from ralph.lib.transitions.tests import TransitionTestCase
from ralph.licences.models import BaseObjectLicence, Licence
from ralph.licences.tests.factories import LicenceFactory


class LicenceJourneySystemTests(TransitionTestCase):
    def setUp(self):
        super().setUp()
        self.region = RegionFactory()
        self.licence = LicenceFactory(region=self.region, number_bought=3)
        self.asset = self.new_asset()
        self.user = UserFactory()
        self.superuser = SuperuserFactory()
        self.api_client = APIClient()
        self.api_client.force_authenticate(self.superuser)
        self.client.force_login(self.superuser)

    def new_asset(self):
        return BackOfficeAssetFactory(region=self.region, status=BackOfficeAssetStatus.new)

    def balance(self, licence=None):
        fresh = Licence.objects.get(pk=(licence or self.licence).pk)
        return fresh.used, fresh.free

    def transitions(self):
        delivery = self._create_transition(BackOfficeAsset, 'Journey delivery',
            ['assign_user', 'assign_licence'], 'status', [BackOfficeAssetStatus.new.id],
            BackOfficeAssetStatus.in_progress.id)[1]
        returning = self._create_transition(BackOfficeAsset, 'Journey return',
            ['unassign_user', 'unassign_licences'], 'status', [BackOfficeAssetStatus.in_progress.id],
            BackOfficeAssetStatus.new.id)[1]
        return delivery, returning

    def post_transition(self, transition, data):
        return self.api_client.post(reverse('transitions-view', args=(transition.pk, self.asset.pk)), data)

    def deliver(self, transition):
        response = self.post_transition(transition, {'user': self.user.pk, 'licences': [self.licence.pk]})
        self.assertEqual(response.status_code, 201, response.data)

    def licence_detail(self):
        response = self.api_client.get(reverse('licence-detail', args=(self.licence.pk,)))
        self.assertEqual(response.status_code, 200)
        return response.data

    def assert_admin_balance(self, used, free):
        response = self.client.get(reverse('admin:licences_licence_change', args=(self.licence.pk,)))
        self.assertEqual(response.status_code, 200)
        instance = response.context['adminform'].form.instance
        self.assertEqual((instance.used, instance.free), (used, free))

    def api_assign(self, asset=None, quantity=1):
        return self.api_client.post(reverse('baseobjectlicence-list'), {
            'base_object': (asset or self.asset).pk, 'licence': self.licence.pk,
            'quantity': quantity}, format='json')

    def test_s01_delivery_http(self):
        delivery, _ = self.transitions()
        self.assert_admin_balance(0, 3)
        self.deliver(delivery)
        assigned = self.licence_detail()['base_objects']
        self.assertEqual(len(assigned), 1)
        self.assertTrue(assigned[0]['base_object'].endswith(reverse('baseobject-detail', args=(self.asset.pk,))))
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.user_id, self.user.pk)
        self.assert_admin_balance(1, 2)

    def test_s02_return_http(self):
        delivery, returning = self.transitions()
        self.deliver(delivery)
        response = self.post_transition(returning, {})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.licence_detail()['base_objects'], [])
        self.asset.refresh_from_db()
        self.assertIsNone(self.asset.user_id)
        self.assert_admin_balance(0, 3)

    def test_s03_api_at_limit(self):
        BaseObjectLicence.objects.create(licence=self.licence, base_object=self.new_asset(), quantity=2)
        response = self.api_assign()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.balance(), (3, 0))

    def test_s04_api_above_limit(self):
        BaseObjectLicence.objects.create(licence=self.licence, base_object=self.new_asset(), quantity=3)
        response = self.api_assign()
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(BaseObjectLicence.objects.filter(licence=self.licence, base_object=self.asset).exists())
        self.assertEqual(self.balance(), (3, 0))

    def test_s05_api_duplicate(self):
        first = self.api_assign()
        self.assertEqual(first.status_code, 201, first.data)
        second = self.api_assign()
        self.assertEqual(second.status_code, 400, second.data)
        self.assertEqual(self.balance(), (1, 2))

    def admin_assign(self, licence, asset, quantity):
        data = {
            'baseobjectlicence_set-TOTAL_FORMS': 1,
            'baseobjectlicence_set-INITIAL_FORMS': 0,
            'baseobjectlicence_set-MIN_NUM_FORMS': 0,
            'baseobjectlicence_set-MAX_NUM_FORMS': 1000,
            'baseobjectlicence_set-0-id': '',
            'baseobjectlicence_set-0-licence': licence.pk,
            'baseobjectlicence_set-0-base_object': asset.pk,
            'baseobjectlicence_set-0-quantity': quantity,
        }
        return self.client.post(reverse('admin:licences_licence_assignments', args=(licence.pk,)), data, follow=True)

    def test_s06_admin_limit(self):
        # Independent licences isolate the two boundary values (q=f and q=f+1).
        response = self.admin_assign(self.licence, self.asset, 3)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.balance(), (3, 0))
        other = LicenceFactory(region=self.region, number_bought=3)
        response = self.admin_assign(other, self.new_asset(), 4)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(BaseObjectLicence.objects.filter(licence=other).exists(),
                         'Admin accepted quantity greater than available capacity')
        self.assertEqual(self.balance(other), (0, 3))
        formsets = response.context['inline_admin_formsets']
        self.assertTrue(any(fs.formset.total_error_count() for fs in formsets))
