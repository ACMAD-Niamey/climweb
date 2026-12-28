from django.test import TestCase

from climweb.pages.products.blocks import ProductItemStructValue


class ProductItemTypeCachingTests(TestCase):
    def test_repeated_calls_query_once_even_when_type_is_missing(self) -> None:
        value = ProductItemStructValue(None, [("product_type", "999999")])
        with self.assertNumQueries(1):
            self.assertIsNone(value.product_item_type())
            self.assertIsNone(value.product_item_type())

    def test_primed_value_needs_no_query(self) -> None:
        value = ProductItemStructValue(None, [("product_type", "1")])
        sentinel = object()
        value.set_product_item_type(sentinel)
        with self.assertNumQueries(0):
            self.assertIs(value.product_item_type(), sentinel)
