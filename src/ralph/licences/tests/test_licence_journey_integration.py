from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from ralph.accounts.tests.factories import RegionFactory, SuperuserFactory, UserFactory
from ralph.back_office.models import BackOfficeAsset, BackOfficeAssetStatus
from ralph.back_office.tests.factories import BackOfficeAssetFactory
from ralph.lib.transitions.models import run_field_transition
from ralph.lib.transitions.tests import TransitionTestCase
from ralph.licences.models import BaseObjectLicence, Licence, LicenceUser
from ralph.licences.tests.factories import LicenceFactory


class LicenceJourneyIntegrationTests(TransitionTestCase):
    def setUp(self):
        super().setUp()
        self.region = RegionFactory()
        self.licence = LicenceFactory(region=self.region, number_bought=3)
        self.asset = self.new_asset()
        self.user = UserFactory()
        self.requester = SuperuserFactory()

    def new_asset(self):
        return BackOfficeAssetFactory(region=self.region, status=BackOfficeAssetStatus.new)

    def assign(self, quantity=1, asset=None, licence=None):
        return BaseObjectLicence.objects.create(
            licence=licence or self.licence, base_object=asset or self.asset, quantity=quantity)

    def balance(self, licence=None):
        fresh = Licence.objects.get(pk=(licence or self.licence).pk)
        return fresh.used, fresh.free

    def make_transition(self, name, actions, source, target):
        return self._create_transition(BackOfficeAsset, name, actions, 'status',
                                       [source.id], target.id)[1]

    def run_transition(self, transition, data=None):
        success, _ = run_field_transition([self.asset], transition, field='status',
                                         requester=self.requester, data=data or {})
        self.asset.refresh_from_db()
        return success

    def test_i01_manager_and_property_agree(self):
        self.assign(2)
        LicenceUser.objects.create(licence=self.licence, user=self.user, quantity=1)
        annotated = Licence.objects_used_free.get(pk=self.licence.pk)
        self.assertEqual((annotated.user_count, annotated.baseobject_count), (1, 2))
        self.assertEqual((annotated.used, annotated.free), (3, 0))
        self.assertEqual(self.balance(), (3, 0))

    def test_i02_below_limit(self):
        self.assign(2)
        self.assertEqual(self.balance(), (2, 1))
        self.assertTrue(Licence.get_autocomplete_queryset().filter(pk=self.licence.pk).exists())

    def test_i03_at_limit(self):
        self.assign(3)
        self.assertEqual(self.balance(), (3, 0))
        self.assertFalse(Licence.get_autocomplete_queryset().filter(pk=self.licence.pk).exists())

    def test_i04_model_does_not_enforce_hypothesized_limit(self):
        # RN3 is an inferred business requirement, pending confirmation.
        self.assign(3)
        other = self.new_asset()
        assignment = BaseObjectLicence(licence=self.licence, base_object=other, quantity=1)
        assignment.full_clean()
        assignment.save()
        self.assertTrue(BaseObjectLicence.objects.filter(licence=self.licence, base_object=other).exists())
        self.assertEqual(self.balance(), (4, -1))

    def test_i05_zero_quantity_hypothesis_is_not_enforced(self):
        # Hypothesis: assigned quantity must be at least one.
        assignment = BaseObjectLicence(licence=self.licence, base_object=self.asset, quantity=0)
        assignment.full_clean()
        assignment.save()
        self.assertEqual(BaseObjectLicence.objects.get(pk=assignment.pk).quantity, 0)

    def test_i06_duplicate_pairs(self):
        self.assign()
        LicenceUser.objects.create(licence=self.licence, user=self.user, quantity=1)
        for model, fields in [(BaseObjectLicence, {'base_object': self.asset}),
                              (LicenceUser, {'user': self.user})]:
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(licence=self.licence, quantity=1, **fields)
                self.assertEqual(self.balance(), (2, 1))

    def test_i07_user_and_asset_combined(self):
        LicenceUser.objects.create(licence=self.licence, user=self.user, quantity=1)
        self.assign(2)
        self.assertEqual(self.balance(), (3, 0))

    def test_i08_repeated_delivery(self):
        for _ in range(2):
            BackOfficeAsset.assign_licence([self.asset], licences=[self.licence])
        self.assertEqual(BaseObjectLicence.objects.filter(licence=self.licence, base_object=self.asset).count(), 1)
        self.assertEqual(self.balance(), (1, 2))

    def test_i09_over_capacity_transition_is_allowed_under_hypothesis(self):
        self.assign(3, asset=self.new_asset())
        BackOfficeAsset.assign_licence([self.asset], licences=[self.licence])
        self.assertEqual(self.balance(), (4, -1))
        self.assertTrue(BaseObjectLicence.objects.filter(licence=self.licence, base_object=self.asset).exists())

    def test_i10_region_mismatch_transition(self):
        licence = LicenceFactory(region=RegionFactory(name="journey-other-region"))
        self.assertNotEqual(self.asset.region_id, licence.region_id)
        try:
            BackOfficeAsset.assign_licence([self.asset], licences=[licence])
        except ValidationError:
            pass
        self.assertFalse(BaseObjectLicence.objects.filter(licence=licence, base_object=self.asset).exists())
        self.assertEqual(self.balance(licence), (0, licence.number_bought))

    def test_i11_delivery_and_return(self):
        delivery = self.make_transition('Journey delivery', ['assign_user', 'assign_licence'],
                                        BackOfficeAssetStatus.new, BackOfficeAssetStatus.in_progress)
        returning = self.make_transition('Journey return', ['unassign_user', 'unassign_licences'],
                                         BackOfficeAssetStatus.in_progress, BackOfficeAssetStatus.new)
        self.assertTrue(self.run_transition(delivery, {'user': self.user.pk, 'licences': [self.licence]}))
        self.assertEqual(self.asset.user_id, self.user.pk)
        self.assertEqual(self.balance(), (1, 2))
        self.assertTrue(self.run_transition(returning))
        self.assertIsNone(self.asset.user_id)
        self.assertFalse(BaseObjectLicence.objects.filter(base_object=self.asset).exists())
        self.assertEqual(self.balance(), (0, 3))

    def test_i12_return_scope(self):
        self.assign()
        other = self.new_asset()
        self.assign(asset=other)
        BackOfficeAsset.unassign_licences([self.asset])
        self.assertTrue(BaseObjectLicence.objects.filter(licence=self.licence, base_object=other).exists())
        self.assertFalse(BaseObjectLicence.objects.filter(base_object=self.asset).exists())
        self.assertEqual(self.balance(), (1, 2))

    def test_i13_replace_licence(self):
        self.assign()
        replacement = LicenceFactory(region=self.region, number_bought=3)
        transition = self.make_transition('Journey replace', ['assign_licence', 'unassign_licences'],
                                          BackOfficeAssetStatus.new, BackOfficeAssetStatus.in_progress)
        self.assertTrue(self.run_transition(transition, {'licences': [replacement]}))
        self.assertEqual(list(BaseObjectLicence.objects.filter(base_object=self.asset).values_list('licence_id', flat=True)), [replacement.pk])
        self.assertEqual(self.balance(), (0, 3))
        self.assertEqual(self.balance(replacement), (1, 2))

    def test_i14_return_without_licences(self):
        other = self.new_asset()
        self.assign(asset=other)
        BackOfficeAsset.unassign_licences([self.asset])
        self.assertFalse(BaseObjectLicence.objects.filter(base_object=self.asset).exists())
        self.assertEqual(self.balance(), (1, 2))
