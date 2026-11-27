# -*- coding: utf-8 -*-

from collective.taxonomy.widget import TaxonomySelectWidget
from imio.smartweb.common.testing import IMIO_SMARTWEB_COMMON_INTEGRATION_TESTING
from inspect import getattr_static
from plone.app.z3cform.widgets.orderedselect import OrderedSelectWidget
from z3c.form.widget import FieldWidget
from zope import schema

import unittest

# z3c.form 6.2 computes the selection of an ordered select widget from its value, in read-only properties.
COMPUTED_SELECTION = isinstance(
    getattr_static(OrderedSelectWidget, "selectedItems"), property
)


class TestTaxonomySelectWidget(unittest.TestCase):
    """collective.taxonomy's widget, on the z3c.form that SmartWeb pins (6.2)."""

    layer = IMIO_SMARTWEB_COMMON_INTEGRATION_TESTING

    def setUp(self):
        self.request = self.layer["request"]
        self.field = schema.List(
            __name__="categories",
            value_type=schema.Choice(values=["culture", "sport", "travaux"]),
            default=["sport"],
            required=False,
        )

    def _widget(self, widget_class=TaxonomySelectWidget):
        widget = FieldWidget(self.field, widget_class(self.request))
        widget.ignoreContext = True
        widget.ignoreRequest = True
        widget.update()
        return widget

    def test_the_widget_updates_with_the_selection_of_its_value(self):
        widget = self._widget()

        self.assertEqual(
            (
                [item["value"] for item in widget.selectedItems],
                [item["value"] for item in widget.notselectedItems],
            ),
            (["sport"], ["culture", "travaux"]),
        )

    @unittest.skipUnless(
        COMPUTED_SELECTION, "z3c.form < 6.2 keeps the selection of update()"
    )
    def test_the_selection_follows_a_value_set_after_update(self):
        # What z3c.form 6.2 brought, for the subwidgets of an ObjectWidget (collective.autopublishing).
        widget = self._widget()

        widget.value = ["travaux"]

        self.assertEqual([item["value"] for item in widget.selectedItems], ["travaux"])

    @unittest.skipUnless(COMPUTED_SELECTION, "z3c.form < 6.2 has no computed selection")
    def test_the_widgets_of_z3c_form_keep_their_computed_selection(self):
        # What the collective.autopublishing control panel needs of z3c.form 6.2 stays: the selection of its own
        # widgets follows a value set after update(), and only collective.taxonomy's widget accepts an assignment.
        widget = self._widget(OrderedSelectWidget)

        widget.value = ["culture", "travaux"]

        self.assertEqual(
            [item["value"] for item in widget.selectedItems], ["culture", "travaux"]
        )
        with self.assertRaises(AttributeError):
            widget.selectedItems = []
