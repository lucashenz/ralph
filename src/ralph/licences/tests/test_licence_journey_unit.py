from types import SimpleNamespace
from unittest.mock import call, patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from ralph.assets.models.base import BaseObject
from ralph.back_office.models import BackOfficeAsset
from ralph.licences.models import BaseObjectLicence, Licence, LicenceUser


class LicenceJourneyUnitTests(SimpleTestCase):
    def annotated(self, bought, users, assets):
        licence = Licence(pk=1, number_bought=bought)
        licence.user_count = users
        licence.baseobject_count = assets
        return licence

    def test_u01_unsaved(self):
        licence = Licence(number_bought=5)
        self.assertEqual((licence.used, licence.free), (0, 0))

    def test_u02_no_assignments(self):
        licence = self.annotated(3, 0, 0)
        self.assertEqual((licence.used, licence.free), (0, 3))

    def test_u03_no_free_licences(self):
        licence = self.annotated(3, 1, 2)
        self.assertEqual((licence.used, licence.free), (3, 0))

    def test_u04_negative_free(self):
        licence = self.annotated(3, 2, 2)
        self.assertEqual((licence.used, licence.free), (4, -1))

    def test_u05_null_counts(self):
        licence = self.annotated(3, None, None)
        self.assertEqual(licence.used, 0)

    def test_u06_unannotated_fallback(self):
        for assets, users, expected in [(2, 1, 3), (None, None, 0)]:
            with self.subTest(assets=assets, users=users):
                licence = Licence(pk=1, number_bought=3)
                with patch.object(BaseObjectLicence.objects, 'filter') as bo_filter, \
                     patch.object(LicenceUser.objects, 'filter') as user_filter:
                    bo_filter.return_value.aggregate.return_value = {'sum': assets}
                    user_filter.return_value.aggregate.return_value = {'sum': users}
                    self.assertEqual(licence.used, expected)
                    bo_filter.assert_called_once_with(licence=licence)
                    user_filter.assert_called_once_with(licence=licence)
                    bo_filter.return_value.aggregate.assert_called_once()
                    user_filter.return_value.aggregate.assert_called_once()

    def assignment(self):
        return BaseObjectLicence(licence=Licence(pk=1, region_id=1),
                                 base_object=BaseObject(pk=2))

    @patch('ralph.licences.models.getattr_dunder')
    def test_u07_different_region(self, lookup):
        lookup.return_value = SimpleNamespace(region_id=2)
        with self.assertRaisesRegex(ValidationError, 'Asset region is in a different region than licence'):
            self.assignment().clean()

    @patch('ralph.licences.models.getattr_dunder')
    def test_u08_same_region(self, lookup):
        lookup.return_value = SimpleNamespace(region_id=1)
        self.assignment().clean()
        lookup.assert_called_once()

    @patch('ralph.licences.models.getattr_dunder', return_value=None)
    def test_u09_non_office_asset(self, lookup):
        self.assignment().clean()
        lookup.assert_called_once()

    @patch.object(BaseObjectLicence.objects, 'get_or_create')
    def test_u10_assign_licence(self, get_or_create):
        assets = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
        licences = [SimpleNamespace(id=3), SimpleNamespace(id=4)]
        BackOfficeAsset.assign_licence(assets, licences=licences)
        self.assertEqual(get_or_create.call_args_list, [
            call(base_object=asset, licence_id=licence.id)
            for asset in assets for licence in licences
        ])
        get_or_create.reset_mock()
        BackOfficeAsset.assign_licence(assets, licences=[])
        get_or_create.assert_not_called()

    @patch.object(BaseObjectLicence.objects, 'filter')
    def test_u11_unassign_licences(self, filter_mock):
        assets = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
        BackOfficeAsset.unassign_licences(assets)
        filter_mock.assert_called_once_with(base_object__in=assets)
        filter_mock.return_value.delete.assert_called_once_with()
